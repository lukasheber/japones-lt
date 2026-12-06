"""Script de autoria do áudio: gera um arquivo por segmento de fala das lições.

    python app/tools/audio.py gerar [roteiro/licao-01.yaml ...]   # padrão: todas as lições
    python app/tools/audio.py conferir                            # transcreve de volta e aponta divergências
    python app/tools/audio.py audicao                             # amostras de várias vozes para escolher
    python app/tools/audio.py recortar                            # refaz as peças a partir dos originais

Configuração em app/audio-config.json (motor, modelo e voz por língua).
Cada arquivo é nomeado pelo hash de (motor, modelo, voz, língua, slow, texto):
mudar a voz ou o texto gera um arquivo novo; o resto é reaproveitado.
O app acha o arquivo pelo manifest.json: chave "língua|slow|texto" → arquivo.
"""

import argparse
import base64
import hashlib
import io
import json
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
import wave
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import yaml

APP = Path(__file__).resolve().parent.parent
ROOT = APP.parent
OUT = APP / "public" / "audio"
CONFIG = APP / "audio-config.json"
PHRASES = APP / "src" / "engine" / "phrases.json"

DEFAULT_CONFIG = {
    "engine": "gemini",
    "model": "gemini-3.8-flash-tts",
    "voices": {"pt": "Charon", "ja": "Kore"},
    "style": False,
}

# Instrução de estilo antes do texto. Só com "style": true no config: o gemini-3.8-flash-lite-tts
# lê a instrução em voz alta (22/11/2026), e o 3.1-flash-tts-preview não aceita systemInstruction.
STYLE = {
    ("pt", False): "Fale em português do Brasil, num tom calmo e claro de professor: ",
    ("ja", False): "日本語で、自然に、はっきりと読んでください：",
    ("ja", True): "日本語で、ゆっくり、一音ずつはっきりと読んでください：",
    ("pt", True): "Fale em português do Brasil, devagar e com clareza: ",
}


def api_key() -> str:
    env = (ROOT / ".env").read_text(encoding="utf-8")
    m = re.search(r"^GEN_KEY\s*=\s*['\"]?([^'\"\s]+)", env, re.M)
    if not m:
        sys.exit("GEN_KEY não encontrada no .env")
    return m.group(1)


def load_config() -> dict:
    if not CONFIG.exists():
        CONFIG.write_text(json.dumps(DEFAULT_CONFIG, indent=2) + "\n", encoding="utf-8")
    return json.loads(CONFIG.read_text(encoding="utf-8"))


# ---------- quais segmentos existem

def canonical(pattern: str) -> str:
    """Forma do eco: opcionais incluídos, primeira alternativa, sem espaços."""
    s = re.sub(r"\(([^)]*)\)", r"\1", pattern)
    s = re.sub(r"\[([^|\]]*)(\|[^\]]*)?\]", r"\1", s)
    return s.replace(" ", "")


def segments_of_lesson(lesson: dict) -> list[dict]:
    out = []

    def add(segs):
        for s in segs or []:
            if "pause" in s:
                continue
            if "pt" in s:
                out.append({"lang": "pt", "text": s["pt"], "slow": False})
            else:
                out.append({"lang": "ja", "text": s["ja"], "slow": bool(s.get("slow"))})

    for st in lesson["steps"]:
        if st.get("context"):
            out.append({"lang": "pt", "text": st["context"], "slow": False})
        add(st.get("say"))
        add(st.get("prompt"))
        add(st.get("note"))
        add(st.get("hints"))
        for ke in st.get("known_errors", []):
            add(ke.get("say"))
        for sc in st.get("scaffold", []):
            add(sc.get("prompt"))
            for e in sc["expect"]:
                out.append({"lang": "ja", "text": canonical(e), "slow": False})
        for a in st.get("accept_with_note", []):
            out.append({"lang": "pt", "text": a["note"], "slow": False})
        add(st.get("feedback", {}).get("affirm"))
        for af in st.get("after", []):
            add(af.get("say"))
        if st["type"] in ("elicit", "model") and st.get("expect") and st.get("answer_lang", "ja") == "ja":
            out.append({"lang": "ja", "text": canonical(st["expect"][0]), "slow": False})
    return out


def all_segments(paths: list[Path]) -> list[dict]:
    segs = []
    for p in paths:
        segs += segments_of_lesson(yaml.safe_load(p.read_text(encoding="utf-8")))
    for text in json.loads(PHRASES.read_text(encoding="utf-8")).values():
        segs.append({"lang": "pt", "text": text, "slow": False})
    seen, unique = set(), []
    for s in segs:
        k = key(s)
        if k not in seen:
            seen.add(k)
            unique.append(s)
    return unique


def key(seg: dict) -> str:
    return f"{seg['lang']}|{int(seg['slow'])}|{seg['text']}"


def file_name(seg: dict, cfg: dict) -> str:
    voice = cfg["voices"][seg["lang"]]
    # sem instrução de estilo, "slow" não muda nada: os dois apontam para o mesmo arquivo
    k = key(seg) if cfg.get("style") else key({**seg, "slow": False})
    h = hashlib.sha1(f"{cfg['engine']}|{cfg['model']}|{voice}|{k}|style={bool(cfg.get('style'))}".encode()).hexdigest()[:16]
    return h + (".m4a" if shutil.which("ffmpeg") else ".wav")


# ---------- TTS

class DailyQuota(RuntimeError):
    pass


def post(model: str, body: dict, k: str) -> dict:
    req = urllib.request.Request(
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
        data=json.dumps(body).encode(), method="POST",
        headers={"Content-Type": "application/json", "x-goog-api-key": k})
    wait = 2
    for attempt in range(10):
        try:
            with urllib.request.urlopen(req, timeout=180) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            msg = e.read().decode(errors="replace")
            if "per_day" in msg or "PerDay" in msg:
                raise DailyQuota(f"limite diário do modelo {model} esgotado (tente outro modelo em audio-config.json ou amanhã)")
            if e.code in (429, 500, 503) and attempt < 9:
                # limite por minuto: espera o que a API pede (retryDelay), senão recua exponencialmente
                m = re.search(r'"retryDelay":\s*"(\d+(?:\.\d+)?)s"', msg)
                time.sleep(min(float(m.group(1)) + 1, 120) if m else min(wait, 60))
                wait *= 2
                continue
            m = re.search(r"Quota exceeded for metric: ([^,\n]+)", msg)
            raise RuntimeError(f"HTTP {e.code}: {m.group(1) if m else msg[:300]}")
        except (urllib.error.URLError, TimeoutError):
            if attempt == 5:
                raise
            time.sleep(wait)
            wait *= 2


def pcm_to_wav(pcm: bytes, rate=24000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm)
    return buf.getvalue()


def synthesize(seg: dict, voice: str, model: str, k: str, style: bool = False) -> bytes:
    prefix = STYLE[(seg["lang"], seg["slow"])] if style else ""
    # dois-pontos fazem o TTS tratar o começo como instrução ("Agora pergunte: ...") e pular
    text = re.sub(r"\s*:\s*", ", ", seg["text"])
    body = {"contents": [{"parts": [{"text": prefix + text}]}],
            "generationConfig": {"responseModalities": ["AUDIO"],
                                 "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}}}}
    d = post(model, body, k)
    if not d.get("candidates"):
        d = post(model, body, k)  # às vezes volta sem áudio; uma nova tentativa
    data = base64.b64decode(d["candidates"][0]["content"]["parts"][0]["inlineData"]["data"])
    return data if data[:4] == b"RIFF" else pcm_to_wav(data)


def save_audio(wav: bytes, dest: Path) -> None:
    if dest.suffix == ".wav":
        dest.write_bytes(wav)
        return
    tmp = dest.with_suffix(".tmp.wav")
    tmp.write_bytes(wav)
    # corta silêncio do começo e do fim; AAC 64 kbps (o Safari toca m4a)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(tmp), "-af",
                    "silenceremove=start_periods=1:start_threshold=-50dB,areverse,"
                    "silenceremove=start_periods=1:start_threshold=-50dB,areverse",
                    "-c:a", "aac", "-b:a", "64k", str(dest)], check=True)
    tmp.unlink()


def generate(paths: list[Path], workers: int, fill_model: str | None = None) -> None:
    """fill_model: completa só o que falta com outro modelo (quando o limite diário do principal acaba)."""
    main_cfg = load_config()
    cfg = {**main_cfg, "model": fill_model} if fill_model else main_cfg
    k = api_key()
    OUT.mkdir(parents=True, exist_ok=True)
    segs = all_segments(paths)
    manifest_path = OUT / "manifest.json"
    manifest = {}  # refeito do zero: só arquivos que existem
    have = lambda s: (OUT / file_name(s, main_cfg)).exists() or (OUT / file_name(s, cfg)).exists()
    todo = list({file_name(s, cfg): s for s in segs if not have(s)}.values())
    print(f"{len(segs)} segmentos, {len(todo)} para gerar", flush=True)

    quota_hit = []

    def one(seg):
        if quota_hit:
            return None
        dest = OUT / file_name(seg, cfg)
        try:
            save_audio(synthesize(seg, cfg["voices"][seg["lang"]], cfg["model"], k, bool(cfg.get("style"))), dest)
            return None
        except DailyQuota as e:
            quota_hit.append(str(e))
            return str(e)
        except Exception as e:  # noqa: BLE001
            return f"{key(seg)[:60]}: {e}"

    with ThreadPoolExecutor(workers) as ex:
        for i, err in enumerate(ex.map(one, todo), 1):
            if err:
                print("  ERRO", err, flush=True)
            elif i % 10 == 0:
                print(f"  {i}/{len(todo)}", flush=True)
    for s in segs:
        for c in (main_cfg, cfg):
            if (OUT / file_name(s, c)).exists():
                manifest[key(s)] = file_name(s, c)
                break
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"manifest: {len(manifest)} entradas")


# ---------- motor "interactions": trechos com dois falantes + corte por alinhamento

def chunks(segs: list[dict], max_lines: int, max_chars: int) -> list[list[dict]]:
    out, cur, n = [], [], 0
    for s in segs:
        if cur and (len(cur) >= max_lines or n + len(s["text"]) > max_chars):
            out.append(cur)
            cur, n = [], 0
        cur.append(s)
        n += len(s["text"])
    if cur:
        out.append(cur)
    return out


# Originais: toda resposta do TTS fica inteira, sem corte, fora do que o servidor publica, com um
# índice de onde cada fala está. As peças publicadas (Opus e, de reserva, m4a) saem dos originais e
# podem ser refeitas a qualquer momento (`audio.py recortar`) sem gastar cota.
ORIG = APP / "audio-originais"
INDEX = ORIG / "indice.json"


def stem(seg: dict, cfg: dict) -> str:
    return Path(file_name(seg, cfg)).stem


def formats(cfg: dict) -> list[str]:
    return cfg.get("formats", ["webm", "m4a"])  # webm = Opus (preferido); m4a = reserva


def published(seg: dict, cfg: dict) -> bool:
    return (OUT / f"{stem(seg, cfg)}.{formats(cfg)[0]}").exists()


def has_audio(seg: dict, cfg: dict) -> bool:
    """Já existe áudio utilizável (novo em Opus ou antigo só em m4a): não se gera de novo."""
    return published(seg, cfg) or (OUT / f"{stem(seg, cfg)}.m4a").exists()


def encode(src: Path, start: float | None, end: float | None, out_stem: str, cfg: dict, trim_ends: bool = True) -> None:
    """
    Corta [start, end] do original e grava em cada formato. trim_ends tira o silêncio das pontas
    (peças antigas); as do lote já vêm com a margem certa e só ganham um fade curto.
    """
    # corte ANTES do -i: a peça começa em 0 e o afade conta a partir dela. Depois do -i, o filtro via o
    # tempo do original e o fade de saída (st = duração da peça) emudecia tudo depois dos primeiros
    # segundos do original (bug do primeiro lote, achado em 06/12/2026: 1686 de 1820 peças mudas).
    cut = ["-ss", f"{start:.3f}", "-t", f"{end - start:.3f}"] if start is not None else []
    trim = ("silenceremove=start_periods=1:start_threshold=-50dB,areverse,"
            "silenceremove=start_periods=1:start_threshold=-50dB,areverse")
    if not trim_ends:
        dur = end - start
        trim = f"afade=t=in:d=0.01,afade=t=out:st={max(0.0, dur - 0.01):.3f}:d=0.01"
    codecs = {"webm": ["-c:a", "libopus", "-b:a", "32k", "-ar", "48000"], "m4a": ["-c:a", "aac", "-b:a", "64k"]}
    for fmt in formats(cfg):
        out = OUT / f"{out_stem}.{fmt}"
        subprocess.run(["ffmpeg", "-v", "error", "-y", *cut, "-i", str(src), "-af", trim, "-ac", "1",
                        *codecs[fmt], str(out)], check=True)
        if pico_db(out) < -45:  # peça muda nunca é publicada (o bug do fade passou despercebido assim)
            out.unlink()
            raise RuntimeError(f"peça muda: {out.name} ({src.name} {start}–{end})")


def pico_db(f: Path) -> float:
    err = subprocess.run(["ffmpeg", "-i", str(f), "-af", "volumedetect", "-f", "null", "-"],
                         capture_output=True, text=True).stderr
    m = re.search(r"max_volume: (-?[\d.]+|-inf)", err)
    return -999.0 if not m or m.group(1) == "-inf" else float(m.group(1))


def load_index() -> dict:
    return json.loads(INDEX.read_text(encoding="utf-8")) if INDEX.exists() else {}


def save_index(idx: dict) -> None:
    INDEX.write_text(json.dumps(idx, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def write_manifest(segs: list[dict], cfg: dict) -> dict:
    """
    chave da fala → nome sem extensão (o app escolhe .webm se o navegador tocar Opus, senão .m4a);
    áudio antigo que só existe em m4a vai com a extensão.
    """
    manifest = {key(s): stem(s, cfg) if published(s, cfg) else f"{stem(s, cfg)}.m4a" for s in segs if has_audio(s, cfg)}
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return manifest


def recut() -> None:
    """Refaz todas as peças publicadas a partir dos originais (mudou formato, corte ou folga)."""
    cfg = load_config()
    OUT.mkdir(parents=True, exist_ok=True)
    n = 0
    for orig, entry in load_index().items():
        for f in entry["falas"]:
            if f.get("revisar"):
                continue  # peça ainda não aprovada
            encode(ORIG / orig, f.get("inicio"), f.get("fim"), f["stem"], cfg, trim_ends=not f.get("margem"))
            n += 1
    print(f"{n} peças refeitas a partir dos originais")


def generate_chunks(paths: list[Path], only_chunks: int | None = None) -> None:
    """Gera o áudio em trechos (uma requisição por trecho), corta cada fala pelo alinhamento."""
    import datetime
    import tts_lote
    import alinhar

    cfg = load_config()
    k = api_key()
    OUT.mkdir(parents=True, exist_ok=True)
    ORIG.mkdir(exist_ok=True)
    idx = load_index()
    tts_lote.STYLE = {"pt": "", "ja": ""}
    tts_lote.STYLE_SLOW = ""
    tts_lote.SEP = ""
    segs = all_segments(paths)  # ordem da fala, sem repetidas
    # um arquivo por fala distinta (sem estilo, "slow" e normal são o mesmo arquivo)
    todo = list({stem(s, cfg): s for s in segs if not has_audio(s, cfg)}.values())
    print(f"{len(segs)} falas, {len(todo)} para gerar", flush=True)
    review = []

    def register(orig: Path, falas: list[dict]) -> None:
        idx[orig.name] = {"modelo": cfg["model"], "vozes": cfg["voices"],
                          "data": datetime.datetime.now().isoformat(timespec="seconds"), "falas": falas}
        save_index(idx)

    for round_ in (1, 2):  # a segunda rodada refaz as falas que sumiram na primeira
        if not todo:
            break
        groups = chunks(todo, cfg.get("chunk_lines", 12), cfg.get("chunk_chars", 900))
        if only_chunks:
            groups = groups[:only_chunks]
        missing = []
        for gi, group in enumerate(groups, 1):
            if len(group) < 4:
                # trecho só com sobras curtas ("Boa.", わるいですか) confunde o TTS e o alinhamento:
                # uma fala por requisição, voz única, sem corte
                for s in group:
                    try:
                        orig = ORIG / f"{stem(s, cfg)}-unico.wav"
                        if not orig.exists():
                            orig.write_bytes(synthesize(s, cfg["voices"][s["lang"]], cfg["model"], k, False))
                        encode(orig, None, None, stem(s, cfg), cfg)
                        register(orig, [{"key": key(s), "stem": stem(s, cfg), "inicio": None, "fim": None}])
                    except Exception as e:  # noqa: BLE001
                        print(f"  {key(s)[:50]}: ERRO {str(e)[:200]}", flush=True)
                        missing.append(s)
                print(f"  trecho {gi}/{len(groups)}: {len(group)} falas, uma por requisição", flush=True)
                continue
            h = hashlib.sha1(json.dumps([key(s) for s in group], ensure_ascii=False).encode()).hexdigest()[:10]
            wav = ORIG / f"trecho-{h}.wav"
            try:
                if not wav.exists():
                    wav.write_bytes(tts_lote.request(cfg["model"], group, cfg["voices"], k))
            except Exception as e:  # noqa: BLE001
                print(f"  trecho {gi}: ERRO {str(e)[:300]}", flush=True)
                if "per_day" in str(e) or "PerDay" in str(e):
                    break
                missing += group
                continue
            bounds, miss, scores, _ = alinhar.split(wav, [s["text"] for s in group])
            falas = []
            for i, s in enumerate(group):
                if i in miss:
                    missing.append(s)
                    continue
                a, b = bounds[i]
                encode(wav, a, b, stem(s, cfg), cfg)
                falas.append({"key": key(s), "stem": stem(s, cfg), "inicio": round(a, 3), "fim": round(b, 3),
                              "reconhecido": round(scores[i], 2)})
                if scores[i] < 0.5 and not (s["lang"] == "ja" and len(s["text"]) <= 6):
                    review.append((key(s), scores[i]))
            register(wav, falas)
            print(f"  trecho {gi}/{len(groups)}: {len(group)} falas, {len(miss)} faltando", flush=True)
        todo = missing
    manifest = write_manifest(segs, cfg)
    print(f"manifest: {len(manifest)} de {len(segs)} falas")
    if todo:
        print("FALTANDO depois de 2 rodadas:", *[key(s)[:70] for s in todo], sep="\n  ")
    if review:
        print("CONFERIR de ouvido (poucas palavras reconhecidas):", *[f"{k[:70]} ({sc:.0%})" for k, sc in review], sep="\n  ")


# ---------- conferir: transcreve cada áudio e compara com o texto

CHECK_PROMPT = ("Transcreva exatamente o que foi dito, sem corrigir nada. "
                "Japonês em kana (sem kanji), português normalmente. Responda só com o texto.")


def norm(s: str) -> str:
    s = "".join(chr(ord(c) - 0x60) if "ァ" <= c <= "ヶ" else c for c in s)
    return re.sub(r"[\s、。，,.．・？?！!「」…:：;\"'“”‘’()\-—–]", "", s).lower()


def check(paths: list[Path], model: str, workers: int) -> None:
    cfg = load_config()
    k = api_key()
    segs = [s for s in all_segments(paths) if (OUT / file_name(s, cfg)).exists()]
    report = OUT / "conferencia.json"
    done = json.loads(report.read_text(encoding="utf-8")) if report.exists() else {}

    def one(seg):
        f = file_name(seg, cfg)
        if f in done:
            return f, done[f]
        audio = (OUT / f).read_bytes()
        mime = "audio/mp4" if f.endswith(".m4a") else "audio/wav"
        body = {"contents": [{"parts": [{"text": CHECK_PROMPT},
                                        {"inline_data": {"mime_type": mime, "data": base64.b64encode(audio).decode()}}]}],
                "generationConfig": {"temperature": 0}}
        try:
            d = post(model, body, k)
            heard = d["candidates"][0]["content"]["parts"][0]["text"].strip()
        except Exception as e:  # noqa: BLE001
            heard = f"[erro: {e}]"
        return f, {"key": key(seg), "heard": heard, "ok": norm(heard) == norm(seg["text"])}

    with ThreadPoolExecutor(workers) as ex:
        for f, r in ex.map(one, segs):
            done[f] = r
    report.write_text(json.dumps(done, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    bad = [r for r in done.values() if not r["ok"]]
    print(f"{len(done)} conferidos, {len(bad)} divergentes (podem ser só grafia; ouvir):")
    for r in bad:
        print(f"  {r['key'][:70]}\n    ouvido: {r['heard'][:90]}")


# ---------- audição: amostras para escolher as vozes

AUDITION = {
    "pt": "Como você diria 'é ruim'? Pare, pense com calma e responda em voz alta.",
    "ja": "わるいですか。いいです。ビールとビル。おばさん、おばあさん。きって。",
}
VOICES = ["Kore", "Charon", "Aoede", "Puck", "Leda", "Orus", "Zephyr", "Fenrir", "Sulafat", "Achird"]


def audition(workers: int) -> None:
    cfg = load_config()
    k = api_key()
    dest = OUT / "audicao"
    dest.mkdir(parents=True, exist_ok=True)
    jobs = [(lang, v) for lang in AUDITION for v in VOICES]

    def one(job):
        lang, v = job
        f = dest / f"{lang}-{v}.m4a"
        if not f.exists():
            try:
                save_audio(synthesize({"lang": lang, "text": AUDITION[lang], "slow": False}, v, cfg["model"], k), f)
            except Exception as e:  # noqa: BLE001
                return f"{lang}-{v}: {e}"
        return None

    with ThreadPoolExecutor(workers) as ex:
        for err in ex.map(one, jobs):
            if err:
                print("  ERRO", err)
    rows = "".join(
        f"<tr><td>{v}</td>" + "".join(
            f'<td><audio controls preload="none" src="{lang}-{v}.m4a"></audio></td>' for lang in AUDITION) + "</tr>"
        for v in VOICES)
    (dest / "index.html").write_text(
        "<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width'>"
        "<title>Audição de vozes</title><style>body{font-family:system-ui;padding:16px}"
        "td{padding:6px}audio{width:220px}</style>"
        f"<h1>Audição de vozes ({cfg['model']})</h1>"
        f"<p>pt: {AUDITION['pt']}<br>ja: {AUDITION['ja']}</p>"
        f"<table><tr><th>voz</th><th>pt</th><th>ja</th></tr>{rows}</table>", encoding="utf-8")
    print("abra /audio/audicao/ no servidor do app")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("action", choices=["gerar", "conferir", "audicao", "recortar"])
    p.add_argument("lessons", nargs="*")
    p.add_argument("--workers", type=int, default=4)
    p.add_argument("--check-model", default="gemini-4-hydrogen")
    p.add_argument("--fill-model", help="completa o que falta com outro modelo de TTS")
    p.add_argument("--only-chunks", type=int, help="gera só os N primeiros trechos (piloto)")
    a = p.parse_args()
    paths = [Path(x) for x in a.lessons] or sorted((ROOT / "roteiro").glob("licao-*.yaml"))
    if a.action == "gerar":
        if load_config().get("engine") == "interactions":
            generate_chunks(paths, a.only_chunks)
        else:
            generate(paths, a.workers, a.fill_model)
    elif a.action == "recortar":
        recut()
    elif a.action == "conferir":
        check(paths, a.check_model, a.workers)
    else:
        audition(a.workers)


if __name__ == "__main__":
    main()

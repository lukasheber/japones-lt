"""Teste de escolha forçada: o modelo ouve o áudio e escolhe entre duas formas.

Pergunta que responde: dá para checar a pronúncia da palavra-foco perguntando
"você ouviu A ou B?" (forma certa vs. erro previsto), em vez de transcrever?

    python teste-transcricao/escolha.py gerar      # áudios TTS dos pares (Gemini TTS, 2 vozes)
    python teste-transcricao/escolha.py baixar     # gravações humanas do Lingua Libre (Commons), se houver
    python teste-transcricao/escolha.py testar [--modelos ...]
    python teste-transcricao/escolha.py relatorio

Cada áudio é perguntado duas vezes, com a ordem de A e B trocada, para anular a
preferência por posição. Acerto = escolheu a forma dita nas duas ordens.
"""

import argparse
import base64
import json
import random
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parent
NATIVO = AQUI / "nativo"
RES = AQUI / "resultados" / "escolha"
sys.path.insert(0, str(AQUI))
from testar import PRECOS, custo  # noqa: E402

# (tipo de contraste, forma 1, forma 2). Os dois lados são gerados e testados.
PARES = [
    ("vogal longa", "おばさん", "おばあさん"),
    ("vogal longa", "おじさん", "おじいさん"),
    ("vogal longa", "ビル", "ビール"),
    ("vogal longa", "いえ", "いいえ"),
    ("vogal longa", "ゆき", "ゆうき"),
    ("vogal longa", "いです", "いいです"),
    ("vogal longa", "たなかさんです", "たなかさあんです"),
    ("consoante dobrada", "きて", "きって"),
    ("consoante dobrada", "いた", "いった"),
    ("consoante dobrada", "さか", "さっか"),
    ("vogal trocada", "わるいです", "わろいです"),
    ("vogal trocada", "わるいですか", "わるえですか"),
    ("vogal trocada", "さむいですか", "さみですか"),
    ("vogal trocada", "くろい", "くらい"),
    ("consoante trocada", "すみません", "すみなせん"),
    ("consoante trocada", "ください", "こださい"),
    ("consoante trocada", "わるい", "わすい"),
    ("estrutura", "わるいです", "わるいですか"),
    ("estrutura", "マリオです", "マリオさんです"),
]
VOZES = ["Kore", "Charon"]
TTS = "gemini-3.8-flash-tts"

# Pares do aluno: (arquivo gravado, forma que o roteiro pedia, forma alternativa).
# A "verdade" aqui é o roteiro, não um nativo: serve só de comparação.
ALUNO = [
    ("a03", "いいです", "いです"), ("c03", "いです", "いいです"),
    ("b05", "たなかさんです", "たなかさあんです"), ("d05", "たなかさあんです", "たなかさんです"),
    ("a04", "わるいですか", "わろいですか"), ("d01", "わろいです", "わるいです"),
    ("d04", "わるえですか", "わるいですか"), ("d06", "すみなせん", "すみません"),
    ("a05", "さむいですか", "さみですか"), ("d02", "さみですか", "さむいですか"),
    ("c04", "わるいです", "わるいですか"), ("a04", "わるいですか", "わるいです"),
    ("c02", "マリオです", "マリオさんです"), ("a02", "マリオさんです", "マリオです"),
]

PROMPT = """Ouça o áudio em japonês. Qual das duas opções corresponde exatamente ao que foi pronunciado?
Preste atenção à duração das vogais (い × いい), às consoantes dobradas (きて × きって)
e a cada vogal e consoante. As duas opções podem não ser palavras reais.
A) {a}
B) {b}
Responda só com o JSON pedido."""

SCHEMA = {"type": "OBJECT", "properties": {"choice": {"type": "STRING", "enum": ["A", "B"]}},
          "required": ["choice"]}


def chave() -> str:
    env = (RAIZ / ".env").read_text(encoding="utf-8")
    return re.search(r"^GEN_KEY\s*=\s*['\"]?([^'\"\s]+)", env, re.M).group(1)


def post(modelo: str, corpo: dict, k: str) -> dict:
    req = urllib.request.Request(
        f"https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent",
        data=json.dumps(corpo).encode(), method="POST",
        headers={"Content-Type": "application/json", "x-goog-api-key": k})
    espera = 2
    for tentativa in range(6):
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            msg = e.read().decode(errors="replace")
            if e.code in (429, 500, 503) and tentativa < 5:
                time.sleep(espera)
                espera *= 2
                continue
            raise RuntimeError(f"HTTP {e.code}: {msg[:300]}")
        except (urllib.error.URLError, TimeoutError):
            if tentativa == 5:
                raise
            time.sleep(espera)
            espera *= 2


def wav_de_pcm(pcm: bytes, taxa=24000) -> bytes:
    import io
    import wave
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(taxa)
        w.writeframes(pcm)
    return buf.getvalue()


def gerar():
    k = chave()
    destino = NATIVO / "tts"
    destino.mkdir(parents=True, exist_ok=True)
    formas = sorted({f for _, a, b in PARES for f in (a, b)})
    for forma in formas:
        for voz in VOZES:
            arq = destino / f"{forma}__{voz}.wav"
            if arq.exists():
                continue
            corpo = {"contents": [{"parts": [{"text": forma + "。"}]}],
                     "generationConfig": {"responseModalities": ["AUDIO"],
                                          "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voz}}}}}
            d = post(TTS, corpo, k)
            dados = base64.b64decode(d["candidates"][0]["content"]["parts"][0]["inlineData"]["data"])
            arq.write_bytes(dados if dados[:4] == b"RIFF" else wav_de_pcm(dados))
            print("gerado", arq.name)


def commons(params: dict) -> dict:
    url = "https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode({**params, "format": "json"})
    for tentativa in range(5):
        out = subprocess.run(["curl", "-s", "-A", "lt-audio-test/0.1 (personal study script)", url],
                             capture_output=True).stdout
        try:
            return json.loads(out)
        except json.JSONDecodeError:
            time.sleep(20 * (tentativa + 1))
    raise RuntimeError("Commons não respondeu JSON (limite de requisições?)")


def baixar():
    """Procura as formas dos pares no Lingua Libre (gravações de nativos, CC BY-SA)."""
    destino = NATIVO / "humano"
    destino.mkdir(parents=True, exist_ok=True)
    lista = NATIVO / "lingua-libre-jpn.txt"
    if not lista.exists():
        titulos, cont = [], {}
        while True:
            d = commons({"action": "query", "list": "categorymembers", "cmtype": "file", "cmlimit": "500",
                         "cmtitle": "Category:Lingua Libre pronunciation-jpn", **cont})
            titulos += [m["title"] for m in d["query"]["categorymembers"]]
            if "continue" not in d:
                break
            cont = d["continue"]
            time.sleep(1)
        lista.write_text("\n".join(titulos), encoding="utf-8")
    titulos = lista.read_text(encoding="utf-8").splitlines()
    por_palavra = {}
    for t in titulos:
        palavra = t.rsplit("-", 1)[-1].rsplit(".", 1)[0]
        por_palavra.setdefault(palavra, []).append(t)
    formas = sorted({f for _, a, b in PARES for f in (a, b)})
    # Lingua Libre costuma usar kanji; aceita também algumas grafias comuns.
    grafias = {"おばさん": ["叔母さん", "伯母さん"], "おばあさん": ["お婆さん"], "おじさん": ["叔父さん", "伯父さん"],
               "おじいさん": ["お爺さん", "お祖父さん"], "いえ": ["家"], "ゆき": ["雪"], "ゆうき": ["勇気"],
               "きて": ["来て"], "きって": ["切手"], "さか": ["坂"], "さっか": ["作家"], "くろい": ["黒い"],
               "くらい": ["暗い"], "わるい": ["悪い"], "いった": ["行った"]}
    achados = {}
    for forma in formas:
        for g in [forma] + grafias.get(forma, []):
            for t in por_palavra.get(g, [])[:2]:
                achados.setdefault(forma, []).append(t)
    print(f"{len(titulos)} gravações no Lingua Libre; formas encontradas: "
          + ", ".join(f"{f} ({len(v)})" for f, v in achados.items()))
    for forma, ts in achados.items():
        for i, t in enumerate(ts):
            arq = destino / f"{forma}__ll{i + 1}.wav"
            if arq.exists():
                continue
            info = commons({"action": "query", "titles": t, "prop": "imageinfo", "iiprop": "url|size"})
            pagina = next(iter(info["query"]["pages"].values()))
            ii = pagina["imageinfo"][0]
            if ii.get("size", 0) > 2_000_000:
                continue
            bruto = arq.with_suffix(".orig")
            for tentativa in range(4):
                subprocess.run(["curl", "-s", "-L", "-A", "lt-audio-test/0.1 (personal study script)",
                                "-o", str(bruto), ii["url"]], check=True)
                if bruto.read_bytes()[:4] == b"RIFF":
                    break
                print(f"  {arq.name}: servidor recusou (429?), esperando…", flush=True)
                time.sleep(30 * (tentativa + 1))
            else:
                bruto.unlink()
                print("  desisti de", arq.name)
                continue
            # 16 kHz mono 16 bits: formato que a API aceita sem surpresa
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(bruto), "-ac", "1", "-ar", "16000",
                            "-sample_fmt", "s16", str(arq)], check=True)
            bruto.unlink()
            (destino / f"{forma}__ll{i + 1}.fonte.txt").write_text(
                f"{t}\n{ii['url']}\nLingua Libre / Wikimedia Commons, CC BY-SA\n", encoding="utf-8")
            print("baixado", arq.name, flush=True)
            time.sleep(5)


def itens():
    """(id, arquivo, forma dita, alternativa, tipo, origem)"""
    out = []
    pares_de = {}
    for tipo, a, b in PARES:
        pares_de.setdefault(a, []).append((b, tipo))
        pares_de.setdefault(b, []).append((a, tipo))
    for sub, origem in (("tts", "tts"), ("humano", "nativo")):
        for arq in sorted((NATIVO / sub).glob("*.wav")) if (NATIVO / sub).exists() else []:
            forma = arq.stem.split("__")[0]
            for alt, tipo in pares_de.get(forma, []):
                out.append((f"{origem}:{arq.stem}:{alt}", arq, forma, alt, tipo, origem))
    for id_, dita, alt in ALUNO:
        arq = next((AQUI / "audios").glob(f"{id_}.*"), None)
        if arq:
            out.append((f"aluno:{id_}:{alt}", arq, dita, alt, "aluno", "aluno"))
    return out


MIME = {".wav": "audio/wav", ".m4a": "audio/mp4", ".webm": "audio/webm", ".mp3": "audio/mp3", ".ogg": "audio/ogg"}


def perguntar(k, modelo, arq, a, b):
    corpo = {"contents": [{"role": "user", "parts": [
        {"text": PROMPT.format(a=a, b=b)},
        {"inline_data": {"mime_type": MIME[arq.suffix.lower()], "data": base64.b64encode(arq.read_bytes()).decode()}},
    ]}], "generationConfig": {"temperature": 0, "responseMimeType": "application/json",
                              "responseSchema": SCHEMA, "thinkingConfig": {"thinkingLevel": "low"}}}
    d = post(modelo, corpo, k)
    return json.loads(d["candidates"][0]["content"]["parts"][0]["text"])["choice"], d.get("usageMetadata", {})


def testar(modelos, paralelo):
    k = chave()
    RES.mkdir(parents=True, exist_ok=True)
    lista = itens()
    for modelo in modelos:
        arq_res = RES / f"{modelo}.jsonl"
        feitos = set()
        if arq_res.exists():
            feitos = {(r["id"], r["ordem"]) for r in map(json.loads, arq_res.read_text(encoding="utf-8").splitlines())
                      if "erro" not in r}
        tarefas = [(it, ordem) for it in lista for ordem in ("dita-A", "dita-B") if (it[0], ordem) not in feitos]
        print(f"{modelo}: {len(tarefas)} chamadas", flush=True)

        def uma(t):
            (id_, arq, dita, alt, tipo, origem), ordem = t
            a, b = (dita, alt) if ordem == "dita-A" else (alt, dita)
            base = {"id": id_, "ordem": ordem, "dita": dita, "alt": alt, "tipo": tipo, "origem": origem}
            try:
                escolha, uso = perguntar(k, modelo, arq, a, b)
            except Exception as e:  # noqa: BLE001
                return {**base, "erro": str(e)[:300]}
            return {**base, "acertou": (escolha == "A") == (ordem == "dita-A"), "uso": uso}

        with ThreadPoolExecutor(paralelo) as ex, open(arq_res, "a", encoding="utf-8") as f:
            for r in ex.map(uma, tarefas):
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
                if "erro" in r:
                    print("  erro", r["id"], r["erro"][:150], flush=True)


def relatorio(modelos):
    linhas = ["# Escolha forçada — resultados", "",
              "Acerto = escolheu a forma dita nas duas ordens (A/B e B/A). Chute dá 25%. "
              "'Viés' = escolheu a mesma letra nas duas ordens (preferência por posição, não pelo som).", ""]
    tipos = ["vogal longa", "consoante dobrada", "vogal trocada", "consoante trocada", "estrutura", "aluno"]
    cab = "| modelo | origem | " + " | ".join(tipos) + " | total | viés | US$/1000 |"
    linhas += [cab, "|" + "---|" * (len(tipos) + 5)]
    detalhe = {}
    for modelo in modelos:
        arq = RES / f"{modelo}.jsonl"
        if not arq.exists():
            continue
        rs = [r for r in map(json.loads, arq.read_text(encoding="utf-8").splitlines()) if "erro" not in r]
        por = {}
        for r in rs:
            por.setdefault(r["id"], {})[r["ordem"]] = r
        custos = [custo(modelo, r["uso"]) for r in rs]
        for origem in ("tts", "nativo", "aluno"):
            grupos = {t: [0, 0] for t in tipos}
            vies = n = 0
            for id_, o in por.items():
                if len(o) < 2:
                    continue
                r1 = next(iter(o.values()))
                if r1["origem"] != origem:
                    continue
                ok = all(x["acertou"] for x in o.values())
                grupos[r1["tipo"]][0] += ok
                grupos[r1["tipo"]][1] += 1
                vies += o["dita-A"]["acertou"] != o["dita-B"]["acertou"]
                n += 1
                detalhe.setdefault(id_, {})[modelo] = "✓" if ok else ("·" if o["dita-A"]["acertou"] != o["dita-B"]["acertou"] else "✗")
            if not n:
                continue
            tot = sum(g[0] for g in grupos.values())
            cel = [f"{g[0]}/{g[1]}" if g[1] else "" for g in grupos.values()]
            linhas.append(f"| {modelo} | {origem} | " + " | ".join(cel) +
                          f" | **{tot}/{n}** ({100 * tot / n:.0f}%) | {vies} | {1000 * sum(custos) / len(custos):.3f} |")
    linhas += ["", "## Por item", "", "✓ acertou nas duas ordens · ✗ errou nas duas (ouviu a outra forma) · · só acertou numa (posição)", ""]
    ms = [m for m in modelos if (RES / f"{m}.jsonl").exists()]
    linhas += ["| item | " + " | ".join(m.replace("gemini-", "") for m in ms) + " |", "|---|" + "---|" * len(ms)]
    for id_ in sorted(detalhe):
        linhas.append(f"| {id_} | " + " | ".join(detalhe[id_].get(m, "") for m in ms) + " |")
    (AQUI / "resultados" / "escolha.md").write_text("\n".join(linhas) + "\n", encoding="utf-8")
    print("\n".join(linhas[:4 + 2 + 3 * len(ms) + 2]))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("acao", choices=["gerar", "baixar", "testar", "relatorio"])
    p.add_argument("--modelos", default=",".join(PRECOS))
    p.add_argument("--paralelo", type=int, default=4)
    a = p.parse_args()
    modelos = [m for m in a.modelos.split(",") if m]
    if a.acao == "gerar":
        gerar()
    elif a.acao == "baixar":
        baixar()
    elif a.acao == "testar":
        testar(modelos, a.paralelo)
        relatorio(modelos)
    else:
        relatorio(modelos)


if __name__ == "__main__":
    random.seed(0)
    main()

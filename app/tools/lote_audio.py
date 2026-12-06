"""Áudio em lote: um job do Gemini Batch API com todas as requisições pendentes, corte e conferência locais.

    python app/tools/lote_audio.py plano [02 03 ...]     # o que falta, minutos estimados, requisições (não gasta nada)
    python app/tools/lote_audio.py enviar [02 03 ...]    # cria UM job com todas as requisições (só quando o aluno pedir)
    python app/tools/lote_audio.py buscar                # baixa o resultado dos jobs prontos, corta, confere e publica
    python app/tools/lote_audio.py revisar               # lista as peças sinalizadas, para ouvir
    python app/tools/lote_audio.py aprovar STEM ...      # publica peças sinalizadas que soaram bem
    python app/tools/lote_audio.py rejeitar STEM ...     # descarta; entram no próximo envio

Sem lições na linha de comando: todas. "Falta" = fala sem áudio com a configuração atual (fala nova,
texto mudado, voz ou modelo trocado). Áudio que já existe, mesmo antigo, é aproveitado.

Formato: generateContent com dois falantes (o Batch não aceita a Interactions API), uma tag
<long pause> entre as falas. Estimativa acima de MAX_MINUTOS: a lição vai em mais de uma requisição
(a saída do modelo para em ~11 min). Corte: o faster-whisper só diz mais ou menos onde cada fala está;
o corte cai dentro de um silêncio, com margem. Conferência local; o que for sinalizado não é publicado
até o aluno ouvir. Os originais ficam inteiros em app/audio-originais/.
Pilotos e números: 05/12/2026 (lição 03, 20 falas).
"""
import argparse
import array
import base64
import datetime
import difflib
import hashlib
import json
import math
import re
import subprocess
import sys
import urllib.error
import urllib.request
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import alinhar  # noqa: E402
import audio  # noqa: E402

HOST = "https://generativelanguage.googleapis.com"
BASE = HOST + "/v1beta/"
JOBS = audio.ORIG / "jobs.json"
MAX_MINUTOS = 9.0
# estimativa de duração, calibrada nos pilotos (20 falas, 205 palavras em português, 29 kana: 93–100 s)
PALAVRAS_PT_POR_S = 2.9
S_POR_KANA = 0.18
PAUSA_S = 0.9
MARGEM = 0.15
PRECO_LOTE_POR_10S = 0.00075  # US$, até 31/12/2026; o dobro depois


# ---------- o que falta e quanto dura

def estimativa(seg: dict) -> float:
    if seg["lang"] == "pt":
        return len(seg["text"].split()) / PALAVRAS_PT_POR_S + PAUSA_S
    return len(re.sub(r"[\s、。！？!?]", "", seg["text"])) * S_POR_KANA + PAUSA_S


def dividir(segs: list[dict]) -> list[list[dict]]:
    """Em partes de duração parecida, cada uma com no máximo MAX_MINUTOS estimados."""
    total = sum(map(estimativa, segs))
    partes = max(1, math.ceil(total / (MAX_MINUTOS * 60)))
    out, cur, acum = [], [], 0.0
    for s in segs:
        e = estimativa(s)
        cheio = cur and (acum + e > MAX_MINUTOS * 60 or (len(out) < partes - 1 and acum + e / 2 > total / partes))
        if cheio:
            out.append(cur)
            cur, acum = [], 0.0
        cur.append(s)
        acum += e
    if cur:
        out.append(cur)
    return out


def carregar_jobs() -> list[dict]:
    return json.loads(JOBS.read_text(encoding="utf-8")) if JOBS.exists() else []


def salvar_jobs(jobs: list[dict]) -> None:
    audio.ORIG.mkdir(exist_ok=True)
    JOBS.write_text(json.dumps(jobs, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def em_revisao() -> set[str]:
    return {f["stem"] for e in audio.load_index().values() for f in e["falas"] if f.get("revisar")}


def pendentes(licoes: list[str]) -> list[tuple[str, list[dict]]]:
    """(lição, falas que faltam). Fala repetida entre lições vai só na primeira."""
    cfg = audio.load_config()
    paths = sorted((audio.ROOT / "roteiro").glob("licao-*.yaml"))
    if licoes:
        quero = {n.zfill(2) for n in licoes}
        paths = [p for p in paths if p.stem.split("-")[1] in quero]
    vistos = em_revisao() | {audio.stem(s, cfg) for j in carregar_jobs() if j["estado"] in ("enviando", "enviado")
                             for p in j["pedidos"] for s in p["falas"]}
    out = []
    for p in paths:
        faltam = []
        for s in audio.all_segments([p]):
            st = audio.stem(s, cfg)
            if st in vistos or audio.has_audio(s, cfg):
                continue
            vistos.add(st)
            faltam.append(s)
        if faltam:
            out.append((p.stem.split("-")[1], faltam))
    return out


def montar(licoes: list[str]) -> list[tuple[str, list[dict]]]:
    """
    [(nome, falas)], uma requisição por item. Cada lição vira uma ou mais partes de até MAX_MINUTOS;
    sobras pequenas (ex.: 5 falas novas de uma lição) viajam junto com a vizinha, para não gastar
    uma requisição com elas.
    """
    duracao = lambda segs: sum(map(estimativa, segs))
    reqs: list[tuple[list[str], list[dict]]] = []
    for n, segs in pendentes(licoes):
        partes = dividir(segs)
        for i, parte in enumerate(partes, 1):
            nome = n + (f"p{i}" if len(partes) > 1 else "")
            if reqs and duracao(reqs[-1][1]) + duracao(parte) <= MAX_MINUTOS * 60:
                reqs[-1] = (reqs[-1][0] + [nome], reqs[-1][1] + parte)
            else:
                reqs.append(([nome], parte))
    return [("licao-" + "+".join(nomes), segs) for nomes, segs in reqs]


def plano(licoes: list[str]) -> list[tuple[str, list[dict]]]:
    reqs = montar(licoes)
    total = 0.0
    for nome, segs in reqs:
        s = sum(map(estimativa, segs))
        total += s
        print(f"{nome}: {len(segs)} falas, ~{s / 60:.1f} min")
    print(f"um job de lote com {len(reqs)} requisições, ~{total / 60:.0f} min de áudio, "
          f"~US$ {total / 10 * PRECO_LOTE_POR_10S:.2f}" if reqs else "nada a gerar")
    return reqs


# ---------- API

def abrir(url: str, dados: bytes | None = None, headers: dict | None = None, metodo: str | None = None):
    h = {"x-goog-api-key": audio.api_key(), **(headers or {})}
    req = urllib.request.Request(url, data=dados, headers=h, method=metodo)
    try:
        return urllib.request.urlopen(req, timeout=900)
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"HTTP {e.code}: {e.read().decode(errors='replace')[:600]}")


def api(url: str, corpo: dict | None = None) -> dict:
    with abrir(url, None if corpo is None else json.dumps(corpo).encode(), {"Content-Type": "application/json"}) as r:
        return json.loads(r.read())


def subir(arquivo: Path) -> str:
    """Upload retomável da Files API (o arquivo fica 48 h no Google). Devolve "files/..."."""
    dados = arquivo.read_bytes()
    with abrir(HOST + "/upload/v1beta/files", json.dumps({"file": {"display_name": arquivo.stem}}).encode(), {
            "Content-Type": "application/json", "X-Goog-Upload-Protocol": "resumable", "X-Goog-Upload-Command": "start",
            "X-Goog-Upload-Header-Content-Length": str(len(dados)), "X-Goog-Upload-Header-Content-Type": "application/jsonl"}) as r:
        destino = r.headers["x-goog-upload-url"]
    with abrir(destino, dados, {"X-Goog-Upload-Offset": "0", "X-Goog-Upload-Command": "upload, finalize"}) as r:
        return json.loads(r.read())["file"]["name"]


def requisicao(segs: list[dict], cfg: dict) -> dict:
    nomes = {"pt": "Tutor", "ja": "Nativa"}
    parts = [{"text": s["text"] + (" <long pause>" if i < len(segs) - 1 else ""),
              "speechMetadata": {"speaker": nomes[s["lang"]]}} for i, s in enumerate(segs)]
    vozes = [{"speaker": nomes[l], "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": cfg["voices"][l]}}}
             for l in ("pt", "ja")]
    return {"contents": [{"role": "user", "parts": parts}],
            "generationConfig": {"responseModalities": ["AUDIO"],
                                 "speechConfig": {"multiSpeakerVoiceConfig": {"speakerVoiceConfigs": vozes}}}}


def escrever_jsonl(reqs: list[tuple[str, list[dict]]], cfg: dict) -> Path:
    audio.ORIG.mkdir(exist_ok=True)
    f = audio.ORIG / f"lote-{datetime.datetime.now():%Y%m%d-%H%M%S}.jsonl"
    f.write_bytes("".join(json.dumps({"key": nome, "request": requisicao(segs, cfg)}, ensure_ascii=False) + "\n"
                          for nome, segs in reqs).encode("utf-8"))
    return f


def enviar(licoes: list[str]) -> None:
    cfg = audio.load_config()
    jobs = carregar_jobs()
    # Criar job não é idempotente (documentação): um envio sem resposta pode ter criado o job.
    duvida = [j["nome"] for j in jobs if j["estado"] == "enviando"]
    if duvida:
        sys.exit(f"envio sem confirmação: {', '.join(duvida)}. Confira em GET {BASE}batches antes de reenviar; "
                 f"se o job existir, ponha o nome dele e estado 'enviado' em {JOBS}; se não, apague a entrada.")
    reqs = plano(licoes)
    if not reqs:
        return
    entrada = escrever_jsonl(reqs, cfg)
    arquivo = subir(entrada)
    job = {"job": None, "nome": entrada.stem, "estado": "enviando", "modelo": cfg["model"], "arquivo": arquivo,
           "enviado": datetime.datetime.now().isoformat(timespec="seconds"),
           "pedidos": [{"nome": nome, "falas": segs} for nome, segs in reqs]}
    jobs.append(job)
    salvar_jobs(jobs)
    try:
        r = api(f"{BASE}models/{cfg['model']}:batchGenerateContent",
                {"batch": {"display_name": entrada.stem, "input_config": {"file_name": arquivo}}})
    except RuntimeError:  # a API recusou (HTTP de erro): nada foi criado
        jobs.remove(job)
        salvar_jobs(jobs)
        raise
    job.update(job=r["name"], estado="enviado")
    salvar_jobs(jobs)
    print(f"job enviado: {r['name']} com {len(reqs)} requisições. Depois: python app/tools/lote_audio.py buscar")


# ---------- corte e conferência (tudo local)

def niveis(wav: Path, ms: int = 20) -> tuple[list[float], float]:
    with wave.open(str(wav)) as w:
        a = array.array("h", w.readframes(w.getnframes()))
        k = int(w.getframerate() * ms / 1000)
    out = [20 * math.log10(max(1.0, (sum(v * v for v in a[i:i + k]) / k) ** 0.5) / 32768)
           for i in range(0, max(0, len(a) - k), k)]
    return out, ms / 1000


def sem_sopro(db: list[float], passo: float, a: float, b: float) -> tuple[float, float]:
    """
    Tira suspiro/respiração das pontas: um som fraco (≥18 dB abaixo da fala), separado dela por um
    silêncio de ≥0,4 s. (Visto no piloto: suspiro antes de "Agora no formal".)
    """
    def ponta(trecho: list[float]) -> float:
        pico = sorted(trecho)[int(len(trecho) * 0.95)]
        fala = next((i for i in range(len(trecho) - 2) if min(trecho[i:i + 3]) > pico - 18), None)
        if fala is None:
            return 0.0
        antes = trecho[:fala]
        quieto, i = 0, len(antes) - 1
        while i >= 0 and antes[i] < pico - 38:
            quieto, i = quieto + 1, i - 1
        sopro = antes[:i + 1]
        if quieto * passo >= 0.4 and sopro and max(sopro) > pico - 45 and max(sopro) < pico - 18:
            return max(0.0, fala * passo - MARGEM)
        return 0.0

    trecho = db[int(a / passo):int(b / passo)]
    if len(trecho) < 10:
        return a, b
    return a + ponta(trecho), b - ponta(trecho[::-1])


def posicoes(wav: Path, textos: list[str]) -> list[tuple[float, float]]:
    """Onde o whisper acha que cada fala está (pode errar as bordas; o corte não depende delas)."""
    aprox, _, _, _ = alinhar.split(wav, textos)
    ouvido = alinhar.recognize(wav, " ".join(textos))
    esperado = [(li, w) for li, t in enumerate(textos) for w in alinhar.words_of(t)]
    span: list = [None] * len(textos)
    for (li, _), j in zip(esperado, alinhar.align(esperado, ouvido)):
        if j is not None:
            _, a, b = ouvido[j]
            span[li] = (min(a, span[li][0]), max(b, span[li][1])) if span[li] else (a, b)
    return [s or aprox[i] for i, s in enumerate(span)]


def escolher_silencios(sil: list, span: list) -> list:
    """n-1 silêncios EM ORDEM (programação dinâmica): perto do vão que o whisper aponta, e longos."""
    n, m = len(span), len(sil)
    if m < n - 1:
        raise RuntimeError(f"só {m} silêncios para {n} falas")

    def custo(i, j):
        a, b = sorted((span[i][1], span[i + 1][0]))
        dist = max(0.0, sil[j][0] - (b + 0.15), (a - 0.15) - sil[j][1])
        return 6 * dist - (sil[j][1] - sil[j][0])

    D = [[math.inf] * m for _ in range(n - 1)]
    P = [[-1] * m for _ in range(n - 1)]
    D[0] = [custo(0, j) for j in range(m)]
    for i in range(1, n - 1):
        best, arg = math.inf, -1
        for j in range(m):
            if j and D[i - 1][j - 1] < best:
                best, arg = D[i - 1][j - 1], j - 1
            if arg >= 0:
                D[i][j], P[i][j] = best + custo(i, j), arg
    idx = [min(range(m), key=lambda j: D[n - 2][j])]
    for i in range(n - 2, 0, -1):
        idx.append(P[i][idx[-1]])
    return [sil[j] for j in reversed(idx)]


def conferir(wav: Path, a: float, b: float, seg: dict, db: list[float], passo: float,
             interna_ini: bool, interna_fim: bool, tmp: Path) -> list[str]:
    problemas = []
    dur = b - a
    esperada = estimativa(seg) - PAUSA_S
    if dur - 2 * MARGEM < esperada * 0.4 or dur - 2 * MARGEM > esperada * 2.2 + 1.2:
        problemas.append(f"duração {dur:.1f} s (esperado ~{esperada:.1f})")
    borda = lambda t: max(db[int(t / passo):int(t / passo) + 2] or [-99])
    if (interna_ini and borda(a) > -40) or (interna_fim and borda(max(a, b - 2 * passo)) > -40):
        problemas.append("borda com som")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{a:.3f}", "-t", f"{dur:.3f}", "-i", str(wav), str(tmp)],
                   check=True)
    esperado = "".join(alinhar.words_of(seg["text"]))
    if not (seg["lang"] == "ja" and len(seg["text"]) <= 6):  # japonês curto o whisper não transcreve bem
        melhor, sobra = 0.0, True
        for dica in (seg["text"], ""):  # a dica ajuda, mas às vezes faz o whisper inventar: tenta sem
            ouvido = "".join(w for w, _, _ in alinhar.recognize(tmp, dica))
            r = difflib.SequenceMatcher(None, esperado, ouvido, autojunk=False).ratio()
            if r > melhor:
                melhor, sobra = r, len(ouvido) > len(esperado) * 1.35 + 6
            if melhor >= 0.8 and not sobra:
                break
        if melhor < 0.8:
            problemas.append(f"texto reconhecido {melhor:.0%}")
        elif sobra:
            problemas.append("sobra texto")
    return problemas


def cortar(wav: Path, segs: list[dict]) -> list[dict]:
    """[{inicio, fim, problemas}] para cada fala do original."""
    total = alinhar.duration(wav)
    db, passo = niveis(wav)
    if len(segs) > 1:
        sil = [s for s in alinhar.silences(wav, 0.25, -40) if s[0] > 0.05 and s[1] < total - 0.05]
        cortes = escolher_silencios(sil, posicoes(wav, [s["text"] for s in segs]))
    else:
        cortes = []
    limites, ini = [], 0.0
    for c in cortes:
        meio = (c[0] + c[1]) / 2
        limites.append((ini, min(meio, c[0] + MARGEM)))
        ini = max(meio, c[1] - MARGEM)
    limites.append((ini, total))
    tmp = audio.ORIG / "peca-conferencia.wav"
    out = []
    for i, ((a, b), s) in enumerate(zip(limites, segs)):
        a, b = sem_sopro(db, passo, a, b)
        out.append({"inicio": round(a, 3), "fim": round(b, 3),
                    "problemas": conferir(wav, a, b, s, db, passo, i > 0, i < len(segs) - 1, tmp)})
    tmp.unlink(missing_ok=True)
    return out


def processar(wav: Path, job: dict) -> None:
    cfg = {**audio.load_config(), "model": job["modelo"]}
    segs = job["falas"]
    falas, ruins = [], 0
    for s, c in zip(segs, cortar(wav, segs)):
        st = audio.stem(s, cfg)
        f = {"key": audio.key(s), "stem": st, "inicio": c["inicio"], "fim": c["fim"], "margem": True}
        if c["problemas"]:
            f["revisar"] = "; ".join(c["problemas"])
            ruins += 1
        else:
            audio.encode(wav, c["inicio"], c["fim"], st, cfg, trim_ends=False)
        falas.append(f)
    idx = audio.load_index()
    idx[wav.relative_to(audio.ORIG).as_posix()] = {"modelo": job["modelo"], "vozes": cfg["voices"], "falas": falas,
                     "data": datetime.datetime.now().isoformat(timespec="seconds")}
    audio.save_index(idx)
    print(f"{job['nome']}: {len(falas) - ruins} publicadas, {ruins} para ouvir")


def atualizar_manifest() -> None:
    cfg = audio.load_config()
    segs = audio.all_segments(sorted((audio.ROOT / "roteiro").glob("licao-*.yaml")))
    print(f"manifest: {len(audio.write_manifest(segs, cfg))} de {len({audio.key(s) for s in segs})} falas")


def estado_de(r: dict) -> str:
    return r.get("metadata", {}).get("state") or r.get("state") or "?"


def arquivo_de_resultado(r: dict) -> str | None:
    for caminho in (("response", "responsesFile"), ("dest", "fileName"), ("metadata", "output", "responsesFile")):
        v = r
        for k in caminho:
            v = v.get(k, {}) if isinstance(v, dict) else {}
        if v:
            return v
    return None


def salvar_pedido(item: dict, pedido: dict, job: dict) -> None:
    resp = item.get("response")
    if not resp or not resp.get("candidates"):
        print(f"{pedido['nome']}: FALHOU {json.dumps(item.get('error') or item)[:300]}")
        return  # as falas continuam faltando e entram no próximo envio
    cand = resp["candidates"][0]
    parts = cand.get("content", {}).get("parts", [])
    dados = b"".join(base64.b64decode(p["inlineData"]["data"]) for p in parts if "inlineData" in p)
    if not dados:
        print(f"{pedido['nome']}: sem áudio ({cand.get('finishReason')})")
        return
    h = hashlib.sha1(f"{job['job']}|{pedido['nome']}".encode()).hexdigest()[:8]
    wav = audio.ORIG / f"{pedido['nome']}-{h}.wav"
    wav.write_bytes(dados if dados[:4] == b"RIFF" else audio.pcm_to_wav(dados))  # o original fica inteiro
    if cand.get("finishReason") != "STOP":
        print(f"{pedido['nome']}: ATENÇÃO, o modelo parou por {cand.get('finishReason')}: pode estar incompleto")
    try:
        processar(wav, {"nome": pedido["nome"], "modelo": job["modelo"], "falas": pedido["falas"]})
    except Exception as e:  # noqa: BLE001
        print(f"{pedido['nome']}: original salvo ({wav.name}), mas o corte falhou: {e}")


def buscar() -> None:
    audio.OUT.mkdir(parents=True, exist_ok=True)
    jobs = carregar_jobs()
    for job in [j for j in jobs if j["estado"] == "enviado"]:
        r = api(BASE + job["job"])
        stats = r.get("metadata", {}).get("batchStats", {})
        if not r.get("done"):
            print(f"{job['nome']}: {estado_de(r)} {stats}")
            continue
        if int(stats.get("failedRequestCount", 0)):
            print(f"{job['nome']}: {stats['failedRequestCount']} requisições falharam; as falas delas continuam faltando")
        nome = arquivo_de_resultado(r)
        if not nome:
            job["estado"] = "falhou"
            salvar_jobs(jobs)
            print(f"{job['nome']}: FALHOU ({estado_de(r)}) {json.dumps(r)[:500]}")
            continue
        saida = audio.ORIG / f"{job['nome']}-resultado.jsonl"
        if not saida.exists():
            parcial = saida.with_suffix(".parcial")
            with abrir(f"{HOST}/download/v1beta/{nome}:download?alt=media") as resp, open(parcial, "wb") as f:
                while bloco := resp.read(1 << 20):
                    f.write(bloco)
            parcial.replace(saida)
        pedidos = {p["nome"]: p for p in job["pedidos"]}
        with open(saida, encoding="utf-8") as f:
            for i, linha in enumerate(l for l in f if l.strip()):
                item = json.loads(linha)
                chave = item.get("key") or item.get("metadata", {}).get("key")
                pedido = pedidos.get(chave) if chave else (job["pedidos"][i] if i < len(job["pedidos"]) else None)
                if not pedido:
                    print(f"linha {i + 1} do resultado sem pedido correspondente: {chave}")
                    continue
                salvar_pedido(item, pedido, job)
        job["estado"] = "baixado"
        salvar_jobs(jobs)
    atualizar_manifest()


def aproveitar(wav: Path, licao: str, quantas: int) -> None:
    """Publica as primeiras `quantas` falas de uma lição a partir de um original já gerado (piloto)."""
    cfg = audio.load_config()
    segs = audio.all_segments([audio.ROOT / "roteiro" / f"licao-{licao.zfill(2)}.yaml"])
    segs = list({audio.stem(s, cfg): s for s in segs}.values())[:quantas]
    audio.OUT.mkdir(parents=True, exist_ok=True)
    processar(wav.resolve(), {"nome": wav.stem, "modelo": cfg["model"], "falas": segs})
    atualizar_manifest()


# ---------- peças sinalizadas

def revisar() -> None:
    destino = audio.ORIG / "revisar"
    destino.mkdir(parents=True, exist_ok=True)
    for velho in destino.glob("*.wav"):
        velho.unlink()
    n = 0
    for orig, entry in audio.load_index().items():
        for f in entry["falas"]:
            if f.get("revisar"):
                n += 1
                subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{f['inicio']:.3f}", "-t",
                                f"{f['fim'] - f['inicio']:.3f}", "-i", str(audio.ORIG / orig),
                                str(destino / f"{f['stem']}.wav")], check=True)
                print(f"{f['stem']}  [{f['revisar']}]  {f['key'].split('|', 2)[2][:70]}")
    print(f"{n} peças para ouvir em {destino}" if n else "nada para revisar")


def decidir(stems: list[str], aprovar: bool) -> None:
    cfg = audio.load_config()
    idx = audio.load_index()
    for orig, entry in idx.items():
        for f in list(entry["falas"]):
            if f["stem"] in stems and f.get("revisar"):
                if aprovar:
                    audio.encode(audio.ORIG / orig, f["inicio"], f["fim"], f["stem"], cfg, trim_ends=False)
                    del f["revisar"]
                else:
                    entry["falas"].remove(f)  # o original fica; a fala volta a faltar
                print(("aprovada " if aprovar else "rejeitada ") + f["stem"])
    audio.save_index(idx)
    atualizar_manifest()


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("acao", choices=["plano", "enviar", "buscar", "revisar", "aprovar", "rejeitar"])
    p.add_argument("args", nargs="*", help="lições (plano, enviar) ou stems (aprovar, rejeitar)")
    sys.stdout.reconfigure(encoding="utf-8")
    a = p.parse_args()
    if a.acao == "plano":
        plano(a.args)
    elif a.acao == "enviar":
        enviar(a.args)
    elif a.acao == "buscar":
        buscar()
    elif a.acao == "revisar":
        revisar()
    else:
        decidir(a.args, a.acao == "aprovar")


if __name__ == "__main__":
    main()

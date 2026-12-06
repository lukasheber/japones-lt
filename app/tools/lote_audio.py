"""Áudio em lote: um job do Gemini Batch API com todas as requisições pendentes, corte e conferência locais.

    python app/tools/lote_audio.py plano [02 03 ...]     # o que falta, minutos estimados, requisições (não gasta nada)
    python app/tools/lote_audio.py enviar [02 03 ...]    # cria UM job com todas as requisições (só quando o aluno pedir)
        --uma-por-fala                                     # plano/enviar: cada fala numa requisição (poucas falas)
    python app/tools/lote_audio.py buscar                # baixa o resultado dos jobs prontos, corta, confere e publica
    python app/tools/lote_audio.py revisar               # lista as peças sinalizadas, para ouvir
    python app/tools/lote_audio.py aprovar STEM ...      # publica peças sinalizadas que soaram bem
    python app/tools/lote_audio.py rejeitar STEM ...     # descarta; entram no próximo envio
    python app/tools/lote_audio.py aplicar               # aplica as decisões da página /revisar.html
    python app/tools/lote_audio.py recortar [licao-07p2 ...]  # refaz os cortes dos originais, sem API

Sem lições na linha de comando: todas. "Falta" = fala sem áudio com a configuração atual (fala nova,
texto mudado, voz ou modelo trocado). Áudio que já existe, mesmo antigo, é aproveitado.

Formato: generateContent com dois falantes (o Batch não aceita a Interactions API), uma tag
<long pause> entre as falas. Estimativa acima de MAX_MINUTOS: a lição vai em mais de uma requisição
(a saída do modelo para em ~11 min). Corte guiado pelo texto (06/12/2026): o whisper ouve o original
inteiro, o texto de todas as falas é alinhado letra a letra com o que ele ouviu, e o corte é o silêncio
mais longo entre o fim de uma fala e o começo da próxima. O modelo às vezes pula falas: elas ficam
faltando, em vez de um corte forçado numa pausa dentro da frase (o erro do primeiro lote, que se
espalhava pelas vizinhas). Conferência local; o que for sinalizado não é publicado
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


def montar(licoes: list[str], uma_por_fala: bool = False) -> list[tuple[str, list[dict]]]:
    """
    uma_por_fala: cada fala na sua requisição (poucas falas que já falharam no corte: sem vizinha,
    não há fronteira para errar; o lote tem fila própria, separada do limite diário).

    [(nome, falas)], uma requisição por item. Cada lição vira uma ou mais partes de até MAX_MINUTOS;
    sobras pequenas (ex.: 5 falas novas de uma lição) viajam junto com a vizinha, para não gastar
    uma requisição com elas.
    """
    if uma_por_fala:
        return [(f"licao-{n}-f{k}", [s]) for n, segs in pendentes(licoes) for k, s in enumerate(segs, 1)]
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


def plano(licoes: list[str], uma_por_fala: bool = False) -> list[tuple[str, list[dict]]]:
    reqs = montar(licoes, uma_por_fala)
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


def enviar(licoes: list[str], uma_por_fala: bool = False) -> None:
    cfg = audio.load_config()
    jobs = carregar_jobs()
    # Criar job não é idempotente (documentação): um envio sem resposta pode ter criado o job.
    duvida = [j["nome"] for j in jobs if j["estado"] == "enviando"]
    if duvida:
        sys.exit(f"envio sem confirmação: {', '.join(duvida)}. Confira em GET {BASE}batches antes de reenviar; "
                 f"se o job existir, ponha o nome dele e estado 'enviado' em {JOBS}; se não, apague a entrada.")
    reqs = plano(licoes, uma_por_fala)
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


def ouvir(wav: Path, textos: list[str]) -> list[tuple[str, float, float]]:
    """Palavras que o whisper ouviu no original inteiro, com tempo. Guardado: recortar não precisa ouvir de novo."""
    cache = audio.ORIG / "whisper" / f"{wav.stem}.json"
    if cache.exists():
        return [tuple(h) for h in json.loads(cache.read_text(encoding="utf-8"))]
    heard = alinhar.recognize(wav, " ".join(textos))
    cache.parent.mkdir(exist_ok=True)
    cache.write_text(json.dumps(heard, ensure_ascii=False), encoding="utf-8")
    return heard


def casar_letras(E: list[str], H: list[str]) -> list[tuple[int, int]]:
    """
    Alinhamento global (distância de edição, Needleman-Wunsch) entre as letras esperadas e as ouvidas.
    Global de propósito: frase repetida na lição ("Primeiro: este, e o gostoso") não puxa o casamento
    para a cópia errada, como acontece com quem casa o trecho mais longo primeiro.
    Devolve os pares (i, j) de letras iguais em sequências de 3 ou mais.
    """
    import numpy as np
    n, m = len(E), len(H)
    if not n or not m:
        return []
    codigo = {c: k for k, c in enumerate(sorted(set(E) | set(H)))}
    e = np.array([codigo[c] for c in E], dtype=np.int32)
    h = np.array([codigo[c] for c in H], dtype=np.int32)
    js = np.arange(m + 1, dtype=np.int32)
    ptr = np.zeros((n + 1, m + 1), dtype=np.int8)  # 0 diagonal, 1 cima (letra esperada sem som), 2 esquerda
    ptr[0, 1:] = 2
    prev = js.copy()
    for i in range(1, n + 1):
        diag = prev[:-1] + (h != e[i - 1])
        up = prev[1:] + 1
        t = np.minimum(diag, up)
        row = np.empty(m + 1, dtype=np.int32)
        row[0] = i
        row[1:] = t
        # esquerda dentro da linha: D[j] = min_k (row[k] + (j - k)) = j + cummin(row[k] - k)
        best = np.minimum.accumulate(row - js) + js
        ptr[i, 0] = 1
        ptr[i, 1:] = np.where(best[1:] < t, 2, np.where(diag <= up, 0, 1))
        prev = best
    pares, i, j = [], n, m
    while i > 0 and j > 0:
        p = ptr[i, j]
        if p == 0:
            if E[i - 1] == H[j - 1]:
                pares.append((i - 1, j - 1))
            i, j = i - 1, j - 1
        elif p == 1:
            i -= 1
        else:
            j -= 1
    pares.reverse()
    # só sequências de 3+ letras iguais seguidas: letra solta casa por acaso
    out, run = [], []
    for par in pares:
        if run and par == (run[-1][0] + 1, run[-1][1] + 1):
            run.append(par)
        else:
            if len(run) >= 3:
                out += run
            run = [par]
    if len(run) >= 3:
        out += run
    return out


def localizar(textos: list[str], heard: list) -> tuple[list, list[float], list[tuple[int, float]]]:
    """
    Alinha letra a letra o texto esperado (todas as falas em sequência) com o que o whisper ouviu.
    Devolve, por fala, (primeiro, último) instante reconhecido ou None, a fração de letras
    reconhecidas, e as letras ouvidas que não pertencem a fala nenhuma (instante, fala vizinha).
    Só valem trechos iguais de 3+ letras: "a", "o", "e" casam em qualquer lugar.
    """
    E, linha = [], []
    for li, t in enumerate(textos):
        s = "".join(alinhar.words_of(t))
        E += s
        linha += [li] * len(s)
    H, tempo = [], []
    for w, a, b in heard:
        for k, c in enumerate(w):
            H.append(c)
            tempo.append(a + (b - a) * (k + 0.5) / len(w))
    achou: list[list[float]] = [[] for _ in textos]
    usada = [False] * len(H)
    for i, j in casar_letras(E, H):
        achou[linha[i]].append(tempo[j])
        usada[j] = True
    tam = [max(1, len("".join(alinhar.words_of(t)))) for t in textos]
    frac = [len(a) / tam[li] for li, a in enumerate(achou)]
    spans = [(min(a), max(a)) if a and frac[li] >= 0.3 else None for li, a in enumerate(achou)]
    sobras = [tempo[j] for j in range(len(H)) if not usada[j]]
    return spans, frac, sobras


def ilhas(sil: list, a: float, b: float) -> list[tuple[float, float]]:
    """Trechos com som entre a e b (o que não é silêncio), de 0,15 s ou mais."""
    out, t = [], a
    for s, e in sorted(sil):
        if e <= a or s >= b:
            continue
        if s > t:
            out.append((t, min(s, b)))
        t = max(t, e)
    if t < b:
        out.append((t, b))
    return [(x, y) for x, y in out if y - x >= 0.15]


def repartir(som: list[tuple[float, float]], esperado: list[float]) -> list[tuple[float, float] | None]:
    """
    Reparte as ilhas de som de um buraco entre as falas dele, em ordem (programação dinâmica):
    cada fala fica com um grupo seguido de ilhas cuja duração chegue perto da esperada, ou com
    nada (custa a duração esperada inteira: preferir dizer que faltou a inventar um corte).
    """
    m, k = len(som), len(esperado)
    INF = float("inf")
    D = [[INF] * (m + 1) for _ in range(k + 1)]
    P = [[0] * (m + 1) for _ in range(k + 1)]
    D[0][0] = 0.0
    for j in range(1, k + 1):
        for t in range(m + 1):
            for u in range(t + 1):  # fala j fica com as ilhas u..t-1 (u == t: nenhuma)
                if D[j - 1][u] == INF:
                    continue
                c = esperado[j - 1] + 0.3 if u == t else abs((som[t - 1][1] - som[u][0]) - esperado[j - 1])
                if D[j - 1][u] + c < D[j][t]:
                    D[j][t], P[j][t] = D[j - 1][u] + c, u
    # ilhas que sobram no fim (t < m) custam o tamanho delas
    t = min(range(m + 1), key=lambda x: D[k][x] + sum(y - a for a, y in som[x:]))
    out: list[tuple[float, float] | None] = [None] * k
    for j in range(k, 0, -1):
        u = P[j][t]
        out[j - 1] = (som[u][0], som[t - 1][1]) if u < t else None
        t = u
    return out


def japones_confere(wav: Path, a: float, b: float, texto: str) -> bool:
    """O whisper ouve só [a, b], em japonês: o que ele ouviu bate com a fala esperada?"""
    tmp = audio.ORIG / "peca-japones.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{a:.3f}", "-t", f"{b - a:.3f}", "-i", str(wav), str(tmp)],
                   check=True)
    try:
        ouvido = "".join(w for w, _, _ in alinhar.recognize(tmp, "", language="ja"))
    finally:
        tmp.unlink(missing_ok=True)
    esperado = "".join(alinhar.words_of(texto))
    return difflib.SequenceMatcher(None, esperado, ouvido, autojunk=False).ratio() >= 0.6


def cortar(wav: Path, segs: list[dict], fixas: dict[int, tuple[float, float]] | None = None) -> list[dict | None]:
    """
    Para cada fala do pedido: {inicio, fim, problemas}, ou None se ela não está no áudio
    (o modelo às vezes pula falas; essas voltam a faltar e entram no próximo envio).

    O texto manda: o whisper diz onde cada fala começa e termina; o corte é o silêncio mais
    longo entre o fim de uma fala e o começo da próxima. Nunca se força um corte por fala:
    pausa dentro da frase ("Palavra nova. Comida...") não vira corte. Fala que o whisper não
    reconheceu (japonês curto) fica com o som que sobra entre as vizinhas, se houver.
    """
    total = alinhar.duration(wav)
    db, passo = niveis(wav)
    textos = [s["text"] for s in segs]
    sil = alinhar.silences(wav, 0.25, -40)
    spans, frac, sobras = localizar(textos, ouvir(wav, textos))
    if len(segs) == 1 and not spans[0]:  # requisição de uma fala só: o som do arquivo é dela
        som = ilhas(sil, 0.0, total)
        spans[0] = (som[0][0], som[-1][1]) if som else None
    preenchida = [False] * len(segs)
    reconhecidas = list(spans)
    for i, ab in (fixas or {}).items():  # peça no ar que o whisper não achou: fica onde está...
        if spans[i]:
            continue
        antes = next((x[1] for x in reversed(reconhecidas[:i]) if x), 0.0)
        depois = next((x[0] for x in reconhecidas[i + 1:] if x), total)
        a, b = ab[0] + MARGEM, ab[1] - MARGEM
        if antes - 0.2 <= a and b <= depois + 0.2:  # ...se não invade fala reconhecida (o corte antigo errava)
            spans[i] = (a, b)
    i = 0
    while i < len(segs):  # buracos: falas seguidas sem reconhecimento
        if spans[i]:
            i += 1
            continue
        j = i
        while j < len(segs) and not spans[j]:
            j += 1
        a = spans[i - 1][1] + 0.05 if i else 0.0
        b = spans[j][0] - 0.05 if j < len(segs) else total
        for k, ab in enumerate(repartir(ilhas(sil, a, b), [estimativa(s) - PAUSA_S for s in segs[i:j]])):
            if ab:
                spans[i + k], preenchida[i + k] = ab, True
        i = j
    presentes = [i for i in range(len(segs)) if spans[i]]
    lim = {i: [spans[i][0], spans[i][1]] for i in presentes}
    for p, q in zip(presentes, presentes[1:]):
        a, b = sorted((spans[p][1], spans[q][0]))
        # o silêncio do vão: o meio dele entre o fim de uma fala e o começo da outra (com uma folga
        # pequena, o tempo por palavra do whisper erra um pouco). Pausa dentro da frase fica de fora.
        # nunca depois do fim da próxima, nem antes do começo já decidido desta
        dentro = lambda v: max(spans[p][0], lim[p][0]) < (v[0] + v[1]) / 2 < spans[q][1]
        vaos = [(s, e) for s, e in sil if a - 0.15 <= (s + e) / 2 <= b + 0.15 and dentro((s, e))]
        if not vaos:  # o whisper errou mais: o silêncio mais perto do vão
            perto = [(s, e) for s, e in sil if e > a - 0.4 and s < b + 0.4]
            vaos = sorted([v for v in perto if dentro(v)], key=lambda v: abs((v[0] + v[1]) / 2 - (a + b) / 2))[:1]
        if vaos:
            s, e = max(vaos, key=lambda v: v[1] - v[0])
            meio = (s + e) / 2
            lim[p][1], lim[q][0] = min(meio, s + MARGEM), max(meio, e - MARGEM)
        else:
            lim[p][1] = lim[q][0] = (a + b) / 2
    if presentes:  # pontas do arquivo: até o silêncio, com margem
        lim[presentes[0]][0] = max(0.0, spans[presentes[0]][0] - 0.5)
        lim[presentes[-1]][1] = min(total, spans[presentes[-1]][1] + 0.6)
    out: list[dict | None] = []
    for i, s in enumerate(segs):
        if i not in lim:
            out.append(None)
            continue
        curto_ja = s["lang"] == "ja" and len(s["text"]) <= 6
        if preenchida[i] and s["lang"] == "pt":
            # palpite pelo tamanho, sem o whisper confirmar: na 2ª revisão (06/12/2026) o aluno aprovou
            # 5 de 26 desses. Mais barato gerar de novo do que pedir para ouvir.
            out.append(None)
            continue
        a, b = sem_sopro(db, passo, *lim[i])
        problemas = conferir(a, b, s, db, passo)
        if preenchida[i] and not curto_ja and not japones_confere(wav, a, b, s["text"]):
            # japonês seguido de japonês: o whisper, ouvindo em português, inventa palavras ("quem e quem
            # enlouquece"); ouvindo só o trecho em japonês, confirma. Se nem assim, o aluno ouve.
            problemas.append("sem confirmação do whisper")
        if not preenchida[i] and frac[i] < 0.6 and not curto_ja:
            problemas.append(f"texto reconhecido {frac[i]:.0%}")
        alheias = sum(a + 0.1 < t < b - 0.1 for t in sobras)
        if alheias > max(6, 0.35 * len("".join(alinhar.words_of(s["text"])))):
            problemas.append("sobra texto")
        out.append({"inicio": round(a, 3), "fim": round(b, 3), "problemas": problemas})
    return out


def conferir(a: float, b: float, seg: dict, db: list[float], passo: float) -> list[str]:
    problemas = []
    dur = b - a
    esperada = estimativa(seg) - PAUSA_S
    if dur - 2 * MARGEM < esperada * 0.4 or dur - 2 * MARGEM > esperada * 2.2 + 1.2:
        problemas.append(f"duração {dur:.1f} s (esperado ~{esperada:.1f})")
    borda = lambda t: max(db[int(t / passo):int(t / passo) + 2] or [-99])
    if (a > 0.05 and borda(a) > -40) or borda(max(a, b - 2 * passo)) > -40:
        problemas.append("borda com som")
    return problemas


def processar(wav: Path, job: dict) -> None:
    cfg = {**audio.load_config(), "model": job["modelo"]}
    segs = job["falas"]
    falas, ruins = [], 0
    faltam = 0
    for s, c in zip(segs, cortar(wav, segs)):
        if c is None:  # o modelo pulou a fala: continua faltando e vai no próximo envio
            faltam += 1
            continue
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
    print(f"{job['nome']}: {len(falas) - ruins} publicadas, {ruins} para ouvir, {faltam} faltaram no áudio")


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
                    f.pop("anterior", None)
                elif "anterior" in f:  # recorte de peça já publicada: volta o corte antigo, que continua no ar
                    f["inicio"], f["fim"] = f.pop("anterior")
                    del f["revisar"]
                else:
                    entry["falas"].remove(f)  # o original fica; a fala volta a faltar
                print(("aprovada " if aprovar else "rejeitada ") + f["stem"])
    audio.save_index(idx)
    atualizar_manifest()


def recortar(nomes: list[str]) -> None:
    """
    Refaz o corte dos originais do lote com o corte guiado pelo texto, sem nenhuma chamada à API.
    Peça publicada cujo corte não mudou (±0,3 s) fica como está. Peça que muda vai para revisão
    (a publicada continua no ar até a decisão). Fala que não está no áudio, ou que foi rejeitada
    com o mesmo corte (o erro é da voz, não do corte), volta a faltar.
    As decisões da rodada anterior são guardadas em revisar/decisoes-<data>.json.
    """
    cfg = audio.load_config()
    pedidos = {p["nome"]: p["falas"] for j in carregar_jobs() for p in j.get("pedidos", [])}
    dec_file = audio.ORIG / "revisar" / "decisoes.json"
    dec = json.loads(dec_file.read_text(encoding="utf-8")) if dec_file.exists() else {}
    idx = audio.load_index()
    resumo = []
    for orig in list(idx):
        nome = orig.rsplit("-", 1)[0]
        if nome not in pedidos or (nomes and nome not in nomes):
            continue
        ja_recortado = idx[orig].get("corte") == "texto"
        if ja_recortado and not nomes:
            continue  # sem nomes: só os que ainda têm o corte antigo
        wav = audio.ORIG / orig
        segs = pedidos[nome]
        velho = {f["stem"]: f for f in idx[orig]["falas"]}
        # as decisões guardadas valem para o corte antigo; num original já recortado, não
        decisao = (lambda st: None) if ja_recortado else (lambda st: dec.get(st, {}).get("decisao"))
        falas, n = [], {"igual": 0, "revisar": 0, "faltou": 0, "refazer": 0, "aprovada": 0}
        no_ar_antes = lambda o, d: o is not None and (not o.get("revisar") or d == "aprovar")
        fixas = {}
        for i, s in enumerate(segs):
            st = audio.stem(s, cfg)
            o = velho.get(st)
            if no_ar_antes(o, decisao(st)):
                fixas[i] = tuple(o.get("anterior") or (o["inicio"], o["fim"]))
        for s, c in zip(segs, cortar(wav, segs, fixas)):
            st = audio.stem(s, cfg)
            o, d = velho.get(st), decisao(st)
            no_ar = o is not None and (not o.get("revisar") or d == "aprovar")
            if c is None:
                if no_ar:  # o whisper não achou, mas a peça foi ouvida e está boa: fica
                    falas.append({k: v for k, v in o.items() if k not in ("revisar", "anterior")})
                    n["igual"] += 1
                else:
                    n["faltou"] += 1
                continue
            igual = o is not None and abs(c["inicio"] - o["inicio"]) <= 0.3 and abs(c["fim"] - o["fim"]) <= 0.3
            if igual and no_ar:
                f = {k: v for k, v in o.items() if k not in ("revisar", "anterior")}
                if o.get("revisar"):  # aprovada na página: publica agora
                    audio.encode(wav, f["inicio"], f["fim"], st, cfg, trim_ends=False)
                    n["aprovada"] += 1
                else:
                    n["igual"] += 1
                falas.append(f)
                continue
            if igual and d == "rejeitar":  # mesmo corte e ainda assim ruim: a voz errou; vai no próximo envio
                n["refazer"] += 1
                continue
            f = {"key": audio.key(s), "stem": st, "inicio": c["inicio"], "fim": c["fim"], "margem": True,
                 "revisar": "; ".join(["recorte"] + c["problemas"])}
            if o is not None and "anterior" in o:  # recortado de novo: o corte no ar continua o mesmo
                f["anterior"] = o["anterior"]
            elif no_ar and o.get("revisar") is None:
                f["anterior"] = [o["inicio"], o["fim"]]
            elif no_ar:  # aprovada na página, mas o corte mudou: a aprovada vai ao ar e o novo corte é comparado
                audio.encode(wav, o["inicio"], o["fim"], st, cfg, trim_ends=False)
                f["anterior"] = [o["inicio"], o["fim"]]
            falas.append(f)
            n["revisar"] += 1
        idx[orig]["falas"] = falas
        idx[orig]["corte"] = "texto"
        audio.save_index(idx)  # a cada original: se parar no meio, o que foi feito fica
        resumo.append((nome, n))
        print(f"{nome}: {n['igual']} iguais, {n['aprovada']} aprovadas publicadas, {n['revisar']} para ouvir, "
              f"{n['faltou']} faltaram no áudio, {n['refazer']} rejeitadas com o mesmo corte", flush=True)
    if dec and not nomes:
        dec_file.replace(dec_file.with_name(f"decisoes-{datetime.date.today():%Y%m%d}.json"))
    atualizar_manifest()


def aplicar() -> None:
    """Aplica as decisões da página de revisão (revisar/decisoes.json); os comentários ficam no arquivo."""
    f = audio.ORIG / "revisar" / "decisoes.json"
    dec = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    for acao in ("aprovar", "rejeitar"):
        stems = [s for s, d in dec.items() if d.get("decisao") == acao and not d.get("aplicada")]
        if stems:
            decidir(stems, acao == "aprovar")
            for s in stems:
                dec[s]["aplicada"] = True
    f.write_text(json.dumps(dec, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("acao", choices=["plano", "enviar", "buscar", "revisar", "aprovar", "rejeitar", "aplicar", "recortar"])
    p.add_argument("args", nargs="*", help="lições (plano, enviar) ou stems (aprovar, rejeitar)")
    p.add_argument("--uma-por-fala", action="store_true", help="plano/enviar: uma requisição por fala")
    sys.stdout.reconfigure(encoding="utf-8")
    a = p.parse_args()
    if a.acao == "plano":
        plano(a.args, a.uma_por_fala)
    elif a.acao == "enviar":
        enviar(a.args, a.uma_por_fala)
    elif a.acao == "buscar":
        buscar()
    elif a.acao == "revisar":
        revisar()
    elif a.acao == "aplicar":
        aplicar()
    elif a.acao == "recortar":
        recortar(a.args)
    else:
        decidir(a.args, a.acao == "aprovar")


if __name__ == "__main__":
    main()

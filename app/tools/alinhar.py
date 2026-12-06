"""Alinhamento forçado: acha onde cada fala começa e termina num áudio com várias falas.

Sabemos o texto de cada fala. O faster-whisper reconhece o áudio com tempo por palavra; as palavras
reconhecidas são alinhadas (programação dinâmica) com as palavras esperadas, e cada fala ganha
início e fim. O corte vai para o meio do silêncio entre duas falas, com folga, para não comer o
começo suave de uma palavra (o "r" de リー). Fala sem nenhuma palavra reconhecida = faltando.

    python app/tools/alinhar.py <arquivo.wav> <falas.json>    # teste: imprime os limites
"""

import difflib
import json
import re
import subprocess
import sys
import unicodedata
from pathlib import Path

_MODEL = None
PAD = 0.08  # folga em volta de cada fala (s)

# ---------- kana → romaji (só para comparar com o que o reconhecedor escreveu)

_K = {}
for row, cons in [("あいうえお", ""), ("かきくけこ", "k"), ("がぎぐげご", "g"), ("さしすせそ", "s"), ("ざじずぜぞ", "z"),
                  ("たちつてと", "t"), ("だぢづでど", "d"), ("なにぬねの", "n"), ("はひふへほ", "h"), ("ばびぶべぼ", "b"),
                  ("ぱぴぷぺぽ", "p"), ("まみむめも", "m"), ("らりるれろ", "r")]:
    for kana, v in zip(row, "aiueo"):
        _K[kana] = cons + v
_K.update({"し": "shi", "ち": "chi", "つ": "tsu", "ふ": "fu", "じ": "ji", "や": "ya", "ゆ": "yu", "よ": "yo",
           "わ": "wa", "を": "o", "ん": "n", "ぁ": "a", "ぃ": "i", "ぅ": "u", "ぇ": "e", "ぉ": "o"})
_SMALL = {"ゃ": "ya", "ゅ": "yu", "ょ": "yo"}


def romaji(text: str) -> str:
    s = "".join(chr(ord(c) - 0x60) if "ァ" <= c <= "ヶ" else c for c in text)
    out = ""
    for i, c in enumerate(s):
        if c in _SMALL and out:
            out = out[:-1] + _SMALL[c][1:] if out.endswith("i") else out + _SMALL[c]
        elif c == "っ":
            out += "*"  # dobra a próxima consoante
        elif c == "ー":
            out += out[-1:] if out else ""
        else:
            r = _K.get(c, c)
            if out.endswith("*"):
                out = out[:-1] + r[:1]
            out += r
    return out


def norm_word(w: str) -> str:
    w = romaji(w.lower())
    w = unicodedata.normalize("NFD", w)
    w = "".join(c for c in w if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]", "", w)


def words_of(text: str) -> list[str]:
    # japonês sem espaços: cada trecho de kana vira uma "palavra"
    parts = re.findall(r"[぀-ヿ一-鿿ー]+|[^\s぀-ヿ一-鿿]+", text)
    return [w for w in (norm_word(p) for p in parts) if w]


def sim(a: str, b: str) -> float:
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    # "desu" × "des" × "dess": o reconhecedor escreve como ouviu
    return difflib.SequenceMatcher(None, a, b).ratio()


# ---------- reconhecimento

def recognize(wav: Path, prompt: str, language: str | None = None) -> list[tuple[str, float, float]]:
    global _MODEL
    if _MODEL is None:
        from faster_whisper import WhisperModel
        _MODEL = WhisperModel("small", device="cpu", compute_type="int8")
    # decodifica com o ffmpeg (16 kHz mono float32): o PyAV instalado não combina com o faster-whisper
    import numpy as np
    pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", str(wav), "-f", "f32le", "-ac", "1", "-ar", "16000", "-"],
                         capture_output=True, check=True).stdout
    samples = np.frombuffer(pcm, dtype=np.float32)
    segments, _ = _MODEL.transcribe(samples, word_timestamps=True, initial_prompt=prompt[:800], language=language,
                                    vad_filter=False, beam_size=5, condition_on_previous_text=False)
    out = []
    for seg in segments:
        for w in seg.words or []:
            for piece in words_of(w.word) or []:
                out.append((piece, w.start, w.end))
    return out


def silences(wav: Path, min_s=0.12, noise_db=-38) -> list[tuple[float, float]]:
    err = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(wav), "-af",
                          f"silencedetect=noise={noise_db}dB:d={min_s}", "-f", "null", "-"],
                         capture_output=True, text=True).stderr
    s = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", err)]
    e = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", err)]
    return list(zip(s, e))


def duration(wav: Path) -> float:
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                 str(wav)], capture_output=True, text=True).stdout)


# ---------- alinhamento

def align(expected: list[tuple[int, str]], heard: list[tuple[str, float, float]]):
    """Needleman-Wunsch: devolve, para cada palavra esperada, o índice da palavra ouvida (ou None)."""
    n, m = len(expected), len(heard)
    GAP = 0.6
    D = [[0.0] * (m + 1) for _ in range(n + 1)]
    P = [[None] * (m + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        D[i][0], P[i][0] = i * GAP, "up"
    for j in range(1, m + 1):
        D[0][j], P[0][j] = j * GAP, "left"
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            s = sim(expected[i - 1][1], heard[j - 1][0])
            opts = [(D[i - 1][j - 1] + (1 - s) * 1.2, "diag"), (D[i - 1][j] + GAP, "up"), (D[i][j - 1] + GAP, "left")]
            D[i][j], P[i][j] = min(opts)
    match = [None] * n
    i, j = n, m
    while i > 0 or j > 0:
        p = P[i][j]
        if p == "diag":
            if sim(expected[i - 1][1], heard[j - 1][0]) >= 0.4:
                match[i - 1] = j - 1
            i, j = i - 1, j - 1
        elif p == "up":
            i -= 1
        else:
            j -= 1
    return match


def split(wav: Path, texts: list[str]):
    """
    Devolve (limites de cada fala, índices das que faltam, fração de palavras reconhecidas por fala,
    palavras ouvidas). Fração baixa = conferir de ouvido (ou japonês curto que o reconhecedor não pega).
    """
    expected = [(li, w) for li, t in enumerate(texts) for w in words_of(t)]
    heard = recognize(wav, " ".join(texts))
    match = align(expected, heard)
    total = duration(wav)
    spans: list[list[float] | None] = [None] * len(texts)
    for (li, _), j in zip(expected, match):
        if j is None:
            continue
        _, a, b = heard[j]
        if spans[li] is None:
            spans[li] = [a, b]
        else:
            spans[li][0] = min(spans[li][0], a)
            spans[li][1] = max(spans[li][1], b)
    # fala sem palavra reconhecida (japonês curto no meio de português costuma escapar): se entre as
    # vizinhas há som, ele é dela; senão, a fala faltou no áudio
    sil = silences(wav)

    def speech_between(a: float, b: float) -> tuple[float, float] | None:
        quiet = sum(max(0.0, min(b, e) - max(a, s)) for s, e in sil)
        if b - a - quiet < 0.2:
            return None
        inside = [(s, e) for s, e in sil if e > a and s < b]
        start = next((e for s, e in inside if s <= a + 0.05), a)
        end = next((s for s, e in reversed(inside) if e >= b - 0.05), b)
        return (start, end) if end - start >= 0.15 else None

    missing = []
    for li in range(len(texts)):
        if spans[li] is not None:
            continue
        prev_end = next((spans[k][1] for k in range(li - 1, -1, -1) if spans[k]), 0.0)
        next_start = next((spans[k][0] for k in range(li + 1, len(texts)) if spans[k]), total)
        sp = speech_between(prev_end, next_start)
        if sp:
            spans[li] = list(sp)
        else:
            missing.append(li)
    # cortes: meio do silêncio entre uma fala e a próxima (ou meio do vão, se não houver silêncio)
    present = [li for li in range(len(texts)) if spans[li]]
    bounds: list[tuple[float, float]] = [(0.0, 0.0)] * len(texts)
    for k, li in enumerate(present):
        a, b = spans[li]
        if k > 0:
            pa = spans[present[k - 1]][1]
            gap = [(s, e) for s, e in sil if s < a and e > pa]
            mid = (max(pa, gap[0][0]) + min(a, gap[0][1])) / 2 if gap else (pa + a) / 2
            a = min(a - PAD, mid) if a - PAD > pa else mid
        else:
            a = max(0.0, a - PAD)
        if k < len(present) - 1:
            na = spans[present[k + 1]][0]
            gap = [(s, e) for s, e in sil if s < na and e > b]
            mid = (max(b, gap[0][0]) + min(na, gap[0][1])) / 2 if gap else (b + na) / 2
            b = max(b + PAD, mid) if b + PAD < na else mid
        else:
            b = min(total, b + PAD)
        bounds[li] = (max(0.0, a), min(total, b))
    scores = []
    for li in range(len(texts)):
        idx = [k for k, (l, _) in enumerate(expected) if l == li]
        scores.append(sum(match[k] is not None for k in idx) / len(idx) if idx else 0.0)
    return bounds, missing, scores, [w for w, _, _ in heard]


if __name__ == "__main__":
    wav, falas = Path(sys.argv[1]), json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
    b, miss, scores, heard = split(wav, falas)
    for i, t in enumerate(falas):
        print(f"{i + 1:02d} {'FALTA' if i in miss else f'{b[i][0]:6.2f}–{b[i][1]:6.2f}'}  {t[:60]}")
    print("ouvido:", " ".join(heard))

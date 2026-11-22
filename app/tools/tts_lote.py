"""Várias falas numa requisição só (Interactions API, dois falantes) e divisão do áudio pelos silêncios.

Por quê: o limite de TTS é por requisição (100/dia por modelo); uma lição tem ~90 falas.
Juntar as falas de um trecho numa requisição também deixa a entonação contínua.

    python app/tools/tts_lote.py piloto      # s03–s05 da lição 01, numa requisição, para conferir

Formato (https://aistudio.google.com/docs/speech-generation, aba REST):
POST /v1beta/interactions; o texto é transcrição literal; estilo em speech_metadata.style;
dois falantes com vozes prontas em generation_config.speech_config.speakers.
"""

import base64
import json
import re
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import audio  # noqa: E402

SPEAKERS = {"pt": "Tutor", "ja": "Nativa"}
STYLE = {"pt": "calmo, caloroso e conversando", "ja": ""}
STYLE_SLOW = "speaking slowly and clearly"
SEP = " <long pause>"


def request(model: str, segs: list[dict], voices: dict, key: str) -> bytes:
    content = []
    for s in segs:
        style = STYLE_SLOW if s.get("slow") else STYLE[s["lang"]]
        ann = {"type": "speech_metadata", "speaker": SPEAKERS[s["lang"]]}
        if style:
            ann["style"] = style
        content.append({"type": "text", "text": s["text"] + SEP, "annotations": [ann]})
    body = {
        "model": model,
        "input": [{"type": "user_input", "content": content}],
        "response_format": {"type": "audio"},
        "generation_config": {"speech_config": {"speakers": [
            {"speaker": SPEAKERS["pt"], "voice": voices["pt"]},
            {"speaker": SPEAKERS["ja"], "voice": voices["ja"]},
        ]}},
    }
    req = urllib.request.Request("https://generativelanguage.googleapis.com/v1beta/interactions",
                                 data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "x-goog-api-key": key})
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            d = json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"HTTP {e.code}: {e.read().decode(errors='replace')[:600]}")
    blocks = [c for st in d.get("steps", []) if st.get("type") == "model_output"
              for c in st.get("content", []) if c.get("type") == "audio"]
    if not blocks:
        raise RuntimeError(f"sem áudio na resposta: {json.dumps(d)[:600]}")
    data = base64.b64decode(blocks[-1]["data"])
    return data if data[:4] == b"RIFF" else audio.pcm_to_wav(data)


def silences(wav: Path, min_s: float, noise_db: int = -40) -> list[tuple[float, float]]:
    out = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(wav), "-af",
                          f"silencedetect=noise={noise_db}dB:d={min_s}", "-f", "null", "-"],
                         capture_output=True, text=True).stderr
    starts = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", out)]
    ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", out)]
    return list(zip(starts, ends))


def duration(wav: Path) -> float:
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                 str(wav)], capture_output=True, text=True).stdout)


def expected_seconds(seg: dict) -> float:
    """Duração estimada da fala, pelo texto (só para escolher os cortes; não precisa ser exata)."""
    if seg["lang"] == "pt":
        return max(0.6, len(seg["text"]) / 14.5)
    t = len(re.sub(r"\s", "", seg["text"])) * 0.14 + 0.15
    return t * (1.8 if seg.get("slow") else 1.0)


def split(wav: Path, segs: list[dict]) -> list[tuple[float, float]] | None:
    """
    Escolhe n-1 cortes entre os silêncios para que cada pedaço tenha a duração esperada da sua fala
    (programação dinâmica). O silêncio mais longo não basta: o modelo às vezes pausa mais dentro de
    uma fala ("só. ... Ouça.") do que entre duas falas.
    """
    n = len(segs)
    total = duration(wav)
    sil = [s for s in silences(wav, 0.2) if s[0] > 0.05 and s[1] < total - 0.05]
    if len(sil) < n - 1:
        return None
    exp = [expected_seconds(s) for s in segs]
    scale = (total - 0.6 * (n - 1)) / sum(exp)  # o ritmo real do áudio
    exp = [e * scale for e in exp]
    m = len(sil)
    INF = float("inf")

    def cost(k: int, a: float, b: float) -> float:
        return ((b - a) - exp[k]) ** 2 / max(exp[k], 0.5)

    # best[k][j]: custo de colocar o corte k (0-based) no silêncio j
    best = [[INF] * m for _ in range(n - 1)]
    back = [[-1] * m for _ in range(n - 1)]
    for j in range(m):
        best[0][j] = cost(0, 0.0, sil[j][0]) - 0.5 * (sil[j][1] - sil[j][0])
    for k in range(1, n - 1):
        for j in range(k, m):
            for i in range(k - 1, j):
                if best[k - 1][i] == INF:
                    continue
                c = best[k - 1][i] + cost(k, sil[i][1], sil[j][0]) - 0.5 * (sil[j][1] - sil[j][0])
                if c < best[k][j]:
                    best[k][j], back[k][j] = c, i
    end = min(range(m), key=lambda j: best[n - 2][j] + cost(n - 1, sil[j][1], total))
    cuts = [end]
    for k in range(n - 2, 0, -1):
        cuts.append(back[k][cuts[-1]])
    cuts.reverse()
    bounds, start = [], 0.0
    for j in cuts:
        bounds.append((start, sil[j][0]))
        start = sil[j][1]
    bounds.append((start, total))
    return bounds


def piloto():
    import yaml
    lesson = yaml.safe_load((audio.ROOT / "roteiro" / "licao-01.yaml").read_text(encoding="utf-8"))
    steps = [s for s in lesson["steps"] if s["id"] in ("s03", "s04", "s05")]
    segs = list({audio.key(s): s for s in audio.segments_of_lesson({"steps": steps})}.values())  # sem repetidas
    cfg = audio.load_config()
    out = audio.ORIG / "pilotos"
    out.mkdir(parents=True, exist_ok=True)
    print(f"{len(segs)} falas numa requisição:")
    for s in segs:
        print(f"  {SPEAKERS[s['lang']]:6} {'(devagar) ' if s['slow'] else ''}{s['text']}")
    wav = out / "trecho.wav"
    wav.write_bytes(request("gemini-3.8-flash-lite-tts", segs, cfg["voices"], audio.api_key()))
    print(f"áudio: {duration(wav):.1f} s")
    bounds = split(wav, len(segs))
    if not bounds:
        print("ERRO: silêncios insuficientes para dividir:", silences(wav, 0.45))
        return
    for i, (a, b) in enumerate(bounds):
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(wav), "-ss", f"{a:.3f}", "-to", f"{b:.3f}",
                        str(out / f"{i + 1:02d}.wav")], check=True)
        print(f"  {i + 1:02d}: {a:6.2f}–{b:6.2f} s")


if __name__ == "__main__":
    if sys.argv[1:] == ["piloto"]:
        piloto()
    else:
        print(__doc__)

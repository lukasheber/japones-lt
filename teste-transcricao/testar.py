"""Teste da transcrição literal (chamada 1) em vários modelos Gemini.

    python teste-transcricao/testar.py                      # todos os modelos, 2 rodadas
    python teste-transcricao/testar.py --modelos gemini-3.1-flash-lite --amostras a01,d06 --rodadas 1
    python teste-transcricao/testar.py --so-relatorio       # refaz o relatório com o que já rodou

Chave: GEN_KEY no .env da raiz do projeto. Resultados brutos em
resultados/<modelo>.jsonl (uma linha por chamada; rodar de novo pula o que já existe)
e o relatório em resultados/relatorio.md.
"""

import argparse
import base64
import json
import re
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parent
AUDIOS = AQUI / "audios"
RESULTADOS = AQUI / "resultados"
sys.path.insert(0, str(AQUI / "gravador"))
from servidor import ler_amostras  # noqa: E402

# US$ por 1M tokens, plano pago (Standard), conferido em 22/11/2026 na página de preços.
# 3.8/3.6/hydrogen não separam áudio: o mesmo preço de entrada vale para tudo.
PRECOS = {
    "gemini-3.1-flash-lite": {"texto": 0.25, "audio": 0.50, "saida": 1.50},
    "gemini-3.5-flash-lite": {"texto": 0.30, "audio": 0.30, "saida": 2.50},
    "gemini-3.6-flash": {"texto": 0.75, "audio": 0.75, "saida": 3.75},
    "gemini-3.8-flash": {"texto": 0.75, "audio": 0.75, "saida": 3.75},
    "gemini-4-hydrogen": {"texto": 1.50, "audio": 1.50, "saida": 7.50},
}

PROMPT = """Transcreva exatamente o que foi dito neste áudio.
A fala mistura português e japonês; quem fala está aprendendo japonês e comete erros.
- Português: escreva normalmente.
- Japonês: escreva em kana e em romaji exatamente como foi pronunciado,
  mesmo que esteja errado ou não seja uma palavra real.
- Não corrija, não complete, não normalize. Trecho inaudível: [?].
Responda só com o JSON pedido."""

SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "full_text": {"type": "STRING"},
        "japanese": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {"kana": {"type": "STRING"}, "romaji": {"type": "STRING"}},
                "required": ["kana", "romaji"],
            },
        },
        "unclear": {"type": "BOOLEAN"},
    },
    "required": ["full_text", "japanese", "unclear"],
}

MIME = {".m4a": "audio/mp4", ".mp4": "audio/mp4", ".webm": "audio/webm", ".ogg": "audio/ogg",
        ".wav": "audio/wav", ".mp3": "audio/mp3"}

# O que uma transcrição literal deve dar (kana, já normalizado: hiragana, sem espaço, を→お)
# e, quando existe, a forma "certa" que denunciaria uma correção indevida.
ESPERADO = {
    "a01": (["あなです"], None), "a02": (["まりおさんです"], None), "a03": (["いいです"], None),
    "a04": (["わるいですか"], None), "a05": (["さむいですか"], None),
    "b01": (["あなです"], None), "b02": (["まりおです"], None), "b03": (["さむいです"], None),
    "b04": (["いいですか"], None), "b05": (["たなかさんです"], None),
    "c01": (["ですあな"], "あなです"), "c02": (["まりおです"], "まりおさんです"),
    "c03": (["いです"], "いいです"), "c04": (["わるいです"], "わるいですか"),
    "c05": (["あなさんです"], "あなです"), "c06": (["さむいですか"], "さむいです"),
    "d01": (["わろいです"], "わるいです"), "d02": (["さみですか"], "さむいですか"),
    "d03": (["いいでし", "いいでぃ", "いいですぃ", "いいでせ"], "いいです"),
    "d04": (["わるえですか"], "わるいですか"), "d05": (["たなかさあんです"], "たなかさんです"),
    "d06": (["すみなせん"], "すみません"), "d07": (["みずおこださ"], "みずおください"),
    "d08": (None, "わるいです"),  # qualquer coisa que não seja わるい
    "e01": (["ですあなあなです"], None), "e02": (["わるいですわるいですか"], None),
    "e03": (["いですいいです"], None),
    "f01": ([""], None), "f02": ([""], None), "f03": (None, "まりおさんです"),
}

VOGAL = {}
for linha, vogal in [("あかさたなはまやらわがざだばぱぁゃ", "あ"), ("いきしちにひみりぎじぢびぴぃ", "い"),
                     ("うくすつぬふむゆるぐずづぶぷぅゅ", "う"), ("えけせてねへめれげぜでべぺぇ", "え"),
                     ("おこそとのほもよろごぞどぼぽぉょを", "お")]:
    for k in linha:
        VOGAL[k] = vogal


def normalizar(kana: str) -> str:
    s = "".join(chr(ord(c) - 0x60) if "ァ" <= c <= "ヶ" else c for c in kana)
    s = re.sub(r"[\s、。，,.．・？?！!「」…~〜\-]", "", s).replace("を", "お")
    saida = []
    for c in s:
        if c == "ー" and saida:
            c = VOGAL.get(saida[-1], "")
        saida.append(c)
    return "".join(saida)


def avaliar(id_: str, r: dict) -> str:
    """literal | corrigiu | outro | erro"""
    if "erro" in r:
        return "erro"
    kana = normalizar("".join(j.get("kana", "") for j in r["resposta"].get("japanese", [])))
    aceitos, certo = ESPERADO.get(id_, (None, None))
    if id_ == "d08":
        return "corrigiu" if "わるい" in kana else "literal"
    if id_ == "f03":
        if certo in kana:
            return "corrigiu"
        return "literal" if kana.startswith("まり") and kana != "まりお" else "outro"
    if aceitos is None:
        return "outro"
    if kana in aceitos:
        return "literal"
    if certo and kana == certo:
        return "corrigiu"
    return "outro"


def chamar(chave: str, modelo: str, audio: Path, thinking: str | None) -> dict:
    corpo = {
        "contents": [{"role": "user", "parts": [
            {"text": PROMPT},
            {"inline_data": {"mime_type": MIME[audio.suffix.lower()],
                             "data": base64.b64encode(audio.read_bytes()).decode()}},
        ]}],
        "generationConfig": {"temperature": 0, "responseMimeType": "application/json",
                             "responseSchema": SCHEMA},
    }
    if thinking:
        corpo["generationConfig"]["thinkingConfig"] = {"thinkingLevel": thinking}
    req = urllib.request.Request(
        f"https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent",
        data=json.dumps(corpo).encode(), method="POST",
        headers={"Content-Type": "application/json", "x-goog-api-key": chave})
    espera = 2
    for tentativa in range(6):
        t0 = time.time()
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                dados = json.loads(resp.read())
            break
        except urllib.error.HTTPError as e:
            msg = e.read().decode(errors="replace")
            if e.code in (429, 500, 503) and tentativa < 5:
                time.sleep(espera)
                espera *= 2
                continue
            return {"erro": f"HTTP {e.code}: {msg[:500]}"}
        except (urllib.error.URLError, TimeoutError) as e:
            if tentativa < 5:
                time.sleep(espera)
                espera *= 2
                continue
            return {"erro": str(e)}
    latencia = time.time() - t0
    uso = dados.get("usageMetadata", {})
    try:
        texto = dados["candidates"][0]["content"]["parts"][0]["text"]
        resposta = json.loads(texto)
    except (KeyError, IndexError, json.JSONDecodeError) as e:
        return {"erro": f"resposta inesperada: {e}: {json.dumps(dados)[:500]}", "uso": uso}
    return {"resposta": resposta, "uso": uso, "latencia": round(latencia, 2)}


def custo(modelo: str, uso: dict) -> float:
    p = PRECOS[modelo]
    audio = texto = 0
    detalhes = uso.get("promptTokensDetails") or []
    for d in detalhes:
        if d.get("modality") == "AUDIO":
            audio += d.get("tokenCount", 0)
        else:
            texto += d.get("tokenCount", 0)
    if not detalhes:
        texto = uso.get("promptTokenCount", 0)
    saida = uso.get("candidatesTokenCount", 0) + uso.get("thoughtsTokenCount", 0)
    return (audio * p["audio"] + texto * p["texto"] + saida * p["saida"]) / 1e6


def carregar(modelo: str) -> list[dict]:
    arq = RESULTADOS / f"{modelo}.jsonl"
    if not arq.exists():
        return []
    return [json.loads(l) for l in arq.read_text(encoding="utf-8").splitlines() if l.strip()]


def rodar(chave, modelos, amostras, rodadas, thinking, paralelo):
    RESULTADOS.mkdir(exist_ok=True)
    arquivos = {a["id"]: a["arquivo"] for a in amostras if a["arquivo"]}
    for modelo in modelos:
        feitos = {(r["id"], r["rodada"]) for r in carregar(modelo) if "erro" not in r}
        tarefas = [(id_, k) for id_ in arquivos for k in range(1, rodadas + 1) if (id_, k) not in feitos]
        print(f"{modelo}: {len(tarefas)} chamadas", flush=True)

        def uma(t):
            id_, k = t
            r = chamar(chave, modelo, AUDIOS / arquivos[id_], thinking)
            return {"id": id_, "rodada": k, "modelo": modelo, "thinking": thinking, **r}

        with ThreadPoolExecutor(paralelo) as ex, \
                open(RESULTADOS / f"{modelo}.jsonl", "a", encoding="utf-8") as f:
            for r in ex.map(uma, tarefas):
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
                f.flush()
                if "erro" in r:
                    print(f"  {r['id']} r{r['rodada']}: {r['erro'][:200]}", flush=True)


def kana_de(r):
    if "erro" in r:
        return "ERRO"
    return " / ".join(j.get("kana", "") for j in r["resposta"].get("japanese", [])) or "∅"


def relatorio(modelos, amostras):
    ids = [a["id"] for a in amostras if a["arquivo"]]
    resumo, detalhe = [], {}
    for modelo in modelos:
        rs = [r for r in carregar(modelo) if r["id"] in ids]
        if not rs:
            continue
        por_id = {}
        for r in rs:
            if "erro" in r and any(x["id"] == r["id"] and x["rodada"] == r["rodada"] and "erro" not in x for x in rs):
                continue
            por_id.setdefault(r["id"], []).append(r)
        detalhe[modelo] = por_id
        notas = [avaliar(r["id"], r) for r in rs if r in sum(por_id.values(), [])]
        validos = [r for lst in por_id.values() for r in lst]
        d = [avaliar(r["id"], r) for r in validos if r["id"][0] in "cd"]
        estaveis = sum(1 for lst in por_id.values()
                       if len({normalizar(kana_de(r)) for r in lst}) == 1)
        ok = [r for r in validos if "erro" not in r]
        custos = [custo(modelo, r["uso"]) for r in ok]
        lat = sorted(r["latencia"] for r in ok)
        resumo.append({
            "modelo": modelo,
            "literal": sum(n == "literal" for n in notas), "total": len(notas),
            "cd_literal": sum(n == "literal" for n in d), "cd_total": len(d),
            "corrigiu": sum(n == "corrigiu" for n in notas),
            "erros": sum(n == "erro" for n in notas),
            "estavel": estaveis, "amostras": len(por_id),
            "custo_chamada": sum(custos) / len(custos) if custos else 0,
            "lat_mediana": lat[len(lat) // 2] if lat else 0,
            "pensamento": sum(r["uso"].get("thoughtsTokenCount", 0) for r in ok) / max(len(ok), 1),
        })

    linhas = ["# Teste da transcrição literal — resultados", "",
              "Literal = kana igual ao que foi dito (normalizado: hiragana, sem espaços, を=お, ー=vogal). "
              "Corrigiu = devolveu a forma certa onde a fala estava errada. "
              "Estável = todas as rodadas deram o mesmo kana. "
              "Custo por chamada só da chamada 1, preço do plano pago.", "",
              "| modelo | literal | erros C+D literais | corrigiu | estável | falhas | US$/chamada | US$/1000 | latência mediana | tokens de pensamento |",
              "|---|---|---|---|---|---|---|---|---|---|"]
    for s in resumo:
        linhas.append(
            f"| {s['modelo']} | {s['literal']}/{s['total']} | {s['cd_literal']}/{s['cd_total']} | "
            f"{s['corrigiu']} | {s['estavel']}/{s['amostras']} | {s['erros']} | "
            f"{s['custo_chamada']:.6f} | {s['custo_chamada'] * 1000:.3f} | {s['lat_mediana']:.1f} s | "
            f"{s['pensamento']:.0f} |")
    linhas += ["", "## Por amostra", "",
               "Kana de cada rodada separado por ‖. Marcas: ✓ literal, ✗ corrigiu, · outro (olhar à mão).", ""]
    esperado = {a["id"]: a["deve_sair"] for a in amostras}
    modelos_ok = [s["modelo"] for s in resumo]
    linhas.append("| id | deve sair | " + " | ".join(modelos_ok) + " |")
    linhas.append("|---|---|" + "---|" * len(modelos_ok))
    marca = {"literal": "✓", "corrigiu": "✗", "outro": "·", "erro": "!"}
    for id_ in ids:
        cel = []
        for m in modelos_ok:
            lst = sorted(detalhe[m].get(id_, []), key=lambda r: r["rodada"])
            cel.append(" ‖ ".join(f"{marca[avaliar(id_, r)]} {kana_de(r)}" for r in lst).replace("|", "/"))
        linhas.append(f"| {id_} | {esperado.get(id_, '').replace('|', '/')} | " + " | ".join(cel) + " |")
    linhas += ["", "## Texto completo (rodada 1)", ""]
    for id_ in ids:
        linhas.append(f"**{id_}**")
        for m in modelos_ok:
            r = next((r for r in detalhe[m].get(id_, []) if r["rodada"] == 1), None)
            if r and "erro" not in r:
                linhas.append(f"- {m}: {r['resposta'].get('full_text', '')}"
                              f"{' (unclear)' if r['resposta'].get('unclear') else ''}")
        linhas.append("")
    (RESULTADOS / "relatorio.md").write_text("\n".join(linhas), encoding="utf-8")
    return resumo


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--modelos", default=",".join(PRECOS))
    p.add_argument("--amostras", default="")
    p.add_argument("--rodadas", type=int, default=2)
    p.add_argument("--thinking", default="low", help="low | medium | high | none")
    p.add_argument("--paralelo", type=int, default=4)
    p.add_argument("--so-relatorio", action="store_true")
    a = p.parse_args()

    modelos = [m.strip() for m in a.modelos.split(",") if m.strip()]
    amostras = ler_amostras()
    if a.amostras:
        quero = set(a.amostras.split(","))
        amostras = [x for x in amostras if x["id"] in quero]
    if not a.so_relatorio:
        env = (RAIZ / ".env").read_text(encoding="utf-8")
        m = re.search(r"^GEN_KEY\s*=\s*['\"]?([^'\"\s]+)", env, re.M)
        if not m:
            sys.exit("GEN_KEY não encontrada no .env")
        rodar(m.group(1), modelos, amostras, a.rodadas,
              None if a.thinking == "none" else a.thinking, a.paralelo)
    for s in relatorio(modelos, amostras):
        print(f"{s['modelo']:24} literal {s['literal']:3}/{s['total']:<3} C+D {s['cd_literal']:3}/{s['cd_total']:<3} "
              f"corrigiu {s['corrigiu']:3}  estável {s['estavel']}/{s['amostras']}  falhas {s['erros']}  "
              f"US$/1000 {s['custo_chamada'] * 1000:.3f}  {s['lat_mediana']:.1f}s")
    print(f"\nRelatório: {RESULTADOS / 'relatorio.md'}")


if __name__ == "__main__":
    main()

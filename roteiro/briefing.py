#!/usr/bin/env python3
"""Monta o briefing de uma lição para o agente criador de lições.

Uso: python roteiro/briefing.py 02            # imprime em markdown
     python roteiro/briefing.py 02 -o arq.md  # grava num arquivo

Junta tudo o que o agente precisa saber para escrever roteiro/licao-NN.yaml:
a entrada do plano, os conceitos (novos com ficha completa, revisitados, antecipados),
o que o aluno já sabe, o vocabulário disponível, os nomes fixos, a lição anterior,
os erros reais dos registros do app, onde está a faixa correspondente da aula-teste
e as regras do gerador (regras-do-gerador.md, inteiro).
"""
import argparse
import json
import re
import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
CHECK = {"grammar": "estrutura (pode ser focus)", "culture": "estrutura (pode ser focus)",
         "vocab": "palavra (comparação tolerante; pode ser focus)", "sound": "SOM: nunca focus, só model e eco",
         "method": "método"}


def load(name):
    return yaml.safe_load((HERE / name).read_text(encoding="utf-8"))


def concept_card(c, full=True):
    lines = [f"- **{c['id']}** ({c['kind']} → {CHECK.get(c['kind'], c['kind'])}; {c['status']}): {c['summary']}"]
    if full:
        if c.get("requires"):
            lines.append(f"  - exige: {', '.join(c['requires'])}")
        for i in c.get("imports", []):
            lines.append(f"  - o português ajuda: {i}")
        for p in c.get("pitfalls", []):
            lines.append(f"  - o português atrapalha: {p}")
    return "\n".join(lines)


def lesson_summary(lesson):
    out = [f"Lição {lesson['lesson']} v{lesson['version']}: {lesson['title']}"]
    for st in lesson["steps"]:
        if st["type"] == "elicit":
            prompt = " ".join(s.get("pt", s.get("ja", "")) for s in st["prompt"])
            exp = " | ".join(st.get("expect", [])) or st.get("expect_meaning", "")
            out.append(f"  - {st['id']} ({st['mode']}, load {st['load']}): {prompt} → {exp}")
    return "\n".join(out)


def real_errors():
    """Tentativas erradas ou com erro previsto nos registros do app (app/sessoes/*/session.jsonl)."""
    rows = []
    for f in sorted((ROOT / "app" / "sessoes").glob("*/session.jsonl")):
        lesson = None
        for line in f.read_text(encoding="utf-8").splitlines():
            try:
                e = json.loads(line)
            except json.JSONDecodeError:
                continue
            if e.get("type") == "header":
                lesson = e.get("lesson")
            if e.get("type") in ("attempt", "retry") and (e.get("verdict") in ("known_error", "wrong") or e.get("ok") is False):
                t = e.get("transcript") or {}
                kana = " / ".join(j.get("kana", "") for j in t.get("japanese", []))
                ev = e.get("evaluation") or {}
                why = "; ".join(x.get("note_pt", "") for x in ev.get("errors", []))
                rows.append(f"  - lição {lesson} {e.get('step')} ({e['type']}): disse «{t.get('full_text', '')}» [{kana}]"
                            + (f" — IA: {why}" if why else ""))
    return rows


def track_hint(source):
    txt = ROOT / "referencias" / "LT-japones-aula-teste-faixas-1-8.txt"
    if not source or not txt.exists():
        return None
    marks = [(i + 1, l.strip()) for i, l in enumerate(txt.read_text(encoding="utf-8").splitlines())
             if re.search(r"\btrack (number )?(one|two|three|four|five|six|seven|eight|\d)\b", l, re.I)]
    found = ", ".join(f"linha {n}: «{t[:40]}»" for n, t in marks)
    return (f"Fonte no plano: {source}. A aula-teste (base inglês) está em `referencias/LT-japones-aula-teste-faixas-1-8.txt` "
            f"(legenda automática, nem toda faixa é anunciada). Marcas de faixa achadas: {found or 'nenhuma'}. "
            "Use como inspiração de sequência e exemplos, refeita para quem fala português; não traduza.")


def build(n: str) -> str:
    course, plan = load("curso.yaml"), load("plano.yaml")
    concepts = {c["id"]: c for c in course["concepts"]}
    order = [l["lesson"] for l in plan["lessons"]]
    if n not in order:
        sys.exit(f"A lição {n} ainda não está no plano.yaml (o plano vai até a {order[-1]}). Antes de escrever a lição, "
                 "planeje o bloco dela a partir do roteiro/curriculo.yaml: estruturas propostas viram conceitos no "
                 "curso.yaml e as lições do bloco entram no plano.yaml; depois rode o validador.")
    entry = next(l for l in plan["lessons"] if l["lesson"] == n)
    before = order[:order.index(n)]
    known = [c for l in plan["lessons"] if l["lesson"] in before for c in l["introduces"]]
    introduced_in = {c: l["lesson"] for l in plan["lessons"] for c in l["introduces"]}
    available_vocab = [v for v in course.get("vocab", []) if v["id"] in set(known) | set(entry["introduces"])]

    out = [f"# Briefing — lição {n}: {entry['title']}", "",
           f"Escreva `roteiro/licao-{n}.yaml` (version: 1) no formato de `roteiro/licao-01.yaml` e do `roteiro/roteiro.schema.json`.", ""]

    cur_file = HERE / "curriculo.yaml"
    if cur_file.exists():
        cur = yaml.safe_load(cur_file.read_text(encoding="utf-8"))

        def in_block(b):
            a, z = (int(x) for x in re.split(r"[–-]", b["lessons"]))
            return a <= int(n) <= z

        blocks = cur["blocks"]
        bi = next((i for i, b in enumerate(blocks) if in_block(b)), None)
        if bi is not None:
            b = blocks[bi]
            out += ["## Onde esta lição está no curso (curriculo.yaml)", "",
                    f"Objetivo do curso: {cur['goal'].strip()}", "",
                    f"Bloco {b['id']} (lições {b['lessons']}), \"{b['title']}\": {b['goal'].strip()}",
                    f"Pico do bloco: {b.get('peak', '—')}"]
            if bi + 1 < len(blocks):
                nb = blocks[bi + 1]
                out.append(f"Depois vem o bloco {nb['id']}, \"{nb['title']}\": prepare o terreno sem antecipar o que não está no plano.")
            out.append("")

    out += ["## Entrada do plano", "",
            f"- introduz (nesta ordem): {', '.join(entry['introduces'])}",
            f"- revisita: {', '.join(entry['reviews']) or '—'}",
            f"- antecipa: {', '.join(entry.get('foreshadows', [])) or '—'}",
            f"- pico: {entry['peak']['pt']} → {entry['peak']['ja']}",
            f"- abertura (recuperar de antes): {entry.get('open', '—')}"]
    for f in entry.get("from_pt", []):
        out.append(f"- do português: {f}")
    out.append("")

    out += ["## Conceitos novos (ficha completa)", ""] + [concept_card(concepts[c]) for c in entry["introduces"]] + [""]
    out += ["## Conceitos revisitados", ""] + [
        f"{concept_card(concepts[c], full=False)} — entrou na lição {introduced_in.get(c, '?')}" for c in entry["reviews"]] + [""]
    if entry.get("foreshadows"):
        out += ["## Antecipados (mencionar de passagem, sem ensinar)", ""] + [
            concept_card(concepts[c], full=False) for c in entry["foreshadows"]] + [""]

    out += ["## O que o aluno já sabe (pode usar em qualquer passo)", "",
            ", ".join(known) or "nada: é a primeira lição", "",
            "Qualquer outra coisa só depois de ser introduzida nesta lição. Na dúvida, não use.", ""]

    out += ["## Vocabulário disponível (curso.yaml)", ""]
    for v in available_vocab:
        extra = "; ".join(filter(None, [v.get("contrast"), "; ".join(v.get("connections", []))]))
        out.append(f"- {v['ja']} ({v.get('romaji', '')}): {v['pt']}" + (f" — {extra}" if extra else ""))
    out.append("")

    out += ["## Nomes fixos (terms): use exatamente estas palavras", ""] + [
        f"- {t['pt']} = {t['for']}" for t in course.get("terms", [])] + [""]

    prev_file = HERE / f"licao-{before[-1]}.yaml" if before else None
    if prev_file and prev_file.exists():
        out += ["## Lição anterior (o que o aluno praticou por último)", "", lesson_summary(yaml.safe_load(prev_file.read_text(encoding="utf-8"))), ""]
    elif before:
        out += ["## Lição anterior", "", f"`licao-{before[-1]}.yaml` ainda não existe: siga o plano.", ""]

    import registro
    reg = registro.build(course, plan, [yaml.safe_load(f.read_text(encoding="utf-8"))
                                        for f in sorted(HERE.glob("licao-*.yaml")) if f.stem < f"licao-{n}"])
    out += ["## Registro do curso: o que as lições já usaram de fato (registro.py)", ""]
    used = [f"{it.split(':', 1)[1]} (estreia {rec['intro']:02d}, última vez {rec['last']:02d})"
            for it, rec in reg["items"].items() if rec["intro"] and rec["last"]]
    out.append("Já usados: " + (", ".join(used) or "nada ainda"))
    due = registro.due(reg, int(n))
    out += ["", "Vencidos (há mais de 3 lições sem aparecer): retome com naturalidade, de preferência na abertura ou "
            "como peça de frases novas: " + (", ".join(due) or "nenhum"), ""]

    errs = real_errors()
    out += ["## Erros reais dos registros do app", ""]
    out += (["Viram `known_errors` quando o mesmo conceito aparece nesta lição. Cuidado: alguns são erro da transcrição, "
             "não do aluno (ex.: さみ por さむい); diferença só de som (vogal, duração, っ) nunca vira `known_error`. "
             "Comentários da IA podem estar errados (ex.: pedir か numa frase que não é pergunta).", ""]
            + list(dict.fromkeys(errs))) if errs else ["Nenhum registro ainda."]
    out.append("")

    hint = track_hint(entry.get("source"))
    if hint:
        out += ["## Fonte", "", hint,
                "Manual do método: `referencias/Thinking-Method-Guidebook.txt` (parte 1 nas linhas 40–119, parte 2 em 120–150, "
                "turco, língua sem parentesco, em 346–392).", ""]

    out += ["---", "", (HERE / "regras-do-gerador.md").read_text(encoding="utf-8")]
    return "\n".join(out)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("lesson", help="número da lição, ex.: 02")
    p.add_argument("-o", "--out")
    a = p.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    text = build(a.lesson.zfill(2))
    if a.out:
        Path(a.out).write_text(text, encoding="utf-8")
        print(f"briefing gravado em {a.out}")
    else:
        sys.stdout.reconfigure(encoding="utf-8")
        print(text)


if __name__ == "__main__":
    main()

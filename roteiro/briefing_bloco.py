#!/usr/bin/env python3
"""Monta o briefing para planejar um bloco do currículo (agente planejador-de-bloco).

Uso: python roteiro/briefing_bloco.py b02            # imprime em markdown
     python roteiro/briefing_bloco.py b02 -o arq.md

Junta: o bloco no currículo (objetivo, estruturas propostas, pico) e os vizinhos, o objetivo e os
princípios do curso, as lições que o plano já tem, os conceitos pendentes (introduzidos e ainda não
revisitados no plano), o que está vencido no registro do curso, o orçamento de vocabulário, exemplos
de formato e as regras do planejador (regras-do-planejador.md, inteiro).
"""
import argparse
import re
import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent


def load(name):
    return yaml.safe_load((HERE / name).read_text(encoding="utf-8"))


def span(b):
    a, z = (int(x) for x in re.split(r"[–-]", b["lessons"]))
    return a, z


def build(block_id: str) -> str:
    cur, plan, course = load("curriculo.yaml"), load("plano.yaml"), load("curso.yaml")
    blocks = cur["blocks"]
    bi = next((i for i, b in enumerate(blocks) if b["id"] == block_id), None)
    if bi is None:
        sys.exit(f"bloco {block_id} não existe no curriculo.yaml ({', '.join(b['id'] for b in blocks)})")
    b = blocks[bi]
    a, z = span(b)
    if b["status"] == "planejado":
        sys.exit(f"o bloco {block_id} já está planejado (lições {b['lessons']} no plano.yaml). "
                 "Replanejar um bloco é decisão do aluno: mude o status para esboço antes, de propósito.")
    planned = [int(l["lesson"]) for l in plan["lessons"]]
    if planned and a != max(planned) + 1:
        sys.exit(f"o plano vai até a lição {max(planned):02d}; o bloco {block_id} começa na {a:02d}. "
                 "Planeje os blocos em ordem (o anterior primeiro).")

    concepts = {c["id"]: c for c in course["concepts"]}
    intro = {c: l["lesson"] for l in plan["lessons"] for c in l["introduces"]}
    reviewed_after = {}
    for l in plan["lessons"]:
        for c in l["reviews"]:
            reviewed_after.setdefault(c, []).append(l["lesson"])
    pending = [c for c, les in intro.items() if not any(r > les for r in reviewed_after.get(c, []))]

    out = [f"# Briefing — planejar o bloco {b['id']} (lições {b['lessons']}): {b['title']}", "",
           f"Escreva {z - a + 1} lições no `plano.yaml` (lições {a:02d} a {z:02d}), os conceitos e o vocabulário delas no "
           "`curso.yaml`, atualize o bloco no `curriculo.yaml` e escreva `roteiro/planos/" + b["id"] + ".md`.", ""]

    out += ["## O bloco no currículo", "",
            f"Objetivo: {b['goal'].strip()}", f"Pico do bloco: {b.get('peak', '—')}", ""]
    if b.get("propose"):
        out += ["Estruturas propostas (viram conceitos; pode dividir ou juntar com motivo):"]
        out += [f"- `{p['id']}`: {p['summary']}" + ("  ⚠ já existe no curso.yaml" if p["id"] in concepts else "")
                for p in b["propose"]]
        out.append("")
    if b.get("revisits"):
        out += ["Conceitos de antes que o bloco aprofunda (revisits): " + ", ".join(b["revisits"]), ""]
    for f in b.get("from_pt", []):
        out.append(f"- do português: {f}")
    out.append("")

    out += ["## O curso", "", f"Objetivo: {cur['goal'].strip()}", ""]
    out += [f"- {p}" for p in cur.get("principles", [])]
    out += [""] + [f"- fio `{t['id']}`: {t['summary']}" for t in cur.get("threads", [])] + [""]
    if bi > 0:
        pb = blocks[bi - 1]
        out += [f"Bloco anterior, {pb['id']} \"{pb['title']}\": {pb['goal'].strip()}"]
    if bi + 1 < len(blocks):
        nb = blocks[bi + 1]
        out += [f"Bloco seguinte, {nb['id']} \"{nb['title']}\" (não antecipe; só deixe o terreno pronto): {nb['goal'].strip()}"]
    out.append("")

    out += ["## O plano até agora (plano.yaml)", ""]
    for l in plan["lessons"]:
        out.append(f"- {l['lesson']} {l['title']}: introduz {', '.join(l['introduces'])}")
    out += ["", "## Conceitos pendentes (introduzidos e ainda não revisitados depois)", "",
            "Precisam entrar em `reviews` das lições do bloco (regra 14), de preferência cedo:", ""]
    out += [f"- {c} (lição {intro[c]}): {concepts[c]['summary']}" for c in pending if c in concepts] or ["- nenhum"]
    out.append("")

    import registro
    lessons = [yaml.safe_load(f.read_text(encoding="utf-8")) for f in sorted(HERE.glob("licao-*.yaml"))]
    reg = registro.build(course, plan, lessons)
    out += ["## Registro do curso (lições escritas de fato)", "",
            f"Lições escritas: {', '.join(l['lesson'] for l in lessons) or 'nenhuma'}. "
            "Lições do plano ainda sem arquivo serão escritas antes do bloco; o registro só enxerga as escritas.", ""]
    written = {int(l["lesson"]) for l in lessons}
    missing = [n for n in range(1, a) if n not in written]
    if missing:
        out += [f"Vencidos: só dá para calcular quando as lições {missing[0]:02d}–{missing[-1]:02d} existirem (o registro "
                "veria itens como esquecidos só porque as lições ainda não foram escritas). Use os pendentes do plano acima.", ""]
    else:
        due = registro.due(reg, a)
        out += ["Vencidos para a lição " + f"{a:02d}: " + (", ".join(due) or "nenhum"), ""]

    n_vocab = len(course.get("vocab", []))
    target = cur.get("size", {}).get("vocabulary", "300–400")
    remaining_blocks = len(blocks) - bi
    out += ["## Vocabulário", "",
            f"O curso.yaml tem {n_vocab} palavras. Meta do curso: {target}. Faltam {remaining_blocks} blocos (incluindo este): "
            f"com 350 palavras no total, o orçamento é de uns {max(0, (350 - n_vocab) // max(1, remaining_blocks))} palavras novas por bloco.",
            "Palavras que já existem: " + ", ".join(f"{v['ja']} ({v['pt']})" for v in course.get("vocab", [])), ""]

    out += ["## Exemplos de formato", "", "Lição no plano.yaml:", "```yaml",
            yaml.safe_dump([plan["lessons"][min(4, len(plan["lessons"]) - 1)]], allow_unicode=True, sort_keys=False).strip(),
            "```", "", "Conceito no curso.yaml:", "```yaml",
            yaml.safe_dump([concepts.get("ka") or next(iter(concepts.values()))], allow_unicode=True, sort_keys=False).strip(),
            "```", "", "Vocabulário no curso.yaml:", "```yaml",
            yaml.safe_dump([course["vocab"][1]], allow_unicode=True, sort_keys=False, default_flow_style=True).strip(), "```", ""]

    out += ["Conceitos existentes (ids e tipo), para `requires` e para não duplicar:", "",
            ", ".join(f"{c['id']} ({c['kind']})" for c in course["concepts"]), ""]

    out += ["---", "", (HERE / "regras-do-planejador.md").read_text(encoding="utf-8")]
    return "\n".join(out)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("block", help="id do bloco, ex.: b02")
    p.add_argument("-o", "--out")
    a = p.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    text = build(a.block)
    if a.out:
        Path(a.out).write_text(text, encoding="utf-8")
        print(f"briefing gravado em {a.out}")
    else:
        print(text)


if __name__ == "__main__":
    main()

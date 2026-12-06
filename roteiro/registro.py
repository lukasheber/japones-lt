#!/usr/bin/env python3
"""Registro do curso: o que cada lição usa de fato, calculado dos arquivos das lições.

    python roteiro/registro.py                 # resumo e problemas
    python roteiro/registro.py --due 03        # o que está vencido para a lição 03
    python roteiro/registro.py --json          # grava roteiro/registro.json

O validador confere o que a lição DECLARA (concepts.uses). O registro confere o que ela USA:
cada palavra japonesa que aparece nas respostas (expect), nas falas da voz nativa e nas menções
do tutor é reconhecida pelo vocabulário (`vocab`), pelas formas dos conceitos (`forms`) e pelos
nomes próprios (`names`) do curso.yaml, e ganha uma data de estreia (a lição que o plano diz que
a introduz). Também contam como uso: os conceitos que o passo declara (concepts.new/uses), para
que conceitos sem `forms` não fiquem invisíveis; e peças de 2+ kana no fim de uma palavra maior
(ます em たべます, もの em のみもの). Forma compartilhada por vários conceitos (と, が, いった)
conta só para os que o passo declara. Daí saem as regras 18–20 do validador:

  18 (erro)  palavra usada numa resposta ou fala nativa antes da lição que a introduz
  19 (aviso) trecho em kana que o curso não conhece (falta no vocab, nas forms ou nos names)
  20 (aviso) item introduzido que ficou mais de GAP lições sem aparecer
"""
import argparse
import json
import re
import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
GAP = 3  # lições sem aparecer até um item ficar "vencido"
KANA = re.compile(r"[぀-ヿー]+")


def hira(s: str) -> str:
    return "".join(chr(ord(c) - 0x60) if "ァ" <= c <= "ヶ" else c for c in s)


def first_form(pattern: str) -> list[str]:
    """Todas as formas de um padrão ( ) e [a|b], sem espaços (import local para não depender do validador)."""
    import itertools
    tokens = re.findall(r"\(\[[^\]]*\]\)|\([^)]*\)|\[[^\]]*\]|[^\[\(]+", pattern)
    choices = []
    for t in tokens:
        if t.startswith("(["):
            choices.append([""] + t[2:-2].split("|"))
        elif t.startswith("("):
            choices.append(["", t[1:-1]])
        elif t.startswith("["):
            choices.append(t[1:-1].split("|"))
        else:
            choices.append([t])
    return sorted({"".join(c).replace(" ", "") for c in itertools.product(*choices)})


class Lexicon:
    """forma em hiragana → itens do curso (vocab:id, concept:id, name)."""

    def __init__(self, course: dict, plan: dict):
        self.intro: dict[str, int] = {}
        concept_intro = {c: int(l["lesson"]) for l in plan["lessons"] for c in l["introduces"]}
        self.forms: dict[str, set[str]] = {}

        def add(form: str, item: str):
            f = hira(form.strip())
            if f:
                self.forms.setdefault(f, set()).add(item)

        for c in course["concepts"]:
            for f in c.get("forms", []):
                for part in str(f).split(","):
                    add(part, f"concept:{c['id']}")
            if c["id"] in concept_intro:
                self.intro[f"concept:{c['id']}"] = concept_intro[c["id"]]
        for v in course.get("vocab", []):
            for part in re.split(r"[/,]", v["ja"]):
                add(part, f"vocab:{v['id']}")
            cid = v.get("concept", v["id"])
            if cid in concept_intro:
                self.intro[f"vocab:{v['id']}"] = concept_intro[cid]
        for n in course.get("names", []):
            add(n, "name")
        self.maxlen = max((len(f) for f in self.forms), default=1)

    def inner(self, matched: str) -> set[str]:
        """Itens cuja forma (2+ kana) termina uma forma maior: ます em たべます, もの em のみもの.
        O casamento guloso engole essas peças; aqui elas contam como uso (nunca como estreia)."""
        out = set()
        for L in range(2, len(matched)):
            out |= self.forms.get(matched[-L:], set())
        return out - self.forms.get(matched, set())

    def segment(self, text: str, with_match: bool = False):
        """Casamento guloso pelo mais longo. Devolve (itens achados, trechos desconhecidos);
        com with_match, cada item achado vem como (itens, trecho casado)."""
        found, unknown = [], []
        for run in KANA.findall(text):
            s, i, buf = hira(run), 0, ""
            while i < len(s):
                for L in range(min(self.maxlen, len(s) - i), 0, -1):
                    if s[i:i + L] in self.forms:
                        if buf:
                            unknown.append(buf)
                            buf = ""
                        found.append((self.forms[s[i:i + L]], s[i:i + L]) if with_match else self.forms[s[i:i + L]])
                        i += L
                        break
                else:
                    buf += s[i]
                    i += 1
            if buf:
                unknown.append(buf)
        return found, unknown

    def debut(self, items: set[str]) -> int | None:
        """Estreia de uma forma: a mais cedo entre os itens que ela pode ser (と é com, e, aspas...)."""
        if "name" in items:
            return 0
        ds = [self.intro[i] for i in items if i in self.intro]
        return min(ds) if ds else None


def texts_of(step: dict) -> list[tuple[str, str]]:
    """(onde, texto) de tudo que tem japonês num passo. Erros previstos (heard) ficam de fora: não são uso."""
    out = []

    def segs(where, ss):
        for s in ss or []:
            if "ja" in s:
                out.append((where + ":ja", s["ja"]))
            elif "pt" in s:
                out.append((where + ":mention", s["pt"]))

    segs("say", step.get("say"))
    segs("prompt", step.get("prompt"))
    segs("note", step.get("note"))
    segs("hints", step.get("hints"))
    segs("affirm", step.get("feedback", {}).get("affirm"))
    for ke in step.get("known_errors", []):
        segs("known_error.say", ke.get("say"))
    for sc in step.get("scaffold", []):
        segs("scaffold.prompt", sc["prompt"])
        for e in sc["expect"]:
            for f in first_form(e):
                out.append(("scaffold.expect", f))
    for e in step.get("expect", []) if step.get("answer_lang", "ja") == "ja" else []:
        for f in first_form(e):
            out.append(("expect", f))
    for a in step.get("accept_with_note", []):
        for f in first_form(a["form"]):
            out.append(("accept", f))
    return out


def build(course: dict, plan: dict, lessons: list[dict]) -> dict:
    lex = Lexicon(course, plan)
    concept_new_step = {}
    for les in lessons:
        for st in les["steps"]:
            for c in st.get("concepts", {}).get("new", []):
                concept_new_step[(int(les["lesson"]), f"concept:{c}")] = st["id"]
    items: dict[str, dict] = {}
    problems = []
    for les in sorted(lessons, key=lambda d: d["lesson"]):
        n = int(les["lesson"])
        order = [s["id"] for s in les["steps"]]
        for st in les["steps"]:
            declared = {f"concept:{c}" for k in ("new", "uses") for c in st.get("concepts", {}).get(k, [])}

            def use(it, where):
                rec = items.setdefault(it, {"intro": lex.intro.get(it), "uses": []})
                if [n, st["id"], where] not in rec["uses"]:
                    rec["uses"].append([n, st["id"], where])

            # O que o passo declara conta como uso: assim conceitos sem `forms` (adj-before-noun,
            # no-future...) também aparecem no registro e na regra 20.
            for it in sorted(declared):
                use(it, "declared")
            for where, text in texts_of(st):
                found, unknown = lex.segment(text, with_match=True)
                for its, matched in found:
                    if its == {"name"}:
                        continue
                    debut = lex.debut(its)
                    # Forma compartilhada (と = com, e, aspas; が = ênfase, mas): conta só os conceitos
                    # que o passo declara. Se não declara nenhum deles, conta todos (como antes).
                    concepts = {i for i in its if i.startswith("concept:")}
                    if len(concepts) > 1 and concepts & declared:
                        counted = (its - concepts) | (concepts & declared)
                    else:
                        counted = its
                    for it in counted:
                        use(it, where)
                    if not where.endswith(":mention"):
                        for it in lex.inner(matched):
                            use(it, where + ":inner")
                    strong = not where.endswith(":mention")
                    if debut is not None and debut > n and strong:
                        problems.append(("18", f"lição {les['lesson']} {st['id']}",
                                         f"{'/'.join(sorted(its))} usado em {where} ('{text[:30]}'), mas só entra na lição {debut:02d}"))
                    # na própria lição de estreia: não antes do passo em que o conceito é novo
                    if debut == n and strong:
                        news = [concept_new_step.get((n, i)) for i in its if (n, i) in concept_new_step]
                        if news and all(order.index(st["id"]) < order.index(s) for s in news):
                            problems.append(("18", f"lição {les['lesson']} {st['id']}",
                                             f"{'/'.join(sorted(its))} usado antes do passo {news[0]}, onde é introduzido"))
                for u in unknown:
                    if len(u) >= 1 and u not in ("ー",):
                        problems.append(("19", f"lição {les['lesson']} {st['id']}",
                                         f"'{u}' (em {where}: '{text[:30]}') não está no vocab, nas forms nem nos names do curso.yaml"))
    last = max((int(l["lesson"]) for l in lessons), default=0)
    for it, rec in items.items():
        ls = sorted({u[0] for u in rec["uses"] if not u[2].endswith(":mention")})
        rec["lessons"] = ls
        rec["last"] = ls[-1] if ls else None
        if rec["intro"] and rec["last"] and last - rec["last"] > GAP:
            problems.append(("20", it, f"sem aparecer desde a lição {rec['last']:02d} (última lição: {last:02d})"))
    return {"items": dict(sorted(items.items())), "last_lesson": last, "problems": problems}


def due(reg: dict, lesson: int) -> list[str]:
    """Itens que já estrearam e estão há mais de GAP lições sem aparecer, para a lição `lesson` retomar."""
    out = []
    for it, rec in reg["items"].items():
        if rec["intro"] and rec["intro"] < lesson and rec["last"] and lesson - rec["last"] > GAP:
            out.append(f"{it} (última vez na lição {rec['last']:02d})")
    return out


def load_all():
    course = yaml.safe_load((HERE / "curso.yaml").read_text(encoding="utf-8"))
    plan = yaml.safe_load((HERE / "plano.yaml").read_text(encoding="utf-8"))
    lessons = [yaml.safe_load(p.read_text(encoding="utf-8")) for p in sorted(HERE.glob("licao-*.yaml"))]
    return course, plan, lessons


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--due", help="lição para a qual listar o que está vencido")
    p.add_argument("--json", action="store_true", help="grava roteiro/registro.json")
    a = p.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    reg = build(*load_all())
    if a.json:
        (HERE / "registro.json").write_text(json.dumps({k: v for k, v in reg.items() if k != "problems"},
                                                       ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print("roteiro/registro.json gravado")
    if a.due:
        print("\n".join(due(reg, int(a.due))) or "nada vencido")
        return
    print(f"{len(reg['items'])} itens usados até a lição {reg['last_lesson']:02d}")
    for it, rec in reg["items"].items():
        print(f"  {it:28} estreia {rec['intro'] or '?':>2}  lições {rec['lessons']}")
    for rule, where, msg in reg["problems"]:
        print(f"{'ERRO ' if rule == '18' else 'AVISO'} [{rule}] {where}: {msg}")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Valida curso.yaml e lições contra a spec do roteiro.

Uso: python3 validar.py curso.yaml [plano.yaml] licao-01.yaml [licao-02.yaml ...]

Erros (ERRO) bloqueiam; avisos (AVISO) pedem revisão humana.
Os números das regras seguem a seção "Regras" da spec.
"""
import itertools
import json
import re
import sys
from pathlib import Path

import jsonschema
import yaml

HERE = Path(__file__).parent
MAX_WORDS_SEGMENT = 40
MAX_WORDS_EXPLAIN = 120
MIN_ELICITS_AFTER_NEW = 2
USE_RULE_KINDS = {"grammar", "vocab", "sound"}   # regra 4 vale só para estes
KANJI = re.compile(r"[一-鿿]")  # regra 17
# regra 21: artigo português colado numa menção japonesa que começa com vogal ("a を", "o いった"):
# as duas vogais se fundem na voz do tutor. Escreva "a partícula を", "o verbo いった", "o prefixo お".
ARTIGO_VOGAL = re.compile(r"(?<![\w])(?:a|o|as|os|um|uma|da|do|das|dos|na|no|nas|nos|pela|pelo|à|ao)\s+[あいうえおをアイウエオヲ]",
                          re.IGNORECASE)
SAME_ANSWER_OK = {"consciousness", "reframe"}     # regra 5: mesma resposta de propósito


def expand(pattern):
    """Expande '( )' opcional e '[a|b]' alternativas; remove espaços."""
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
    return {"".join(c).replace(" ", "") for c in itertools.product(*choices)}


def sound_blind(kana):
    """Apaga o que a transcrição não distingue: っ, ー e vogal repetida (いい → い)."""
    s = "".join(chr(ord(c) - 0x60) if "ァ" <= c <= "ヶ" else c for c in kana)
    s = s.replace("っ", "").replace("ー", "")
    return re.sub(r"(.)\1+", r"\1", s)


def words(segments):
    return sum(len(s["pt"].split()) for s in segments if "pt" in s)


class Report:
    def __init__(self):
        self.errors, self.warnings = [], []

    def err(self, where, rule, msg):
        self.errors.append(f"ERRO  [{rule}] {where}: {msg}")

    def warn(self, where, rule, msg):
        self.warnings.append(f"AVISO [{rule}] {where}: {msg}")


def check_lesson(lesson, course, known_before, rep):
    name = f"lição {lesson['lesson']}"
    concepts = {c["id"]: c for c in course["concepts"]}
    taught = set(known_before) | set(lesson.get("requires", []))
    introduced_here = set()
    steps = lesson["steps"]

    for cid in (lesson.get("introduces", []) + lesson.get("reviews", [])
                + lesson.get("foreshadows", []) + lesson.get("requires", [])):
        if cid not in concepts:
            rep.err(name, "2", f"conceito '{cid}' não existe no curso.yaml")

    for i, st in enumerate(steps):
        where = f"{name} {st['id']}"
        c = st.get("concepts", {})
        new, uses = c.get("new", []), c.get("uses", [])

        # Regra 2: nada antes da hora
        for u in uses:
            if u not in taught:
                rep.err(where, "2", f"usa '{u}' antes de ser ensinado")
            if u not in concepts:
                rep.err(where, "2", f"conceito '{u}' não existe no curso.yaml")
        # Regra 3: o novo precisa estar em introduces
        for n in new:
            if n not in lesson.get("introduces", []):
                rep.err(where, "3", f"'{n}' é novo mas não está em introduces")
            introduced_here.add(n)
            taught.add(n)

        # Regra 8: fala curta
        for seg in st.get("say", []) + st.get("prompt", []):
            if "pt" in seg and len(seg["pt"].split()) > MAX_WORDS_SEGMENT:
                rep.err(where, "8", f"segmento com {len(seg['pt'].split())} palavras")
        if st["type"] == "explain" and words(st["say"]) > MAX_WORDS_EXPLAIN:
            rep.err(where, "8", f"explain com {words(st['say'])} palavras")

        # Regra 7: explicação essencial seguida de exemplo
        if st["type"] == "explain" and st.get("info") == "key" and new:
            nxt = steps[i + 1:i + 3]
            ok = any(s["type"] in ("model", "elicit")
                     and (set(new) & set(s.get("concepts", {}).get("uses", [])))
                     for s in nxt)
            if not ok:
                rep.err(where, "7", f"'{new[0]}' introduzido sem exemplo nos dois passos seguintes")

        # Regra 17: duas vozes. O tutor menciona japonês em kana (o TTS pronuncia como um brasileiro
        # que fala japonês); kanji não, porque a leitura fica ambígua para o TTS.
        tutor = [("say", s) for s in st.get("say", [])] + [("prompt", s) for s in st.get("prompt", [])]
        tutor += [("note", s) for s in st.get("note", [])] + [("hints", s) for s in st.get("hints", [])]
        tutor += [("affirm", s) for s in st.get("feedback", {}).get("affirm", [])]
        tutor += [("known_errors.say", s) for ke in st.get("known_errors", []) for s in ke.get("say", [])]
        tutor += [("scaffold.prompt", s) for sc in st.get("scaffold", []) for s in sc["prompt"]]
        tutor += [("after", s) for af in st.get("after", []) for s in af.get("say", [])]
        texts = [(f, s["pt"]) for f, s in tutor if "pt" in s]
        texts += [("context", st["context"])] if st.get("context") else []
        texts += [("accept_with_note", a["note"]) for a in st.get("accept_with_note", [])]
        for f, t in texts:
            if KANJI.search(t):
                rep.err(where, "17", f"{f}: kanji na fala do tutor ('{t[:50]}'); escreva a menção em kana")
            m = ARTIGO_VOGAL.search(t)
            if m:
                rep.err(where, "21", f"{f}: artigo colado em japonês com vogal ('{m.group(0)}'); "
                                     "ponha o nome da peça no meio: a partícula を, o verbo いった, o prefixo お")

        # Regra 15: só se corrige diretamente o que a transcrição consegue ver
        for f in st.get("focus", []):
            if f not in concepts:
                rep.err(where, "15", f"focus '{f}' não existe no curso.yaml")
            elif concepts[f]["kind"] == "sound":
                rep.err(where, "15", f"focus '{f}' é de som: a transcrição não distingue; "
                                     "treinar em passo model e pelo eco")
            elif f not in new and f not in uses:
                rep.err(where, "15", f"focus '{f}' não está em concepts.new nem concepts.uses")

        # Regra 16: erro previsto que só difere em som nunca vai casar
        if st["type"] == "elicit" and st["mode"] != "method":
            certos = {sound_blind(x) for e in st["expect"] for x in expand(e)}
            for ke in st.get("known_errors", []):
                for h in ke["heard"]:
                    if any(sound_blind(x) in certos for x in expand(h)):
                        rep.warn(where, "16", f"known_error '{h}' só difere do expect em duração "
                                              "de vogal ou っ; a transcrição devolve a forma certa")

        if st["type"] == "elicit" and st["mode"] != "method":
            # Regra 12: frase longa tem andaime
            blocks = len(st["expect"][0].split())
            if (st["load"] >= 4 or blocks >= 3) and not st.get("scaffold"):
                rep.err(where, "12", "load alto ou resposta longa sem scaffold")

    # Regra 3: todo introduces aparece como novo
    for cid in lesson.get("introduces", []):
        if cid not in introduced_here:
            rep.err(name, "3", f"'{cid}' está em introduces mas nunca aparece como novo")

    # Regra 4: introduzido é usado
    elicits = [s for s in steps if s["type"] == "elicit"]
    for cid in introduced_here:
        if concepts.get(cid, {}).get("kind") not in USE_RULE_KINDS:
            continue
        n = sum(cid in s.get("concepts", {}).get("uses", []) for s in elicits)
        if n < MIN_ELICITS_AFTER_NEW:
            rep.err(name, "4", f"'{cid}' usado em só {n} elicit(s)")

    # Regra 5: sem repetição seca
    prev = None
    for s in elicits:
        if prev and s["mode"] != "method" and prev["mode"] != "method":
            same_answer = bool(set().union(*map(expand, s["expect"]))
                               & set().union(*map(expand, prev["expect"])))
            if same_answer and not (set(s.get("purpose", [])) & SAME_ANSWER_OK):
                rep.err(f"{name} {s['id']}", "5", f"mesma resposta que {prev['id']}")
            dims = lambda x: (frozenset(x["concepts"].get("uses", [])), x.get("register"),
                              x["mode"], x.get("emphasis"))
            if dims(s) == dims(prev) and same_answer:
                rep.err(f"{name} {s['id']}", "5", f"idêntico a {prev['id']} em tudo")
        prev = s

    # Regra 6: contorno de carga
    loads = [s.get("load", 1) for s in steps]
    run = 0
    for i, l in enumerate(loads):
        run = run + 1 if l >= 4 else 0
        if run > 3:
            rep.err(f"{name} {steps[i]['id']}", "6", "mais de três passos seguidos com load ≥ 4")
        if l >= 4 and not any(x <= 2 for x in loads[i + 1:i + 4]) and i + 1 < len(loads):
            rep.err(f"{name} {steps[i]['id']}", "6", "pico sem alívio (load ≤ 2) nos três passos seguintes")

    # Regra 13: hipóteses
    used = {u for s in steps for u in s.get("concepts", {}).get("uses", [])} | introduced_here
    hyp = sorted(u for u in used if concepts.get(u, {}).get("status") == "hypothesis")
    if hyp:
        rep.warn(name, "13", f"usa conceitos ainda não conferidos com nativo: {', '.join(hyp)}")

    return taught


def check_plan(plan, course, rep):
    """Ordem do plano: requisitos antes, revisão só do que já entrou, tudo volta depois."""
    concepts = {c["id"]: c for c in course["concepts"]}
    seen = set()
    lessons = plan["lessons"]
    for i, les in enumerate(lessons):
        where = f"plano, lição {les['lesson']}"
        for cid in les["introduces"] + les["reviews"] + les.get("foreshadows", []):
            if cid not in concepts:
                rep.err(where, "P1", f"'{cid}' não existe no curso.yaml")
        for cid in les["introduces"]:          # requisitos já vistos (ou antes na mesma lição)
            if cid in seen:
                rep.err(where, "P2", f"'{cid}' já foi introduzido antes")
            for req in concepts.get(cid, {}).get("requires", []):
                if req not in seen:
                    rep.err(where, "P2", f"'{cid}' exige '{req}', que ainda não entrou")
            seen.add(cid)
        for cid in les["reviews"]:
            if cid not in seen or cid in les["introduces"]:
                rep.err(where, "P3", f"revisita '{cid}', que não foi introduzido antes")
        for cid in les.get("foreshadows", []):
            later = {c for l in lessons[i + 1:] for c in l["introduces"]}
            if cid not in later:
                rep.err(where, "P4", f"antecipa '{cid}', que nenhuma lição seguinte introduz")
        if i < len(lessons) - 1:               # regra 14 no nível do plano
            later_reviews = {c for l in lessons[i + 1:] for c in l["reviews"]}
            for cid in les["introduces"]:
                if cid not in later_reviews:
                    rep.err(where, "14", f"'{cid}' nunca volta em reviews depois")
    orphan = sorted(set(concepts) - seen)
    if orphan:
        rep.warn("plano", "P5", f"conceitos do curso que nenhuma lição introduz: {', '.join(orphan)}")


def check_curriculum(cur, plan, course, rep):
    """O mapa do curso bate com o plano e com o curso.yaml?"""
    concepts = {c["id"] for c in course["concepts"]}
    intro = {c: int(l["lesson"]) for l in plan["lessons"] for c in l["introduces"]}
    planned_lessons = {int(l["lesson"]) for l in plan["lessons"]}
    expected_start, seen_props = 1, {}
    for b in cur["blocks"]:
        a, z = (int(x) for x in re.split(r"[–-]", b["lessons"]))
        where = f"currículo {b['id']}"
        if a != expected_start:                                        # C1 blocos contínuos
            rep.err(where, "C1", f"começa na lição {a:02d}, esperado {expected_start:02d} (buraco ou sobreposição)")
        expected_start = z + 1
        in_plan = set(range(a, z + 1)) & planned_lessons
        if b["status"] == "planejado" and in_plan != set(range(a, z + 1)):  # C2 planejado = está no plano
            rep.err(where, "C2", f"marcado como planejado, mas o plano não tem as lições {sorted(set(range(a, z + 1)) - in_plan)}")
        if b["status"] != "planejado" and in_plan:
            rep.warn(where, "C2", f"o plano já tem as lições {sorted(in_plan)}: mude o status para planejado")
        for c in b.get("highlights", []) + b.get("concepts", []):      # C3 conceitos no lugar certo
            if c not in concepts:
                rep.err(where, "C3", f"'{c}' não existe no curso.yaml")
            elif c in intro and not a <= intro[c] <= z:
                rep.err(where, "C3", f"'{c}' é introduzido na lição {intro[c]:02d}, fora do bloco (use revisits)")
        for c in b.get("revisits", []):
            if c not in intro or intro[c] >= a:
                rep.err(where, "C3", f"revisita '{c}', que não foi introduzido antes do bloco")
        for pr in b.get("propose", []):                                # C4 propostas novas e únicas
            if pr["id"] in concepts and b["status"] != "planejado":
                rep.warn(where, "C4", f"'{pr['id']}' já existe no curso.yaml: mova para concepts")
            if pr["id"] in seen_props:
                rep.err(where, "C4", f"'{pr['id']}' já proposto no bloco {seen_props[pr['id']]}")
            seen_props[pr["id"]] = b["id"]
    total = cur.get("size", {}).get("lessons")
    if total and total != expected_start - 1:                           # C5 tamanho
        rep.warn("currículo", "C5", f"size.lessons = {total}, mas os blocos vão até a lição {expected_start - 1:02d}")
    stray = sorted(l for l in planned_lessons if l >= expected_start)
    if stray:
        rep.err("currículo", "C1", f"lições do plano fora de qualquer bloco: {stray}")


def main(paths):
    schema = json.loads((HERE / "roteiro.schema.json").read_text(encoding="utf-8"))
    # Valida contra a parte certa do schema, para mensagens de erro úteis
    sub = lambda name: jsonschema.Draft202012Validator(
        {"$ref": f"#/$defs/{name}", "$defs": schema["$defs"]})
    validators = {"course": sub("course"), "plan": sub("plan"), "lesson": sub("lesson"),
                  "curriculum": sub("curriculum")}
    rep = Report()
    docs = [(p, yaml.safe_load(Path(p).read_text(encoding="utf-8"))) for p in paths]
    kind = lambda d: ("course" if "course" in d else "plan" if "plan" in d
                      else "curriculum" if "curriculum" in d else "lesson")

    for p, d in docs:   # Regra 1: schema
        validator = validators[kind(d)]
        for e in sorted(validator.iter_errors(d), key=lambda e: list(e.path)):
            loc = "/".join(map(str, e.path)) or "(raiz)"
            rep.err(p, "1", f"{loc}: {e.message[:200]}")
    if rep.errors:
        print("\n".join(rep.errors))
        return 1

    courses = [d for _, d in docs if "course" in d]
    lessons = sorted((d for _, d in docs if "lesson" in d and "steps" in d), key=lambda d: d["lesson"])
    if len(courses) != 1:
        print("ERRO  passe exatamente um curso.yaml")
        return 1
    course = courses[0]
    plans = [d for _, d in docs if "plan" in d]
    for d in plans:
        check_plan(d, course, rep)
    for _, d in docs:
        if "curriculum" in d:
            if plans:
                check_curriculum(d, plans[0], course, rep)
            else:
                rep.warn("currículo", "C0", "passe também o plano.yaml para conferir o currículo")

    known = set()
    for les in lessons:
        known = check_lesson(les, course, known, rep)

    # Regra 14: tecer entre lições (só faz sentido com várias lições)
    if len(lessons) > 1:
        for i, les in enumerate(lessons[:-1]):
            later = {r for l in lessons[i + 1:] for r in l.get("reviews", [])}
            for cid in les.get("introduces", []):
                if cid not in later:
                    rep.warn(f"lição {les['lesson']}", "14", f"'{cid}' não volta em reviews depois")

    # Regras 18–20: o que as lições usam de fato (registro do curso)
    if plans and lessons:
        import registro
        for rule, where, msg in registro.build(course, plans[0], lessons)["problems"]:
            (rep.err if rule == "18" else rep.warn)(where, rule, msg)

    print("\n".join(rep.errors + rep.warnings) or "Tudo certo.")
    print(f"\n{len(rep.errors)} erro(s), {len(rep.warnings)} aviso(s).")
    return 1 if rep.errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

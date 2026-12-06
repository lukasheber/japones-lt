"""Servidor do app na rede local (fase 1 do roadmap).

    python app/server.py [--port 8444] [--model gemini-3.1-flash-lite]

- Serve app/public por HTTPS (o navegador só libera o microfone em HTTPS fora do localhost).
- Entrega as lições: GET /api/lessons, GET /api/lesson/01 (YAML do roteiro → JSON).
- Repassa as duas chamadas ao Gemini; a chave (GEN_KEY no .env) nunca sai do PC.
    POST /api/transcribe   corpo = áudio            → chamada 1 (só áudio)
    POST /api/evaluate     corpo = EvaluateRequest  → chamada 2 (só texto)
- Vários alunos ao mesmo tempo, identificados pelo nome (sem senha: é para pessoas próximas).
  Progresso em app/usuarios/<id>.json; comentários em app/usuarios/<id>-comentarios.jsonl.
    POST /api/user         {name}                   → {id, name, progress}
    POST /api/progress     {user, lesson, step, total, done}
    POST /api/feedback     {user, lesson, step, rating, text}
    GET  /api/course                                → blocos do currículo + lições prontas
- Revisão do áudio em lote (página /revisar.html): as falas que a conferência reteve.
    GET  /api/revisao                               → falas retidas, vizinhas e decisões
    GET  /api/revisao/audio?stem=&trecho=fala|contexto
    POST /api/revisao      {stem, decisao: aprovar|rejeitar|"", comentario}
  As decisões só são gravadas (audio-originais/revisar/decisoes.json);
  quem aplica é `python app/tools/lote_audio.py aplicar`.
- Grava o registro: app/sessoes/<data-hora>-<aluno>-licao-NN/session.jsonl + áudios.
    POST /api/session      {lesson, version, user}  → {session}
    POST /api/log?session= um evento JSON
    POST /api/clip?session=&name=   corpo = áudio   → {file}
"""

import argparse
import base64
import datetime
import ipaddress
import json
import re
import socket
import ssl
import sys
import threading
import time
import unicodedata
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

import hashlib
import subprocess

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent / "tools"))
import audio as audio_tools  # noqa: E402  (mesmas funções do script de autoria)

APP = Path(__file__).resolve().parent
ROOT = APP.parent
PUBLIC = APP / "public"
SESSIONS = APP / "sessoes"
USERS = APP / "usuarios"
CERTS = APP / ".certs"
ROTEIRO = ROOT / "roteiro"

TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
         ".css": "text/css; charset=utf-8", ".json": "application/json; charset=utf-8",
         ".map": "application/json", ".m4a": "audio/mp4", ".wav": "audio/wav", ".mp3": "audio/mpeg",
         ".webm": "audio/webm", ".svg": "image/svg+xml", ".png": "image/png", ".ico": "image/x-icon"}
EXT = {"audio/mp4": "m4a", "audio/aac": "m4a", "audio/webm": "webm", "audio/ogg": "ogg",
       "audio/wav": "wav", "audio/mpeg": "mp3"}
GEMINI_MIME = {"m4a": "audio/mp4", "webm": "audio/webm", "ogg": "audio/ogg", "wav": "audio/wav", "mp3": "audio/mp3"}
SAFE = re.compile(r"^[A-Za-z0-9._-]{1,80}$")


def slug(name: str) -> str:
    """Id do aluno a partir do nome: sem acento, minúsculo ("João Pedro" → "joao-pedro")."""
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    return "-".join(re.findall(r"[a-z0-9]+", s))[:30]

# ---------- prompts (CLAUDE.md, "As duas chamadas à IA")

TRANSCRIBE_PROMPT = """Transcreva exatamente o que foi dito neste áudio.
A fala mistura português e japonês; quem fala está aprendendo japonês e comete erros.
- Português: escreva normalmente.
- Japonês: escreva em kana e em romaji exatamente como foi pronunciado,
  mesmo que esteja errado ou não seja uma palavra real.
- Não corrija, não complete, não normalize. Trecho inaudível: [?].
Responda só com o JSON pedido."""

TRANSCRIBE_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "full_text": {"type": "STRING"},
        "japanese": {"type": "ARRAY", "items": {"type": "OBJECT", "properties": {
            "kana": {"type": "STRING"}, "romaji": {"type": "STRING"}}, "required": ["kana", "romaji"]}},
        "unclear": {"type": "BOOLEAN"},
    },
    "required": ["full_text", "japanese", "unclear"],
}

EVALUATE_PROMPT = """Você avalia a resposta falada de um aluno brasileiro, iniciante em japonês, num curso no estilo Language Transfer.
A transcrição abaixo foi feita sem conhecer a resposta esperada; ela pode ter erros de transcrição, principalmente de som.

Pergunta feita ao aluno: {prompt}
Situação: {context}
Registro: {register}
Ênfase: {emphasis}
Foco (o que se corrige diretamente nesta pergunta): {focus}
O que o aluno já aprendeu: {taught}
Resposta esperada ({answer_lang}): {expect}
Erros previstos: {known_errors}

Transcrição da fala do aluno (JSON): {transcript}

Regras:
- A "Resposta esperada" é a referência: não exija nada além dela. A pergunta ao aluno termina em "?" porque é uma pergunta ao aluno; isso NÃO quer dizer que a frase japonesa seja uma pergunta.
- Nunca mencione nem exija algo que não está em "O que o aluno já aprendeu" (ex.: se か não foi ensinado, não fale de か).
- Avalie só a última tentativa: se o aluno se corrigiu, a autocorreção não conta contra.
- Aceite formas equivalentes que o aluno já sabe e que sirvam para a situação.
- Pronúncia não é motivo para errar: vogal longa, っ, r e vogais trocadas podem ser erro da transcrição. Se a estrutura e as palavras estão certas, é "correct". Erro de som nunca é blocking.
- Palavra quase igual à esperada (difere só em vogais, ou numa consoante parecida) e que NÃO é outra palavra que o aluno já aprendeu: trate como erro de transcrição e considere a palavra certa (ex.: esperado さむい, transcrito さみ → certo). Só é erro de vocabulário quando o aluno disse outra palavra que conhece (ex.: いい no lugar de わるい).
- Estrutura conta: partículas, か, さん, です, ordem das palavras, palavra errada.
- Erro fora do foco e que não impede a comunicação: "correct_with_note".
- Explique o erro pela regra mal aplicada, não só pela forma certa.
- "no_attempt": o aluno não tentou responder ("não sei", silêncio). "off_script": pediu ou disse outra coisa.
- feedback_pt: até duas frases curtas, em português coloquial, faladas por um tutor brasileiro. Palavras japonesas só em romaji simples (desu, ka, san, warui), nunca kana nem kanji: a voz do tutor fala só português, e a forma certa em japonês é tocada depois por uma voz nativa. Não repita a frase japonesa inteira; diga o que mudar ("faltou o ka no fim").
Responda só com o JSON pedido."""

EVALUATE_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "verdict": {"type": "STRING", "enum": ["correct", "correct_with_note", "wrong", "no_attempt", "off_script"]},
        "attempt": {"type": "STRING"},
        "errors": {"type": "ARRAY", "items": {"type": "OBJECT", "properties": {
            "kind": {"type": "STRING", "enum": ["pronunciation", "rule", "vocabulary", "particle", "order"]},
            "said": {"type": "STRING"}, "expected": {"type": "STRING"},
            "rule": {"type": "STRING", "nullable": True}, "blocking": {"type": "BOOLEAN"},
            "note_pt": {"type": "STRING"}},
            "required": ["kind", "said", "expected", "blocking", "note_pt"]}},
        "feedback_pt": {"type": "STRING"},
    },
    "required": ["verdict", "attempt", "errors", "feedback_pt"],
}


class Gemini:
    def __init__(self, key: str, model: str, thinking: str):
        self.key, self.model, self.thinking = key, model, thinking

    def call(self, parts: list, schema: dict) -> tuple[dict, dict, float]:
        body = {"contents": [{"role": "user", "parts": parts}],
                "generationConfig": {"temperature": 0, "responseMimeType": "application/json",
                                     "responseSchema": schema}}
        if self.thinking != "none":
            body["generationConfig"]["thinkingConfig"] = {"thinkingLevel": self.thinking}
        req = urllib.request.Request(
            f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent",
            data=json.dumps(body).encode(), method="POST",
            headers={"Content-Type": "application/json", "x-goog-api-key": self.key})
        t0, wait = time.time(), 1
        for attempt in range(4):
            try:
                with urllib.request.urlopen(req, timeout=60) as r:
                    d = json.loads(r.read())
                break
            except urllib.error.HTTPError as e:
                msg = e.read().decode(errors="replace")
                if e.code in (429, 500, 503) and attempt < 3:
                    time.sleep(wait)
                    wait *= 2
                    continue
                raise RuntimeError(f"Gemini HTTP {e.code}: {msg[:300]}")
        text = d["candidates"][0]["content"]["parts"][0]["text"]
        return json.loads(text), d.get("usageMetadata", {}), round(time.time() - t0, 2)


class Course:
    """Resumo dos conceitos (para a chamada 2) e as lições do roteiro."""

    def concepts(self) -> dict:
        c = yaml.safe_load((ROTEIRO / "curso.yaml").read_text(encoding="utf-8"))
        return {x["id"]: x["summary"] for x in c["concepts"]}

    def lessons(self) -> list[dict]:
        out = []
        manifest_path = PUBLIC / "audio" / "manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {}
        for p in sorted(ROTEIRO.glob("licao-*.yaml")):
            d = yaml.safe_load(p.read_text(encoding="utf-8"))
            segs = {audio_tools.key(s) for s in audio_tools.segments_of_lesson(d)}
            missing = sorted(k for k in segs if k not in manifest)
            out.append({"lesson": d["lesson"], "title": d["title"], "version": d["version"],
                        "steps": len(d["steps"]), "segments": len(segs), "audio_missing": len(missing)})
        return out

    def course(self) -> dict:
        c = yaml.safe_load((ROTEIRO / "curriculo.yaml").read_text(encoding="utf-8"))
        blocks = []
        for b in c["blocks"]:
            a, z = (int(x) for x in re.findall(r"\d+", str(b["lessons"]))[:2])
            blocks.append({"id": b["id"], "title": b["title"], "from": a, "to": z})
        return {"total": c.get("size", {}).get("lessons", blocks[-1]["to"]), "blocks": blocks,
                "lessons": self.lessons()}

    def lesson(self, n: str) -> dict | None:
        p = ROTEIRO / f"licao-{n}.yaml"
        return yaml.safe_load(p.read_text(encoding="utf-8")) if p.exists() else None


def local_ips() -> list[str]:
    ips = set()
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ips.add(info[4][0])
    except OSError:
        pass
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))
        ips.add(s.getsockname()[0])
        s.close()
    except OSError:
        pass
    ips.discard("127.0.0.1")
    return sorted(ips, key=lambda ip: (not ip.startswith("192.168."), ip))


def ensure_cert(ips: list[str]) -> tuple[Path, Path]:
    cert, key = CERTS / "cert.pem", CERTS / "key.pem"
    if cert.exists() and key.exists():
        return cert, key
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID

    CERTS.mkdir(exist_ok=True)
    k = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "japones-lt-local")])
    alt = [x509.DNSName("localhost"), x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]
    alt += [x509.IPAddress(ipaddress.ip_address(ip)) for ip in ips]
    now = datetime.datetime.now(datetime.timezone.utc)
    c = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(k.public_key())
         .serial_number(x509.random_serial_number())
         .not_valid_before(now - datetime.timedelta(days=1)).not_valid_after(now + datetime.timedelta(days=365))
         .add_extension(x509.SubjectAlternativeName(alt), critical=False).sign(k, hashes.SHA256()))
    key.write_bytes(k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                    serialization.NoEncryption()))
    cert.write_bytes(c.public_bytes(serialization.Encoding.PEM))
    return cert, key


class Users:
    """Progresso de cada aluno num arquivo JSON. Um lock só: os acessos são raros e pequenos."""

    lock = threading.Lock()

    def path(self, uid: str) -> Path:
        if not uid or not SAFE.match(uid):
            raise ValueError("aluno inválido")
        return USERS / f"{uid}.json"

    def read(self, uid: str) -> dict | None:
        p = self.path(uid)
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None

    def write(self, uid: str, d: dict):
        USERS.mkdir(exist_ok=True)
        tmp = self.path(uid).with_suffix(".tmp")
        tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(self.path(uid))

    def login(self, name: str) -> dict:
        name = " ".join(name.split())[:40]
        uid = slug(name)
        if not uid:
            raise ValueError("nome inválido")
        with self.lock:
            d = self.read(uid)
            if d is None:
                d = {"name": name, "created": now(), "progress": {}}
                self.write(uid, d)
        return {"id": uid, "name": d["name"], "progress": d["progress"]}

    def progress(self, uid: str, lesson: str, step: int, total: int, done: bool):
        if not re.fullmatch(r"\d{2,3}", lesson):
            raise ValueError("lição inválida")
        with self.lock:
            d = self.read(uid)
            if d is None:
                raise ValueError("aluno não encontrado")
            p = d["progress"].setdefault(lesson, {"step": 0, "total": total, "done": False, "completions": 0})
            p.update(total=total, updated=now())
            if done:
                p.update(step=0, done=True, completions=p.get("completions", 0) + 1)
            else:
                p["step"] = max(0, min(int(step), total - 1))
            d["last"] = lesson
            self.write(uid, d)
        return p

    def feedback(self, uid: str, r: dict):
        if self.read(uid) is None:
            raise ValueError("aluno não encontrado")
        e = {"t": now(), "lesson": str(r.get("lesson", ""))[:3], "step": str(r.get("step", ""))[:20],
             "rating": r.get("rating"), "text": str(r.get("text", ""))[:2000]}
        with self.lock, open(USERS / f"{uid}-comentarios.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(e, ensure_ascii=False) + "\n")


ORIG = APP / "audio-originais"
REVISAR = ORIG / "revisar"


class Review:
    """Falas retidas pela conferência do áudio em lote; o aluno ouve e decide (com comentário)."""
    lock = threading.Lock()
    decisions_file = REVISAR / "decisoes.json"

    def decisions(self) -> dict:
        f = self.decisions_file
        return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}

    def index(self) -> dict:
        f = ORIG / "indice.json"
        return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}

    def items(self) -> list[dict]:
        dec = self.decisions()
        out = []
        for orig, entry in self.index().items():
            falas = sorted(entry.get("falas", []), key=lambda f: f["inicio"])
            for i, f in enumerate(falas):
                if not f.get("revisar"):
                    continue
                def side(g):
                    if not g:
                        return None
                    lang, _, text = g["key"].split("|", 2)
                    return {"text": text, "lang": lang, "inicio": g["inicio"], "fim": g["fim"]}
                lang, slow, text = f["key"].split("|", 2)
                out.append({
                    "stem": f["stem"], "orig": orig, "lote": orig.rsplit("-", 1)[0], "pos": i + 1, "total": len(falas),
                    "text": text, "lang": lang, "slow": slow == "1", "inicio": f["inicio"], "fim": f["fim"],
                    "motivo": f["revisar"], "anterior": f.get("anterior"), "antes": side(falas[i - 1] if i else None),
                    "depois": side(falas[i + 1] if i + 1 < len(falas) else None),
                    **dec.get(f["stem"], {}),
                })
        return out

    def find(self, stem: str) -> dict:
        for it in self.items():
            if it["stem"] == stem:
                return it
        raise ValueError("fala não encontrada")

    def audio(self, stem: str, trecho: str) -> bytes:
        if not SAFE.match(stem) or trecho not in ("fala", "contexto", "anterior"):
            raise ValueError("fala inválida")
        it = self.find(stem)
        a, b = it["inicio"], it["fim"]
        if trecho == "contexto":  # da fala anterior até a seguinte, para ouvir onde o corte caiu
            a = it["antes"]["inicio"] if it["antes"] else max(0.0, a - 3)
            b = it["depois"]["fim"] if it["depois"] else b + 3
        elif trecho == "anterior":  # o corte que está no ar, para comparar com o novo
            if not it.get("anterior"):
                raise ValueError("sem corte anterior")
            a, b = it["anterior"]
        out = REVISAR / "cache" / f"{stem}-{trecho}-{a:.2f}-{b:.2f}.mp3"  # recorte muda o nome
        if not out.exists():
            out.parent.mkdir(parents=True, exist_ok=True)
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{a:.3f}", "-t", f"{b - a:.3f}",
                            "-i", str(ORIG / it["orig"]), "-ac", "1", "-b:a", "96k", str(out)], check=True)
        return out.read_bytes()

    def decide(self, r: dict) -> dict:
        stem = str(r.get("stem", ""))
        self.find(stem)
        decisao = str(r.get("decisao", ""))
        if decisao not in ("aprovar", "rejeitar", ""):
            raise ValueError("decisão inválida")
        with self.lock:
            dec = self.decisions()
            d = {"decisao": decisao, "comentario": str(r.get("comentario", ""))[:2000], "em": now()}
            if not decisao and not d["comentario"]:
                dec.pop(stem, None)
            else:
                dec[stem] = d
            tmp = self.decisions_file.with_suffix(".tmp")
            tmp.write_text(json.dumps(dec, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
            tmp.replace(self.decisions_file)
        return d


def now() -> str:
    return datetime.datetime.now().isoformat(timespec="seconds")


class Handler(BaseHTTPRequestHandler):
    gemini: Gemini
    course = Course()
    users = Users()
    review = Review()
    lock = threading.Lock()
    daily_limit = 1500
    usage: dict[tuple[str, str], int] = {}

    def count_call(self):
        """Limite diário de chamadas à IA por aluno, para proteger a chave."""
        uid = self.headers.get("X-User", "") or "anonimo"
        k = (uid, datetime.date.today().isoformat())
        with self.lock:
            self.usage[k] = self.usage.get(k, 0) + 1
            if self.usage[k] > self.daily_limit:
                raise ValueError("limite diário de uso atingido; volte amanhã")

    def log_message(self, fmt, *args):
        sys.stderr.write("%s  %s\n" % (self.address_string(), fmt % args))

    def send(self, code: int, body: bytes, ctype: str):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store" if not ctype.startswith("audio/") else "max-age=86400")
        self.end_headers()
        self.wfile.write(body)

    def json(self, code: int, data):
        self.send(code, json.dumps(data, ensure_ascii=False).encode(), "application/json; charset=utf-8")

    def body(self) -> bytes:
        n = int(self.headers.get("Content-Length", 0))
        if n > 30 * 1024 * 1024:
            raise ValueError("corpo grande demais")
        return self.rfile.read(n)

    def session_dir(self, q) -> Path:
        s = q.get("session", [""])[0]
        if not SAFE.match(s) or not (SESSIONS / s).is_dir():
            raise ValueError("sessão inválida")
        return SESSIONS / s

    # ---------- GET

    def do_GET(self):
        url = urlparse(self.path)
        path = unquote(url.path)
        if path == "/api/lessons":
            return self.json(200, self.course.lessons())
        if path == "/api/course":
            return self.json(200, self.course.course())
        try:
            if path == "/api/revisao":
                return self.json(200, self.review.items())
            if path == "/api/revisao/audio":
                q = parse_qs(url.query)
                return self.send(200, self.review.audio(q.get("stem", [""])[0], q.get("trecho", ["fala"])[0]),
                                 "audio/mpeg")
        except ValueError as e:
            return self.json(400, {"error": str(e)})
        m = re.match(r"^/api/lesson/(\d{2,3})$", path)
        if m:
            d = self.course.lesson(m.group(1))
            return self.json(200, d) if d else self.json(404, {"error": "lição não encontrada"})
        if path == "/":
            path = "/index.html"
        f = (PUBLIC / path.lstrip("/")).resolve()
        if path.endswith("/"):
            f = f / "index.html"
        if PUBLIC.resolve() not in f.parents or not f.is_file():
            return self.json(404, {"error": "não encontrado"})
        self.send(200, f.read_bytes(), TYPES.get(f.suffix, "application/octet-stream"))

    # ---------- POST

    def do_POST(self):
        url = urlparse(self.path)
        q = parse_qs(url.query)
        try:
            if url.path == "/api/transcribe":
                return self.transcribe()
            if url.path == "/api/evaluate":
                return self.evaluate()
            if url.path == "/api/tts":
                return self.tts()
            if url.path == "/api/session":
                return self.new_session()
            if url.path == "/api/log":
                return self.log_event(q)
            if url.path == "/api/clip":
                return self.save_clip(q)
            if url.path == "/api/user":
                r = json.loads(self.body() or b"{}")
                return self.json(200, self.users.login(str(r.get("name", ""))))
            if url.path == "/api/progress":
                r = json.loads(self.body() or b"{}")
                return self.json(200, self.users.progress(str(r.get("user", "")), str(r.get("lesson", "")),
                                                          int(r.get("step", 0)), int(r.get("total", 1)),
                                                          bool(r.get("done"))))
            if url.path == "/api/revisao":
                return self.json(200, self.review.decide(json.loads(self.body() or b"{}")))
            if url.path == "/api/feedback":
                r = json.loads(self.body() or b"{}")
                self.users.feedback(str(r.get("user", "")), r)
                return self.json(200, {"ok": True})
            self.json(404, {"error": "não encontrado"})
        except ValueError as e:
            self.json(400, {"error": str(e)})
        except Exception as e:  # noqa: BLE001
            self.json(502, {"error": str(e)[:500]})

    def transcribe(self):
        mime = self.headers.get("Content-Type", "").split(";")[0].strip()
        ext = EXT.get(mime)
        if not ext:
            raise ValueError(f"formato de áudio não suportado: {mime}")
        audio = self.body()
        self.count_call()
        if not audio:
            raise ValueError("áudio vazio")
        parts = [{"text": TRANSCRIBE_PROMPT},
                 {"inline_data": {"mime_type": GEMINI_MIME[ext], "data": base64.b64encode(audio).decode()}}]
        result, usage, secs = self.gemini.call(parts, TRANSCRIBE_SCHEMA)
        self.json(200, {**result, "_meta": {"model": self.gemini.model, "seconds": secs, "usage": usage}})

    def evaluate(self):
        r = json.loads(self.body() or b"{}")
        self.count_call()
        concepts = self.course.concepts()
        taught = "; ".join(f"{c}: {concepts[c]}" for c in dict.fromkeys(r.get("taught", [])) if c in concepts)
        focus = ", ".join(f"{c} ({concepts.get(c, '')})" for c in r.get("focus", [])) or "nenhum em especial"
        expect = r.get("expect_meaning") if r.get("answer_lang") == "pt" else " | ".join(r.get("expect", []))
        text = EVALUATE_PROMPT.format(
            prompt=r.get("prompt", ""), context=r.get("context") or "—", register=r.get("register") or "—",
            emphasis=r.get("emphasis") or "—", focus=focus, taught=taught or "—",
            answer_lang="português" if r.get("answer_lang") == "pt" else "japonês, em kana", expect=expect,
            known_errors=json.dumps(r.get("known_errors", []), ensure_ascii=False),
            transcript=json.dumps(r.get("transcript", {}), ensure_ascii=False))
        result, usage, secs = self.gemini.call([{"text": text}], EVALUATE_SCHEMA)
        self.json(200, {**result, "_meta": {"model": self.gemini.model, "seconds": secs, "usage": usage}})

    def tts(self):
        """Fala gerada na hora (feedback da IA, fala sem áudio pré-gerado). Cache em public/audio/live/."""
        r = json.loads(self.body() or b"{}")
        text, lang = str(r.get("text", "")).strip(), r.get("lang", "pt")
        if not text or lang not in ("pt", "ja") or len(text) > 600:
            raise ValueError("texto inválido")
        cfg = audio_tools.load_config()
        voice = cfg["voices"][lang]
        live = PUBLIC / "audio" / "live"
        live.mkdir(parents=True, exist_ok=True)
        f = live / (hashlib.sha1(f"{voice}|{lang}|{text}".encode()).hexdigest()[:16] + ".wav")
        if not f.exists():
            self.count_call()
            seg = {"lang": lang, "text": text, "slow": False}
            errors = []
            for model in dict.fromkeys([cfg["model"], *cfg.get("fallback_models", [])]):
                try:
                    tmp = f.with_name(f"{f.stem}-{threading.get_ident()}.tmp")  # dois alunos ao mesmo tempo
                    tmp.write_bytes(audio_tools.synthesize(seg, voice, model, self.gemini.key, False))
                    tmp.replace(f)
                    break
                except Exception as e:  # noqa: BLE001  (limite diário: tenta o próximo modelo)
                    errors.append(f"{model}: {e}")
            else:
                raise RuntimeError("; ".join(errors)[:500])
        self.send(200, f.read_bytes(), "audio/wav")

    def new_session(self):
        r = json.loads(self.body() or b"{}")
        lesson = re.sub(r"\D", "", str(r.get("lesson", "")))[:3] or "xx"
        user = slug(str(r.get("user", ""))) or "anonimo"
        base = datetime.datetime.now().strftime("%Y%m%d-%H%M%S") + f"-{user}-licao-{lesson}"
        with self.lock:
            name, n = base, 1
            while (SESSIONS / name).exists():
                n += 1
                name = f"{base}-{n}"
            d = SESSIONS / name
            d.mkdir(parents=True)
        header = {"type": "header", "lesson": lesson, "version": r.get("version"), "user": user,
                  "model": self.gemini.model,
                  "started": datetime.datetime.now().isoformat(timespec="seconds"),
                  "user_agent": self.headers.get("User-Agent", "")}
        (d / "session.jsonl").write_text(json.dumps(header, ensure_ascii=False) + "\n", encoding="utf-8")
        self.json(200, {"session": name})

    def log_event(self, q):
        d = self.session_dir(q)
        e = json.loads(self.body() or b"{}")
        e.setdefault("t", datetime.datetime.now().isoformat(timespec="milliseconds"))
        with self.lock, open(d / "session.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(e, ensure_ascii=False) + "\n")
        self.json(200, {"ok": True})

    def save_clip(self, q):
        d = self.session_dir(q)
        name = q.get("name", [""])[0]
        if not SAFE.match(name):
            raise ValueError("nome inválido")
        ext = EXT.get(self.headers.get("Content-Type", "").split(";")[0].strip(), "bin")
        with self.lock:
            n = 1
            while (d / f"{name}-{n}.{ext}").exists():
                n += 1
            f = d / f"{name}-{n}.{ext}"
            f.write_bytes(self.body())
        self.json(200, {"file": f.name})


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--port", type=int, default=8444)
    p.add_argument("--model", default="gemini-3.1-flash-lite")
    p.add_argument("--thinking", default="low", help="low | medium | high | none")
    p.add_argument("--http-port", type=int, default=8445, help="HTTP só em localhost; 0 desliga")
    p.add_argument("--limite", type=int, default=1500, help="chamadas à IA por aluno por dia")
    a = p.parse_args()
    Handler.daily_limit = a.limite

    env = (ROOT / ".env").read_text(encoding="utf-8")
    m = re.search(r"^GEN_KEY\s*=\s*['\"]?([^'\"\s]+)", env, re.M)
    if not m:
        sys.exit("GEN_KEY não encontrada no .env")
    Handler.gemini = Gemini(m.group(1), a.model, a.thinking)

    ips = local_ips()
    cert, key = ensure_cert(ips)
    srv = ThreadingHTTPServer(("0.0.0.0", a.port), Handler)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(cert, key)
    srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
    if a.http_port:
        # HTTP só no próprio PC (localhost também libera o microfone): para testar sem o aviso do certificado
        local = ThreadingHTTPServer(("127.0.0.1", a.http_port), Handler)
        threading.Thread(target=local.serve_forever, daemon=True).start()
        print(f"Teste local sem certificado: http://localhost:{a.http_port}")
    print(f"Modelo: {a.model} (thinking {a.thinking})")
    print("Abra no celular (mesma rede Wi-Fi):")
    for ip in ips:
        print(f"  https://{ip}:{a.port}")
    print(f"Neste PC: https://localhost:{a.port}\nSessões em: {SESSIONS}\nCtrl+C para parar.", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()

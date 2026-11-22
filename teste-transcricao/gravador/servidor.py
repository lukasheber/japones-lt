"""Gravador de amostras para o teste da transcrição.

Serve uma página para gravar pelo celular na rede local, por HTTPS
(o navegador só libera o microfone em HTTPS fora do localhost).

    python teste-transcricao/gravador/servidor.py [--porta 8443]

Lê as amostras de ../amostras.md (linhas de tabela "| a01 | ...") e de
amostras-extras.json (as que você cria na página). Salva os áudios em
../audios/<id>.<ext>; gravar de novo substitui o arquivo.
"""

import argparse
import datetime
import ipaddress
import json
import re
import socket
import ssl
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

AQUI = Path(__file__).resolve().parent
BASE = AQUI.parent
AMOSTRAS_MD = BASE / "amostras.md"
EXTRAS = BASE / "amostras-extras.json"
AUDIOS = BASE / "audios"
CERT = AQUI / "cert.pem"
CHAVE = AQUI / "chave.pem"

ID_OK = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")
EXTENSOES = {"audio/mp4": "m4a", "audio/aac": "m4a", "audio/webm": "webm",
             "audio/ogg": "ogg", "audio/wav": "wav", "audio/x-wav": "wav", "audio/mpeg": "mp3"}
TIPOS = {"m4a": "audio/mp4", "webm": "audio/webm", "ogg": "audio/ogg", "wav": "audio/wav", "mp3": "audio/mpeg"}


def limpar(celula: str) -> str:
    return celula.replace("**", "").replace("`", "").strip()


def ler_amostras() -> list[dict]:
    amostras, grupo = [], ""
    if AMOSTRAS_MD.exists():
        for linha in AMOSTRAS_MD.read_text(encoding="utf-8").splitlines():
            if linha.startswith("## "):
                grupo = linha[3:].strip()
            m = re.match(r"^\|\s*([a-z]\d\d)\s*\|", linha)
            if not m:
                continue
            cel = [limpar(c) for c in linha.strip().strip("|").split("|")]
            amostras.append({
                "id": cel[0], "grupo": grupo, "pergunta": cel[1], "fale": cel[2],
                "deve_sair": cel[3] if len(cel) > 3 else "",
                "nota": cel[4] if len(cel) > 4 else "", "extra": False,
            })
    for a in ler_extras():
        amostras.append({**a, "grupo": "Extras", "extra": True})
    gravados = {}
    for f in AUDIOS.glob("*.*") if AUDIOS.exists() else []:
        gravados[f.stem] = f.name
    for a in amostras:
        a["arquivo"] = gravados.get(a["id"])
    return amostras


def ler_extras() -> list[dict]:
    if not EXTRAS.exists():
        return []
    return json.loads(EXTRAS.read_text(encoding="utf-8"))


def salvar_extras(extras: list[dict]) -> None:
    EXTRAS.write_text(json.dumps(extras, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def ips_locais() -> list[str]:
    ips = set()
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ips.add(info[4][0])
    except OSError:
        pass
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))  # não envia nada; só escolhe a interface
        ips.add(s.getsockname()[0])
        s.close()
    except OSError:
        pass
    ips.discard("127.0.0.1")
    return sorted(ips, key=lambda ip: (not ip.startswith("192.168."), ip))


def gerar_certificado(ips: list[str]) -> None:
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID

    chave = ec.generate_private_key(ec.SECP256R1())
    nome = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "gravador-local")])
    alt = [x509.DNSName("localhost"), x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]
    alt += [x509.IPAddress(ipaddress.ip_address(ip)) for ip in ips]
    agora = datetime.datetime.now(datetime.timezone.utc)
    cert = (x509.CertificateBuilder()
            .subject_name(nome).issuer_name(nome).public_key(chave.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(agora - datetime.timedelta(days=1))
            .not_valid_after(agora + datetime.timedelta(days=365))
            .add_extension(x509.SubjectAlternativeName(alt), critical=False)
            .sign(chave, hashes.SHA256()))
    CHAVE.write_bytes(chave.private_bytes(serialization.Encoding.PEM,
                                          serialization.PrivateFormat.PKCS8,
                                          serialization.NoEncryption()))
    CERT.write_bytes(cert.public_bytes(serialization.Encoding.PEM))


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        sys.stderr.write("%s  %s\n" % (self.address_string(), fmt % args))

    def responder(self, codigo: int, corpo: bytes, tipo: str) -> None:
        self.send_response(codigo)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(corpo)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(corpo)

    def json(self, codigo: int, dados) -> None:
        self.responder(codigo, json.dumps(dados, ensure_ascii=False).encode("utf-8"),
                       "application/json; charset=utf-8")

    def corpo(self) -> bytes:
        n = int(self.headers.get("Content-Length", 0))
        if n > 50 * 1024 * 1024:
            raise ValueError("arquivo grande demais")
        return self.rfile.read(n)

    def do_GET(self):
        url = urlparse(self.path)
        if url.path in ("/", "/index.html"):
            self.responder(200, (AQUI / "index.html").read_bytes(), "text/html; charset=utf-8")
        elif url.path == "/api/amostras":
            self.json(200, ler_amostras())
        elif url.path.startswith("/audios/"):
            nome = unquote(url.path[len("/audios/"):])
            arq = AUDIOS / nome
            if "/" in nome or "\\" in nome or not arq.is_file():
                return self.json(404, {"erro": "não encontrado"})
            self.responder(200, arq.read_bytes(), TIPOS.get(arq.suffix[1:], "application/octet-stream"))
        else:
            self.json(404, {"erro": "não encontrado"})

    def do_POST(self):
        url = urlparse(self.path)
        try:
            if url.path == "/api/gravar":
                return self.gravar(parse_qs(url.query))
            if url.path == "/api/amostras":
                return self.nova_amostra()
            if url.path == "/api/apagar":
                return self.apagar(parse_qs(url.query))
            self.json(404, {"erro": "não encontrado"})
        except ValueError as e:
            self.json(400, {"erro": str(e)})

    def gravar(self, q):
        id_ = q.get("id", [""])[0]
        if not ID_OK.match(id_):
            raise ValueError("id inválido")
        tipo = self.headers.get("Content-Type", "").split(";")[0].strip()
        ext = EXTENSOES.get(tipo)
        if not ext:
            raise ValueError(f"formato não suportado: {tipo}")
        dados = self.corpo()
        if not dados:
            raise ValueError("áudio vazio")
        AUDIOS.mkdir(exist_ok=True)
        for antigo in AUDIOS.glob(f"{id_}.*"):
            antigo.unlink()
        destino = AUDIOS / f"{id_}.{ext}"
        destino.write_bytes(dados)
        self.json(200, {"arquivo": destino.name, "bytes": len(dados)})

    def nova_amostra(self):
        a = json.loads(self.corpo() or b"{}")
        fale = str(a.get("fale", "")).strip()
        if not fale:
            raise ValueError("preencha o que falar")
        ids = {x["id"] for x in ler_amostras()}
        id_ = str(a.get("id", "")).strip().lower()
        if not id_:
            n = 1
            while f"x{n:02d}" in ids:
                n += 1
            id_ = f"x{n:02d}"
        if not ID_OK.match(id_):
            raise ValueError("id inválido: use letras minúsculas, números e hífen")
        if id_ in ids:
            raise ValueError(f"o id {id_} já existe")
        nova = {"id": id_, "pergunta": str(a.get("pergunta", "")).strip(), "fale": fale,
                "deve_sair": str(a.get("deve_sair", "")).strip(), "nota": str(a.get("nota", "")).strip()}
        extras = ler_extras()
        extras.append(nova)
        salvar_extras(extras)
        self.json(200, nova)

    def apagar(self, q):
        id_ = q.get("id", [""])[0]
        if not ID_OK.match(id_):
            raise ValueError("id inválido")
        extras = ler_extras()
        restantes = [x for x in extras if x["id"] != id_]
        if len(restantes) == len(extras):
            raise ValueError("só dá para apagar amostras extras")
        salvar_extras(restantes)
        for arq in AUDIOS.glob(f"{id_}.*"):
            arq.unlink()
        self.json(200, {"apagado": id_})


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--porta", type=int, default=8443)
    args = p.parse_args()

    ips = ips_locais()
    if not CERT.exists() or not CHAVE.exists():
        print("Gerando certificado autoassinado...")
        gerar_certificado(ips)

    servidor = ThreadingHTTPServer(("0.0.0.0", args.porta), Handler)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(CERT, CHAVE)
    servidor.socket = ctx.wrap_socket(servidor.socket, server_side=True)

    print("\nAbra no celular (mesma rede Wi-Fi):")
    for ip in ips:
        print(f"  https://{ip}:{args.porta}")
    print(f"Neste PC: https://localhost:{args.porta}")
    print("O navegador vai avisar que o certificado não é confiável: é o autoassinado; pode seguir.")
    print(f"Áudios em: {AUDIOS}\nCtrl+C para parar.\n")
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()

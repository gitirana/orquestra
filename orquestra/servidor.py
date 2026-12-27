from . import VERSAO
import json
import mimetypes
import os
import secrets
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import erros, gh
from .api import ErroHttp, Requisicao, criar_roteador

WEB = Path(__file__).resolve().parent.parent / "web"
TOKEN = secrets.token_urlsafe(24)
MARCADOR_TOKEN = "__TOKEN__"
CABECALHO_TOKEN = "X-Orquestra-Token"
HOSTS = {"127.0.0.1", "localhost"}
PAGINAS_INICIAIS = {"/", "/index.html"}
PREFIXO_API = "/api/"
PREFIXO_ESTATICO = "/web/"
TIPO_JSON = "application/json; charset=utf-8"
TIPOS_ESTATICOS = {".js": "text/javascript", ".css": "text/css", ".html": "text/html"}
STATUS_POR_ERRO = (
    (erros.NaoEncontrado, 404),
    (erros.Conflito, 409),
    (gh.ErroGitHub, 502),
    (ValueError, 400),
    (OSError, 400),
)

ROTEADOR = criar_roteador()


def _resposta_de_erro(erro):
    if isinstance(erro, ErroHttp):
        return erro.status, str(erro)
    if isinstance(erro, KeyError):
        return 400, f"Campo obrigatório: {erro}"
    for tipo, status in STATUS_POR_ERRO:
        if isinstance(erro, tipo):
            return status, str(erro)
    return 500, f"{type(erro).__name__}: {erro}"


def _json(conteudo):
    return json.dumps(conteudo, ensure_ascii=False).encode("utf-8")


def _tipo_estatico(arquivo):
    tipo = TIPOS_ESTATICOS.get(arquivo.suffix) or mimetypes.guess_type(arquivo.name)[0] or "application/octet-stream"
    return f"{tipo}; charset=utf-8"


class Servidor(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = os.name != "nt"


class Manipulador(BaseHTTPRequestHandler):
    server_version = "orquestra"

    def log_message(self, formato, *argumentos):
        pass

    def do_GET(self):
        self._tratar("GET")

    def do_POST(self):
        self._tratar("POST")

    def do_PUT(self):
        self._tratar("PUT")

    def do_DELETE(self):
        self._tratar("DELETE")

    def _enviar(self, status, conteudo, tipo=TIPO_JSON):
        dados = conteudo if isinstance(conteudo, bytes) else _json(conteudo)
        self.send_response(status)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(dados)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(dados)

    def _enviar_erro(self, status, mensagem):
        self._enviar(status, {"erro": mensagem})

    def _host_permitido(self):
        return (self.headers.get("Host") or "").rsplit(":", 1)[0] in HOSTS

    def _token_valido(self):
        return secrets.compare_digest(self.headers.get(CABECALHO_TOKEN, ""), TOKEN)

    def _ler_corpo(self):
        tamanho = int(self.headers.get("Content-Length") or 0)
        if not tamanho:
            return {}
        try:
            return json.loads(self.rfile.read(tamanho) or b"{}")
        except json.JSONDecodeError as erro:
            raise ErroHttp(400, "JSON inválido") from erro

    def _tratar(self, metodo):
        url = urlparse(self.path)
        if not self._host_permitido():
            return self._enviar_erro(403, "Host não permitido")
        if not url.path.startswith(PREFIXO_API):
            if metodo != "GET":
                return self._enviar_erro(404, "Não encontrado")
            return self._estatico(url.path)
        if not self._token_valido():
            return self._enviar_erro(403, "Token inválido; recarregue a página")
        try:
            tratar, grupos = ROTEADOR.encontrar(metodo, url.path)
            dados = _json(tratar(Requisicao(self._ler_corpo(), parse_qs(url.query)), *grupos))
        except Exception as erro:
            return self._enviar_erro(*_resposta_de_erro(erro))
        return self._enviar(200, dados)

    def _estatico(self, caminho):
        if caminho in PAGINAS_INICIAIS:
            html = (WEB / "index.html").read_text(encoding="utf-8").replace(MARCADOR_TOKEN, TOKEN).replace("__VERSAO__", VERSAO)
            return self._enviar(200, html.encode("utf-8"), "text/html; charset=utf-8")
        arquivo = (WEB / caminho.removeprefix(PREFIXO_ESTATICO)).resolve()
        if WEB not in arquivo.parents or not arquivo.is_file():
            return self._enviar_erro(404, "Não encontrado")
        return self._enviar(200, arquivo.read_bytes(), _tipo_estatico(arquivo))

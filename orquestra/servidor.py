import json
import mimetypes
import re
import secrets
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import armazenamento, cerebro, detector, execucoes, github, processos, progresso, rotas, tarefas

WEB = Path(__file__).resolve().parent.parent / "web"
TOKEN = secrets.token_urlsafe(24)
HOSTS = {"127.0.0.1", "localhost"}
ROTAS = []


class ErroHttp(Exception):
    def __init__(self, status, mensagem):
        super().__init__(mensagem)
        self.status = status


def rota(metodo, padrao):
    def registrar(funcao):
        ROTAS.append((metodo, re.compile(f"^{padrao}$"), funcao))
        return funcao
    return registrar


def _projeto(identificador):
    projeto = armazenamento.projeto(identificador)
    if not projeto:
        raise ErroHttp(404, "Projeto não encontrado")
    return projeto


@rota("GET", "/api/estado")
def estado(corpo, consulta):
    return {"projetos": armazenamento.projetos(), "agentes": armazenamento.agentes(), "tarefas": tarefas.TAREFAS}


@rota("POST", "/api/projetos")
def salvar_projeto(corpo, consulta):
    return armazenamento.salvar_projeto(corpo)


@rota("DELETE", "/api/projetos/(\\w+)")
def remover_projeto(corpo, consulta, identificador):
    armazenamento.remover_projeto(identificador)
    return {"ok": True}


@rota("GET", "/api/detectar")
def detectar(corpo, consulta):
    return detector.detectar(consulta.get("caminho", [""])[0])


@rota("GET", "/api/escolher-pasta")
def escolher_pasta(corpo, consulta):
    return armazenamento.escolher_pasta(consulta.get("inicial", [""])[0])


@rota("GET", "/api/projetos/(\\w+)/fluxo")
def fluxo(corpo, consulta, identificador):
    return rotas.fases(_projeto(identificador))


@rota("PUT", "/api/projetos/(\\w+)/fluxo")
def definir_executores(corpo, consulta, identificador):
    return rotas.definir_executores(_projeto(identificador), corpo["acao"], corpo["indice"], corpo["executores"])


@rota("POST", "/api/projetos/(\\w+)/fluxo/rodar")
def rodar_acao(corpo, consulta, identificador):
    projeto = _projeto(identificador)
    simular = bool(corpo.get("simular"))
    argumentos = corpo.get("argumentos", [])
    if not simular and not corpo.get("forcar"):
        try:
            progresso.verificar_dependencias(identificador, rotas.fases(projeto)["fases"], corpo["acao"],
                                             corpo.get("alvo", argumentos[0] if argumentos else ""))
        except progresso.DependenciaPendente as erro:
            raise ErroHttp(409, str(erro))
    comando, terminal = rotas.comando_acao(projeto, corpo["acao"], corpo.get("argumentos", []), simular)
    if terminal:
        return {"terminal": True, "comando": processos.abrir_terminal(comando, projeto["caminho"])}
    titulo = f"{corpo['acao']} {' '.join(corpo.get('argumentos', []))}".strip() + (" (simulação)" if simular else "")
    return {"terminal": False, "execucao": execucoes.iniciar_comando(projeto, titulo, comando)}


@rota("PUT", "/api/projetos/(\\w+)/fluxo/regras")
def definir_regras(corpo, consulta, identificador):
    return rotas.definir_regras(_projeto(identificador), corpo["acao"], corpo.get("depende"),
                                corpo.get("criterios"), corpo.get("aprovacao"))


@rota("GET", "/api/projetos/(\\w+)/progresso")
def ver_progresso(corpo, consulta, identificador):
    fases = rotas.fases(_projeto(identificador))["fases"]
    return progresso.situacao(identificador, fases, consulta.get("alvo", [""])[0])


@rota("POST", "/api/projetos/(\\w+)/progresso")
def alterar_progresso(corpo, consulta, identificador):
    fases = rotas.fases(_projeto(identificador))["fases"]
    return progresso.alterar(identificador, fases, corpo.get("alvo"), corpo["acao"], corpo["operacao"],
                             corpo.get("criterio"), corpo.get("valor"))


@rota("POST", "/api/projetos/(\\w+)/importar")
def importar(corpo, consulta, identificador):
    destino = _projeto(identificador)
    resultado = rotas.importar(destino, _projeto(corpo["origem"]))
    armazenamento.salvar_projeto({**destino, "rotas": resultado["rotas"]})
    return resultado


@rota("GET", "/api/projetos/(\\w+)/github")
def painel(corpo, consulta, identificador):
    return github.painel(_projeto(identificador), forcar=consulta.get("forcar") == ["1"])


@rota("POST", "/api/projetos/(\\w+)/delegar")
def delegar(corpo, consulta, identificador):
    projeto = _projeto(identificador)
    alvo = corpo.get("alvo") or {}
    prompt, modo = tarefas.montar_prompt(corpo["tarefa"], alvo, corpo.get("extra"))
    if corpo.get("cerebro"):
        prompt = "\n\n".join(p for p in (prompt, cerebro.contexto(projeto["id"], alvo.get("numero"))) if p)
    cadeia = execucoes.montar_cadeia(corpo["agente"], corpo.get("modelo"), corpo.get("fallback", True))
    rotulo = tarefas.TAREFAS[corpo["tarefa"]]["rotulo"]
    titulo = f"{rotulo} #{alvo['numero']}" if alvo.get("numero") else rotulo
    return execucoes.iniciar_agente(projeto, titulo, alvo, cadeia, prompt, modo)


@rota("GET", "/api/projetos/(\\w+)/cerebro")
def listar_cerebro(corpo, consulta, identificador):
    projeto = _projeto(identificador)
    lista = cerebro.registros(identificador)
    for registro in lista:
        registro["fontes_resolvidas"] = [cerebro.fonte(f, projeto.get("repositorio")) for f in registro["fontes"]]
    return {"tipos": cerebro.TIPOS, "registros": lista}


@rota("POST", "/api/projetos/(\\w+)/cerebro")
def salvar_cerebro(corpo, consulta, identificador):
    _projeto(identificador)
    return cerebro.salvar(identificador, corpo)


@rota("DELETE", "/api/projetos/(\\w+)/cerebro/(\\w+)")
def remover_cerebro(corpo, consulta, identificador, registro):
    _projeto(identificador)
    cerebro.remover(identificador, registro)
    return {"ok": True}


@rota("GET", "/api/projetos/(\\w+)/cerebro/contexto")
def contexto_cerebro(corpo, consulta, identificador):
    _projeto(identificador)
    numero = consulta.get("numero", [""])[0]
    return {"texto": cerebro.contexto(identificador, int(numero) if numero.isdigit() else None)}


@rota("GET", "/api/execucoes")
def listar_execucoes(corpo, consulta):
    return execucoes.listar(consulta.get("projeto", [None])[0])


@rota("GET", "/api/execucoes/(\\w+)")
def detalhe_execucao(corpo, consulta, identificador):
    return execucoes.detalhe(identificador, consulta.get("desde", ["0"])[0])


@rota("POST", "/api/execucoes/(\\w+)/cancelar")
def cancelar_execucao(corpo, consulta, identificador):
    return execucoes.cancelar(identificador)


@rota("GET", "/api/uso")
def uso(corpo, consulta):
    return execucoes.uso(consulta.get("projeto", [None])[0])


@rota("PUT", "/api/agentes")
def salvar_agentes(corpo, consulta):
    return armazenamento.salvar_agentes(corpo)


@rota("DELETE", "/api/agentes")
def restaurar_agentes(corpo, consulta):
    return armazenamento.salvar_agentes(armazenamento.AGENTES_PADRAO)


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

    def _enviar(self, status, conteudo, tipo="application/json; charset=utf-8"):
        dados = conteudo if isinstance(conteudo, bytes) else json.dumps(conteudo, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(dados)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(dados)

    def _tratar(self, metodo):
        url = urlparse(self.path)
        if (self.headers.get("Host") or "").rsplit(":", 1)[0] not in HOSTS:
            return self._enviar(403, {"erro": "Host não permitido"})
        if not url.path.startswith("/api/"):
            return self._estatico(url.path) if metodo == "GET" else self._enviar(404, {"erro": "Não encontrado"})
        if not secrets.compare_digest(self.headers.get("X-Orquestra-Token", ""), TOKEN):
            return self._enviar(403, {"erro": "Token inválido; recarregue a página"})
        tamanho = int(self.headers.get("Content-Length") or 0)
        try:
            corpo = json.loads(self.rfile.read(tamanho) or b"{}") if tamanho else {}
        except json.JSONDecodeError:
            return self._enviar(400, {"erro": "JSON inválido"})
        consulta = parse_qs(url.query)
        for metodo_rota, padrao, funcao in ROTAS:
            encontrado = padrao.match(url.path)
            if metodo_rota == metodo and encontrado:
                try:
                    return self._enviar(200, funcao(corpo, consulta, *encontrado.groups()))
                except ErroHttp as erro:
                    return self._enviar(erro.status, {"erro": str(erro)})
                except github.ErroGitHub as erro:
                    return self._enviar(502, {"erro": str(erro)})
                except KeyError as erro:
                    return self._enviar(400, {"erro": f"Campo obrigatório: {erro}"})
                except (ValueError, OSError) as erro:
                    return self._enviar(400, {"erro": str(erro)})
                except Exception as erro:
                    return self._enviar(500, {"erro": f"{type(erro).__name__}: {erro}"})
        return self._enviar(404, {"erro": "Rota não encontrada"})

    def _estatico(self, caminho):
        if caminho in ("/", "/index.html"):
            html = (WEB / "index.html").read_text(encoding="utf-8").replace("__TOKEN__", TOKEN)
            return self._enviar(200, html.encode("utf-8"), "text/html; charset=utf-8")
        arquivo = (WEB / caminho.removeprefix("/web/")).resolve()
        if WEB not in arquivo.parents or not arquivo.is_file():
            return self._enviar(404, {"erro": "Não encontrado"})
        tipo = mimetypes.guess_type(arquivo.name)[0] or "application/octet-stream"
        return self._enviar(200, arquivo.read_bytes(), f"{tipo}; charset=utf-8")

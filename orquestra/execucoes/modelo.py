import time
import uuid

RODANDO = "rodando"
OK = "ok"
ERRO = "erro"
SEM_EXECUTOR = "sem executor"
CANCELADA = "cancelada"
PULADO = "pulado"
TIPO_AGENTE = "agente"
TIPO_FLUXO = "fluxo"

LIMITE_LINHAS = 4000


class SemExecutor(Exception):
    pass


class FalhaExecucao(Exception):
    def __init__(self, mensagem="", categoria=None):
        super().__init__(mensagem)
        self.categoria = categoria


class Execucao:
    def __init__(self, projeto, titulo, alvo, tipo, prompt="", acao="", simulada=False):
        self.id = uuid.uuid4().hex[:10]
        self.projeto = projeto["id"]
        self.cwd = projeto["caminho"]
        self.titulo = titulo
        self.alvo = alvo or {}
        self.tipo = tipo
        self.acao = acao
        self.simulada = simulada
        self.status = RODANDO
        self.agente = ""
        self.linhas = []
        self.base = 0
        self.uso = {"prompt_caracteres": len(prompt)}
        self.tentativas = []
        self.auditoria = None
        self.correcao = None
        self.inicio = time.time()
        self.fim = None
        self.processo = None
        self.cancelada = False

    @property
    def proximo(self):
        return self.base + len(self.linhas)

    def escrever(self, texto):
        if texto is None:
            return
        self.linhas.extend(str(texto).splitlines() or [""])
        excesso = len(self.linhas) - LIMITE_LINHAS
        if excesso > 0:
            del self.linhas[:excesso]
            self.base += excesso

    def linhas_desde(self, desde):
        return self.linhas[max(desde - self.base, 0):]

    def tentar(self, agente, status, **detalhes):
        self.tentativas.append({"agente": agente, "status": status, **detalhes})

    def status_final(self, status):
        return CANCELADA if self.cancelada else status

    def registro_final(self, status):
        return {**self.resumo(), "status": self.status_final(status), "fim": time.time()}

    def encerrar(self, registro):
        self.status = registro["status"]
        self.fim = registro["fim"]

    def resumo(self):
        return {
            "id": self.id, "projeto": self.projeto, "titulo": self.titulo, "alvo": self.alvo, "tipo": self.tipo, "acao": self.acao, "simulada": self.simulada,
            "status": self.status, "agente": self.agente, "uso": self.uso, "tentativas": self.tentativas,
            "inicio": self.inicio, "fim": self.fim,
            **({"correcao": self.correcao} if self.correcao else {}),
            **({"auditoria": self.auditoria} if self.auditoria else {}),
        }

import re
from dataclasses import dataclass, field

from .. import erros, projetos


class ErroHttp(Exception):
    def __init__(self, status, mensagem):
        super().__init__(mensagem)
        self.status = status


@dataclass
class Requisicao:
    corpo: dict = field(default_factory=dict)
    consulta: dict = field(default_factory=dict)

    def parametro(self, nome, padrao=None):
        return self.consulta.get(nome, [padrao])[0]


@dataclass
class Rota:
    metodo: str
    padrao: re.Pattern
    tratar: object


class Roteador:
    def __init__(self):
        self.rotas = []

    def rota(self, metodo, caminho):
        def registrar(funcao):
            self.rotas.append(Rota(metodo, re.compile(f"^{caminho}$"), funcao))
            return funcao
        return registrar

    def encontrar(self, metodo, caminho):
        for rota in self.rotas:
            encontrado = rota.padrao.match(caminho)
            if rota.metodo == metodo and encontrado:
                return rota.tratar, encontrado.groups()
        raise ErroHttp(404, "Rota não encontrada")


def inteiro_ou_nada(texto):
    return int(texto) if texto and texto.isdigit() else None


def projeto_ou_404(identificador):
    projeto = projetos.obter(identificador)
    if not projeto:
        raise erros.NaoEncontrado("Projeto não encontrado")
    return projeto

from . import cerebro, documentacao, execucoes, fluxo, github, projetos
from .roteador import ErroHttp, Requisicao, Roteador

__all__ = ["ErroHttp", "Requisicao", "criar_roteador"]


def criar_roteador():
    roteador = Roteador()
    for modulo in (projetos, fluxo, github, cerebro, documentacao, execucoes):
        modulo.registrar(roteador)
    return roteador

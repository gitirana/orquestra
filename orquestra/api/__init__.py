from . import cerebro, execucoes, fluxo, github, projetos
from .roteador import ErroHttp, Requisicao, Roteador

__all__ = ["ErroHttp", "Requisicao", "criar_roteador"]


def criar_roteador():
    roteador = Roteador()
    for modulo in (projetos, fluxo, github, cerebro, execucoes):
        modulo.registrar(roteador)
    return roteador

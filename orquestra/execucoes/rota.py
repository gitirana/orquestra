from ..motor.revisao import RevisaoPendente
from .. import cerebro, resumos
from ..motor import Cancelada, Console, Motor, Parada
from .executor import finalizar
from .modelo import ERRO, OK

USO_SOMAVEL = ("entrada", "saida", "cache_lido", "cache_criado", "custo", "turnos")


class ConsoleDaExecucao(Console):
    def __init__(self, execucao):
        self.execucao = execucao

    @property
    def processo(self):
        return self.execucao.processo

    @processo.setter
    def processo(self, processo):
        self.execucao.processo = processo

    @property
    def cancelada(self):
        return self.execucao.cancelada

    def escrever(self, texto):
        self.execucao.escrever(texto)

    def confirmar(self, texto):
        self.execucao.escrever(f"? {texto}")
        return False

    def comecar(self, executor):
        self.execucao.agente = executor

    def tentativa(self, executor, status, **detalhes):
        self.execucao.tentar(executor, status, **detalhes)

    def complemento(self):
        execucao = self.execucao
        partes = [cerebro.contexto(execucao.projeto, execucao.alvo.get("numero")), resumos.INSTRUCAO]
        return "\n\n".join(p for p in partes if p)

    def uso(self, dados):
        atual = self.execucao.uso
        for chave, valor in dados.items():
            atual[chave] = (atual.get(chave) or 0) + (valor or 0) if chave in USO_SOMAVEL else valor


def rodar_rota(execucao, projeto, acao, argumentos, simular):
    try:
        Motor(projeto, ConsoleDaExecucao(execucao), simular=simular).rodar(acao, argumentos)
        status = OK
    except Cancelada:
        status = ERRO
    except RevisaoPendente as motivo:
        execucao.escrever(str(motivo))
        status = "pendente"
    except Parada as motivo:
        execucao.escrever(f"✖ {motivo}")
        status = ERRO
    except Exception as erro:
        execucao.escrever(f"✖ {erro}")
        status = ERRO
    finalizar(execucao, status)

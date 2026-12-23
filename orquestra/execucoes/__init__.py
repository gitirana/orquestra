import heapq
import re
import threading

from .. import erros, processos
from ..motor import Projeto
from . import correcao, diario, historico
from .auditoria import preparar_execucao, rodar_auditoria
from .cadeia import montar_cadeia, montar_comando
from .executor import aguardar_terminal, rodar_agente, rodar_comando
from .modelo import RODANDO, TIPO_AGENTE, TIPO_FLUXO, Execucao, FalhaExecucao, SemExecutor
from .rota import rodar_rota
from .estatisticas import agregar

__all__ = [
    "Execucao", "FalhaExecucao", "SemExecutor", "cancelar", "detalhe", "iniciar_agente", "iniciar_auditoria", "iniciar_comando", "iniciar_correcao",
    "em_andamento", "iniciar_rota", "iniciar_terminal", "listar", "montar_cadeia", "montar_comando", "uso",
]

LIMITE_LISTAGEM = 100

_ativas = {}
_trava = threading.Lock()


def _ativa(identificador):
    with _trava:
        return _ativas.get(identificador)


def _acompanhar(execucao, alvo, argumentos):
    try:
        alvo(execucao, *argumentos)
    finally:
        with _trava:
            _ativas.pop(execucao.id, None)


def _disparar(execucao, alvo, *argumentos, registrado=False):
    with _trava:
        if (execucao.auditoria or execucao.correcao) and any(
                e.status == RODANDO and (e.auditoria or e.correcao) for e in _ativas.values()):
            raise erros.Conflito("Aguarde a revisão ou correção em curso para limitar o uso de memória.")
        if not registrado:
            diario.iniciar(execucao)
        _ativas[execucao.id] = execucao
    try:
        threading.Thread(target=_acompanhar, args=(execucao, alvo, argumentos), daemon=True).start()
    except RuntimeError:
        with _trava:
            _ativas.pop(execucao.id, None)
        if not registrado:
            diario.concluir(execucao.id)
        raise
    return execucao.resumo()


def iniciar_correcao(projeto, plano, assinatura, pedido=None):
    return _disparar(correcao.criar(projeto, plano, assinatura, pedido), correcao.rodar, plano)


def iniciar_auditoria(projeto, plano, pedido):
    if pedido.get("origem"):
        ultima = _ultima_do_pr(projeto, plano.alvo)
        if not ultima or ultima["id"] != pedido["origem"] or ultima["status"] == RODANDO:
            raise erros.Conflito("Confira a última execução do PR ou inicie uma nova revisão.")
    execucao = preparar_execucao(projeto, plano, pedido)
    return _disparar(execucao, rodar_auditoria, plano)


def iniciar_agente(projeto, titulo, alvo, cadeia, prompt, modo):
    execucao = Execucao(projeto, titulo, alvo, TIPO_AGENTE, prompt)
    execucao.agente = f"{cadeia[0][0]}:{cadeia[0][1]}"
    return _disparar(execucao, rodar_agente, cadeia, prompt, modo)


def iniciar_comando(projeto, titulo, comando, acao="", simulada=False):
    execucao = Execucao(projeto, titulo, {}, TIPO_FLUXO, acao=acao, simulada=simulada)
    execucao.agente = "fluxo.py"
    execucao.escrever("$ " + " ".join(comando[1:]))
    return _disparar(execucao, rodar_comando, comando)


def _alvo_do_fluxo(argumentos):
    encontrado = re.fullmatch(r"#?(\d+)", str(argumentos[0]).strip()) if argumentos else None
    return {"numero": int(encontrado.group(1))} if encontrado else {}


def iniciar_rota(projeto, titulo, acao, argumentos, simular):
    execucao = Execucao(projeto, titulo, _alvo_do_fluxo(argumentos), TIPO_FLUXO, acao=acao, simulada=simular)
    execucao.agente = "motor"
    rotas = Projeto(projeto["caminho"], projeto.get("rotas"))
    return _disparar(execucao, rodar_rota, rotas, acao, argumentos, simular)


def iniciar_terminal(projeto, titulo, acao, argumentos, comando):
    execucao = Execucao(projeto, titulo, _alvo_do_fluxo(argumentos), TIPO_FLUXO, acao=acao)
    execucao.agente = "terminal"
    diario.iniciar(execucao)
    try:
        linha, processo = processos.iniciar_terminal(comando, projeto["caminho"])
    except (ValueError, OSError):
        diario.concluir(execucao.id)
        raise
    execucao.processo = processo
    execucao.escrever("$ " + linha)
    execucao.escrever("Sessão aberta numa janela de terminal. Esta execução termina quando a janela fechar.")
    return {**_disparar(execucao, aguardar_terminal, registrado=True), "linha": linha}


def em_andamento(projeto_id, acao, alvo):
    numero = _alvo_do_fluxo([alvo]).get("numero") if alvo else None
    if numero is None:
        return False
    with _trava:
        return any(e.status == RODANDO and not e.simulada and e.projeto == projeto_id and e.acao == acao
                   and e.alvo.get("numero") == numero for e in _ativas.values())


def cancelar(identificador):
    execucao = _ativa(identificador)
    if not execucao or execucao.status != RODANDO:
        raise erros.Conflito("Execução não está rodando")
    execucao.cancelada = True
    processos.encerrar(execucao.processo)
    return execucao.resumo()


def _ultima_do_pr(projeto, alvo):
    def do_pr(item):
        return (item.get("auditoria") or item.get("correcao")) and item["alvo"].get("numero") == alvo["numero"]

    recentes = listar(projeto["id"], limite=1, filtro=do_pr)
    return recentes[0] if recentes else None


def validar_revisao(projeto, alvo):
    item = _ultima_do_pr(projeto, alvo)
    if not item:
        return
    versao = item["alvo"]
    if (versao.get("repositorio") != projeto["repositorio"]
            or any(versao.get(campo) != alvo[campo] for campo in ("sha", "base"))):
        raise erros.Conflito("O código ou a base mudou. Revise a versão atual antes de delegar o merge.")
    revisao = (item.get("auditoria") or {}).get("revisao") or {}
    if item["status"] != "ok" or revisao.get("decisao") != "aprovada":
        raise erros.Conflito("Conclua a revisão supervisionada com aprovação antes de delegar o merge.")


def listar(projeto=None, limite=LIMITE_LISTAGEM, filtro=None):
    with _trava:
        atuais = {e.id: e.resumo() for e in _ativas.values()}
    pendentes = {r["id"]: r for r in diario.pendentes(projeto, limite=historico.LIMITE_REGISTROS if filtro else limite)}

    def candidatos():
        for registro in historico.registros():
            identificador = registro["id"]
            pendentes.pop(identificador, None)
            if identificador not in atuais and (not projeto or registro["projeto"] == projeto):
                yield registro
        pendentes.update(atuais)
        yield from (r for r in pendentes.values() if not projeto or r["projeto"] == projeto)

    return heapq.nlargest(limite, filter(filtro, candidatos()), key=lambda r: r["inicio"])


def detalhe(identificador, desde=0):
    desde = int(desde)
    execucao = _ativa(identificador)
    if execucao:
        return {**execucao.resumo(), "linhas": execucao.linhas_desde(desde), "proximo": execucao.proximo}
    resumo = historico.registro(identificador)
    if not resumo:
        pendentes = diario.pendentes(identificador=identificador)
        if pendentes:
            aviso = "Não há registro de conclusão. Confira o processo e o diretório antes de repetir a tarefa."
            return {**pendentes[0], "linhas": [aviso][desde:], "proximo": 1}
        raise erros.NaoEncontrado("Execução não encontrada")
    linhas = historico.linhas_do_log(identificador)
    return {**resumo, "linhas": linhas[desde:], "proximo": len(linhas)}


def uso(projeto=None):
    return agregar(historico.registros(), projeto)

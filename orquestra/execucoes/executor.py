import time
from collections import deque

from .. import agentes, processos, resumos
from ..motor.cota import (CATEGORIA_APLICACAO, CATEGORIA_AUTENTICACAO, CATEGORIA_COTA, CATEGORIA_INSTALACAO,
                          diagnosticar, sem_cota)
from ..motor.entrega import PELO_STDIN, entregar
from ..motor.interpretador import interpretar
from . import diario, historico
from .cadeia import montar_comando
from .modelo import ERRO, OK, PULADO, RODANDO, SEM_EXECUTOR, TIPO_AGENTE, FalhaExecucao, SemExecutor

LINHAS_PARA_DIAGNOSTICO = 400


def _enviar_prompt(processo, prompt):
    try:
        processo.stdin.write(prompt)
        processo.stdin.close()
    except OSError:
        pass


def _executar(execucao, agente, comando, prompt):
    if not processos.existe(comando[0]):
        raise FalhaExecucao(f"{comando[0]} não está instalado", categoria=CATEGORIA_INSTALACAO)
    with entregar(comando, prompt, execucao.cwd, agente.get("prompt", PELO_STDIN)) as (comando, entrada):
        _acompanhar(execucao, agente, comando, entrada)


def _acompanhar(execucao, agente, comando, entrada):
    execucao.processo = processos.iniciar(comando, execucao.cwd, com_entrada=entrada is not None)
    if entrada is not None:
        _enviar_prompt(execucao.processo, entrada)
    recentes = deque(maxlen=LINHAS_PARA_DIAGNOSTICO)
    formato = agente.get("formato", "texto")
    for linha in execucao.processo.stdout:
        recentes.append(linha)
        leitura = interpretar(linha, formato)
        execucao.uso.update(leitura.uso)
        execucao.escrever(leitura.texto)
    codigo = execucao.processo.wait()
    execucao.processo.stdout.close()
    if execucao.cancelada:
        return
    if codigo != 0 or execucao.uso.get("erro"):
        _levantar_falha(execucao.agente, codigo, diagnosticar("".join(recentes)))


def _levantar_falha(agente, codigo, categoria):
    if categoria == CATEGORIA_COTA:
        raise SemExecutor(f"{agente} sem cota")
    if categoria == CATEGORIA_AUTENTICACAO:
        raise FalhaExecucao(f"{agente} sem autenticação; entre na CLI e rode de novo", categoria=categoria)
    raise FalhaExecucao(f"{agente} terminou com código {codigo}", categoria=CATEGORIA_APLICACAO)


def _percorrer_cadeia(execucao, cadeia, prompt, modo):
    configuracao = agentes.listar()
    for nome, modelo in cadeia:
        if execucao.cancelada:
            return RODANDO
        agente = configuracao[nome]
        execucao.agente = f"{nome}:{modelo}"
        execucao.escrever(f"▶ {execucao.agente}")
        inicio = time.time()
        try:
            _executar(execucao, agente, montar_comando(agente, modelo, modo), prompt)
        except SemExecutor as motivo:
            execucao.tentar(execucao.agente, PULADO, categoria=CATEGORIA_COTA, motivo=str(motivo))
            execucao.escrever(f"⚠ {motivo}. Passando para o próximo.")
            continue
        except FalhaExecucao as motivo:
            execucao.tentar(execucao.agente, ERRO, categoria=motivo.categoria, motivo=str(motivo))
            execucao.escrever(f"✖ {motivo}")
            return ERRO
        execucao.tentar(execucao.agente, OK, segundos=round(time.time() - inicio))
        return OK
    execucao.escrever("✖ Nenhum agente disponível na cadeia.")
    return SEM_EXECUTOR


def rodar_agente(execucao, cadeia, prompt, modo):
    try:
        status = _percorrer_cadeia(execucao, cadeia, prompt, modo)
    except Exception as erro:
        execucao.escrever(f"✖ {erro}")
        status = ERRO
    finalizar(execucao, status)


def rodar_comando(execucao, comando):
    try:
        execucao.processo = processos.iniciar(comando, execucao.cwd, com_entrada=False)
        for linha in execucao.processo.stdout:
            execucao.escrever(linha.rstrip("\n"))
        codigo = execucao.processo.wait()
        execucao.processo.stdout.close()
        status = OK if codigo == 0 else ERRO
    except Exception as erro:
        execucao.escrever(f"✖ {erro}")
        status = ERRO
    finalizar(execucao, status)


def aguardar_terminal(execucao):
    try:
        codigo = execucao.processo.wait()
        status = OK if codigo == 0 or execucao.cancelada else ERRO
        if codigo != 0 and not execucao.cancelada:
            execucao.escrever(f"✖ terminal terminou com código {codigo}")
    except Exception as erro:
        execucao.escrever(f"✖ {erro}")
        status = ERRO
    finalizar(execucao, status)


def _registrar_resumo(execucao, registro):
    if execucao.auditoria or execucao.correcao:
        return
    if execucao.tipo != TIPO_AGENTE and not resumos.extrair_do_agente(execucao.linhas):
        return
    try:
        resumos.registrar(registro, execucao.linhas)
    except Exception as erro:
        execucao.escrever(f"⚠ Resumo não gravado: {erro}")


def finalizar(execucao, status):
    registro = execucao.registro_final(status)
    _registrar_resumo(execucao, registro)
    historico.gravar(registro, execucao.linhas)
    try:
        diario.concluir(execucao.id)
    finally:
        execucao.encerrar(registro)

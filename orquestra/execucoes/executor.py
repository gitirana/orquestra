import re
import time
from collections import deque

from .. import agentes, processos, resumos
from . import historico
from .cadeia import montar_comando
from .interpretador import interpretar
from .modelo import ERRO, OK, PULADO, RODANDO, SEM_EXECUTOR, TIPO_AGENTE, FalhaExecucao, SemExecutor

SINAIS_DE_COTA = re.compile(
    r"quota|rate.?limit|usage limit|limit reached|resource_exhausted|too many requests|out of credits|"
    r"credits exhausted|\b429\b|exceeded your",
    re.IGNORECASE,
)
LINHAS_PARA_DIAGNOSTICO = 400
CARACTERES_PARA_DIAGNOSTICO = 4000


def sem_cota(saida):
    return bool(SINAIS_DE_COTA.search(saida[-CARACTERES_PARA_DIAGNOSTICO:]))


def _enviar_prompt(processo, prompt):
    try:
        processo.stdin.write(prompt)
        processo.stdin.close()
    except OSError:
        pass


def _executar(execucao, agente, comando, prompt):
    if not processos.existe(comando[0]):
        raise SemExecutor(f"{comando[0]} não está instalado")
    execucao.processo = processos.iniciar(comando, execucao.cwd, com_entrada=True)
    _enviar_prompt(execucao.processo, prompt)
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
        if sem_cota("".join(recentes)):
            raise SemExecutor(f"{execucao.agente} sem cota")
        raise FalhaExecucao(f"{execucao.agente} terminou com código {codigo}")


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
            execucao.tentar(execucao.agente, PULADO, motivo=str(motivo))
            execucao.escrever(f"⚠ {motivo}. Passando para o próximo.")
            continue
        except FalhaExecucao as motivo:
            execucao.tentar(execucao.agente, ERRO)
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
    _finalizar(execucao, status)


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
    _finalizar(execucao, status)


def _registrar_resumo(execucao, registro):
    if execucao.tipo != TIPO_AGENTE:
        return
    try:
        resumos.registrar(registro, execucao.linhas)
    except Exception as erro:
        execucao.escrever(f"⚠ Resumo não gravado: {erro}")


def _finalizar(execucao, status):
    registro = execucao.registro_final(status)
    _registrar_resumo(execucao, registro)
    historico.gravar(registro, execucao.linhas)
    execucao.encerrar(registro)

import tempfile
import time

from .. import ambiente, auditoria, erros, gh
from ..motor import Cancelada, SemCota, executores
from ..motor.revisao import avaliar
from . import diario, historico
from .executor import finalizar
from .modelo import ERRO, OK, SEM_EXECUTOR, Execucao
from .rota import ConsoleDaExecucao

ACAO = "auditar-pr"
MODELOS = ("sonnet", "haiku")


def _anteriores(projeto, alvo, agente, origem, confirmou):
    if not origem:
        return {}
    if not isinstance(origem, str):
        raise ValueError("Identificador de revisão inválido.")
    anterior = historico.registro(origem)
    if anterior is not None and anterior.get("status") == OK:
        raise erros.Conflito("A revisão já foi concluída. Inicie uma nova revisão.")
    if anterior is None:
        if confirmou is not True:
            raise erros.Conflito("Confirme que a execução anterior parou antes de recuperar a revisão.")
        anterior = next(iter(diario.pendentes(projeto["id"], origem)), None)
    if (not anterior or not anterior.get("auditoria") or anterior["projeto"] != projeto["id"]
            or anterior["acao"] != ACAO or anterior["agente"] != agente):
        raise erros.Conflito("A revisão anterior não corresponde ao projeto ou ao revisor.")
    for campo in ("numero", "repositorio", "sha", "base", "assinatura"):
        if anterior["alvo"].get(campo) != alvo[campo]:
            raise erros.Conflito("A versão mudou. Inicie uma nova revisão.")
    return {k: v for k, v in anterior["auditoria"]["resultados"].items()
            if v["decisao"] in ("aprovada", "corrigir")}


def preparar_execucao(projeto, plano, pedido):
    alvo = plano.alvo
    for campo in ("repositorio", "sha", "base", "assinatura"):
        if pedido.get(campo) != alvo[campo]:
            raise erros.Conflito("O conteúdo mudou. Abra a prévia novamente.")
    modelo = pedido.get("modelo")
    if modelo not in MODELOS:
        raise ValueError("Modelo de revisão inválido.")
    partes = pedido.get("partes")
    if (not isinstance(partes, list)
            or any(type(i) is not int or not 1 <= i <= alvo["total"] for i in partes)
            or len(set(partes)) != len(partes)):
        raise ValueError("Selecione partes válidas para revisar.")
    agente = f"claude:{modelo}"
    origem = pedido.get("origem")
    resultados = _anteriores(projeto, alvo, agente, origem, pedido.get("confirmou_parada"))
    if not partes and set(resultados) != {str(i) for i in range(1, alvo["total"] + 1)}:
        raise ValueError("Selecione as partes que faltam revisar.")
    if any(str(i) in resultados for i in partes):
        raise erros.Conflito("Parte já revisada. Para repetir, inicie uma nova revisão.")
    item = Execucao(projeto, f"Revisar PR #{alvo['numero']}", alvo, "auditoria", acao=ACAO)
    item.agente = agente
    item.auditoria = {"origem": origem, "selecionadas": partes, "resultados": resultados}
    return item


def _decidir(item):
    resultados = item.auditoria["resultados"]
    achados = [a for r in resultados.values() for a in r["achados"]]
    for resultado in resultados.values():
        if resultado["decisao"] in ("invalida", "bloqueada"):
            return {**resultado, "achados": achados}
    if achados:
        decisao, motivo = "corrigir", "Confira os apontamentos antes de corrigir e revisar a nova versão."
    elif len(resultados) < item.alvo["total"]:
        decisao, motivo = "parcial", "Ainda há partes por revisar. Continue com a mesma versão do PR."
    else:
        decisao, motivo = "aprovada", "Todas as partes foram revisadas sem apontamentos. A decisão final é sua."
    return {"decisao": decisao, "motivo": motivo, "achados": achados}


def chamar_modelo(item, texto):
    modelo = item.agente.split(":")[1]
    definicao = {"comando": ["claude", "-p", "--model", modelo, "--tools", "", "--strict-mcp-config",
                              "--no-session-persistence", "--output-format", "stream-json", "--verbose"],
                 "formato": "claude-stream"}
    with tempfile.TemporaryDirectory() as pasta:
        return executores.rodar(item.agente, definicao, texto, pasta, ConsoleDaExecucao(item))


def _revisar(item, indice, texto):
    item.escrever(f"▶ Parte {indice} de {item.alvo['total']} · {item.agente}")
    diario.orcamento(item.projeto, agente="claude")
    item.uso["prompt_caracteres"] += len(texto)
    inicio = time.monotonic()
    bruto = chamar_modelo(item, texto)
    revisao = avaliar(bruto)
    item.tentar(item.agente, OK, parte=indice, segundos=round(time.monotonic() - inicio), decisao=revisao["decisao"])
    item.auditoria["resultados"][str(indice)] = revisao
    item.escrever(f"Parte {indice} · {revisao['decisao']} · {revisao['motivo']}")
    diario.atualizar(item)
    return revisao["decisao"]


def _executar(item, plano):
    item.escrever(f"{item.alvo['repositorio']} #{item.alvo['numero']} · {item.alvo['sha']}")
    if item.auditoria["selecionadas"] and not item.cancelada:
        ambiente.exigir_agentes()
    for indice in item.auditoria["selecionadas"]:
        if item.cancelada:
            raise Cancelada()
        auditoria.conferir(item.alvo)
        if item.cancelada:
            raise Cancelada()
        if _revisar(item, indice, plano.partes[indice - 1]) in ("invalida", "bloqueada"):
            break
    if item.cancelada:
        raise Cancelada()
    item.auditoria["checks"] = auditoria.conferir(item.alvo)
    item.auditoria["revisao"] = _decidir(item)
    return OK if item.auditoria["revisao"]["decisao"] == "aprovada" else "pendente"


def rodar_auditoria(item, plano):
    try:
        status = _executar(item, plano)
    except ambiente.Indisponivel as erro:
        item.auditoria["revisao"] = {"decisao": "bloqueada", "motivo": str(erro), "achados": []}
        item.escrever(str(erro))
        status = "pendente"
    except erros.Conflito as erro:
        item.auditoria["revisao"] = {"decisao": "desatualizada", "motivo": str(erro), "achados": []}
        status = "pendente"
    except diario.LimiteDiario as erro:
        item.uso["limite_atingido"] = True
        item.escrever(str(erro))
        status = "pendente"
    except SemCota as erro:
        item.escrever(f"⚠ {erro}")
        status = SEM_EXECUTOR
    except Cancelada:
        status = ERRO
    except Exception as erro:
        item.escrever(f"✖ {erro}")
        status = ERRO
    finally:
        gh.limpar_cache()
    finalizar(item, status)

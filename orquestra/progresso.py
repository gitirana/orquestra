import threading
import time

from . import armazenamento, erros

_trava = threading.Lock()


class DependenciaPendente(erros.Conflito):
    pass


def _arquivo(projeto_id):
    return armazenamento.arquivo_do_projeto("progresso", projeto_id)


def _chave(fase, alvo):
    return str(alvo or "").strip().lstrip("#") if fase["argumentos"] else ""


def _registro(dados, fase, alvo):
    return dados.get(_chave(fase, alvo), {}).get(fase["nome"], {})


def _concluida(fase, registro):
    finais = ("aprovada",) if fase["aprovacao"] else ("concluida", "aprovada")
    return registro.get("status") in finais


def _situacao_da_fase(fase, registro, pendentes):
    marcados = registro.get("criterios", {})
    criterios = [{"texto": c, "ok": bool(marcados.get(c))} for c in fase["criterios"]]
    status = registro.get("status") or ("bloqueada" if pendentes else "pendente")
    return {
        "status": status,
        "pendentes": pendentes,
        "criterios": criterios,
        "pode_concluir": status == "pendente" and all(c["ok"] for c in criterios),
        "pode_aprovar": fase["aprovacao"] and status == "concluida",
        "quando": registro.get("quando"),
    }


def situacao(projeto_id, fases, alvo):
    dados = armazenamento.ler_json(_arquivo(projeto_id), {})
    por_nome = {f["nome"]: f for f in fases}
    resultado = {}
    for fase in fases:
        pendentes = [d for d in fase["depende"]
                     if d in por_nome and not _concluida(por_nome[d], _registro(dados, por_nome[d], alvo))]
        resultado[fase["nome"]] = _situacao_da_fase(fase, _registro(dados, fase, alvo), pendentes)
    return resultado


def _exigir_aberta(atual):
    if atual["status"] not in ("pendente", "bloqueada"):
        raise ValueError("A etapa já está concluída; reabra para alterar")


def _marcar_criterio(fase, atual, registro, criterio, valor):
    _exigir_aberta(atual)
    if criterio not in fase["criterios"]:
        raise ValueError("Critério desconhecido")
    registro.setdefault("criterios", {})[criterio] = bool(valor)


def _concluir(fase, atual, registro, criterio, valor):
    _exigir_aberta(atual)
    if atual["status"] == "bloqueada":
        raise ValueError("Conclua antes: " + ", ".join(atual["pendentes"]))
    if not atual["pode_concluir"]:
        raise ValueError("Marque todos os critérios de conclusão")
    registro["status"] = "concluida"


def _aprovar(fase, atual, registro, criterio, valor):
    if not atual["pode_aprovar"]:
        raise ValueError("Só uma etapa concluída que pede aprovação pode ser aprovada")
    registro["status"] = "aprovada"


def _reabrir(fase, atual, registro, criterio, valor):
    registro.pop("status", None)
    registro.pop("criterios", None)


OPERACOES = {"criterio": _marcar_criterio, "concluir": _concluir, "aprovar": _aprovar, "reabrir": _reabrir}


def alterar(projeto_id, fases, alvo, acao, operacao, criterio=None, valor=None):
    fase = next((f for f in fases if f["nome"] == acao), None)
    if not fase:
        raise ValueError("Ação desconhecida")
    if operacao not in OPERACOES:
        raise ValueError("Operação inválida")
    if fase["argumentos"] and not _chave(fase, alvo):
        raise ValueError("Informe o alvo (ex.: número da issue)")
    with _trava:
        atual = situacao(projeto_id, fases, alvo)[acao]
        dados = armazenamento.ler_json(_arquivo(projeto_id), {})
        registro = dados.setdefault(_chave(fase, alvo), {}).setdefault(acao, {})
        OPERACOES[operacao](fase, atual, registro, criterio, valor)
        registro["quando"] = time.time()
        armazenamento.gravar_json(_arquivo(projeto_id), dados)
    return situacao(projeto_id, fases, alvo)


def remover_tudo(projeto_id):
    with _trava:
        armazenamento.remover_json(_arquivo(projeto_id))


def verificar_dependencias(projeto_id, fases, acao, alvo):
    estado = situacao(projeto_id, fases, alvo).get(acao)
    if estado and estado["pendentes"]:
        raise DependenciaPendente(f"{acao} depende de {', '.join(estado['pendentes'])} para {alvo or 'este projeto'}. "
                                  "Conclua essas etapas ou rode mesmo assim.")

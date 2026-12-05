import re
import threading
import time

from . import armazenamento

_trava = threading.Lock()


class DependenciaPendente(ValueError):
    pass


def _arquivo(projeto_id):
    if not re.fullmatch(r"\w+", projeto_id or ""):
        raise ValueError("Projeto inválido")
    return f"progresso/{projeto_id}.json"


def _alvo(alvo):
    return str(alvo or "").strip().lstrip("#")


def _chave(fase, alvo):
    return _alvo(alvo) if fase["argumentos"] else ""


def _registro(dados, fase, alvo):
    return dados.get(_chave(fase, alvo), {}).get(fase["nome"], {})


def _concluida(fase, registro):
    if fase["aprovacao"]:
        return registro.get("status") == "aprovada"
    return registro.get("status") in ("concluida", "aprovada")


def situacao(projeto_id, fases, alvo):
    dados = armazenamento._ler(_arquivo(projeto_id), {})
    por_nome = {f["nome"]: f for f in fases}
    resultado = {}
    for fase in fases:
        registro = _registro(dados, fase, alvo)
        marcados = registro.get("criterios", {})
        criterios = [{"texto": c, "ok": bool(marcados.get(c))} for c in fase["criterios"]]
        pendentes = [d for d in fase["depende"]
                     if d in por_nome and not _concluida(por_nome[d], _registro(dados, por_nome[d], alvo))]
        status = registro.get("status") or "pendente"
        if status == "pendente" and pendentes:
            status = "bloqueada"
        resultado[fase["nome"]] = {
            "status": status,
            "pendentes": pendentes,
            "criterios": criterios,
            "pode_concluir": status == "pendente" and all(c["ok"] for c in criterios),
            "pode_aprovar": fase["aprovacao"] and status == "concluida",
            "quando": registro.get("quando"),
        }
    return resultado


def alterar(projeto_id, fases, alvo, acao, operacao, criterio=None, valor=None):
    fase = next((f for f in fases if f["nome"] == acao), None)
    if not fase:
        raise ValueError("Ação desconhecida")
    if not _alvo(alvo) and fase["argumentos"]:
        raise ValueError("Informe o alvo (ex.: número da issue)")
    with _trava:
        atual = situacao(projeto_id, fases, alvo)[acao]
        dados = armazenamento._ler(_arquivo(projeto_id), {})
        registro = dados.setdefault(_chave(fase, alvo), {}).setdefault(acao, {})
        if operacao == "criterio":
            if criterio not in fase["criterios"]:
                raise ValueError("Critério desconhecido")
            registro.setdefault("criterios", {})[criterio] = bool(valor)
        elif operacao == "concluir":
            if atual["status"] == "bloqueada":
                raise ValueError("Conclua antes: " + ", ".join(atual["pendentes"]))
            if not atual["pode_concluir"]:
                raise ValueError("Marque todos os critérios de conclusão")
            registro["status"] = "concluida"
        elif operacao == "aprovar":
            if not atual["pode_aprovar"]:
                raise ValueError("Só uma etapa concluída que pede aprovação pode ser aprovada")
            registro["status"] = "aprovada"
        elif operacao == "reabrir":
            registro.pop("status", None)
        else:
            raise ValueError("Operação inválida")
        registro["quando"] = time.time()
        armazenamento._gravar(_arquivo(projeto_id), dados)
    return situacao(projeto_id, fases, alvo)


def verificar_dependencias(projeto_id, fases, acao, alvo):
    estado = situacao(projeto_id, fases, alvo).get(acao)
    if estado and estado["pendentes"]:
        raise DependenciaPendente(f"{acao} depende de {', '.join(estado['pendentes'])} para {alvo or 'este projeto'}. "
                         "Conclua essas etapas ou rode mesmo assim.")

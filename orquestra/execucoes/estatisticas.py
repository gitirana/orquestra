from collections import defaultdict

from .modelo import OK, PULADO

SOMAS_DE_USO = ("entrada", "saida", "cache_lido", "cache_criado", "prompt_caracteres")


def _grupo_vazio():
    return {"execucoes": 0, "ok": 0, "pulos": 0, "entrada": 0, "saida": 0, "cache_lido": 0, "cache_criado": 0,
            "custo": 0.0, "segundos": 0, "prompt_caracteres": 0}


def agregar(registros, projeto=None):
    grupos = defaultdict(_grupo_vazio)
    for registro in registros:
        if projeto and registro["projeto"] != projeto:
            continue
        for tentativa in registro.get("tentativas", []):
            if tentativa["status"] == PULADO:
                grupos[tentativa["agente"]]["pulos"] += 1
        grupo = grupos[registro.get("agente") or "?"]
        dados = registro.get("uso") or {}
        grupo["execucoes"] += 1
        grupo["ok"] += registro.get("status") == OK
        for chave in SOMAS_DE_USO:
            grupo[chave] += dados.get(chave) or 0
        grupo["custo"] += dados.get("custo") or 0
        grupo["segundos"] += round((registro.get("fim") or registro["inicio"]) - registro["inicio"])
    return [{"agente": nome, **valores} for nome, valores in sorted(grupos.items())]

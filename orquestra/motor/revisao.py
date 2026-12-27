import json

from .erros import Parada


class RevisaoPendente(Parada):
    pass


def _objeto(pares):
    if len(dict(pares)) != len(pares):
        raise ValueError
    return dict(pares)


def avaliar(texto):
    try:
        if not isinstance(texto, str) or len(texto) > 64000:
            raise ValueError
        dados = json.loads(texto, object_pairs_hook=_objeto)
        if not isinstance(dados, dict) or set(dados) != {"versao", "decisao", "motivo", "achados"}:
            raise ValueError
        decisao, motivo, achados = dados["decisao"], dados["motivo"], dados["achados"]
        if dados["versao"] != "1" or decisao not in ("aprovada", "corrigir", "bloqueada"):
            raise ValueError
        if not isinstance(motivo, str) or not motivo.strip() or len(motivo) > 500:
            raise ValueError
        if not isinstance(achados, list) or len(achados) > 15:
            raise ValueError
        if decisao == "aprovada" and achados or decisao == "corrigir" and not achados:
            raise ValueError
        for item in achados:
            if not isinstance(item, dict) or set(item) != {"arquivo", "linha", "problema"}:
                raise ValueError
            if type(item["linha"]) is not int or item["linha"] < 1:
                raise ValueError
            if any(not isinstance(v, str) or not v.strip() or len(v) > 1000
                   for v in (item["arquivo"], item["problema"])):
                raise ValueError
        json.dumps(dados, ensure_ascii=False).encode("utf-8")
        return dados
    except (ValueError, RecursionError):
        return {"versao": "1", "decisao": "invalida", "motivo": "Resposta fora do contrato de revisão.", "achados": []}

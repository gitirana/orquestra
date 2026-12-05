from .. import armazenamento

MARCADOR_MODELO = "{modelo}"
MODELO_PADRAO = "padrão"
MODELO_PROIBIDO_NA_RESERVA = "opus"


def montar_comando(agente, modelo, modo):
    base = agente["comando_leitura" if modo == "leitura" else "comando_edicao"]
    comando = []
    for parte in base:
        if parte != MARCADOR_MODELO:
            comando.append(parte)
        elif modelo and modelo != MODELO_PADRAO:
            comando.extend(p.replace(MARCADOR_MODELO, modelo) for p in agente.get("args_modelo", []))
    return comando


def _modelo_inicial(configuracao, nome):
    return (configuracao.get(nome, {}).get("modelos") or [MODELO_PADRAO])[0]


def montar_cadeia(agente, modelo, fallback):
    configuracao = armazenamento.agentes()
    if agente not in configuracao:
        raise ValueError("Agente desconhecido")
    cadeia = [(agente, modelo or _modelo_inicial(configuracao, agente))]
    if not fallback:
        return cadeia
    for item in configuracao[agente].get("fallback", []):
        nome, _, modelo_reserva = item.partition(":")
        par = (nome, modelo_reserva or _modelo_inicial(configuracao, nome))
        if nome in configuracao and par[1] != MODELO_PROIBIDO_NA_RESERVA and par not in cadeia:
            cadeia.append(par)
    return cadeia

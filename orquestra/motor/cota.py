import re

CATEGORIA_INSTALACAO = "instalacao"
CATEGORIA_AUTENTICACAO = "autenticacao"
CATEGORIA_COTA = "cota"
CATEGORIA_APLICACAO = "aplicacao"

SINAIS_DE_COTA = re.compile(
    r"(usage|session) limit reached|hit your (usage )?limit|rate.?limit exceeded|rate_limit_error|"
    r"resource_exhausted|quota exceeded|exceeded your current quota|insufficient_quota|out of credits|"
    r"credits exhausted|credit balance is too low|overloaded_error|weekly limit|5-hour limit",
    re.IGNORECASE,
)
SINAIS_DE_AUTENTICACAO = re.compile(
    r"not logged in|please log ?in|please sign in|login required|authentication failed|401 unauthorized|"
    r"invalid api key|token expired|expired token|invalid_grant|re-?authenticate",
    re.IGNORECASE,
)
CARACTERES_PARA_DIAGNOSTICO = 4000


def diagnosticar(saida):
    trecho = saida[-CARACTERES_PARA_DIAGNOSTICO:]
    if SINAIS_DE_COTA.search(trecho):
        return CATEGORIA_COTA
    if SINAIS_DE_AUTENTICACAO.search(trecho):
        return CATEGORIA_AUTENTICACAO
    return CATEGORIA_APLICACAO


def sem_cota(saida):
    return diagnosticar(saida) == CATEGORIA_COTA

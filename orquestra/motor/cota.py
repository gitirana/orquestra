import re

SINAIS_DE_COTA = re.compile(
    r"quota|rate.?limit|usage limit|limit reached|resource_exhausted|too many requests|out of credits|"
    r"credits exhausted|\b429\b|exceeded your",
    re.IGNORECASE,
)
CARACTERES_PARA_DIAGNOSTICO = 4000


def sem_cota(saida):
    return bool(SINAIS_DE_COTA.search(saida[-CARACTERES_PARA_DIAGNOSTICO:]))

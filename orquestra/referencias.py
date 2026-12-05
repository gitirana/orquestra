import re

URL = re.compile(r"https?://", re.I)
PR = re.compile(r"(?:pr|pull)\s*#?(\d+)", re.I)
ISSUE = re.compile(r"(?:issue\s*)?#(\d+)", re.I)
EXECUCAO = re.compile(r"(?:exec|execu[cç][aã]o)\s*:?\s*(\w+)", re.I)
PARECE_ARQUIVO = re.compile(r"[\\/.]")
NO_TEXTO = re.compile(
    r"(?P<url>https?://[^\s)>\]]+[^\s)>\].,;:!?])"
    r"|(?P<pr>\bPR\s*#\d+)"
    r"|(?P<issue>(?<![\w&/])#\d+\b)"
    r"|(?P<execucao>\bexec:\w+)"
    r"|`(?P<codigo>[^`\n]+)`",
    re.I,
)


def _github(repositorio, caminho):
    return f"https://github.com/{repositorio}/{caminho}" if repositorio else ""


def resolver(texto, repositorio=""):
    texto = (texto or "").strip()
    if URL.match(texto):
        return {"texto": texto, "tipo": "link", "url": texto}
    encontrado = PR.fullmatch(texto)
    if encontrado:
        numero = int(encontrado.group(1))
        return {"texto": f"PR #{numero}", "tipo": "pr", "numero": numero, "url": _github(repositorio, f"pull/{numero}")}
    encontrado = ISSUE.fullmatch(texto)
    if encontrado:
        numero = int(encontrado.group(1))
        return {"texto": f"#{numero}", "tipo": "issue", "numero": numero, "url": _github(repositorio, f"issues/{numero}")}
    encontrado = EXECUCAO.fullmatch(texto)
    if encontrado:
        return {"texto": f"execução {encontrado.group(1)}", "tipo": "execucao", "id": encontrado.group(1), "url": ""}
    tipo = "arquivo" if PARECE_ARQUIVO.search(texto) and " " not in texto else "nota"
    return {"texto": texto, "tipo": tipo, "url": ""}


def _texto(valor):
    return {"tipo": "texto", "texto": valor}


def segmentar(linha, repositorio=""):
    segmentos, posicao = [], 0
    for encontrado in NO_TEXTO.finditer(linha):
        if encontrado.start() > posicao:
            segmentos.append(_texto(linha[posicao:encontrado.start()]))
        codigo = encontrado.group("codigo")
        if codigo is None:
            segmentos.append(resolver(encontrado.group(0), repositorio))
        else:
            referencia = resolver(codigo, repositorio)
            segmentos.append(referencia if referencia["tipo"] != "nota" else {"tipo": "codigo", "texto": codigo})
        posicao = encontrado.end()
    if posicao < len(linha):
        segmentos.append(_texto(linha[posicao:]))
    return segmentos

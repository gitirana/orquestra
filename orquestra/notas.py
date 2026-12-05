import re

from . import referencias

SECOES_PADRAO = ("Objetivo", "Como rodar", "Decisões", "Referências")
TITULO_PADRAO = "Notas"
CABECALHO = re.compile(r"^#{1,3}\s+(.+?)\s*#*$")
MARCADOR = re.compile(r"^\s*[-*•]\s+")


def modelo():
    return "\n\n".join(f"## {titulo}\n" for titulo in SECOES_PADRAO).strip() + "\n"


def _item(linha, repositorio):
    marcador = MARCADOR.match(linha)
    conteudo = linha[marcador.end():] if marcador else linha.strip()
    return {"marcador": bool(marcador), "segmentos": referencias.segmentar(conteudo, repositorio)}


def estruturar(texto, repositorio=""):
    secoes, atual = [], None
    for linha in (texto or "").splitlines():
        cabecalho = CABECALHO.match(linha.strip())
        if cabecalho:
            atual = {"titulo": cabecalho.group(1), "itens": []}
            secoes.append(atual)
            continue
        if not linha.strip():
            continue
        if atual is None:
            atual = {"titulo": TITULO_PADRAO, "itens": []}
            secoes.append(atual)
        atual["itens"].append(_item(linha, repositorio))
    return [secao for secao in secoes if secao["itens"]]


def com_secoes(projeto):
    return {**projeto, "secoes": estruturar(projeto.get("notas"), projeto.get("repositorio"))}

import re

from . import referencias

SECOES_PADRAO = ("Objetivo", "Como rodar", "Decisões", "Referências")
CABECALHO = re.compile(r"^#{1,3}\s+(.+?)(?:\s+#+)?\s*$")
MARCADOR = re.compile(r"^\s*[-*•]\s+")
NUMERADO = re.compile(r"^\s*\d+[.)]\s+")
PARAGRAFO, LISTA, LISTA_NUMERADA = "paragrafo", "lista", "lista-numerada"


def modelo():
    return "\n\n".join(f"## {titulo}\n" for titulo in SECOES_PADRAO).strip() + "\n"


def _tipo_e_conteudo(linha):
    for padrao, tipo in ((MARCADOR, LISTA), (NUMERADO, LISTA_NUMERADA)):
        encontrado = padrao.match(linha)
        if encontrado:
            return tipo, linha[encontrado.end():]
    return PARAGRAFO, linha.strip()


def _acrescentar(blocos, linha, repositorio):
    tipo, conteudo = _tipo_e_conteudo(linha)
    segmentos = referencias.segmentar(conteudo, repositorio)
    if tipo == PARAGRAFO:
        blocos.append({"tipo": PARAGRAFO, "segmentos": segmentos})
    elif blocos and blocos[-1]["tipo"] == tipo:
        blocos[-1]["itens"].append(segmentos)
    else:
        blocos.append({"tipo": tipo, "itens": [segmentos]})


def estruturar(texto, repositorio=""):
    secoes = [{"titulo": "", "blocos": []}]
    for linha in (texto or "").splitlines():
        cabecalho = CABECALHO.match(linha.strip())
        if cabecalho:
            secoes.append({"titulo": cabecalho.group(1), "blocos": []})
        elif linha.strip():
            _acrescentar(secoes[-1]["blocos"], linha, repositorio)
    return [secao for secao in secoes if secao["blocos"]]


def com_secoes(projeto):
    return {**projeto, "secoes": estruturar(projeto.get("notas"), projeto.get("repositorio"))}

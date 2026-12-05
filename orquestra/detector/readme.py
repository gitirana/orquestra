import re

from .arquivos import ler

TAMANHO_MINIMO = 30
LIMITE_NOTAS = 320
INICIOS_IGNORADOS = ("#", "<", "```", "---", "|")
INICIOS_DE_LISTA_OU_IMAGEM = ("![", "[![", "- ", "* ", "1. ", ">")
MAXIMO_DE_LINKS = 3


def _limpar_markdown(texto):
    texto = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", texto)
    return re.sub(r"[*_`]{1,3}", "", texto).strip()


def _cortar(texto, limite=LIMITE_NOTAS):
    if len(texto) <= limite:
        return texto
    corte = texto[:limite]
    return corte[: corte.rfind(". ") + 1] if ". " in corte else corte.rsplit(" ", 1)[0] + "…"


def _paragrafos(texto):
    paragrafos, atual = [], []
    for linha in texto.splitlines() + [""]:
        limpa = linha.strip()
        if limpa and not limpa.startswith(INICIOS_IGNORADOS):
            atual.append(limpa)
            continue
        if atual:
            paragrafos.append(" ".join(atual))
            atual = []
    return paragrafos


def _citacao(paragrafos):
    for paragrafo in paragrafos:
        if paragrafo.startswith(">"):
            texto = _limpar_markdown(re.sub(r"^>\s*", "", paragrafo.replace(" > ", " ")))
            if len(texto) >= TAMANHO_MINIMO:
                return _cortar(texto)
    return ""


def _primeiro_texto(paragrafos):
    for paragrafo in paragrafos:
        if paragrafo.startswith(INICIOS_DE_LISTA_OU_IMAGEM) or len(re.findall(r"\]\(", paragrafo)) >= MAXIMO_DE_LINKS:
            continue
        texto = _limpar_markdown(paragrafo)
        if len(texto) >= TAMANHO_MINIMO:
            return _cortar(texto)
    return ""


def notas(pasta):
    paragrafos = _paragrafos(ler(pasta / "README.md"))
    return _citacao(paragrafos) or _primeiro_texto(paragrafos)

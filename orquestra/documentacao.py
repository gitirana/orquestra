import re
from pathlib import Path

from . import erros
from .detector.arquivos import ler

ARQUIVOS_DE_RAIZ = ("README.md", "CLAUDE.md", "AGENTS.md", "GEMINI.md", "CONTRIBUTING.md", "CHANGELOG.md")
PASTAS = ("specs", "spec", "docs", "doc", "adr", "adrs")
IGNORADAS = {"node_modules", ".git", ".dart_tool", "build", "dist", "venv", ".venv", "__pycache__"}
LIMITE_ARQUIVOS = 300
GRUPOS = ("Specs", "Decisões (ADRs)", "Requisitos e plano", "Guias")
PASTAS_DE_SPEC = {"specs", "spec"}
PASTAS_DE_ADR = {"adr", "adrs", "decisoes", "decisions"}
PLANO = re.compile(r"requisit|roadmap|plano|plan\b|arquitetura|architecture|modelo|escopo|prd", re.IGNORECASE)
TITULO = re.compile(r"^#\s+(.+?)\s*#*\s*$", re.MULTILINE)


def _grupo(partes):
    pastas = {p.lower() for p in partes[:-1]}
    if pastas & PASTAS_DE_SPEC:
        return GRUPOS[0]
    if pastas & PASTAS_DE_ADR:
        return GRUPOS[1]
    if PLANO.search(partes[-1]):
        return GRUPOS[2]
    return GRUPOS[3]


def _arquivos_markdown(raiz):
    encontrados = [raiz / nome for nome in ARQUIVOS_DE_RAIZ if (raiz / nome).is_file()]
    for pasta in PASTAS:
        base = raiz / pasta
        if base.is_dir():
            encontrados += sorted(a for a in base.rglob("*.md") if not IGNORADAS & set(a.relative_to(raiz).parts))
    return list(dict.fromkeys(encontrados))[:LIMITE_ARQUIVOS]


def _titulo(arquivo):
    encontrado = TITULO.search(ler(arquivo))
    return encontrado.group(1) if encontrado else arquivo.stem


def listar(projeto):
    raiz = Path(projeto.get("caminho") or "")
    grupos = {nome: [] for nome in GRUPOS}
    if raiz.is_dir():
        for arquivo in _arquivos_markdown(raiz):
            partes = arquivo.relative_to(raiz).parts
            grupos[_grupo(partes)].append({"caminho": "/".join(partes), "titulo": _titulo(arquivo)})
    return {"grupos": [{"nome": nome, "arquivos": arquivos} for nome, arquivos in grupos.items() if arquivos]}


def abrir(projeto, caminho):
    raiz = Path(projeto.get("caminho") or "")
    try:
        arquivo = (raiz / (caminho or "")).resolve()
        arquivo.relative_to(raiz.resolve())
    except (ValueError, OSError):
        raise erros.NaoEncontrado("Arquivo fora do projeto")
    if arquivo.suffix.lower() != ".md" or not arquivo.is_file():
        raise erros.NaoEncontrado("Documento não encontrado")
    return {"caminho": caminho, "texto": ler(arquivo)}

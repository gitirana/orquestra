from pathlib import Path

from . import ferramentas, links, readme, repositorio

__all__ = ["detectar"]

ARQUIVO_ROTAS = Path("scripts") / "ia" / "rotas.json"
PREFIXOS_FIGMA = ("Figma", "FigJam")


def detectar(caminho):
    pasta = Path(caminho).expanduser()
    if not pasta.is_dir():
        raise ValueError("Pasta não encontrada")
    resultado = {
        "nome": pasta.name,
        "repositorio": repositorio.de_origem(pasta),
        "rotas": ARQUIVO_ROTAS.as_posix() if (pasta / ARQUIVO_ROTAS).is_file() else "",
        "ferramentas": ferramentas.detectar(pasta),
        "notas": readme.notas(pasta),
        "links": [],
        "projeto_github": None,
        "projetos_encontrados": 0,
    }
    links_da_pasta = links.da_pasta(pasta)
    if resultado["repositorio"]:
        github = repositorio.do_github(resultado["repositorio"])
        links_da_pasta = github["links"] + links_da_pasta
        resultado["projeto_github"] = github["projeto_github"]
        resultado["projetos_encontrados"] = github["projetos_encontrados"]
        resultado["notas"] = resultado["notas"] or github["descricao"]
    resultado["links"] = links.sem_repetidos(links_da_pasta)
    if any(l["rotulo"].startswith(PREFIXOS_FIGMA) for l in resultado["links"]) and "Figma" not in resultado["ferramentas"]:
        resultado["ferramentas"].append("Figma")
    return resultado

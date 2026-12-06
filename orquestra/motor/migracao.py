import runpy

from .erros import Parada

ARQUIVO_LEGADO = "fluxo.py"
CAMPOS = ("comando", "stdin", "interativo")


def executores_legados(projeto):
    arquivo = projeto.arquivo_rotas.with_name(ARQUIVO_LEGADO)
    if not arquivo.is_file():
        raise Parada(f"Não achei {arquivo}")
    definicoes = runpy.run_path(str(arquivo), run_name="fluxo_legado").get("EXECUTORES")
    if not isinstance(definicoes, dict) or not definicoes:
        raise Parada(f"{arquivo} não define EXECUTORES")
    return {nome: {c: d[c] for c in CAMPOS if c in d} for nome, d in definicoes.items()}


def migrar(projeto):
    rotas = dict(projeto.rotas)
    if rotas.get("executores"):
        return []
    rotas["executores"] = executores_legados(projeto)
    projeto.gravar_rotas(rotas)
    return list(rotas["executores"])

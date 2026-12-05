import json
import os
import re
from pathlib import Path

VARIAVEL_PASTA = "ORQUESTRA_DADOS"
IDENTIFICADOR = re.compile(r"\w+")


def pasta():
    return Path(os.environ.get(VARIAVEL_PASTA) or Path.home() / ".orquestra")


def caminho(nome):
    return pasta() / nome


def ler_json(nome, padrao):
    arquivo = caminho(nome)
    if not arquivo.exists():
        return padrao
    return json.loads(arquivo.read_text(encoding="utf-8"))


def gravar_json(nome, dados):
    destino = caminho(nome)
    destino.parent.mkdir(parents=True, exist_ok=True)
    temporario = destino.with_name(destino.name + ".tmp")
    temporario.write_text(json.dumps(dados, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    temporario.replace(destino)


def arquivo_do_projeto(subpasta, projeto_id):
    if not IDENTIFICADOR.fullmatch(projeto_id or ""):
        raise ValueError("Projeto inválido")
    return f"{subpasta}/{projeto_id}.json"


def remover_json(nome):
    caminho(nome).unlink(missing_ok=True)

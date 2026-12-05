import os
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("ORQUESTRA_DADOS", tempfile.mkdtemp())
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def agente_falso(codigo):
    return {"comando_edicao": [sys.executable, "-c", codigo], "comando_leitura": [sys.executable, "-c", codigo],
            "args_modelo": [], "modelos": ["padrão"], "formato": "texto", "fallback": []}


def esperar(consultar, identificador, limite=10):
    fim = time.time() + limite
    while time.time() < fim:
        dados = consultar(identificador)
        if dados["status"] != "rodando":
            return dados
        time.sleep(0.05)
    raise AssertionError("execução não terminou")


def esperar_linha(consultar, identificador, trecho, limite=10):
    fim = time.time() + limite
    while time.time() < fim:
        if any(trecho in linha for linha in consultar(identificador)["linhas"]):
            return
        time.sleep(0.05)
    raise AssertionError(f"a linha '{trecho}' não apareceu")

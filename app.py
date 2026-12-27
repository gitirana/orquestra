import argparse
import sys
import threading
import webbrowser
from pathlib import Path

from orquestra import VERSAO, armazenamento
from orquestra.servidor import Manipulador, Servidor

INSTALACAO = "instalacao.json"


def principal():
    for saida in (sys.stdout, sys.stderr):
        if hasattr(saida, "reconfigure"):
            saida.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Orquestrador local de projetos e agentes de IA")
    parser.add_argument("--versao", action="version", version=f"Orquestra {VERSAO}")
    parser.add_argument("--porta", type=int, default=8765)
    parser.add_argument("--sem-navegador", action="store_true")
    opcoes = parser.parse_args()
    armazenamento.gravar_json(INSTALACAO, {"caminho": str(Path(__file__).resolve().parent)})
    try:
        servidor = Servidor(("127.0.0.1", opcoes.porta), Manipulador)
    except OSError as erro:
        sys.exit(f"Não foi possível abrir a porta {opcoes.porta} ({erro}). "
                 "Provavelmente há outro orquestra rodando: encerre-o ou use --porta.")
    url = f"http://127.0.0.1:{opcoes.porta}/"
    print(f"orquestra em {url}  (Ctrl+C para sair)")
    if not opcoes.sem_navegador:
        threading.Timer(0.6, webbrowser.open, [url]).start()
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        print("\nencerrado")


if __name__ == "__main__":
    principal()

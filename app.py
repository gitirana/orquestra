import argparse
import sys
import threading
import webbrowser
from http.server import ThreadingHTTPServer
from pathlib import Path

from orquestra import armazenamento
from orquestra.servidor import Manipulador

INSTALACAO = "instalacao.json"


def principal():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Orquestrador local de projetos e agentes de IA")
    parser.add_argument("--porta", type=int, default=8765)
    parser.add_argument("--sem-navegador", action="store_true")
    opcoes = parser.parse_args()
    armazenamento.gravar_json(INSTALACAO, {"caminho": str(Path(__file__).resolve().parent)})
    servidor = ThreadingHTTPServer(("127.0.0.1", opcoes.porta), Manipulador)
    servidor.daemon_threads = True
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

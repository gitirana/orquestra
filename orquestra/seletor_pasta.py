import base64
import os
import subprocess
import sys
from pathlib import Path

from . import processos, projetos

RECURSOS = Path(__file__).resolve().parent / "recursos"
SCRIPT_WINDOWS = RECURSOS / "seletor_windows.ps1"
CODIGO_WINDOWS = RECURSOS / "SeletorDePasta.cs"
SCRIPT_TK = RECURSOS / "seletor_tk.py"
TEMPO_MAXIMO = 900
TITULO = "Escolha a pasta do projeto"
SELETORES_LINUX = ("zenity", "kdialog")
MARCAS_DE_FALHA = (
    "cannot open display",
    "could not open display",
    "sem display",
    "failed to open display",
    "could not connect to display",
    "no qt platform plugin could be initialized",
)


def _comando(inicial):
    if os.name == "nt" and processos.existe("powershell"):
        script = SCRIPT_WINDOWS.read_text(encoding="utf-8")
        codificado = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
        ambiente = dict(os.environ, ORQUESTRA_INICIAL=inicial,
                        ORQUESTRA_SELETOR_CS=CODIGO_WINDOWS.read_text(encoding="utf-8"))
        return ["powershell", "-NoProfile", "-STA", "-ExecutionPolicy", "Bypass", "-EncodedCommand", codificado], ambiente
    if sys.platform.startswith("linux"):
        if processos.existe("zenity"):
            return ["zenity", "--file-selection", "--directory", f"--title={TITULO}",
                    f"--filename={inicial.rstrip('/') + '/'}"], None
        if processos.existe("kdialog"):
            return ["kdialog", "--getexistingdirectory", inicial, "--title", TITULO], None
    return [sys.executable, str(SCRIPT_TK), inicial], None


def _pasta_inicial(inicial):
    if inicial and Path(inicial).expanduser().is_dir():
        return inicial
    existentes = [Path(p["caminho"]) for p in projetos.listar() if Path(p["caminho"]).is_dir()]
    return str(existentes[-1].parent) if existentes else str(Path.home())


def _falha_de_abertura(stderr):
    texto = (stderr or "").lower()
    return any(marca in texto for marca in MARCAS_DE_FALHA)


def escolher(inicial=""):
    comando, ambiente = _comando(_pasta_inicial(inicial))
    try:
        resultado = subprocess.run(processos.resolver(comando), capture_output=True, text=True, encoding="utf-8",
                                   errors="replace", timeout=TEMPO_MAXIMO, creationflags=processos.SEM_JANELA,
                                   env=ambiente)
    except subprocess.TimeoutExpired:
        return {"caminho": ""}
    if comando[0] in SELETORES_LINUX and resultado.returncode == 1 and not _falha_de_abertura(resultado.stderr):
        return {"caminho": ""}
    if resultado.returncode != 0:
        detalhe = (resultado.stderr or "").strip().splitlines()[-1:] or [""]
        raise ValueError(f"Não foi possível abrir o seletor de pastas. {detalhe[0]}".strip())
    escolhida = resultado.stdout.strip()
    return {"caminho": str(Path(escolhida)) if escolhida else ""}

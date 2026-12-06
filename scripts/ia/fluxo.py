import json
import os
import sys
from pathlib import Path

ARQUIVO = Path(__file__).resolve()
RAIZ = ARQUIVO.parents[2]
INSTALACAO = Path(os.environ.get("ORQUESTRA_DADOS") or Path.home() / ".orquestra") / "instalacao.json"


def candidatos():
    yield os.environ.get("ORQUESTRA")
    yield RAIZ
    try:
        yield json.loads(INSTALACAO.read_text(encoding="utf-8")).get("caminho")
    except (OSError, ValueError, AttributeError):
        return


def usar_utf8():
    for fluxo in (sys.stdout, sys.stderr):
        if hasattr(fluxo, "reconfigure"):
            fluxo.reconfigure(encoding="utf-8")


def orquestra():
    for candidato in candidatos():
        if candidato and (Path(candidato) / "orquestra" / "motor").is_dir():
            return Path(candidato)
    sys.exit("Não achei o Orquestra. Abra o app uma vez ou defina a variável ORQUESTRA com a pasta dele.")


if __name__ == "__main__":
    usar_utf8()
    sys.path.insert(0, str(orquestra()))
    from orquestra.motor.cli import principal

    rotas = ARQUIVO.with_name("rotas.json").relative_to(RAIZ).as_posix()
    sys.exit(principal([*sys.argv[1:], "--projeto", str(RAIZ), "--rotas", rotas]))

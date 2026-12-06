import os
import shutil
import uuid
from contextlib import contextmanager
from pathlib import Path

PELO_STDIN = "stdin"
PELO_ARGUMENTO = "argumento"
LIMITE_ARGUMENTO = 24000
PASTA_PROMPTS = Path(".ai") / "prompts"
EXTENSOES_DE_LOTE = (".cmd", ".bat")
CONVITE = "Leia o arquivo {caminho} e siga o pedido escrito nele. Ele contém a tarefa completa."


@contextmanager
def entregar(comando, prompt, raiz, modo):
    if modo != PELO_ARGUMENTO:
        yield list(comando), prompt
        return
    if len(prompt) <= LIMITE_ARGUMENTO and not passa_pelo_cmd(comando[0]):
        yield [*comando, prompt], None
        return
    raiz = Path(raiz)
    arquivo = raiz / PASTA_PROMPTS / f"{uuid.uuid4().hex[:10]}.md"
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    arquivo.write_text(prompt, encoding="utf-8")
    try:
        yield [*comando, CONVITE.format(caminho=arquivo.relative_to(raiz).as_posix())], None
    finally:
        arquivo.unlink(missing_ok=True)


def passa_pelo_cmd(executavel):
    caminho = shutil.which(executavel) or executavel
    return os.name == "nt" and caminho.lower().endswith(EXTENSOES_DE_LOTE)

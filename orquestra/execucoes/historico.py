import json
from collections import deque

from .. import armazenamento

LIMITE_REGISTROS = 2000


def _arquivo_historico():
    return armazenamento.caminho("execucoes.jsonl")


def _arquivo_log(identificador):
    return armazenamento.caminho("logs") / f"{identificador}.log"


def gravar(registro, linhas):
    log = _arquivo_log(registro["id"])
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text("\n".join(linhas), encoding="utf-8")
    with _arquivo_historico().open("a", encoding="utf-8") as historico:
        historico.write(json.dumps(registro, ensure_ascii=False) + "\n")


def registros():
    arquivo = _arquivo_historico()
    if not arquivo.exists():
        return
    with arquivo.open("rb") as fonte:
        posicoes = deque(maxlen=LIMITE_REGISTROS)
        posicao = 0
        for linha in fonte:
            posicoes.append(posicao)
            posicao += len(linha)
        if not posicoes:
            return
        fonte.seek(posicoes[0])
        for _ in posicoes:
            try:
                yield json.loads(fonte.readline().decode("utf-8", "replace"))
            except json.JSONDecodeError:
                continue


def registro(identificador):
    return next((r for r in registros() if r["id"] == identificador), None)


def linhas_do_log(identificador):
    log = _arquivo_log(identificador)
    return log.read_text(encoding="utf-8", errors="replace").splitlines() if log.exists() else []

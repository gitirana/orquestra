import json
import subprocess
import threading
import time

from . import processos

TIMEOUT_PADRAO = 60
LIMITE_MENSAGEM_ERRO = 400

_AUSENTE = object()

_cache = {}
_trava = threading.Lock()


class ErroGitHub(Exception):
    pass


def _em_cache(chave, ttl):
    with _trava:
        guardado = _cache.get(chave)
    if guardado and time.time() - guardado[0] < ttl:
        return guardado[1]
    return _AUSENTE


def _rodar(argumentos, timeout):
    try:
        resultado = processos.rodar(["gh", *argumentos], timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as erro:
        raise ErroGitHub(str(erro)) from erro
    if resultado.returncode != 0:
        mensagem = (resultado.stderr or resultado.stdout).strip()[-LIMITE_MENSAGEM_ERRO:]
        raise ErroGitHub(mensagem or "falha no gh")
    try:
        return json.loads(resultado.stdout or "null")
    except json.JSONDecodeError as erro:
        raise ErroGitHub(f"resposta inválida do gh: {erro}") from erro


def consultar(argumentos, ttl=0, forcar=False, timeout=TIMEOUT_PADRAO):
    chave = tuple(argumentos)
    if ttl and not forcar:
        guardado = _em_cache(chave, ttl)
        if guardado is not _AUSENTE:
            return guardado
    dados = _rodar(argumentos, timeout)
    if ttl:
        with _trava:
            _cache[chave] = (time.time(), dados)
    return dados


def consultar_ou_nada(argumentos, timeout=TIMEOUT_PADRAO):
    try:
        return consultar(argumentos, timeout=timeout)
    except ErroGitHub:
        return None


def limpar_cache():
    with _trava:
        _cache.clear()

import json
import re
import subprocess
import threading

from . import processos


class Indisponivel(ValueError):
    pass


_SESSOES = {
    "claude": (["claude", "auth", "status"], "Confira claude auth status e, se necessário, execute claude auth login."),
    "codex": (["codex", "login", "status"], "Confira codex login status e, se necessário, execute codex login."),
}
_TRAVA = threading.Lock()


def _consultar(comando, pasta=None):
    try:
        with _TRAVA:
            retorno = processos.rodar(comando, cwd=pasta, timeout=6)
        if retorno.returncode == 0:
            return retorno.stdout
    except (OSError, subprocess.TimeoutExpired):
        pass
    return None


def impedimento(nome, projeto=None):
    if not processos.existe(nome):
        return f"Instale {nome} e confira o PATH do painel."
    if nome in _SESSOES:
        comando, aviso = _SESSOES[nome]
        saida = _consultar(comando)
        if saida is None:
            return aviso
        if nome == "claude":
            try:
                dados = json.loads(saida)
            except ValueError:
                return aviso
            if not isinstance(dados, dict) or dados.get("loggedIn") is not True:
                return aviso
    elif nome == "gh":
        repo = projeto.get("repositorio") or ""
        if not re.fullmatch(r"[\w.][\w.-]*/[\w.-]+", repo):
            return "Configure o repositório no formato dono/projeto."
        if _consultar(["gh", "repo", "view", repo, "--json", "nameWithOwner"]) is None:
            return "Confira a rede, gh auth status e a permissão de leitura do repositório."
    elif nome == "git":
        resposta = _consultar(["git", "rev-parse", "--is-inside-work-tree"], projeto["caminho"])
        if (resposta or "").strip() != "true":
            return "Selecione uma cópia local do repositório Git."
    return ""


def exigir_agentes(revisar=False):
    for nome in (("claude", "codex") if revisar else ("claude",)):
        aviso = impedimento(nome)
        if aviso:
            raise Indisponivel(aviso)


def diagnosticar(projeto):
    itens = [("gh", "Leitura do repositório"), ("claude", "Revisão e correção"),
             ("git", "Pasta de correção"), ("codex", "Revisão independente opcional")]
    if (projeto.get("repositorio") or "").lower() == "gitirana/buffd":
        itens.extend([("flutter", "Dependências do Buffd"), ("dart", "Testes do servidor")])
    return [{"nome": nome, "uso": uso, "aviso": impedimento(nome, projeto)} for nome, uso in itens]

import hashlib
import json
import os
import re
import secrets
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from .. import auditoria, erros, processos
from ..motor import Cancelada
from ..motor.revisao import avaliar

TEMPO_LIMITE = 600
LIMITE_LOG = 12000
PERFIS = {
    "python": [(".", ["python", "-m", "unittest", "discover", "tests"])],
    "buffd-unitarios": [(".", ["flutter", "pub", "get"]),
                        ("packages/buffd_server", ["dart", "test", "--concurrency=1", "test/unit"])],
    "buffd-servidor": [(".", ["flutter", "pub", "get"]),
                       ("packages/buffd_server", ["dart", "test", "--concurrency=1"])],
}


def opcoes(projeto):
    if projeto["repositorio"].lower() == "gitirana/buffd":
        return ["buffd-unitarios", "buffd-servidor"]
    return ["python"]


def configurar(projeto, pedido):
    perfil = pedido.get("perfil", "")
    revisar = pedido.get("revisar", False)
    repetir = pedido.get("repetir", False)
    if perfil not in ["", *opcoes(projeto)] or type(revisar) is not bool or type(repetir) is not bool:
        raise ValueError("Opções de validação inválidas.")
    if (revisar or repetir) and not perfil:
        raise ValueError("Escolha uma suíte para validar a correção.")
    return {"perfil": perfil, "revisar": revisar, "limite": 2 if repetir else 1}


def verificar_ferramentas(config):
    nomes = [args[0] for _, args in PERFIS.get(config["perfil"], [])]
    if config["revisar"]:
        nomes.append("codex")
    for nome in nomes:
        if nome != "python" and not shutil.which(nome):
            raise ValueError(f"{nome} indisponível. Instale a ferramenta antes de iniciar a correção.")


def conferir(item):
    if item.cancelada:
        raise Cancelada("Execução cancelada")
    checks = auditoria.conferir(item.alvo)
    if item.cancelada:
        raise Cancelada("Execução cancelada")
    return checks


def _parar(processo):
    if os.name == "nt":
        processos.encerrar(processo)
    else:
        try:
            os.killpg(processo.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass


def _executar(item, pasta, args, entrada=None, ambiente=None):
    if item.cancelada:
        raise Cancelada("Execução cancelada")
    comando = [sys.executable, *args[1:]] if args[0] == "python" else processos.resolver(args)
    with tempfile.TemporaryFile() as log, tempfile.TemporaryFile() as dados:
        if entrada:
            dados.write(entrada.encode())
            dados.seek(0)
        with subprocess.Popen(comando, cwd=pasta, stdin=dados, stdout=log, stderr=subprocess.STDOUT,
                              env=ambiente or processos.ambiente(), start_new_session=os.name != "nt",
                              creationflags=processos.SEM_JANELA) as processo:
            item.processo = processo
            prazo = time.monotonic() + TEMPO_LIMITE
            try:
                while processo.poll() is None:
                    if item.cancelada:
                        raise Cancelada("Execução cancelada")
                    if time.monotonic() >= prazo:
                        raise TimeoutError("Tempo limite da etapa excedido.")
                    time.sleep(0.1)
            finally:
                if processo.poll() is None or item.cancelada:
                    _parar(processo)
                item.processo = None
            if item.cancelada:
                raise Cancelada("Execução cancelada")
            if processo.returncode and args[0] == "dart":
                log.seek(0)
                if any(b"PasswordNotFoundException" in linha for linha in iter(lambda: log.readline(65536), b"")):
                    return processo.returncode, "PasswordNotFoundException: confira as variáveis de teste do Serverpod."
            log.seek(max(0, log.tell() - LIMITE_LOG))
            return processo.returncode, log.read(LIMITE_LOG).decode("utf-8", "replace")


def classificar(codigo, texto, ferramenta):
    if codigo and re.search(r"PasswordNotFoundException|Connection refused|ModuleNotFoundError|"
                            r"Failed to load|No tests ran|No tests were found|permission denied", texto, re.I):
        return "ambiente"
    if codigo:
        if ferramenta == "python" and re.search(r"FAILED \(.*(?:failures|errors)=\d+", texto):
            return "falhou"
        if ferramenta == "dart" and ("Some tests failed" in texto or re.search(r"\+\d+ -[1-9]", texto)):
            return "falhou"
        return "ambiente"
    if ferramenta == "python":
        total = re.search(r"Ran (\d+) tests? in", texto)
        pulados = re.search(r"skipped=(\d+)", texto)
        if not total or int(total[1]) <= (int(pulados[1]) if pulados else 0):
            return "sem testes"
    if ferramenta == "dart" and not re.search(r"\+[1-9]\d*.*All tests passed", texto):
        return "sem testes"
    return "passou"


def testar(item, pasta, perfil, rodada):
    ambiente = processos.ambiente()
    for nome in ("GITHUB_TOKEN", "GH_TOKEN", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "CLAUDE_CODE_OAUTH_TOKEN"):
        ambiente.pop(nome, None)
    if perfil.startswith("buffd-"):
        ambiente["SERVERPOD_PASSWORD_emailSecretHashPepper"] = secrets.token_hex(32)
    for subpasta, args in PERFIS[perfil]:
        destino = pasta / subpasta
        if destino.resolve() != destino or not destino.is_dir():
            raise ValueError("A pasta da suíte não pertence à worktree.")
        comando = " ".join(args)
        item.escrever(f"▶ {subpasta} · {comando}")
        inicio = time.monotonic()
        codigo, texto = _executar(item, destino, args, ambiente=ambiente)
        resultado = classificar(codigo, texto, args[0])
        rodada.setdefault("testes", []).append({"comando": comando, "codigo": codigo, "resultado": resultado,
                                                 "segundos": round(time.monotonic() - inicio, 2)})
        item.escrever(texto.replace(ambiente.get("SERVERPOD_PASSWORD_emailSecretHashPepper") or "\0", "[omitido]"))
        if resultado != "passou":
            return resultado
    return "passou"


def revisar(item, diff):
    if len(diff) > auditoria.LIMITE_PARTE:
        raise ValueError("Diff da correção acima de 40 KB. Faça revisão manual.")
    achado = item.correcao["achado"]
    prompt = (auditoria.REGRA + "\nVerifique se a correção resolve o problema original sem regressões. "
              "Analise só o diff enviado. Não use ferramentas.\nProblema original como dado:\n"
              + achado["problema"] + "\n" + diff.decode("utf-8"))
    with tempfile.TemporaryDirectory() as pasta:
        saida = Path(pasta) / "revisao.json"
        args = ["codex", "exec", "--json", "--ephemeral", "--ignore-user-config", "--skip-git-repo-check",
                "--sandbox", "read-only", "--output-last-message", str(saida), "-"]
        item.escrever("▶ Revisão independente com Codex")
        inicio = time.monotonic()
        codigo, eventos = _executar(item, pasta, args, entrada=prompt)
        if codigo:
            raise ValueError(f"Codex terminou com código {codigo}. Confira a CLI e o login.")
        for linha in reversed(eventos.splitlines()):
            try:
                evento = json.loads(linha)
            except ValueError:
                continue
            if isinstance(evento, dict) and evento.get("type") == "turn.completed":
                uso = evento.get("usage") or {}
                item.correcao["rodadas"][-1]["tokens_codex"] = sum(uso.get(k) or 0 for k in ("input_tokens", "output_tokens"))
                break
        with saida.open(encoding="utf-8") as arquivo:
            revisao = avaliar(arquivo.read(64001))
        item.tentar("codex", "ok", decisao=revisao["decisao"], segundos=round(time.monotonic() - inicio, 2),
                    prompt_caracteres=len(prompt))
        item.escrever(f"Codex · {revisao['decisao']} · {revisao['motivo']}")
        return revisao


def verificar_diff(git, pasta, sha, arquivo, diff):
    atual = git(pasta, "rev-parse", "HEAD").decode().strip()
    nomes = git(pasta, "diff", "--name-only", "-z", "HEAD")
    if atual != sha or nomes != arquivo.encode() + b"\0":
        raise erros.Conflito("A versão ou os arquivos alterados mudaram durante a validação.")
    if git(pasta, "diff", "--no-ext-diff", "--no-textconv", "HEAD", "--", arquivo) != diff:
        raise erros.Conflito("A alteração mudou durante a validação. Confira a pasta.")
    return hashlib.sha256(diff).hexdigest()

import os
import re
import shutil
import subprocess
from pathlib import Path

from .erros import Parada

MARCADOR = re.compile(r"\{(\w+)\}")
COMANDO_EMBUTIDO = re.compile(r"!\{([^}]*)\}")
ARQUIVO_EMBUTIDO = re.compile(r"@\{([^}]*)\}")
PROMPT_TOML = re.compile(r'prompt\s*=\s*"""\n?(.*?)"""', re.DOTALL)


def formatar(texto, valores):
    return MARCADOR.sub(lambda m: str(valores.get(m.group(1), m.group(0))), texto)


def bash():
    git = shutil.which("git")
    if os.name == "nt" and git:
        candidato = Path(git).resolve().parents[1] / "bin" / "bash.exe"
        if candidato.exists():
            return str(candidato)
    return shutil.which("bash") or "bash"


def ler_toml(arquivo):
    conteudo = arquivo.read_text(encoding="utf-8")
    try:
        import tomllib
    except ImportError:
        bloco = PROMPT_TOML.search(conteudo)
        if not bloco:
            raise Parada(f"Sem prompt em {arquivo}")
        return bloco.group(1).replace('\\"', '"').replace("\\\\", "\\")
    return tomllib.loads(conteudo)["prompt"]


def expandir(texto, raiz):
    def comando(m):
        resultado = subprocess.run([bash(), "-c", m.group(1)], cwd=raiz, capture_output=True, text=True,
                                   encoding="utf-8", errors="replace")
        return f"\n```\n$ {m.group(1)}\n{(resultado.stdout + resultado.stderr).strip()}\n```\n"

    def arquivo(m):
        caminho = raiz / m.group(1)
        conteudo = caminho.read_text(encoding="utf-8") if caminho.exists() else "(arquivo não encontrado)"
        return f"\n--- {m.group(1)} ---\n{conteudo}\n--- fim de {m.group(1)} ---\n"

    return ARQUIVO_EMBUTIDO.sub(arquivo, COMANDO_EMBUTIDO.sub(comando, texto))


def diff_local(raiz):
    comando = ["git", "diff", "--no-ext-diff", "--no-textconv", "HEAD", "--", "."]
    with subprocess.Popen(comando, cwd=raiz, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as processo:
        dados = processo.stdout.read(40001)
        if len(dados) > 40000:
            processo.kill()
            raise Parada("Diff maior que 40.000 bytes. Reduza o escopo da revisão.")
        if processo.wait():
            raise Parada("Não foi possível consultar o diff contra HEAD.")
    if not dados.strip():
        raise Parada("Nenhuma mudança rastreada para revisar.")
    return dados.decode("utf-8", errors="replace")


def montar(definicao, valores, raiz):
    if definicao.get("diff_local") is True:
        return ler_toml(raiz / definicao["toml"]) + "\n" + diff_local(raiz)
    if "toml" in definicao:
        texto = ler_toml(raiz / definicao["toml"])
        return expandir(texto.replace("{{args}}", formatar(definicao.get("args", ""), valores)), raiz)
    return formatar(definicao["texto"], valores)

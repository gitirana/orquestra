import shutil
import subprocess
import sys

from .cota import sem_cota
from .erros import Cancelada, Parada, SemCota
from .interpretador import interpretar
from .prompt import bash

FORMATO_TEXTO = "texto"


def resolver(comando):
    primeiro, *resto = comando
    if primeiro == "bash":
        return [bash(), *resto]
    if primeiro == "python":
        return [sys.executable, *resto]
    return [shutil.which(primeiro) or primeiro, *resto]


def instalado(comando):
    return comando[0] in ("bash", "python") or shutil.which(comando[0]) is not None


def descrever(nome, definicao, prompt):
    return f"    [{nome}] {' '.join(definicao['comando'])} ({len(prompt)} caracteres de prompt)"


def rodar(nome, definicao, prompt, raiz, console):
    if not instalado(definicao["comando"]):
        raise SemCota(f"{definicao['comando'][0]} não está instalado")
    if definicao.get("interativo"):
        return _rodar_interativo(nome, definicao, prompt, raiz)
    pelo_stdin = definicao.get("stdin", True)
    comando = resolver(definicao["comando"]) + ([] if pelo_stdin else [prompt])
    processo = subprocess.Popen(comando, cwd=raiz, stdin=subprocess.PIPE if pelo_stdin else subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                                errors="replace")
    console.processo = processo
    if pelo_stdin:
        _enviar(processo, prompt)
    brutas, resultado, erro = [], None, False
    for linha in processo.stdout:
        brutas.append(linha)
        leitura = interpretar(linha, definicao.get("formato", FORMATO_TEXTO))
        if leitura.uso:
            console.uso(leitura.uso)
            erro = erro or leitura.uso.get("erro", False)
        if leitura.resultado is not None:
            resultado = leitura.resultado
        if leitura.texto is not None:
            console.escrever(leitura.texto)
    codigo = processo.wait()
    processo.stdout.close()
    console.processo = None
    if console.cancelada:
        raise Cancelada("Execução cancelada")
    texto = "".join(brutas)
    if (codigo != 0 or erro) and sem_cota(texto):
        raise SemCota(f"{nome} sem cota")
    if codigo != 0 or erro:
        raise Parada(f"{nome} terminou com código {codigo}; corrija e rode de novo")
    return texto if resultado is None else resultado


def _enviar(processo, prompt):
    try:
        processo.stdin.write(prompt)
        processo.stdin.close()
    except OSError:
        pass


def _rodar_interativo(nome, definicao, prompt, raiz):
    codigo = subprocess.run([*resolver(definicao["comando"]), prompt], cwd=raiz).returncode
    if codigo != 0:
        raise Parada(f"{nome} terminou com código {codigo}")
    return ""

import shutil
import subprocess
import sys

from .. import processos
from .cota import sem_cota
from .entrega import PELO_ARGUMENTO, PELO_STDIN, entregar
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


def abrir(comando, raiz, com_entrada):
    return subprocess.Popen(resolver(comando), cwd=raiz,
                            stdin=subprocess.PIPE if com_entrada else subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                            errors="replace", creationflags=processos.SEM_JANELA, env=processos.ambiente())


def acompanhar(processo, console, ler_linha):
    console.processo = processo
    try:
        for linha in processo.stdout:
            ler_linha(linha)
        return processo.wait()
    finally:
        processos.encerrar(processo)
        processo.stdout.close()
        console.processo = None


def rodar(nome, definicao, prompt, raiz, console):
    if not instalado(definicao["comando"]):
        raise SemCota(f"{definicao['comando'][0]} não está instalado")
    if definicao.get("interativo"):
        return _rodar_interativo(nome, definicao, prompt, raiz)
    modo = PELO_STDIN if definicao.get("stdin", True) else PELO_ARGUMENTO
    with entregar(definicao["comando"], prompt, raiz, modo) as (comando, entrada):
        return _acompanhar_ia(nome, definicao, comando, entrada, raiz, console)


def _acompanhar_ia(nome, definicao, comando, entrada, raiz, console):
    processo = abrir(comando, raiz, entrada is not None)
    if entrada is not None:
        _enviar(processo, entrada)
    brutas = []
    leitura_final = {"resultado": None, "erro": False}

    def ler_linha(linha):
        brutas.append(linha)
        leitura = interpretar(linha, definicao.get("formato", FORMATO_TEXTO))
        if leitura.uso:
            console.uso(leitura.uso)
            leitura_final["erro"] = leitura_final["erro"] or leitura.uso.get("erro", False)
        if leitura.resultado is not None:
            leitura_final["resultado"] = leitura.resultado
        if leitura.texto is not None:
            console.escrever(leitura.texto)

    codigo = acompanhar(processo, console, ler_linha)
    if console.cancelada:
        raise Cancelada("Execução cancelada")
    texto = "".join(brutas)
    falhou = codigo != 0 or leitura_final["erro"]
    if falhou and sem_cota(texto):
        raise SemCota(f"{nome} sem cota")
    if falhou:
        raise Parada(f"{nome} terminou com código {codigo}; corrija e rode de novo")
    return texto if leitura_final["resultado"] is None else leitura_final["resultado"]


def _enviar(processo, prompt):
    try:
        processo.stdin.write(prompt)
        processo.stdin.close()
    except OSError:
        pass


def _rodar_interativo(nome, definicao, prompt, raiz):
    codigo = subprocess.run([*resolver(definicao["comando"]), prompt], cwd=raiz, env=processos.ambiente()).returncode
    if codigo != 0:
        raise Parada(f"{nome} terminou com código {codigo}")
    return ""

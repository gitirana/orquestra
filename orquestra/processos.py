import os
import shutil
import subprocess

SEM_JANELA = 0x08000000 if os.name == "nt" else 0
NOVO_CONSOLE = 0x00000010 if os.name == "nt" else 0


def resolver(comando):
    primeiro, *resto = comando
    return [shutil.which(primeiro) or primeiro, *resto]


def existe(executavel):
    return shutil.which(executavel) is not None


def ambiente():
    return dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")


def rodar(comando, cwd=None, timeout=60):
    if not existe(comando[0]):
        raise FileNotFoundError(f"{comando[0]} não está instalado")
    return subprocess.run(resolver(comando), cwd=cwd, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, creationflags=SEM_JANELA, env=ambiente())


def iniciar(comando, cwd, com_entrada):
    return subprocess.Popen(resolver(comando), cwd=cwd,
                            stdin=subprocess.PIPE if com_entrada else subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                            errors="replace", creationflags=SEM_JANELA, env=ambiente())


def encerrar(processo):
    if processo is None or processo.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(processo.pid)], capture_output=True,
                       creationflags=SEM_JANELA)
    else:
        processo.kill()


def iniciar_terminal(comando, cwd):
    linha = subprocess.list2cmdline(comando)
    if os.name == "nt":
        processo = subprocess.Popen(f'cmd /c "{linha} || pause"', cwd=cwd, creationflags=NOVO_CONSOLE, env=ambiente())
        return linha, processo
    for emulador, opcao in (("gnome-terminal", ["--wait", "--"]), ("konsole", ["--nofork", "-e"]), ("xterm", ["-e"])):
        if existe(emulador):
            return linha, subprocess.Popen([emulador, *opcao, *comando], cwd=cwd)
    raise ValueError(f"Nenhum terminal encontrado. Rode manualmente: {linha}")

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
ROTAS = RAIZ / "scripts" / "ia" / "rotas.json"
LOG = RAIZ / ".ai" / "logs" / "fluxo.jsonl"
SINAIS_DE_COTA = re.compile(
    r"quota|rate.?limit|usage limit|limit reached|resource_exhausted|too many requests|out of credits|credits exhausted|\b429\b|exceeded your",
    re.IGNORECASE,
)
FERRAMENTAS_LEITURA = "Read Grep Glob"
FERRAMENTAS_EDICAO = "Read Edit Write Grep Glob Bash(python -m unittest*) Bash(git diff*) Bash(git status*)"

EXECUTORES = {
    "agy": {"comando": ["agy", "-p", "--input-format", "text", "--add-dir", ".", "--dangerously-skip-permissions",
                        "--print-timeout", "20m"], "stdin": True},
    "codex": {"comando": ["codex", "exec", "--full-auto", "-"], "stdin": True},
    "codex-leitura": {"comando": ["codex", "exec", "--sandbox", "read-only", "-"], "stdin": True},
    "redator": {"comando": ["claude", "-p", "--agent", "redator", "--model", "haiku",
                            "--allowedTools", FERRAMENTAS_LEITURA], "stdin": True},
    "sonnet-leitura": {"comando": ["claude", "-p", "--model", "sonnet", "--allowedTools", FERRAMENTAS_LEITURA],
                       "stdin": True},
    "sonnet": {"comando": ["claude", "-p", "--model", "sonnet", "--permission-mode", "acceptEdits",
                           "--allowedTools", FERRAMENTAS_EDICAO], "stdin": True},
}


class SemCota(Exception):
    pass


def registrar(evento):
    LOG.parent.mkdir(parents=True, exist_ok=True)
    evento["quando"] = datetime.now().isoformat(timespec="seconds")
    with LOG.open("a", encoding="utf-8") as arquivo:
        arquivo.write(json.dumps(evento, ensure_ascii=False) + "\n")


def bash():
    git = shutil.which("git")
    if os.name == "nt" and git:
        candidato = Path(git).resolve().parents[1] / "bin" / "bash.exe"
        if candidato.exists():
            return str(candidato)
    return shutil.which("bash") or "bash"


def resolver(comando):
    primeiro, *resto = comando
    if primeiro == "bash":
        return [bash(), *resto]
    if primeiro == "python":
        return [sys.executable, *resto]
    return [shutil.which(primeiro) or primeiro, *resto]


def formatar(texto, valores):
    return re.sub(r"\{(\w+)\}", lambda m: str(valores.get(m.group(1), m.group(0))), texto)


def ler_toml(caminho):
    conteudo = (RAIZ / caminho).read_text(encoding="utf-8")
    try:
        import tomllib
        return tomllib.loads(conteudo)["prompt"]
    except ImportError:
        bloco = re.search(r'prompt\s*=\s*"""\n?(.*?)"""', conteudo, re.DOTALL)
        if not bloco:
            sys.exit(f"Sem prompt em {caminho}")
        return bloco.group(1).replace('\\"', '"').replace("\\\\", "\\")


def expandir(prompt):
    def comando(m):
        resultado = subprocess.run([bash(), "-c", m.group(1)], cwd=RAIZ, capture_output=True,
                                   text=True, encoding="utf-8", errors="replace")
        return f"\n```\n$ {m.group(1)}\n{(resultado.stdout + resultado.stderr).strip()}\n```\n"

    def arquivo(m):
        caminho = RAIZ / m.group(1)
        conteudo = caminho.read_text(encoding="utf-8") if caminho.exists() else "(arquivo não encontrado)"
        return f"\n--- {m.group(1)} ---\n{conteudo}\n--- fim de {m.group(1)} ---\n"

    prompt = re.sub(r"!\{([^}]*)\}", comando, prompt)
    return re.sub(r"@\{([^}]*)\}", arquivo, prompt)


def montar_prompt(definicao, valores):
    if "toml" in definicao:
        texto = ler_toml(definicao["toml"]).replace("{{args}}", formatar(definicao.get("args", ""), valores))
        return expandir(texto)
    return formatar(definicao["texto"], valores)


def executar_ia(nome, prompt, saida, simular):
    executor = EXECUTORES[nome]
    comando = resolver(executor["comando"])
    if simular:
        print(f"    [{nome}] {' '.join(executor['comando'])} ({len(prompt)} caracteres de prompt)")
        return
    if not shutil.which(executor["comando"][0]):
        raise SemCota(f"{executor['comando'][0]} não está instalado")
    processo = subprocess.Popen(comando, cwd=RAIZ, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
    processo.stdin.write(prompt)
    processo.stdin.close()
    linhas = []
    for linha in processo.stdout:
        print(linha, end="")
        linhas.append(linha)
    codigo = processo.wait()
    texto = "".join(linhas)
    if codigo != 0 and SINAIS_DE_COTA.search(texto[-4000:]):
        raise SemCota(f"{nome} sem cota")
    if codigo != 0:
        sys.exit(f"{nome} terminou com código {codigo}; corrija e rode de novo")
    if saida:
        destino = RAIZ / saida
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(texto, encoding="utf-8")
        print(f"\n→ {saida}")


def etapa_ia(etapa, valores, acao, simular, forcar):
    prompt = montar_prompt(etapa["prompt"], valores)
    saida = formatar(etapa["saida"], valores) if etapa.get("saida") else None
    executores = [forcar] if forcar else etapa["executores"]
    desconhecidos = [nome for nome in executores if nome not in EXECUTORES]
    if desconhecidos:
        sys.exit(f"Executor desconhecido: {', '.join(desconhecidos)}. Opções: {', '.join(EXECUTORES)}")
    if simular:
        print(f"\n▶ {acao}: {' → '.join(executores)}")
        for nome in executores:
            executar_ia(nome, prompt, saida, simular)
        return
    for nome in executores:
        inicio = time.time()
        try:
            print(f"\n▶ {acao}: {nome}")
            executar_ia(nome, prompt, saida, simular)
            if not simular:
                registrar({"acao": acao, "executor": nome, "status": "ok", "segundos": round(time.time() - inicio)})
            return
        except SemCota as motivo:
            print(f"\n⚠ {motivo}. Passando para o próximo executor.")
            registrar({"acao": acao, "executor": nome, "status": "pulado", "motivo": str(motivo)})
    sys.exit("Nenhum executor disponível para esta etapa. Faça no Opus.")


def rodar_acao(nome, argumentos, opcoes, rotas):
    acao = rotas["acoes"].get(nome)
    if not acao:
        sys.exit(f"Ação desconhecida: {nome}. Veja: python scripts/ia/fluxo.py rotas")
    esperados = acao["argumentos"]
    if len(argumentos) < len(esperados):
        sys.exit(f"uso: python scripts/ia/fluxo.py {nome} " + " ".join(f"<{a}>" for a in esperados))
    valores = dict(zip(esperados, argumentos))
    if len(argumentos) > len(esperados) and esperados:
        valores[esperados[-1]] = " ".join(argumentos[len(esperados) - 1:])

    for etapa in acao["etapas"]:
        tipo = etapa["tipo"]
        if tipo == "ia":
            etapa_ia(etapa, valores, nome, opcoes.simular, opcoes.executor)
        elif tipo == "script":
            comando = [formatar(p, valores) for p in etapa["comando"]]
            print(f"\n▶ {nome}: {' '.join(comando)}")
            if opcoes.simular:
                continue
            inicio = time.time()
            codigo = subprocess.run(resolver(comando), cwd=RAIZ).returncode
            registrar({"acao": nome, "executor": "script", "status": "ok" if codigo == 0 else "falhou",
                       "segundos": round(time.time() - inicio)})
            if codigo != 0:
                sys.exit("O script falhou; veja a saída acima.")
        elif tipo == "manual":
            print(f"\n✋ {formatar(etapa['texto'], valores)}")


def listar(rotas):
    for nome, acao in rotas["acoes"].items():
        argumentos = " ".join(f"<{a}>" for a in acao["argumentos"])
        executores = " → ".join(
            "/".join(e["executores"]) if e["tipo"] == "ia" else e["tipo"]
            for e in acao["etapas"]
        )
        print(f"{nome:<10} {argumentos:<12} {executores:<38} {acao['descricao']}")


def resumo():
    if not LOG.exists():
        sys.exit("Ainda não há execuções registradas.")
    contagem = {}
    for linha in LOG.read_text(encoding="utf-8").splitlines():
        evento = json.loads(linha)
        chave = (evento["acao"], evento["executor"], evento["status"])
        contagem[chave] = contagem.get(chave, 0) + 1
    for (acao, executor, status), total in sorted(contagem.items()):
        print(f"{acao:<12} {executor:<16} {status:<8} {total}")


def principal():
    for fluxo in (sys.stdout, sys.stderr):
        if hasattr(fluxo, "reconfigure"):
            fluxo.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Roteia cada delegação do Orquestra para a IA certa.")
    parser.add_argument("acao", help="ação (veja 'rotas'), 'rotas', 'uso' ou 'registrar'")
    parser.add_argument("argumentos", nargs="*")
    parser.add_argument("--simular", action="store_true", help="mostra o que seria executado, sem gastar cota")
    parser.add_argument("--executor", help="força um executor e ignora o fallback")
    opcoes = parser.parse_args()
    rotas = json.loads(ROTAS.read_text(encoding="utf-8"))
    if opcoes.acao == "rotas":
        listar(rotas)
    elif opcoes.acao == "uso":
        resumo()
    elif opcoes.acao == "registrar":
        if len(opcoes.argumentos) < 3:
            sys.exit("uso: python scripts/ia/fluxo.py registrar <acao> <executor> <status> [segundos]")
        acao, executor, status, *resto = opcoes.argumentos
        evento = {"acao": acao, "executor": executor, "status": status}
        if resto:
            evento["segundos"] = int(resto[0])
        registrar(evento)
    else:
        rodar_acao(opcoes.acao, opcoes.argumentos, opcoes, rotas)


if __name__ == "__main__":
    principal()

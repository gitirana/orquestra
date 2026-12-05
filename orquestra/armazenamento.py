import json
import os
import re
import subprocess
import sys
import threading
import uuid
from pathlib import Path

from . import processos

PASTA = Path(os.environ.get("ORQUESTRA_DADOS") or Path.home() / ".orquestra")
_trava = threading.Lock()

FERRAMENTAS_EDICAO = ("Read Edit Write Grep Glob Bash(git *) Bash(gh *) Bash(bash scripts/*) "
                      "Bash(python scripts/*) Bash(npm *) Bash(melos *) Bash(dart *) Bash(flutter *)")
FERRAMENTAS_LEITURA = ("Read Grep Glob Bash(git diff*) Bash(git log*) Bash(git show*) Bash(gh pr view*) "
                       "Bash(gh pr diff*) Bash(gh pr checks*) Bash(gh issue view*)")

AGENTES_PADRAO = {
    "claude": {
        "rotulo": "Claude Code",
        "comando_edicao": ["claude", "-p", "{modelo}", "--output-format", "stream-json", "--verbose",
                           "--permission-mode", "acceptEdits", "--allowedTools", FERRAMENTAS_EDICAO],
        "comando_leitura": ["claude", "-p", "{modelo}", "--output-format", "stream-json", "--verbose",
                            "--allowedTools", FERRAMENTAS_LEITURA],
        "args_modelo": ["--model", "{modelo}"],
        "modelos": ["haiku", "sonnet", "opus"],
        "formato": "claude-stream",
        "fallback": [],
    },
    "codex": {
        "rotulo": "Codex CLI",
        "comando_edicao": ["codex", "exec", "{modelo}", "--full-auto", "-"],
        "comando_leitura": ["codex", "exec", "{modelo}", "--sandbox", "read-only", "-"],
        "args_modelo": ["-m", "{modelo}"],
        "modelos": ["padrão"],
        "formato": "texto",
        "fallback": ["agy", "claude:haiku"],
    },
    "agy": {
        "rotulo": "Antigravity CLI",
        "comando_edicao": ["agy", "-p", "--input-format", "text", "--add-dir", ".",
                           "--dangerously-skip-permissions", "--print-timeout", "20m"],
        "comando_leitura": ["agy", "-p", "--input-format", "text", "--add-dir", ".", "--print-timeout", "20m"],
        "args_modelo": [],
        "modelos": ["padrão"],
        "formato": "texto",
        "fallback": ["claude:haiku"],
    },
}


def _ler(nome, padrao):
    arquivo = PASTA / nome
    if not arquivo.exists():
        return padrao
    return json.loads(arquivo.read_text(encoding="utf-8"))


def _gravar(nome, dados):
    PASTA.mkdir(parents=True, exist_ok=True)
    temporario = PASTA / f"{nome}.tmp"
    temporario.write_text(json.dumps(dados, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    temporario.replace(PASTA / nome)


def agentes():
    return _ler("agentes.json", AGENTES_PADRAO)


def salvar_agentes(dados):
    if not isinstance(dados, dict) or not dados:
        raise ValueError("A configuração precisa ser um objeto com pelo menos um agente")
    for nome, agente in dados.items():
        for campo in ("comando_edicao", "comando_leitura", "modelos"):
            if not isinstance(agente.get(campo), list) or not agente[campo]:
                raise ValueError(f"{nome}: '{campo}' precisa ser uma lista não vazia")
    _gravar("agentes.json", dados)
    return dados


def projetos():
    return _ler("projetos.json", [])


def projeto(identificador):
    return next((p for p in projetos() if p["id"] == identificador), None)


def _normalizar(dados):
    nome = (dados.get("nome") or "").strip()
    caminho = (dados.get("caminho") or "").strip()
    if not nome or not caminho:
        raise ValueError("Nome e pasta do projeto são obrigatórios")
    github = dados.get("projeto_github") or {}
    numero = str(github.get("numero") or "").strip()
    return {
        "id": dados.get("id") or uuid.uuid4().hex[:8],
        "nome": nome,
        "caminho": caminho,
        "repositorio": (dados.get("repositorio") or "").strip().removeprefix("https://github.com/").strip("/"),
        "projeto_github": {"dono": (github.get("dono") or "").strip(), "numero": numero} if numero else None,
        "rotas": (dados.get("rotas") or "").strip(),
        "links": [{"rotulo": (l.get("rotulo") or l.get("url") or "").strip(), "url": l["url"].strip()}
                  for l in dados.get("links") or [] if (l.get("url") or "").strip()],
        "ferramentas": [f.strip() for f in dados.get("ferramentas") or [] if f.strip()],
        "notas": (dados.get("notas") or "").strip(),
    }


def salvar_projeto(dados):
    novo = _normalizar(dados)
    with _trava:
        lista = projetos()
        indice = next((i for i, p in enumerate(lista) if p["id"] == novo["id"]), None)
        if indice is None:
            lista.append(novo)
        else:
            lista[indice] = novo
        _gravar("projetos.json", lista)
    return novo


def remover_projeto(identificador):
    with _trava:
        _gravar("projetos.json", [p for p in projetos() if p["id"] != identificador])


SELETOR_DE_PASTA = (
    "import sys, tkinter\n"
    "from tkinter import filedialog\n"
    "raiz = tkinter.Tk()\n"
    "raiz.withdraw()\n"
    "raiz.attributes('-topmost', True)\n"
    "escolhida = filedialog.askdirectory(parent=raiz, initialdir=sys.argv[1] or None, mustexist=True,\n"
    "                                    title='Escolha a pasta do projeto')\n"
    "print(escolhida or '', end='')\n"
)


def escolher_pasta(inicial=""):
    if not inicial:
        caminhos = [Path(p["caminho"]) for p in projetos() if Path(p["caminho"]).is_dir()]
        inicial = str(caminhos[-1].parent) if caminhos else str(Path.home())
    try:
        resultado = subprocess.run([sys.executable, "-c", SELETOR_DE_PASTA, inicial], capture_output=True, text=True,
                                   encoding="utf-8", errors="replace", timeout=900,
                                   creationflags=processos.SEM_JANELA)
    except subprocess.TimeoutExpired:
        return {"caminho": ""}
    if resultado.returncode != 0:
        raise ValueError("Não foi possível abrir o seletor de pastas (o Python precisa do tkinter)")
    escolhida = resultado.stdout.strip()
    return {"caminho": str(Path(escolhida)) if escolhida else ""}


def detectar(caminho):
    pasta = Path(caminho).expanduser()
    if not pasta.is_dir():
        raise ValueError("Pasta não encontrada")
    resultado = {"nome": pasta.name, "repositorio": "", "rotas": ""}
    try:
        origem = processos.rodar(["git", "-C", str(pasta), "remote", "get-url", "origin"], timeout=10).stdout.strip()
        encontrado = re.search(r"github\.com[:/]([^/]+/[^/]+?)(?:\.git)?$", origem)
        if encontrado:
            resultado["repositorio"] = encontrado.group(1)
    except (FileNotFoundError, OSError):
        pass
    if (pasta / "scripts" / "ia" / "rotas.json").is_file():
        resultado["rotas"] = "scripts/ia/rotas.json"
    return resultado

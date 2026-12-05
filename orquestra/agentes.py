from . import armazenamento

ARQUIVO = "agentes.json"
CAMPOS_OBRIGATORIOS = ("comando_edicao", "comando_leitura", "modelos")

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


def listar():
    return armazenamento.ler_json(ARQUIVO, AGENTES_PADRAO)


def _validar(dados):
    if not isinstance(dados, dict) or not dados:
        raise ValueError("A configuração precisa ser um objeto com pelo menos um agente")
    for nome, agente in dados.items():
        for campo in CAMPOS_OBRIGATORIOS:
            if not isinstance(agente.get(campo), list) or not agente[campo]:
                raise ValueError(f"{nome}: '{campo}' precisa ser uma lista não vazia")


def salvar(dados):
    _validar(dados)
    armazenamento.gravar_json(ARQUIVO, dados)
    return dados


def restaurar():
    return salvar(AGENTES_PADRAO)

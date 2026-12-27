from . import armazenamento
from .motor.entrega import PELO_ARGUMENTO, PELO_STDIN

ARQUIVO = "agentes.json"
CAMPOS_OBRIGATORIOS = ("comando_edicao", "comando_leitura", "modelos")
MODOS_DE_PROMPT = (PELO_STDIN, PELO_ARGUMENTO)
SINAL_AGY_ANTIGO = "--input-format"
SINAL_CODEX_ANTIGO = "--full-auto"
CAMPOS_DO_COMANDO_AGY = ("comando_edicao", "comando_leitura", "prompt")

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
        "comando_edicao": ["codex", "exec", "{modelo}", "--sandbox", "workspace-write", "-"],
        "comando_leitura": ["codex", "exec", "{modelo}", "--sandbox", "read-only", "-"],
        "args_modelo": ["-m", "{modelo}"],
        "modelos": ["padrão"],
        "formato": "texto",
        "fallback": ["agy", "claude:haiku"],
    },
    "agy": {
        "rotulo": "Antigravity CLI",
        "comando_edicao": ["agy", "--add-dir", ".", "--dangerously-skip-permissions", "--print-timeout", "20m", "-p"],
        "comando_leitura": ["agy", "--add-dir", ".", "--print-timeout", "20m", "-p"],
        "prompt": PELO_ARGUMENTO,
        "args_modelo": [],
        "modelos": ["padrão"],
        "formato": "texto",
        "fallback": ["claude:haiku"],
    },
}


def listar():
    dados = armazenamento.ler_json(ARQUIVO, AGENTES_PADRAO)
    return _atualizar_codex(_atualizar_agy(dados))


def _atualizar_agy(dados):
    agy = dados.get("agy")
    if isinstance(agy, dict) and SINAL_AGY_ANTIGO in agy.get("comando_edicao", []):
        padrao = AGENTES_PADRAO["agy"]
        dados["agy"] = {**agy, **{campo: padrao[campo] for campo in CAMPOS_DO_COMANDO_AGY}}
    return dados


def _atualizar_codex(dados):
    codex = dados.get("codex")
    if isinstance(codex, dict) and SINAL_CODEX_ANTIGO in codex.get("comando_edicao", []):
        dados["codex"] = {**codex, "comando_edicao": AGENTES_PADRAO["codex"]["comando_edicao"]}
    return dados


def _validar(dados):
    if not isinstance(dados, dict) or not dados:
        raise ValueError("A configuração precisa ser um objeto com pelo menos um agente")
    for nome, agente in dados.items():
        for campo in CAMPOS_OBRIGATORIOS:
            if not isinstance(agente.get(campo), list) or not agente[campo]:
                raise ValueError(f"{nome}: '{campo}' precisa ser uma lista não vazia")
        if agente.get("prompt", PELO_STDIN) not in MODOS_DE_PROMPT:
            raise ValueError(f"{nome}: 'prompt' precisa ser {' ou '.join(MODOS_DE_PROMPT)}")


def salvar(dados):
    _validar(dados)
    armazenamento.gravar_json(ARQUIVO, dados)
    return dados


def restaurar():
    return salvar(AGENTES_PADRAO)

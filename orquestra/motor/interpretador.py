import json
from dataclasses import dataclass, field

FORMATO_CLAUDE = "claude-stream"
CHAVES_DE_FERRAMENTA = ("command", "file_path", "pattern", "path", "url")
LIMITE_RESUMO_FERRAMENTA = 140


@dataclass
class Leitura:
    texto: str | None = None
    uso: dict = field(default_factory=dict)
    resultado: str | None = None


def interpretar(linha, formato):
    if formato != FORMATO_CLAUDE:
        return Leitura(linha.rstrip("\n"))
    try:
        evento = json.loads(linha)
    except json.JSONDecodeError:
        return Leitura(linha.rstrip("\n") or None)
    tipo = evento.get("type")
    if tipo == "assistant":
        return Leitura(_texto_do_assistente(evento))
    if tipo == "result":
        return Leitura(_texto_do_resultado(evento), _uso_do_resultado(evento), evento.get("result"))
    return Leitura()


def _texto_do_assistente(evento):
    partes = []
    for bloco in (evento.get("message") or {}).get("content") or []:
        if bloco.get("type") == "text" and bloco.get("text", "").strip():
            partes.append(bloco["text"].strip())
        elif bloco.get("type") == "tool_use":
            partes.append(f"⚙ {bloco.get('name')} {_resumo_ferramenta(bloco.get('input') or {})}".rstrip())
    return "\n".join(partes) or None


def _resumo_ferramenta(entrada):
    for chave in CHAVES_DE_FERRAMENTA:
        if entrada.get(chave):
            return str(entrada[chave]).replace("\n", " ")[:LIMITE_RESUMO_FERRAMENTA]
    return ""


def _texto_do_resultado(evento):
    texto = f"■ fim ({evento.get('subtype', '')})"
    if evento.get("is_error") and evento.get("result"):
        texto += f"\n{evento['result']}"
    return texto


def _uso_do_resultado(evento):
    uso = evento.get("usage") or {}
    return {
        "entrada": uso.get("input_tokens", 0),
        "saida": uso.get("output_tokens", 0),
        "cache_lido": uso.get("cache_read_input_tokens", 0),
        "cache_criado": uso.get("cache_creation_input_tokens", 0),
        "custo": evento.get("total_cost_usd"),
        "turnos": evento.get("num_turns"),
        "erro": bool(evento.get("is_error")),
    }

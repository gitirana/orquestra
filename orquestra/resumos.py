import json
import re
import threading
import time

from . import armazenamento, cerebro, erros

CAMPOS = {
    "feito": "O que foi feito",
    "arquivos": "Arquivos",
    "pendencias": "Pendências",
    "aprendizados": "Aprendizados",
}
STATUS_CONCLUIDO = "ok"
INSTRUCAO = (
    "Ao terminar, escreva por último um bloco de código com a linguagem `resumo` contendo só um JSON com as chaves "
    '"feito", "arquivos", "pendencias" e "aprendizados", cada uma com uma lista curta de frases '
    "(no máximo 5 itens por lista)."
)
BLOCO_RESUMO = re.compile(r"```resumo\s*\n(.*?)```", re.S)
FERRAMENTA_DE_ARQUIVO = re.compile(r"^⚙ (?:Edit|Write|MultiEdit|NotebookEdit) (\S+)")
MARCADORES_DO_ORQUESTRA = ("▶", "⚙", "■", "⚠", "✖", "$ ")
LIMITE_ITENS = 5
LIMITE_CARACTERES = 300
LIMITE_POR_PROJETO = 500
LIMITE_CONTEXTO = 5
_trava = threading.Lock()


def _arquivo(projeto_id):
    return armazenamento.arquivo_do_projeto("resumos", projeto_id)


def _itens(valor):
    if isinstance(valor, str):
        valor = valor.splitlines()
    if not isinstance(valor, list):
        return []
    itens = (str(item).strip().lstrip("-• ").strip()[:LIMITE_CARACTERES] for item in valor)
    return list(dict.fromkeys(item for item in itens if item))[:LIMITE_ITENS]


def extrair_do_agente(linhas):
    blocos = BLOCO_RESUMO.findall("\n".join(linhas))
    if not blocos:
        return None
    try:
        dados = json.loads(blocos[-1])
    except json.JSONDecodeError:
        return None
    if not isinstance(dados, dict):
        return None
    return {campo: _itens(dados.get(campo)) for campo in CAMPOS}


def deduzir_do_log(linhas):
    arquivos = [m.group(1) for linha in linhas if (m := FERRAMENTA_DE_ARQUIVO.match(linha))]
    texto = [linha.strip() for linha in linhas if linha.strip() and not linha.startswith(MARCADORES_DO_ORQUESTRA)]
    return {"feito": _itens(texto[-LIMITE_ITENS:]), "arquivos": _itens(arquivos), "pendencias": [], "aprendizados": []}


def _sem_conclusao(linhas, status):
    deduzido = deduzir_do_log(linhas)
    return {**deduzido, "feito": [], "pendencias": [f"A execução terminou com status {status}; nada foi concluído."]}


def montar(execucao, linhas):
    do_agente = extrair_do_agente(linhas)
    if do_agente:
        conteudo = do_agente
    elif execucao["status"] == STATUS_CONCLUIDO:
        conteudo = deduzir_do_log(linhas)
    else:
        conteudo = _sem_conclusao(linhas, execucao["status"])
    return {
        "execucao": execucao["id"],
        "titulo": execucao["titulo"],
        "alvo": execucao.get("alvo") or {},
        "status": execucao["status"],
        "agente": execucao.get("agente", ""),
        "fim": execucao.get("fim") or time.time(),
        "origem": "agente" if do_agente else "automatico",
        **conteudo,
    }


def listar(projeto_id):
    return armazenamento.ler_json(_arquivo(projeto_id), [])


def obter(projeto_id, execucao_id):
    return next((r for r in listar(projeto_id) if r["execucao"] == execucao_id), None)


def _gravar(projeto_id, resumo):
    lista = [r for r in listar(projeto_id) if r["execucao"] != resumo["execucao"]]
    lista.append(resumo)
    armazenamento.gravar_json(_arquivo(projeto_id), lista[-LIMITE_POR_PROJETO:])


def _para_o_cerebro(resumo):
    if resumo["origem"] != "agente" or resumo["status"] != STATUS_CONCLUIDO:
        return []
    fontes = [f"exec:{resumo['execucao']}"]
    if resumo["alvo"].get("numero"):
        fontes.insert(0, f"#{resumo['alvo']['numero']}")
    return [("aprendizado", item, fontes) for item in resumo["aprendizados"]] + [
        ("duvida", item, fontes) for item in resumo["pendencias"]]


def registrar(execucao, linhas):
    resumo = montar(execucao, linhas)
    with _trava:
        _gravar(execucao["projeto"], resumo)
    cerebro.adicionar_automaticos(execucao["projeto"], _para_o_cerebro(resumo))
    return resumo


def editar(projeto_id, execucao_id, dados):
    if not isinstance(dados, dict):
        raise ValueError("O corpo precisa ser um objeto com os campos do resumo")
    with _trava:
        atual = obter(projeto_id, execucao_id)
        if not atual:
            raise erros.NaoEncontrado("Resumo não encontrado")
        novo = {**atual, **{campo: _itens(dados.get(campo, atual[campo])) for campo in CAMPOS}, "origem": "editado"}
        _gravar(projeto_id, novo)
    return novo


def remover_tudo(projeto_id):
    with _trava:
        armazenamento.remover_json(_arquivo(projeto_id))


def _do_alvo(resumo, numero):
    return bool(numero) and resumo["alvo"].get("numero") == numero


def contexto(projeto_id, numero=None, limite=LIMITE_CONTEXTO):
    candidatos = [r for r in listar(projeto_id) if r["status"] == STATUS_CONCLUIDO and any(r[campo] for campo in CAMPOS)]
    candidatos.sort(key=lambda r: (not _do_alvo(r, numero), -r["fim"]))
    escolhidos = candidatos[:limite]
    if not escolhidos:
        return ""
    linhas = ["Resumos de execuções anteriores neste projeto (mais relevantes primeiro). Use para não repetir trabalho."]
    for resumo in escolhidos:
        linhas.append(f"\n{resumo['titulo']} · {resumo['status']} · {resumo['agente']} · exec:{resumo['execucao']}")
        for campo, rotulo in CAMPOS.items():
            if resumo[campo]:
                linhas.append(f"{rotulo}: " + "; ".join(resumo[campo]))
    return "\n".join(linhas)

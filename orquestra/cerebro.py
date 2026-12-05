import re
import threading
import time
import uuid

from . import armazenamento

TIPOS = {
    "requisito": "Requisitos",
    "decisao": "Decisões",
    "risco": "Riscos",
    "duvida": "Dúvidas",
    "aprendizado": "Aprendizados",
}
SITUACOES = ("aberto", "resolvido")
_trava = threading.Lock()


def _arquivo(projeto_id):
    return armazenamento.arquivo_do_projeto("cerebro", projeto_id)


def registros(projeto_id):
    return armazenamento.ler_json(_arquivo(projeto_id), [])


def listar(projeto):
    registros_do_projeto = registros(projeto["id"])
    for registro in registros_do_projeto:
        registro["fontes_resolvidas"] = [fonte(f, projeto.get("repositorio")) for f in registro["fontes"]]
    return {"tipos": TIPOS, "registros": registros_do_projeto}


def fonte(texto, repositorio=""):
    texto = (texto or "").strip()
    base = f"https://github.com/{repositorio}" if repositorio else ""
    if re.match(r"https?://", texto):
        return {"texto": texto, "tipo": "link", "url": texto}
    encontrado = re.fullmatch(r"(?:pr|pull)\s*#?(\d+)", texto, re.I)
    if encontrado:
        numero = int(encontrado.group(1))
        return {"texto": f"PR #{numero}", "tipo": "pr", "numero": numero, "url": f"{base}/pull/{numero}" if base else ""}
    encontrado = re.fullmatch(r"(?:issue\s*)?#(\d+)", texto, re.I)
    if encontrado:
        numero = int(encontrado.group(1))
        return {"texto": f"#{numero}", "tipo": "issue", "numero": numero, "url": f"{base}/issues/{numero}" if base else ""}
    encontrado = re.fullmatch(r"(?:exec|execu[cç][aã]o)\s*:?\s*(\w+)", texto, re.I)
    if encontrado:
        return {"texto": f"execução {encontrado.group(1)}", "tipo": "execucao", "id": encontrado.group(1), "url": ""}
    return {"texto": texto, "tipo": "arquivo" if re.search(r"[\\/.]", texto) and " " not in texto else "nota", "url": ""}


def _fontes(valor):
    if isinstance(valor, str):
        valor = re.split(r"[\n,;]+", valor)
    return list(dict.fromkeys(f.strip() for f in valor or [] if f and f.strip()))


def salvar(projeto_id, dados):
    tipo = dados.get("tipo")
    if tipo not in TIPOS:
        raise ValueError("Tipo inválido")
    titulo = (dados.get("titulo") or "").strip()
    if not titulo:
        raise ValueError("Escreva um título")
    situacao = dados.get("situacao") or "aberto"
    if situacao not in SITUACOES:
        raise ValueError("Situação inválida")
    agora = time.time()
    with _trava:
        lista = registros(projeto_id)
        atual = next((r for r in lista if r["id"] == dados.get("id")), None)
        novo = {
            "id": atual["id"] if atual else uuid.uuid4().hex[:8],
            "tipo": tipo,
            "titulo": titulo,
            "texto": (dados.get("texto") or "").strip(),
            "fontes": _fontes(dados.get("fontes")),
            "situacao": situacao,
            "criado": atual["criado"] if atual else agora,
            "atualizado": agora,
        }
        if atual:
            lista[lista.index(atual)] = novo
        else:
            lista.append(novo)
        armazenamento.gravar_json(_arquivo(projeto_id), lista)
    return novo


def remover_tudo(projeto_id):
    with _trava:
        armazenamento.remover_json(_arquivo(projeto_id))


def remover(projeto_id, registro_id):
    with _trava:
        lista = registros(projeto_id)
        armazenamento.gravar_json(_arquivo(projeto_id), [r for r in lista if r["id"] != registro_id])


def _cita(registro, numero):
    return any(fonte(f).get("numero") == numero for f in registro["fontes"])


def contexto(projeto_id, numero=None, limite=20):
    ativos = [r for r in registros(projeto_id) if r["situacao"] == "aberto" or r["tipo"] in ("decisao", "aprendizado")]
    ordem = list(TIPOS)
    ativos.sort(key=lambda r: (not (numero and _cita(r, numero)), ordem.index(r["tipo"]), -r["atualizado"]))
    ativos = ativos[:limite]
    if not ativos:
        return ""
    linhas = ["Contexto do projeto (segundo cérebro do Orquestra). Respeite as decisões e requisitos abaixo."]
    for tipo, rotulo in TIPOS.items():
        grupo = [r for r in ativos if r["tipo"] == tipo]
        if not grupo:
            continue
        linhas.append(f"\n{rotulo}:")
        for r in grupo:
            detalhe = f": {r['texto']}" if r["texto"] else ""
            origem = f" (fontes: {', '.join(r['fontes'])})" if r["fontes"] else ""
            linhas.append(f"- {r['titulo']}{detalhe}{origem}")
    return "\n".join(linhas)

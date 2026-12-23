import os
import re
import threading
import uuid

from . import armazenamento

ARQUIVO = "projetos.json"
REPOSITORIO = re.compile(
    r"(?:https://github[.]com/|git@github[.]com:|ssh://git@github[.]com/)?([a-z0-9][a-z0-9-]*/[a-z0-9_.-]+)/?", re.I)

_trava = threading.Lock()


def listar():
    return armazenamento.ler_json(ARQUIVO, [])


def obter(identificador):
    return next((p for p in listar() if p["id"] == identificador), None)


def _texto(dados, campo):
    return (dados.get(campo) or "").strip()


def _projeto_github(dados):
    github = dados.get("projeto_github") or {}
    numero = str(github.get("numero") or "").strip()
    return {"dono": _texto(github, "dono"), "numero": numero} if numero else None


def _links(dados):
    return [{"rotulo": (link.get("rotulo") or link.get("url") or "").strip(), "url": link["url"].strip()}
            for link in dados.get("links") or [] if _texto(link, "url")]


def _repositorio(valor):
    if not valor:
        return ""
    encontrado = REPOSITORIO.fullmatch(valor)
    if not encontrado:
        raise ValueError("Informe dono/projeto ou o endereço HTTPS ou SSH do repositório GitHub.")
    nome = encontrado[1].removesuffix(".git")
    if nome.split("/")[1] in ("", ".", ".."):
        raise ValueError("Informe o nome do repositório GitHub.")
    return nome


def normalizar(dados):
    nome, caminho = _texto(dados, "nome"), _texto(dados, "caminho")
    if not nome or not caminho:
        raise ValueError("Nome e pasta do projeto são obrigatórios")
    return {
        "id": dados.get("id") or uuid.uuid4().hex[:8],
        "nome": nome,
        "caminho": caminho,
        "repositorio": _repositorio(_texto(dados, "repositorio")),
        "projeto_github": _projeto_github(dados),
        "rotas": _texto(dados, "rotas"),
        "links": _links(dados),
        "ferramentas": [f.strip() for f in dados.get("ferramentas") or [] if f.strip()],
        "notas": _texto(dados, "notas"),
    }


def _pasta_canonica(caminho):
    return os.path.normcase(os.path.abspath(os.path.expanduser(caminho))).rstrip("\\/")


def _conflito(novo, lista):
    for outro in lista:
        if outro["id"] == novo["id"]:
            continue
        if _pasta_canonica(outro["caminho"]) == _pasta_canonica(novo["caminho"]):
            return f"Essa pasta já está cadastrada no projeto \"{outro['nome']}\""
        if novo["repositorio"] and outro.get("repositorio", "").lower() == novo["repositorio"].lower():
            return f"O repositório {novo['repositorio']} já está cadastrado no projeto \"{outro['nome']}\""
    return None


def salvar(dados):
    novo = normalizar(dados)
    novo["caminho"] = os.path.abspath(os.path.expanduser(novo["caminho"]))
    if not os.path.isdir(novo["caminho"]):
        raise ValueError("Pasta não encontrada. Confira o caminho local antes de salvar.")
    with _trava:
        lista = listar()
        conflito = _conflito(novo, lista)
        if conflito:
            raise ValueError(conflito)
        indice = next((i for i, p in enumerate(lista) if p["id"] == novo["id"]), None)
        if indice is None:
            lista.append(novo)
        else:
            lista[indice] = novo
        armazenamento.gravar_json(ARQUIVO, lista)
    return novo


def remover(identificador):
    with _trava:
        armazenamento.gravar_json(ARQUIVO, [p for p in listar() if p["id"] != identificador])

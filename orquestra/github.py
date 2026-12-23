import re
import time
from concurrent.futures import ThreadPoolExecutor

from . import gh, triagem

CAMPOS_PR = "number,title,url,headRefName,headRefOid,baseRefOid,isDraft,reviewDecision,statusCheckRollup,updatedAt,author"
CAMPOS_ISSUE = "number,title,url,labels,updatedAt,assignees,body"
FALHAS = {"FAILURE", "ERROR", "CANCELLED", "TIMED_OUT", "ACTION_REQUIRED", "STARTUP_FAILURE"}
SUCESSOS = {"SUCCESS", "NEUTRAL", "SKIPPED"}
TTL_LISTAS = 60
TTL_PROJETO = 180


def _checks(rollup):
    estados = set()
    for check in rollup or []:
        conclusao = (check.get("conclusion") or "").upper()
        estado = (check.get("state") or "").upper()
        if conclusao in FALHAS or estado in FALHAS:
            estados.add("falhou")
        elif conclusao in SUCESSOS or estado in SUCESSOS:
            estados.add("ok")
        else:
            estados.add("pendente")
    return next((s for s in ("falhou", "pendente", "ok") if s in estados), "sem checks")


def _issue_do_pr(pr):
    encontrado = re.search(r"#(\d+)", pr["title"]) or re.search(r"/(\d+)(?:-|$)", pr["headRefName"])
    return int(encontrado.group(1)) if encontrado else None


def _status_projeto(projeto, forcar):
    github = projeto.get("projeto_github") or {}
    if not github.get("numero") or not github.get("dono"):
        return {}
    dados = gh.consultar(["project", "item-list", str(github["numero"]), "--owner", github["dono"],
                 "--format", "json", "--limit", "200"], TTL_PROJETO, forcar)
    repositorio = (projeto.get("repositorio") or "").lower()
    mapa = {}
    for item in (dados or {}).get("items", []):
        conteudo = item.get("content") or {}
        origem = (conteudo.get("repository") or "").lower()
        if conteudo.get("number") and (not origem or not repositorio or origem == repositorio):
            mapa[conteudo["number"]] = item.get("status") or ""
    return mapa


def _pr(dados, status):
    return {
        "numero": dados["number"],
        "titulo": dados["title"],
        "url": dados["url"],
        "branch": dados["headRefName"],
        "sha": dados.get("headRefOid"),
        "base": dados.get("baseRefOid"),
        "rascunho": dados.get("isDraft", False),
        "revisao": dados.get("reviewDecision") or "",
        "checks": _checks(dados.get("statusCheckRollup")),
        "autor": (dados.get("author") or {}).get("login", ""),
        "issue": _issue_do_pr(dados),
        "status": status.get(dados["number"], ""),
        "atualizado": dados.get("updatedAt", ""),
    }


def _issue(dados, status):
    return {
        "numero": dados["number"],
        "titulo": dados["title"],
        "url": dados["url"],
        "rotulos": [r["name"] for r in dados.get("labels", [])],
        "responsaveis": [a["login"] for a in dados.get("assignees", [])],
        "status": status.get(dados["number"], ""),
        "atualizado": dados.get("updatedAt", ""),
    }


def _consultar_em_paralelo(consultas):
    resultados, erros = {}, []
    with ThreadPoolExecutor(len(consultas)) as grupo:
        futuros = {nome: grupo.submit(consulta) for nome, (consulta, _) in consultas.items()}
        for nome, futuro in futuros.items():
            vazio = consultas[nome][1]
            try:
                resultados[nome] = futuro.result() or vazio
            except Exception as erro:
                erros.append(f"{nome}: {erro}")
                resultados[nome] = vazio
    return resultados, erros


def painel(projeto, forcar=False):
    repositorio = projeto.get("repositorio")
    if not repositorio:
        return {"prs": [], "issues": [], "erros": ["Informe o repositório do GitHub no projeto"], "atualizado": time.time()}
    resultados, erros = _consultar_em_paralelo({
        "prs": (lambda: gh.consultar(["pr", "list", "--repo", repositorio, "--state", "open", "--limit", "50",
                                      "--json", CAMPOS_PR], TTL_LISTAS, forcar), []),
        "issues": (lambda: gh.consultar(["issue", "list", "--repo", repositorio, "--state", "open", "--limit", "100",
                                         "--json", CAMPOS_ISSUE], TTL_LISTAS, forcar), []),
        "status": (lambda: _status_projeto(projeto, forcar), {}),
    })
    status = resultados["status"]
    prs = [_pr(p, status) for p in resultados["prs"]]
    issues = [_issue(i, status) for i in resultados["issues"]]
    corpos = {i["number"]: i.get("body") or "" for i in resultados["issues"]}
    triagem.triar(issues, corpos, prs)
    return {"prs": prs, "issues": issues, "erros": erros, "atualizado": time.time()}

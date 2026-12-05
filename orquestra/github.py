import json
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from . import processos

CAMPOS_PR = "number,title,url,headRefName,isDraft,reviewDecision,statusCheckRollup,updatedAt,author"
CAMPOS_ISSUE = "number,title,url,labels,updatedAt,assignees,body"
ROTULOS_BLOQUEIO = re.compile(r"\b(blocked|bloquead[oa]|bloqueio|on.?hold|aguardando|waiting)\b", re.I)
REFERENCIA_BLOQUEIO = re.compile(
    r"(?:blocked\s+by|depends\s+on|bloquead[oa]\s+por|depende\s+d[aeo]s?|aguarda(?:ndo)?)\s*:?\s*((?:#\d+(?:\s*(?:,|&|\be\b|\band\b)\s*)?)+)",
    re.I)
FALHAS = {"FAILURE", "ERROR", "CANCELLED", "TIMED_OUT", "ACTION_REQUIRED", "STARTUP_FAILURE"}
SUCESSOS = {"SUCCESS", "NEUTRAL", "SKIPPED"}

_cache = {}
_trava = threading.Lock()


class ErroGitHub(Exception):
    pass


def _gh(argumentos, ttl, forcar):
    chave = tuple(argumentos)
    agora = time.time()
    with _trava:
        guardado = _cache.get(chave)
        if guardado and not forcar and agora - guardado[0] < ttl:
            return guardado[1]
    try:
        resultado = processos.rodar(["gh", *argumentos], timeout=60)
    except FileNotFoundError as erro:
        raise ErroGitHub(str(erro))
    if resultado.returncode != 0:
        raise ErroGitHub((resultado.stderr or resultado.stdout).strip()[-400:] or "falha no gh")
    dados = json.loads(resultado.stdout or "null")
    with _trava:
        _cache[chave] = (agora, dados)
    return dados


def limpar_cache():
    with _trava:
        _cache.clear()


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


def bloqueios(issue, abertas):
    rotulo = next((r for r in issue.get("rotulos", []) if ROTULOS_BLOQUEIO.search(r)), "")
    numeros = []
    for trecho in REFERENCIA_BLOQUEIO.findall(issue.get("corpo") or ""):
        for numero in re.findall(r"#(\d+)", trecho):
            numero = int(numero)
            if numero != issue.get("numero") and numero in abertas and numero not in numeros:
                numeros.append(numero)
    return {"bloqueada": bool(rotulo or numeros), "rotulo": rotulo, "por": numeros}


def proxima_acao(issue, pr=None):
    bloqueio = issue.get("bloqueio") or {}
    if bloqueio.get("por"):
        alvos = ", ".join(f"#{n}" for n in bloqueio["por"])
        return {"codigo": "desbloquear", "texto": f"Resolver {alvos} antes"}
    if bloqueio.get("rotulo"):
        return {"codigo": "desbloquear", "texto": f"Remover o bloqueio ({bloqueio['rotulo']})"}
    if pr:
        if pr.get("checks") == "falhou":
            return {"codigo": "corrigir", "texto": f"Corrigir os checks do PR #{pr['numero']}"}
        if pr.get("revisao") == "CHANGES_REQUESTED":
            return {"codigo": "corrigir", "texto": f"Atender a revisão do PR #{pr['numero']}"}
        if pr.get("rascunho"):
            return {"codigo": "concluir", "texto": f"Concluir o rascunho do PR #{pr['numero']}"}
        if pr.get("checks") == "pendente":
            return {"codigo": "aguardar", "texto": f"Aguardar os checks do PR #{pr['numero']}"}
        if pr.get("revisao") == "APPROVED":
            return {"codigo": "mesclar", "texto": f"Mesclar o PR #{pr['numero']}"}
        return {"codigo": "revisar", "texto": f"Revisar o PR #{pr['numero']}"}
    if any("epic" in r.lower() for r in issue.get("rotulos", [])):
        return {"codigo": "planejar", "texto": "Quebrar o épico em sub-issues"}
    if not issue.get("responsaveis"):
        return {"codigo": "iniciar", "texto": "Atribuir e iniciar no fluxo"}
    return {"codigo": "iniciar", "texto": "Iniciar no fluxo"}


def _status_projeto(projeto, forcar):
    github = projeto.get("projeto_github") or {}
    if not github.get("numero") or not github.get("dono"):
        return {}
    dados = _gh(["project", "item-list", str(github["numero"]), "--owner", github["dono"],
                 "--format", "json", "--limit", "200"], 180, forcar)
    repositorio = (projeto.get("repositorio") or "").lower()
    mapa = {}
    for item in (dados or {}).get("items", []):
        conteudo = item.get("content") or {}
        origem = (conteudo.get("repository") or "").lower()
        if conteudo.get("number") and (not origem or not repositorio or origem == repositorio):
            mapa[conteudo["number"]] = item.get("status") or ""
    return mapa


def painel(projeto, forcar=False):
    repositorio = projeto.get("repositorio")
    if not repositorio:
        return {"prs": [], "issues": [], "erros": ["Informe o repositório do GitHub no projeto"], "atualizado": time.time()}
    consultas = {
        "prs": lambda: _gh(["pr", "list", "--repo", repositorio, "--state", "open", "--limit", "50",
                            "--json", CAMPOS_PR], 60, forcar),
        "issues": lambda: _gh(["issue", "list", "--repo", repositorio, "--state", "open", "--limit", "100",
                               "--json", CAMPOS_ISSUE], 60, forcar),
        "status": lambda: _status_projeto(projeto, forcar),
    }
    resultados, erros = {}, []
    with ThreadPoolExecutor(len(consultas)) as grupo:
        futuros = {nome: grupo.submit(consulta) for nome, consulta in consultas.items()}
        for nome, futuro in futuros.items():
            try:
                resultados[nome] = futuro.result() or ({} if nome == "status" else [])
            except Exception as erro:
                erros.append(f"{nome}: {erro}")
                resultados[nome] = {} if nome == "status" else []
    status = resultados["status"]
    prs = [{
        "numero": p["number"],
        "titulo": p["title"],
        "url": p["url"],
        "branch": p["headRefName"],
        "rascunho": p.get("isDraft", False),
        "revisao": p.get("reviewDecision") or "",
        "checks": _checks(p.get("statusCheckRollup")),
        "autor": (p.get("author") or {}).get("login", ""),
        "issue": _issue_do_pr(p),
        "status": status.get(p["number"], ""),
        "atualizado": p.get("updatedAt", ""),
    } for p in resultados["prs"]]
    pr_da_issue = {}
    for p in prs:
        if p["issue"] and p["issue"] not in pr_da_issue:
            pr_da_issue[p["issue"]] = p
    issues = [{
        "numero": i["number"],
        "titulo": i["title"],
        "url": i["url"],
        "rotulos": [r["name"] for r in i.get("labels", [])],
        "responsaveis": [a["login"] for a in i.get("assignees", [])],
        "status": status.get(i["number"], ""),
        "pr": (pr_da_issue.get(i["number"]) or {}).get("numero"),
        "corpo": i.get("body") or "",
        "atualizado": i.get("updatedAt", ""),
    } for i in resultados["issues"]]
    abertas = {i["numero"] for i in issues}
    for issue in issues:
        issue["bloqueio"] = bloqueios(issue, abertas)
        issue["proxima"] = proxima_acao(issue, pr_da_issue.get(issue["numero"]))
        issue["bloqueia"] = []
        del issue["corpo"]
    for issue in issues:
        for numero in issue["bloqueio"]["por"]:
            alvo = next(i for i in issues if i["numero"] == numero)
            alvo["bloqueia"].append(issue["numero"])
    return {"prs": prs, "issues": issues, "erros": erros, "atualizado": time.time()}

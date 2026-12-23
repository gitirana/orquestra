import re

ROTULO_BLOQUEIO = re.compile(r"\b(blocked|bloquead[oa]|bloqueio|on.?hold|aguardando|waiting)\b", re.I)
REFERENCIA_BLOQUEIO = re.compile(
    r"(?:blocked\s+by|depends\s+on|bloquead[oa]\s+por|depende\s+d[aeo]s?|aguarda(?:ndo)?)\s*:?\s*"
    r"((?:#\d+(?:\s*(?:,|&|\be\b|\band\b)\s*)?)+)",
    re.I,
)
NUMERO = re.compile(r"#(\d+)")


def bloqueio(numero, rotulos, corpo, abertas):
    rotulo = next((r for r in rotulos if ROTULO_BLOQUEIO.search(r)), "")
    referencias = (int(n) for trecho in REFERENCIA_BLOQUEIO.findall(corpo or "") for n in NUMERO.findall(trecho))
    por = list(dict.fromkeys(n for n in referencias if n != numero and n in abertas))
    return {"bloqueada": bool(rotulo or por), "rotulo": rotulo, "por": por}


def _acao(codigo, texto):
    return {"codigo": codigo, "texto": texto}


def _acao_do_pr(pr):
    numero = pr["numero"]
    if pr.get("checks") == "falhou":
        return _acao("corrigir", f"Corrigir os checks do PR #{numero}")
    if pr.get("revisao") == "CHANGES_REQUESTED":
        return _acao("corrigir", f"Atender a revisão do PR #{numero}")
    if pr.get("rascunho"):
        return _acao("concluir", f"Concluir o rascunho do PR #{numero}")
    if pr.get("checks") == "pendente":
        return _acao("aguardar", f"Aguardar os checks do PR #{numero}")
    if pr.get("revisao") == "APPROVED" and pr.get("checks") != "ok":
        return _acao("aguardar", f"Confirmar checks do PR #{numero}")
    if pr.get("revisao") == "APPROVED" and pr.get("integracao") != "CLEAN":
        return _acao("revisar", f"Conferir bloqueios de integração do PR #{numero}")
    if pr.get("revisao") == "APPROVED":
        return _acao("mesclar", f"Mesclar o PR #{numero}")
    return _acao("revisar", f"Revisar o PR #{numero}")


def proxima_acao(issue, pr=None):
    trava = issue["bloqueio"]
    if trava["por"]:
        return _acao("desbloquear", f"Resolver {', '.join(f'#{n}' for n in trava['por'])} antes")
    if trava["rotulo"]:
        return _acao("desbloquear", f"Remover o bloqueio ({trava['rotulo']})")
    if pr:
        return _acao_do_pr(pr)
    if any("epic" in r.lower() for r in issue["rotulos"]):
        return _acao("planejar", "Quebrar o épico em sub-issues")
    if not issue["responsaveis"]:
        return _acao("iniciar", "Atribuir e iniciar no fluxo")
    return _acao("iniciar", "Iniciar no fluxo")


def triar(issues, corpos, prs):
    pr_da_issue = {}
    for pr in prs:
        if pr["issue"]:
            pr_da_issue.setdefault(pr["issue"], pr)
    abertas = {i["numero"] for i in issues}
    bloqueia = {numero: [] for numero in abertas}
    for issue in issues:
        numero = issue["numero"]
        issue["pr"] = pr_da_issue.get(numero, {}).get("numero")
        issue["bloqueio"] = bloqueio(numero, issue["rotulos"], corpos.get(numero), abertas)
        issue["proxima"] = proxima_acao(issue, pr_da_issue.get(numero))
        for bloqueadora in issue["bloqueio"]["por"]:
            bloqueia[bloqueadora].append(numero)
    for issue in issues:
        issue["bloqueia"] = bloqueia[issue["numero"]]
    return issues

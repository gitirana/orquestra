import re
from concurrent.futures import ThreadPoolExecutor

from .. import gh, processos
from . import links

TIMEOUT_GH = 20
TIMEOUT_GIT = 10
REMOTO_GITHUB = re.compile(r"github\.com[:/]([^/]+/[^/]+?)(?:\.git)?/?$")
CONSULTA_PROJETOS = (
    "query($dono:String!,$nome:String!){repository(owner:$dono,name:$nome){projectsV2(first:10){nodes{"
    "number title closed owner{__typename ... on User{login} ... on Organization{login}}}}}}"
)


def de_origem(pasta):
    try:
        origem = processos.rodar(["git", "-C", str(pasta), "remote", "get-url", "origin"], timeout=TIMEOUT_GIT)
    except OSError:
        return ""
    encontrado = REMOTO_GITHUB.search(origem.stdout.strip())
    return encontrado.group(1) if encontrado else ""


def _consultar(repositorio):
    dono, nome = repositorio.split("/", 1)
    with ThreadPoolExecutor(2) as grupo:
        repo = grupo.submit(gh.consultar_ou_nada, ["repo", "view", repositorio, "--json", "description,homepageUrl,url"],
                            TIMEOUT_GH)
        projetos = grupo.submit(gh.consultar_ou_nada, ["api", "graphql", "-f", f"query={CONSULTA_PROJETOS}",
                                                       "-F", f"dono={dono}", "-F", f"nome={nome}"], TIMEOUT_GH)
        return repo.result() or {}, projetos.result() or {}


def _projetos_abertos(resposta):
    repositorio = (resposta.get("data") or {}).get("repository") or {}
    nos = (repositorio.get("projectsV2") or {}).get("nodes") or []
    return [n for n in nos if n and not n.get("closed")]


def _projeto_unico(abertos):
    if len(abertos) != 1:
        return None, None
    dono = abertos[0].get("owner") or {}
    projeto = {"dono": dono.get("login", ""), "numero": str(abertos[0]["number"])}
    tipo = "orgs" if dono.get("__typename") == "Organization" else "users"
    link = {"rotulo": f"Project: {abertos[0]['title']}",
            "url": f"https://github.com/{tipo}/{projeto['dono']}/projects/{projeto['numero']}"}
    return projeto, link


def do_github(repositorio):
    repo, projetos = _consultar(repositorio)
    url = repo.get("url") or f"https://github.com/{repositorio}"
    encontrados = [{"rotulo": "Repositório", "url": url}, {"rotulo": "Issues", "url": f"{url}/issues"},
                   {"rotulo": "Pull requests", "url": f"{url}/pulls"}]
    if repo.get("homepageUrl"):
        encontrados.insert(1, {"rotulo": links.rotulo(repo["homepageUrl"]) or "Site", "url": repo["homepageUrl"]})
    abertos = _projetos_abertos(projetos)
    projeto, link_projeto = _projeto_unico(abertos)
    if link_projeto:
        encontrados.append(link_projeto)
    return {"descricao": repo.get("description") or "", "links": encontrados, "projeto_github": projeto,
            "projetos_encontrados": len(abertos)}

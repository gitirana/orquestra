import json
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import processos

DOMINIOS = [
    ("figma.com", "Figma"),
    ("vercel.app", "Vercel"),
    ("vercel.com", "Vercel"),
    ("netlify.app", "Netlify"),
    ("sentry.io", "Sentry"),
    ("notion.so", "Notion"),
    ("notion.site", "Notion"),
    ("linear.app", "Linear"),
    ("trello.com", "Trello"),
    ("miro.com", "Miro"),
    ("web.app", "Firebase Hosting"),
    ("firebaseapp.com", "Firebase Hosting"),
    ("console.firebase.google.com", "Firebase"),
    ("supabase.co", "Supabase"),
    ("railway.app", "Railway"),
    ("fly.dev", "Fly.io"),
    ("onrender.com", "Render"),
    ("docs.google.com", "Google Docs"),
    ("drive.google.com", "Google Drive"),
    ("pub.dev", "pub.dev"),
    ("npmjs.com", "npm"),
    ("play.google.com", "Google Play"),
    ("apps.apple.com", "App Store"),
]
URL = re.compile(r"https?://[^\s)\]>\"'`]+")
LINK_MARKDOWN = re.compile(r"(?<!!)\[([^\]\[]{1,60})\]\((https?://[^)\s]+)\)")
HOSTS_IGNORADOS = ("github.com", "img.shields.io", "shields.io", "badge.fury.io", "codecov.io", "localhost", "127.0.0.1",
                   "example.com")
ARQUIVOS_COM_LINKS = ["README.md", "CLAUDE.md", "AGENTS.md", "GEMINI.md", "CONTRIBUTING.md"]
LIMITE_LEITURA = 200_000


def _ler(arquivo):
    try:
        if arquivo.is_file() and arquivo.stat().st_size <= LIMITE_LEITURA:
            return arquivo.read_text(encoding="utf-8", errors="replace")
    except OSError:
        pass
    return ""


def _rotulo(url):
    host = re.sub(r"^https?://", "", url).split("/")[0].lower()
    for dominio, rotulo in DOMINIOS:
        if host == dominio or host.endswith("." + dominio):
            if dominio == "figma.com":
                partes = url.split("?")[0].rstrip("/").split("/")
                if len(partes) >= 6 and partes[3] in ("design", "file", "board", "proto", "make"):
                    nome = partes[5].replace("-", " ")
                    return f"{'FigJam' if partes[3] == 'board' else 'Figma'}: {nome}"
            return rotulo
    return None


def _host(url):
    return re.sub(r"^https?://", "", url).split("/")[0].split(":")[0].lower()


def _links_nomeados_do_readme(pasta):
    links = []
    topo = re.split(r"^## ", _ler(pasta / "README.md"), maxsplit=1, flags=re.MULTILINE)[0]
    for texto, url in LINK_MARKDOWN.findall(topo):
        host = _host(url)
        rotulo = re.sub(r"[*_`]", "", texto).strip()
        if not rotulo or any(host == h or host.endswith("." + h) for h in HOSTS_IGNORADOS):
            continue
        if re.search(r"\.(png|jpe?g|gif|svg|webp)(\?|$)", url, re.IGNORECASE):
            continue
        links.append({"rotulo": rotulo, "url": url})
    return links


def _links_da_pasta(pasta):
    textos = [_ler(pasta / nome) for nome in ARQUIVOS_COM_LINKS]
    docs = pasta / "docs"
    if docs.is_dir():
        textos += [_ler(a) for a in sorted(docs.glob("*.md"))[:20]]
    links = []
    for texto in textos:
        for url in URL.findall(texto):
            url = url.rstrip(".,;:")
            rotulo = _rotulo(url)
            if rotulo:
                links.append({"rotulo": rotulo, "url": url})
    return _links_nomeados_do_readme(pasta) + links


def _limpar_markdown(texto):
    texto = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", texto)
    return re.sub(r"[*_`]{1,3}", "", texto).strip()


def _cortar(texto, limite=320):
    if len(texto) <= limite:
        return texto
    corte = texto[:limite]
    return corte[: corte.rfind(". ") + 1] if ". " in corte else corte.rsplit(" ", 1)[0] + "…"


def _notas_do_readme(pasta):
    paragrafos, atual = [], []
    for linha in _ler(pasta / "README.md").splitlines() + [""]:
        limpa = linha.strip()
        if limpa and not limpa.startswith(("#", "<", "```", "---", "|")):
            atual.append(limpa)
            continue
        if atual:
            paragrafos.append(" ".join(atual))
            atual = []
    for paragrafo in paragrafos:
        if paragrafo.startswith(">"):
            texto = _limpar_markdown(re.sub(r"^>\s*", "", paragrafo.replace(" > ", " ")))
            if len(texto) >= 30:
                return _cortar(texto)
    for paragrafo in paragrafos:
        if paragrafo.startswith(("![", "[![", "- ", "* ", "1. ", ">")) or len(re.findall(r"\]\(", paragrafo)) >= 3:
            continue
        texto = _limpar_markdown(paragrafo)
        if len(texto) >= 30:
            return _cortar(texto)
    return ""


def _ferramentas(pasta):
    encontradas = []

    def marcar(nome, condicao):
        if condicao and nome not in encontradas:
            encontradas.append(nome)

    existe = lambda *partes: (pasta.joinpath(*partes)).exists()
    pubspecs = " ".join(_ler(a).lower() for a in [pasta / "pubspec.yaml", *pasta.glob("packages/*/pubspec.yaml")])
    pacote = _ler(pasta / "package.json").lower()
    marcar("Claude Code", existe("CLAUDE.md") or existe(".claude"))
    marcar("Codex CLI", existe("AGENTS.md"))
    marcar("Antigravity CLI", existe("GEMINI.md"))
    marcar("GitHub Spec Kit", existe(".specify"))
    marcar("GitHub Actions", existe(".github", "workflows"))
    marcar("Flutter", "flutter:" in pubspecs or "sdk: flutter" in pubspecs)
    marcar("Dart", bool(pubspecs))
    marcar("Serverpod", "serverpod" in pubspecs)
    marcar("Melos", "melos" in pubspecs or existe("melos.yaml"))
    marcar("Node.js", bool(pacote))
    for dependencia, nome in (("\"react\"", "React"), ("\"next\"", "Next.js"), ("\"vue\"", "Vue"), ("\"svelte\"", "Svelte"),
                              ("\"vite\"", "Vite"), ("\"typescript\"", "TypeScript"), ("\"tailwindcss\"", "Tailwind CSS")):
        marcar(nome, dependencia in pacote)
    marcar("Python", existe("pyproject.toml") or existe("requirements.txt"))
    marcar("Docker", existe("Dockerfile") or existe("docker-compose.yml") or existe("docker-compose.yaml")
           or bool(list(pasta.glob("packages/*/docker-compose.y*ml"))))
    marcar("Firebase", existe("firebase.json"))
    marcar("Vercel", existe("vercel.json"))
    marcar("Sentry", "sentry" in pubspecs or "sentry" in pacote)
    return encontradas


def _gh_json(argumentos):
    try:
        resultado = processos.rodar(["gh", *argumentos], timeout=20)
    except (FileNotFoundError, OSError):
        return None
    if resultado.returncode != 0:
        return None
    try:
        return json.loads(resultado.stdout or "null")
    except json.JSONDecodeError:
        return None


CONSULTA_PROJETOS = (
    "query($dono:String!,$nome:String!){repository(owner:$dono,name:$nome){projectsV2(first:10){nodes{"
    "number title closed owner{__typename ... on User{login} ... on Organization{login}}}}}}"
)


def _github(repositorio):
    dono, nome = repositorio.split("/", 1)
    with ThreadPoolExecutor(2) as grupo:
        repo = grupo.submit(_gh_json, ["repo", "view", repositorio, "--json", "description,homepageUrl,url"])
        projetos = grupo.submit(_gh_json, ["api", "graphql", "-f", f"query={CONSULTA_PROJETOS}",
                                           "-F", f"dono={dono}", "-F", f"nome={nome}"])
        repo, projetos = repo.result() or {}, projetos.result() or {}
    url = repo.get("url") or f"https://github.com/{repositorio}"
    links = [{"rotulo": "Repositório", "url": url}, {"rotulo": "Issues", "url": f"{url}/issues"},
             {"rotulo": "Pull requests", "url": f"{url}/pulls"}]
    if repo.get("homepageUrl"):
        links.insert(1, {"rotulo": _rotulo(repo["homepageUrl"]) or "Site", "url": repo["homepageUrl"]})
    nos = (((projetos.get("data") or {}).get("repository") or {}).get("projectsV2") or {}).get("nodes") or []
    abertos = [n for n in nos if n and not n.get("closed")]
    projeto = None
    if len(abertos) == 1:
        dono_projeto = abertos[0].get("owner") or {}
        projeto = {"dono": dono_projeto.get("login", ""), "numero": str(abertos[0]["number"])}
        tipo = "orgs" if dono_projeto.get("__typename") == "Organization" else "users"
        links.append({"rotulo": f"Project: {abertos[0]['title']}",
                      "url": f"https://github.com/{tipo}/{projeto['dono']}/projects/{projeto['numero']}"})
    return {"descricao": repo.get("description") or "", "links": links, "projeto_github": projeto,
            "projetos_encontrados": len(abertos)}


def _sem_repetidos(links):
    vistos, resultado = set(), []
    for link in links:
        chave = link["url"].rstrip("/").lower()
        if chave not in vistos:
            vistos.add(chave)
            resultado.append(link)
    return resultado[:12]


def detectar(caminho):
    pasta = Path(caminho).expanduser()
    if not pasta.is_dir():
        raise ValueError("Pasta não encontrada")
    resultado = {"nome": pasta.name, "repositorio": "", "rotas": "", "ferramentas": _ferramentas(pasta),
                 "notas": _notas_do_readme(pasta), "links": [], "projeto_github": None, "projetos_encontrados": 0}
    try:
        origem = processos.rodar(["git", "-C", str(pasta), "remote", "get-url", "origin"], timeout=10).stdout.strip()
        encontrado = re.search(r"github\.com[:/]([^/]+/[^/]+?)(?:\.git)?/?$", origem)
        if encontrado:
            resultado["repositorio"] = encontrado.group(1)
    except (FileNotFoundError, OSError):
        pass
    if (pasta / "scripts" / "ia" / "rotas.json").is_file():
        resultado["rotas"] = "scripts/ia/rotas.json"
    links_pasta = _links_da_pasta(pasta)
    if resultado["repositorio"]:
        github = _github(resultado["repositorio"])
        resultado["links"] = _sem_repetidos(github["links"] + links_pasta)
        resultado["projeto_github"] = github["projeto_github"]
        resultado["projetos_encontrados"] = github["projetos_encontrados"]
        resultado["notas"] = resultado["notas"] or github["descricao"]
    else:
        resultado["links"] = _sem_repetidos(links_pasta)
    if any(l["rotulo"].startswith(("Figma", "FigJam")) for l in resultado["links"]) and "Figma" not in resultado["ferramentas"]:
        resultado["ferramentas"].append("Figma")
    return resultado

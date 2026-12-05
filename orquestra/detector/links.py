import re

from .arquivos import ler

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
TIPOS_FIGMA = ("design", "file", "board", "proto", "make")
HOSTS_IGNORADOS = ("github.com", "img.shields.io", "shields.io", "badge.fury.io", "codecov.io", "localhost", "127.0.0.1",
                   "example.com")
ARQUIVOS_COM_LINKS = ["README.md", "CLAUDE.md", "AGENTS.md", "GEMINI.md", "CONTRIBUTING.md"]
LIMITE_DOCS = 20
LIMITE_LINKS = 12

URL = re.compile(r"https?://[^\s)\]>\"'`]+")
LINK_MARKDOWN = re.compile(r"(?<!!)\[([^\]\[]{1,60})\]\((https?://[^)\s]+)\)")
IMAGEM = re.compile(r"\.(png|jpe?g|gif|svg|webp)(\?|$)", re.IGNORECASE)
TITULO_DE_SECAO = re.compile(r"^## ", re.MULTILINE)


def host(url):
    return re.sub(r"^https?://", "", url).split("/")[0].split(":")[0].lower()


def _pertence(nome_host, dominio):
    return nome_host == dominio or nome_host.endswith("." + dominio)


def _rotulo_figma(url):
    partes = url.split("?")[0].rstrip("/").split("/")
    if len(partes) >= 6 and partes[3] in TIPOS_FIGMA:
        nome = partes[5].replace("-", " ")
        return f"{'FigJam' if partes[3] == 'board' else 'Figma'}: {nome}"
    return None


def rotulo(url):
    nome_host = host(url)
    for dominio, nome in DOMINIOS:
        if _pertence(nome_host, dominio):
            return (dominio == "figma.com" and _rotulo_figma(url)) or nome
    return None


def _links_nomeados_do_readme(pasta):
    topo = TITULO_DE_SECAO.split(ler(pasta / "README.md"), maxsplit=1)[0]
    links = []
    for texto, url in LINK_MARKDOWN.findall(topo):
        nome = re.sub(r"[*_`]", "", texto).strip()
        if not nome or any(_pertence(host(url), h) for h in HOSTS_IGNORADOS) or IMAGEM.search(url):
            continue
        links.append({"rotulo": nome, "url": url})
    return links


def _textos(pasta):
    textos = [ler(pasta / nome) for nome in ARQUIVOS_COM_LINKS]
    docs = pasta / "docs"
    if docs.is_dir():
        textos += [ler(a) for a in sorted(docs.glob("*.md"))[:LIMITE_DOCS]]
    return textos


def _links_conhecidos(pasta):
    links = []
    for texto in _textos(pasta):
        for url in URL.findall(texto):
            url = url.rstrip(".,;:")
            nome = rotulo(url)
            if nome:
                links.append({"rotulo": nome, "url": url})
    return links


def da_pasta(pasta):
    return _links_nomeados_do_readme(pasta) + _links_conhecidos(pasta)


def sem_repetidos(links):
    vistos, resultado = set(), []
    for link in links:
        chave = link["url"].rstrip("/").lower()
        if chave not in vistos:
            vistos.add(chave)
            resultado.append(link)
    return resultado[:LIMITE_LINKS]

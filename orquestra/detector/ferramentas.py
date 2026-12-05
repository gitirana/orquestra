from .arquivos import ler

DEPENDENCIAS_NODE = (("react", "React"), ("next", "Next.js"), ("vue", "Vue"), ("svelte", "Svelte"), ("vite", "Vite"),
                     ("typescript", "TypeScript"), ("tailwindcss", "Tailwind CSS"))


def detectar(pasta):
    encontradas = []

    def marcar(nome, condicao):
        if condicao and nome not in encontradas:
            encontradas.append(nome)

    def existe(*partes):
        return pasta.joinpath(*partes).exists()

    pubspecs = " ".join(ler(a).lower() for a in [pasta / "pubspec.yaml", *pasta.glob("packages/*/pubspec.yaml")])
    pacote = ler(pasta / "package.json").lower()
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
    for dependencia, nome in DEPENDENCIAS_NODE:
        marcar(nome, f'"{dependencia}"' in pacote)
    marcar("Python", existe("pyproject.toml") or existe("requirements.txt"))
    marcar("Docker", existe("Dockerfile") or existe("docker-compose.yml") or existe("docker-compose.yaml")
           or any(pasta.glob("packages/*/docker-compose.y*ml")))
    marcar("Firebase", existe("firebase.json"))
    marcar("Vercel", existe("vercel.json"))
    marcar("Sentry", "sentry" in pubspecs or "sentry" in pacote)
    return encontradas

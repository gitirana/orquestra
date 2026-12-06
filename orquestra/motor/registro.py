import json
from collections import Counter
from datetime import datetime

LIMITE_EVENTOS = 3000


def registrar(projeto, evento):
    projeto.log.parent.mkdir(parents=True, exist_ok=True)
    linha = {**evento, "quando": datetime.now().isoformat(timespec="seconds")}
    with projeto.log.open("a", encoding="utf-8") as arquivo:
        arquivo.write(json.dumps(linha, ensure_ascii=False) + "\n")


def eventos(projeto, limite=LIMITE_EVENTOS):
    if not projeto.log.is_file():
        return []
    resultado = []
    linhas = projeto.log.read_text(encoding="utf-8", errors="replace").splitlines()
    for linha in linhas[-limite:] if limite else linhas:
        try:
            resultado.append(json.loads(linha))
        except json.JSONDecodeError:
            continue
    return resultado


def contagem(lista):
    total = Counter((str(e.get("acao")), str(e.get("executor")), str(e.get("status"))) for e in lista)
    return [{"acao": a, "executor": ex, "status": st, "total": n} for (a, ex, st), n in sorted(total.items())]

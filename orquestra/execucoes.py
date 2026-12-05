import json
import re
import threading
import time
import uuid
from collections import defaultdict

from . import armazenamento, processos

SINAIS_DE_COTA = re.compile(
    r"quota|rate.?limit|usage limit|limit reached|resource_exhausted|too many requests|out of credits|"
    r"credits exhausted|\b429\b|exceeded your",
    re.IGNORECASE,
)
LIMITE_LINHAS = 4000

_execucoes = {}
_trava = threading.Lock()


class SemExecutor(Exception):
    pass


class FalhaExecucao(Exception):
    pass


class Execucao:
    def __init__(self, projeto, titulo, alvo, tipo, prompt=""):
        self.id = uuid.uuid4().hex[:10]
        self.projeto = projeto["id"]
        self.cwd = projeto["caminho"]
        self.titulo = titulo
        self.alvo = alvo or {}
        self.tipo = tipo
        self.status = "rodando"
        self.agente = ""
        self.linhas = []
        self.base = 0
        self.uso = {"prompt_caracteres": len(prompt)}
        self.tentativas = []
        self.inicio = time.time()
        self.fim = None
        self.processo = None
        self.cancelada = False

    def escrever(self, texto):
        if texto is None:
            return
        self.linhas.extend(str(texto).splitlines() or [""])
        excesso = len(self.linhas) - LIMITE_LINHAS
        if excesso > 0:
            del self.linhas[:excesso]
            self.base += excesso

    def resumo(self):
        return {
            "id": self.id, "projeto": self.projeto, "titulo": self.titulo, "alvo": self.alvo, "tipo": self.tipo,
            "status": self.status, "agente": self.agente, "uso": self.uso, "tentativas": self.tentativas,
            "inicio": self.inicio, "fim": self.fim,
        }


def montar_comando(agente, modelo, modo):
    base = agente["comando_leitura" if modo == "leitura" else "comando_edicao"]
    comando = []
    for parte in base:
        if parte != "{modelo}":
            comando.append(parte)
        elif modelo and modelo != "padrão":
            comando.extend(p.replace("{modelo}", modelo) for p in agente.get("args_modelo", []))
    return comando


def montar_cadeia(agente, modelo, fallback):
    configuracao = armazenamento.agentes()
    if agente not in configuracao:
        raise ValueError("Agente desconhecido")
    cadeia = [(agente, modelo or configuracao[agente]["modelos"][0])]
    if fallback:
        for item in configuracao[agente].get("fallback", []):
            nome, _, modelo_reserva = item.partition(":")
            par = (nome, modelo_reserva or configuracao.get(nome, {}).get("modelos", ["padrão"])[0])
            if nome in configuracao and par[1] != "opus" and par not in cadeia:
                cadeia.append(par)
    return cadeia


def _resumo_ferramenta(entrada):
    for chave in ("command", "file_path", "pattern", "path", "url"):
        if entrada.get(chave):
            return str(entrada[chave]).replace("\n", " ")[:140]
    return ""


def _interpretar(execucao, linha, formato):
    if formato != "claude-stream":
        return linha.rstrip("\n")
    try:
        evento = json.loads(linha)
    except json.JSONDecodeError:
        return linha.rstrip("\n") or None
    tipo = evento.get("type")
    if tipo == "assistant":
        partes = []
        for bloco in (evento.get("message") or {}).get("content") or []:
            if bloco.get("type") == "text" and bloco.get("text", "").strip():
                partes.append(bloco["text"].strip())
            elif bloco.get("type") == "tool_use":
                partes.append(f"⚙ {bloco.get('name')} {_resumo_ferramenta(bloco.get('input') or {})}".rstrip())
        return "\n".join(partes) or None
    if tipo == "result":
        uso = evento.get("usage") or {}
        execucao.uso.update({
            "entrada": uso.get("input_tokens", 0),
            "saida": uso.get("output_tokens", 0),
            "cache_lido": uso.get("cache_read_input_tokens", 0),
            "cache_criado": uso.get("cache_creation_input_tokens", 0),
            "custo": evento.get("total_cost_usd"),
            "turnos": evento.get("num_turns"),
            "erro": bool(evento.get("is_error")),
        })
        texto = f"■ fim ({evento.get('subtype', '')})"
        if evento.get("is_error") and evento.get("result"):
            texto += f"\n{evento['result']}"
        return texto
    return None


def _executar(execucao, agente, comando, prompt):
    if not processos.existe(comando[0]):
        raise SemExecutor(f"{comando[0]} não está instalado")
    execucao.processo = processos.iniciar(comando, execucao.cwd, com_entrada=True)
    try:
        execucao.processo.stdin.write(prompt)
        execucao.processo.stdin.close()
    except OSError:
        pass
    recentes = []
    formato = agente.get("formato", "texto")
    for linha in execucao.processo.stdout:
        recentes.append(linha)
        if len(recentes) > 400:
            del recentes[:200]
        execucao.escrever(_interpretar(execucao, linha, formato))
    codigo = execucao.processo.wait()
    execucao.processo.stdout.close()
    if execucao.cancelada:
        return
    if codigo != 0 or execucao.uso.get("erro"):
        if SINAIS_DE_COTA.search("".join(recentes)[-4000:]):
            raise SemExecutor(f"{execucao.agente} sem cota")
        raise FalhaExecucao(f"{execucao.agente} terminou com código {codigo}")


def _rodar_agente(execucao, cadeia, prompt, modo):
    configuracao = armazenamento.agentes()
    try:
        for nome, modelo in cadeia:
            if execucao.cancelada:
                break
            execucao.agente = f"{nome}:{modelo}"
            execucao.escrever(f"▶ {execucao.agente}")
            inicio = time.time()
            try:
                _executar(execucao, configuracao[nome], montar_comando(configuracao[nome], modelo, modo), prompt)
                execucao.tentativas.append({"agente": execucao.agente, "status": "ok",
                                            "segundos": round(time.time() - inicio)})
                execucao.status = "ok"
                break
            except SemExecutor as motivo:
                execucao.tentativas.append({"agente": execucao.agente, "status": "pulado", "motivo": str(motivo)})
                execucao.escrever(f"⚠ {motivo}. Passando para o próximo.")
            except FalhaExecucao as motivo:
                execucao.tentativas.append({"agente": execucao.agente, "status": "erro"})
                execucao.escrever(f"✖ {motivo}")
                execucao.status = "erro"
                break
        else:
            execucao.status = "sem executor"
            execucao.escrever("✖ Nenhum agente disponível na cadeia.")
    except Exception as erro:
        execucao.status = "erro"
        execucao.escrever(f"✖ {erro}")
    _finalizar(execucao)


def _rodar_comando(execucao, comando):
    try:
        execucao.processo = processos.iniciar(comando, execucao.cwd, com_entrada=False)
        for linha in execucao.processo.stdout:
            execucao.escrever(linha.rstrip("\n"))
        codigo = execucao.processo.wait()
        execucao.processo.stdout.close()
        execucao.status = "ok" if codigo == 0 else "erro"
    except Exception as erro:
        execucao.status = "erro"
        execucao.escrever(f"✖ {erro}")
    _finalizar(execucao)


def _finalizar(execucao):
    if execucao.cancelada:
        execucao.status = "cancelada"
    execucao.fim = time.time()
    pasta = armazenamento.PASTA / "logs"
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / f"{execucao.id}.log").write_text("\n".join(execucao.linhas), encoding="utf-8")
    with (armazenamento.PASTA / "execucoes.jsonl").open("a", encoding="utf-8") as historico:
        historico.write(json.dumps(execucao.resumo(), ensure_ascii=False) + "\n")


def _registrar(execucao, alvo, *argumentos):
    with _trava:
        _execucoes[execucao.id] = execucao
    threading.Thread(target=alvo, args=(execucao, *argumentos), daemon=True).start()
    return execucao.resumo()


def iniciar_agente(projeto, titulo, alvo, cadeia, prompt, modo):
    execucao = Execucao(projeto, titulo, alvo, "agente", prompt)
    execucao.agente = f"{cadeia[0][0]}:{cadeia[0][1]}"
    return _registrar(execucao, _rodar_agente, cadeia, prompt, modo)


def iniciar_comando(projeto, titulo, comando):
    execucao = Execucao(projeto, titulo, {}, "fluxo")
    execucao.agente = "fluxo.py"
    execucao.escrever("$ " + " ".join(comando[1:]))
    return _registrar(execucao, _rodar_comando, comando)


def cancelar(identificador):
    execucao = _execucoes.get(identificador)
    if not execucao or execucao.status != "rodando":
        raise ValueError("Execução não está rodando")
    execucao.cancelada = True
    processos.encerrar(execucao.processo)
    return execucao.resumo()


def _historico():
    arquivo = armazenamento.PASTA / "execucoes.jsonl"
    if not arquivo.exists():
        return []
    resultado = []
    for linha in arquivo.read_text(encoding="utf-8", errors="replace").splitlines()[-2000:]:
        try:
            resultado.append(json.loads(linha))
        except json.JSONDecodeError:
            continue
    return resultado


def listar(projeto=None, limite=100):
    with _trava:
        atuais = {e.id: e.resumo() for e in _execucoes.values()}
    todos = {r["id"]: r for r in _historico()}
    todos.update(atuais)
    lista = [r for r in todos.values() if not projeto or r["projeto"] == projeto]
    return sorted(lista, key=lambda r: r["inicio"], reverse=True)[:limite]


def detalhe(identificador, desde=0):
    execucao = _execucoes.get(identificador)
    if execucao:
        inicio = max(int(desde) - execucao.base, 0)
        return {**execucao.resumo(), "linhas": execucao.linhas[inicio:], "proximo": execucao.base + len(execucao.linhas)}
    resumo = next((r for r in _historico() if r["id"] == identificador), None)
    if not resumo:
        raise ValueError("Execução não encontrada")
    log = armazenamento.PASTA / "logs" / f"{identificador}.log"
    linhas = log.read_text(encoding="utf-8", errors="replace").splitlines() if log.exists() else []
    return {**resumo, "linhas": linhas[int(desde):], "proximo": len(linhas)}


def uso(projeto=None):
    grupos = defaultdict(lambda: {"execucoes": 0, "ok": 0, "pulos": 0, "entrada": 0, "saida": 0, "cache_lido": 0,
                                  "cache_criado": 0, "custo": 0.0, "segundos": 0, "prompt_caracteres": 0})
    for registro in _historico():
        if projeto and registro["projeto"] != projeto:
            continue
        for tentativa in registro.get("tentativas", []):
            if tentativa["status"] == "pulado":
                grupos[tentativa["agente"]]["pulos"] += 1
        grupo = grupos[registro.get("agente") or "?"]
        dados = registro.get("uso") or {}
        grupo["execucoes"] += 1
        grupo["ok"] += registro.get("status") == "ok"
        for chave in ("entrada", "saida", "cache_lido", "cache_criado", "prompt_caracteres"):
            grupo[chave] += dados.get(chave) or 0
        grupo["custo"] += dados.get("custo") or 0
        grupo["segundos"] += round((registro.get("fim") or registro["inicio"]) - registro["inicio"])
    return [{"agente": nome, **valores} for nome, valores in sorted(grupos.items())]

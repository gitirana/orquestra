from .. import cerebro, execucoes, tarefas
from .roteador import projeto_ou_404


def _prompt_com_cerebro(prompt, projeto, alvo):
    contexto = cerebro.contexto(projeto["id"], alvo.get("numero"))
    return "\n\n".join(p for p in (prompt, contexto) if p)


def _titulo(tarefa, alvo):
    rotulo = tarefas.TAREFAS[tarefa]["rotulo"]
    return f"{rotulo} #{alvo['numero']}" if alvo.get("numero") else rotulo


def registrar(roteador):
    @roteador.rota("POST", r"/api/projetos/(\w+)/delegar")
    def delegar(requisicao, identificador):
        corpo = requisicao.corpo
        projeto = projeto_ou_404(identificador)
        alvo = corpo.get("alvo") or {}
        prompt, modo = tarefas.montar_prompt(corpo["tarefa"], alvo, corpo.get("extra"))
        if corpo.get("cerebro"):
            prompt = _prompt_com_cerebro(prompt, projeto, alvo)
        cadeia = execucoes.montar_cadeia(corpo["agente"], corpo.get("modelo"), corpo.get("fallback", True))
        return execucoes.iniciar_agente(projeto, _titulo(corpo["tarefa"], alvo), alvo, cadeia, prompt, modo)

    @roteador.rota("GET", "/api/execucoes")
    def listar(requisicao):
        return execucoes.listar(requisicao.parametro("projeto"))

    @roteador.rota("GET", r"/api/execucoes/(\w+)")
    def detalhe(requisicao, identificador):
        return execucoes.detalhe(identificador, requisicao.parametro("desde", "0"))

    @roteador.rota("POST", r"/api/execucoes/(\w+)/cancelar")
    def cancelar(requisicao, identificador):
        return execucoes.cancelar(identificador)

    @roteador.rota("GET", "/api/uso")
    def uso(requisicao):
        return execucoes.uso(requisicao.parametro("projeto"))

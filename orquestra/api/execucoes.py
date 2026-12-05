from .. import cerebro, execucoes, resumos, tarefas
from .roteador import inteiro_ou_nada, projeto_ou_404


def prompt_completo(prompt, corpo, projeto_id, numero):
    partes = [prompt]
    if corpo.get("cerebro"):
        partes.append(cerebro.contexto(projeto_id, numero))
    if corpo.get("resumos"):
        partes.append(resumos.contexto(projeto_id, numero))
    if corpo.get("resumir", True):
        partes.append(resumos.INSTRUCAO)
    return "\n\n".join(p for p in partes if p)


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
        prompt = prompt_completo(prompt, corpo, projeto["id"], alvo.get("numero"))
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

    @roteador.rota("GET", r"/api/projetos/(\w+)/resumos")
    def listar_resumos(requisicao, identificador):
        projeto_ou_404(identificador)
        return {"campos": resumos.CAMPOS, "resumos": resumos.listar(identificador)}

    @roteador.rota("GET", r"/api/projetos/(\w+)/resumos/contexto")
    def contexto_resumos(requisicao, identificador):
        projeto_ou_404(identificador)
        return {"texto": resumos.contexto(identificador, inteiro_ou_nada(requisicao.parametro("numero"))),
                "instrucao": resumos.INSTRUCAO}

    @roteador.rota("PUT", r"/api/projetos/(\w+)/resumos/(\w+)")
    def editar_resumo(requisicao, identificador, execucao):
        projeto_ou_404(identificador)
        return resumos.editar(identificador, execucao, requisicao.corpo)

    @roteador.rota("GET", "/api/uso")
    def uso(requisicao):
        return execucoes.uso(requisicao.parametro("projeto"))

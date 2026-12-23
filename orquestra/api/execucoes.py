from .. import ambiente, auditoria, cerebro, execucoes, github, resumos, tarefas
from ..execucoes.validacao import opcoes
from .roteador import inteiro_ou_nada, projeto_ou_404


def prompt_completo(prompt, corpo, projeto_id, numero):
    partes = [prompt]
    if corpo.get("cerebro"):
        partes.append(cerebro.contexto(projeto_id, numero))
    if corpo.get("resumos"):
        partes.append(resumos.contexto(projeto_id, numero))
    if corpo.get("resumir"):
        partes.append(resumos.INSTRUCAO)
    return "\n\n".join(p for p in partes if p)


def _titulo(tarefa, alvo):
    rotulo = tarefas.TAREFAS[tarefa]["rotulo"]
    return f"{rotulo} #{alvo['numero']}" if alvo.get("numero") else rotulo


def registrar(roteador):
    achado = r"/api/projetos/(\w+)/revisoes/(\w+)/achados/(\d+)/correcao"

    @roteador.rota("GET", achado)
    def previa_correcao(requisicao, identificador, origem, indice):
        projeto = projeto_ou_404(identificador)
        plano = execucoes.correcao.preparar(projeto, origem, int(indice))
        return {k: plano[k] for k in ("achado", "prompt", "assinatura", "alvo")} | {"perfis": opcoes(projeto)}

    @roteador.rota("POST", achado)
    def corrigir(requisicao, identificador, origem, indice):
        projeto = projeto_ou_404(identificador)
        plano = execucoes.correcao.preparar(projeto, origem, int(indice))
        return execucoes.iniciar_correcao(projeto, plano, requisicao.corpo["assinatura"], requisicao.corpo)

    caminho = r"/api/projetos/(\w+)/prs/(\d+)/auditoria"

    @roteador.rota("GET", caminho)
    def previa(requisicao, identificador, numero):
        return auditoria.preparar(projeto_ou_404(identificador), int(numero)).previa()

    @roteador.rota("POST", caminho)
    def auditar(requisicao, identificador, numero):
        projeto = projeto_ou_404(identificador)
        plano = auditoria.preparar(projeto, int(numero))
        return execucoes.iniciar_auditoria(projeto, plano, requisicao.corpo)

    @roteador.rota("POST", r"/api/projetos/(\w+)/delegar")
    def delegar(requisicao, identificador):
        corpo = requisicao.corpo
        projeto = projeto_ou_404(identificador)
        alvo = corpo.get("alvo") or {}
        if corpo["tarefa"] == "pr-concluir":
            github.validar_merge(projeto, alvo)
            execucoes.validar_revisao(projeto, alvo)
            alvo = {**alvo, "repositorio": projeto["repositorio"]}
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

    @roteador.rota("POST", r"/api/projetos/(\w+)/diagnostico")
    def diagnosticar(requisicao, identificador):
        return ambiente.diagnosticar(projeto_ou_404(identificador))

    orcamento = r"/api/projetos/(\w+)/orcamento"

    @roteador.rota("GET", orcamento)
    def consultar_orcamento(requisicao, identificador):
        projeto_ou_404(identificador)
        return execucoes.diario.orcamento(identificador)

    @roteador.rota("POST", orcamento)
    def definir_orcamento(requisicao, identificador):
        projeto_ou_404(identificador)
        if "limite" not in requisicao.corpo:
            raise ValueError("Informe o limite diário.")
        return execucoes.diario.orcamento(identificador, definir=True, limite=requisicao.corpo["limite"])

    @roteador.rota("GET", "/api/uso")
    def uso(requisicao):
        return execucoes.uso(requisicao.parametro("projeto"))

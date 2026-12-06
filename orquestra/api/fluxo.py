from .. import execucoes, progresso, projetos, rotas
from .roteador import projeto_ou_404


def _titulo(acao, argumentos, simular):
    titulo = f"{acao} {' '.join(argumentos)}".strip()
    return titulo + (" (simulação)" if simular else "")


def registrar(roteador):
    @roteador.rota("GET", r"/api/projetos/(\w+)/fluxo")
    def fases(requisicao, identificador):
        return rotas.fases(projeto_ou_404(identificador))

    @roteador.rota("PUT", r"/api/projetos/(\w+)/fluxo")
    def definir_executores(requisicao, identificador):
        corpo = requisicao.corpo
        return rotas.definir_executores(projeto_ou_404(identificador), corpo["acao"], corpo["indice"],
                                        corpo["executores"])

    @roteador.rota("PUT", r"/api/projetos/(\w+)/fluxo/regras")
    def definir_regras(requisicao, identificador):
        corpo = requisicao.corpo
        return rotas.definir_regras(projeto_ou_404(identificador), corpo["acao"], corpo.get("depende"),
                                    corpo.get("criterios"), corpo.get("aprovacao"))

    @roteador.rota("POST", r"/api/projetos/(\w+)/fluxo/rodar")
    def rodar(requisicao, identificador):
        corpo = requisicao.corpo
        projeto = projeto_ou_404(identificador)
        acao = corpo["acao"]
        argumentos = corpo.get("argumentos", [])
        simular = bool(corpo.get("simular"))
        if not simular and not corpo.get("forcar"):
            alvo = corpo.get("alvo") or (argumentos[0] if argumentos else "")
            progresso.verificar_dependencias(identificador, rotas.fases(projeto)["fases"], acao, alvo)
        alvo = corpo.get("alvo") or (argumentos[0] if argumentos else "")
        if not simular and execucoes.em_andamento(identificador, acao, alvo):
            raise ValueError(f"{acao} já está em execução para {alvo or 'este projeto'}")
        comando, terminal = rotas.comando_acao(projeto, acao, argumentos, simular)
        titulo = _titulo(acao, argumentos, simular)
        if terminal:
            execucao = execucoes.iniciar_terminal(projeto, titulo, acao, rotas.limpar_argumentos(argumentos), comando)
            return {"terminal": True, "comando": " ".join(comando[1:]), "execucao": execucao}
        if rotas.usa_motor(projeto):
            execucao = execucoes.iniciar_rota(projeto, titulo, acao, rotas.limpar_argumentos(argumentos), simular)
        else:
            execucao = execucoes.iniciar_comando(projeto, titulo, comando, acao)
        return {"terminal": False, "execucao": execucao}

    @roteador.rota("GET", r"/api/projetos/(\w+)/progresso")
    def ver_progresso(requisicao, identificador):
        fases = rotas.fases(projeto_ou_404(identificador))["fases"]
        return progresso.situacao(identificador, fases, requisicao.parametro("alvo", ""))

    @roteador.rota("POST", r"/api/projetos/(\w+)/progresso")
    def alterar_progresso(requisicao, identificador):
        corpo = requisicao.corpo
        fases = rotas.fases(projeto_ou_404(identificador))["fases"]
        return progresso.alterar(identificador, fases, corpo.get("alvo"), corpo["acao"], corpo["operacao"],
                                 corpo.get("criterio"), corpo.get("valor"))

    @roteador.rota("POST", r"/api/projetos/(\w+)/importar")
    def importar(requisicao, identificador):
        destino = projeto_ou_404(identificador)
        resultado = rotas.importar(destino, projeto_ou_404(requisicao.corpo["origem"]))
        projetos.salvar({**destino, "rotas": resultado["rotas"]})
        return resultado

from .. import execucoes, orientacao, progresso, projetos, rotas
from .roteador import projeto_ou_404


def _titulo(acao, argumentos, simular):
    titulo = f"{acao} {' '.join(argumentos)}".strip()
    return titulo + (" (simulação)" if simular else "")


def _registrar_leitura(roteador):
    @roteador.rota("GET", r"/api/projetos/(\w+)/fluxo")
    def fases(requisicao, identificador):
        projeto = projeto_ou_404(identificador)
        dados = rotas.fases(projeto)
        if requisicao.parametro("resumo") in ("1", "true"):
            alvo = requisicao.parametro("alvo", "")
            dados["orientacao"] = orientacao.ler_orientacao(projeto, alvo)
        return dados

    @roteador.rota("GET", r"/api/projetos/(\w+)/orientacao")
    def ver_orientacao(requisicao, identificador):
        projeto = projeto_ou_404(identificador)
        return orientacao.ler_orientacao(projeto, requisicao.parametro("alvo", ""))


def _registrar_configuracao(roteador):
    @roteador.rota("PUT", r"/api/projetos/(\w+)/fluxo")
    def definir_executores(requisicao, identificador):
        corpo = requisicao.corpo
        return rotas.definir_executores(
            projeto_ou_404(identificador),
            corpo["acao"],
            corpo["indice"],
            corpo["executores"],
        )

    @roteador.rota("PUT", r"/api/projetos/(\w+)/fluxo/regras")
    def definir_regras(requisicao, identificador):
        corpo = requisicao.corpo
        return rotas.definir_regras(
            projeto_ou_404(identificador),
            corpo["acao"],
            corpo.get("depende"),
            corpo.get("criterios"),
            corpo.get("aprovacao"),
            corpo.get("seguinte"),
        )


def _disparar_acao(projeto, identificador, corpo):
    acao = corpo["acao"]
    argumentos = corpo.get("argumentos", [])
    simular = bool(corpo.get("simular"))
    if not simular and not corpo.get("forcar"):
        alvo = corpo.get("alvo") or (argumentos[0] if argumentos else "")
        fases = rotas.fases(projeto)["fases"]
        progresso.verificar_dependencias(identificador, fases, acao, alvo)
    limpos = rotas.limpar_argumentos(argumentos)
    if not simular and execucoes.em_andamento(
        identificador, acao, limpos[0] if limpos else ""
    ):
        raise ValueError(f"{acao} já está em execução para {limpos[0]}")
    comando, terminal = rotas.comando_acao(projeto, acao, argumentos, simular)
    titulo = _titulo(acao, argumentos, simular)
    if terminal:
        execucao = execucoes.iniciar_terminal(projeto, titulo, acao, limpos, comando)
        return {
            "terminal": True,
            "comando": execucao.pop("linha", ""),
            "execucao": execucao,
        }
    if rotas.usa_motor(projeto):
        execucao = execucoes.iniciar_rota(projeto, titulo, acao, limpos, simular)
    else:
        execucao = execucoes.iniciar_comando(projeto, titulo, comando, acao, simular)
    return {"terminal": False, "execucao": execucao}


def _registrar_execucao(roteador):
    @roteador.rota("POST", r"/api/projetos/(\w+)/fluxo/rodar")
    def rodar(requisicao, identificador):
        projeto = projeto_ou_404(identificador)
        return _disparar_acao(projeto, identificador, requisicao.corpo)

    @roteador.rota("POST", r"/api/projetos/(\w+)/importar")
    def importar(requisicao, identificador):
        destino = projeto_ou_404(identificador)
        resultado = rotas.importar(destino, projeto_ou_404(requisicao.corpo["origem"]))
        projetos.salvar({**destino, "rotas": resultado["rotas"]})
        return resultado


def _registrar_progresso(roteador):
    @roteador.rota("GET", r"/api/projetos/(\w+)/progresso")
    def ver_progresso(requisicao, identificador):
        fases = rotas.fases(projeto_ou_404(identificador))["fases"]
        return progresso.situacao(
            identificador, fases, requisicao.parametro("alvo", "")
        )

    @roteador.rota("POST", r"/api/projetos/(\w+)/progresso")
    def alterar_progresso(requisicao, identificador):
        corpo = requisicao.corpo
        fases = rotas.fases(projeto_ou_404(identificador))["fases"]
        return progresso.alterar(
            identificador,
            fases,
            corpo.get("alvo"),
            corpo["acao"],
            corpo["operacao"],
            corpo.get("criterio"),
            corpo.get("valor"),
        )


def registrar(roteador):
    _registrar_leitura(roteador)
    _registrar_configuracao(roteador)
    _registrar_execucao(roteador)
    _registrar_progresso(roteador)

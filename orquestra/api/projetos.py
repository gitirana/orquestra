from .. import agentes, cerebro, detector, progresso, projetos, resumos, seletor_pasta, tarefas


def registrar(roteador):
    @roteador.rota("GET", "/api/estado")
    def estado(requisicao):
        return {"projetos": projetos.listar(), "agentes": agentes.listar(), "tarefas": tarefas.TAREFAS}

    @roteador.rota("POST", "/api/projetos")
    def salvar(requisicao):
        return projetos.salvar(requisicao.corpo)

    @roteador.rota("DELETE", r"/api/projetos/(\w+)")
    def remover(requisicao, identificador):
        projetos.remover(identificador)
        cerebro.remover_tudo(identificador)
        progresso.remover_tudo(identificador)
        resumos.remover_tudo(identificador)
        return {"ok": True}

    @roteador.rota("GET", "/api/detectar")
    def detectar(requisicao):
        return detector.detectar(requisicao.parametro("caminho", ""))

    @roteador.rota("GET", "/api/escolher-pasta")
    def escolher_pasta(requisicao):
        return seletor_pasta.escolher(requisicao.parametro("inicial", ""))

    @roteador.rota("PUT", "/api/agentes")
    def salvar_agentes(requisicao):
        return agentes.salvar(requisicao.corpo)

    @roteador.rota("DELETE", "/api/agentes")
    def restaurar_agentes(requisicao):
        return agentes.restaurar()


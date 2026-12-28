from .. import agentes, cerebro, detector, notas, organizacao, planos, preparacao, progresso, projetos, resumos, seletor_pasta, tarefas


def registrar(roteador):
    @roteador.rota("GET", "/api/estado")
    def estado(requisicao):
        return {"projetos": [notas.com_secoes(p) for p in projetos.listar()],
                "rascunhos": [planos.enriquecer(r) for r in planos.listar()],
                "perfis": planos.listar_perfis(),
                "agentes": agentes.listar(), "tarefas": tarefas.TAREFAS, "modelo_notas": notas.modelo()}

    @roteador.rota("GET", "/api/planos/perfis")
    def listar_perfis(requisicao):
        return planos.listar_perfis()

    @roteador.rota("GET", "/api/planos")
    def listar_planos(requisicao):
        return [planos.enriquecer(r) for r in planos.listar()]

    @roteador.rota("POST", "/api/planos")
    def salvar_plano(requisicao):
        return planos.enriquecer(planos.salvar(requisicao.corpo))

    @roteador.rota("POST", "/api/planos/importar")
    def importar_plano(requisicao):
        corpo = requisicao.corpo if isinstance(requisicao.corpo, dict) else {}
        if corpo.get("modo") == "pasta":
            return planos.importar_pasta(corpo)
        return planos.enriquecer(planos.importar_texto(corpo))

    @roteador.rota("DELETE", r"/api/planos/(\w+)")
    def remover_plano(requisicao, identificador):
        planos.remover(identificador)
        return {"ok": True}

    @roteador.rota("POST", r"/api/planos/(\w+)/vincular")
    def vincular_plano(requisicao, identificador):
        return notas.com_secoes(planos.vincular(identificador, requisicao.corpo))

    @roteador.rota("POST", r"/api/planos/(\w+)/revisoes")
    def propor_revisao(requisicao, identificador):
        corpo = requisicao.corpo if isinstance(requisicao.corpo, dict) else {}
        return planos.enriquecer(planos.propor_revisao(identificador, corpo.get("nota", "")))

    @roteador.rota("POST", r"/api/planos/(\w+)/aprovar")
    def aprovar_revisao(requisicao, identificador):
        corpo = requisicao.corpo if isinstance(requisicao.corpo, dict) else {}
        return planos.enriquecer(planos.aprovar_revisao(identificador, corpo.get("numero")))

    @roteador.rota("GET", r"/api/planos/(\w+)/comparar")
    def comparar_revisao(requisicao, identificador):
        return planos.comparar_revisoes(identificador, requisicao.parametro("de", "ultima_aprovada"), requisicao.parametro("para", "atual"))

    @roteador.rota("GET", r"/api/planos/(\w+)/exportar")
    def exportar_plano(requisicao, identificador):
        return planos.exportar(identificador)

    @roteador.rota("GET", r"/api/planos/(\w+)/organizacao")
    def obter_organizacao(requisicao, identificador):
        return organizacao.obter(identificador)

    @roteador.rota("POST", r"/api/planos/(\w+)/organizacao/gerar")
    def gerar_organizacao(requisicao, identificador):
        corpo = requisicao.corpo if isinstance(requisicao.corpo, dict) else {}
        return organizacao.gerar(identificador, bool(corpo.get("forcar")))

    @roteador.rota("PUT", r"/api/planos/(\w+)/organizacao")
    def atualizar_organizacao(requisicao, identificador):
        return organizacao.atualizar(identificador, requisicao.corpo)

    @roteador.rota("POST", r"/api/planos/(\w+)/organizacao/simular")
    def simular_organizacao(requisicao, identificador):
        return organizacao.simular(identificador)

    @roteador.rota("POST", r"/api/planos/(\w+)/organizacao/sincronizar")
    def sincronizar_organizacao(requisicao, identificador):
        corpo = requisicao.corpo if isinstance(requisicao.corpo, dict) else {}
        return organizacao.sincronizar(identificador, bool(corpo.get("autorizado")), str(corpo.get("destino") or "local"))

    @roteador.rota("GET", r"/api/planos/(\w+)/preparacao")
    def obter_preparacao(requisicao, identificador):
        return preparacao.previa(identificador)

    @roteador.rota("PUT", r"/api/planos/(\w+)/preparacao")
    def configurar_preparacao(requisicao, identificador):
        return preparacao.configurar(identificador, requisicao.corpo)

    @roteador.rota("POST", r"/api/planos/(\w+)/preparacao/autorizar")
    def autorizar_preparacao(requisicao, identificador):
        corpo = requisicao.corpo if isinstance(requisicao.corpo, dict) else {}
        return preparacao.autorizar(identificador, corpo.get("escopo"), corpo.get("decisao"))

    @roteador.rota("POST", r"/api/planos/(\w+)/preparacao/local")
    def preparar_local(requisicao, identificador):
        corpo = requisicao.corpo if isinstance(requisicao.corpo, dict) else {}
        return preparacao.executar_local(identificador, corpo.get("request_id"), corpo.get("caminho"), bool(corpo.get("simular")))

    @roteador.rota("POST", r"/api/planos/(\w+)/preparacao/remoto")
    def preparar_remoto(requisicao, identificador):
        corpo = requisicao.corpo if isinstance(requisicao.corpo, dict) else {}
        return preparacao.preparar_remoto(identificador, corpo.get("request_id"), bool(corpo.get("simular_timeout")))

    @roteador.rota("POST", r"/api/planos/(\w+)/preparacao/reconciliar")
    def reconciliar_remoto(requisicao, identificador):
        return preparacao.reconciliar_remoto(identificador)

    @roteador.rota("POST", r"/api/planos/(\w+)/preparacao/vincular")
    def vincular_preparado(requisicao, identificador):
        return notas.com_secoes(preparacao.vincular_preparado(identificador))

    @roteador.rota("POST", "/api/projetos")
    def salvar(requisicao):
        return notas.com_secoes(projetos.salvar(requisicao.corpo))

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


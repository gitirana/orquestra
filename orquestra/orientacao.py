from datetime import datetime, timezone
import hashlib
import json

from . import progresso, rotas
from .execucoes import diario, listar as listar_execucoes

ESQUEMA = 1
PROCESSOS = ("desconhecido", "ativo", "encerrado", "erro")
ENTREGAS = ("ausente", "registrada", "verificada", "desatualizada")
DECISOES = ("dispensada", "pendente", "aprovada", "ajuste", "rejeitada")
SESSOES = ("atual", "trocar", "troca necessária")
PRIORIDADES = {
    "risco": 0,
    "decisao": 1,
    "falha": 2,
    "ativo": 3,
    "disponivel": 4,
    "encerrado": 5,
}
ROTULOS_SITUACAO = {
    "risco": "Conferir",
    "decisao": "Sua decisão",
    "falha": "Retomar",
    "ativo": "Em curso",
    "disponivel": "Disponível",
    "encerrado": "Entregue",
    "bloqueada": "Bloqueada",
}
VOZES_ROTULO = (
    ("opus", "Opus"),
    ("sonnet", "Sonnet"),
    ("haiku", "Haiku"),
    ("claude", "Claude"),
    ("codex", "Codex"),
    ("agy", "Antigravity"),
    ("antigravity", "Antigravity"),
    ("gemini", "Antigravity"),
)


def _normalizar_eixo(valor, permitidos, padrao):
    return valor if valor in permitidos else padrao


def _contar_recibos(recibos):
    if isinstance(recibos, list):
        return len(recibos)
    if type(recibos) is int and recibos >= 0:
        return recibos
    return None


def _delegacao_observada(delegacao_bruta):
    if delegacao_bruta == "relatada":
        return "Sem confirmação", "relatada"
    if delegacao_bruta == "confirmada":
        return "Confirmada", "observada"
    return "Desconhecida", "desconhecida"


def _observabilidade(entrada):
    hooks_cfg = entrada.get("hooks_configurados")
    hooks = hooks_cfg if type(hooks_cfg) is int and hooks_cfg >= 0 else None
    confirmadas = _contar_recibos(entrada.get("recibos"))
    delegacao, origem = _delegacao_observada(entrada.get("delegacao"))
    return {
        "hooks_configurados": hooks,
        "execucoes_confirmadas": confirmadas,
        "delegacao": delegacao,
        "origem_delegacao": origem,
    }


def _resultado_base(processo, entrega, decisao, sessao, observabilidade):
    troca = sessao in ("trocar", "troca necessária")
    aviso = "Nova sessão antes de executar" if troca else ""
    return {
        "eixos": {
            "processo": processo,
            "entrega": entrega,
            "decisao": decisao,
            "sessao": "troca necessária" if aviso else sessao,
        },
        "aviso": aviso,
        "observabilidade": observabilidade,
        "disparo": False,
        "concluir": False,
        "replicar": False,
        "trocar_executor": True,
        "proxima": None,
        "texto": "",
        "causa": "",
    }


def _resolver_risco(entrada, base):
    processo = base["eixos"]["processo"]
    if entrada.get("motivo") == "autenticacao":
        return {
            **base,
            "acao": "Verificar acesso",
            "trocar_executor": False,
            "prioridade": "risco",
        }
    if entrada.get("conflito"):
        return {
            **base,
            "acao": "Conferir registros",
            "causa": str(entrada["conflito"]),
            "prioridade": "risco",
        }
    vencida = entrada.get("ultima_leitura") == "vencida"
    if processo == "desconhecido" and (entrada.get("reserva_ativa") or vencida):
        return {**base, "acao": "Conferir sessão", "prioridade": "risco"}
    return None


def _resolver_versao_ou_terminal(entrada, base):
    eixos = base["eixos"]
    processo, entrega, decisao = eixos["processo"], eixos["entrega"], eixos["decisao"]
    v_apr, v_atu = entrada.get("versao_aprovada"), entrada.get("versao_atual")
    if decisao == "aprovada" and v_apr and v_atu and v_apr != v_atu:
        eixos["entrega"] = "desatualizada"
        return {
            **base,
            "acao": "Revisar nova versão",
            "replicar": False,
            "prioridade": "decisao",
        }
    entregue = entrega in ("registrada", "verificada")
    if processo == "ativo" and entregue and entrada.get("terminal_aberto"):
        return {
            **base,
            "acao": "Fechar terminal",
            "texto": "Entrega registrada · feche o terminal",
            "prioridade": "decisao",
        }
    return None


def _resolver_ativo_ou_ajuste(entrada, contexto, base):
    eixos = base["eixos"]
    processo, entrega, decisao = eixos["processo"], eixos["entrega"], eixos["decisao"]
    if processo == "ativo" and entrega == "ausente":
        executor = entrada.get("executor") or "Agente"
        tarefa = entrada.get("tarefa") or contexto.get("tarefa") or ""
        detalhe = (
            f"{executor} trabalha em {tarefa} · nenhuma ação necessária"
            if tarefa
            else "Nenhuma ação necessária"
        )
        return {
            **base,
            "acao": "Acompanhar",
            "texto": "Nenhuma ação necessária",
            "detalhe": detalhe,
            "prioridade": "ativo",
        }
    if decisao in ("ajuste", "rejeitada"):
        return {
            **base,
            "acao": "Abrir nova versão",
            "replicar": False,
            "prioridade": "decisao",
        }
    return None


def _resolver_revisao(entrada, contexto, base):
    eixos = base["eixos"]
    entregue = eixos["entrega"] in ("registrada", "verificada")
    if eixos["processo"] == "encerrado" and entregue and eixos["decisao"] == "pendente":
        objeto = entrada.get("objeto") or contexto.get("objeto") or "entrega"
        prox = entrada.get("proxima_tarefa") or contexto.get("proxima_tarefa")
        return {
            **base,
            "acao": f"Revisar {objeto}",
            "proxima": f"{prox} bloqueada" if prox else None,
            "prioridade": "decisao",
        }
    return None


def _resolver_falha(entrada, base):
    eixos = base["eixos"]
    evid_ausente = (
        eixos["processo"] == "encerrado"
        and eixos["entrega"] == "ausente"
        and entrada.get("evidencia_obrigatoria")
    )
    if eixos["processo"] == "erro" or evid_ausente:
        return {
            **base,
            "acao": "Retomar tarefa",
            "concluir": False,
            "disparo": True,
            "prioridade": "falha",
        }
    return None


def _resolver_conclusao(base):
    eixos = base["eixos"]
    entregue = eixos["entrega"] in ("registrada", "verificada")
    if (
        entregue
        and eixos["decisao"] in ("aprovada", "dispensada")
        and eixos["processo"] == "encerrado"
    ):
        return {
            **base,
            "acao": "Tudo em dia",
            "concluir": True,
            "prioridade": "encerrado",
        }
    return {
        **base,
        "acao": "Executar próxima etapa",
        "disparo": True,
        "prioridade": "disponivel",
    }


def resolver_estado(entrada, contexto=None):
    entrada = entrada if isinstance(entrada, dict) else {}
    contexto = contexto if isinstance(contexto, dict) else {}
    processo = _normalizar_eixo(entrada.get("processo"), PROCESSOS, "desconhecido")
    entrega = _normalizar_eixo(entrada.get("entrega"), ENTREGAS, "ausente")
    decisao = _normalizar_eixo(entrada.get("decisao"), DECISOES, "dispensada")
    sessao = _normalizar_eixo(entrada.get("sessao"), SESSOES, "atual")
    obs = _observabilidade(entrada)
    base = _resultado_base(processo, entrega, decisao, sessao, obs)
    return (
        _resolver_risco(entrada, base)
        or _resolver_versao_ou_terminal(entrada, base)
        or _resolver_ativo_ou_ajuste(entrada, contexto, base)
        or _resolver_revisao(entrada, contexto, base)
        or _resolver_falha(entrada, base)
        or _resolver_conclusao(base)
    )


def _eh_auxiliar(fase):
    nome = str(fase.get("nome") or "").strip().lower()
    if nome == "controle":
        return True
    etapas = fase.get("etapas") or []
    tem_ia = any(e.get("tipo") == "ia" for e in etapas)
    tem_regras = bool(
        fase.get("criterios")
        or fase.get("aprovacao")
        or fase.get("depende")
        or fase.get("encadeia")
    )
    return not tem_ia and not tem_regras


def _separar_titulo(fase):
    descricao = str(fase.get("descricao") or "").strip()
    if " · " in descricao:
        papel, titulo = descricao.split(" · ", 1)
        return papel.strip(), titulo.strip()
    return "", descricao or str(fase.get("nome") or "")


def _mapa_executores(fluxo):
    return {
        e["nome"]: e
        for e in fluxo.get("executores", [])
        if isinstance(e, dict) and e.get("nome")
    }


def _origem_executor(observado, escolhido):
    if observado:
        return "observada"
    if escolhido:
        return "planejada"
    return "desconhecida"


def _modelo_efetivo(ultima_ia):
    if isinstance(ultima_ia, dict) and ultima_ia.get("modelo"):
        return ultima_ia["modelo"]
    return None


def _executor_da_fase(fase, executores_por_nome, ultima_ia):
    etapas = fase.get("etapas", [])
    etapa_ia = next((e for e in etapas if e.get("tipo") == "ia"), None)
    planejados = etapa_ia.get("executores", []) if etapa_ia else []
    escolhido = planejados[0] if planejados else None
    observado = ultima_ia.get("executor") if isinstance(ultima_ia, dict) else None
    nome = observado or escolhido or ""
    info = executores_por_nome.get(nome) or executores_por_nome.get(escolhido or "", {})
    return {
        "nome": nome,
        "cli": info.get("cli"),
        "terminal": info.get("terminal"),
        "modelo_solicitado": info.get("modelo"),
        "modelo_efetivo": _modelo_efetivo(ultima_ia),
        "origem": _origem_executor(observado, escolhido),
        "planejados": planejados,
    }


def _execucoes_reais_por_acao(execucoes_lista):
    por_acao = {}
    for item in execucoes_lista:
        if not isinstance(item, dict) or item.get("simulada"):
            continue
        acao = item.get("acao")
        if acao:
            por_acao.setdefault(acao, []).append(item)
    for lista in por_acao.values():
        lista.sort(key=lambda e: e.get("inicio") or 0, reverse=True)
    return por_acao


def _processo_da_fase(ultima_execucao, ultima_evento):
    if ultima_execucao:
        mapa = {
            "rodando": "ativo",
            "na fila": "ativo",
            "sem confirmação": "desconhecido",
            "erro": "erro",
            "sem executor": "erro",
            "ok": "encerrado",
            "pendente": "encerrado",
            "cancelada": "encerrado",
        }
        return mapa.get(ultima_execucao.get("status"), "desconhecido")
    if ultima_evento:
        status = ultima_evento.get("status")
        if status == "ok":
            return "encerrado"
        if status in ("falhou", "erro"):
            return "erro"
    return "desconhecido"


def _entrega_adaptador(adaptador, nome):
    historico = adaptador.get("historico") if isinstance(adaptador, dict) else None
    if not isinstance(historico, list):
        return False
    return any(
        item.get("id") == nome and item.get("acao") == "fim"
        for item in historico
    )


def _entrega_da_fase(fase, prog, ultima_evento, adaptador):
    status = prog.get("status")
    if status == "aprovada":
        return "verificada"
    if status == "concluida":
        return "registrada"
    if ultima_evento and ultima_evento.get("status") == "ok":
        return "registrada"
    if _entrega_adaptador(adaptador, fase.get("nome")):
        return "registrada"
    return "ausente"


def _decisao_auditoria(ultima_execucao):
    auditoria = (ultima_execucao or {}).get("auditoria") or {}
    decisao = (auditoria.get("revisao") or {}).get("decisao")
    return {"aprovada": "aprovada", "corrigir": "ajuste", "bloqueada": "rejeitada"}.get(
        decisao
    )


def _decisao_adaptador(adaptador):
    decisao = (adaptador or {}).get("decisao")
    if not isinstance(decisao, dict):
        return None
    estado = decisao.get("estado") or decisao.get("decisao")
    return estado if estado in DECISOES else None


def _decisao_da_fase(fase, prog, ultima_execucao, adaptador):
    requer = fase.get("aprovacao") or prog.get("pode_aprovar")
    if not requer and prog.get("status") != "aprovada":
        return "dispensada"
    if prog.get("status") == "aprovada":
        return "aprovada"
    return (
        _decisao_auditoria(ultima_execucao)
        or _decisao_adaptador(adaptador)
        or "pendente"
    )


def _eixo_sessao(controle, adaptador):
    if isinstance(adaptador, dict) and adaptador.get("troca"):
        return "trocar"
    sessao_ctrl = str((controle or {}).get("sessao") or "").upper()
    if isinstance(controle, dict) and "TROCAR DE SESSÃO" in sessao_ctrl:
        return "trocar"
    return "atual"


def _motivo_bloqueio(pendentes, etapas_por_nome):
    if not pendentes:
        return ""
    nomes = []
    for dep in pendentes:
        etapa = etapas_por_nome.get(dep)
        if etapa and etapa.get("eixos", {}).get("decisao") == "pendente":
            nomes.append(f"decisão em {dep}")
        else:
            nomes.append(f"conclusão de {dep}")
    return "Aguarda " + " e ".join(nomes)


def _proxima_dependente(nome, fases):
    for f in fases:
        if nome in (f.get("depende") or []):
            return f.get("nome")
    return None


def _revisao_snapshot(dados):
    bruto = json.dumps(dados, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(bruto.encode("utf-8")).hexdigest()[:16]


def _terminal_aberto(ultima_execucao, adaptador, nome):
    rodando = (
        ultima_execucao
        and ultima_execucao.get("agente") == "terminal"
        and ultima_execucao.get("status") == "rodando"
    )
    no_adaptador = (
        isinstance(adaptador, dict)
        and adaptador.get("terminal_aberto")
        and adaptador.get("etapa") == nome
    )
    return bool(rodando or no_adaptador)


def _montar_entrada_estado(fase, contexto):
    ultima_execucao = contexto["ultima_execucao"]
    sem_conf = bool(
        ultima_execucao and ultima_execucao.get("status") == "sem confirmação"
    )
    adaptador = contexto["adaptador"] or {}
    return {
        "processo": contexto["processo"],
        "entrega": contexto["entrega"],
        "decisao": contexto["decisao"],
        "sessao": contexto["sessao"],
        "tarefa": fase["nome"],
        "executor": contexto["executor_info"]["nome"] or "Agente",
        "terminal_aberto": _terminal_aberto(ultima_execucao, adaptador, fase["nome"]),
        "evidencia_obrigatoria": bool(fase.get("criterios") or fase.get("aprovacao")),
        "reserva_ativa": sem_conf,
        "ultima_leitura": "vencida" if sem_conf else "atual",
        "objeto": adaptador.get("objeto") or (
            "encaixe" if fase.get("aprovacao") else "entrega"
        ),
        "proxima_tarefa": _proxima_dependente(fase["nome"], contexto["fases"]),
        "hooks_configurados": adaptador.get("hooks_configurados"),
        "recibos": adaptador.get("recibos"),
        "delegacao": adaptador.get("delegacao"),
    }


def _dados_fase(fase, contexto):
    nome = fase["nome"]
    prog = (contexto["situacao_progresso"] or {}).get(nome) or {
        "status": "pendente",
        "pendentes": [],
        "criterios": [],
    }
    ultima_evento = fase.get("ultima")
    execs = contexto["por_acao"].get(nome, [])
    ultima_execucao = execs[0] if execs else None
    processo = _processo_da_fase(ultima_execucao, ultima_evento)
    entrega = (
        "ausente"
        if processo == "erro" and prog.get("status") not in ("concluida", "aprovada")
        else _entrega_da_fase(fase, prog, ultima_evento, contexto["adaptador"])
    )
    return {
        "prog": prog,
        "ultima_evento": ultima_evento,
        "ultima_execucao": ultima_execucao,
        "processo": processo,
        "entrega": entrega,
        "decisao": _decisao_da_fase(
            fase, prog, ultima_execucao, contexto["adaptador"]
        ),
        "executor_info": _executor_da_fase(
            fase, contexto["executores_por_nome"], ultima_evento
        ),
    }


def _montar_item_fase(fase, contexto):
    dados = _dados_fase(fase, contexto)
    papel, titulo = _separar_titulo(fase)
    entrada = _montar_entrada_estado(fase, {**contexto, **dados})
    resolucao = resolver_estado(entrada)
    prog = dados["prog"]
    pendentes = list(prog.get("pendentes") or [])
    return {
        "nome": fase["nome"],
        "titulo": titulo,
        "papel": papel,
        "descricao": fase.get("descricao", ""),
        "auxiliar": _eh_auxiliar(fase),
        "terminal": bool(fase.get("terminal")),
        "argumentos": list(fase.get("argumentos") or []),
        "bloqueada": bool(pendentes) and prog.get("status") == "bloqueada",
        "bloqueada_por": pendentes,
        "motivo_bloqueio": "",
        "eixos": resolucao["eixos"],
        "prioridade": resolucao["prioridade"],
        "acao_sugerida": resolucao["acao"],
        "disparo": False if pendentes else resolucao["disparo"],
        "texto_situacao": ROTULOS_SITUACAO.get(resolucao["prioridade"], "Pendente"),
        "aviso_sessao": resolucao["aviso"],
        "executor": dados["executor_info"],
        "criterios": prog.get("criterios") or [],
        "progresso_status": prog.get("status", "pendente"),
        "pode_concluir": bool(prog.get("pode_concluir")),
        "pode_aprovar": bool(prog.get("pode_aprovar")),
        "ultima_execucao": dados["ultima_execucao"],
        "ultima_evento": dados["ultima_evento"],
    }


def _aplicar_bloqueios(etapas, etapas_por_nome):
    for item in etapas:
        if item["bloqueada_por"]:
            item["motivo_bloqueio"] = _motivo_bloqueio(
                item["bloqueada_por"], etapas_por_nome
            )
            if item["eixos"]["entrega"] == "ausente":
                item["texto_situacao"] = ROTULOS_SITUACAO["bloqueada"]


def _entrega_adaptador_info(adaptador):
    if isinstance(adaptador, dict) and (
        adaptador.get("entrega") or adaptador.get("versao")
    ):
        return {
            "id": adaptador.get("entrega", ""),
            "versao": adaptador.get("versao", ""),
            "proximo": adaptador.get("proximo", ""),
        }
    return None


def _origens_fluxo(fluxo, execucoes_lista, situacao_progresso, adaptador, controle):
    origem_proj = (
        "adaptador" if adaptador else ("informativo" if controle else "ausente")
    )
    return {
        "planejado": "rotas" if fluxo.get("existe") else "ausente",
        "motor": "executado" if execucoes_lista else "ausente",
        "progresso": "local" if situacao_progresso else "ausente",
        "projeto": origem_proj,
    }


def _coletar_etapas(fases, contexto):
    etapas, auxiliares, etapas_por_nome = [], [], {}
    for fase in fases:
        item = _montar_item_fase(fase, contexto)
        etapas_por_nome[item["nome"]] = item
        (auxiliares if item["auxiliar"] else etapas).append(item)
    _aplicar_bloqueios(etapas, etapas_por_nome)
    return etapas, auxiliares


def _montar_corpo_orientacao(projeto, fluxo, execucoes_lista, opcoes, dados):
    agora_dt = opcoes.get("agora") or datetime.now(timezone.utc)
    adaptador = opcoes.get("adaptador")
    controle = opcoes.get("controle")
    etapas = dados["etapas"]
    destaque = dados["destaque"]
    entregues = sum(
        1 for e in etapas if e["eixos"]["entrega"] in ("registrada", "verificada")
    )
    corpo = {
        "esquema": ESQUEMA,
        "lido_em": agora_dt.isoformat().replace("+00:00", "Z"),
        "origens": _origens_fluxo(
            fluxo, execucoes_lista, dados["situacao_progresso"], adaptador, controle
        ),
        "projeto": {
            "id": projeto.get("id", ""),
            "nome": projeto.get("nome", ""),
            "repositorio": projeto.get("repositorio", ""),
        },
        "alvo": opcoes.get("alvo", ""),
        "entrega": _entrega_adaptador_info(adaptador),
        "andamento": {"entregues": entregues, "total": len(etapas)},
        "destaque": destaque,
        "etapas": etapas,
        "auxiliares": dados["auxiliares"],
        "observabilidade": _observabilidade(adaptador or {}),
        "controle": controle if controle else None,
    }
    corpo["revisao"] = _revisao_snapshot(
        {
            "andamento": corpo["andamento"],
            "destaque": destaque,
            "etapas": [
                (e["nome"], e["eixos"], e["progresso_status"], e["bloqueada_por"])
                for e in etapas
            ],
        }
    )
    return corpo


def projetar_fluxo(
    projeto, fluxo, situacao_progresso=None, execucoes_lista=None, **opcoes
):
    controle = opcoes.get("controle")
    adaptador = opcoes.get("adaptador")
    fases = fluxo.get("fases") or []
    sessao = _eixo_sessao(controle, adaptador)
    contexto = {
        "fases": fases,
        "executores_por_nome": _mapa_executores(fluxo),
        "por_acao": _execucoes_reais_por_acao(execucoes_lista or []),
        "sessao": sessao,
        "situacao_progresso": situacao_progresso,
        "adaptador": adaptador,
    }
    etapas, auxiliares = _coletar_etapas(fases, contexto)
    destaque = _escolher_destaque(etapas, sessao, adaptador)
    return _montar_corpo_orientacao(
        projeto,
        fluxo,
        execucoes_lista,
        opcoes,
        {
            "etapas": etapas,
            "auxiliares": auxiliares,
            "destaque": destaque,
            "situacao_progresso": situacao_progresso,
        },
    )


def _rotulo_voz(executor):
    campos = (
        executor.get("modelo_efetivo"),
        executor.get("modelo_solicitado"),
        executor.get("cli"),
        executor.get("nome"),
    )
    texto = " ".join(str(v) for v in campos if v).lower()
    for chave, rotulo in VOZES_ROTULO:
        if chave in texto:
            return rotulo
    return "Agente"


def _destaque_vazio(aviso):
    return {
        "prioridade": "encerrado",
        "titulo": "Sem etapas configuradas",
        "acao": "Configurar fluxo",
        "texto": "Defina etapas no fluxo do projeto para acompanhar por aqui.",
        "etapa": None,
        "disparo": False,
        "aviso_sessao": aviso,
        "bloqueio_seguinte": "",
    }


def _texto_destaque(escolhida, adaptador):
    if escolhida["prioridade"] == "ativo":
        nome_ex = _rotulo_voz(escolhida["executor"])
        return f"{nome_ex} trabalha em {escolhida['nome']} · nenhuma ação necessária"
    if (
        escolhida["prioridade"] == "decisao"
        and escolhida["acao_sugerida"] == "Fechar terminal"
    ):
        return "Entrega registrada · feche o terminal"
    if adaptador and adaptador.get("proximo") and escolhida["prioridade"] == "decisao":
        return adaptador["proximo"]
    if escolhida["motivo_bloqueio"]:
        return escolhida["motivo_bloqueio"]
    return escolhida["descricao"] or escolhida["acao_sugerida"]


def _escolher_destaque(etapas, sessao, adaptador):
    troca = sessao in ("trocar", "troca necessária")
    aviso = "Nova sessão antes de executar" if troca else ""
    if not etapas:
        return _destaque_vazio(aviso)
    desbloqueadas = [e for e in etapas if not e["bloqueada"]]
    candidatas = desbloqueadas or etapas
    escolhida = min(candidatas, key=lambda e: PRIORIDADES.get(e["prioridade"], 9))
    dependente = next(
        (e for e in etapas if escolhida["nome"] in e["bloqueada_por"]), None
    )
    bloqueio_seg = (
        f"{dependente['nome']} bloqueada até resolver {escolhida['nome']}"
        if dependente
        else ""
    )
    return {
        "prioridade": escolhida["prioridade"],
        "titulo": escolhida["titulo"],
        "acao": escolhida["acao_sugerida"],
        "texto": _texto_destaque(escolhida, adaptador),
        "etapa": escolhida["nome"],
        "disparo": escolhida["disparo"],
        "aviso_sessao": aviso or escolhida["aviso_sessao"],
        "bloqueio_seguinte": bloqueio_seg,
        "eixos": escolhida["eixos"],
    }


def _combinar_execucoes(projeto_id):
    pendentes = {r["id"]: r for r in diario.pendentes(projeto_id)}
    lista = []
    vistos = set()
    for reg in listar_execucoes(projeto_id):
        vistos.add(reg["id"])
        lista.append(reg)
    for ident, pend in pendentes.items():
        if ident not in vistos:
            lista.append(pend)
    return lista


def ler_orientacao(projeto, alvo=""):
    fluxo = rotas.fases(projeto)
    rotas_brutas = rotas.ler(projeto)
    fases = fluxo.get("fases") or []
    situacao = progresso.situacao(projeto["id"], fases, alvo) if fases else {}
    execucoes_lista = _combinar_execucoes(projeto["id"])
    controle = fluxo.get("controle") if isinstance(fluxo, dict) else None
    adaptador = rotas.leitura_adaptador(projeto, rotas_brutas)
    return projetar_fluxo(
        projeto,
        fluxo,
        situacao,
        execucoes_lista,
        alvo=alvo,
        controle=controle,
        adaptador=adaptador,
    )

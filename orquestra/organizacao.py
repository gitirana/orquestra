import copy
import hashlib
import json
import threading
import time

from . import armazenamento, erros, planos

_trava = threading.Lock()


def _arquivo(plano_id):
    return armazenamento.arquivo_do_projeto("organizacao", plano_id)


def _obter_plano(plano_id):
    bruto = planos.obter(plano_id)
    if not bruto:
        raise erros.NaoEncontrado("Rascunho não encontrado")
    return planos.enriquecer(bruto)


def _requisitos_plano(plano):
    ficha = plano.get("ficha") or {}
    return [str(r).strip() for r in (ficha.get("escopo_v1") or []) if str(r).strip()]


def _estado_vazio(plano_id):
    return {
        "plano_id": plano_id,
        "marcos": [],
        "tarefas": [],
        "adiamentos": {},
        "sincronizacao": {},
        "atualizado": time.time(),
    }


def _carregar(plano_id):
    salvo = armazenamento.ler_json(_arquivo(plano_id), None)
    base = _estado_vazio(plano_id)
    if not isinstance(salvo, dict):
        return base
    if isinstance(salvo.get("marcos"), list):
        base["marcos"] = copy.deepcopy(salvo["marcos"])
    if isinstance(salvo.get("tarefas"), list):
        base["tarefas"] = copy.deepcopy(salvo["tarefas"])
    if isinstance(salvo.get("adiamentos"), dict):
        base["adiamentos"] = dict(salvo["adiamentos"])
    if isinstance(salvo.get("sincronizacao"), dict):
        base["sincronizacao"] = copy.deepcopy(salvo["sincronizacao"])
    base["atualizado"] = salvo.get("atualizado") or base["atualizado"]
    return base


def _gravar(plano_id, dados):
    dados["atualizado"] = time.time()
    armazenamento.gravar_json(_arquivo(plano_id), dados)
    return dados


def validar(dados, requisitos_v1):
    tarefas = dados.get("tarefas") or []
    adiamentos = dados.get("adiamentos") or {}
    por_id = {t["id"]: t for t in tarefas if isinstance(t, dict) and t.get("id")}
    deps_invalidas = []
    for t in tarefas:
        for dep in t.get("depende") or []:
            if dep not in por_id:
                deps_invalidas.append({"tarefa": t["id"], "depende": dep})

    estado_visita = {}
    ciclos = []

    def dfs(no, pilha):
        estado_visita[no] = 1
        pilha.append(no)
        for dep in (por_id.get(no, {}).get("depende") or []):
            if dep not in por_id:
                continue
            vis = estado_visita.get(dep, 0)
            if vis == 1:
                idx = pilha.index(dep)
                ciclos.append(pilha[idx:] + [dep])
            elif vis == 0:
                dfs(dep, pilha)
        pilha.pop()
        estado_visita[no] = 2

    for t in tarefas:
        tid = t.get("id")
        if tid and estado_visita.get(tid, 0) == 0:
            dfs(tid, [])

    ordem = []
    if not ciclos and not deps_invalidas:
        visitados = set()

        def visitar(no):
            if no in visitados:
                return
            visitados.add(no)
            for dep in (por_id.get(no, {}).get("depende") or []):
                visitar(dep)
            ordem.append(no)

        for t in tarefas:
            if t.get("id"):
                visitar(t["id"])

    cobertura = []
    descobertos = []
    for req in requisitos_v1:
        tarefas_req = [
            t["id"]
            for t in tarefas
            if req in (t.get("requisitos") or [])
            and str(t.get("teste") or "").strip()
            and str(t.get("evidencia") or "").strip()
        ]
        just = str(adiamentos.get(req) or "").strip()
        if tarefas_req:
            cobertura.append({"requisito": req, "status": "coberto", "tarefas": tarefas_req, "justificativa": ""})
        elif just:
            cobertura.append({"requisito": req, "status": "adiado", "tarefas": [], "justificativa": just})
        else:
            cobertura.append({"requisito": req, "status": "descoberto", "tarefas": [], "justificativa": ""})
            descobertos.append(req)

    sem_req = [t["id"] for t in tarefas if not (t.get("requisitos") or []) and t.get("responsavel") != "REVISOR"]
    sem_teste = [t["id"] for t in tarefas if not str(t.get("teste") or "").strip() or not str(t.get("evidencia") or "").strip()]
    return {
        "valido": not ciclos and not deps_invalidas and not descobertos and not sem_teste,
        "ciclos": ciclos,
        "deps_invalidas": deps_invalidas,
        "ordem_topologica": ordem,
        "cobertura": cobertura,
        "descobertos": descobertos,
        "tarefas_sem_requisito": sem_req,
        "tarefas_sem_teste": sem_teste,
    }


def _enriquecer(plano, dados):
    requisitos = _requisitos_plano(plano)
    val = validar(dados, requisitos)
    saida = copy.deepcopy(dados)
    saida["validacao"] = val
    saida["requisitos_v1"] = requisitos
    return saida


def obter(plano_id):
    plano = _obter_plano(plano_id)
    return _enriquecer(plano, _carregar(plano_id))


def gerar(plano_id, forcar=False):
    plano = _obter_plano(plano_id)
    with _trava:
        atual = _carregar(plano_id)
        if atual["tarefas"] and not forcar:
            return _enriquecer(plano, atual)
        requisitos = _requisitos_plano(plano)
        itens = requisitos or [plano.get("ficha", {}).get("objetivo") or plano["nome"]]
        revisao_cruzada = (plano.get("respostas") or {}).get("revisao") == "Sim, revisão cruzada"
        marcos = [
            {
                "id": "M1",
                "titulo": "Primeira fatia utilizável",
                "demonstracao": f"Executar e testar: {itens[0]}",
                "orcamento_chamadas": max(2, len(itens) * 2),
            }
        ]
        if revisao_cruzada or len(itens) > 2:
            marcos.append({
                "id": "M2",
                "titulo": "Verificação e entrega",
                "demonstracao": "Todos os critérios aprovados sem achados críticos",
                "orcamento_chamadas": 3,
            })
        tarefas = []
        anterior = None
        for idx, req in enumerate(itens, start=1):
            tid = f"T{idx}"
            marco_id = "M2" if (len(marcos) > 1 and idx > max(1, len(itens) // 2)) else "M1"
            tarefas.append({
                "id": tid,
                "marco_id": marco_id,
                "titulo": req[:120],
                "resultado": f"Entregar: {req}",
                "responsavel": "BUILDER",
                "requisitos": [req] if requisitos else [],
                "criterios": [f"{req} implementado", "Testes passando"],
                "arquivos_permitidos": [],
                "exclusoes": [],
                "depende": [anterior] if anterior else [],
                "riscos": "Regressão em módulo existente",
                "teste": f"Teste unitário cobrindo {req[:60]}",
                "evidencia": "Saída dos testes + diff revisado",
                "parada": "Falha de contrato ou decisão de escopo",
            })
            anterior = tid
        if revisao_cruzada and anterior:
            tarefas.append({
                "id": f"T{len(tarefas) + 1}",
                "marco_id": marcos[-1]["id"],
                "titulo": "Revisão independente da entrega",
                "resultado": "Auditoria cruzada sem achados críticos",
                "responsavel": "REVISOR",
                "requisitos": [],
                "criterios": ["Revisão independente aprovada"],
                "arquivos_permitidos": [],
                "exclusoes": [],
                "depende": [anterior],
                "riscos": "Achado bloqueante exige nova rodada",
                "teste": "Conferência completa de testes e diff",
                "evidencia": "Relatório de revisão sem pendências",
                "parada": "Decisão humana obrigatória",
            })
        novo = {
            "plano_id": plano_id,
            "marcos": marcos,
            "tarefas": tarefas,
            "adiamentos": dict(atual.get("adiamentos") or {}),
            "sincronizacao": dict(atual.get("sincronizacao") or {}),
        }
        _gravar(plano_id, novo)
    return _enriquecer(plano, novo)


def _aplicar_operacao(candidato, mudancas):
    op = mudancas.get("operacao")
    if op == "reordenar_tarefa":
        tid = mudancas.get("tarefa_id")
        direcao = mudancas.get("direcao")
        lista = candidato["tarefas"]
        idx = next((i for i, t in enumerate(lista) if t["id"] == tid), None)
        if idx is None:
            raise erros.NaoEncontrado("Tarefa não encontrada")
        novo_idx = idx - 1 if direcao == "subir" else idx + 1
        if 0 <= novo_idx < len(lista):
            lista[idx], lista[novo_idx] = lista[novo_idx], lista[idx]
    elif op == "editar_dependencias":
        tid = mudancas.get("tarefa_id")
        alvo = next((t for t in candidato["tarefas"] if t["id"] == tid), None)
        if not alvo:
            raise erros.NaoEncontrado("Tarefa não encontrada")
        deps = mudancas.get("depende")
        if isinstance(deps, str):
            deps = [d.strip() for d in deps.split(",") if d.strip()]
        alvo["depende"] = list(dict.fromkeys(str(d).strip() for d in (deps or []) if str(d).strip()))
    elif op == "adicionar_tarefa":
        bruta = mudancas.get("tarefa") or {}
        titulo = str(bruta.get("titulo") or "").strip()[:120]
        if not titulo:
            raise ValueError("Informe o título da tarefa")
        existentes = {t["id"] for t in candidato["tarefas"]}
        n = len(candidato["tarefas"]) + 1
        while f"T{n}" in existentes:
            n += 1
        marco_id = bruta.get("marco_id") or (candidato["marcos"][0]["id"] if candidato["marcos"] else "M1")
        if not candidato["marcos"]:
            candidato["marcos"].append({"id": "M1", "titulo": "Marco 1", "demonstracao": titulo, "orcamento_chamadas": 2})
        reqs = bruta.get("requisitos") or []
        if isinstance(reqs, str):
            reqs = [r.strip() for r in reqs.split(",") if r.strip()]
        candidato["tarefas"].append({
            "id": f"T{n}",
            "marco_id": marco_id,
            "titulo": titulo,
            "resultado": str(bruta.get("resultado") or f"Entregar: {titulo}").strip(),
            "responsavel": str(bruta.get("responsavel") or "BUILDER").strip() or "BUILDER",
            "requisitos": reqs,
            "criterios": [f"{titulo} validado"],
            "arquivos_permitidos": [],
            "exclusoes": [],
            "depende": list(bruta.get("depende") or []),
            "riscos": "",
            "teste": str(bruta.get("teste") or f"Teste de {titulo}").strip(),
            "evidencia": str(bruta.get("evidencia") or "Execução de testes").strip(),
            "parada": "Falha de verificação",
        })
    elif op == "remover_tarefa":
        tid = mudancas.get("tarefa_id")
        candidato["tarefas"] = [t for t in candidato["tarefas"] if t["id"] != tid]
        for t in candidato["tarefas"]:
            t["depende"] = [d for d in (t.get("depende") or []) if d != tid]
    elif op == "adicionar_marco":
        bruto = mudancas.get("marco") or {}
        titulo = str(bruto.get("titulo") or "").strip()[:120]
        if not titulo:
            raise ValueError("Informe o título do marco")
        existentes = {m["id"] for m in candidato["marcos"]}
        n = len(candidato["marcos"]) + 1
        while f"M{n}" in existentes:
            n += 1
        candidato["marcos"].append({
            "id": f"M{n}",
            "titulo": titulo,
            "demonstracao": str(bruto.get("demonstracao") or f"Demonstrar {titulo}").strip(),
            "orcamento_chamadas": int(bruto.get("orcamento_chamadas") or 2),
        })
    elif op == "adiar_requisito":
        req = str(mudancas.get("requisito") or "").strip()
        just = str(mudancas.get("justificativa") or "").strip()
        if not req:
            raise ValueError("Informe o requisito")
        if just:
            candidato["adiamentos"][req] = just[:300]
        else:
            candidato["adiamentos"].pop(req, None)


def atualizar(plano_id, mudancas):
    if not isinstance(mudancas, dict):
        raise ValueError("Dados inválidos para organizar o plano")
    plano = _obter_plano(plano_id)
    requisitos = _requisitos_plano(plano)
    with _trava:
        atual = _carregar(plano_id)
        candidato = copy.deepcopy(atual)
        if mudancas.get("operacao"):
            _aplicar_operacao(candidato, mudancas)
        else:
            if "marcos" in mudancas and isinstance(mudancas["marcos"], list):
                candidato["marcos"] = copy.deepcopy(mudancas["marcos"])
            if "tarefas" in mudancas and isinstance(mudancas["tarefas"], list):
                candidato["tarefas"] = copy.deepcopy(mudancas["tarefas"])
            if "adiamentos" in mudancas and isinstance(mudancas["adiamentos"], dict):
                candidato["adiamentos"] = dict(mudancas["adiamentos"])
        val = validar(candidato, requisitos)
        if val["ciclos"]:
            caminho = " -> ".join(val["ciclos"][0])
            raise erros.Conflito(f"Dependência circular detectada: {caminho}. Última configuração válida preservada.")
        if val["deps_invalidas"]:
            inv = val["deps_invalidas"][0]
            raise ValueError(f"Dependência desconhecida em {inv['tarefa']}: {inv['depende']}")
        _gravar(plano_id, candidato)
    return _enriquecer(plano, candidato)


def simular(plano_id):
    enr = obter(plano_id)
    val = enr["validacao"]
    return {
        "chamadas_ia": 0,
        "pronto": val["valido"] and bool(enr["tarefas"]),
        "ordem_topologica": val["ordem_topologica"],
        "marcos": enr["marcos"],
        "cobertura": val["cobertura"],
        "ciclos": val["ciclos"],
        "descobertos": val["descobertos"],
    }


def _hash_tarefa(tarefa):
    bruto = json.dumps({
        "titulo": tarefa.get("titulo", ""),
        "resultado": tarefa.get("resultado", ""),
        "criterios": tarefa.get("criterios", []),
        "teste": tarefa.get("teste", ""),
        "depende": tarefa.get("depende", []),
    }, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(bruto.encode("utf-8")).hexdigest()[:12]


def sincronizar(plano_id, autorizado=False, destino="local", provedor=None):
    if not autorizado:
        raise erros.Conflito("Autorize a sincronização de issues antes de continuar")
    plano = _obter_plano(plano_id)
    requisitos = _requisitos_plano(plano)
    with _trava:
        atual = _carregar(plano_id)
        if not atual["tarefas"]:
            raise ValueError("Gere ou adicione tarefas antes de sincronizar")
        val = validar(atual, requisitos)
        if val["ciclos"]:
            raise erros.Conflito("Corrija a dependência circular antes de sincronizar")
        if val["descobertos"]:
            raise erros.Conflito("Todos os requisitos da v1 precisam de tarefa ou justificativa antes de sincronizar")
        sinc = copy.deepcopy(atual.get("sincronizacao") or {})
        proximo_num = max([int(v.get("numero") or 0) for v in sinc.values()] or [0]) + 1
        criadas = 0
        atualizadas = 0
        existentes = 0
        itens = []
        agora = time.time()
        for t in atual["tarefas"]:
            tid = t["id"]
            h = _hash_tarefa(t)
            reg = sinc.get(tid)
            if reg:
                if reg.get("hash") == h:
                    existentes += 1
                    itens.append({"tarefa_id": tid, "numero": reg["numero"], "status": "existente"})
                else:
                    if provedor is not None:
                        provedor.atualizar_issue(reg["numero"], t)
                    reg["hash"] = h
                    reg["sincronizado_em"] = agora
                    atualizadas += 1
                    itens.append({"tarefa_id": tid, "numero": reg["numero"], "status": "atualizada"})
            else:
                if provedor is not None:
                    num = int(provedor.criar_issue(t))
                else:
                    num = proximo_num
                    proximo_num += 1
                sinc[tid] = {"numero": num, "destino": destino, "hash": h, "sincronizado_em": agora}
                criadas += 1
                itens.append({"tarefa_id": tid, "numero": num, "status": "criada"})
        atual["sincronizacao"] = sinc
        _gravar(plano_id, atual)
    return {
        "criadas": criadas,
        "atualizadas": atualizadas,
        "existentes": existentes,
        "duplicatas": 0,
        "destino": destino,
        "itens": itens,
        "organizacao": _enriquecer(plano, atual),
    }

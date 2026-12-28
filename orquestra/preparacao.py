import copy
import json
import os
import re
import threading
import time
import uuid
from pathlib import Path

from . import armazenamento, erros, planos

MODOS = ("local", "github", "vincular")
VISIBILIDADES = ("privado", "publico")
ESCOPOS_AUTORIZACAO = ("escrita_local", "criar_remoto", "enviar_arquivos")
DECISOES_AUTORIZACAO = ("pendente", "concedida", "negada")

POLITICA_PADRAO = {
    "leitura_simulacao": "automatica",
    "escrita_local": "exige_autorizacao",
    "criar_remoto": "exige_autorizacao",
    "enviar_arquivos": "exige_autorizacao",
    "integrar_pr": "exige_autorizacao",
    "publicar": "exige_autorizacao",
    "merge_automatico": False,
}

AUTORIZACOES_PADRAO = {
    "escrita_local": "pendente",
    "criar_remoto": "pendente",
    "enviar_arquivos": "pendente",
}

_trava = threading.Lock()


def _slug(texto):
    limpo = re.sub(r"[^a-z0-9]+", "-", str(texto or "").lower()).strip("-")
    return limpo or "novo-projeto"


def _arquivo_estado(plano_id):
    return armazenamento.arquivo_do_projeto("preparacoes", plano_id)


def _estado_inicial(plano):
    return {
        "plano_id": plano["id"],
        "modo": "local",
        "caminho": "",
        "conta": "",
        "repositorio": _slug(plano.get("nome")),
        "visibilidade": "privado",
        "branch": "main",
        "autorizacoes": dict(AUTORIZACOES_PADRAO),
        "remoto": {"status": "nao_criado", "dono": "", "repositorio": "", "id_remoto": "", "reconciliado": False},
        "operacoes": [],
        "atualizado": time.time(),
    }


def _carregar_estado(plano):
    salvo = armazenamento.ler_json(_arquivo_estado(plano["id"]), None)
    base = _estado_inicial(plano)
    if not isinstance(salvo, dict):
        return base
    for chave in ("modo", "caminho", "conta", "repositorio", "visibilidade", "branch"):
        if isinstance(salvo.get(chave), str):
            base[chave] = salvo[chave]
    if base["modo"] not in MODOS:
        base["modo"] = "local"
    if base["visibilidade"] not in VISIBILIDADES:
        base["visibilidade"] = "privado"
    aut = salvo.get("autorizacoes")
    if isinstance(aut, dict):
        for escopo in ESCOPOS_AUTORIZACAO:
            if aut.get(escopo) in DECISOES_AUTORIZACAO:
                base["autorizacoes"][escopo] = aut[escopo]
    if isinstance(salvo.get("remoto"), dict):
        base["remoto"] = {**base["remoto"], **salvo["remoto"]}
    if isinstance(salvo.get("operacoes"), list):
        base["operacoes"] = list(salvo["operacoes"])
    return base


def _gravar_estado(plano_id, estado):
    estado["atualizado"] = time.time()
    armazenamento.gravar_json(_arquivo_estado(plano_id), estado)
    return estado


def _rotas_iniciais(plano):
    revisao = (plano.get("respostas") or {}).get("revisao") == "Sim, revisão cruzada"
    acoes = {
        "planejar": {
            "descricao": "Fechar escopo e critérios da entrega",
            "criterios": ["Escopo v1 conferido"],
            "aprovacao": False,
            "seguinte": ["executar"],
            "etapas": [{"tipo": "ia", "prompt": {"texto": "Planejar entrega"}, "executores": ["claude"]}],
        },
        "executar": {
            "descricao": "Implementar a fatia definida no plano",
            "depende": ["planejar"],
            "criterios": ["Testes locais passando"],
            "aprovacao": not revisao,
            "seguinte": ["revisar"] if revisao else [],
            "etapas": [{"tipo": "ia", "prompt": {"texto": "Executar fatia"}, "executores": ["claude"]}],
        },
    }
    if revisao:
        acoes["revisar"] = {
            "descricao": "Revisão cruzada antes de concluir",
            "depende": ["executar"],
            "criterios": ["Sem achados críticos"],
            "aprovacao": True,
            "etapas": [{"tipo": "ia", "prompt": {"texto": "Revisar entrega"}, "executores": ["codex"]}],
        }
    return json.dumps({"acoes": acoes}, indent=2, ensure_ascii=False) + "\n"


def _arquivos_propostos(plano):
    ficha = plano.get("ficha") or {}
    perfil = plano.get("perfil_detalhe") or {}
    objetivo = ficha.get("objetivo") or plano.get("descricao") or plano.get("nome") or "Definir objetivo."
    escopo = ficha.get("escopo_v1") or []
    escopo_md = "\n".join(f"- {item}" for item in escopo) if escopo else "- Definir primeira fatia"
    arquivos = [
        ("README.md", f"# {plano['nome']}\n\n{objetivo}\n"),
        ("docs/produto.md", f"# Produto · {plano['nome']}\n\n## Objetivo\n{objetivo}\n\n## Escopo v1\n{escopo_md}\n"),
        ("docs/arquitetura.md", f"# Arquitetura · {plano['nome']}\n\nPerfil: {perfil.get('nome', 'Interface')} ({perfil.get('versao', 'v1')})\n"),
        ("AGENTS.md", f"# AGENTS.md\n\nRegras locais de {plano['nome']}.\n"),
        (".gitignore", "__pycache__/\n*.pyc\n.env\n"),
        ("scripts/ia/rotas.json", _rotas_iniciais(plano)),
    ]
    if (plano.get("perfil") or {}).get("id") == "servico":
        arquivos.append((".env.example", "PORT=8000\nDATABASE_URL=sqlite:///dados.db\n"))
    return arquivos


def _classificar_arquivos(propostos, caminho):
    pasta_limpa = (caminho or "").strip()
    pasta_existe = bool(pasta_limpa and os.path.isdir(os.path.abspath(os.path.expanduser(pasta_limpa))))
    raiz = Path(os.path.abspath(os.path.expanduser(pasta_limpa))).resolve() if pasta_existe else None
    itens = []
    for rel, conteudo in propostos:
        if not pasta_existe:
            itens.append({"caminho": rel, "acao": "criar", "motivo": "Será criado na pasta preparada", "conteudo": conteudo})
            continue
        alvo = raiz / rel
        if alvo.exists() or alvo.is_symlink():
            try:
                real = alvo.resolve(strict=True)
            except OSError:
                itens.append({"caminho": rel, "acao": "bloqueado", "motivo": "Symlink inacessível", "conteudo": conteudo})
                continue
            if not real.is_relative_to(raiz):
                itens.append({"caminho": rel, "acao": "bloqueado", "motivo": "Symlink aponta para fora da raiz", "conteudo": conteudo})
                continue
            itens.append({"caminho": rel, "acao": "preservar", "motivo": "Arquivo existente preservado", "conteudo": conteudo})
            continue
        itens.append({"caminho": rel, "acao": "criar", "motivo": "Novo arquivo", "conteudo": conteudo})
    return pasta_existe, itens


def _montar_previa(plano, estado):
    propostos = _arquivos_propostos(plano)
    pasta_existe, arquivos = _classificar_arquivos(propostos, estado["caminho"])
    criados_antes = {c for op in estado["operacoes"] if op.get("tipo") == "local" for c in op.get("criados", [])}
    for a in arquivos:
        if a["acao"] == "preservar" and a["caminho"] in criados_antes:
            a["acao"] = "criado"
            a["motivo"] = "Criado pela preparação"
    criar = sum(1 for a in arquivos if a["acao"] == "criar")
    preservar = sum(1 for a in arquivos if a["acao"] == "preservar")
    criados = sum(1 for a in arquivos if a["acao"] == "criado")
    bloqueados = sum(1 for a in arquivos if a["acao"] == "bloqueado")
    pedir_remoto = estado["autorizacoes"]["criar_remoto"] != "negada"
    return {
        "plano_id": plano["id"],
        "nome": plano["nome"],
        "modo": estado["modo"],
        "caminho": estado["caminho"],
        "pasta_existe": pasta_existe,
        "conta": estado["conta"],
        "repositorio": estado["repositorio"],
        "visibilidade": estado["visibilidade"],
        "branch": estado["branch"],
        "politica": copy.deepcopy(POLITICA_PADRAO),
        "autorizacoes": copy.deepcopy(estado["autorizacoes"]),
        "pedir_remoto": pedir_remoto,
        "arquivos": [{"caminho": a["caminho"], "acao": a["acao"], "motivo": a["motivo"]} for a in arquivos],
        "resumo": {
            "criar": criar,
            "preservar": preservar,
            "criados": criados,
            "bloqueados": bloqueados,
            "custos": "0 chamadas de IA (preparação determinística)",
            "efeitos_remotos": "Nenhum" if estado["modo"] == "local" else f"GitHub ({estado['visibilidade']})",
        },
        "remoto": copy.deepcopy(estado["remoto"]),
        "operacoes": copy.deepcopy(estado["operacoes"]),
    }


def _obter_plano_ou_erro(plano_id):
    bruto = planos.obter(plano_id)
    if not bruto:
        raise erros.NaoEncontrado("Rascunho não encontrado")
    return planos.enriquecer(bruto)


def previa(plano_id):
    plano = _obter_plano_ou_erro(plano_id)
    estado = _carregar_estado(plano)
    return _montar_previa(plano, estado)


def configurar(plano_id, dados):
    if not isinstance(dados, dict):
        raise ValueError("Configuração inválida para preparação")
    plano = _obter_plano_ou_erro(plano_id)
    with _trava:
        estado = _carregar_estado(plano)
        if "caminho" in dados and isinstance(dados["caminho"], str):
            estado["caminho"] = dados["caminho"].strip()[:500]
        if "conta" in dados and isinstance(dados["conta"], str):
            estado["conta"] = dados["conta"].strip()[:120]
        if "repositorio" in dados and isinstance(dados["repositorio"], str):
            estado["repositorio"] = dados["repositorio"].strip()[:120] or _slug(plano["nome"])
        if dados.get("visibilidade") in VISIBILIDADES:
            estado["visibilidade"] = dados["visibilidade"]
        if "branch" in dados and isinstance(dados["branch"], str):
            estado["branch"] = dados["branch"].strip()[:80] or "main"
        if dados.get("modo") in MODOS:
            if dados["modo"] == "github" and estado["autorizacoes"]["criar_remoto"] == "negada":
                estado["modo"] = "local"
            else:
                estado["modo"] = dados["modo"]
        _gravar_estado(plano_id, estado)
    return _montar_previa(plano, estado)


def autorizar(plano_id, escopo, decisao):
    if escopo not in ESCOPOS_AUTORIZACAO:
        raise ValueError("Escopo de autorização inválido")
    if decisao not in DECISOES_AUTORIZACAO:
        raise ValueError("Decisão de autorização inválida")
    plano = _obter_plano_ou_erro(plano_id)
    with _trava:
        estado = _carregar_estado(plano)
        estado["autorizacoes"][escopo] = decisao
        if escopo == "criar_remoto" and decisao == "negada":
            estado["modo"] = "local"
        _gravar_estado(plano_id, estado)
    return _montar_previa(plano, estado)


def _pasta_protegida(raiz):
    if raiz == armazenamento.pasta().resolve():
        return True
    for item in armazenamento.ler_json("pastas_protegidas.json", []):
        protegida = Path(str(item)).expanduser().resolve()
        if raiz == protegida or protegida in raiz.parents:
            return True
    return False


def executar_local(plano_id, request_id=None, caminho=None, simular=False):
    plano = _obter_plano_ou_erro(plano_id)
    req_id = str(request_id or "").strip() or uuid.uuid4().hex[:12]
    with _trava:
        estado = _carregar_estado(plano)
        anterior = next((op for op in estado["operacoes"] if op.get("request_id") == req_id), None)
        if anterior:
            return {**anterior, "idempotente": True, "previa": _montar_previa(plano, estado)}
        if isinstance(caminho, str) and caminho.strip():
            estado["caminho"] = caminho.strip()[:500]
        pasta_alvo = (estado.get("caminho") or "").strip()
        if not pasta_alvo:
            raise ValueError("Informe a pasta local antes de preparar")
        if not simular and estado["autorizacoes"]["escrita_local"] != "concedida":
            raise erros.Conflito("Autorize a escrita local antes de gerar arquivos")
        propostos = _arquivos_propostos(plano)
        _, classificados = _classificar_arquivos(propostos, pasta_alvo)
        criados = []
        preservados = [a["caminho"] for a in classificados if a["acao"] == "preservar"]
        bloqueados = [a["caminho"] for a in classificados if a["acao"] == "bloqueado"]
        if simular:
            criados = [a["caminho"] for a in classificados if a["acao"] == "criar"]
            op = {
                "request_id": req_id,
                "tipo": "local_simulada",
                "status": "simulada",
                "criados": criados,
                "preservados": preservados,
                "bloqueados": bloqueados,
                "quando": time.time(),
            }
            estado["operacoes"].append(op)
            _gravar_estado(plano_id, estado)
            return {**op, "idempotente": False, "previa": _montar_previa(plano, estado)}

        raiz = Path(os.path.abspath(os.path.expanduser(pasta_alvo)))
        raiz.mkdir(parents=True, exist_ok=True)
        raiz_resolvida = raiz.resolve()
        if _pasta_protegida(raiz_resolvida):
            raise erros.Conflito("Pasta protegida não pode ser modificada pela preparação")
        for item in classificados:
            if item["acao"] != "criar":
                continue
            destino = raiz_resolvida / item["caminho"]
            destino.parent.mkdir(parents=True, exist_ok=True)
            if destino.exists() or destino.is_symlink():
                preservados.append(item["caminho"])
                continue
            with open(destino, "x", encoding="utf-8") as arq:
                arq.write(item["conteudo"])
            criados.append(item["caminho"])
        op = {
            "request_id": req_id,
            "tipo": "local",
            "status": "concluida",
            "criados": criados,
            "preservados": preservados,
            "bloqueados": bloqueados,
            "quando": time.time(),
        }
        estado["operacoes"].append(op)
        _gravar_estado(plano_id, estado)
        return {**op, "idempotente": False, "previa": _montar_previa(plano, estado)}


def preparar_remoto(plano_id, request_id=None, simular_timeout=False, provedor=None):
    plano = _obter_plano_ou_erro(plano_id)
    req_id = str(request_id or "").strip() or uuid.uuid4().hex[:12]
    with _trava:
        estado = _carregar_estado(plano)
        anterior = next((op for op in estado["operacoes"] if op.get("request_id") == req_id), None)
        if anterior:
            return {**anterior, "idempotente": True, "previa": _montar_previa(plano, estado)}
        if estado["autorizacoes"]["criar_remoto"] != "concedida":
            raise erros.Conflito("Autorize a criação remota antes de prosseguir")
        remoto_atual = estado["remoto"]
        if remoto_atual.get("status") == "criado":
            return {"request_id": req_id, "tipo": "remoto", "status": "criado", "idempotente": True, "previa": _montar_previa(plano, estado)}
        if remoto_atual.get("status") == "pendente_reconciliacao":
            raise erros.Conflito("Criação remota pendente de reconciliação; reconcilie antes de repetir")
        dono = estado.get("conta") or "local"
        repo = estado.get("repositorio") or _slug(plano["nome"])
        vis = estado.get("visibilidade") or "privado"
        if simular_timeout:
            estado["remoto"] = {
                "status": "pendente_reconciliacao",
                "dono": dono,
                "repositorio": repo,
                "id_remoto": f"sim-{uuid.uuid4().hex[:8]}",
                "visibilidade": vis,
                "reconciliado": False,
                "motivo": "Timeout após solicitação remota",
            }
            op = {"request_id": req_id, "tipo": "remoto", "status": "pendente_reconciliacao", "quando": time.time()}
            estado["operacoes"].append(op)
            _gravar_estado(plano_id, estado)
            return {**op, "idempotente": False, "previa": _montar_previa(plano, estado)}
        if provedor is not None:
            try:
                resp = provedor.criar(conta=dono, repositorio=repo, visibilidade=vis)
            except (TimeoutError, OSError):
                estado["remoto"] = {
                    "status": "pendente_reconciliacao",
                    "dono": dono,
                    "repositorio": repo,
                    "id_remoto": "",
                    "visibilidade": vis,
                    "reconciliado": False,
                    "motivo": "Queda de rede durante criação remota",
                }
                op = {"request_id": req_id, "tipo": "remoto", "status": "pendente_reconciliacao", "quando": time.time()}
                estado["operacoes"].append(op)
                _gravar_estado(plano_id, estado)
                return {**op, "idempotente": False, "previa": _montar_previa(plano, estado)}
            estado["remoto"] = {
                "status": "criado",
                "dono": resp.get("dono") or dono,
                "repositorio": resp.get("repositorio") or repo,
                "id_remoto": str(resp.get("id_remoto") or ""),
                "visibilidade": vis,
                "reconciliado": False,
            }
        else:
            estado["remoto"] = {
                "status": "criado",
                "dono": dono,
                "repositorio": repo,
                "id_remoto": f"ensaio-{uuid.uuid4().hex[:8]}",
                "visibilidade": vis,
                "reconciliado": False,
            }
        op = {"request_id": req_id, "tipo": "remoto", "status": "criado", "quando": time.time()}
        estado["operacoes"].append(op)
        _gravar_estado(plano_id, estado)
        return {**op, "idempotente": False, "previa": _montar_previa(plano, estado)}


def reconciliar_remoto(plano_id, provedor=None):
    plano = _obter_plano_ou_erro(plano_id)
    with _trava:
        estado = _carregar_estado(plano)
        remoto = estado["remoto"]
        if remoto.get("status") == "criado":
            return _montar_previa(plano, estado)
        if remoto.get("status") != "pendente_reconciliacao":
            raise ValueError("Nenhuma criação remota pendente de reconciliação")
        dono_esperado = estado.get("conta") or remoto.get("dono") or "local"
        repo = remoto.get("repositorio") or estado.get("repositorio") or _slug(plano["nome"])
        if provedor is not None:
            encontrado = provedor.consultar(conta=dono_esperado, repositorio=repo)
        else:
            encontrado = {"dono": remoto.get("dono") or dono_esperado, "repositorio": repo, "id_remoto": remoto.get("id_remoto") or f"rec-{uuid.uuid4().hex[:8]}"}
        if estado.get("conta") and encontrado.get("dono") != estado["conta"]:
            raise erros.Conflito("Proprietário remoto encontrado diverge da conta configurada")
        estado["remoto"] = {
            **remoto,
            "status": "criado",
            "dono": encontrado.get("dono") or dono_esperado,
            "repositorio": encontrado.get("repositorio") or repo,
            "id_remoto": str(encontrado.get("id_remoto") or ""),
            "reconciliado": True,
        }
        estado["operacoes"].append({"request_id": f"rec-{uuid.uuid4().hex[:8]}", "tipo": "reconciliacao", "status": "criado", "quando": time.time()})
        _gravar_estado(plano_id, estado)
    return _montar_previa(plano, estado)


def vincular_preparado(plano_id):
    plano = _obter_plano_ou_erro(plano_id)
    estado = _carregar_estado(plano)
    if estado["modo"] == "github" and estado["remoto"].get("status") == "pendente_reconciliacao":
        raise erros.Conflito("Reconcilie o repositório remoto antes de vincular o projeto")
    caminho = (estado.get("caminho") or "").strip()
    if not caminho:
        raise ValueError("Informe a pasta local antes de vincular")
    dados = {"caminho": caminho}
    if estado["modo"] in ("github", "vincular") and estado.get("conta") and estado.get("repositorio"):
        dados["repositorio"] = f"{estado['conta']}/{estado['repositorio']}"
    rotas_candidata = Path(os.path.abspath(os.path.expanduser(caminho))) / "scripts" / "ia" / "rotas.json"
    if rotas_candidata.is_file():
        dados["rotas"] = "scripts/ia/rotas.json"
    salvo = planos.vincular(plano_id, dados)
    armazenamento.remover_json(_arquivo_estado(plano_id))
    return salvo

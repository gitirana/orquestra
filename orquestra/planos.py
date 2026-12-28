import copy
import json
import os
import re
import subprocess
import threading
import time
import uuid
from pathlib import Path

from . import armazenamento, erros, projetos

ARQUIVO = "planos.json"
RECEITAS = ("mvp", "feature", "design", "livre")
DESTINOS = ("rascunho", "pasta", "github")
LIMITE_NOME = 120
LIMITE_TEXTO = 4000
LIMITE_LISTA = 40
LIMITE_LEITURA = 65536
ID_VALIDO = re.compile(r"^\w+$")

PERFIS = {
    "interface": {
        "id": "interface",
        "versao": "v1",
        "nome": "Interface / Produto Visual",
        "resumo": "Telas, protótipo visual, acessibilidade e prova de uso.",
        "permite_sem_deploy": False,
        "nucleo": ["README.md", "docs/produto.md", "docs/arquitetura.md", "regras e testes"],
        "extensoes": ["Referências visuais", "Protótipo ou Figma", "Acessibilidade WCAG 2.2", "Provas visuais"],
        "saidas": ["README.md", "docs/produto.md", "docs/arquitetura.md", "scripts/ia/rotas.json", "provas/"],
    },
    "servico": {
        "id": "servico",
        "versao": "v1",
        "nome": "Serviço / API",
        "resumo": "Contratos de API, persistência, migrações e testes de integração.",
        "permite_sem_deploy": False,
        "nucleo": ["README.md", "docs/produto.md", "docs/arquitetura.md", "regras e testes"],
        "extensoes": ["Contrato de API", "Persistência", "Migrações e rollback", "Testes de integração"],
        "saidas": ["README.md", "docs/produto.md", "docs/arquitetura.md", "scripts/ia/rotas.json", ".env.example"],
    },
    "biblioteca": {
        "id": "biblioteca",
        "versao": "v1",
        "nome": "Biblioteca / Pacote",
        "resumo": "Compatibilidade de versão, exemplo executável e distribuição.",
        "permite_sem_deploy": False,
        "nucleo": ["README.md", "docs/produto.md", "docs/arquitetura.md", "regras e testes"],
        "extensoes": ["Compatibilidade de versão", "Exemplo executável", "Canal de distribuição"],
        "saidas": ["README.md", "docs/produto.md", "docs/arquitetura.md", "examples/", "tests/"],
    },
    "pesquisa": {
        "id": "pesquisa",
        "versao": "v1",
        "nome": "Pesquisa / Ferramenta Local",
        "resumo": "Hipóteses verificáveis e artefatos locais sem deploy obrigatório.",
        "permite_sem_deploy": True,
        "nucleo": ["README.md", "docs/produto.md", "docs/arquitetura.md", "regras e testes"],
        "extensoes": ["Hipóteses verificáveis", "Artefatos reproduzíveis", "Entrega sem deploy obrigatório"],
        "saidas": ["README.md", "docs/produto.md", "docs/decisoes/", "scripts/ia/rotas.json"],
    },
}

CAMPOS_FICHA_TEXTO = ("objetivo", "publico", "problema", "evidencia_sucesso", "restricoes")
CAMPOS_FICHA_LISTA = ("escopo_v1", "exclusoes", "hipoteses", "pendencias")
ARQUIVOS_AUDITORIA = (
    "README.md",
    "docs/produto.md",
    "docs/arquitetura.md",
    "AGENTS.md",
    "CLAUDE.md",
    "GEMINI.md",
    "scripts/ia/rotas.json",
)
EXCLUIDOS_EXPORTACAO = ("notas_privadas", "historico_chat", "caminhos_locais", "credenciais")

_trava = threading.Lock()


def listar_perfis():
    return [copy.deepcopy(p) for p in PERFIS.values()]


def _normalizar_perfil(bruto, anterior=None):
    padrao_id = anterior.get("id") if isinstance(anterior, dict) and anterior.get("id") in PERFIS else "interface"
    if isinstance(bruto, str) and bruto in PERFIS:
        pid = bruto
    elif isinstance(bruto, dict) and bruto.get("id") in PERFIS:
        pid = bruto["id"]
    else:
        pid = padrao_id
    return {"id": pid, "versao": PERFIS[pid]["versao"]}


def _ficha_vazia():
    dados = {c: "" for c in CAMPOS_FICHA_TEXTO}
    for c in CAMPOS_FICHA_LISTA:
        dados[c] = []
    return dados


def _sanitizar_lista(itens):
    if isinstance(itens, str):
        itens = [linha for linha in itens.splitlines()]
    if not isinstance(itens, list):
        return []
    limpos = []
    for item in itens:
        texto = str(item or "").strip()[:300]
        if texto and texto not in limpos:
            limpos.append(texto)
        if len(limpos) >= LIMITE_LISTA:
            break
    return limpos


def _mesclar_ficha(atual, nova, descricao=""):
    resultado = _ficha_vazia()
    if isinstance(atual, dict):
        for c in CAMPOS_FICHA_TEXTO:
            resultado[c] = str(atual.get(c) or "").strip()[:LIMITE_TEXTO]
        for c in CAMPOS_FICHA_LISTA:
            resultado[c] = _sanitizar_lista(atual.get(c))
    if isinstance(nova, dict):
        for c in CAMPOS_FICHA_TEXTO:
            if c in nova and isinstance(nova[c], str):
                resultado[c] = nova[c].strip()[:LIMITE_TEXTO]
        for c in CAMPOS_FICHA_LISTA:
            if c in nova and nova[c] is not None:
                resultado[c] = _sanitizar_lista(nova[c])
    if descricao and not resultado["objetivo"]:
        resultado["objetivo"] = descricao[:LIMITE_TEXTO]
    return resultado


def _sanitizar_respostas(atuais, novas):
    resultado = dict(atuais or {})
    if isinstance(novas, dict):
        for chave, valor in novas.items():
            if isinstance(chave, str) and chave.strip() and isinstance(valor, str):
                resultado[chave.strip()[:80]] = valor.strip()[:LIMITE_TEXTO]
    return resultado


def _snapshot(plano):
    return {
        "perfil": copy.deepcopy(_normalizar_perfil(plano.get("perfil"))),
        "receita": plano.get("receita", "mvp"),
        "ficha": _mesclar_ficha(plano.get("ficha"), None),
        "respostas": dict(plano.get("respostas") or {}),
    }


def lacunas(plano):
    ficha = _mesclar_ficha(plano.get("ficha"), None)
    resp = plano.get("respostas") or {}
    perfil_info = _normalizar_perfil(plano.get("perfil"))
    pid = perfil_info["id"]
    perguntas = [
        {"chave": "objetivo", "destino": "ficha", "titulo": "Qual é o objetivo principal desta versão?", "valor": ficha["objetivo"], "opcoes": []},
        {"chave": "publico", "destino": "ficha", "titulo": "Quem vai usar ou operar o resultado?", "valor": ficha["publico"], "opcoes": ["Você mesmo (uso local)", "Desenvolvedores", "Time / Clientes"]},
        {"chave": "problema", "destino": "ficha", "titulo": "Qual problema concreto ela resolve?", "valor": ficha["problema"], "opcoes": []},
        {"chave": "evidencia_sucesso", "destino": "ficha", "titulo": "Qual evidência prova que deu certo?", "valor": ficha["evidencia_sucesso"], "opcoes": ["Testes + uso real", "Protótipo validado", "Checklist de entrega"]},
        {"chave": "restricoes", "destino": "ficha", "titulo": "Quais restrições de memória, stack ou escopo existem?", "valor": ficha["restricoes"], "opcoes": ["Zero dependências externas", "Pouca RAM local", "Sem mudanças em produção"]},
        {"chave": "ambiente", "destino": "respostas", "titulo": "Onde o projeto vai rodar?", "valor": resp.get("ambiente", ""), "opcoes": ["Local no navegador", "CLI no terminal", "API + Painel"]},
        {"chave": "revisao", "destino": "respostas", "titulo": "Portão de revisão antes de concluir?", "valor": resp.get("revisao", ""), "opcoes": ["Sim, revisão cruzada", "Só testes automáticos"]},
    ]
    if pid == "interface":
        perguntas.append({"chave": "criterio_perfil", "destino": "respostas", "titulo": "Como validar interface e acessibilidade?", "valor": resp.get("criterio_perfil", ""), "opcoes": ["Captura desktop + mobile", "Protótipo + contraste AA"]})
    elif pid == "servico":
        perguntas.append({"chave": "criterio_perfil", "destino": "respostas", "titulo": "Como proteger contratos e dados do serviço?", "valor": resp.get("criterio_perfil", ""), "opcoes": ["Testes de contrato + migração reversível", "Banco local isolado"]})
    elif pid == "biblioteca":
        perguntas.append({"chave": "criterio_perfil", "destino": "respostas", "titulo": "Qual garantia de compatibilidade e distribuição?", "valor": resp.get("criterio_perfil", ""), "opcoes": ["Exemplo mínimo + semver", "Uso interno sem publicação"]})
    else:
        perguntas.append({"chave": "criterio_perfil", "destino": "respostas", "titulo": "Qual artefato local encerra a pesquisa?", "valor": resp.get("criterio_perfil", ""), "opcoes": ["Relatório reproduzível sem deploy", "Protótipo descartável"]})

    abertas = [p for p in perguntas if not str(p["valor"] or "").strip()]
    total = len(perguntas)
    respondidas = total - len(abertas)
    return {
        "rodada": abertas[:3],
        "total_abertas": len(abertas),
        "respondidas": respondidas,
        "total": total,
    }


def enriquecer(plano):
    if not plano:
        return None
    item = copy.deepcopy(plano)
    item["perfil"] = _normalizar_perfil(item.get("perfil"))
    item["perfil_detalhe"] = copy.deepcopy(PERFIS[item["perfil"]["id"]])
    item["ficha"] = _mesclar_ficha(item.get("ficha"), None)
    item["revisoes"] = list(item.get("revisoes") or [])
    item["revisao_aprovada"] = item.get("revisao_aprovada")
    item["lacunas"] = lacunas(item)
    return item


def listar():
    itens = armazenamento.ler_json(ARQUIVO, [])
    return sorted(itens, key=lambda r: r.get("atualizado") or 0, reverse=True)


def obter(identificador):
    return next((r for r in listar() if r["id"] == identificador), None)


def salvar(dados):
    if not isinstance(dados, dict):
        raise ValueError("Dados inválidos para o rascunho")
    bruto_id = str(dados.get("id") or "").strip()
    if bruto_id and not ID_VALIDO.fullmatch(bruto_id):
        raise ValueError("Identificador inválido para o rascunho")
    agora = time.time()
    with _trava:
        lista = armazenamento.ler_json(ARQUIVO, [])
        identificador = bruto_id or uuid.uuid4().hex[:8]
        indice = next((i for i, r in enumerate(lista) if r["id"] == identificador), None)
        anterior = lista[indice] if indice is not None else {}
        nome = str(dados.get("nome") if "nome" in dados else anterior.get("nome") or "").strip()[:LIMITE_NOME]
        if not nome:
            raise ValueError("Informe um nome para o rascunho")
        receita_bruta = dados["receita"] if "receita" in dados else anterior.get("receita", "mvp")
        destino_bruto = dados["destino"] if "destino" in dados else anterior.get("destino", "rascunho")
        receita = receita_bruta if receita_bruta in RECEITAS else "mvp"
        destino = destino_bruto if destino_bruto in DESTINOS else "rascunho"
        descricao = (str(dados["descricao"]) if "descricao" in dados else str(anterior.get("descricao") or "")).strip()[:LIMITE_TEXTO]
        perfil = _normalizar_perfil(dados.get("perfil"), anterior.get("perfil"))
        ficha = _mesclar_ficha(anterior.get("ficha"), dados.get("ficha"), descricao)
        notas_privadas = (str(dados["notas_privadas"]) if "notas_privadas" in dados else str(anterior.get("notas_privadas") or "")).strip()[:LIMITE_TEXTO]
        novo = {
            "id": identificador,
            "nome": nome,
            "descricao": descricao,
            "receita": receita,
            "destino": destino,
            "perfil": perfil,
            "ficha": ficha,
            "notas_privadas": notas_privadas,
            "respostas": _sanitizar_respostas(anterior.get("respostas"), dados.get("respostas")),
            "revisoes": copy.deepcopy(anterior.get("revisoes") or []),
            "revisao_aprovada": anterior.get("revisao_aprovada"),
            "auditoria_importacao": copy.deepcopy(dados.get("auditoria_importacao") if "auditoria_importacao" in dados else anterior.get("auditoria_importacao")),
            "criado": anterior.get("criado") or agora,
            "atualizado": agora,
        }
        if indice is None:
            lista.append(novo)
        else:
            lista[indice] = novo
        armazenamento.gravar_json(ARQUIVO, lista)
    return novo


def remover(identificador):
    with _trava:
        lista = armazenamento.ler_json(ARQUIVO, [])
        armazenamento.gravar_json(ARQUIVO, [r for r in lista if r["id"] != identificador])


def propor_revisao(identificador, nota=""):
    agora = time.time()
    with _trava:
        lista = armazenamento.ler_json(ARQUIVO, [])
        indice = next((i for i, r in enumerate(lista) if r["id"] == identificador), None)
        if indice is None:
            raise erros.NaoEncontrado("Rascunho não encontrado")
        plano = lista[indice]
        revisoes = list(plano.get("revisoes") or [])
        numero = len(revisoes) + 1
        revisao = {
            "numero": numero,
            "nota": str(nota or "").strip()[:300],
            "estado": "proposta",
            "congelada": False,
            "autorizacao_publicacao": False,
            "criada_em": agora,
            "aprovada_em": None,
            **_snapshot(plano),
        }
        revisoes.append(revisao)
        plano["revisoes"] = revisoes
        plano["atualizado"] = agora
        armazenamento.gravar_json(ARQUIVO, lista)
        return copy.deepcopy(plano)


def aprovar_revisao(identificador, numero=None):
    agora = time.time()
    with _trava:
        lista = armazenamento.ler_json(ARQUIVO, [])
        indice = next((i for i, r in enumerate(lista) if r["id"] == identificador), None)
        if indice is None:
            raise erros.NaoEncontrado("Rascunho não encontrado")
        plano = lista[indice]
        revisoes = list(plano.get("revisoes") or [])
        if not revisoes:
            revisoes.append({
                "numero": 1,
                "nota": "Revisão inicial",
                "estado": "proposta",
                "congelada": False,
                "autorizacao_publicacao": False,
                "criada_em": agora,
                "aprovada_em": None,
                **_snapshot(plano),
            })
        alvo_num = int(numero) if numero is not None else revisoes[-1]["numero"]
        alvo = next((r for r in revisoes if r["numero"] == alvo_num), None)
        if alvo is None:
            raise erros.NaoEncontrado("Revisão não encontrada")
        if not alvo.get("congelada"):
            alvo["estado"] = "aprovada"
            alvo["congelada"] = True
            alvo["autorizacao_publicacao"] = False
            alvo["aprovada_em"] = agora
        plano["revisoes"] = revisoes
        plano["revisao_aprovada"] = alvo["numero"]
        plano["atualizado"] = agora
        armazenamento.gravar_json(ARQUIVO, lista)
        return copy.deepcopy(plano)


def _resolver_alvo_comparacao(plano, ref, fallback_ultima=False):
    revisoes = plano.get("revisoes") or []
    if not ref or ref == "atual":
        if fallback_ultima and revisoes:
            aprovada = plano.get("revisao_aprovada")
            alvo = next((r for r in revisoes if r["numero"] == aprovada), None) or revisoes[-1]
            return f"R{alvo['numero']}", _snapshot(alvo)
        return "atual", _snapshot(plano)
    if ref == "ultima_aprovada":
        aprovada = plano.get("revisao_aprovada")
        alvo = next((r for r in revisoes if r["numero"] == aprovada), None) or (revisoes[-1] if revisoes else None)
        if alvo:
            return f"R{alvo['numero']}", _snapshot(alvo)
        return "atual", _snapshot(plano)
    try:
        num = int(str(ref).lstrip("Rr"))
    except ValueError:
        raise ValueError("Referência de revisão inválida")
    alvo = next((r for r in revisoes if r["numero"] == num), None)
    if not alvo:
        raise erros.NaoEncontrado("Revisão não encontrada")
    return f"R{alvo['numero']}", _snapshot(alvo)


def comparar_revisoes(identificador, de="ultima_aprovada", para="atual"):
    plano = obter(identificador)
    if not plano:
        raise erros.NaoEncontrado("Rascunho não encontrado")
    rotulo_de, snap_de = _resolver_alvo_comparacao(plano, de, fallback_ultima=True)
    rotulo_para, snap_para = _resolver_alvo_comparacao(plano, para, fallback_ultima=False)
    diferencas = []
    pares = [
        ("perfil", "Perfil", f"{snap_de['perfil']['id']} {snap_de['perfil']['versao']}", f"{snap_para['perfil']['id']} {snap_para['perfil']['versao']}"),
        ("receita", "Receita", snap_de["receita"], snap_para["receita"]),
    ]
    rotulos_ficha = {
        "objetivo": "Objetivo",
        "publico": "Público",
        "problema": "Problema",
        "evidencia_sucesso": "Evidência de sucesso",
        "restricoes": "Restrições",
        "escopo_v1": "Escopo v1",
        "exclusoes": "Exclusões",
        "hipoteses": "Hipóteses",
        "pendencias": "Pendências",
    }
    for chave, rotulo in rotulos_ficha.items():
        pares.append((f"ficha.{chave}", rotulo, snap_de["ficha"].get(chave), snap_para["ficha"].get(chave)))
    todas_resp = sorted(set(snap_de["respostas"]) | set(snap_para["respostas"]))
    for chave in todas_resp:
        pares.append((f"respostas.{chave}", f"Resposta · {chave}", snap_de["respostas"].get(chave, ""), snap_para["respostas"].get(chave, "")))
    for campo, rotulo, antes, depois in pares:
        if antes == depois:
            tipo = "igual"
        elif not antes and depois:
            tipo = "adicionado"
        elif antes and not depois:
            tipo = "removido"
        else:
            tipo = "alterado"
        diferencas.append({"campo": campo, "rotulo": rotulo, "tipo": tipo, "antes": antes, "depois": depois})
    return {
        "de": rotulo_de,
        "para": rotulo_para,
        "alteracoes": sum(1 for d in diferencas if d["tipo"] != "igual"),
        "diferencas": diferencas,
    }


def exportar(identificador):
    plano = obter(identificador)
    if not plano:
        raise erros.NaoEncontrado("Rascunho não encontrado")
    enr = enriquecer(plano)
    ficha = enr["ficha"]
    perfil = enr["perfil_detalhe"]
    payload = {
        "esquema": 1,
        "id": enr["id"],
        "nome": enr["nome"],
        "descricao": enr["descricao"],
        "receita": enr["receita"],
        "perfil": enr["perfil"],
        "revisao_aprovada": enr["revisao_aprovada"],
        "ficha": ficha,
        "respostas": enr["respostas"],
        "saidas_sugeridas": perfil["saidas"],
    }
    linhas = [
        f"# {enr['nome']}",
        "",
        f"- Perfil: {perfil['nome']} ({perfil['versao']})",
        f"- Receita: {enr['receita']}",
        f"- Revisão aprovada: {'R' + str(enr['revisao_aprovada']) if enr['revisao_aprovada'] else 'Nenhuma'}",
        "",
        "## Ficha do plano",
        f"- Objetivo: {ficha['objetivo'] or '—'}",
        f"- Público: {ficha['publico'] or '—'}",
        f"- Problema: {ficha['problema'] or '—'}",
        f"- Evidência de sucesso: {ficha['evidencia_sucesso'] or '—'}",
        f"- Restrições: {ficha['restricoes'] or '—'}",
    ]
    for chave, titulo in (("escopo_v1", "Escopo v1"), ("exclusoes", "Exclusões"), ("hipoteses", "Hipóteses"), ("pendencias", "Pendências")):
        linhas.append("")
        linhas.append(f"## {titulo}")
        if ficha[chave]:
            linhas.extend(f"- {item}" for item in ficha[chave])
        else:
            linhas.append("- —")
    if enr["respostas"]:
        linhas.extend(["", "## Respostas registradas"])
        linhas.extend(f"- {k}: {v}" for k, v in enr["respostas"].items())
    return {
        "json": payload,
        "markdown": "\n".join(linhas),
        "excluidos": list(EXCLUIDOS_EXPORTACAO),
    }


def importar_texto(dados):
    if not isinstance(dados, dict):
        raise ValueError("Dados inválidos para importação")
    conteudo = str(dados.get("conteudo") or "").strip()
    if not conteudo:
        raise ValueError("Cole um texto, Markdown ou JSON para importar")
    nome_manual = str(dados.get("nome") or "").strip()[:LIMITE_NOME]
    try:
        bruto = json.loads(conteudo)
    except json.JSONDecodeError:
        bruto = None
    if isinstance(bruto, dict) and bruto.get("nome"):
        return salvar({
            "nome": nome_manual or bruto["nome"],
            "descricao": bruto.get("descricao", ""),
            "receita": bruto.get("receita", "mvp"),
            "perfil": bruto.get("perfil"),
            "ficha": bruto.get("ficha"),
            "respostas": bruto.get("respostas"),
            "destino": "rascunho",
        })
    linhas = [l.strip() for l in conteudo.splitlines()]
    titulo = nome_manual
    itens = []
    resumo = []
    for linha in linhas:
        if not linha:
            continue
        if not titulo and linha.startswith("#"):
            titulo = linha.lstrip("#").strip()[:LIMITE_NOME]
            continue
        if linha.startswith(("- ", "* ")):
            itens.append(linha[2:].strip())
        elif not linha.startswith("#"):
            resumo.append(linha)
    if not titulo:
        titulo = (resumo[0] if resumo else "Plano importado")[:LIMITE_NOME]
    descricao = " ".join(resumo)[:LIMITE_TEXTO]
    return salvar({
        "nome": titulo,
        "descricao": descricao,
        "ficha": {"objetivo": descricao, "escopo_v1": itens[:LIMITE_LISTA]},
        "destino": "rascunho",
    })


def auditar_pasta(caminho):
    bruto = str(caminho or "").strip()
    if not bruto:
        raise ValueError("Informe o caminho da pasta para auditar")
    pasta_abs = os.path.abspath(os.path.expanduser(bruto))
    if not os.path.isdir(pasta_abs):
        raise ValueError("Pasta não encontrada para auditoria")
    raiz = Path(pasta_abs).resolve()
    arquivos_encontrados = []
    ignorados = []
    resumo_readme = ""
    for rel in ARQUIVOS_AUDITORIA:
        alvo = raiz / rel
        if not alvo.exists() and not alvo.is_symlink():
            continue
        try:
            real = alvo.resolve(strict=True)
        except OSError:
            ignorados.append({"caminho": rel, "motivo": "inacessível"})
            continue
        if not real.is_relative_to(raiz):
            ignorados.append({"caminho": rel, "motivo": "fora_da_raiz"})
            continue
        if not real.is_file():
            continue
        tamanho = real.stat().st_size
        if tamanho > LIMITE_LEITURA:
            ignorados.append({"caminho": rel, "motivo": "acima_do_limite"})
            continue
        arquivos_encontrados.append({"caminho": rel, "tamanho": tamanho})
        if rel == "README.md" and not resumo_readme:
            texto = real.read_text(encoding="utf-8", errors="replace")
            for linha in texto.splitlines():
                limpa = linha.strip().lstrip("#").strip()
                if limpa:
                    resumo_readme = limpa[:240]
                    break
    alteracoes_locais = []
    git_disponivel = False
    try:
        proc = subprocess.run(
            ["git", "-C", str(raiz), "status", "--porcelain"],
            capture_output=True,
            text=True,
            timeout=3,
        )
        if proc.returncode == 0:
            git_disponivel = True
            for linha in proc.stdout.splitlines():
                if linha.strip():
                    alteracoes_locais.append(linha[:120])
    except (OSError, subprocess.SubprocessError):
        git_disponivel = False
    faltantes = [rel for rel in ARQUIVOS_AUDITORIA if not any(a["caminho"] == rel for a in arquivos_encontrados)]
    return {
        "pasta": str(raiz),
        "nome_sugerido": raiz.name or "Projeto importado",
        "resumo_readme": resumo_readme,
        "arquivos_encontrados": arquivos_encontrados,
        "arquivos_faltantes": faltantes,
        "ignorados": ignorados,
        "git_disponivel": git_disponivel,
        "alteracoes_locais": alteracoes_locais,
        "somente_leitura": True,
    }


def importar_pasta(dados):
    if not isinstance(dados, dict):
        raise ValueError("Dados inválidos para auditoria de pasta")
    relatorio = auditar_pasta(dados.get("caminho"))
    if not dados.get("salvar_rascunho"):
        return {"auditoria": relatorio, "rascunho": None}
    nome = str(dados.get("nome") or relatorio["nome_sugerido"]).strip()[:LIMITE_NOME]
    descricao = relatorio["resumo_readme"] or f"Importado de {relatorio['nome_sugerido']}"
    rascunho = salvar({
        "nome": nome,
        "descricao": descricao,
        "perfil": dados.get("perfil") or "interface",
        "ficha": {
            "objetivo": descricao,
            "pendencias": [f"Alteração local existente: {item}" for item in relatorio["alteracoes_locais"][:10]],
        },
        "auditoria_importacao": relatorio,
        "destino": "rascunho",
    })
    return {"auditoria": relatorio, "rascunho": enriquecer(rascunho)}


def vincular(identificador, dados_projeto):
    if not isinstance(dados_projeto, dict):
        raise ValueError("Dados inválidos para vincular o rascunho")
    rascunho = obter(identificador)
    if not rascunho:
        raise erros.NaoEncontrado("Rascunho não encontrado")
    corpo = dict(dados_projeto)
    corpo["id"] = rascunho["id"]
    corpo["nome"] = str(corpo.get("nome") or "").strip() or rascunho["nome"]
    if not corpo.get("notas") and rascunho.get("descricao"):
        corpo["notas"] = rascunho["descricao"]
    salvo = projetos.salvar(corpo)
    remover(identificador)
    return salvo

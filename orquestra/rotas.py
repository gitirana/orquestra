import ast
import json
import re
import shutil
import sys
from collections import Counter
from pathlib import Path

from .motor import Projeto

ARGUMENTO_SEGURO = re.compile(r'^[^&|<>^%"\r\n]*$')
TERMINAIS = {
    "ptyxis",
    "gnome-terminal",
    "konsole",
    "kitty",
    "alacritty",
    "foot",
    "wezterm",
    "xfce4-terminal",
    "xterm",
    "wt",
    "cmd",
}
EXECUTORES_AUXILIARES = {
    "",
    "script",
    "gate",
    "confirmar",
    "manual",
    "local",
    "motor",
}
LIMITE_ARQUIVO_LOCAL = 131072
LIMITE_TEXTO_LOCAL = 400
LIMITE_LISTA_LOCAL = 200
CAMPOS_TEXTO_ADAPTADOR = (
    "entrega",
    "versao",
    "etapa",
    "proximo",
    "ultimo",
    "cliente",
    "troca",
    "revisao",
    "sessao",
    "objeto",
)
CAMPOS_LISTA_ADAPTADOR = ("pendencias", "rejeitadas", "padroes", "regras")
CAMPOS_INT_ADAPTADOR = ("contagem", "hooks_configurados")


def _raiz(projeto):
    return Path(projeto["caminho"]).expanduser()


def arquivo_rotas(projeto):
    relativo = projeto.get("rotas") or ""
    return _raiz(projeto) / relativo if relativo else None


def _arquivo_fluxo(projeto):
    return arquivo_rotas(projeto).with_name("fluxo.py")


def ler(projeto):
    arquivo = arquivo_rotas(projeto)
    if not arquivo or not arquivo.is_file():
        return None
    return json.loads(arquivo.read_text(encoding="utf-8"))


def usa_motor(projeto):
    return bool((ler(projeto) or {}).get("executores"))


def executores(projeto):
    definidos = (ler(projeto) or {}).get("executores")
    if definidos:
        return [
            _resumir(nome, d.get("comando", []), d.get("interativo"))
            for nome, d in definidos.items()
        ]
    return _executores_legados(projeto)


def _executores_legados(projeto):
    arquivo = _arquivo_fluxo(projeto)
    if not arquivo.is_file():
        return []
    for no in ast.parse(arquivo.read_text(encoding="utf-8")).body:
        alvos = [a.id for a in getattr(no, "targets", []) if isinstance(a, ast.Name)]
        if "EXECUTORES" in alvos and isinstance(no.value, ast.Dict):
            pares = zip(no.value.keys, no.value.values, strict=False)
            return [
                _descrever(chave.value, valor)
                for chave, valor in pares
                if isinstance(chave, ast.Constant)
            ]
    return []


def _descrever(nome, valor):
    campos = {}
    if isinstance(valor, ast.Dict):
        pares = zip(valor.keys, valor.values, strict=False)
        campos = {
            k.value: v for k, v in pares if isinstance(k, ast.Constant)
        }
    elts = getattr(campos.get("comando"), "elts", [])
    partes = [p.value if isinstance(p, ast.Constant) else None for p in elts]
    interativo = (
        isinstance(campos.get("interativo"), ast.Constant)
        and campos["interativo"].value
    )
    return _resumir(nome, partes, interativo)


def _desembrulhar_comando(partes):
    if not partes:
        return None, []
    primeiro = partes[0]
    eh_terminal = isinstance(primeiro, str) and (
        Path(primeiro).name.lower() in TERMINAIS
    )
    if eh_terminal and "--" in partes[1:]:
        separador = partes.index("--", 1)
        if separador + 1 < len(partes):
            return primeiro, list(partes[separador + 1:])
    return None, list(partes)


def _extrair_modelo(comando_cli):
    for bandeira in ("--model", "-m"):
        if bandeira in comando_cli:
            indice = comando_cli.index(bandeira) + 1
            if indice < len(comando_cli):
                valor = comando_cli[indice]
                if isinstance(valor, str) and valor.strip():
                    return valor
    return None


def _resumir(nome, partes, interativo):
    terminal, comando_cli = _desembrulhar_comando(partes)
    resumo = {
        "nome": nome,
        "cli": comando_cli[0] if comando_cli else None,
        "modelo": _extrair_modelo(comando_cli),
        "interativo": bool(interativo),
    }
    if terminal is not None:
        resumo["terminal"] = terminal
    return resumo


def _abre_terminal(rotas, nome, interativos, visitados=frozenset()):
    if nome in visitados or nome not in rotas["acoes"]:
        return False
    acao = rotas["acoes"][nome]
    if "encadeia" in acao:
        return any(
            p[0] == "confirmar"
            or _abre_terminal(rotas, p[0], interativos, visitados | {nome})
            for p in acao["encadeia"]
        )
    return any(
        e["tipo"] == "confirmar"
        or (e["tipo"] == "ia" and set(e.get("executores", [])) & interativos)
        for e in acao.get("etapas", [])
    )


def eventos(projeto):
    log = _raiz(projeto) / ".ai" / "logs" / "fluxo.jsonl"
    if not log.is_file():
        return []
    resultado = []
    linhas = log.read_text(encoding="utf-8", errors="replace").splitlines()[-3000:]
    for linha in linhas:
        try:
            resultado.append(json.loads(linha))
        except json.JSONDecodeError:
            continue
    return resultado


def _texto_etapa(etapa):
    return (
        etapa.get("texto")
        or " ".join(etapa.get("comando", []))
        or etapa.get("verifica", "")
    )


def _seguinte(rotas, nome, acao):
    if "seguinte" not in acao:
        return None
    declaradas = acao["seguinte"]
    if not isinstance(declaradas, list):
        return []
    return [
        n
        for n in declaradas
        if isinstance(n, str) and n != nome and n in rotas["acoes"]
    ]


def _ultimos_por_acao(historico):
    ultimo_geral = {}
    ultimo_ia = {}
    for evento in historico:
        acao = evento.get("acao")
        if not acao:
            continue
        ultimo_geral[acao] = evento
        executor = str(evento.get("executor") or "").strip()
        if executor not in EXECUTORES_AUXILIARES:
            ultimo_ia[acao] = evento
    resultado = {}
    for acao, evento in ultimo_geral.items():
        executor = str(evento.get("executor") or "").strip()
        ia = ultimo_ia.get(acao)
        if executor in EXECUTORES_AUXILIARES and ia is not None:
            if evento.get("status") == "ok":
                resultado[acao] = {**ia, "ultimo_script": evento}
            else:
                resultado[acao] = {
                    **evento,
                    "autor_ia": ia.get("executor"),
                    "evento_ia": ia,
                }
        else:
            resultado[acao] = evento
    return resultado


def _caminho_seguro(raiz, relativo):
    if not isinstance(relativo, str) or not relativo.strip() or "\x00" in relativo:
        return None
    caminho = Path(relativo)
    if caminho.is_absolute() or ".." in caminho.parts:
        return None
    atual = raiz
    for parte in caminho.parts:
        atual = atual / parte
        if atual.is_symlink() and not atual.resolve().is_relative_to(raiz):
            return None
    alvo = (raiz / caminho).resolve()
    if not alvo.is_relative_to(raiz):
        return None
    return alvo


def ler_json_local(projeto, relativo, limite=LIMITE_ARQUIVO_LOCAL):
    try:
        raiz = _raiz(projeto).resolve()
        alvo = _caminho_seguro(raiz, relativo)
        if alvo is None or not alvo.is_file() or alvo.stat().st_size > limite:
            return None
        dados = json.loads(alvo.read_text(encoding="utf-8"))
        return dados if isinstance(dados, dict) else None
    except (OSError, ValueError, RuntimeError, RecursionError):
        return None


def _texto_limpo(valor, limite=LIMITE_TEXTO_LOCAL):
    return valor[:limite] if isinstance(valor, str) else ""


def _lista_textos(valor):
    if not isinstance(valor, list) or not all(isinstance(v, str) for v in valor):
        return None
    return [v[:LIMITE_TEXTO_LOCAL] for v in valor[:LIMITE_LISTA_LOCAL]]


def _caminho_controle(rotas):
    if isinstance(rotas, dict):
        adaptador = rotas.get("adaptador")
        if isinstance(adaptador, dict):
            custom = adaptador.get("controle")
            if isinstance(custom, str) and custom.strip():
                return custom.strip()
    return "atlas/controle.json"


def controle_local(projeto, rotas=None):
    dados = ler_json_local(projeto, _caminho_controle(rotas))
    if not dados:
        return {}
    if not all(isinstance(dados.get(k), str) for k in ("sessao", "proximo")):
        return {}
    padroes = _lista_textos(dados.get("padroes"))
    regras = _lista_textos(dados.get("regras"))
    if padroes is None or regras is None:
        return {}
    resultado = {
        "sessao": _texto_limpo(dados["sessao"]),
        "proximo": _texto_limpo(dados["proximo"]),
        "padroes": padroes,
        "regras": regras,
        "origem": "informativo",
    }
    if isinstance(dados.get("revisao"), str):
        resultado["revisao"] = _texto_limpo(dados["revisao"], 128)
    return resultado


def _sanitizar_historico_adaptador(itens):
    if not isinstance(itens, list):
        return []
    saida = []
    campos = ("acao", "id", "quando", "agente", "executor", "status", "modelo")
    for item in itens[-LIMITE_LISTA_LOCAL:]:
        if not isinstance(item, dict):
            continue
        limpo = {
            c: _texto_limpo(item[c], 120)
            for c in campos
            if isinstance(item.get(c), str)
        }
        if limpo:
            saida.append(limpo)
    return saida


def _sanitizar_decisao_adaptador(valor):
    if not isinstance(valor, dict):
        return None
    campos = ("estado", "decisao", "autor", "versao", "motivo", "escopo")
    limpo = {
        c: _texto_limpo(valor[c])
        for c in campos
        if isinstance(valor.get(c), str)
    }
    return limpo or None


def _copiar_campos_adaptador(dados):
    resultado = {"origem": "adaptador"}
    for chave in CAMPOS_TEXTO_ADAPTADOR:
        if isinstance(dados.get(chave), str):
            resultado[chave] = _texto_limpo(dados[chave])
    for chave in CAMPOS_LISTA_ADAPTADOR:
        lista = _lista_textos(dados.get(chave))
        if lista is not None:
            resultado[chave] = lista
    for chave in CAMPOS_INT_ADAPTADOR:
        valor = dados.get(chave)
        if type(valor) is int and valor >= 0:
            resultado[chave] = valor
    return resultado


def _copiar_extras_adaptador(dados, resultado):
    if isinstance(dados.get("terminal_aberto"), bool):
        resultado["terminal_aberto"] = dados["terminal_aberto"]
    if isinstance(dados.get("delegacao"), str):
        resultado["delegacao"] = _texto_limpo(dados["delegacao"], 80)
    if "recibos" in dados:
        recibos = dados["recibos"]
        if recibos is None or isinstance(recibos, list) or type(recibos) is int:
            resultado["recibos"] = recibos
    decisao = _sanitizar_decisao_adaptador(dados.get("decisao"))
    if decisao:
        resultado["decisao"] = decisao
    if "historico" in dados:
        resultado["historico"] = _sanitizar_historico_adaptador(dados["historico"])


def leitura_adaptador(projeto, rotas=None):
    rotas = rotas if rotas is not None else ler(projeto)
    config = rotas.get("adaptador") if isinstance(rotas, dict) else None
    if not isinstance(config, dict):
        return None
    dados = ler_json_local(projeto, config.get("estado"))
    if not dados:
        return None
    resultado = _copiar_campos_adaptador(dados)
    _copiar_extras_adaptador(dados, resultado)
    return resultado


def _etapas_fase(acao):
    return [
        {
            "indice": i,
            "tipo": e["tipo"],
            "executores": e.get("executores", []),
            "texto": _texto_etapa(e),
        }
        for i, e in enumerate(acao.get("etapas", []))
    ]


def fases(projeto):
    rotas = ler(projeto)
    if rotas is None:
        return {"existe": False, "fases": [], "executores": [], "uso": []}
    disponiveis = executores(projeto)
    interativos = {e["nome"] for e in disponiveis if e["interativo"]}
    historico = eventos(projeto)
    ultima = _ultimos_por_acao(historico)
    lista = [
        {
            "nome": nome,
            "descricao": acao.get("descricao", ""),
            "argumentos": acao.get("argumentos", []),
            "etapas": _etapas_fase(acao),
            "encadeia": [p[0] for p in acao.get("encadeia", [])],
            "terminal": bool(_abre_terminal(rotas, nome, interativos)),
            "seguinte": _seguinte(rotas, nome, acao),
            "depende": acao.get("depende", []),
            "criterios": acao.get("criterios", []),
            "aprovacao": bool(acao.get("aprovacao")),
            "ultima": ultima.get(nome),
        }
        for nome, acao in rotas["acoes"].items()
    ]
    contagem = Counter(
        (str(e.get("executor")), str(e.get("status"))) for e in historico
    )
    uso = [
        {"executor": ex, "status": st, "total": n}
        for (ex, st), n in sorted(contagem.items())
    ]
    resultado = {
        "existe": True,
        "fases": lista,
        "executores": disponiveis,
        "uso": uso,
    }
    if rotas.get("controle_local") is True:
        resultado["controle"] = controle_local(projeto, rotas)
    return resultado


def _validar_nomes_executores(projeto, nomes):
    nomes = [n for n in nomes if n]
    if not nomes:
        raise ValueError("A etapa precisa de pelo menos um executor")
    validos = {e["nome"] for e in executores(projeto)}
    desconhecidos = [n for n in nomes if validos and n not in validos]
    if desconhecidos:
        raise ValueError(
            f"Executor desconhecido no fluxo.py: {', '.join(desconhecidos)}"
        )
    return nomes


def definir_executores(projeto, acao, indice, nomes):
    rotas = ler(projeto)
    if rotas is None:
        raise ValueError("Projeto sem rotas.json")
    limpos = _validar_nomes_executores(projeto, nomes)
    try:
        etapa = rotas["acoes"][acao]["etapas"][int(indice)]
    except (KeyError, IndexError, ValueError):
        raise ValueError("Etapa não encontrada") from None
    if etapa["tipo"] != "ia":
        raise ValueError("Só etapas de IA têm executores")
    etapa["executores"] = limpos
    _gravar_rotas(projeto, rotas)
    return fases(projeto)


def _gravar_rotas(projeto, rotas):
    Projeto(_raiz(projeto), projeto.get("rotas")).gravar_rotas(rotas)


def _ciclo(acoes, inicio):
    pilha, vistos = [(inicio, [inicio])], set()
    while pilha:
        atual, caminho = pilha.pop()
        for proxima in acoes.get(atual, {}).get("depende", []):
            if proxima == inicio:
                return caminho + [proxima]
            if proxima not in vistos:
                vistos.add(proxima)
                pilha.append((proxima, caminho + [proxima]))
    return None


def _validar_seguinte(rotas, acao, seguinte):
    if not isinstance(seguinte, list):
        raise ValueError("A chave 'seguinte' precisa ser uma lista de ações")
    nomes = list(dict.fromkeys(n for n in seguinte if n))
    desconhecidas = [str(n) for n in nomes if n not in rotas["acoes"] or n == acao]
    if desconhecidas:
        raise ValueError(f"Próxima ação inválida: {', '.join(desconhecidas)}")
    return nomes


def _atualizar_regras_acao(regras, depende, criterios, aprovacao):
    pares = (
        ("depende", depende),
        ("criterios", criterios),
        ("aprovacao", bool(aprovacao)),
    )
    for chave, valor in pares:
        if valor:
            regras[chave] = valor
        else:
            regras.pop(chave, None)


def _validar_dependencias(rotas, acao, depende):
    limpos = list(dict.fromkeys(d for d in depende or [] if d))
    desconhecidas = [d for d in limpos if d not in rotas["acoes"] or d == acao]
    if desconhecidas:
        raise ValueError(f"Dependência inválida: {', '.join(desconhecidas)}")
    return limpos


def _normalizar_criterios(criterios):
    return list(
        dict.fromkeys(c.strip() for c in criterios or [] if c and c.strip())
    )


def definir_regras(projeto, acao, depende, criterios, *opcoes):
    aprovacao = bool(opcoes[0]) if opcoes else False
    seguinte = opcoes[1] if len(opcoes) > 1 else None
    rotas = ler(projeto)
    if rotas is None or acao not in rotas["acoes"]:
        raise ValueError("Ação desconhecida")
    deps = _validar_dependencias(rotas, acao, depende)
    crits = _normalizar_criterios(criterios)
    regras = rotas["acoes"][acao]
    _atualizar_regras_acao(regras, deps, crits, aprovacao)
    if seguinte is not None:
        regras["seguinte"] = _validar_seguinte(rotas, acao, seguinte)
    ciclo = _ciclo(rotas["acoes"], acao)
    if ciclo:
        raise ValueError("Dependência circular: " + " → ".join(ciclo))
    _gravar_rotas(projeto, rotas)
    return fases(projeto)


def limpar_argumentos(argumentos):
    return [str(a).strip() for a in argumentos if str(a).strip()]


def _validar_argumentos_acao(rotas, acao, argumentos, terminal):
    limpos = limpar_argumentos(argumentos)
    esperados = rotas["acoes"][acao].get("argumentos", [])
    if len(limpos) < len(esperados):
        raise ValueError("Preencha: " + ", ".join(esperados))
    if terminal and not all(ARGUMENTO_SEGURO.match(a) for a in limpos):
        raise ValueError('Argumentos não podem conter & | < > ^ % ou aspas')
    return limpos


def comando_acao(projeto, acao, argumentos, simular):
    rotas = ler(projeto)
    if rotas is None or acao not in rotas["acoes"]:
        raise ValueError("Ação desconhecida")
    interativos = {e["nome"] for e in executores(projeto) if e["interativo"]}
    terminal = not simular and _abre_terminal(rotas, acao, interativos)
    limpos = _validar_argumentos_acao(rotas, acao, argumentos, terminal)
    comando = [sys.executable, str(_arquivo_fluxo(projeto)), acao, *limpos]
    if simular:
        comando.append("--simular")
    return comando, bool(terminal)


def importar(destino, origem):
    relativo = Path(origem.get("rotas") or "scripts/ia/rotas.json")
    pasta_origem = _raiz(origem) / relativo.parent
    if not pasta_origem.is_dir():
        raise ValueError("O projeto de origem não tem workflow")
    copiados = []
    arquivos = [
        a
        for a in pasta_origem.rglob("*")
        if a.is_file() and "__pycache__" not in a.parts
    ]
    pares = [
        (a, _raiz(destino) / relativo.parent / a.relative_to(pasta_origem))
        for a in arquivos
    ]
    atalho = _raiz(origem) / "ia.cmd"
    if atalho.is_file():
        pares.append((atalho, _raiz(destino) / "ia.cmd"))
    for fonte, alvo in pares:
        if not alvo.exists():
            alvo.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(fonte, alvo)
            copiados.append(alvo.relative_to(_raiz(destino)).as_posix())
    return {"copiados": copiados, "rotas": relativo.as_posix()}

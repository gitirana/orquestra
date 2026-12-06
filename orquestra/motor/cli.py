import argparse
import sys
from pathlib import Path

from . import registro
from .erros import Parada
from .migracao import migrar
from .motor import Motor
from .projeto import ROTAS_PADRAO, Projeto

COMANDOS = ("rotas", "uso", "registrar", "migrar")


def _parser():
    parser = argparse.ArgumentParser(prog="python -m orquestra.motor",
                                     description="Roteia cada delegação para a IA certa, com fallback por cota.")
    parser.add_argument("acao", help=f"ação do rotas.json ou um destes: {', '.join(COMANDOS)}")
    parser.add_argument("argumentos", nargs="*")
    parser.add_argument("--projeto", default=".", help="pasta do projeto (padrão: a atual)")
    parser.add_argument("--rotas", default=ROTAS_PADRAO, help=f"rotas.json relativo ao projeto (padrão: {ROTAS_PADRAO})")
    parser.add_argument("--simular", action="store_true", help="mostra o que seria executado, sem gastar cota")
    parser.add_argument("--executor", help="força um executor e ignora o fallback")
    parser.add_argument("--sim", action="store_true", help="confirma automaticamente as perguntas")
    return parser


def listar(projeto):
    for nome, acao in projeto.acoes.items():
        argumentos = " ".join(f"<{a}>" for a in acao.get("argumentos", []))
        etapas = " → ".join("/".join(e.get("executores", [])) if e["tipo"] == "ia" else e["tipo"]
                            for e in acao.get("etapas", []))
        etapas = etapas or " + ".join(p[0] for p in acao.get("encadeia", []))
        print(f"{nome:<11} {argumentos:<28} {etapas:<40} {acao.get('descricao', '')}")


def uso(projeto):
    linhas = registro.contagem(registro.eventos(projeto, limite=None))
    if not linhas:
        raise Parada("Ainda não há execuções registradas.")
    for linha in linhas:
        print(f"{linha['acao']:<12} {linha['executor']:<18} {linha['status']:<8} {linha['total']}")


def registrar(projeto, argumentos):
    if len(argumentos) < 3:
        raise Parada("uso: registrar <acao> <executor> <status> [segundos]")
    acao, executor, status, *resto = argumentos
    evento = {"acao": acao, "executor": executor, "status": status}
    if resto:
        evento["segundos"] = int(resto[0])
    registro.registrar(projeto, evento)


def executar(opcoes):
    projeto = Projeto(Path(opcoes.projeto), opcoes.rotas)
    if opcoes.acao == "rotas":
        listar(projeto)
    elif opcoes.acao == "uso":
        uso(projeto)
    elif opcoes.acao == "registrar":
        registrar(projeto, opcoes.argumentos)
    elif opcoes.acao == "migrar":
        nomes = migrar(projeto)
        print(f"Executores copiados para {projeto.arquivo_rotas.name}: {', '.join(nomes)}" if nomes
              else "O rotas.json já tem executores.")
    else:
        Motor(projeto, simular=opcoes.simular, executor=opcoes.executor,
              confirmar_tudo=opcoes.sim).rodar(opcoes.acao, opcoes.argumentos)


def principal(argv=None):
    for fluxo in (sys.stdout, sys.stderr):
        if hasattr(fluxo, "reconfigure"):
            fluxo.reconfigure(encoding="utf-8")
    try:
        executar(_parser().parse_args(argv))
    except Parada as motivo:
        print(motivo, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
    return 0

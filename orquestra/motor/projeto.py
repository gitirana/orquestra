import importlib.util
import json
from functools import cached_property
from pathlib import Path

from .erros import Parada

ROTAS_PADRAO = "scripts/ia/rotas.json"
LOG_RELATIVO = Path(".ai") / "logs" / "fluxo.jsonl"
ARQUIVO_GANCHOS = "ganchos.py"


class Projeto:
    def __init__(self, raiz, rotas=ROTAS_PADRAO):
        self.raiz = Path(raiz).expanduser().resolve()
        self.arquivo_rotas = self.raiz / (rotas or ROTAS_PADRAO)
        self.log = self.raiz / LOG_RELATIVO

    @cached_property
    def rotas(self):
        if not self.arquivo_rotas.is_file():
            raise Parada(f"Não achei {self.arquivo_rotas}")
        return json.loads(self.arquivo_rotas.read_text(encoding="utf-8"))

    @property
    def acoes(self):
        return self.rotas.get("acoes", {})

    @property
    def executores(self):
        return self.rotas.get("executores", {})

    @cached_property
    def ganchos(self):
        arquivo = self.arquivo_rotas.with_name(ARQUIVO_GANCHOS)
        if not arquivo.is_file():
            return None
        especificacao = importlib.util.spec_from_file_location("ganchos_do_projeto", arquivo)
        modulo = importlib.util.module_from_spec(especificacao)
        especificacao.loader.exec_module(modulo)
        return modulo

    def gancho(self, nome):
        return getattr(self.ganchos, nome, None) if self.ganchos else None

    def gravar_rotas(self, rotas):
        quebra = "\r\n" if b"\r\n" in self.arquivo_rotas.read_bytes() else "\n"
        texto = json.dumps(rotas, indent=2, ensure_ascii=False) + "\n"
        with self.arquivo_rotas.open("w", encoding="utf-8", newline="") as saida:
            saida.write(texto.replace("\n", quebra))
        self.__dict__["rotas"] = rotas

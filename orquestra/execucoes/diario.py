import json
import sqlite3
from contextlib import closing, contextmanager
from datetime import date

from .. import armazenamento


@contextmanager
def _banco():
    arquivo = armazenamento.caminho("estado.sqlite3")
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(arquivo, timeout=5)) as banco, banco:
        banco.execute("""CREATE TABLE IF NOT EXISTS em_curso (
            id TEXT PRIMARY KEY, projeto TEXT NOT NULL, inicio REAL NOT NULL, resumo TEXT NOT NULL
        )""")
        yield banco


def iniciar(execucao):
    dados = execucao.resumo()
    with _banco() as banco:
        banco.execute("INSERT INTO em_curso VALUES (?, ?, ?, ?)",
                      (dados["id"], dados["projeto"], dados["inicio"], json.dumps(dados)))


def atualizar(execucao):
    with _banco() as banco:
        banco.execute("UPDATE em_curso SET resumo = ? WHERE id = ?", (json.dumps(execucao.resumo()), execucao.id))


def concluir(identificador):
    with _banco() as banco:
        banco.execute("DELETE FROM em_curso WHERE id = ?", (identificador,))


def pendentes(projeto=None, identificador=None, limite=100):
    if not armazenamento.caminho("estado.sqlite3").exists():
        return []
    with _banco() as banco:
        linhas = banco.execute("""SELECT resumo FROM em_curso
            WHERE (? IS NULL OR projeto = ?) AND (? IS NULL OR id = ?)
            ORDER BY inicio DESC LIMIT ?""", (projeto, projeto, identificador, identificador, limite))
        return [dict(json.loads(texto), status="sem confirmação") for texto, in linhas]


class LimiteDiario(Exception):
    pass


def orcamento(projeto, *, definir=False, limite=None, agente=None):
    if definir and limite is not None and (type(limite) is not int or not 0 <= limite <= 100000):
        raise ValueError("Informe entre 0 e 100000 chamadas ou deixe em branco.")
    with _banco() as banco:
        banco.execute("""CREATE TABLE IF NOT EXISTS orcamentos (
            projeto TEXT PRIMARY KEY, limite INTEGER, dia TEXT, claude INTEGER, codex INTEGER
        )""")
        hoje = date.today().isoformat()
        if definir or agente:
            banco.execute("BEGIN IMMEDIATE")
        teto, dia, claude, codex = banco.execute(
            "SELECT limite, dia, claude, codex FROM orcamentos WHERE projeto = ?", (projeto,)).fetchone() or (None, hoje, 0, 0)
        if dia != hoje:
            claude = codex = 0
        if definir:
            teto = limite
        if agente:
            if teto is not None and claude + codex >= teto:
                raise LimiteDiario("Limite diário atingido. Confira o orçamento na aba Uso antes de continuar.")
            claude += int(agente == "claude")
            codex += int(agente == "codex")
        if definir or agente:
            banco.execute("INSERT OR REPLACE INTO orcamentos VALUES (?, ?, ?, ?, ?)",
                          (projeto, teto, hoje, claude, codex))
        return {"dia": hoje, "limite": teto, "claude": claude, "codex": codex}

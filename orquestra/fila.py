import json
import os
import re
import sqlite3
import time
import uuid
from contextlib import closing, contextmanager

from . import armazenamento, erros

ESTADOS = ("pronta", "reservada", "em_execucao", "aguardando_cota", "bloqueada", "concluida", "cancelada")
ATIVOS = ("reservada", "em_execucao")
CAMPOS_EDITAVEIS = ("marco", "titulo", "estado", "dono_pid", "dono_token", "branch", "worktree", "commit_base",
                    "commit_atual", "pr", "executor_atual", "autores", "revisor", "revisao_decisao", "motivo",
                    "proxima_acao", "retomar_em", "tentativas")
CAMPOS_CRIACAO = tuple(campo for campo in CAMPOS_EDITAVEIS
                       if campo not in ("marco", "titulo", "estado", "dono_pid", "dono_token"))
MOTIVO_ENCERRADO = "processo encerrado sem confirmação"
LIMITE_MOTIVO = 300
ERROR_ACCESS_DENIED = 5
MAX_PID = 2147483647


@contextmanager
def _banco():
    arquivo = armazenamento.caminho("estado.sqlite3")
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(arquivo, timeout=10)) as banco, banco:
        banco.row_factory = sqlite3.Row
        banco.execute("""CREATE TABLE IF NOT EXISTS tarefas_fila (
            id TEXT PRIMARY KEY, projeto TEXT NOT NULL, marco TEXT NOT NULL, titulo TEXT NOT NULL,
            estado TEXT NOT NULL, dono_pid INTEGER, dono_token TEXT, branch TEXT, worktree TEXT,
            commit_base TEXT, commit_atual TEXT, pr INTEGER, executor_atual TEXT, autores TEXT,
            revisor TEXT, revisao_decisao TEXT, motivo TEXT, proxima_acao TEXT, retomar_em REAL,
            tentativas INTEGER NOT NULL DEFAULT 0, criada_em REAL NOT NULL, atualizada_em REAL NOT NULL
        )""")
        yield banco


def _tarefa(linha):
    dados = dict(linha)
    dados["autores"] = json.loads(dados["autores"]) if dados["autores"] else []
    return dados


def _sanitizar(texto):
    return re.sub(r"\s+", " ", str(texto or "")).strip()[:LIMITE_MOTIVO]


def _validar_estado(estado):
    if estado not in ESTADOS:
        raise ValueError(f"Estado inválido: {estado}")


def _numero(valor, tipos):
    return isinstance(valor, tipos) and not isinstance(valor, bool)


NUMERICOS = (
    ("tentativas", int, 0, False, "tentativas deve ser um inteiro maior ou igual a 0."),
    ("pr", int, 1, True, "pr deve ser um inteiro positivo."),
    ("retomar_em", (int, float), 0, True, "retomar_em deve ser um número maior ou igual a 0."),
)


def _validar_numericos(valores):
    for campo, tipos, minimo, anulavel, mensagem in NUMERICOS:
        if campo not in valores or (anulavel and valores[campo] is None):
            continue
        if not (_numero(valores[campo], tipos) and valores[campo] >= minimo):
            raise ValueError(mensagem)


def _validar_texto(nome, valor):
    if not isinstance(valor, str) or not valor.strip():
        raise ValueError(f"{nome} deve ser um texto não vazio.")


def _normalizar(campos, permitidos):
    desconhecidos = sorted(set(campos) - set(permitidos))
    if desconhecidos:
        raise ValueError(f"Campos inválidos: {', '.join(desconhecidos)}")
    valores = dict(campos)
    for nome in ("marco", "titulo"):
        if nome in valores:
            _validar_texto(nome, valores[nome])
    if "estado" in valores:
        _validar_estado(valores["estado"])
    if "autores" in valores:
        autores = valores["autores"]
        if not isinstance(autores, (list, tuple)):
            raise ValueError("autores deve ser uma lista")
        valores["autores"] = json.dumps(list(autores))
    if "motivo" in valores:
        valores["motivo"] = _sanitizar(valores["motivo"])
    _validar_numericos(valores)
    return valores


def _buscar(banco, tarefa_id):
    linha = banco.execute("SELECT * FROM tarefas_fila WHERE id = ?", (tarefa_id,)).fetchone()
    if linha is None:
        raise erros.NaoEncontrado("Tarefa não encontrada.")
    return linha


def _gravar(banco, tarefa_id, valores):
    valores = dict(valores, atualizada_em=time.time())
    colunas = ", ".join(f"{campo} = ?" for campo in valores)
    banco.execute(f"UPDATE tarefas_fila SET {colunas} WHERE id = ?", (*valores.values(), tarefa_id))


def pid_vivo(pid):
    if not isinstance(pid, int) or pid <= 0:
        return False
    if os.name == "nt":
        return _pid_vivo_windows(pid)
    try:
        os.kill(pid, 0)
    except (ProcessLookupError, OverflowError):
        return False
    except PermissionError:
        return True
    return True


def _pid_vivo_windows(pid):
    import ctypes

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    processo = kernel.OpenProcess(0x1000, False, pid)
    if not processo:
        return ctypes.get_last_error() == ERROR_ACCESS_DENIED
    try:
        codigo = ctypes.c_ulong()
        return True if not kernel.GetExitCodeProcess(processo, ctypes.byref(codigo)) else codigo.value == 259
    finally:
        kernel.CloseHandle(processo)


def criar(projeto, marco, titulo, tarefa_id=None, **campos):
    for nome, valor in (("projeto", projeto), ("marco", marco), ("titulo", titulo)):
        _validar_texto(nome, valor)
    valores = _normalizar(campos, CAMPOS_CRIACAO)
    tarefa_id = tarefa_id or uuid.uuid4().hex
    agora = time.time()
    valores.update(id=tarefa_id, projeto=projeto, marco=marco, titulo=titulo, estado="pronta",
                   criada_em=agora, atualizada_em=agora)
    colunas = ", ".join(valores)
    marcas = ", ".join("?" for _ in valores)
    with _banco() as banco:
        banco.execute("BEGIN IMMEDIATE")
        if banco.execute("SELECT 1 FROM tarefas_fila WHERE id = ?", (tarefa_id,)).fetchone():
            raise erros.Conflito("Já existe uma tarefa com este id.")
        banco.execute(f"INSERT INTO tarefas_fila ({colunas}) VALUES ({marcas})", tuple(valores.values()))
        return _tarefa(_buscar(banco, tarefa_id))


def listar(projeto=None, marco=None):
    with _banco() as banco:
        linhas = banco.execute("""SELECT * FROM tarefas_fila
            WHERE (? IS NULL OR projeto = ?) AND (? IS NULL OR marco = ?)
            ORDER BY criada_em, rowid""", (projeto, projeto, marco, marco))
        return [_tarefa(linha) for linha in linhas]


def obter(tarefa_id):
    with _banco() as banco:
        return _tarefa(_buscar(banco, tarefa_id))


def _validar_dono(dono_pid, dono_token):
    if isinstance(dono_pid, bool) or not isinstance(dono_pid, int) or not 1 <= dono_pid <= MAX_PID:
        raise ValueError("dono_pid deve ser um inteiro entre 1 e 2147483647.")
    if not isinstance(dono_token, str) or not dono_token:
        raise ValueError("dono_token deve ser um texto não vazio.")


def _exigir_dono_da_reserva(linha, valores, estado):
    if linha["estado"] not in ATIVOS:
        if estado in ATIVOS:
            raise erros.Conflito("Use reservar para ativar uma tarefa.")
        if valores.get("dono_token") is not None:
            raise erros.Conflito("Reserva pertence a outro dono.")
        return
    if (valores.get("dono_token") != linha["dono_token"]
            or valores.get("dono_pid", linha["dono_pid"]) != linha["dono_pid"]):
        raise erros.Conflito("Reserva pertence a outro dono.")


def atualizar(tarefa_id, **campos):
    valores = _normalizar(campos, CAMPOS_EDITAVEIS)
    with _banco() as banco:
        banco.execute("BEGIN IMMEDIATE")
        linha = _buscar(banco, tarefa_id)
        if valores:
            estado = valores.get("estado", linha["estado"])
            _exigir_dono_da_reserva(linha, valores, estado)
            if estado in ATIVOS:
                if {"estado", "dono_pid", "dono_token"} & set(valores):
                    _validar_dono(valores.get("dono_pid", linha["dono_pid"]),
                                  valores.get("dono_token", linha["dono_token"]))
                    if banco.execute("SELECT 1 FROM tarefas_fila WHERE projeto = ? AND id != ? AND estado IN (?, ?)",
                                     (linha["projeto"], tarefa_id, *ATIVOS)).fetchone():
                        raise erros.Conflito("O projeto já tem uma tarefa reservada ou em execução.")
            else:
                valores["dono_pid"] = None
                valores["dono_token"] = None
            _gravar(banco, tarefa_id, valores)
        return _tarefa(_buscar(banco, tarefa_id))


def liberar(tarefa_id, estado="pronta", motivo="", dono_token=None):
    _validar_estado(estado)
    if estado in ATIVOS:
        raise ValueError("Liberar exige um estado sem dono.")
    with _banco() as banco:
        banco.execute("BEGIN IMMEDIATE")
        linha = _buscar(banco, tarefa_id)
        if (linha["estado"] in ATIVOS or dono_token is not None) and dono_token != linha["dono_token"]:
            raise erros.Conflito("Reserva pertence a outro dono.")
        _gravar(banco, tarefa_id, {"estado": estado, "motivo": _sanitizar(motivo),
                                   "dono_pid": None, "dono_token": None})
        return _tarefa(_buscar(banco, tarefa_id))


def _reconciliar(banco, projeto, processo_ativo):
    linhas = banco.execute("""SELECT * FROM tarefas_fila
        WHERE estado IN (?, ?) AND (? IS NULL OR projeto = ?) ORDER BY criada_em, rowid""",
                           (*ATIVOS, projeto, projeto)).fetchall()
    ids = []
    for linha in linhas:
        if processo_ativo(linha["dono_pid"]):
            continue
        vazia = not linha["commit_atual"] and not linha["worktree"]
        _gravar(banco, linha["id"], {"estado": "pronta" if vazia else "bloqueada", "motivo": MOTIVO_ENCERRADO,
                                     "dono_pid": None, "dono_token": None})
        ids.append(linha["id"])
    return ids


def reconciliar(projeto=None, processo_ativo=None):
    with _banco() as banco:
        banco.execute("BEGIN IMMEDIATE")
        ids = _reconciliar(banco, projeto, processo_ativo or pid_vivo)
        return [_tarefa(_buscar(banco, tarefa_id)) for tarefa_id in ids]


def _escolher(banco, projeto, tarefa_id):
    if banco.execute("SELECT 1 FROM tarefas_fila WHERE projeto = ? AND estado IN (?, ?)",
                     (projeto, *ATIVOS)).fetchone():
        raise erros.Conflito("O projeto já tem uma tarefa reservada ou em execução.")
    if tarefa_id is None:
        return banco.execute("""SELECT * FROM tarefas_fila WHERE projeto = ? AND estado = 'pronta'
            ORDER BY criada_em, rowid LIMIT 1""", (projeto,)).fetchone()
    linha = _buscar(banco, tarefa_id)
    if linha["projeto"] != projeto:
        raise erros.NaoEncontrado("Tarefa não encontrada.")
    if linha["estado"] != "pronta":
        raise erros.Conflito("A tarefa não está pronta.")
    return linha


def reservar(projeto, dono_pid, dono_token, tarefa_id=None, processo_ativo=None):
    _validar_texto("projeto", projeto)
    _validar_dono(dono_pid, dono_token)
    with _banco() as banco:
        banco.execute("BEGIN IMMEDIATE")
        _reconciliar(banco, projeto, processo_ativo or pid_vivo)
        try:
            linha = _escolher(banco, projeto, tarefa_id)
        except ValueError:
            banco.commit()
            raise
        if linha is None:
            return None
        _gravar(banco, linha["id"], {"estado": "reservada", "dono_pid": dono_pid, "dono_token": dono_token,
                                     "tentativas": linha["tentativas"] + 1})
        return _tarefa(_buscar(banco, linha["id"]))

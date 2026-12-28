import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import MagicMock, patch

import apoio

from orquestra import erros, fila


def morto(pid):
    return False


def vivo(pid):
    return True


class TesteFila(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        ambiente = patch.dict(os.environ, {"ORQUESTRA_DADOS": pasta.name})
        ambiente.start()
        self.addCleanup(ambiente.stop)

    def test_criar_gera_tarefa_pronta_com_autores_lista(self):
        tarefa = fila.criar("a", "m1", "Primeira", tarefa_id="t1", autores=["codex"])
        self.assertEqual(tarefa["estado"], "pronta")
        self.assertEqual(tarefa["autores"], ["codex"])
        self.assertEqual(fila.obter("t1"), tarefa)
        self.assertEqual(fila.criar("a", "m1", "Sem id")["autores"], [])

    def test_id_repetido_levanta_conflito_sem_duplicar(self):
        fila.criar("a", "m1", "Primeira", tarefa_id="t1")
        with self.assertRaises(erros.Conflito):
            fila.criar("a", "m1", "Outra", tarefa_id="t1")
        self.assertEqual([t["titulo"] for t in fila.listar()], ["Primeira"])

    def test_obter_inexistente(self):
        with self.assertRaises(erros.NaoEncontrado):
            fila.obter("nada")

    def test_listar_por_projeto_e_marco_em_ordem_de_criacao(self):
        fila.criar("a", "m1", "A1", tarefa_id="a1")
        fila.criar("a", "m2", "A2", tarefa_id="a2")
        fila.criar("b", "m1", "B1", tarefa_id="b1")
        self.assertEqual([t["id"] for t in fila.listar()], ["a1", "a2", "b1"])
        self.assertEqual([t["id"] for t in fila.listar("a")], ["a1", "a2"])
        self.assertEqual([t["id"] for t in fila.listar(marco="m1")], ["a1", "b1"])
        self.assertEqual([t["id"] for t in fila.listar("a", "m2")], ["a2"])

    def test_reservar_pega_a_primeira_pronta(self):
        fila.criar("a", "m1", "A1", tarefa_id="a1")
        fila.criar("a", "m1", "A2", tarefa_id="a2")
        tarefa = fila.reservar("a", os.getpid(), "tok")
        self.assertEqual((tarefa["id"], tarefa["estado"], tarefa["dono_pid"], tarefa["dono_token"], tarefa["tentativas"]),
                         ("a1", "reservada", os.getpid(), "tok", 1))

    def test_reservar_sem_pronta_retorna_none(self):
        self.assertIsNone(fila.reservar("a", os.getpid(), "tok"))

    def test_reserva_exclusiva_por_projeto(self):
        fila.criar("a", "m1", "A1", tarefa_id="a1")
        fila.criar("a", "m1", "A2", tarefa_id="a2")
        fila.criar("b", "m1", "B1", tarefa_id="b1")
        fila.reservar("a", os.getpid(), "um")
        with self.assertRaises(erros.Conflito):
            fila.reservar("a", os.getpid(), "dois")
        with self.assertRaises(erros.Conflito):
            fila.reservar("a", os.getpid(), "dois", tarefa_id="a2")
        self.assertEqual(fila.reservar("b", os.getpid(), "tres")["id"], "b1")
        self.assertEqual(fila.obter("a2")["estado"], "pronta")

    def test_reserva_com_id_exige_tarefa_pronta_do_projeto(self):
        fila.criar("a", "m1", "A1", tarefa_id="a1")
        with self.assertRaises(erros.NaoEncontrado):
            fila.reservar("b", os.getpid(), "tok", tarefa_id="a1")
        with self.assertRaises(erros.NaoEncontrado):
            fila.reservar("a", os.getpid(), "tok", tarefa_id="x")
        fila.reservar("a", os.getpid(), "tok", tarefa_id="a1")
        fila.liberar("a1", "concluida", dono_token="tok")
        with self.assertRaises(erros.Conflito):
            fila.reservar("a", os.getpid(), "tok", tarefa_id="a1")

    def test_dois_donos_concorrentes_so_um_reserva(self):
        for indice in range(3):
            fila.criar("a", "m1", f"T{indice}")

        def disputar(token):
            try:
                return fila.reservar("a", os.getpid(), token)["id"]
            except erros.Conflito:
                return None

        with ThreadPoolExecutor(8) as pool:
            resultados = list(pool.map(disputar, [f"d{i}" for i in range(8)]))
        self.assertEqual(len([r for r in resultados if r]), 1)
        ativas = [t for t in fila.listar("a") if t["estado"] == "reservada"]
        self.assertEqual(len(ativas), 1)
        self.assertEqual(len(fila.listar("a")), 3)

    def test_liberar_devolve_tarefa_sem_dono(self):
        fila.criar("a", "m1", "A1", tarefa_id="a1")
        fila.reservar("a", os.getpid(), "tok")
        tarefa = fila.liberar("a1", motivo="  sem\n cota  ", dono_token="tok")
        self.assertEqual((tarefa["estado"], tarefa["dono_pid"], tarefa["dono_token"], tarefa["motivo"]),
                         ("pronta", None, None, "sem cota"))
        self.assertEqual(fila.reservar("a", os.getpid(), "novo")["tentativas"], 2)

    def test_liberar_rejeita_estado_ativo_ou_invalido(self):
        fila.criar("a", "m1", "A1", tarefa_id="a1")
        with self.assertRaises(ValueError):
            fila.liberar("a1", "reservada")
        with self.assertRaises(ValueError):
            fila.liberar("a1", "inexistente")
        with self.assertRaises(erros.NaoEncontrado):
            fila.liberar("x")

    def test_atualizar_valida_campos_e_estado(self):
        fila.criar("a", "m1", "A1", tarefa_id="a1")
        fila.reservar("a", os.getpid(), "tok")
        tarefa = fila.atualizar("a1", estado="em_execucao", dono_pid=os.getpid(), dono_token="tok",
                                branch="feat/x", pr=7, autores=["codex", "sonnet"])
        self.assertEqual((tarefa["estado"], tarefa["branch"], tarefa["pr"], tarefa["autores"]),
                         ("em_execucao", "feat/x", 7, ["codex", "sonnet"]))
        with self.assertRaises(ValueError):
            fila.atualizar("a1", estado="outro")
        with self.assertRaises(ValueError):
            fila.atualizar("a1", projeto="b")
        with self.assertRaises(ValueError):
            fila.atualizar("a1", autores="codex")
        with self.assertRaises(erros.NaoEncontrado):
            fila.atualizar("x", branch="y")

    def test_reconciliar_processo_morto_sem_trabalho_volta_a_pronta(self):
        fila.criar("a", "m1", "A1", tarefa_id="a1")
        fila.reservar("a", 999999, "tok", processo_ativo=vivo)
        [tarefa] = fila.reconciliar(processo_ativo=morto)
        self.assertEqual((tarefa["estado"], tarefa["motivo"], tarefa["dono_pid"], tarefa["dono_token"]),
                         ("pronta", "processo encerrado sem confirmação", None, None))
        self.assertEqual(len(fila.listar()), 1)

    def test_reconciliar_processo_morto_com_trabalho_bloqueia(self):
        fila.criar("a", "m1", "A1", tarefa_id="a1")
        fila.reservar("a", 999999, "tok", processo_ativo=vivo)
        fila.atualizar("a1", estado="em_execucao", worktree="/tmp/x", dono_token="tok")
        [tarefa] = fila.reconciliar("a", processo_ativo=morto)
        self.assertEqual((tarefa["estado"], tarefa["worktree"], tarefa["dono_pid"]), ("bloqueada", "/tmp/x", None))
        self.assertEqual(len(fila.listar()), 1)

    def test_reconciliar_processo_vivo_nao_muda_nada(self):
        fila.criar("a", "m1", "A1", tarefa_id="a1")
        fila.reservar("a", os.getpid(), "tok")
        self.assertEqual(fila.reconciliar(processo_ativo=vivo), [])
        self.assertEqual(fila.obter("a1")["estado"], "reservada")

    def test_reconciliar_respeita_filtro_de_projeto_e_e_idempotente(self):
        fila.criar("a", "m1", "A1", tarefa_id="a1")
        fila.criar("b", "m1", "B1", tarefa_id="b1")
        fila.reservar("a", 1, "x", processo_ativo=vivo)
        fila.reservar("b", 2, "y", processo_ativo=vivo)
        self.assertEqual([t["id"] for t in fila.reconciliar("a", processo_ativo=morto)], ["a1"])
        self.assertEqual(fila.obter("b1")["estado"], "reservada")
        self.assertEqual(fila.reconciliar("a", processo_ativo=morto), [])
        self.assertEqual(len(fila.listar()), 2)

    def test_reservar_recupera_projeto_com_dono_morto_sem_duplicar(self):
        fila.criar("a", "m1", "A1", tarefa_id="a1")
        fila.reservar("a", 1, "velho", processo_ativo=vivo)
        tarefa = fila.reservar("a", os.getpid(), "novo", processo_ativo=lambda pid: pid == os.getpid())
        self.assertEqual((tarefa["id"], tarefa["dono_token"], tarefa["tentativas"]), ("a1", "novo", 2))
        self.assertEqual(len(fila.listar()), 1)

    def test_pid_vivo_distingue_processos_reais(self):
        self.assertTrue(fila.pid_vivo(os.getpid()))
        self.assertFalse(fila.pid_vivo(None))
        self.assertFalse(fila.pid_vivo(0))
        filho = subprocess.Popen([sys.executable, "-c", "pass"])
        filho.wait()
        self.assertFalse(fila.pid_vivo(filho.pid))

    def test_reconciliar_padrao_usa_pid_do_so(self):
        filho = subprocess.Popen([sys.executable, "-c", "pass"])
        filho.wait()
        fila.criar("a", "m1", "A1", tarefa_id="a1")
        fila.criar("b", "m1", "B1", tarefa_id="b1")
        fila.reservar("a", filho.pid, "x", processo_ativo=vivo)
        fila.reservar("b", os.getpid(), "y")
        self.assertEqual([t["id"] for t in fila.reconciliar()], ["a1"])
        self.assertEqual(fila.obter("b1")["estado"], "reservada")

    def test_atualizar_bloqueia_segundo_ativo_no_projeto(self):
        fila.criar("a", "m1", "A1", tarefa_id="a1")
        fila.criar("a", "m1", "A2", tarefa_id="a2")
        fila.reservar("a", os.getpid(), "tok")
        with self.assertRaises(erros.Conflito):
            fila.atualizar("a2", estado="em_execucao", dono_pid=os.getpid(), dono_token="outro")
        self.assertEqual(fila.obter("a2")["estado"], "pronta")

    def test_atualizar_ativo_exige_dono_valido(self):
        fila.criar("a", "m1", "A1", tarefa_id="a1")
        fila.reservar("a", os.getpid(), "tok")
        with self.assertRaises(erros.Conflito):
            fila.atualizar("a1", dono_pid=0, dono_token="tok")
        with self.assertRaises(erros.Conflito):
            fila.atualizar("a1", dono_pid=True, dono_token="tok")
        with self.assertRaises(erros.Conflito):
            fila.atualizar("a1", dono_pid=os.getpid(), dono_token="")
        self.assertEqual(fila.obter("a1")["estado"], "reservada")

    def test_atualizar_nao_ativa_tarefa_inativa(self):
        for estado in ("pronta", "concluida", "bloqueada"):
            projeto = f"p-{estado}"
            fila.criar(projeto, "m1", "A1", tarefa_id=projeto)
            if estado != "pronta":
                fila.reservar(projeto, os.getpid(), "tok")
                fila.liberar(projeto, estado, dono_token="tok")
            for ativo in ("reservada", "em_execucao"):
                with self.assertRaises(erros.Conflito):
                    fila.atualizar(projeto, estado=ativo, dono_pid=os.getpid(), dono_token="novo")
            self.assertEqual(fila.obter(projeto)["estado"], estado)

    def test_atualizar_para_fora_de_ativos_limpa_dono(self):
        fila.criar("a", "m1", "A1", tarefa_id="a1")
        fila.reservar("a", os.getpid(), "tok")
        tarefa = fila.atualizar("a1", estado="bloqueada", dono_token="tok")
        self.assertEqual((tarefa["estado"], tarefa["dono_pid"], tarefa["dono_token"]), ("bloqueada", None, None))

    def test_atualizar_rejeita_troca_de_dono_em_tarefa_ativa(self):
        fila.criar("a", "m1", "A1", tarefa_id="a1")
        fila.reservar("a", os.getpid(), "tok")
        with self.assertRaises(erros.Conflito):
            fila.atualizar("a1", dono_token="outro")
        with self.assertRaises(erros.Conflito):
            fila.atualizar("a1", dono_pid=os.getpid() + 1, dono_token="tok")
        tarefa = fila.atualizar("a1", estado="em_execucao", dono_pid=os.getpid(), dono_token="tok")
        self.assertEqual((tarefa["estado"], tarefa["dono_token"]), ("em_execucao", "tok"))

    def test_atualizar_para_estado_inativo_limpa_dono_mesmo_explicito(self):
        fila.criar("a", "m1", "A1", tarefa_id="a1")
        fila.reservar("a", os.getpid(), "tok")
        tarefa = fila.atualizar("a1", estado="bloqueada", dono_pid=os.getpid(), dono_token="tok")
        self.assertEqual((tarefa["dono_pid"], tarefa["dono_token"]), (None, None))
        with self.assertRaises(erros.Conflito):
            fila.atualizar("a1", dono_pid=os.getpid(), dono_token="tok")
        self.assertEqual(fila.obter("a1")["estado"], "bloqueada")

    def test_atualizacao_tardia_com_token_em_tarefa_concluida_levanta_conflito(self):
        fila.criar("a", "m1", "A1", tarefa_id="a1")
        fila.reservar("a", os.getpid(), "tok")
        fila.atualizar("a1", estado="concluida", dono_pid=os.getpid(), dono_token="tok")
        with self.assertRaises(erros.Conflito):
            fila.atualizar("a1", titulo="Novo", dono_token="tok")
        self.assertEqual(fila.obter("a1")["titulo"], "A1")

    def test_reservar_rejeita_projeto_invalido_sem_reconciliar(self):
        fila.criar("a", "m1", "A1", tarefa_id="a1")
        fila.reservar("a", os.getpid(), "tok")
        for projeto in (None, "", "  "):
            with self.assertRaises(ValueError):
                fila.reservar(projeto, os.getpid(), "tok2", processo_ativo=morto)
        self.assertEqual(fila.obter("a1")["estado"], "reservada")

    def test_reservar_rejeita_pid_acima_do_limite_e_pid_vivo_falso(self):
        fila.criar("a", "m1", "A1", tarefa_id="a1")
        with self.assertRaises(ValueError):
            fila.reservar("a", 2147483648, "tok")
        self.assertFalse(fila.pid_vivo(2147483648))
        self.assertEqual(fila.obter("a1")["estado"], "pronta")

    def test_liberar_rejeita_dono_token_divergente(self):
        fila.criar("a", "m1", "A1", tarefa_id="a1")
        fila.reservar("a", os.getpid(), "tok")
        with self.assertRaises(erros.Conflito):
            fila.liberar("a1", dono_token="outro")
        self.assertEqual(fila.obter("a1")["estado"], "reservada")
        self.assertEqual(fila.liberar("a1", dono_token="tok")["estado"], "pronta")

    def test_pid_vivo_windows_acesso_negado_conta_como_vivo(self):
        kernel = MagicMock()
        kernel.OpenProcess.return_value = 0
        fake = MagicMock(WinDLL=MagicMock(return_value=kernel))
        for erro, esperado in ((5, True), (87, False)):
            fake.get_last_error.return_value = erro
            with patch.dict(sys.modules, {"ctypes": fake}):
                self.assertIs(fila._pid_vivo_windows(123), esperado)
        fake.WinDLL.assert_called_with("kernel32", use_last_error=True)

    def test_pid_vivo_windows_falha_ao_consultar_codigo_conta_como_vivo(self):
        kernel = MagicMock()
        kernel.OpenProcess.return_value = 1
        kernel.GetExitCodeProcess.return_value = 0
        fake = MagicMock(WinDLL=MagicMock(return_value=kernel))
        with patch.dict(sys.modules, {"ctypes": fake}):
            self.assertIs(fila._pid_vivo_windows(123), True)
        kernel.CloseHandle.assert_called_once()

    def test_reservar_explicita_com_dono_morto_e_trabalho_persiste_bloqueio(self):
        fila.criar("a", "m1", "A1", tarefa_id="a1")
        fila.reservar("a", 1, "velho", processo_ativo=vivo)
        fila.atualizar("a1", worktree="/tmp/x", dono_token="velho")
        with self.assertRaises(erros.Conflito):
            fila.reservar("a", os.getpid(), "novo", tarefa_id="a1", processo_ativo=morto)
        tarefa = fila.obter("a1")
        self.assertEqual((tarefa["estado"], tarefa["dono_pid"], tarefa["dono_token"]), ("bloqueada", None, None))

    def test_reservar_rejeita_dono_invalido(self):
        fila.criar("a", "m1", "A1", tarefa_id="a1")
        for pid in (None, 0, -1, True):
            with self.assertRaises(ValueError):
                fila.reservar("a", pid, "tok")
        for token in ("", None):
            with self.assertRaises(ValueError):
                fila.reservar("a", os.getpid(), token)
        self.assertEqual(fila.obter("a1")["estado"], "pronta")

    def test_criar_rejeita_dono(self):
        for campo, valor in (("dono_pid", os.getpid()), ("dono_token", "tok")):
            with self.assertRaises(ValueError):
                fila.criar("a", "m1", "A1", **{campo: valor})
        self.assertEqual(fila.listar(), [])

    def test_validacao_de_tentativas_pr_e_retomar_em(self):
        invalidos = (("tentativas", -1), ("tentativas", True), ("tentativas", 1.5), ("tentativas", "1"),
                     ("pr", 0), ("pr", True), ("pr", "7"), ("pr", 1.5),
                     ("retomar_em", -1), ("retomar_em", True), ("retomar_em", "x"))
        fila.criar("a", "m1", "A1", tarefa_id="a1")
        for campo, valor in invalidos:
            with self.assertRaises(ValueError):
                fila.atualizar("a1", **{campo: valor})
            with self.assertRaises(ValueError):
                fila.criar("a", "m1", "Outra", **{campo: valor})
        tarefa = fila.atualizar("a1", tentativas=0, pr=None, retomar_em=0)
        self.assertEqual((tarefa["tentativas"], tarefa["pr"], tarefa["retomar_em"]), (0, None, 0))
        tarefa = fila.atualizar("a1", tentativas=2, pr=5, retomar_em=1.5)
        self.assertEqual((tarefa["tentativas"], tarefa["pr"], tarefa["retomar_em"]), (2, 5, 1.5))

    def test_criar_valida_textos_obrigatorios(self):
        for argumentos in (("", "m", "t"), ("a", "", "t"), ("a", "m", ""), (None, "m", "t"),
                           ("a", 1, "t"), ("a", "m", "  ")):
            with self.assertRaises(ValueError):
                fila.criar(*argumentos)
        self.assertEqual(fila.listar(), [])

    def test_criar_so_converte_conflito_de_id(self):
        fila.criar("a", "m1", "A1", tarefa_id="t1")
        with self.assertRaises(erros.Conflito):
            fila.criar("a", "m1", "A2", tarefa_id="t1")
        with self.assertRaises(sqlite3.Error):
            fila.criar("a", "m1", "A2", tarefa_id=object())

    def test_atualizar_saida_de_ativo_exige_dono_token(self):
        fila.criar("a", "m1", "A1", tarefa_id="a1")
        fila.reservar("a", os.getpid(), "tok")
        for token in (None, "outro"):
            with self.assertRaises(erros.Conflito):
                fila.atualizar("a1", estado="bloqueada", dono_token=token)
        tarefa = fila.obter("a1")
        self.assertEqual((tarefa["estado"], tarefa["dono_token"]), ("reservada", "tok"))

    def test_liberar_ativo_exige_dono_token(self):
        fila.criar("a", "m1", "A1", tarefa_id="a1")
        fila.reservar("a", os.getpid(), "tok")
        for token in (None, "outro"):
            with self.assertRaises(erros.Conflito):
                fila.liberar("a1", dono_token=token)
        self.assertEqual(fila.obter("a1")["estado"], "reservada")

    def test_atualizar_ativo_sem_dono_token_levanta_conflito(self):
        fila.criar("a", "m1", "A1", tarefa_id="a1")
        fila.reservar("a", os.getpid(), "tok")
        for campos in ({"branch": "x"}, {"estado": "em_execucao"}, {"dono_token": "outro", "branch": "x"}):
            with self.assertRaises(erros.Conflito):
                fila.atualizar("a1", **campos)
        self.assertEqual(fila.atualizar("a1", branch="x", dono_token="tok")["branch"], "x")

    def test_liberar_tardio_com_token_antigo_em_tarefa_inativa_levanta_conflito(self):
        for estado in ("concluida", "bloqueada"):
            tarefa_id = f"t-{estado}"
            fila.criar(estado, "m1", "A1", tarefa_id=tarefa_id)
            fila.reservar(estado, os.getpid(), "tok")
            fila.liberar(tarefa_id, estado, dono_token="tok")
            with self.assertRaises(erros.Conflito):
                fila.liberar(tarefa_id, "pronta", dono_token="tok")
            self.assertEqual(fila.obter(tarefa_id)["estado"], estado)

    def test_atualizar_rejeita_marco_e_titulo_vazios(self):
        fila.criar("a", "m1", "A1", tarefa_id="a1")
        for campo, valor in (("marco", ""), ("titulo", "   "), ("marco", None), ("titulo", 1)):
            with self.assertRaises(ValueError):
                fila.atualizar("a1", **{campo: valor})
        tarefa = fila.atualizar("a1", marco="m2", titulo="Novo")
        self.assertEqual((tarefa["marco"], tarefa["titulo"]), ("m2", "Novo"))


if __name__ == "__main__":
    unittest.main()

import os
import tempfile
import unittest
from unittest.mock import patch

import apoio

from orquestra import execucoes
from orquestra.execucoes import diario, executor, historico


class TesteDiario(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        ambiente = patch.dict(os.environ, {"ORQUESTRA_DADOS": pasta.name})
        ambiente.start()
        self.addCleanup(ambiente.stop)
        self.projeto = {"id": "teste", "caminho": pasta.name}
        self.item = execucoes.Execucao(self.projeto, "Analisar", {}, "fluxo")

    def test_so_anuncia_fim_apos_fechar_diario(self):
        diario.iniciar(self.item)
        concluir = diario.concluir
        estados = []

        def observar(identificador):
            estados.append(self.item.status)
            concluir(identificador)

        with patch.object(diario, "concluir", side_effect=observar):
            executor.finalizar(self.item, "ok")
        self.assertEqual(estados, ["rodando"])
        self.assertEqual(self.item.status, "ok")

    def test_interrupcao_nao_repete_tarefa(self):
        diario.iniciar(self.item)
        self.assertFalse(execucoes.listar("outro"))
        self.assertEqual(execucoes.listar("teste")[0]["status"], "sem confirmação")
        self.assertIn("antes de repetir", execucoes.detalhe(self.item.id)["linhas"][0])
        self.assertEqual(execucoes.detalhe(self.item.id, 1)["linhas"], [])
        self.assertFalse(execucoes.uso("teste"))

    def test_conclusao_gravada_prevalece_apos_queda(self):
        diario.iniciar(self.item)
        historico.gravar(self.item.registro_final("ok"), ["fim"])
        self.assertEqual([r["status"] for r in execucoes.listar("teste")], ["ok"])
        self.assertEqual(execucoes.detalhe(self.item.id)["linhas"], ["fim"])
        diario.concluir(self.item.id)
        self.assertFalse(diario.pendentes())

    def test_nao_inicia_terminal_se_falhar_a_gravacao(self):
        with patch.object(diario, "iniciar", side_effect=OSError), patch.object(execucoes.processos, "iniciar_terminal") as terminal:
            with self.assertRaises(OSError):
                execucoes.iniciar_terminal(self.projeto, "teste", "acao", [], ["x"])
            terminal.assert_not_called()

    def test_erro_de_terminal_nao_cria_pendencia(self):
        with patch.object(execucoes.processos, "iniciar_terminal", side_effect=ValueError):
            with self.assertRaises(ValueError):
                execucoes.iniciar_terminal(self.projeto, "teste", "acao", [], ["x"])
        self.assertFalse(diario.pendentes())

    def test_historico_limita_linhas_e_ordena_por_inicio(self):
        for i in (0, 4, 2, 3):
            registro = self.item.registro_final("ok") | {"id": str(i), "inicio": i, "titulo": "ação"}
            historico.gravar(registro, [])
        with patch.object(historico, "LIMITE_REGISTROS", 3):
            self.assertIsNone(historico.registro("0"))
            self.assertEqual([x["id"] for x in execucoes.listar("teste", 2)], ["4", "3"])

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import apoio
from orquestra import auditoria, erros, execucoes
from orquestra.execucoes import correcao, historico, validacao


class TesteCorrecao(unittest.TestCase):
    def git(self, *args):
        return subprocess.check_output(["git", "-c", "user.name=Teste", "-c", "user.email=teste@example.com",
                                        *args], cwd=self.raiz).decode().strip()

    def versao(self, valor, *pais):
        self.arquivo.write_text(f"def valor():\n    return {valor}\n", encoding="utf-8")
        self.git("add", "exemplo.py")
        return self.git("commit-tree", self.git("write-tree"), "-m", "fixture", *pais)

    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.raiz = Path(pasta.name, "projeto")
        self.raiz.mkdir()
        self.arquivo = self.raiz / "exemplo.py"
        for contexto in (patch("orquestra.ambiente.exigir_agentes"),
                         patch.dict(os.environ, {"ORQUESTRA_DADOS": str(Path(pasta.name, "dados"))}),
                         patch.object(auditoria, "conferir", return_value="ok")):
            contexto.start()
            self.addCleanup(contexto.stop)
        self.git("init", "-q")
        (self.raiz / "tests").mkdir()
        (self.raiz / "tests/test_valor.py").write_text(
            "import unittest\nfrom exemplo import valor\nclass Valor(unittest.TestCase):\n"
            "    def test_valor(self):\n        self.assertGreaterEqual(valor(), 2)\n", encoding="utf-8")
        self.git("add", "tests")
        base = self.versao(0)
        sha = self.versao(1, "-p", base)
        self.arquivo.write_text("alteração pessoal", encoding="utf-8")
        self.projeto = {"id": "x", "repositorio": "dono/repo", "caminho": str(self.raiz)}
        self.alvo = {"tipo": "pr", "numero": 96, "sha": sha, "base": base, "repositorio": "dono/repo"}
        achado = {"arquivo": "exemplo.py", "linha": 2, "problema": "valor errado"}
        origem = execucoes.Execucao(self.projeto, "Revisar", self.alvo, "auditoria", acao="auditar-pr")
        origem.auditoria = {"revisao": {"decisao": "corrigir", "achados": [achado]}}
        historico.gravar(origem.registro_final("pendente"), [])
        self.origem = origem.id
        self.plano = correcao.preparar(self.projeto, origem.id, 0)

    def executar(self, depois):
        resposta = json.dumps({"antes": "return 1", "depois": depois})
        with patch.object(correcao, "chamar_modelo", return_value=resposta):
            item = execucoes.iniciar_correcao(self.projeto, self.plano, self.plano["assinatura"])
            return apoio.esperar(execucoes.detalhe, item["id"])

    def test_revisor_indisponivel_impede_proposta_antes_do_debito(self):
        from orquestra import ambiente

        with patch.object(ambiente, "exigir_agentes", side_effect=ambiente.Indisponivel("Confira codex login")) as exigir:
            resultado, propostas, revisoes = self.ciclo([])
        exigir.assert_called_once_with(True)
        self.assertEqual((propostas, revisoes), (0, 0))
        self.assertEqual(resultado["status"], "sem executor")
        self.assertEqual(execucoes.diario.orcamento("x")["claude"], 0)

    def test_limite_entre_correcao_e_revisao_independente(self):
        execucoes.diario.orcamento("x", definir=True, limite=1)
        resultado, propostas, revisoes = self.ciclo([2])
        self.assertEqual((propostas, revisoes), (1, 0))
        self.assertTrue(resultado["uso"]["limite_atingido"])
        self.assertEqual(resultado["correcao"]["rodadas"][0]["testes"][0]["codigo"], 0)
        self.assertEqual(execucoes.diario.orcamento("x")["codex"], 0)

    def test_worktree_isolada_na_versao_exata(self):
        antes = self.git("status", "--porcelain")
        resultado = self.executar("return 2")
        self.assertEqual(resultado["status"], "pendente", resultado["linhas"])
        pasta = Path(resultado["correcao"]["pasta"])
        self.assertEqual(self.git("-C", str(pasta), "rev-parse", "HEAD"), self.alvo["sha"])
        self.assertIn("return 2", (pasta / "exemplo.py").read_text())
        self.assertIn("Sintaxe Python válida.", resultado["linhas"])
        self.assertEqual(self.arquivo.read_text(encoding="utf-8"), "alteração pessoal")
        self.assertEqual(self.git("status", "--porcelain"), antes)

    def test_sintaxe_invalida_nao_vira_sucesso(self):
        resultado = self.executar("return (")
        self.assertEqual(resultado["status"], "erro")
        self.assertEqual(self.arquivo.read_text(encoding="utf-8"), "alteração pessoal")

    def test_rejeita_outra_origem_ou_previa(self):
        with self.assertRaises(erros.Conflito):
            correcao.preparar(self.projeto | {"id": "y"}, self.origem, 0)
        with self.assertRaises(erros.Conflito):
            execucoes.iniciar_correcao(self.projeto, self.plano, "outra")

    def test_recusa_arquivo_fora_do_diff(self):
        for nome in ("../exemplo.py", "outro.py", ".git/config", "/tmp/a"):
            with self.subTest(nome=nome), self.assertRaises(ValueError):
                correcao._arquivo(self.raiz, self.alvo, nome)

    def test_recusa_alteracao_fora_da_linha_ou_ambigua(self):
        for antes in ("def valor", "ausente", "r", ""):
            with self.subTest(antes=antes), self.assertRaises(ValueError):
                correcao._substituir(self.plano, json.dumps({"antes": antes, "depois": "ok"}))

    def ciclo(self, valores, decisoes=(), repetir=True):
        respostas = [json.dumps({"antes": "return 1", "depois": f"return {n}"}) for n in valores]
        pedido = {"perfil": "python", "revisar": True, "repetir": repetir}
        with patch.object(correcao, "chamar_modelo", side_effect=respostas) as sonnet, \
                patch.object(validacao, "revisar", side_effect=decisoes) as codex, \
                patch.object(validacao, "verificar_ferramentas"):
            item = execucoes.iniciar_correcao(self.projeto, self.plano, self.plano["assinatura"], pedido)
            resultado = apoio.esperar(execucoes.detalhe, item["id"])
        return resultado, sonnet.call_count, codex.call_count

    def test_recupera_achado_corrige_e_exige_nova_revisao(self):
        alvo = dict(self.alvo, total=1, assinatura="piloto")
        plano = auditoria.Plano(alvo, ["diff"])
        pedido = dict(alvo, partes=[1], modelo="sonnet")
        item = execucoes.preparar_execucao(self.projeto, plano, pedido)
        item.auditoria["resultados"]["1"] = dict(decisao="corrigir", motivo="Valor baixo",
                                                  achados=[self.plano["achado"]])
        execucoes.diario.iniciar(item)
        recuperada = execucoes.iniciar_auditoria(self.projeto, plano, dict(
            pedido, origem=item.id, confirmou_parada=True, partes=[]))
        final = apoio.esperar(execucoes.detalhe, recuperada["id"])
        self.assertEqual(final["auditoria"]["revisao"]["decisao"], "corrigir")
        self.assertFalse(final["tentativas"])
        self.plano = correcao.preparar(self.projeto, final["id"], 0)
        resultado, propostas, revisoes = self.ciclo([0, 2], [{"decisao": "aprovada"}])
        self.assertEqual((propostas, revisoes), (2, 1))
        self.assertEqual(resultado["correcao"]["rodadas"][-1]["resultado"], "aprovada")
        self.assertEqual(resultado["status"], "pendente")
        with self.assertRaises(erros.Conflito):
            execucoes.validar_revisao(self.projeto, alvo)
        self.assertEqual(self.arquivo.read_text(encoding="utf-8"), "alteração pessoal")

    def test_retesta_antes_de_revisar(self):
        final, propostas, revisoes = self.ciclo([0, 2], [{"decisao": "aprovada"}])
        self.assertEqual(final["status"], "pendente", final["linhas"])
        self.assertEqual((propostas, revisoes), (2, 1))
        tentativas = final["correcao"]["rodadas"]
        self.assertEqual([r["resultado"] for r in tentativas], ["falhou", "aprovada"])
        self.assertNotEqual(tentativas[0]["pasta"], tentativas[1]["pasta"])
        self.assertEqual(tentativas[1]["testes"][0]["codigo"], 0)
        self.assertEqual(self.arquivo.read_text(encoding="utf-8"), "alteração pessoal")

    def test_limita_a_duas_propostas(self):
        final, propostas, revisoes = self.ciclo([2, 3], [{"decisao": "corrigir", "motivo": "ajustar"}] * 2)
        self.assertEqual((propostas, revisoes), (2, 2))
        self.assertEqual(final["correcao"]["rodadas"][-1]["resultado"], "corrigir")

    def test_sem_segunda_tentativa_por_padrao(self):
        final, propostas, revisoes = self.ciclo([0], repetir=False)
        self.assertEqual((propostas, revisoes), (1, 0))
        self.assertEqual(final["correcao"]["rodadas"][0]["resultado"], "falhou")

    def test_resposta_invalida_interrompe(self):
        final, propostas, revisoes = self.ciclo([2], [{"decisao": "invalida"}])
        self.assertEqual((propostas, revisoes), (1, 1))
        self.assertEqual(final["correcao"]["rodadas"][0]["resultado"], "invalida")

    def test_mudanca_de_diff_impede_revisao(self):
        def alterar(item, pasta, perfil, rodada):
            (pasta / "exemplo.py").write_text("x=3")
            return "passou"

        with patch.object(validacao, "testar", side_effect=alterar):
            final, propostas, revisoes = self.ciclo([2])
        self.assertEqual((propostas, revisoes), (1, 0))
        self.assertEqual(final["status"], "erro")
        self.assertIn("mudou", final["linhas"][-1])

    def test_falha_de_ambiente_nao_pede_correcao(self):
        with patch.object(validacao, "testar", return_value="ambiente"):
            final, propostas, revisoes = self.ciclo([2])
        self.assertEqual((propostas, revisoes), (1, 0))
        self.assertEqual(final["correcao"]["rodadas"][0]["resultado"], "ambiente")


class TesteValidacao(unittest.TestCase):
    def test_configuracao_e_limites(self):
        projeto = {"repositorio": "gitirana/buffd"}
        self.assertEqual(validacao.configurar(projeto, {})["limite"], 1)
        for pedido in ({"perfil": "python"}, {"repetir": True}, {"revisar": True},
                       {"perfil": "buffd-servidor", "repetir": "sim"}, {"perfil": "bash"}):
            with self.assertRaises(ValueError):
                validacao.configurar(projeto, pedido)

    def test_distingue_falha_de_ambiente_e_de_teste(self):
        casos = [(1, "PasswordNotFoundException: emailSecretHashPepper\nSome tests failed", "dart", "ambiente"),
                 (1, "+12 -2: Some tests failed", "dart", "falhou"),
                 (0, "00:03 +123: All tests passed!", "dart", "passou"),
                 (0, "Ran 0 tests in 0s\nOK", "python", "sem testes"),
                 (0, "Ran 2 tests in 0s\nOK (skipped=2)", "python", "sem testes")]
        for codigo, texto, ferramenta, esperado in casos:
            self.assertEqual(validacao.classificar(codigo, texto, ferramenta), esperado)

    def test_codex_recebe_diff_por_stdin_e_le_apenas_a_resposta_final(self):
        item = execucoes.Execucao({"id": "x", "caminho": "."}, "corrigir", {}, "correcao")
        item.correcao = {"achado": {"problema": "nome"}}

        def simular(execucao, pasta, args, entrada):
            self.assertIn("read-only", args)
            self.assertIn("diff de teste", entrada)
            resposta = {"versao": "1", "motivo": "ok", "decisao": "aprovada", "achados": []}
            Path(args[args.index("--output-last-message") + 1]).write_text(json.dumps(resposta))
            return 0, "outra saída"

        with patch.object(validacao, "_executar", side_effect=simular):
            self.assertEqual(validacao.revisar(item, b"diff de teste")["decisao"], "aprovada")

    def test_tempo_limite_interrompe_processo(self):
        item = execucoes.Execucao({"id": "x", "caminho": "."}, "corrigir", {}, "correcao")
        with patch.object(validacao, "TEMPO_LIMITE", 0.05), self.assertRaises(TimeoutError):
            validacao._executar(item, ".", ["python", "-c", "import time; time.sleep(10)"])
        self.assertIsNone(item.processo)

    def test_erro_de_configuracao_no_inicio_do_log_longo(self):
        item = execucoes.Execucao({"id": "x", "caminho": "."}, "corrigir", {}, "correcao")
        programa = "print('PasswordNotFoundException'); print('x'*15000); print('Some tests failed'); exit(1)"
        import sys
        with patch.object(validacao.processos, "resolver", return_value=[sys.executable, "-c", programa]):
            codigo, texto = validacao._executar(item, ".", ["dart", "test"])
        self.assertEqual(validacao.classificar(codigo, texto, "dart"), "ambiente")

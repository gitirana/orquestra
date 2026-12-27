import json
import tempfile
import unittest
from unittest.mock import patch

import apoio

from orquestra.motor import Motor, Projeto
from orquestra.motor.registro import eventos
from orquestra.motor.revisao import RevisaoPendente, avaliar


def resposta(decisao="aprovada", achados=None):
    return json.dumps({"versao": "1", "decisao": decisao, "motivo": "Teste", "achados": achados or []})


class TesteRevisao(unittest.TestCase):
    def test_rejeita_ambiguidades(self):
        item = {"arquivo": "a.py", "linha": True, "problema": "x"}
        for bruto in ("", "ok", "null", "[]", resposta("ok"), resposta("corrigir"),
                      resposta("corrigir", [item]), resposta("aprovada", [item]),
                      resposta().replace("{", '{"versao":"2",'), resposta() + " texto"):
            with self.subTest(bruto=bruto):
                self.assertEqual(avaliar(bruto)["decisao"], "invalida")

    def test_contrato_controla_proxima_etapa(self):
        item = {"arquivo": "a.py", "linha": 2, "problema": "x"}
        for bruto, decisao in [(resposta(), "aprovada"), ("", "invalida"),
                               (resposta("bloqueada"), "bloqueada"),
                               (resposta("corrigir", [item]), "corrigir")]:
            with self.subTest(decisao=decisao), tempfile.TemporaryDirectory() as pasta:
                projeto = Projeto(pasta)
                etapa = {"tipo": "ia", "contrato": "revisao.v1", "prompt": {"texto": "Teste"},
                         "executores": ["a", "b"]}
                projeto.rotas = {"executores": {"a": {}, "b": {}}, "acoes": {
                    "teste": {"etapas": [etapa, {"tipo": "script", "comando": ["teste"]}]}}}
                motor = Motor(projeto, confirmar_tudo=True)
                with patch("orquestra.motor.motor.executores.rodar", return_value=bruto) as rodar, \
                        patch.object(motor, "_etapa_script") as script:
                    if decisao == "aprovada":
                        motor.rodar("teste")
                        script.assert_called_once()
                    else:
                        with self.assertRaises(RevisaoPendente):
                            motor.rodar("teste")
                        script.assert_not_called()
                    rodar.assert_called_once()
                    self.assertEqual(eventos(projeto)[0]["revisao"]["decisao"], decisao)


class TesteDiff(unittest.TestCase):
    def test_limites_e_conteudo_literal(self):
        import subprocess
        from pathlib import Path
        from orquestra.motor import Parada
        from orquestra.motor.prompt import montar

        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            config = {"toml": "regra.toml", "diff_local": True}
            (raiz / "regra.toml").write_text('prompt = """Revisar"""')
            with self.assertRaises(Parada):
                montar(config, {}, raiz)
            subprocess.run(["git", "init", "-q"], cwd=raiz, check=True)
            arquivo = raiz / "teste.txt"
            arquivo.write_text("antes")
            subprocess.run(["git", "add", "teste.txt"], cwd=raiz, check=True)
            arvore = subprocess.check_output(["git", "write-tree"], cwd=raiz, text=True).strip()
            executar = subprocess.Popen

            def com_arvore(comando, **opcoes):
                return executar([arvore if a == "HEAD" else a for a in comando], **opcoes)

            with patch("orquestra.motor.prompt.subprocess.Popen", side_effect=com_arvore):
                with self.assertRaises(Parada):
                    montar(config, {}, raiz)
                arquivo.write_text("@{teste.txt} !{exemplo}")
                self.assertIn("@{teste.txt} !{exemplo}", montar(config, {}, raiz))
                arquivo.write_text("x" * 41000)
                with self.assertRaises(Parada):
                    montar(config, {}, raiz)


class TestePainel(unittest.TestCase):
    def test_fluxo_guarda_pendencia_sem_confundir_com_falha(self):
        from orquestra.execucoes.modelo import Execucao
        from orquestra.execucoes.rota import rodar_rota
        from orquestra.execucoes.historico import registro
        from pathlib import Path

        with tempfile.TemporaryDirectory() as pasta:
            projeto = Projeto(pasta)
            raiz = Path(__file__).resolve().parents[1]
            projeto.rotas = json.loads((raiz / "docs/auditoria.json").read_text(encoding="utf-8"))
            (Path(pasta) / "docs").mkdir()
            (Path(pasta) / "docs/auditoria.toml").write_bytes((raiz / "docs/auditoria.toml").read_bytes())
            execucao = Execucao({"id": "piloto", "caminho": pasta}, "Auditar", {}, "fluxo")
            with patch("orquestra.motor.prompt.diff_local", return_value="+ alteracao"), \
                    patch("orquestra.motor.motor.executores.rodar", return_value=resposta("bloqueada")):
                rodar_rota(execucao, projeto, "auditar", [], False)
            self.assertEqual(execucao.status, "pendente")
            gravado = registro(execucao.id)
            self.assertEqual(gravado["tentativas"][0]["status"], "ok")
            self.assertEqual(gravado["tentativas"][0]["revisao"]["decisao"], "bloqueada")
            self.assertEqual((Path(pasta) / ".ai/revisao/auditoria.json").read_text(), resposta("bloqueada"))

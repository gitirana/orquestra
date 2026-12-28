import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import apoio

from orquestra import agentes, armazenamento, projetos, seletor_pasta


class TesteProjetos(unittest.TestCase):
    def test_nao_cadastra_a_mesma_pasta_ou_repositorio_duas_vezes(self):
        pasta = tempfile.mkdtemp()
        primeiro = projetos.salvar({"nome": "a", "caminho": pasta, "repositorio": "dono/repo-unico"})
        with self.assertRaises(ValueError):
            projetos.salvar({"nome": "b", "caminho": pasta + "/"})
        with self.assertRaises(ValueError):
            projetos.salvar({"nome": "c", "caminho": tempfile.mkdtemp(), "repositorio": "Dono/Repo-Unico"})
        self.assertEqual(projetos.salvar({**primeiro, "nome": "a2"})["nome"], "a2")

    def test_cadastro_manual_normaliza_origens_e_recusa_endereco_invalido(self):
        dados = {"nome": "Buffd", "caminho": tempfile.mkdtemp()}
        for origem in ("git@github.com:gitirana/buffd.git", "https://github.com/gitirana/buffd.git/",
                       "ssh://git@github.com/gitirana/buffd", "gitirana/buffd"):
            self.assertEqual(projetos.normalizar(dict(dados, repositorio=origem))["repositorio"], "gitirana/buffd")
        for origem in ("dono", "dono/..", "github.com/dono/repo", "https://github.com/dono/repo/pull/96"):
            with self.assertRaises(ValueError):
                projetos.normalizar(dict(dados, repositorio=origem))
        with self.assertRaisesRegex(ValueError, "Pasta não encontrada"):
            projetos.salvar(dict(dados, caminho=os.path.join(dados["caminho"], "ausente")))
        self.assertEqual(projetos.salvar(dados)["repositorio"], "")

    def test_normaliza_os_campos(self):
        projeto = projetos.normalizar({
            "nome": " App ", "caminho": " /x ", "repositorio": "https://github.com/dono/app/",
            "projeto_github": {"dono": " dono ", "numero": 4},
            "links": [{"url": " https://a.dev "}, {"rotulo": "vazio", "url": " "}],
            "ferramentas": [" Flutter ", ""], "notas": None,
        })
        self.assertEqual((projeto["nome"], projeto["caminho"], projeto["repositorio"]), ("App", "/x", "dono/app"))
        self.assertEqual(projeto["projeto_github"], {"dono": "dono", "numero": "4"})
        self.assertEqual(projeto["links"], [{"rotulo": "https://a.dev", "url": "https://a.dev"}])
        self.assertEqual(projeto["ferramentas"], ["Flutter"])
        self.assertEqual(projeto["notas"], "")
        self.assertEqual(len(projeto["id"]), 8)
        self.assertIsNone(projetos.normalizar({"nome": "a", "caminho": "b", "projeto_github": {"dono": "x"}})["projeto_github"])

    def test_nome_e_pasta_sao_obrigatorios(self):
        with self.assertRaises(ValueError):
            projetos.normalizar({"nome": " ", "caminho": "/x"})

    def test_obter_e_remover(self):
        projeto = projetos.salvar({"nome": "remover", "caminho": tempfile.mkdtemp()})
        self.assertEqual(projetos.obter(projeto["id"]), projeto)
        projetos.remover(projeto["id"])
        self.assertIsNone(projetos.obter(projeto["id"]))


class TesteAgentes(unittest.TestCase):
    def test_valida_campos_obrigatorios(self):
        with self.assertRaises(ValueError):
            agentes.salvar({})
        with self.assertRaisesRegex(ValueError, "modelos"):
            agentes.salvar({"x": {"comando_edicao": ["a"], "comando_leitura": ["a"], "modelos": []}})

    def test_restaurar_volta_ao_padrao(self):
        agentes.salvar({"eco": apoio.agente_falso("")})
        self.assertEqual(agentes.restaurar(), agentes.AGENTES_PADRAO)
        self.assertEqual(agentes.listar(), agentes.AGENTES_PADRAO)


    def test_modo_de_prompt_invalido(self):
        with self.assertRaisesRegex(ValueError, "prompt"):
            agentes.salvar({"x": apoio.agente_falso("") | {"prompt": "arquivo"}})

    def test_agy_salvo_com_o_comando_antigo_ganha_o_novo(self):
        antigo = {"rotulo": "Meu agy", "comando_edicao": ["agy", "-p", "--input-format", "text", "--add-dir", "."],
                  "comando_leitura": ["agy", "-p", "--input-format", "text"], "modelos": ["padrão"],
                  "fallback": ["claude:sonnet"]}
        agentes.salvar({"agy": antigo})
        agy = agentes.listar()["agy"]
        padrao = agentes.AGENTES_PADRAO["agy"]
        self.assertEqual((agy["comando_edicao"], agy["comando_leitura"], agy["prompt"]),
                         (padrao["comando_edicao"], padrao["comando_leitura"], "argumento"))
        self.assertEqual((agy["rotulo"], agy["fallback"]), ("Meu agy", ["claude:sonnet"]))
        agentes.restaurar()

    def test_codex_salvo_com_full_auto_ganha_o_sandbox(self):
        antigo = {"rotulo": "Meu codex", "comando_edicao": ["codex", "exec", "{modelo}", "--full-auto", "-"],
                  "comando_leitura": ["codex", "exec", "-"], "modelos": ["padrão"], "fallback": ["agy"]}
        agentes.salvar({"codex": antigo})
        codex = agentes.listar()["codex"]
        self.assertEqual(codex["comando_edicao"], agentes.AGENTES_PADRAO["codex"]["comando_edicao"])
        self.assertEqual((codex["rotulo"], codex["fallback"]), ("Meu codex", ["agy"]))
        agentes.restaurar()

class TesteArmazenamento(unittest.TestCase):
    def test_pasta_segue_a_variavel_de_ambiente(self):
        outra = tempfile.mkdtemp()
        with mock.patch.dict(os.environ, {armazenamento.VARIAVEL_PASTA: outra}):
            armazenamento.gravar_json("sub/dados.json", {"a": 1})
            self.assertEqual(armazenamento.ler_json("sub/dados.json", None), {"a": 1})
            self.assertEqual(armazenamento.ler_json("faltando.json", []), [])
            self.assertFalse((Path(outra) / "sub" / "dados.json.tmp").exists())

    def test_arquivo_do_projeto_rejeita_caminhos(self):
        self.assertEqual(armazenamento.arquivo_do_projeto("cerebro", "ab12"), "cerebro/ab12.json")
        with self.assertRaises(ValueError):
            armazenamento.arquivo_do_projeto("cerebro", "../fora")


class TesteSeletorDePasta(unittest.TestCase):
    def test_recursos_existem(self):
        for arquivo in (seletor_pasta.SCRIPT_WINDOWS, seletor_pasta.CODIGO_WINDOWS, seletor_pasta.SCRIPT_TK):
            self.assertTrue(arquivo.is_file(), arquivo)

    @unittest.skipIf(os.name == "nt", "o comando com Tk só é usado fora do Windows")
    def test_usa_o_script_tk_fora_do_windows(self):
        with mock.patch.object(seletor_pasta.processos, "existe", return_value=False):
            comando, ambiente = seletor_pasta._comando("/inicio")
        self.assertEqual(comando, [sys.executable, str(seletor_pasta.SCRIPT_TK), "/inicio"])
        self.assertIsNone(ambiente)

    def _comando_linux(self, disponiveis):
        with mock.patch.object(seletor_pasta.sys, "platform", "linux"), \
                mock.patch.object(seletor_pasta.os, "name", "posix"), \
                mock.patch.object(seletor_pasta.processos, "existe", side_effect=lambda nome: nome in disponiveis):
            return seletor_pasta._comando("/inicio")

    def test_linux_prefere_zenity(self):
        comando, ambiente = self._comando_linux({"zenity", "kdialog"})
        self.assertEqual(comando, ["zenity", "--file-selection", "--directory",
                                   "--title=Escolha a pasta do projeto", "--filename=/inicio/"])
        self.assertIsNone(ambiente)

    def test_linux_usa_kdialog_sem_zenity(self):
        comando, _ = self._comando_linux({"kdialog"})
        self.assertEqual(comando, ["kdialog", "--getexistingdirectory", "/inicio",
                                   "--title", "Escolha a pasta do projeto"])

    def test_linux_cai_para_tk_sem_zenity_e_kdialog(self):
        comando, _ = self._comando_linux(set())
        self.assertEqual(comando, [sys.executable, str(seletor_pasta.SCRIPT_TK), "/inicio"])

    def test_cancelamento_no_zenity_nao_e_erro(self):
        cancelado = mock.Mock(returncode=1, stdout="", stderr="")
        with mock.patch.object(seletor_pasta, "_comando", return_value=(["zenity"], None)), \
                mock.patch.object(seletor_pasta.subprocess, "run", return_value=cancelado):
            self.assertEqual(seletor_pasta.escolher("/"), {"caminho": ""})

    def test_cancelamento_no_zenity_com_aviso_benigno_nao_e_erro(self):
        cancelado = mock.Mock(returncode=1, stdout="", stderr="Gtk-Message: Failed to load module \"x\"\n")
        with mock.patch.object(seletor_pasta, "_comando", return_value=(["zenity"], None)), \
                mock.patch.object(seletor_pasta.subprocess, "run", return_value=cancelado):
            self.assertEqual(seletor_pasta.escolher("/"), {"caminho": ""})

    def test_cancelamento_no_zenity_com_aviso_de_arquivo_nao_e_erro(self):
        cancelado = mock.Mock(returncode=1, stdout="", stderr="Failed to open file /tmp/x\n")
        with mock.patch.object(seletor_pasta, "_comando", return_value=(["zenity"], None)), \
                mock.patch.object(seletor_pasta.subprocess, "run", return_value=cancelado):
            self.assertEqual(seletor_pasta.escolher("/"), {"caminho": ""})

    def test_cancelamento_no_kdialog_com_aviso_benigno_nao_e_erro(self):
        aviso = "qt.qpa.wayland: Wayland does not support QWindow::requestActivate()\n"
        cancelado = mock.Mock(returncode=1, stdout="", stderr=aviso)
        with mock.patch.object(seletor_pasta, "_comando", return_value=(["kdialog"], None)), \
                mock.patch.object(seletor_pasta.subprocess, "run", return_value=cancelado):
            self.assertEqual(seletor_pasta.escolher("/"), {"caminho": ""})

    def test_codigo_diferente_de_1_no_zenity_levanta_value_error(self):
        falha = mock.Mock(returncode=2, stdout="", stderr="")
        with mock.patch.object(seletor_pasta, "_comando", return_value=(["zenity"], None)), \
                mock.patch.object(seletor_pasta.subprocess, "run", return_value=falha):
            with self.assertRaises(ValueError):
                seletor_pasta.escolher("/")

    def test_erro_no_kdialog_levanta_value_error(self):
        falha = mock.Mock(returncode=1, stdout="", stderr="sem display")
        with mock.patch.object(seletor_pasta, "_comando", return_value=(["kdialog"], None)), \
                mock.patch.object(seletor_pasta.subprocess, "run", return_value=falha):
            with self.assertRaisesRegex(ValueError, "sem display"):
                seletor_pasta.escolher("/")

    def test_pasta_inicial_cai_para_a_do_ultimo_projeto(self):
        pai = Path(tempfile.mkdtemp())
        (pai / "proj").mkdir()
        projetos.salvar({"nome": "ultimo", "caminho": str(pai / "proj")})
        self.assertEqual(seletor_pasta._pasta_inicial("/nao/existe"), str(pai))
        self.assertEqual(seletor_pasta._pasta_inicial(str(pai)), str(pai))

    def test_saida_do_seletor(self):
        resposta = mock.Mock(returncode=0, stdout=str(Path("/escolhida")) + "\n", stderr="")
        with mock.patch.object(seletor_pasta.subprocess, "run", return_value=resposta):
            self.assertEqual(seletor_pasta.escolher("/"), {"caminho": str(Path("/escolhida"))})
        falha = mock.Mock(returncode=1, stdout="", stderr="linha 1\nsem display")
        with mock.patch.object(seletor_pasta.subprocess, "run", return_value=falha):
            with self.assertRaisesRegex(ValueError, "sem display"):
                seletor_pasta.escolher("/")


if __name__ == "__main__":
    unittest.main()

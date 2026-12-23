import subprocess
import unittest
from unittest.mock import patch

import apoio
from orquestra import ambiente, processos, projetos
from orquestra.api import Requisicao, criar_roteador


class TesteAmbiente(unittest.TestCase):
    def test_diagnostico_separa_perfis_e_omite_dados_da_cli(self):
        rota, parametros = criar_roteador().encontrar("POST", "/api/projetos/piloto/diagnostico")
        projeto = dict(repositorio="gitirana/buffd", caminho=".")
        respostas = {"gh": "segredo", "git": "true", "claude": '{"loggedIn": true, "email": "segredo"}'}
        with (patch.object(projetos, "obter", return_value=projeto),
              patch.object(processos, "existe", side_effect=lambda nome: nome != "flutter"),
              patch.object(ambiente, "_consultar", side_effect=lambda cmd, *args: respostas.get(cmd[0]))):
            itens = rota(Requisicao(), *parametros)
            self.assertNotIn("segredo", str(itens))
            avisos = {i["nome"]: i["aviso"] for i in itens}
            self.assertEqual({k for k, v in avisos.items() if v}, {"codex", "flutter"})
            ambiente.exigir_agentes()
            with self.assertRaisesRegex(ambiente.Indisponivel, "codex login"):
                ambiente.exigir_agentes(True)
            projeto["repositorio"] = "dono/outro"
            self.assertNotIn("dart", [i["nome"] for i in ambiente.diagnosticar(projeto)])

    def test_sessao_invalida_ou_timeout(self):
        with patch.object(processos, "existe", return_value=True):
            for texto in ('{"loggedIn": false}', '[]', 'segredo', '{"loggedIn": "true"}'):
                with patch.object(ambiente, "_consultar", return_value=texto):
                    with self.assertRaisesRegex(ambiente.Indisponivel, "claude auth"):
                        ambiente.exigir_agentes()
            with patch.object(processos, "rodar", side_effect=subprocess.TimeoutExpired("cli", 6)):
                self.assertIn("codex login", ambiente.impedimento("codex"))

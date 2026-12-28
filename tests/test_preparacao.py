import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import apoio

from orquestra import armazenamento, erros, planos, preparacao, projetos, servidor
from orquestra.api import Requisicao


def _chamar(metodo, caminho, corpo=None):
    tratar, grupos = servidor.ROTEADOR.encontrar(metodo, caminho)
    return tratar(Requisicao(corpo or {}), *grupos)


class _ProvedorTimeout:
    def __init__(self, dono="tau"):
        self.chamadas_criar = 0
        self.dono = dono

    def criar(self, conta, repositorio, visibilidade):
        self.chamadas_criar += 1
        raise TimeoutError("rede caiu após criar remoto")

    def consultar(self, conta, repositorio):
        return {"dono": self.dono, "repositorio": repositorio, "id_remoto": "gh-9876"}


class TestePreparacao(unittest.TestCase):
    def setUp(self):
        pasta_dados = tempfile.TemporaryDirectory()
        self.addCleanup(pasta_dados.cleanup)
        ambiente = mock.patch.dict(os.environ, {"ORQUESTRA_DADOS": pasta_dados.name})
        ambiente.start()
        self.addCleanup(ambiente.stop)

    def test_p07_previa_detecta_colisao_symlink_e_nao_vaza_privado(self):
        plano = planos.salvar({
            "nome": "App M3",
            "perfil": "servico",
            "ficha": {"objetivo": "API segura"},
            "notas_privadas": "SEGREDO_PRIVADO_M3",
        })
        with tempfile.TemporaryDirectory() as pasta:
            readme = Path(pasta) / "README.md"
            readme.write_text("# Conteúdo original do usuário\n", encoding="utf-8")
            fora = tempfile.NamedTemporaryFile(delete=False)
            fora.write(b"SEGREDO_FORA")
            fora.close()
            self.addCleanup(lambda: os.path.exists(fora.name) and os.unlink(fora.name))
            os.symlink(fora.name, os.path.join(pasta, "AGENTS.md"))

            preparacao.configurar(plano["id"], {"caminho": pasta})
            prev = preparacao.previa(plano["id"])
            por_caminho = {a["caminho"]: a for a in prev["arquivos"]}
            self.assertEqual(por_caminho["README.md"]["acao"], "preservar")
            self.assertEqual(por_caminho["AGENTS.md"]["acao"], "bloqueado")
            self.assertEqual(por_caminho[".env.example"]["acao"], "criar")
            self.assertNotIn("SEGREDO_PRIVADO_M3", str(prev))

    def test_p08_cenario_k_negar_remoto_continua_local_sem_pedir_de_novo(self):
        plano = planos.salvar({"nome": "Só Local M3"})
        preparacao.configurar(plano["id"], {"modo": "github", "conta": "tau"})
        prev = preparacao.autorizar(plano["id"], "criar_remoto", "negada")
        self.assertEqual(prev["modo"], "local")
        self.assertFalse(prev["pedir_remoto"])

        prev2 = preparacao.configurar(plano["id"], {"modo": "github"})
        self.assertEqual(prev2["modo"], "local")
        self.assertFalse(prev2["pedir_remoto"])

    def test_p09_preparacao_local_sem_sobrescrever_e_idempotente(self):
        plano = planos.salvar({"nome": "Faltantes M3", "respostas": {"revisao": "Sim, revisão cruzada"}})
        with tempfile.TemporaryDirectory() as pasta:
            readme = Path(pasta) / "README.md"
            readme.write_text("MEU README EXISTENTE\n", encoding="utf-8")
            preparacao.configurar(plano["id"], {"caminho": pasta})

            sim = preparacao.executar_local(plano["id"], request_id="sim-1", simular=True)
            self.assertEqual(sim["status"], "simulada")
            self.assertFalse((Path(pasta) / "scripts/ia/rotas.json").exists())

            with self.assertRaises(erros.Conflito):
                preparacao.executar_local(plano["id"], request_id="sem-aut")

            preparacao.autorizar(plano["id"], "escrita_local", "concedida")
            res1 = preparacao.executar_local(plano["id"], request_id="exec-1")
            self.assertEqual(res1["status"], "concluida")
            self.assertIn("README.md", res1["preservados"])
            self.assertIn("scripts/ia/rotas.json", res1["criados"])
            self.assertEqual(readme.read_text(encoding="utf-8"), "MEU README EXISTENTE\n")
            self.assertTrue((Path(pasta) / "scripts/ia/rotas.json").is_file())

            res2 = preparacao.executar_local(plano["id"], request_id="exec-1")
            self.assertTrue(res2["idempotente"])

    def test_arquivos_criados_pela_preparacao_nao_aparecem_como_colisao(self):
        plano = planos.salvar({"nome": "Recem criado"})
        with tempfile.TemporaryDirectory() as pasta:
            preparacao.configurar(plano["id"], {"caminho": pasta})
            preparacao.autorizar(plano["id"], "escrita_local", "concedida")
            resultado = preparacao.executar_local(plano["id"], request_id="novo-1")
            acoes = {a["caminho"]: a["acao"] for a in resultado["previa"]["arquivos"]}
            for caminho in resultado["criados"]:
                self.assertEqual(acoes[caminho], "criado")
            self.assertEqual(resultado["previa"]["resumo"]["criados"], len(resultado["criados"]))
            self.assertEqual(resultado["previa"]["resumo"]["preservar"], 0)

    def test_p09_recusa_pasta_protegida_configurada(self):
        plano = planos.salvar({"nome": "Protegida"})
        with tempfile.TemporaryDirectory() as pasta:
            armazenamento.gravar_json("pastas_protegidas.json", [pasta])
            preparacao.configurar(plano["id"], {"caminho": pasta})
            preparacao.autorizar(plano["id"], "escrita_local", "concedida")
            with self.assertRaises(erros.Conflito):
                preparacao.executar_local(plano["id"], request_id="prot-1")

    def test_p09_sem_configuracao_nenhuma_pasta_alem_dos_dados_e_protegida(self):
        plano = planos.salvar({"nome": "Livre"})
        with tempfile.TemporaryDirectory() as pasta:
            (Path(pasta) / "projeto-exemplo").mkdir()
            (Path(pasta) / "projeto-exemplo/piloto.py").write_text("# piloto\n", encoding="utf-8")
            preparacao.configurar(plano["id"], {"caminho": pasta})
            preparacao.autorizar(plano["id"], "escrita_local", "concedida")
            resultado = preparacao.executar_local(plano["id"], request_id="livre-1")
            self.assertTrue(resultado["criados"])

    def test_p10_p11_cenario_l_timeout_reconciliacao_e_vinculacao(self):
        plano = planos.salvar({"nome": "Remoto L"})
        with tempfile.TemporaryDirectory() as pasta:
            preparacao.configurar(plano["id"], {"modo": "github", "caminho": pasta, "conta": "tau", "repositorio": "remoto-l"})
            preparacao.autorizar(plano["id"], "escrita_local", "concedida")
            preparacao.autorizar(plano["id"], "criar_remoto", "concedida")
            preparacao.executar_local(plano["id"], request_id="loc-1")

            provedor = _ProvedorTimeout(dono="tau")
            res_timeout = preparacao.preparar_remoto(plano["id"], request_id="rem-1", provedor=provedor)
            self.assertEqual(res_timeout["status"], "pendente_reconciliacao")
            self.assertEqual(provedor.chamadas_criar, 1)

            with self.assertRaises(erros.Conflito):
                preparacao.preparar_remoto(plano["id"], request_id="rem-2", provedor=provedor)
            self.assertEqual(provedor.chamadas_criar, 1)

            with self.assertRaises(erros.Conflito):
                preparacao.vincular_preparado(plano["id"])

            provedor_errado = _ProvedorTimeout(dono="outro-dono")
            with self.assertRaises(erros.Conflito):
                preparacao.reconciliar_remoto(plano["id"], provedor=provedor_errado)

            reconciliado = preparacao.reconciliar_remoto(plano["id"], provedor=provedor)
            self.assertEqual(reconciliado["remoto"]["status"], "criado")
            self.assertEqual(reconciliado["remoto"]["id_remoto"], "gh-9876")
            self.assertTrue(reconciliado["remoto"]["reconciliado"])

            vinculado = preparacao.vincular_preparado(plano["id"])
            self.assertEqual(vinculado["id"], plano["id"])
            self.assertEqual(vinculado["repositorio"], "tau/remoto-l")
            self.assertEqual(vinculado["rotas"], "scripts/ia/rotas.json")
            self.assertIsNotNone(projetos.obter(plano["id"]))
            self.assertIsNone(planos.obter(plano["id"]))

    def test_rotas_http_preparacao_completas(self):
        plano = _chamar("POST", "/api/planos", {"nome": "HTTP M3"})
        with tempfile.TemporaryDirectory() as pasta:
            prev = _chamar("GET", f"/api/planos/{plano['id']}/preparacao")
            self.assertEqual(prev["modo"], "local")
            _chamar("PUT", f"/api/planos/{plano['id']}/preparacao", {"modo": "github", "caminho": pasta, "conta": "tau"})
            _chamar("POST", f"/api/planos/{plano['id']}/preparacao/autorizar", {"escopo": "escrita_local", "decisao": "concedida"})
            _chamar("POST", f"/api/planos/{plano['id']}/preparacao/autorizar", {"escopo": "criar_remoto", "decisao": "concedida"})
            _chamar("POST", f"/api/planos/{plano['id']}/preparacao/local", {"request_id": "http-loc"})
            rem = _chamar("POST", f"/api/planos/{plano['id']}/preparacao/remoto", {"request_id": "http-rem", "simular_timeout": True})
            self.assertEqual(rem["status"], "pendente_reconciliacao")
            rec = _chamar("POST", f"/api/planos/{plano['id']}/preparacao/reconciliar", {})
            self.assertEqual(rec["remoto"]["status"], "criado")
            vinc = _chamar("POST", f"/api/planos/{plano['id']}/preparacao/vincular", {})
            self.assertEqual(vinc["id"], plano["id"])


if __name__ == "__main__":
    unittest.main()

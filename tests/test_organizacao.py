import os
import tempfile
import unittest
from unittest import mock

import apoio

from orquestra import erros, organizacao, planos, servidor
from orquestra.api import Requisicao


def _chamar(metodo, caminho, corpo=None):
    tratar, grupos = servidor.ROTEADOR.encontrar(metodo, caminho)
    return tratar(Requisicao(corpo or {}), *grupos)


class TesteOrganizacao(unittest.TestCase):
    def setUp(self):
        pasta_dados = tempfile.TemporaryDirectory()
        self.addCleanup(pasta_dados.cleanup)
        ambiente = mock.patch.dict(os.environ, {"ORQUESTRA_DADOS": pasta_dados.name})
        ambiente.start()
        self.addCleanup(ambiente.stop)

    def test_p12_gerar_marcos_e_cobertura_completa(self):
        plano = planos.salvar({
            "nome": "Organizador M4",
            "ficha": {"objetivo": "Decompor escopo", "escopo_v1": ["Requisito A", "Requisito B"]},
            "respostas": {"revisao": "Sim, revisão cruzada"},
        })
        org = organizacao.gerar(plano["id"])
        self.assertGreaterEqual(len(org["marcos"]), 2)
        self.assertEqual(len(org["tarefas"]), 3)
        self.assertTrue(org["validacao"]["valido"])
        self.assertEqual(org["validacao"]["descobertos"], [])

        editado = organizacao.atualizar(plano["id"], {
            "operacao": "adicionar_tarefa",
            "tarefa": {"titulo": "Tarefa extra", "requisitos": []},
        })
        self.assertEqual(len(editado["tarefas"]), 4)
        preservado = organizacao.gerar(plano["id"], forcar=False)
        self.assertEqual(len(preservado["tarefas"]), 4)

    def test_p13_cenario_m_ciclo_preserva_ultima_configuracao_valida(self):
        plano = planos.salvar({
            "nome": "Ciclo M",
            "ficha": {"escopo_v1": ["Req 1", "Req 2"]},
        })
        org = organizacao.gerar(plano["id"])
        self.assertEqual(org["tarefas"][1]["depende"], ["T1"])

        with self.assertRaises(erros.Conflito) as ctx:
            organizacao.atualizar(plano["id"], {
                "operacao": "editar_dependencias",
                "tarefa_id": "T1",
                "depende": ["T2"],
            })
        self.assertIn("T1 -> T2 -> T1", str(ctx.exception))

        recarregado = organizacao.obter(plano["id"])
        self.assertEqual(recarregado["tarefas"][0]["depende"], [])
        self.assertEqual(recarregado["tarefas"][1]["depende"], ["T1"])
        self.assertTrue(recarregado["validacao"]["valido"])

    def test_p13_cobertura_com_adiamento_justificado(self):
        plano = planos.salvar({
            "nome": "Cobertura M4",
            "ficha": {"escopo_v1": ["Req 1", "Req 2"]},
        })
        organizacao.gerar(plano["id"])
        sem_t2 = organizacao.atualizar(plano["id"], {"operacao": "remover_tarefa", "tarefa_id": "T2"})
        self.assertEqual(sem_t2["validacao"]["descobertos"], ["Req 2"])
        self.assertFalse(sem_t2["validacao"]["valido"])

        adiado = organizacao.atualizar(plano["id"], {
            "operacao": "adiar_requisito",
            "requisito": "Req 2",
            "justificativa": "Fica para v2 após validação inicial",
        })
        self.assertEqual(adiado["validacao"]["descobertos"], [])
        self.assertTrue(adiado["validacao"]["valido"])

    def test_p14_p15_simular_e_sincronizar_sem_duplicatas(self):
        plano = planos.salvar({
            "nome": "Sync M4",
            "ficha": {"escopo_v1": ["Req 1", "Req 2"]},
        })
        organizacao.gerar(plano["id"])
        sim = organizacao.simular(plano["id"])
        self.assertEqual(sim["chamadas_ia"], 0)
        self.assertEqual(sim["ordem_topologica"], ["T1", "T2"])

        with self.assertRaises(erros.Conflito):
            organizacao.sincronizar(plano["id"], autorizado=False)

        s1 = organizacao.sincronizar(plano["id"], autorizado=True, destino="local")
        self.assertEqual(s1["criadas"], 2)
        self.assertEqual(s1["duplicatas"], 0)

        s2 = organizacao.sincronizar(plano["id"], autorizado=True, destino="local")
        self.assertEqual(s2["criadas"], 0)
        self.assertEqual(s2["existentes"], 2)
        self.assertEqual(s2["duplicatas"], 0)

    def test_rotas_http_organizacao(self):
        plano = _chamar("POST", "/api/planos", {"nome": "HTTP M4", "ficha": {"escopo_v1": ["R1", "R2"]}})
        org = _chamar("POST", f"/api/planos/{plano['id']}/organizacao/gerar", {})
        self.assertEqual(len(org["tarefas"]), 2)
        reord = _chamar("PUT", f"/api/planos/{plano['id']}/organizacao", {"operacao": "reordenar_tarefa", "tarefa_id": "T1", "direcao": "descer"})
        self.assertEqual([t["id"] for t in reord["tarefas"]], ["T2", "T1"])
        sim = _chamar("POST", f"/api/planos/{plano['id']}/organizacao/simular", {})
        self.assertEqual(sim["chamadas_ia"], 0)
        sinc = _chamar("POST", f"/api/planos/{plano['id']}/organizacao/sincronizar", {"autorizado": True})
        self.assertEqual(sinc["criadas"], 2)
        self.assertEqual(sinc["duplicatas"], 0)


if __name__ == "__main__":
    unittest.main()

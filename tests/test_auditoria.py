import json
import os
import tempfile
import unittest
from unittest.mock import patch

import apoio

from orquestra import auditoria, erros, execucoes
from orquestra.execucoes import diario
from orquestra.execucoes.auditoria import preparar_execucao
from orquestra.motor import executores


def diff(nome, texto):
    return f"diff --git a/{nome} b/{nome}\n--- a/{nome}\n+++ b/{nome}\n@@ -1 +1 @@\n-antes\n+{texto}\n"


def resposta(decisao="aprovada"):
    achados = [{"arquivo": "a", "linha": 1, "problema": "Teste"}] if decisao == "corrigir" else []
    return json.dumps({"versao": "1", "decisao": decisao, "motivo": "Teste", "achados": achados})


class TesteAuditoria(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.projeto = {"id": "piloto", "repositorio": "dono/repo", "caminho": pasta.name}
        self.pr = {"number": 96, "state": "OPEN", "title": "Perfil", "url": "https://github.com/dono/repo/pull/96",
                   "headRefOid": "a" * 40, "baseRefOid": "b" * 40, "changedFiles": 2, "additions": 2, "deletions": 2}
        self.diff = diff("a", "á" * 12000) + diff("b", "!{literal}" + "x" * 22000)
        for contexto in (patch("orquestra.ambiente.exigir_agentes"),
                         patch.dict(os.environ, {"ORQUESTRA_DADOS": pasta.name}),
                         patch.object(auditoria.gh, "consultar", return_value=self.pr),
                         patch.object(auditoria, "_baixar", return_value=self.diff)):
            contexto.start()
            self.addCleanup(contexto.stop)
        self.plano = auditoria.preparar(self.projeto, 96)
        self.pedido = {**self.plano.alvo, "partes": [1, 2], "modelo": "sonnet"}

    def rodar(self, respostas, **campos):
        with patch.object(executores, "rodar", side_effect=respostas) as agente:
            item = execucoes.iniciar_auditoria(self.projeto, self.plano, self.pedido | campos)
            final = apoio.esperar(execucoes.detalhe, item["id"])
            return final, agente.call_count

    def test_bloqueio_local_nao_gasta_chamada(self):
        from orquestra import ambiente

        with patch.object(ambiente, "exigir_agentes", side_effect=ambiente.Indisponivel("Confira o login")):
            final, chamadas = self.rodar([])
        self.assertEqual(chamadas, 0)
        self.assertEqual(diario.orcamento("piloto")["claude"], 0)
        self.assertEqual(final["auditoria"]["revisao"]["decisao"], "bloqueada")

    def test_orcamento_esgotado_permite_retomar_sem_repetir(self):
        diario.orcamento("piloto", definir=True, limite=1)
        inicial, chamadas = self.rodar([resposta()])
        self.assertEqual(chamadas, 1)
        self.assertTrue(inicial["uso"]["limite_atingido"])
        self.assertEqual(inicial["status"], "pendente")
        diario.orcamento("piloto", definir=True, limite=2)
        final, chamadas = self.rodar([resposta()], partes=[2], origem=inicial["id"])
        self.assertEqual((final["status"], chamadas), ("ok", 1))
        self.assertEqual(diario.orcamento("piloto")["claude"], 2)

    def test_fila_limitada_cancela_e_preserva_ordem(self):
        from threading import Event
        inicio, fim = Event(), Event()
        ordem = []

        def revisar(agente, definicao, texto, *args):
            ordem.append(texto)
            inicio.set()
            fim.wait(5)
            return resposta()

        def enviar(numero):
            plano = auditoria.Plano(dict(self.plano.alvo, numero=numero), [str(numero)])
            return execucoes.iniciar_auditoria(self.projeto, plano, dict(self.pedido, partes=[1]))["id"]

        ids = []
        with patch.object(executores, "rodar", side_effect=revisar), patch.object(auditoria, "conferir", return_value="ok"):
            try:
                ids.append(enviar(1))
                self.assertTrue(inicio.wait(3))
                for numero in (2, 3, 4):
                    ids.append(enviar(numero))
                    self.assertEqual(execucoes.detalhe(ids[-1])["status"], "na fila")
                with self.assertRaises(erros.Conflito):
                    enviar(5)
                self.assertEqual(execucoes.cancelar(ids[2])["status"], "cancelada")
                self.assertEqual(diario.orcamento("piloto")["claude"], 1)
            finally:
                fim.set()
                for identificador in ids:
                    apoio.esperar(execucoes.detalhe, identificador)
        self.assertEqual(ordem, ["1", "2", "4"])
        self.assertEqual(diario.orcamento("piloto")["claude"], 3)

    def test_diff_literal_e_limite_por_bytes(self):
        self.assertEqual(len(self.plano.partes), 2)
        self.assertIn("!{literal}", self.plano.partes[1])
        self.assertEqual("".join(auditoria.dividir(self.diff)), self.diff)
        grande = diff("a", "\n+".join(str(i) * 20 for i in range(2000)))
        partes = list(auditoria.dividir(grande))
        self.assertGreater(len(partes), 1)
        self.assertTrue(all(len(parte.encode()) <= 40000 for parte in partes))
        self.assertEqual(sum(p.count("\n+") for p in partes), grande.count("\n+"))

    def test_diff_truncado_binario_e_divergente(self):
        for texto in ("", self.diff[:100], self.diff + "Binary files a/x and b/x differ\n", diff("a", "x")):
            with self.subTest(tamanho=len(texto)), self.assertRaises(ValueError):
                auditoria._validar(texto, self.pr)

    def test_recusa_pedido_divergente_antes_de_disparar(self):
        for campos in ({"partes": []}, {"partes": [True]}, {"partes": [2, 2]}, {"partes": [3]},
                       {"modelo": "x"}, {"sha": "x"}, {"assinatura": "x"}, {"base": "x"}, {"repositorio": "outro"}):
            with self.subTest(campos=campos), self.assertRaises(ValueError):
                preparar_execucao(self.projeto, self.plano, self.pedido | campos)

    def test_retomada_reaproveita_apenas_partes_da_mesma_versao_e_modelo(self):
        primeiro, chamadas = self.rodar([resposta()], partes=[1])
        self.assertEqual(chamadas, 1)
        self.assertEqual(primeiro["status"], "pendente")
        self.assertEqual(primeiro["auditoria"]["revisao"]["decisao"], "parcial")
        segundo, chamadas = self.rodar([resposta()], partes=[2], origem=primeiro["id"])
        self.assertEqual(chamadas, 1)
        self.assertEqual(segundo["status"], "ok")
        self.assertEqual(segundo["auditoria"]["revisao"]["decisao"], "aprovada")
        for campos in ({"modelo": "haiku"}, {"partes": [1]}):
            with self.assertRaises(erros.Conflito):
                self.rodar([], origem=primeiro["id"], **campos)
        self.plano.alvo["sha"] = "c" * 40
        with self.assertRaises(erros.Conflito):
            self.rodar([], partes=[2], origem=primeiro["id"], sha="c" * 40)

    def test_recupera_diario_apos_queda_sem_reenviar_parte(self):
        item = preparar_execucao(self.projeto, self.plano, self.pedido)
        item.auditoria["resultados"]["1"] = json.loads(resposta("corrigir"))
        diario.iniciar(item)
        pedido = dict(origem=item.id, partes=[2])
        for valor in (False, "true", 1):
            with self.assertRaises(erros.Conflito):
                self.rodar([], confirmou_parada=valor, **pedido)
        with self.assertRaises(erros.Conflito):
            self.rodar([], confirmou_parada=True, modelo="haiku", **pedido)
        with self.assertRaises(ValueError):
            self.rodar([], confirmou_parada=True, partes=[], origem=item.id)
        final, chamadas = self.rodar([resposta()], confirmou_parada=True, **pedido)
        self.assertEqual(chamadas, 1)
        self.assertEqual(final["auditoria"]["revisao"]["decisao"], "corrigir")
        with self.assertRaises(erros.Conflito):
            self.rodar([], confirmou_parada=True, **pedido)

    def test_queda_antes_da_conclusao_reconfere_github_sem_modelo(self):
        item = preparar_execucao(self.projeto, self.plano, self.pedido)
        item.auditoria["resultados"] = {str(i): json.loads(resposta()) for i in (1, 2)}
        diario.iniciar(item)
        self.pr["baseRefOid"] = "d" * 40
        final, chamadas = self.rodar([], origem=item.id, confirmou_parada=True, partes=[])
        self.assertEqual(chamadas, 0)
        self.assertEqual(final["auditoria"]["revisao"]["decisao"], "desatualizada")

    def test_ultimo_lote_nao_apaga_achados(self):
        final, chamadas = self.rodar([resposta("corrigir"), resposta()])
        self.assertEqual(chamadas, 2)
        self.assertEqual(final["status"], "pendente")
        revisao = final["auditoria"]["revisao"]
        self.assertEqual(revisao["decisao"], "corrigir")
        self.assertEqual(revisao["achados"][0]["arquivo"], "a")

    def test_para_ao_bloquear_ou_receber_resposta_invalida(self):
        for bruto in ("OK", resposta("bloqueada")):
            final, chamadas = self.rodar([bruto])
            self.assertEqual(chamadas, 1)
            self.assertEqual(final["status"], "pendente")

    def test_mudanca_no_github_durante_a_revisao(self):
        def mudar(*args):
            self.pr["baseRefOid"] = "c" * 40
            return resposta()

        final, chamadas = self.rodar(mudar)
        self.assertEqual(chamadas, 1)
        self.assertEqual(final["auditoria"]["revisao"]["decisao"], "desatualizada")

    def test_diario_preserva_resultado_da_parte_sem_diff(self):
        vistos = []

        def revisar(*args):
            vistos.append(diario.pendentes(identificador=item.id)[0])
            return resposta()

        from orquestra.execucoes.auditoria import rodar_auditoria
        item = preparar_execucao(self.projeto, self.plano, self.pedido)
        diario.iniciar(item)
        with patch.object(executores, "rodar", side_effect=revisar):
            rodar_auditoria(item, self.plano)
        self.assertEqual(vistos[1]["auditoria"]["resultados"]["1"]["decisao"], "aprovada")
        self.assertNotIn("!{literal}", json.dumps(vistos))
        self.assertFalse(diario.pendentes(identificador=item.id))

    def test_sem_paralelismo_de_modelos(self):
        from threading import Event
        inicio, fim = Event(), Event()

        def aguardar(*args):
            inicio.set()
            fim.wait(5)
            return resposta()

        with patch.object(executores, "rodar", side_effect=aguardar):
            item = execucoes.iniciar_auditoria(self.projeto, self.plano, self.pedido)
            try:
                self.assertTrue(inicio.wait(3))
                with self.assertRaises(erros.Conflito):
                    execucoes.iniciar_auditoria(self.projeto, self.plano, self.pedido)
            finally:
                fim.set()
                apoio.esperar(execucoes.detalhe, item["id"])

    def test_api_orcamento_preserva_zero_e_remove_limite(self):
        from orquestra.api import Requisicao, criar_roteador
        from orquestra import projetos

        roteador = criar_roteador()
        caminho = "/api/projetos/piloto/orcamento"
        consultar, params = roteador.encontrar("GET", caminho)
        salvar, _ = roteador.encontrar("POST", caminho)
        with patch.object(projetos, "obter", return_value=self.projeto):
            self.assertIsNone(consultar(Requisicao(), *params)["limite"])
            salvar(Requisicao({"limite": 0}), *params)
            with self.assertRaises(ValueError):
                salvar(Requisicao(), *params)
            self.assertEqual(consultar(Requisicao(), *params)["limite"], 0)
            self.assertEqual(self.rodar([])[1], 0)
            salvar(Requisicao({"limite": None}), *params)
            self.assertEqual(self.rodar([resposta()], partes=[1])[1], 1)

    def test_api_reconstroi_prompt_e_verifica_versao(self):
        from orquestra.api import Requisicao, criar_roteador
        from orquestra import projetos

        roteador = criar_roteador()
        caminho = "/api/projetos/piloto/prs/96/auditoria"
        previa, params = roteador.encontrar("GET", caminho)
        enviar, _ = roteador.encontrar("POST", caminho)
        with patch.object(projetos, "obter", return_value=self.projeto), patch.object(
                executores, "rodar", return_value=resposta()) as agente:
            dados = previa(Requisicao(), *params)
            agente.assert_not_called()
            pedido = dados["alvo"] | {"modelo": "haiku", "partes": [2], "prompt": "outro"}
            item = enviar(Requisicao(pedido), *params)
            final = apoio.esperar(execucoes.detalhe, item["id"])
            self.assertEqual(final["status"], "pendente")
            self.assertEqual(agente.call_args.args[2], dados["partes"][1])
            self.pr["headRefOid"] = "d" * 40
            with self.assertRaises(erros.Conflito):
                enviar(Requisicao(pedido), *params)
            agente.assert_called_once()

import http.client
import io
import json
import tempfile
import threading
import unittest
from unittest import mock

import apoio

from orquestra import agentes, gh, github, projetos, servidor


class ConexaoEmMemoria:
    def __init__(self):
        self.entrada = io.BytesIO()
        self.saida = io.BytesIO()

    def makefile(self, modo, *args):
        return self.entrada if modo == "rb" else self.saida

    def sendall(self, dados):
        self.saida.write(dados)

    def pedir(self, metodo, caminho, cabecalhos, dados):
        corpo = dados or b""
        cabecalhos["Content-Length"] = str(len(corpo))
        linhas = [f"{metodo} {caminho} HTTP/1.0", *(f"{k}: {v}" for k, v in cabecalhos.items()), "", ""]
        self.entrada = io.BytesIO("\r\n".join(linhas).encode() + corpo)
        servidor.Manipulador(self, ("127.0.0.1", 0), None)
        self.entrada = io.BytesIO(self.saida.getvalue())
        resposta = http.client.HTTPResponse(self)
        resposta.begin()
        return resposta, resposta.read()


class TesteServidor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            cls.http = servidor.Servidor(("127.0.0.1", 0), servidor.Manipulador)
        except PermissionError:
            cls.http = None
            return
        threading.Thread(target=cls.http.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        if cls.http is None:
            return
        cls.http.shutdown()
        cls.http.server_close()

    def pedir(self, metodo, caminho, corpo=None, token=servidor.TOKEN, host="127.0.0.1", bruto=None):
        cabecalhos = {"Host": host, servidor.CABECALHO_TOKEN: token}
        dados = bruto if bruto is not None else (json.dumps(corpo).encode() if corpo is not None else None)
        if dados is not None:
            cabecalhos["Content-Type"] = "application/json"
        if self.http is None:
            return ConexaoEmMemoria().pedir(metodo, caminho, cabecalhos, dados)
        conexao = http.client.HTTPConnection("127.0.0.1", self.http.server_address[1], timeout=10)
        conexao.request(metodo, caminho, body=dados, headers=cabecalhos)
        resposta = conexao.getresponse()
        conteudo = resposta.read()
        conexao.close()
        return resposta, conteudo

    def pedir_json(self, *argumentos, **opcoes):
        resposta, conteudo = self.pedir(*argumentos, **opcoes)
        return resposta.status, json.loads(conteudo)

    def test_pagina_inicial_recebe_o_token(self):
        resposta, conteudo = self.pedir("GET", "/")
        self.assertEqual(resposta.status, 200)
        self.assertIn(servidor.TOKEN.encode(), conteudo)
        self.assertNotIn(servidor.MARCADOR_TOKEN.encode(), conteudo)

    def test_porta_ocupada_nao_aceita_segundo_servidor(self):
        if self.http is None:
            self.skipTest("Ambiente sem permissão para abrir sockets locais")
        with self.assertRaises(OSError):
            servidor.Servidor(("127.0.0.1", self.http.server_address[1]), servidor.Manipulador)

    def test_modulos_js_saem_com_o_tipo_certo(self):
        resposta, _ = self.pedir("GET", "/web/app.js")
        self.assertEqual(resposta.status, 200)
        self.assertEqual(resposta.getheader("Content-Type"), "text/javascript; charset=utf-8")

    def test_arquivo_fora_da_pasta_web(self):
        resposta, _ = self.pedir("GET", "/web/../orquestra/servidor.py")
        self.assertEqual(resposta.status, 404)

    def test_host_desconhecido(self):
        self.assertEqual(self.pedir_json("GET", "/api/estado", host="evil.com")[0], 403)

    def test_token_invalido(self):
        self.assertEqual(self.pedir_json("GET", "/api/estado", token="errado")[0], 403)

    def test_rota_inexistente(self):
        self.assertEqual(self.pedir_json("GET", "/api/nada"), (404, {"erro": "Rota não encontrada"}))

    def test_json_invalido(self):
        self.assertEqual(self.pedir_json("POST", "/api/projetos", bruto=b"{x"), (400, {"erro": "JSON inválido"}))

    def test_campo_obrigatorio_e_validacao(self):
        status, dados = self.pedir_json("POST", "/api/projetos", corpo={"nome": ""})
        self.assertEqual(status, 400)
        self.assertIn("obrigatórios", dados["erro"])

    def test_projeto_inexistente(self):
        self.assertEqual(self.pedir_json("GET", "/api/projetos/naoexiste/fluxo"), (404, {"erro": "Projeto não encontrado"}))

    def test_execucao_inexistente_e_cancelamento_sem_execucao(self):
        self.assertEqual(self.pedir_json("GET", "/api/execucoes/naoexiste")[0], 404)
        self.assertEqual(self.pedir_json("POST", "/api/execucoes/naoexiste/cancelar")[0], 409)

    def test_ciclo_de_projeto(self):
        status, projeto = self.pedir_json("POST", "/api/projetos", corpo={"nome": "http", "caminho": tempfile.mkdtemp()})
        self.assertEqual(status, 200)
        status, estado = self.pedir_json("GET", "/api/estado")
        self.assertIn(projeto["id"], [p["id"] for p in estado["projetos"]])
        self.assertEqual(self.pedir_json("DELETE", f"/api/projetos/{projeto['id']}"), (200, {"ok": True}))
        self.assertIsNone(projetos.obter(projeto["id"]))

    def test_erro_do_github_vira_502(self):
        projeto = projetos.salvar({"nome": "gh", "caminho": tempfile.mkdtemp(), "repositorio": "dono/http-gh"})

        def falhar(*argumentos, **opcoes):
            raise gh.ErroGitHub("sem login")

        with mock.patch.object(github, "painel", falhar):
            self.assertEqual(self.pedir_json("GET", f"/api/projetos/{projeto['id']}/github"), (502, {"erro": "sem login"}))

    def test_erro_inesperado_vira_500(self):
        with mock.patch.object(projetos, "listar", side_effect=RuntimeError("quebrou")):
            self.assertEqual(self.pedir_json("GET", "/api/estado"), (500, {"erro": "RuntimeError: quebrou"}))

    def test_resposta_nao_serializavel_vira_500(self):
        with mock.patch.object(agentes, "listar", return_value={"x": object()}):
            status, corpo = self.pedir_json("GET", "/api/estado")
        self.assertEqual(status, 500)
        self.assertTrue(corpo["erro"].startswith("TypeError"))

    def test_editar_registro_removido_do_cerebro(self):
        projeto = projetos.salvar({"nome": "cerebro-http", "caminho": tempfile.mkdtemp()})
        corpo = {"id": "sumiu", "tipo": "decisao", "titulo": "x"}
        self.assertEqual(self.pedir_json("POST", f"/api/projetos/{projeto['id']}/cerebro", corpo=corpo)[0], 404)


if __name__ == "__main__":
    unittest.main()

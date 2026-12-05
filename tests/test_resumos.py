import sys
import tempfile
import unittest
from unittest import mock

from apoio import agente_falso, esperar, esperar_linha

from orquestra import agentes, erros, execucoes, projetos, resumos, servidor
from orquestra.api import Requisicao
from orquestra.api.execucoes import prompt_completo

BLOCO = '```resumo\n{"feito": ["Corrigi o login", "Corrigi o login"], "arquivos": "a.py\\nb.py", "pendencias": [], "aprendizados": ["Use o cache"]}\n```'


def execucao(projeto, identificador, numero=None, titulo="t", fim=1.0):
    return {"id": identificador, "projeto": projeto, "titulo": titulo, "alvo": {"numero": numero} if numero else {},
            "status": "ok", "agente": "claude:sonnet", "fim": fim}



def chamar(metodo, caminho, corpo=None, consulta=None):
    tratar, grupos = servidor.ROTEADOR.encontrar(metodo, caminho)
    return tratar(Requisicao(corpo or {}, consulta or {}), *grupos)


class TesteExtracao(unittest.TestCase):
    def test_le_o_ultimo_bloco_do_agente_e_normaliza(self):
        linhas = ["```resumo", '{"feito": ["antigo"]}', "```", *BLOCO.splitlines()]
        resumo = resumos.extrair_do_agente(linhas)
        self.assertEqual(resumo["feito"], ["Corrigi o login"])
        self.assertEqual(resumo["arquivos"], ["a.py", "b.py"])
        self.assertEqual(resumo["aprendizados"], ["Use o cache"])

    def test_bloco_invalido_ou_ausente(self):
        self.assertIsNone(resumos.extrair_do_agente(["```resumo", "{quebrado", "```"]))
        self.assertIsNone(resumos.extrair_do_agente(["```resumo", "[1, 2]", "```"]))
        self.assertIsNone(resumos.extrair_do_agente(["texto solto"]))

    def test_deduz_do_log_sem_os_marcadores_do_orquestra(self):
        linhas = ["▶ claude:sonnet", "⚙ Edit web/app.js", "⚙ Read web/x.js", "Ajustei o botão.", "⚙ Write docs/a.md", "■ fim (success)"]
        resumo = resumos.deduzir_do_log(linhas)
        self.assertEqual(resumo["arquivos"], ["web/app.js", "docs/a.md"])
        self.assertEqual(resumo["feito"], ["Ajustei o botão."])

    def test_limita_itens_e_tamanho(self):
        resumo = resumos.extrair_do_agente(["```resumo", '{"feito": ["' + "x" * 900 + '", "a", "b", "c", "d", "e"]}', "```"])
        self.assertEqual(len(resumo["feito"]), resumos.LIMITE_ITENS)
        self.assertEqual(len(resumo["feito"][0]), resumos.LIMITE_CARACTERES)

class TesteArmazenamento(unittest.TestCase):
    def test_registrar_editar_e_reescrever_a_mesma_execucao(self):
        resumos.registrar(execucao("res1", "e1"), BLOCO.splitlines())
        self.assertEqual(resumos.obter("res1", "e1")["origem"], "agente")
        editado = resumos.editar("res1", "e1", {"pendencias": "Falta teste\n\nFalta doc"})
        self.assertEqual((editado["origem"], editado["pendencias"], editado["feito"]), ("editado", ["Falta teste", "Falta doc"], ["Corrigi o login"]))
        resumos.registrar(execucao("res1", "e1"), ["outro texto"])
        self.assertEqual(len(resumos.listar("res1")), 1)
        with self.assertRaises(ValueError):
            resumos.editar("res1", "inexistente", {})
        resumos.remover_tudo("res1")
        self.assertEqual(resumos.listar("res1"), [])

    def test_contexto_prioriza_o_alvo_e_ignora_resumos_vazios(self):
        resumos.registrar(execucao("res2", "a", numero=7, titulo="Da issue 7", fim=1), BLOCO.splitlines())
        resumos.registrar(execucao("res2", "b", numero=8, titulo="Da issue 8", fim=2), BLOCO.splitlines())
        resumos.registrar(execucao("res2", "c", titulo="Vazio", fim=3), [])
        texto = resumos.contexto("res2", 7, limite=1)
        self.assertIn("Da issue 7 · ok · claude:sonnet · exec:a", texto)
        self.assertIn("O que foi feito: Corrigi o login", texto)
        self.assertNotIn("Da issue 8", texto)
        self.assertNotIn("Vazio", resumos.contexto("res2"))
        self.assertEqual(resumos.contexto("semresumos"), "")


class TesteIntegracao(unittest.TestCase):
    def test_execucao_concluida_gera_resumo_do_agente(self):
        codigo = "import sys; sys.stdin.read(); print(%r)" % BLOCO
        agentes.salvar({"eco": agente_falso(codigo)})
        projeto = projetos.salvar({"nome": "resumo", "caminho": tempfile.mkdtemp()})
        inicio = execucoes.iniciar_agente(projeto, "t", {"numero": 3}, [("eco", "padrão")], "p", "edicao")
        esperar(execucoes.detalhe, inicio["id"])
        resumo = resumos.obter(projeto["id"], inicio["id"])
        self.assertEqual((resumo["origem"], resumo["alvo"], resumo["aprendizados"]), ("agente", {"numero": 3}, ["Use o cache"]))

    def test_prompt_so_pede_resumo_e_contextos_quando_marcados(self):
        resumos.registrar(execucao("res3", "x", numero=4), BLOCO.splitlines())
        self.assertEqual(prompt_completo("base", {}, "res3", 4), "base")
        completo = prompt_completo("base", {"resumos": True, "resumir": True}, "res3", 4)
        self.assertIn("exec:x", completo)
        self.assertTrue(completo.endswith(resumos.INSTRUCAO))

    def test_execucao_com_erro_nao_deduz_trabalho_feito(self):
        agentes.salvar({"quebra": agente_falso("import sys; sys.stdin.read(); print('mexi em tudo'); sys.exit(2)")})
        projeto = projetos.salvar({"nome": "resumo-erro", "caminho": tempfile.mkdtemp()})
        inicio = execucoes.iniciar_agente(projeto, "t", {"numero": 5}, [("quebra", "padrão")], "p", "edicao")
        esperar(execucoes.detalhe, inicio["id"])
        resumo = resumos.obter(projeto["id"], inicio["id"])
        self.assertEqual((resumo["status"], resumo["feito"]), ("erro", []))
        self.assertIn("status erro", resumo["pendencias"][0])
        self.assertEqual(resumos.contexto(projeto["id"], 5), "")

    def test_execucao_cancelada_entra_como_cancelada_e_fica_fora_do_contexto(self):
        agentes.salvar({"lento": agente_falso("import sys, time; sys.stdin.read(); print('começou', flush=True); time.sleep(30)")})
        projeto = projetos.salvar({"nome": "resumo-cancelado", "caminho": tempfile.mkdtemp()})
        inicio = execucoes.iniciar_agente(projeto, "t", {}, [("lento", "padrão")], "p", "edicao")
        esperar_linha(execucoes.detalhe, inicio["id"], "começou")
        execucoes.cancelar(inicio["id"])
        esperar(execucoes.detalhe, inicio["id"])
        resumo = resumos.obter(projeto["id"], inicio["id"])
        self.assertEqual((resumo["status"], resumo["feito"]), ("cancelada", []))
        self.assertEqual(resumos.contexto(projeto["id"]), "")

    def test_execucao_do_fluxo_nao_gera_resumo(self):
        projeto = projetos.salvar({"nome": "resumo-fluxo", "caminho": tempfile.mkdtemp()})
        inicio = execucoes.iniciar_comando(projeto, "t", [sys.executable, "-c", "print('ok')"])
        esperar(execucoes.detalhe, inicio["id"])
        self.assertEqual(resumos.listar(projeto["id"]), [])

    def test_falha_ao_gravar_o_resumo_nao_derruba_a_execucao(self):
        agentes.salvar({"eco": agente_falso("import sys; sys.stdin.read(); print('feito')")})
        projeto = projetos.salvar({"nome": "resumo-falha", "caminho": tempfile.mkdtemp()})
        with mock.patch.object(resumos, "registrar", side_effect=OSError("disco cheio")):
            inicio = execucoes.iniciar_agente(projeto, "t", {}, [("eco", "padrão")], "p", "edicao")
            final = esperar(execucoes.detalhe, inicio["id"])
        self.assertEqual(final["status"], "ok")
        self.assertIn("⚠ Resumo não gravado: disco cheio", final["linhas"])
        self.assertIn("⚠ Resumo não gravado: disco cheio", execucoes.detalhe(inicio["id"])["linhas"])


class TesteRotas(unittest.TestCase):
    def setUp(self):
        self.projeto = projetos.salvar({"nome": "resumo-rotas", "caminho": tempfile.mkdtemp()})
        self.id = self.projeto["id"]
        resumos.registrar(execucao(self.id, "r1", numero=2), BLOCO.splitlines())

    def test_listar_contexto_e_editar(self):
        self.assertEqual(chamar("GET", f"/api/projetos/{self.id}/resumos")["resumos"][0]["execucao"], "r1")
        contexto = chamar("GET", f"/api/projetos/{self.id}/resumos/contexto", consulta={"numero": ["2"]})
        self.assertIn("exec:r1", contexto["texto"])
        self.assertEqual(contexto["instrucao"], resumos.INSTRUCAO)
        editado = chamar("PUT", f"/api/projetos/{self.id}/resumos/r1", {"feito": ["Outra coisa"]})
        self.assertEqual((editado["feito"], editado["origem"]), (["Outra coisa"], "editado"))

    def test_editar_inexistente_e_corpo_invalido(self):
        with self.assertRaises(erros.NaoEncontrado):
            chamar("PUT", f"/api/projetos/{self.id}/resumos/nada", {"feito": []})
        with self.assertRaises(ValueError):
            resumos.editar(self.id, "r1", ["não é objeto"])

    def test_remover_projeto_apaga_os_resumos(self):
        chamar("DELETE", f"/api/projetos/{self.id}")
        self.assertEqual(resumos.listar(self.id), [])

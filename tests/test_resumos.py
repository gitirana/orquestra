import tempfile
import unittest

from apoio import agente_falso, esperar

from orquestra import agentes, execucoes, projetos, resumos
from orquestra.api.execucoes import prompt_completo

BLOCO = '```resumo\n{"feito": ["Corrigi o login", "Corrigi o login"], "arquivos": "a.py\\nb.py", "pendencias": [], "aprendizados": ["Use o cache"]}\n```'


def execucao(projeto, identificador, numero=None, titulo="t", fim=1.0):
    return {"id": identificador, "projeto": projeto, "titulo": titulo, "alvo": {"numero": numero} if numero else {},
            "status": "ok", "agente": "claude:sonnet", "fim": fim}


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

    def test_prompt_pede_resumo_por_padrao_e_inclui_contextos_marcados(self):
        resumos.registrar(execucao("res3", "x", numero=4), BLOCO.splitlines())
        padrao = prompt_completo("base", {}, "res3", 4)
        self.assertTrue(padrao.endswith(resumos.INSTRUCAO))
        self.assertNotIn("exec:x", padrao)
        completo = prompt_completo("base", {"resumos": True, "resumir": False}, "res3", 4)
        self.assertIn("exec:x", completo)
        self.assertNotIn(resumos.INSTRUCAO, completo)

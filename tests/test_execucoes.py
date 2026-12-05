import json
import sys
import tempfile
import unittest
from unittest import mock

from apoio import agente_falso, esperar, esperar_linha

from orquestra import armazenamento, execucoes
from orquestra.execucoes import estatisticas, executor, interpretador, modelo

LE_PROMPT = "import sys; sys.stdin.read(); "


def concluir(resumo):
    return esperar(execucoes.detalhe, resumo["id"])


class TesteCadeiaDeAgentes(unittest.TestCase):
    def setUp(self):
        armazenamento.salvar_agentes({
            "cota": agente_falso(LE_PROMPT + "print('Error: usage limit reached'); sys.exit(1)"),
            "eco": agente_falso("import sys; print('recebi', len(sys.stdin.read()))"),
            "quebra": agente_falso(LE_PROMPT + "print('erro de verdade'); sys.exit(2)"),
            "lento": agente_falso(LE_PROMPT + "import time; print('começou', flush=True); time.sleep(30)"),
        })
        self.projeto = armazenamento.salvar_projeto({"nome": "x", "caminho": tempfile.mkdtemp()})

    def iniciar(self, *cadeia, prompt="abc"):
        return execucoes.iniciar_agente(self.projeto, "t", {"numero": 1}, [(n, "padrão") for n in cadeia], prompt, "edicao")

    def test_fallback_por_cota(self):
        final = concluir(self.iniciar("cota", "eco"))
        self.assertEqual(final["status"], "ok")
        self.assertEqual(final["agente"], "eco:padrão")
        self.assertEqual([t["status"] for t in final["tentativas"]], ["pulado", "ok"])
        self.assertIn("recebi 3", final["linhas"])

    def test_erro_real_nao_passa_para_o_proximo(self):
        final = concluir(self.iniciar("quebra", "eco"))
        self.assertEqual(final["status"], "erro")
        self.assertEqual(len(final["tentativas"]), 1)

    def test_executavel_ausente_e_pulado(self):
        armazenamento.salvar_agentes({"sumido": agente_falso("") | {"comando_edicao": ["nao-existe-123"]},
                                      "eco": agente_falso("import sys; print(sys.stdin.read())")})
        final = concluir(self.iniciar("sumido", "eco", prompt="oi"))
        self.assertEqual(final["status"], "ok")
        self.assertEqual(final["tentativas"][0]["status"], "pulado")

    def test_cadeia_toda_sem_cota_termina_sem_executor(self):
        final = concluir(self.iniciar("cota"))
        self.assertEqual(final["status"], "sem executor")
        self.assertIn("✖ Nenhum agente disponível na cadeia.", final["linhas"])

    def test_cancelar_encerra_o_processo(self):
        resumo = self.iniciar("lento")
        esperar_linha(execucoes.detalhe, resumo["id"], "começou")
        execucoes.cancelar(resumo["id"])
        self.assertEqual(concluir(resumo)["status"], "cancelada")
        with self.assertRaises(ValueError):
            execucoes.cancelar(resumo["id"])

    def test_execucao_concluida_aparece_na_listagem_e_no_uso(self):
        resumo = self.iniciar("eco")
        concluir(resumo)
        self.assertIn(resumo["id"], [r["id"] for r in execucoes.listar(self.projeto["id"])])
        linhas = {linha["agente"]: linha for linha in execucoes.uso(self.projeto["id"])}
        self.assertGreaterEqual(linhas["eco:padrão"]["ok"], 1)

    def test_detalhe_de_execucao_inexistente(self):
        with self.assertRaises(ValueError):
            execucoes.detalhe("naoexiste")


class TesteComandoDoFluxo(unittest.TestCase):
    def setUp(self):
        self.projeto = armazenamento.salvar_projeto({"nome": "fluxo", "caminho": tempfile.mkdtemp()})

    def test_comando_com_sucesso(self):
        final = concluir(execucoes.iniciar_comando(self.projeto, "t", [sys.executable, "-c", "print('feito')"]))
        self.assertEqual(final["status"], "ok")
        self.assertEqual(final["agente"], "fluxo.py")
        self.assertEqual(final["linhas"][-1], "feito")

    def test_comando_com_falha(self):
        final = concluir(execucoes.iniciar_comando(self.projeto, "t", [sys.executable, "-c", "raise SystemExit(3)"]))
        self.assertEqual(final["status"], "erro")


class TesteMontagem(unittest.TestCase):
    def test_cadeia_nunca_usa_opus_como_reserva(self):
        armazenamento.salvar_agentes({"a": agente_falso("") | {"fallback": ["b:opus", "b:haiku"]},
                                      "b": agente_falso("") | {"modelos": ["haiku", "opus"]}})
        self.assertEqual(execucoes.montar_cadeia("a", None, True), [("a", "padrão"), ("b", "haiku")])
        self.assertEqual(execucoes.montar_cadeia("a", "x", False), [("a", "x")])

    def test_agente_sem_modelos_usa_o_padrao(self):
        agentes_salvos = {"a": agente_falso("") | {"fallback": ["b"]}, "b": agente_falso("") | {"modelos": []}}
        with mock.patch.object(armazenamento, "agentes", return_value=agentes_salvos):
            self.assertEqual(execucoes.montar_cadeia("a", None, True), [("a", "padrão"), ("b", "padrão")])

    def test_agente_desconhecido(self):
        with self.assertRaises(ValueError):
            execucoes.montar_cadeia("fantasma", None, True)

    def test_monta_comando_com_modelo(self):
        agente = armazenamento.AGENTES_PADRAO["codex"]
        self.assertEqual(execucoes.montar_comando(agente, "gpt-5", "leitura"),
                         ["codex", "exec", "-m", "gpt-5", "--sandbox", "read-only", "-"])
        self.assertEqual(execucoes.montar_comando(agente, "padrão", "edicao"), ["codex", "exec", "--full-auto", "-"])

    def test_sinais_de_cota(self):
        self.assertTrue(executor.sem_cota("HTTP 429 Too Many Requests"))
        self.assertTrue(executor.sem_cota("RESOURCE_EXHAUSTED"))
        self.assertFalse(executor.sem_cota("SyntaxError: invalid syntax"))


class TesteInterpretador(unittest.TestCase):
    def test_interpreta_stream_do_claude(self):
        leitura = interpretador.interpretar(json.dumps({"type": "assistant", "message": {"content": [
            {"type": "text", "text": "Olá"}, {"type": "tool_use", "name": "Bash", "input": {"command": "gh pr diff 3"}}]}}),
            "claude-stream")
        self.assertEqual(leitura.texto, "Olá\n⚙ Bash gh pr diff 3")
        leitura = interpretador.interpretar(json.dumps({"type": "result", "subtype": "success", "total_cost_usd": 0.01,
                                                        "usage": {"input_tokens": 10, "output_tokens": 5,
                                                                  "cache_read_input_tokens": 100}}), "claude-stream")
        self.assertEqual((leitura.uso["entrada"], leitura.uso["saida"], leitura.uso["cache_lido"]), (10, 5, 100))
        self.assertEqual(leitura.texto, "■ fim (success)")

    def test_resultado_com_erro_mostra_a_mensagem(self):
        leitura = interpretador.interpretar(json.dumps({"type": "result", "subtype": "error", "is_error": True,
                                                        "result": "sem permissão"}), "claude-stream")
        self.assertEqual(leitura.texto, "■ fim (error)\nsem permissão")
        self.assertTrue(leitura.uso["erro"])

    def test_linhas_que_nao_sao_eventos(self):
        self.assertEqual(interpretador.interpretar("texto puro\n", "texto").texto, "texto puro")
        self.assertEqual(interpretador.interpretar("não é json\n", "claude-stream").texto, "não é json")
        self.assertIsNone(interpretador.interpretar(json.dumps({"type": "system"}), "claude-stream").texto)


class TesteModelo(unittest.TestCase):
    def test_escrever_descarta_as_linhas_mais_antigas(self):
        execucao = modelo.Execucao({"id": "p", "caminho": "."}, "t", {}, "agente")
        with mock.patch.object(modelo, "LIMITE_LINHAS", 3):
            execucao.escrever("a\nb\nc\nd\ne")
        self.assertEqual(execucao.linhas, ["c", "d", "e"])
        self.assertEqual(execucao.proximo, 5)
        self.assertEqual(execucao.linhas_desde(4), ["e"])
        self.assertEqual(execucao.linhas_desde(0), ["c", "d", "e"])


class TesteUso(unittest.TestCase):
    def test_agrega_por_agente_e_conta_pulos(self):
        registros = [
            {"projeto": "p", "agente": "eco:padrão", "status": "ok", "inicio": 10, "fim": 15,
             "uso": {"entrada": 7, "custo": 0.5}, "tentativas": [{"agente": "cota:padrão", "status": "pulado"}]},
            {"projeto": "p", "agente": "eco:padrão", "status": "erro", "inicio": 20, "fim": 22, "uso": {"entrada": 3}},
            {"projeto": "outro", "agente": "eco:padrão", "status": "ok", "inicio": 0, "fim": 1},
        ]
        linhas = {linha["agente"]: linha for linha in estatisticas.agregar(registros, "p")}
        self.assertEqual(linhas["eco:padrão"]["execucoes"], 2)
        self.assertEqual(linhas["eco:padrão"]["ok"], 1)
        self.assertEqual(linhas["eco:padrão"]["entrada"], 10)
        self.assertEqual(linhas["eco:padrão"]["segundos"], 7)
        self.assertEqual(linhas["eco:padrão"]["custo"], 0.5)
        self.assertEqual(linhas["cota:padrão"]["pulos"], 1)


if __name__ == "__main__":
    unittest.main()

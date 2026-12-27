import json
import subprocess
import sys
import tempfile
from pathlib import Path
import unittest
from unittest import mock

from apoio import agente_falso, esperar, esperar_linha

from orquestra import agentes, cerebro, execucoes, processos, projetos
from orquestra.execucoes import estatisticas, executor, modelo
from orquestra.motor import cota, interpretador

LE_PROMPT = "import sys; sys.stdin.read(); "


def concluir(resumo):
    return esperar(execucoes.detalhe, resumo["id"])


class TesteCadeiaDeAgentes(unittest.TestCase):
    def setUp(self):
        agentes.salvar({
            "cota": agente_falso(LE_PROMPT + "print('Error: usage limit reached'); sys.exit(1)"),
            "eco": agente_falso("import sys; print('recebi', len(sys.stdin.read()))"),
            "quebra": agente_falso(LE_PROMPT + "print('erro de verdade'); sys.exit(2)"),
            "login": agente_falso(LE_PROMPT + "print('Error: not logged in'); sys.exit(1)"),
            "http429": agente_falso(LE_PROMPT + "print('HTTP 429 Too Many Requests'); sys.exit(1)"),
            "esgotada": agente_falso(LE_PROMPT + "print('RESOURCE_EXHAUSTED'); sys.exit(1)"),
            "lento": agente_falso(LE_PROMPT + "import time; print('começou', flush=True); time.sleep(30)"),
        })
        self.projeto = projetos.salvar({"nome": "x", "caminho": tempfile.mkdtemp()})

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

    def test_executavel_ausente_nao_troca_de_agente(self):
        agentes.salvar({"sumido": agente_falso("") | {"comando_edicao": ["nao-existe-123"]},
                                      "eco": agente_falso("import sys; print(sys.stdin.read())")})
        final = concluir(self.iniciar("sumido", "eco", prompt="oi"))
        self.assertEqual(final["status"], "erro")
        self.assertEqual([(t["status"], t["categoria"]) for t in final["tentativas"]], [("erro", "instalacao")])

    def test_autenticacao_nao_troca_de_agente(self):
        final = concluir(self.iniciar("login", "eco"))
        self.assertEqual(final["status"], "erro")
        self.assertEqual([(t["status"], t["categoria"]) for t in final["tentativas"]], [("erro", "autenticacao")])

    def test_http_429_da_aplicacao_nao_troca_de_agente(self):
        final = concluir(self.iniciar("http429", "eco"))
        self.assertEqual(final["status"], "erro")
        self.assertEqual([(t["status"], t["categoria"]) for t in final["tentativas"]], [("erro", "aplicacao")])

    def test_cota_confirmada_troca_de_agente(self):
        for nome in ("cota", "esgotada"):
            final = concluir(self.iniciar(nome, "eco"))
            self.assertEqual(final["status"], "ok")
            self.assertEqual((final["tentativas"][0]["status"], final["tentativas"][0]["categoria"]), ("pulado", "cota"))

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


    def test_agente_com_prompt_por_argumento(self):
        ler = ("import pathlib, sys; pedido = sys.argv[-1]; "
               "arquivo = pedido.split(' ')[3] if pedido.startswith('Leia o arquivo') else None; "
               "print('arquivo' if arquivo else 'argumento', len(pathlib.Path(arquivo).read_text(encoding='utf-8')) "
               "if arquivo else len(pedido))")
        agentes.salvar({"arg": agente_falso(ler) | {"prompt": "argumento"}})
        curto = concluir(self.iniciar("arg", prompt="abc"))
        self.assertIn("argumento 3", curto["linhas"])
        longo = concluir(self.iniciar("arg", prompt="y" * 30000))
        self.assertIn("arquivo 30000", longo["linhas"])
        self.assertEqual(list((Path(self.projeto["caminho"]) / ".ai" / "prompts").iterdir()), [])

class TesteComandoDoFluxo(unittest.TestCase):
    def setUp(self):
        self.projeto = projetos.salvar({"nome": "fluxo", "caminho": tempfile.mkdtemp()})

    def test_comando_com_sucesso(self):
        final = concluir(execucoes.iniciar_comando(self.projeto, "t", [sys.executable, "-c", "print('feito')"]))
        self.assertEqual(final["status"], "ok")
        self.assertEqual(final["agente"], "fluxo.py")
        self.assertEqual(final["linhas"][-1], "feito")

    def test_comando_com_falha(self):
        final = concluir(execucoes.iniciar_comando(self.projeto, "t", [sys.executable, "-c", "raise SystemExit(3)"]))
        self.assertEqual(final["status"], "erro")

    def test_terminal_fica_rodando_ate_a_janela_fechar_e_bloqueia_repeticao(self):
        processo = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
        with mock.patch.object(processos, "iniciar_terminal", return_value=("claude", processo)):
            resumo = execucoes.iniciar_terminal(self.projeto, "tarefa 7", "tarefa", ["7", "feat"], ["x"])
        self.assertEqual(resumo["status"], "rodando")
        self.assertEqual(resumo["acao"], "tarefa")
        self.assertEqual(resumo["alvo"], {"numero": 7})
        self.assertTrue(execucoes.em_andamento(self.projeto["id"], "tarefa", "7"))
        self.assertFalse(execucoes.em_andamento(self.projeto["id"], "tarefa", "8"))
        processo.terminate()
        final = concluir(resumo)
        self.assertEqual(final["status"], "erro")
        self.assertFalse(execucoes.em_andamento(self.projeto["id"], "tarefa", "7"))

    def test_terminal_encerrado_com_sucesso(self):
        processo = subprocess.Popen([sys.executable, "-c", "pass"])
        with mock.patch.object(processos, "iniciar_terminal", return_value=("claude", processo)):
            resumo = execucoes.iniciar_terminal(self.projeto, "tarefa 7", "tarefa", ["7"], ["x"])
        self.assertEqual(concluir(resumo)["status"], "ok")


class TesteRotaNoMotor(unittest.TestCase):
    def criar(self, acoes, executores):
        raiz = Path(tempfile.mkdtemp())
        (raiz / "scripts" / "ia").mkdir(parents=True)
        (raiz / "scripts" / "ia" / "rotas.json").write_text(json.dumps({"acoes": acoes, "executores": executores}),
                                                             encoding="utf-8")
        return projetos.salvar({"nome": "motor", "caminho": str(raiz), "rotas": "scripts/ia/rotas.json"})

    def executor(self, codigo, **extras):
        return {"comando": ["python", "-c", LE_PROMPT + codigo], "stdin": True, **extras}

    def acao(self, *executores, saida=None):
        etapa = {"tipo": "ia", "prompt": {"texto": "oi {n}"}, "executores": list(executores)}
        if saida:
            etapa["saida"] = saida
        return {"argumentos": ["n"], "etapas": [etapa]}

    def test_fallback_aparece_nas_tentativas_e_no_log_do_projeto(self):
        projeto = self.criar({"x": self.acao("cota", "eco")}, {
            "cota": self.executor("print('usage limit reached'); sys.exit(1)"),
            "eco": self.executor("print('recebi ok')"),
        })
        final = concluir(execucoes.iniciar_rota(projeto, "x 1", "x", ["1"], False))
        self.assertEqual(final["status"], "ok")
        self.assertEqual(final["agente"], "eco")
        self.assertEqual([t["status"] for t in final["tentativas"]], ["pulado", "ok"])
        self.assertIn("recebi ok", final["linhas"])
        log = Path(projeto["caminho"]) / ".ai" / "logs" / "fluxo.jsonl"
        self.assertEqual(len(log.read_text(encoding="utf-8").splitlines()), 2)

    def test_fluxo_alimenta_o_cerebro_com_o_resumo_do_agente(self):
        bloco = '```resumo\n{"feito": ["x"], "pendencias": ["Falta teste"], "aprendizados": ["Use o cache"]}\n```'
        projeto = self.criar({"x": self.acao("eco")}, {
            "eco": self.executor("print('recebi'); print(%r)" % bloco),
        })
        final = concluir(execucoes.iniciar_rota(projeto, "x 66", "x", ["66"], False))
        self.assertEqual(final["status"], "ok")
        self.assertEqual(final["alvo"], {"numero": 66})
        titulos = {(r["tipo"], r["titulo"]): r["fontes"] for r in cerebro.registros(projeto["id"])}
        self.assertEqual(titulos[("aprendizado", "Use o cache")], ["#66", f"exec:{final['id']}"])
        self.assertIn(("duvida", "Falta teste"), titulos)
        concluir(execucoes.iniciar_rota(projeto, "x 66", "x", ["66"], False))
        self.assertEqual(len(cerebro.registros(projeto["id"])), 2)

    def test_prompt_do_fluxo_inclui_a_instrucao_do_resumo(self):
        projeto = self.criar({"x": self.acao("eco")}, {"eco": {"comando": ["python", "-c", "import sys; print(sys.stdin.read())"], "stdin": True}})
        final = concluir(execucoes.iniciar_rota(projeto, "x 1", "x", ["1"], False))
        self.assertIn("bloco de código com a linguagem `resumo`", "\n".join(final["linhas"]))

    def test_etapa_com_saida_em_arquivo_nao_recebe_a_instrucao_do_resumo(self):
        projeto = self.criar({"x": self.acao("eco", saida="out.txt")},
                             {"eco": {"comando": ["python", "-c", "import sys; print(sys.stdin.read())"], "stdin": True}})
        final = concluir(execucoes.iniciar_rota(projeto, "x 1", "x", ["1"], False))
        self.assertNotIn("`resumo`", (Path(projeto["caminho"]) / "out.txt").read_text(encoding="utf-8"))
        self.assertEqual(final["status"], "ok")

    def test_erro_do_executor_vira_erro_da_execucao(self):
        projeto = self.criar({"x": self.acao("quebra")}, {"quebra": self.executor("sys.exit(2)")})
        final = concluir(execucoes.iniciar_rota(projeto, "x", "x", ["1"], False))
        self.assertEqual(final["status"], "erro")
        self.assertIn("✖ quebra terminou com código 2; corrija e rode de novo", final["linhas"])

    def test_simulacao_nao_roda_o_executor(self):
        projeto = self.criar({"x": self.acao("eco")}, {"eco": self.executor("print('rodou')")})
        final = concluir(execucoes.iniciar_rota(projeto, "x", "x", ["1"], True))
        self.assertEqual(final["status"], "ok")
        self.assertIn("▶ x: eco", final["linhas"])
        self.assertNotIn("rodou", final["linhas"])

    def test_cancelar_rota(self):
        projeto = self.criar({"x": self.acao("lento")},
                             {"lento": self.executor("import time; print('começou', flush=True); time.sleep(30)")})
        resumo = execucoes.iniciar_rota(projeto, "x", "x", ["1"], False)
        esperar_linha(execucoes.detalhe, resumo["id"], "começou")
        execucoes.cancelar(resumo["id"])
        self.assertEqual(concluir(resumo)["status"], "cancelada")

    def test_stream_do_claude_conta_tokens_e_grava_o_resultado(self):
        eventos = [{"type": "assistant", "message": {"content": [{"type": "text", "text": "pensando"}]}},
                   {"type": "result", "subtype": "success", "result": "feat: mensagem", "total_cost_usd": 0.02,
                    "usage": {"input_tokens": 7, "output_tokens": 3}}]
        codigo = "".join(f"print({json.dumps(json.dumps(e))}); " for e in eventos)
        projeto = self.criar({"x": self.acao("claude", saida=".ai/texto/x.txt")},
                             {"claude": self.executor(codigo, formato="claude-stream")})
        final = concluir(execucoes.iniciar_rota(projeto, "x", "x", ["1"], False))
        self.assertEqual((final["uso"]["entrada"], final["uso"]["saida"]), (7, 3))
        self.assertIn("pensando", final["linhas"])
        saida = Path(projeto["caminho"]) / ".ai" / "texto" / "x.txt"
        self.assertEqual(saida.read_text(encoding="utf-8"), "feat: mensagem")

    def test_uso_soma_as_etapas_de_ia(self):
        evento = {"type": "result", "subtype": "success", "result": "ok", "total_cost_usd": 0.5,
                  "usage": {"input_tokens": 10, "output_tokens": 2}}
        executor = self.executor(f"print({json.dumps(json.dumps(evento))})", formato="claude-stream")
        etapa = {"tipo": "ia", "prompt": {"texto": "oi"}, "executores": ["claude"]}
        projeto = self.criar({"x": {"argumentos": ["n"], "etapas": [etapa, etapa]}}, {"claude": executor})
        final = concluir(execucoes.iniciar_rota(projeto, "x", "x", ["1"], False))
        self.assertEqual((final["uso"]["entrada"], final["uso"]["saida"], final["uso"]["custo"]), (20, 4, 1.0))


class TesteMontagem(unittest.TestCase):
    def test_cadeia_nunca_usa_opus_como_reserva(self):
        agentes.salvar({"a": agente_falso("") | {"fallback": ["b:opus", "b:haiku"]},
                                      "b": agente_falso("") | {"modelos": ["haiku", "opus"]}})
        self.assertEqual(execucoes.montar_cadeia("a", None, True), [("a", "padrão"), ("b", "haiku")])
        self.assertEqual(execucoes.montar_cadeia("a", "x", False), [("a", "x")])

    def test_agente_sem_modelos_usa_o_padrao(self):
        agentes_salvos = {"a": agente_falso("") | {"fallback": ["b"]}, "b": agente_falso("") | {"modelos": []}}
        with mock.patch.object(agentes, "listar", return_value=agentes_salvos):
            self.assertEqual(execucoes.montar_cadeia("a", None, True), [("a", "padrão"), ("b", "padrão")])

    def test_agente_desconhecido(self):
        with self.assertRaises(ValueError):
            execucoes.montar_cadeia("fantasma", None, True)

    def test_monta_comando_com_modelo(self):
        agente = agentes.AGENTES_PADRAO["codex"]
        self.assertEqual(execucoes.montar_comando(agente, "gpt-5", "leitura"),
                         ["codex", "exec", "-m", "gpt-5", "--sandbox", "read-only", "-"])
        self.assertEqual(execucoes.montar_comando(agente, "padrão", "edicao"),
                         ["codex", "exec", "--sandbox", "workspace-write", "-"])

    def test_sinais_de_cota(self):
        for saida in ("usage limit reached", "RESOURCE_EXHAUSTED", "You've hit your limit", "rate_limit_error",
                      "credit balance is too low", "overloaded_error"):
            self.assertEqual(cota.diagnosticar(saida), cota.CATEGORIA_COTA, saida)
        self.assertTrue(executor.sem_cota("exceeded your current quota"))
        self.assertFalse(executor.sem_cota("SyntaxError: invalid syntax"))

    def test_http_429_generico_e_erro_da_aplicacao(self):
        for saida in ("HTTP 429 Too Many Requests", "status 429", "SyntaxError: invalid syntax"):
            self.assertEqual(cota.diagnosticar(saida), cota.CATEGORIA_APLICACAO, saida)

    def test_sinais_de_autenticacao(self):
        for saida in ("not logged in", "Please sign in", "401 Unauthorized", "invalid api key", "invalid_grant",
                      "token expired", "Please run /login to re-authenticate"):
            self.assertEqual(cota.diagnosticar(saida), cota.CATEGORIA_AUTENTICACAO, saida)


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

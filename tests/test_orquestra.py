import json
import os
import sys
import tempfile
import textwrap
import time
import unittest
from unittest import mock
from pathlib import Path

DADOS = tempfile.mkdtemp()
os.environ["ORQUESTRA_DADOS"] = DADOS
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from orquestra import armazenamento, cerebro, detector, execucoes, github, progresso, rotas, servidor, tarefas, triagem

FLUXO = textwrap.dedent('''
    FERRAMENTAS = "Read"
    EXECUTORES = {
        "agy": {"comando": ["agy", "-p"], "stdin": True},
        "haiku": {"comando": ["claude", "-p", "--model", "haiku", "--allowedTools", FERRAMENTAS], "stdin": True},
        "opus-interativo": {"comando": ["claude", "--model", "opus"], "interativo": True},
    }
''')

ROTAS = {
    "acoes": {
        "spec": {"descricao": "Spec", "argumentos": ["spec"], "etapas": [
            {"tipo": "ia", "prompt": {"texto": "x"}, "executores": ["agy", "haiku"]},
            {"tipo": "manual", "texto": "responda"}]},
        "tarefa": {"descricao": "Tarefa", "argumentos": ["issue", "tipo", "descricao"], "etapas": [
            {"tipo": "ia", "prompt": {"texto": "y"}, "executores": ["opus-interativo"]}]},
        "subissues": {"descricao": "Sub", "argumentos": ["spec"], "etapas": [
            {"tipo": "confirmar", "texto": "ok?"}]},
        "entregar": {"descricao": "E", "argumentos": ["issue"], "encadeia": [["spec", "{issue}"], ["confirmar", "?"]]},
    }
}


def criar_projeto(quebra="\n"):
    raiz = Path(tempfile.mkdtemp())
    (raiz / "scripts" / "ia").mkdir(parents=True)
    (raiz / "scripts" / "ia" / "fluxo.py").write_text(FLUXO, encoding="utf-8")
    texto = json.dumps(ROTAS, indent=2, ensure_ascii=False) + "\n"
    (raiz / "scripts" / "ia" / "rotas.json").write_bytes(texto.replace("\n", quebra).encode("utf-8"))
    (raiz / ".ai" / "logs").mkdir(parents=True)
    (raiz / ".ai" / "logs" / "fluxo.jsonl").write_text(
        '{"acao": "spec", "executor": "agy", "status": "pulado"}\n{"acao": "spec", "executor": "haiku", "status": "ok"}\n',
        encoding="utf-8")
    return armazenamento.salvar_projeto({"nome": "teste", "caminho": str(raiz), "rotas": "scripts/ia/rotas.json"})


def agente_falso(codigo):
    return {"comando_edicao": [sys.executable, "-c", codigo], "comando_leitura": [sys.executable, "-c", codigo],
            "args_modelo": [], "modelos": ["padrão"], "formato": "texto", "fallback": []}


def esperar(resumo, limite=10):
    fim = time.time() + limite
    while time.time() < fim:
        dados = execucoes.detalhe(resumo["id"])
        if dados["status"] != "rodando":
            return dados
        time.sleep(0.05)
    raise AssertionError("execução não terminou")


class TesteRotas(unittest.TestCase):
    def test_le_executores_do_fluxo(self):
        projeto = criar_projeto()
        nomes = {e["nome"]: e for e in rotas.executores(projeto)}
        self.assertEqual(set(nomes), {"agy", "haiku", "opus-interativo"})
        self.assertEqual(nomes["haiku"]["modelo"], "haiku")
        self.assertTrue(nomes["opus-interativo"]["interativo"])

    def test_fases_indicam_terminal_e_ultima_execucao(self):
        dados = rotas.fases(criar_projeto())
        fases = {f["nome"]: f for f in dados["fases"]}
        self.assertFalse(fases["spec"]["terminal"])
        self.assertTrue(fases["tarefa"]["terminal"])
        self.assertTrue(fases["subissues"]["terminal"])
        self.assertTrue(fases["entregar"]["terminal"])
        self.assertEqual(fases["spec"]["ultima"]["executor"], "haiku")
        self.assertIn({"executor": "agy", "status": "pulado", "total": 1}, dados["uso"])

    def test_definir_executores_preserva_quebra_de_linha(self):
        projeto = criar_projeto("\r\n")
        rotas.definir_executores(projeto, "spec", 0, ["haiku", "agy"])
        bruto = rotas.arquivo_rotas(projeto).read_bytes()
        self.assertIn(b"\r\n", bruto)
        self.assertNotIn(b"\r\r\n", bruto)
        self.assertEqual(rotas.ler(projeto)["acoes"]["spec"]["etapas"][0]["executores"], ["haiku", "agy"])

    def test_definir_executores_rejeita_desconhecido_e_etapa_sem_ia(self):
        projeto = criar_projeto()
        with self.assertRaises(ValueError):
            rotas.definir_executores(projeto, "spec", 0, ["gpt-9"])
        with self.assertRaises(ValueError):
            rotas.definir_executores(projeto, "spec", 1, ["agy"])

    def test_comando_acao_bloqueia_metacaracteres_no_terminal(self):
        projeto = criar_projeto()
        with self.assertRaises(ValueError):
            rotas.comando_acao(projeto, "tarefa", ["65", "feat", "a&calc"], False)
        comando, terminal = rotas.comando_acao(projeto, "spec", ["003"], True)
        self.assertFalse(terminal)
        self.assertEqual(comando[-2:], ["003", "--simular"])

    def test_importar_nao_sobrescreve(self):
        origem = criar_projeto()
        destino = armazenamento.salvar_projeto({"nome": "novo", "caminho": tempfile.mkdtemp()})
        primeiro = rotas.importar(destino, origem)
        self.assertEqual(sorted(primeiro["copiados"]), ["scripts/ia/fluxo.py", "scripts/ia/rotas.json"])
        self.assertEqual(rotas.importar(destino, origem)["copiados"], [])


class TesteExecucoes(unittest.TestCase):
    def setUp(self):
        armazenamento.salvar_agentes({
            "cota": agente_falso("import sys; sys.stdin.read(); print('Error: usage limit reached'); sys.exit(1)"),
            "eco": agente_falso("import sys; print('recebi', len(sys.stdin.read()))"),
            "quebra": agente_falso("import sys; sys.stdin.read(); print('erro de verdade'); sys.exit(2)"),
        })
        self.projeto = armazenamento.salvar_projeto({"nome": "x", "caminho": tempfile.mkdtemp()})

    def test_fallback_por_cota(self):
        resumo = execucoes.iniciar_agente(self.projeto, "t", {"numero": 1}, [("cota", "padrão"), ("eco", "padrão")], "abc", "edicao")
        final = esperar(resumo)
        self.assertEqual(final["status"], "ok")
        self.assertEqual(final["agente"], "eco:padrão")
        self.assertEqual([t["status"] for t in final["tentativas"]], ["pulado", "ok"])
        self.assertIn("recebi 3", final["linhas"])

    def test_erro_real_nao_passa_para_o_proximo(self):
        final = esperar(execucoes.iniciar_agente(self.projeto, "t", {}, [("quebra", "padrão"), ("eco", "padrão")], "a", "edicao"))
        self.assertEqual(final["status"], "erro")
        self.assertEqual(len(final["tentativas"]), 1)

    def test_executavel_ausente_e_pulado(self):
        armazenamento.salvar_agentes({"sumido": agente_falso("") | {"comando_edicao": ["nao-existe-123"]},
                                      "eco": agente_falso("import sys; print(sys.stdin.read())")})
        final = esperar(execucoes.iniciar_agente(self.projeto, "t", {}, [("sumido", "padrão"), ("eco", "padrão")], "oi", "edicao"))
        self.assertEqual(final["status"], "ok")
        self.assertEqual(final["tentativas"][0]["status"], "pulado")

    def test_cadeia_nunca_usa_opus_como_reserva(self):
        armazenamento.salvar_agentes({"a": agente_falso("") | {"fallback": ["b:opus", "b:haiku"]},
                                      "b": agente_falso("") | {"modelos": ["haiku", "opus"]}})
        self.assertEqual(execucoes.montar_cadeia("a", None, True), [("a", "padrão"), ("b", "haiku")])

    def test_monta_comando_com_modelo(self):
        agente = armazenamento.AGENTES_PADRAO["codex"]
        self.assertEqual(execucoes.montar_comando(agente, "gpt-5", "leitura"),
                         ["codex", "exec", "-m", "gpt-5", "--sandbox", "read-only", "-"])
        self.assertEqual(execucoes.montar_comando(agente, "padrão", "edicao"), ["codex", "exec", "--full-auto", "-"])

    def test_interpreta_stream_do_claude(self):
        falsa = execucoes.Execucao(self.projeto, "t", {}, "agente")
        texto = execucoes._interpretar(falsa, json.dumps({"type": "assistant", "message": {"content": [
            {"type": "text", "text": "Olá"}, {"type": "tool_use", "name": "Bash", "input": {"command": "gh pr diff 3"}}]}}), "claude-stream")
        self.assertEqual(texto, "Olá\n⚙ Bash gh pr diff 3")
        execucoes._interpretar(falsa, json.dumps({"type": "result", "subtype": "success", "total_cost_usd": 0.01,
                                                  "usage": {"input_tokens": 10, "output_tokens": 5, "cache_read_input_tokens": 100}}), "claude-stream")
        self.assertEqual((falsa.uso["entrada"], falsa.uso["saida"], falsa.uso["cache_lido"]), (10, 5, 100))


class TesteGithubETarefas(unittest.TestCase):
    def test_resumo_de_checks(self):
        self.assertEqual(github._checks([{"conclusion": "SUCCESS"}, {"status": "IN_PROGRESS"}]), "pendente")
        self.assertEqual(github._checks([{"conclusion": "SUCCESS"}, {"conclusion": "FAILURE"}]), "falhou")
        self.assertEqual(github._checks([{"state": "SUCCESS"}]), "ok")
        self.assertEqual(github._checks([]), "sem checks")

    def test_issue_do_pr(self):
        self.assertEqual(github._issue_do_pr({"title": "[auth][T005 #65]: x", "headRefName": "002-auth"}), 65)
        self.assertEqual(github._issue_do_pr({"title": "x", "headRefName": "feat/71-login"}), 71)
        self.assertIsNone(github._issue_do_pr({"title": "x", "headRefName": "002-auth"}))

    def test_painel_liga_bloqueios_e_proxima_acao(self):
        respostas = {
            "pr": [{"number": 10, "title": "Login #2", "url": "u", "headRefName": "feat/2-login", "isDraft": False,
                    "reviewDecision": "CHANGES_REQUESTED", "statusCheckRollup": [], "author": {"login": "tau"}}],
            "issue": [
                {"number": 1, "title": "A", "url": "u", "labels": [], "assignees": [], "body": "depende de #2"},
                {"number": 2, "title": "B", "url": "u", "labels": [], "assignees": [{"login": "tau"}], "body": None},
            ],
        }
        original = github._gh
        github._gh = lambda argumentos, ttl, forcar: respostas[argumentos[0]]
        try:
            dados = github.painel({"repositorio": "dono/repo"})
        finally:
            github._gh = original
        issues = {i["numero"]: i for i in dados["issues"]}
        self.assertEqual(issues[1]["bloqueio"]["por"], [2])
        self.assertEqual(issues[1]["proxima"]["codigo"], "desbloquear")
        self.assertEqual(issues[2]["bloqueia"], [1])
        self.assertEqual(issues[2]["proxima"]["texto"], "Atender a revisão do PR #10")
        self.assertNotIn("corpo", issues[1])

    def test_prompt_com_extra(self):
        texto, modo = tarefas.montar_prompt("pr-revisar", {"numero": 9, "titulo": "{t}"}, "foque em testes")
        self.assertIn("PR #9 ({t})", texto)
        self.assertTrue(texto.endswith("foque em testes"))
        self.assertEqual(modo, "leitura")
        with self.assertRaises(ValueError):
            tarefas.montar_prompt("livre", {}, " ")


class TesteProjetos(unittest.TestCase):
    def test_nao_cadastra_a_mesma_pasta_ou_repositorio_duas_vezes(self):
        pasta = tempfile.mkdtemp()
        primeiro = armazenamento.salvar_projeto({"nome": "a", "caminho": pasta, "repositorio": "dono/repo-unico"})
        with self.assertRaises(ValueError):
            armazenamento.salvar_projeto({"nome": "b", "caminho": pasta + "/"})
        with self.assertRaises(ValueError):
            armazenamento.salvar_projeto({"nome": "c", "caminho": tempfile.mkdtemp(), "repositorio": "Dono/Repo-Unico"})
        self.assertEqual(armazenamento.salvar_projeto({**primeiro, "nome": "a2"})["nome"], "a2")


class TesteDetector(unittest.TestCase):
    def test_detecta_ferramentas_links_e_notas_sem_github(self):
        raiz = Path(tempfile.mkdtemp())
        (raiz / ".specify").mkdir()
        (raiz / "CLAUDE.md").write_text("Figma: https://www.figma.com/design/abc123/Buffd?node-id=1-2", encoding="utf-8")
        (raiz / "AGENTS.md").write_text("x", encoding="utf-8")
        (raiz / "pubspec.yaml").write_text("dependencies:\n  flutter:\n    sdk: flutter\n", encoding="utf-8")
        (raiz / "README.md").write_text("# App\n\n[![ci](https://img.shields.io/x)](y)\n\nDiário **social** de [jogos](z). Feito em Flutter.\n\n## Mais\n",
                                        encoding="utf-8")
        dados = detector.detectar(str(raiz))
        self.assertEqual(dados["notas"], "Diário social de jogos. Feito em Flutter.")
        self.assertEqual(dados["links"], [{"rotulo": "Figma: Buffd", "url": "https://www.figma.com/design/abc123/Buffd?node-id=1-2"}])
        for ferramenta in ("Claude Code", "Codex CLI", "GitHub Spec Kit", "Flutter", "Dart", "Figma"):
            self.assertIn(ferramenta, dados["ferramentas"])
        self.assertEqual(dados["repositorio"], "")


if __name__ == "__main__":
    unittest.main()


class TesteCerebro(unittest.TestCase):
    def test_fontes_navegaveis(self):
        self.assertEqual(cerebro.fonte("#12", "dono/repo")["url"], "https://github.com/dono/repo/issues/12")
        self.assertEqual(cerebro.fonte("pr 8", "dono/repo")["url"], "https://github.com/dono/repo/pull/8")
        self.assertEqual(cerebro.fonte("exec:ab12")["id"], "ab12")
        self.assertEqual(cerebro.fonte("docs/workflow-ia.md")["tipo"], "arquivo")
        self.assertEqual(cerebro.fonte("https://x.dev/a")["tipo"], "link")
        self.assertEqual(cerebro.fonte("conversa com o autor")["tipo"], "nota")

    def test_salvar_editar_e_validar(self):
        registro = cerebro.salvar("cer1", {"tipo": "decisao", "titulo": " Só stdlib ", "fontes": "#3, CLAUDE.md\n#3"})
        self.assertEqual(registro["fontes"], ["#3", "CLAUDE.md"])
        editado = cerebro.salvar("cer1", {**registro, "situacao": "resolvido"})
        self.assertEqual((editado["id"], editado["criado"]), (registro["id"], registro["criado"]))
        self.assertEqual(len(cerebro.registros("cer1")), 1)
        with self.assertRaises(ValueError):
            cerebro.salvar("cer1", {"tipo": "outro", "titulo": "x"})
        with self.assertRaises(ValueError):
            cerebro.registros("../fora")
        cerebro.remover("cer1", registro["id"])
        self.assertEqual(cerebro.registros("cer1"), [])

    def test_contexto_prioriza_o_alvo_e_ignora_resolvidos(self):
        cerebro.salvar("cer2", {"tipo": "risco", "titulo": "Risco geral"})
        cerebro.salvar("cer2", {"tipo": "duvida", "titulo": "Dúvida resolvida", "situacao": "resolvido"})
        cerebro.salvar("cer2", {"tipo": "decisao", "titulo": "Decisão antiga", "situacao": "resolvido"})
        cerebro.salvar("cer2", {"tipo": "aprendizado", "titulo": "Sobre a issue 7", "fontes": ["#7"]})
        texto = cerebro.contexto("cer2", 7, limite=2)
        self.assertIn("Sobre a issue 7 (fontes: #7)", texto)
        self.assertNotIn("Dúvida resolvida", texto)
        self.assertEqual(texto.count("\n- "), 2)
        self.assertEqual(cerebro.contexto("vazio"), "")


class TesteEtapas(unittest.TestCase):
    def setUp(self):
        self.projeto = criar_projeto()

    def fases(self):
        return rotas.fases(self.projeto)["fases"]

    def test_regras_gravam_no_rotas_json_e_rejeitam_ciclo(self):
        rotas.definir_regras(self.projeto, "tarefa", ["spec"], ["Testes passam", " "], True)
        tarefa = next(f for f in self.fases() if f["nome"] == "tarefa")
        self.assertEqual((tarefa["depende"], tarefa["criterios"], tarefa["aprovacao"]), (["spec"], ["Testes passam"], True))
        with self.assertRaisesRegex(ValueError, "circular"):
            rotas.definir_regras(self.projeto, "spec", ["tarefa"], [], False)
        self.assertNotIn("depende", rotas.ler(self.projeto)["acoes"]["spec"])
        with self.assertRaises(ValueError):
            rotas.definir_regras(self.projeto, "spec", ["inexistente"], [], False)
        rotas.definir_regras(self.projeto, "tarefa", [], [], False)
        self.assertEqual(set(rotas.ler(self.projeto)["acoes"]["tarefa"]) & {"depende", "criterios", "aprovacao"}, set())

    def test_dependencia_criterios_e_aprovacao_por_alvo(self):
        pid = self.projeto["id"]
        rotas.definir_regras(self.projeto, "spec", [], ["Spec revisada"], True)
        rotas.definir_regras(self.projeto, "tarefa", ["spec"], [], False)
        fases = self.fases()
        self.assertEqual(progresso.situacao(pid, fases, "12")["tarefa"]["status"], "bloqueada")
        with self.assertRaises(progresso.DependenciaPendente):
            progresso.verificar_dependencias(pid, fases, "tarefa", "12")
        with self.assertRaisesRegex(ValueError, "critérios"):
            progresso.alterar(pid, fases, "12", "spec", "concluir")
        progresso.alterar(pid, fases, "#12", "spec", "criterio", "Spec revisada", True)
        estado = progresso.alterar(pid, fases, "12", "spec", "concluir")
        self.assertTrue(estado["spec"]["pode_aprovar"])
        self.assertEqual(estado["tarefa"]["pendentes"], ["spec"])
        estado = progresso.alterar(pid, fases, "12", "spec", "aprovar")
        self.assertEqual((estado["spec"]["status"], estado["tarefa"]["status"]), ("aprovada", "pendente"))
        progresso.verificar_dependencias(pid, fases, "tarefa", "12")
        self.assertEqual(progresso.situacao(pid, fases, "13")["tarefa"]["status"], "bloqueada")
        estado = progresso.alterar(pid, fases, "12", "spec", "reabrir")
        self.assertEqual(estado["tarefa"]["status"], "bloqueada")

    def test_etapa_concluida_nao_aceita_nova_conclusao_nem_criterio(self):
        pid = self.projeto["id"]
        rotas.definir_regras(self.projeto, "spec", [], ["Revisada", "Revisada"], False)
        fases = self.fases()
        self.assertEqual(fases[0]["criterios"], ["Revisada"])
        progresso.alterar(pid, fases, "5", "spec", "criterio", "Revisada", True)
        progresso.alterar(pid, fases, "5", "spec", "concluir")
        for operacao in ("concluir", "criterio"):
            with self.assertRaisesRegex(ValueError, "reabra"):
                progresso.alterar(pid, fases, "5", "spec", operacao, "Revisada", False)
        estado = progresso.alterar(pid, fases, "5", "spec", "reabrir")
        self.assertFalse(estado["spec"]["criterios"][0]["ok"])

    def test_rodar_checa_dependencia_no_argumento_quando_o_alvo_vem_vazio(self):
        pid = self.projeto["id"]
        rotas.definir_regras(self.projeto, "tarefa", ["spec"], [], False)
        progresso.alterar(pid, self.fases(), "12", "spec", "concluir")
        rodar = lambda issue: servidor.rodar_acao({"acao": "tarefa", "argumentos": [issue, "feat", "x"], "alvo": ""}, {}, pid)
        with mock.patch.object(servidor.processos, "abrir_terminal", return_value="ok") as terminal:
            self.assertTrue(rodar("12")["terminal"])
            with self.assertRaises(servidor.ErroHttp) as erro:
                rodar("13")
        self.assertEqual(terminal.call_count, 1)
        self.assertEqual(erro.exception.status, 409)

    def test_remover_projeto_apaga_cerebro_e_progresso(self):
        pid = self.projeto["id"]
        cerebro.salvar(pid, {"tipo": "risco", "titulo": "x"})
        progresso.alterar(self.projeto["id"], self.fases(), "1", "tarefa", "reabrir")
        servidor.remover_projeto({}, {}, pid)
        self.assertFalse((armazenamento.PASTA / f"cerebro/{pid}.json").exists())
        self.assertFalse((armazenamento.PASTA / f"progresso/{pid}.json").exists())


class TesteTriagem(unittest.TestCase):
    LIVRE = {"bloqueada": False, "rotulo": "", "por": []}

    def issue(self, **campos):
        return {"numero": 1, "rotulos": [], "responsaveis": ["tau"], "bloqueio": self.LIVRE, **campos}

    def test_bloqueio_por_referencia_a_issue_aberta(self):
        corpo = "Depende de #4, #5 e #6\nblocked by: #9. Ver #5"
        self.assertEqual(triagem.bloqueio(3, ["bug"], corpo, {4, 5, 9}), {"bloqueada": True, "rotulo": "", "por": [4, 5, 9]})

    def test_bloqueio_por_rotulo(self):
        self.assertEqual(triagem.bloqueio(3, ["status: blocked"], "", set())["rotulo"], "status: blocked")

    def test_ignora_mencao_solta_e_autorreferencia(self):
        self.assertFalse(triagem.bloqueio(3, [], "Ver #4 e bloqueada por #3", {3, 4})["bloqueada"])

    def test_proxima_acao_prioriza_bloqueio(self):
        issue = self.issue(bloqueio={"bloqueada": True, "rotulo": "", "por": [4]})
        self.assertEqual(triagem.proxima_acao(issue, {"numero": 7, "checks": "falhou"})["texto"], "Resolver #4 antes")

    def test_proxima_acao_pelo_estado_do_pr(self):
        casos = [({"checks": "falhou"}, "corrigir"), ({"revisao": "CHANGES_REQUESTED"}, "corrigir"),
                 ({"rascunho": True}, "concluir"), ({"checks": "pendente"}, "aguardar"),
                 ({"checks": "ok", "revisao": "APPROVED"}, "mesclar"), ({"checks": "ok"}, "revisar")]
        for pr, codigo in casos:
            with self.subTest(pr=pr):
                self.assertEqual(triagem.proxima_acao(self.issue(), {"numero": 7, **pr})["codigo"], codigo)

    def test_proxima_acao_sem_pr(self):
        self.assertEqual(triagem.proxima_acao(self.issue(rotulos=["Epic"]))["codigo"], "planejar")
        self.assertEqual(triagem.proxima_acao(self.issue(responsaveis=[]))["texto"], "Atribuir e iniciar no fluxo")
        self.assertEqual(triagem.proxima_acao(self.issue())["texto"], "Iniciar no fluxo")

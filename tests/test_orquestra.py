import json
import tempfile
import textwrap
import unittest
from pathlib import Path
from unittest import mock

import apoio

from orquestra import armazenamento, cerebro, erros, execucoes, gh, github, progresso, projetos, referencias, rotas, servidor, tarefas, triagem
from orquestra.api import Requisicao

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


def chamar(metodo, caminho, corpo=None):
    tratar, grupos = servidor.ROTEADOR.encontrar(metodo, caminho)
    return tratar(Requisicao(corpo or {}), *grupos)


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
    return projetos.salvar({"nome": "teste", "caminho": str(raiz), "rotas": "scripts/ia/rotas.json"})


class TesteRotas(unittest.TestCase):
    def test_le_executores_do_fluxo(self):
        projeto = criar_projeto()
        nomes = {e["nome"]: e for e in rotas.executores(projeto)}
        self.assertEqual(set(nomes), {"agy", "haiku", "opus-interativo"})
        self.assertEqual(nomes["haiku"]["modelo"], "haiku")
        self.assertTrue(nomes["opus-interativo"]["interativo"])

    def test_executores_do_rotas_json_tem_prioridade(self):
        projeto = criar_projeto()
        arquivo = rotas.arquivo_rotas(projeto)
        dados = json.loads(arquivo.read_text(encoding="utf-8"))
        dados["executores"] = {"sonnet": {"comando": ["claude", "-p", "--model", "sonnet"], "stdin": True}}
        arquivo.write_text(json.dumps(dados), encoding="utf-8")
        self.assertEqual(rotas.executores(projeto),
                         [{"nome": "sonnet", "cli": "claude", "modelo": "sonnet", "interativo": False}])

    def test_fases_indicam_terminal_e_ultima_execucao(self):
        dados = rotas.fases(criar_projeto())
        fases = {f["nome"]: f for f in dados["fases"]}
        self.assertFalse(fases["spec"]["terminal"])
        self.assertTrue(fases["tarefa"]["terminal"])
        self.assertTrue(fases["subissues"]["terminal"])
        self.assertTrue(fases["entregar"]["terminal"])
        self.assertEqual(fases["spec"]["ultima"]["executor"], "haiku")
        self.assertIn({"executor": "agy", "status": "pulado", "total": 1}, dados["uso"])

    def test_fases_expoe_seguinte_declarada_e_filtra_invalidas(self):
        projeto = criar_projeto()
        arquivo = rotas.arquivo_rotas(projeto)
        dados = json.loads(arquivo.read_text(encoding="utf-8"))
        dados["acoes"]["tarefa"]["seguinte"] = ["entregar", "inexistente", "tarefa"]
        dados["acoes"]["spec"]["seguinte"] = []
        arquivo.write_text(json.dumps(dados), encoding="utf-8")
        fases = {f["nome"]: f for f in rotas.fases(projeto)["fases"]}
        self.assertEqual(fases["tarefa"]["seguinte"], ["entregar"])
        self.assertEqual(fases["spec"]["seguinte"], [])
        self.assertIsNone(fases["entregar"]["seguinte"])

    def test_definir_regras_grava_seguinte_so_quando_informada(self):
        projeto = criar_projeto()
        rotas.definir_regras(projeto, "spec", [], [], False)
        self.assertNotIn("seguinte", rotas.ler(projeto)["acoes"]["spec"])
        rotas.definir_regras(projeto, "spec", [], [], False, ["tarefa", "tarefa"])
        self.assertEqual(rotas.ler(projeto)["acoes"]["spec"]["seguinte"], ["tarefa"])
        rotas.definir_regras(projeto, "spec", [], ["Revisada"], False)
        self.assertEqual(rotas.ler(projeto)["acoes"]["spec"]["seguinte"], ["tarefa"])
        rotas.definir_regras(projeto, "spec", [], [], False, [])
        self.assertEqual(rotas.ler(projeto)["acoes"]["spec"]["seguinte"], [])

    def test_definir_regras_rejeita_seguinte_invalida(self):
        projeto = criar_projeto()
        for invalida in (["inexistente"], ["spec"], "tarefa"):
            with self.assertRaises(ValueError):
                rotas.definir_regras(projeto, "spec", [], [], False, invalida)
        self.assertNotIn("seguinte", rotas.ler(projeto)["acoes"]["spec"])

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
        destino = projetos.salvar({"nome": "novo", "caminho": tempfile.mkdtemp()})
        primeiro = rotas.importar(destino, origem)
        self.assertEqual(sorted(primeiro["copiados"]), ["scripts/ia/fluxo.py", "scripts/ia/rotas.json"])
        self.assertEqual(rotas.importar(destino, origem)["copiados"], [])


class TesteGithubETarefas(unittest.TestCase):
    def test_delegacao_respeita_revisao_fora_da_primeira_pagina(self):
        projeto = criar_projeto()
        alvo = dict(numero=96, sha="a" * 40, base="b" * 40, repositorio="gitirana/buffd")
        projeto["repositorio"] = alvo["repositorio"]
        corpo = dict(tarefa="pr-concluir", alvo=alvo)
        rota = f"/api/projetos/{projeto['id']}/delegar"
        item = dict(id="aud", inicio=1, projeto=projeto["id"], alvo=alvo, status="pendente",
                    auditoria={"revisao": {"decisao": "parcial"}})
        registros = [item] + [dict(item, id=str(i), inicio=i, alvo={"numero": 97}) for i in range(2, 120)]
        with (mock.patch("orquestra.api.execucoes.projeto_ou_404", return_value=projeto),
              mock.patch.object(github, "validar_merge"),
              mock.patch.object(execucoes.historico, "registros", return_value=registros),
              mock.patch.object(execucoes, "iniciar_agente") as iniciar):
            with self.assertRaises(erros.Conflito):
                chamar("POST", rota, corpo)
            item.update(status="ok", auditoria={"revisao": {"decisao": "aprovada"}})
            execucoes.validar_revisao(projeto, alvo)
            with self.assertRaises(erros.Conflito):
                execucoes.validar_revisao(projeto, dict(alvo, base="c" * 40))
            registros.append(dict(item, id="fix", inicio=121, auditoria=None, correcao={"origem": "aud"}))
            with self.assertRaises(erros.Conflito):
                chamar("POST", rota, corpo)
            iniciar.assert_not_called()

    def test_resumo_de_checks(self):
        self.assertEqual(github._checks([{"conclusion": "SUCCESS"}, {"status": "IN_PROGRESS"}]), "pendente")
        self.assertEqual(github._checks([{"conclusion": "SUCCESS"}, {"conclusion": "FAILURE"}]), "falhou")
        self.assertEqual(github._checks([{"state": "SUCCESS"}]), "ok")
        self.assertEqual(github._checks([]), "sem checks")

        self.assertEqual(github._checks([{"conclusion": "SKIPPED"}]), "sem checks")

    def test_merge_exige_versao_e_aprovacao_atuais(self):
        alvo = {"numero": 96, "sha": "a" * 40, "base": "b" * 40}
        projeto = {"repositorio": "gitirana/buffd"}
        pr = dict(number=96, state="OPEN", isDraft=False, headRefOid=alvo["sha"], baseRefOid=alvo["base"],
                  reviewDecision="APPROVED", mergeStateStatus="CLEAN", statusCheckRollup=[{"state": "SUCCESS"}])
        with mock.patch.object(gh, "consultar", return_value=pr) as consultar:
            github.validar_merge(projeto, alvo)
            for campo, valor in (("headRefOid", "c" * 40), ("baseRefOid", "d" * 40), ("isDraft", True),
                                 ("reviewDecision", ""), ("mergeStateStatus", "BLOCKED"),
                                 ("statusCheckRollup", [{"conclusion": "FAILURE"}])):
                consultar.return_value = {**pr, campo: valor}
                with self.subTest(campo=campo), self.assertRaises(erros.Conflito):
                    github.validar_merge(projeto, alvo)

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
        with mock.patch.object(gh, "consultar", lambda argumentos, ttl, forcar: respostas[argumentos[0]]):
            dados = github.painel({"repositorio": "dono/repo"})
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


class TesteCerebro(unittest.TestCase):
    def test_fontes_navegaveis(self):
        self.assertEqual(referencias.resolver("#12", "dono/repo")["url"], "https://github.com/dono/repo/issues/12")
        self.assertEqual(referencias.resolver("pr 8", "dono/repo")["url"], "https://github.com/dono/repo/pull/8")
        self.assertEqual(referencias.resolver("exec:ab12")["id"], "ab12")
        self.assertEqual(referencias.resolver("docs/workflow-ia.md")["tipo"], "arquivo")
        self.assertEqual(referencias.resolver("https://x.dev/a")["tipo"], "link")
        self.assertEqual(referencias.resolver("conversa com o autor")["tipo"], "nota")

    def test_salvar_editar_e_validar(self):
        registro = cerebro.salvar("cer1", {"tipo": "decisao", "titulo": " Só stdlib ", "fontes": "#3\nCLAUDE.md\n\n#3"})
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

    def test_fontes_sao_separadas_so_por_linha(self):
        registro = cerebro.salvar("cer3", {"tipo": "risco", "titulo": "x", "fontes": "conversa com o autor, ontem\nhttps://x.dev/a,b;c"})
        self.assertEqual(registro["fontes"], ["conversa com o autor, ontem", "https://x.dev/a,b;c"])

    def test_salvar_registro_removido_nao_o_recria(self):
        registro = cerebro.salvar("cer4", {"tipo": "duvida", "titulo": "Some"})
        cerebro.remover("cer4", registro["id"])
        with self.assertRaises(erros.NaoEncontrado):
            cerebro.salvar("cer4", {**registro, "situacao": "resolvido"})
        self.assertEqual(cerebro.registros("cer4"), [])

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
        corpo = lambda issue: {"acao": "tarefa", "argumentos": [issue, "feat", "x"], "alvo": ""}
        with mock.patch.object(execucoes, "iniciar_terminal", return_value={"id": "t"}) as terminal:
            self.assertTrue(chamar("POST", f"/api/projetos/{pid}/fluxo/rodar", corpo("12"))["terminal"])
            with self.assertRaises(progresso.DependenciaPendente):
                chamar("POST", f"/api/projetos/{pid}/fluxo/rodar", corpo("13"))
        self.assertEqual(terminal.call_count, 1)

    def test_rodar_usa_o_motor_quando_o_rotas_json_tem_executores(self):
        pid = self.projeto["id"]
        corpo = {"acao": "spec", "argumentos": [" 7 ", ""], "simular": True}
        with mock.patch.object(execucoes, "iniciar_rota", return_value={"id": "r"}) as rota, \
                mock.patch.object(execucoes, "iniciar_comando", return_value={"id": "c"}) as comando:
            self.assertEqual(chamar("POST", f"/api/projetos/{pid}/fluxo/rodar", corpo)["execucao"], {"id": "c"})
            arquivo = rotas.arquivo_rotas(self.projeto)
            dados = json.loads(arquivo.read_text(encoding="utf-8"))
            dados["executores"] = {"agy": {"comando": ["agy"], "stdin": True}}
            arquivo.write_text(json.dumps(dados), encoding="utf-8")
            self.assertEqual(chamar("POST", f"/api/projetos/{pid}/fluxo/rodar", corpo)["execucao"], {"id": "r"})
        self.assertEqual(comando.call_count, 1)
        self.assertEqual(rota.call_args.args[2:], ("spec", ["7"], True))

    def test_remover_projeto_apaga_cerebro_e_progresso(self):
        pid = self.projeto["id"]
        cerebro.salvar(pid, {"tipo": "risco", "titulo": "x"})
        progresso.alterar(self.projeto["id"], self.fases(), "1", "tarefa", "reabrir")
        chamar("DELETE", f"/api/projetos/{pid}")
        self.assertFalse(armazenamento.caminho(f"cerebro/{pid}.json").exists())
        self.assertFalse(armazenamento.caminho(f"progresso/{pid}.json").exists())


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
                 ({"checks": "sem checks", "revisao": "APPROVED"}, "aguardar"),
                 ({"checks": "ok", "revisao": "APPROVED", "integracao": "DIRTY"}, "revisar"),
                 ({"checks": "ok", "revisao": "APPROVED", "integracao": "CLEAN"}, "mesclar"), ({"checks": "ok"}, "revisar")]
        for pr, codigo in casos:
            with self.subTest(pr=pr):
                self.assertEqual(triagem.proxima_acao(self.issue(), {"numero": 7, **pr})["codigo"], codigo)

    def test_proxima_acao_sem_pr(self):
        self.assertEqual(triagem.proxima_acao(self.issue(rotulos=["Epic"]))["codigo"], "planejar")
        self.assertEqual(triagem.proxima_acao(self.issue(responsaveis=[]))["texto"], "Atribuir e iniciar no fluxo")
        self.assertEqual(triagem.proxima_acao(self.issue())["texto"], "Iniciar no fluxo")


if __name__ == "__main__":
    unittest.main()

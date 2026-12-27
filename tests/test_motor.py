import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path
from unittest import mock

import apoio

from orquestra import processos
from orquestra.motor import Cancelada, Console, Motor, Parada, Projeto, entrega
from orquestra.motor.cli import principal
from orquestra.motor.registro import eventos

RAIZ_ORQUESTRA = Path(apoio.__file__).resolve().parents[1]
LE_PROMPT = "import sys; prompt = sys.stdin.read(); "


def executor_python(codigo, **extras):
    return {"comando": ["python", "-c", codigo], "stdin": True, **extras}


EXECUTORES = {
    "cota": executor_python(LE_PROMPT + "print('Error: usage limit reached'); sys.exit(1)"),
    "quebra": executor_python(LE_PROMPT + "print('erro de verdade'); sys.exit(2)"),
    "eco": executor_python(LE_PROMPT + "print('recebi:' + prompt)"),
    "login": executor_python(LE_PROMPT + "print('Error: authentication failed'); sys.exit(1)"),
    "http429": executor_python(LE_PROMPT + "print('HTTP 429 Too Many Requests'); sys.exit(1)"),
    "esgotada": executor_python(LE_PROMPT + "print('RESOURCE_EXHAUSTED'); sys.exit(1)"),
    "sumido": {"comando": ["nao-existe-123"], "stdin": True},
    "argumento": {"comando": ["python", "-c", "import sys; print('arg:' + sys.argv[-1])"], "stdin": False},
}


class ConsoleDeTeste(Console):
    def __init__(self, respostas=()):
        super().__init__()
        self.linhas = []
        self.perguntas = []
        self.respostas = list(respostas)

    def escrever(self, texto):
        self.linhas.extend(str(texto).splitlines())

    def confirmar(self, texto):
        self.perguntas.append(texto)
        return self.respostas.pop(0) if self.respostas else False


def criar_projeto(acoes, executores=None, arquivos=None):
    raiz = Path(tempfile.mkdtemp())
    pasta = raiz / "scripts" / "ia"
    pasta.mkdir(parents=True)
    rotas = {"acoes": acoes}
    if executores is not False:
        rotas["executores"] = executores or EXECUTORES
    (pasta / "rotas.json").write_text(json.dumps(rotas), encoding="utf-8")
    for relativo, conteudo in (arquivos or {}).items():
        destino = raiz / relativo
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(textwrap.dedent(conteudo), encoding="utf-8")
    return Projeto(raiz)


def acao_ia(executores, prompt=None, saida=None, argumentos=()):
    etapa = {"tipo": "ia", "prompt": prompt or {"texto": "faça {pedido}"}, "executores": executores}
    if saida:
        etapa["saida"] = saida
    return {"descricao": "d", "argumentos": list(argumentos), "etapas": [etapa]}


class TesteEtapaDeIA(unittest.TestCase):
    def rodar(self, projeto, acao, *argumentos, **opcoes):
        console = ConsoleDeTeste(opcoes.pop("respostas", ()))
        Motor(projeto, console, **opcoes).rodar(acao, argumentos)
        return console

    def test_fallback_por_cota_grava_saida_e_log(self):
        projeto = criar_projeto({"texto": acao_ia(["cota", "eco"], saida=".ai/texto/{pedido}.md",
                                                  argumentos=["pedido"])})
        console = self.rodar(projeto, "texto", "notas")
        self.assertIn("recebi:faça notas", console.linhas)
        self.assertEqual((projeto.raiz / ".ai/texto/notas.md").read_text(encoding="utf-8").strip(),
                         "recebi:faça notas")
        self.assertEqual([(e["executor"], e["status"]) for e in eventos(projeto)], [("cota", "pulado"), ("eco", "ok")])

    def test_erro_real_para_a_cadeia(self):
        projeto = criar_projeto({"x": acao_ia(["quebra", "eco"])})
        with self.assertRaises(Parada):
            self.rodar(projeto, "x")
        self.assertEqual([(e["executor"], e["status"]) for e in eventos(projeto)], [("quebra", "falhou")])

    def _falha_sem_trocar(self, nome):
        projeto = criar_projeto({"x": acao_ia([nome, "eco"])})
        with self.assertRaises(Parada):
            self.rodar(projeto, "x")
        return [(e["executor"], e["status"], e["categoria"]) for e in eventos(projeto)]

    def test_executavel_ausente_nao_troca_de_executor(self):
        self.assertEqual(self._falha_sem_trocar("sumido"), [("sumido", "falhou", "instalacao")])

    def test_autenticacao_nao_troca_de_executor(self):
        self.assertEqual(self._falha_sem_trocar("login"), [("login", "falhou", "autenticacao")])

    def test_http_429_da_aplicacao_nao_troca_de_executor(self):
        self.assertEqual(self._falha_sem_trocar("http429"), [("http429", "falhou", "aplicacao")])

    def test_cota_confirmada_troca_de_executor(self):
        for nome in ("cota", "esgotada"):
            projeto = criar_projeto({"x": acao_ia([nome, "eco"])})
            self.rodar(projeto, "x")
            primeira, segunda = eventos(projeto)
            self.assertEqual((primeira["executor"], primeira["status"], primeira["categoria"]), (nome, "pulado", "cota"))
            self.assertEqual((segunda["executor"], segunda["status"]), ("eco", "ok"))

    def test_cadeia_sem_cota_para_com_aviso(self):
        projeto = criar_projeto({"x": acao_ia(["cota"])})
        with self.assertRaisesRegex(Parada, "Nenhum executor"):
            self.rodar(projeto, "x")

    def test_simular_nao_executa_nem_registra(self):
        projeto = criar_projeto({"x": acao_ia(["cota", "eco"])})
        console = self.rodar(projeto, "x", simular=True)
        self.assertIn("▶ x: cota → eco", console.linhas)
        self.assertEqual(eventos(projeto), [])

    def test_executor_forcado_ignora_a_rota(self):
        projeto = criar_projeto({"x": acao_ia(["cota"])})
        self.rodar(projeto, "x", executor="eco")
        self.assertEqual(eventos(projeto)[0]["executor"], "eco")

    def test_executor_desconhecido(self):
        projeto = criar_projeto({"x": acao_ia(["fantasma"])})
        with self.assertRaisesRegex(Parada, "Executor desconhecido: fantasma"):
            self.rodar(projeto, "x")

    def test_prompt_por_argumento(self):
        projeto = criar_projeto({"x": acao_ia(["argumento"], argumentos=["pedido"])})
        self.assertIn("arg:faça a b", self.rodar(projeto, "x", "a", "b").linhas)

    def test_prompt_toml_com_args_e_arquivo(self):
        toml = '''
            prompt = """
            Revise {{args}}.
            @{notas.txt}
            """
        '''
        projeto = criar_projeto({"x": acao_ia(["eco"], prompt={"toml": "p.toml", "args": "{base}"},
                                              argumentos=["base"])},
                                arquivos={"p.toml": toml, "notas.txt": "conteúdo das notas"})
        linhas = self.rodar(projeto, "x", "main").linhas
        self.assertIn("recebi:Revise main.", linhas)
        self.assertIn("conteúdo das notas", linhas)

    def test_cancelada_nao_vira_erro_de_executor(self):
        projeto = criar_projeto({"x": acao_ia(["eco"])})
        console = ConsoleDeTeste()
        console.cancelada = True
        with self.assertRaises(Cancelada):
            Motor(projeto, console).rodar("x")


class TesteProcessos(unittest.TestCase):
    def test_filhos_rodam_sem_janela_e_em_utf8(self):
        codigo = "import os, sys; sys.stdin.read(); print(os.environ.get('PYTHONIOENCODING'), 'ação')"
        projeto = criar_projeto({"x": {"argumentos": [], "etapas": [
            {"tipo": "ia", "prompt": {"texto": "oi"}, "executores": ["eco"]},
            {"tipo": "script", "comando": ["python", "-c", "import os; print(os.environ.get('PYTHONUNBUFFERED'), 'ç')"]}]}},
            executores={"eco": executor_python(codigo)})
        console = ConsoleDeTeste()
        with mock.patch("subprocess.Popen", wraps=subprocess.Popen) as popen:
            Motor(projeto, console).rodar("x")
        self.assertIn("utf-8 ação", console.linhas)
        self.assertIn("1 ç", console.linhas)
        self.assertEqual(popen.call_count, 2)
        for chamada in popen.call_args_list:
            self.assertEqual(chamada.kwargs["creationflags"], processos.SEM_JANELA)
            self.assertEqual(chamada.kwargs["env"]["PYTHONIOENCODING"], "utf-8")

    def test_processo_e_encerrado_quando_a_leitura_falha(self):
        projeto = criar_projeto({"x": acao_ia(["lento"])}, executores={
            "lento": executor_python("import time; print('começou', flush=True); time.sleep(30)")})
        console = ConsoleDeTeste()
        console.escrever = mock.Mock(side_effect=KeyboardInterrupt)
        with self.assertRaises(KeyboardInterrupt):
            Motor(projeto, console).rodar("x")
        self.assertIsNone(console.processo)
        self.assertEqual(eventos(projeto), [])

    def test_cancelamento_antes_do_fallback_nao_roda_o_proximo(self):
        projeto = criar_projeto({"x": acao_ia(["cota", "eco"])})
        console = ConsoleDeTeste()
        original = console.escrever

        def escrever(texto):
            original(texto)
            if "Passando para o próximo" in str(texto):
                console.cancelada = True

        console.escrever = escrever
        with self.assertRaises(Cancelada):
            Motor(projeto, console).rodar("x")
        self.assertEqual([e["executor"] for e in eventos(projeto)], ["cota"])


class TestePromptPorArgumento(unittest.TestCase):
    LER_ARGUMENTO = ("import pathlib, sys; pedido = sys.argv[-1]; "
                     "arquivo = pedido.split(' ')[3] if pedido.startswith('Leia o arquivo') else None; "
                     "texto = pathlib.Path(arquivo).read_text(encoding='utf-8') if arquivo else pedido; "
                     "print('arquivo' if arquivo else 'argumento', len(texto), texto[:5])")

    def rodar(self, prompt):
        projeto = criar_projeto({"x": acao_ia(["arg"], prompt={"texto": prompt})}, executores={
            "arg": {"comando": ["python", "-c", self.LER_ARGUMENTO], "stdin": False}})
        console = ConsoleDeTeste()
        Motor(projeto, console).rodar("x")
        return projeto, console.linhas

    def test_prompt_curto_vai_como_argumento(self):
        _, linhas = self.rodar("curto\ncom linhas")
        self.assertIn("argumento 16 curto", linhas)

    def test_atalho_cmd_no_windows_e_detectado(self):
        with mock.patch.object(entrega.os, "name", "nt"):
            with mock.patch.object(entrega.shutil, "which", return_value="C:\\npm\\agy.CMD"):
                self.assertTrue(entrega.passa_pelo_cmd("agy"))
            with mock.patch.object(entrega.shutil, "which", return_value="C:\\bin\\agy.exe"):
                self.assertFalse(entrega.passa_pelo_cmd("agy"))

    def test_atalho_cmd_sempre_recebe_o_prompt_por_arquivo(self):
        prompt = 'linha 1\n"aspas" & 100% | <x> ^'
        raiz = Path(tempfile.mkdtemp())
        with mock.patch.object(entrega, "passa_pelo_cmd", return_value=True):
            with entrega.entregar(["agy", "-p"], prompt, raiz, "argumento") as (comando, entrada):
                arquivo = raiz / comando[-1].split(" ")[3]
                self.assertEqual(arquivo.read_text(encoding="utf-8"), prompt)
                self.assertIsNone(entrada)
                self.assertNotIn("\n", comando[-1])
        self.assertFalse(arquivo.exists())

    def test_prompt_longo_vai_por_arquivo_temporario(self):
        projeto, linhas = self.rodar("longo" + "x" * 30000)
        self.assertIn("arquivo 30005 longo", linhas)
        self.assertEqual(list((projeto.raiz / ".ai" / "prompts").iterdir()), [])

class TesteOutrasEtapas(unittest.TestCase):
    def test_argumentos_faltando(self):
        projeto = criar_projeto({"x": acao_ia(["eco"], argumentos=["pedido"])})
        with self.assertRaisesRegex(Parada, "uso: x <pedido>"):
            Motor(projeto, ConsoleDeTeste()).rodar("x")

    def test_script_que_falha_para_e_registra(self):
        projeto = criar_projeto({"x": {"argumentos": [], "etapas": [
            {"tipo": "script", "comando": ["python", "-c", "import sys; print('rodou'); sys.exit(3)"]}]}})
        console = ConsoleDeTeste()
        with self.assertRaisesRegex(Parada, "script falhou"):
            Motor(projeto, console).rodar("x")
        self.assertIn("rodou", console.linhas)
        self.assertEqual(eventos(projeto)[0]["status"], "falhou")

    def test_encadeia_e_confirmacao(self):
        acoes = {
            "a": {"argumentos": ["n"], "etapas": [{"tipo": "manual", "texto": "passo a {n}"}]},
            "b": {"argumentos": [], "etapas": [{"tipo": "manual", "texto": "passo b"}]},
            "tudo": {"argumentos": ["n"], "encadeia": [["a", "{n}"], ["confirmar", "seguir com {n}?"], ["b"]]},
        }
        projeto = criar_projeto(acoes)
        console = ConsoleDeTeste(respostas=[True])
        Motor(projeto, console).rodar("tudo", ["7"])
        self.assertEqual(console.perguntas, ["seguir com 7?"])
        self.assertEqual([l for l in console.linhas if l.startswith("✋")], ["✋ passo a 7", "✋ passo b"])
        with self.assertRaisesRegex(Parada, "Parado a pedido do autor"):
            Motor(projeto, ConsoleDeTeste(respostas=[False])).rodar("tudo", ["7"])
        Motor(projeto, ConsoleDeTeste(), confirmar_tudo=True).rodar("tudo", ["7"])

    def test_ganchos_preparam_valores_e_verificam_gate(self):
        ganchos = '''
            def preparar(valores, raiz):
                valores["spec"] = valores["spec"].zfill(3)
                return valores

            def design_aprovado(valores, raiz):
                return (raiz / f"{valores['spec']}.ok").exists()
        '''
        projeto = criar_projeto({"plano": {"argumentos": ["spec"], "etapas": [
            {"tipo": "gate", "verifica": "design_aprovado", "texto": "design {spec} pendente"},
            {"tipo": "manual", "texto": "plano {spec}"}]}}, arquivos={"scripts/ia/ganchos.py": ganchos})
        with self.assertRaisesRegex(Parada, "design 005 pendente"):
            Motor(projeto, ConsoleDeTeste()).rodar("plano", ["5"])
        (projeto.raiz / "005.ok").write_text("", encoding="utf-8")
        console = ConsoleDeTeste()
        Motor(projeto, console).rodar("plano", ["5"])
        self.assertIn("✋ plano 005", console.linhas)

    def test_gate_sem_gancho(self):
        projeto = criar_projeto({"x": {"argumentos": [], "etapas": [{"tipo": "gate", "verifica": "nada", "texto": ""}]}})
        with self.assertRaisesRegex(Parada, "ganchos.py"):
            Motor(projeto, ConsoleDeTeste()).rodar("x")


class TesteCLI(unittest.TestCase):
    def cli(self, *argumentos):
        saida, erro = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(saida), contextlib.redirect_stderr(erro):
            codigo = principal(list(argumentos))
        return codigo, saida.getvalue(), erro.getvalue()

    def test_rotas_uso_e_registrar(self):
        projeto = criar_projeto({"commit": acao_ia(["cota", "eco"])})
        codigo, saida, _ = self.cli("rotas", "--projeto", str(projeto.raiz))
        self.assertEqual(codigo, 0)
        self.assertIn("cota/eco", saida)
        self.assertEqual(self.cli("uso", "--projeto", str(projeto.raiz))[0], 1)
        self.cli("registrar", "explorar", "explorador", "ok", "12", "--projeto", str(projeto.raiz))
        codigo, saida, _ = self.cli("uso", "--projeto", str(projeto.raiz))
        self.assertIn("explorador", saida)
        self.assertEqual(eventos(projeto)[0]["segundos"], 12)

    def test_erro_vira_codigo_de_saida(self):
        projeto = criar_projeto({"x": acao_ia(["quebra"])})
        codigo, _, erro = self.cli("x", "--projeto", str(projeto.raiz))
        self.assertEqual(codigo, 1)
        self.assertIn("quebra terminou com código 2", erro)

    def test_migrar_copia_executores_do_fluxo_legado(self):
        legado = '''
            FERRAMENTAS = "Read Grep"
            EXECUTORES = {
                "haiku": {"comando": ["claude", "-p", "--allowedTools", FERRAMENTAS], "stdin": True},
                "opus-interativo": {"comando": ["claude", "--model", "opus"], "interativo": True},
            }

            if __name__ == "__main__":
                raise SystemExit("não deveria rodar")
        '''
        projeto = criar_projeto({"x": acao_ia(["haiku"])}, executores=False,
                                arquivos={"scripts/ia/fluxo.py": legado})
        codigo, saida, _ = self.cli("migrar", "--projeto", str(projeto.raiz))
        self.assertEqual(codigo, 0)
        rotas = json.loads(projeto.arquivo_rotas.read_text(encoding="utf-8"))
        self.assertEqual(rotas["executores"]["haiku"]["comando"][-1], "Read Grep")
        self.assertTrue(rotas["executores"]["opus-interativo"]["interativo"])
        self.assertIn("já tem executores", self.cli("migrar", "--projeto", str(projeto.raiz))[1])

    def test_roda_como_modulo(self):
        projeto = criar_projeto({"x": acao_ia(["eco"])})
        resultado = subprocess.run([sys.executable, "-m", "orquestra.motor", "x", "--simular", "--projeto",
                                    str(projeto.raiz)], cwd=RAIZ_ORQUESTRA, capture_output=True, text=True,
                                   encoding="utf-8", errors="replace")
        self.assertEqual(resultado.returncode, 0, resultado.stderr)
        self.assertIn("▶ x: eco", resultado.stdout)


class TesteAtalho(unittest.TestCase):
    def test_fluxo_do_orquestra_e_o_atalho(self):
        atalho = RAIZ_ORQUESTRA / "orquestra" / "motor" / "atalho.py"
        fluxo = RAIZ_ORQUESTRA / "scripts" / "ia" / "fluxo.py"
        self.assertEqual(fluxo.read_text(encoding="utf-8"), atalho.read_text(encoding="utf-8"))

    def test_atalho_de_outro_projeto_acha_o_orquestra(self):
        projeto = criar_projeto({"x": acao_ia(["eco"])})
        fluxo = projeto.arquivo_rotas.with_name("fluxo.py")
        fluxo.write_text((RAIZ_ORQUESTRA / "orquestra" / "motor" / "atalho.py").read_text(encoding="utf-8"),
                         encoding="utf-8")
        ambiente = {**os.environ, "ORQUESTRA": str(RAIZ_ORQUESTRA)}
        resultado = subprocess.run([sys.executable, str(fluxo), "x"], cwd=tempfile.gettempdir(), env=ambiente,
                                   capture_output=True, text=True, encoding="utf-8",
                                   errors="replace")
        self.assertEqual(resultado.returncode, 0, resultado.stderr)
        self.assertIn("recebi:faça {pedido}", resultado.stdout)
        self.assertEqual(eventos(projeto)[0]["executor"], "eco")

    def test_atalho_sem_orquestra_explica_o_que_fazer(self):
        projeto = criar_projeto({"x": acao_ia(["eco"])})
        fluxo = projeto.arquivo_rotas.with_name("fluxo.py")
        fluxo.write_text((RAIZ_ORQUESTRA / "orquestra" / "motor" / "atalho.py").read_text(encoding="utf-8"),
                         encoding="utf-8")
        dados = Path(tempfile.mkdtemp())
        (dados / "instalacao.json").write_text("{", encoding="utf-8")
        ambiente = {**os.environ, "ORQUESTRA": "", "ORQUESTRA_DADOS": str(dados), "PYTHONIOENCODING": "cp1252"}
        resultado = subprocess.run([sys.executable, str(fluxo), "x"], env=ambiente, capture_output=True, text=True,
                                   encoding="utf-8", errors="replace")
        self.assertEqual(resultado.returncode, 1)
        self.assertIn("Não achei o Orquestra", resultado.stderr)


if __name__ == "__main__":
    unittest.main()

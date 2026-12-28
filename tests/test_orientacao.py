import json
import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import mock

from orquestra import armazenamento, execucoes, orientacao, projetos, rotas, servidor
from orquestra.api import Requisicao
from orquestra.execucoes import diario


def _chamar(metodo, caminho, corpo=None, consulta=None):
    tratar, grupos = servidor.ROTEADOR.encontrar(metodo, caminho)
    return tratar(Requisicao(corpo or {}, consulta or {}), *grupos)


class TesteOrientacao(unittest.TestCase):
    def setUp(self):
        pasta_dados = tempfile.TemporaryDirectory()
        pasta_proj = tempfile.TemporaryDirectory()
        self.addCleanup(pasta_dados.cleanup)
        self.addCleanup(pasta_proj.cleanup)
        ambiente = mock.patch.dict(os.environ, {"ORQUESTRA_DADOS": pasta_dados.name})
        ambiente.start()
        self.addCleanup(ambiente.stop)
        self.raiz = Path(pasta_proj.name)

    def _criar_projeto(self, rotas_dict, eventos=None, com_git=False):
        (self.raiz / "scripts" / "ia").mkdir(parents=True, exist_ok=True)
        (self.raiz / "scripts" / "ia" / "rotas.json").write_text(
            json.dumps(rotas_dict, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        if eventos is not None:
            log = self.raiz / ".ai" / "logs" / "fluxo.jsonl"
            log.parent.mkdir(parents=True, exist_ok=True)
            log.write_text("\n".join(eventos) + "\n", encoding="utf-8")
        dados = {
            "nome": "Projeto Teste",
            "caminho": str(self.raiz),
            "rotas": "scripts/ia/rotas.json",
        }
        if com_git:
            dados["repositorio"] = "dono/repo"
        return projetos.salvar(dados)

    def test_cenarios_a_ate_d(self):
        a = orientacao.resolver_estado(
            {
                "processo": "encerrado",
                "entrega": "registrada",
                "decisao": "pendente",
                "sessao": "trocar",
                "tarefa": "SUP-03",
            },
            contexto={"objeto": "encaixe", "proxima_tarefa": "SUP-04"},
        )
        self.assertEqual(a["acao"], "Revisar encaixe")
        self.assertEqual(a["proxima"], "SUP-04 bloqueada")
        self.assertEqual(a["aviso"], "Nova sessão antes de executar")

        b = orientacao.resolver_estado(
            {"processo": "ativo", "entrega": "ausente", "executor": "Claude"}
        )
        self.assertEqual(b["acao"], "Acompanhar")
        self.assertFalse(b["disparo"])
        self.assertEqual(b["texto"], "Nenhuma ação necessária")

        c = orientacao.resolver_estado(
            {"processo": "ativo", "entrega": "registrada", "terminal_aberto": True}
        )
        self.assertEqual(c["acao"], "Fechar terminal")
        self.assertFalse(c["disparo"])
        self.assertIn("Entrega registrada", c["texto"])

        d = orientacao.resolver_estado(
            {
                "processo": "encerrado",
                "entrega": "ausente",
                "evidencia_obrigatoria": True,
            }
        )
        self.assertEqual(d["acao"], "Retomar tarefa")
        self.assertFalse(d["concluir"])

    def test_cenarios_e_ate_h(self):
        e = orientacao.resolver_estado({"motivo": "autenticacao", "reserva": "Codex"})
        self.assertEqual(e["acao"], "Verificar acesso")
        self.assertFalse(e["trocar_executor"])
        self.assertFalse(e["disparo"])

        f = orientacao.resolver_estado(
            {"hooks_configurados": 3, "recibos": None, "delegacao": "relatada"}
        )
        self.assertIsNone(f["observabilidade"]["execucoes_confirmadas"])
        self.assertEqual(f["observabilidade"]["delegacao"], "Sem confirmação")

        g = orientacao.resolver_estado(
            {"decisao": "aprovada", "versao_aprovada": "V02", "versao_atual": "V03"}
        )
        self.assertEqual(g["acao"], "Revisar nova versão")
        self.assertFalse(g["replicar"])
        self.assertEqual(g["eixos"]["entrega"], "desatualizada")

        h = orientacao.resolver_estado(
            {
                "processo": "desconhecido",
                "reserva_ativa": True,
                "ultima_leitura": "vencida",
            }
        )
        self.assertEqual(h["acao"], "Conferir sessão")
        self.assertFalse(h["disparo"])

    def test_separacao_terminal_cli_modelo_e_preservacao_legada(self):
        etapa = {"tipo": "ia", "prompt": {"texto": "x"}}
        etapa["executores"] = ["claude", "codex", "sonnet"]
        cmd_cl = ["ptyxis", "--standalone", "--", "claude", "--model", "opus"]
        cmd_cx = ["ptyxis", "--standalone", "--", "codex", "-m", "o3"]
        rotas_dict = {
            "acoes": {"a": {"descricao": "A", "etapas": [etapa]}},
            "executores": {
                "claude": {"comando": cmd_cl, "interativo": True},
                "codex": {"comando": cmd_cx, "interativo": False},
                "sonnet": {"comando": ["claude", "-p", "--model", "sonnet"]},
            },
        }
        proj = self._criar_projeto(rotas_dict)
        lista = {e["nome"]: e for e in rotas.executores(proj)}
        self.assertEqual(lista["claude"]["cli"], "claude")
        self.assertEqual(lista["claude"]["modelo"], "opus")
        self.assertEqual(lista["claude"]["terminal"], "ptyxis")
        self.assertTrue(lista["claude"]["interativo"])
        self.assertEqual(lista["codex"]["modelo"], "o3")
        self.assertEqual(lista["codex"]["terminal"], "ptyxis")
        self.assertEqual(lista["sonnet"]["cli"], "claude")
        self.assertNotIn("terminal", lista["sonnet"])

    def test_ultimo_script_nao_apaga_autor_ia_e_ignora_corrompidos(self):
        etapa = {"tipo": "ia", "prompt": {"texto": "x"}, "executores": ["claude"]}
        rotas_dict = {
            "acoes": {
                "SUP-01": {
                    "descricao": "Regras · Comparar",
                    "criterios": ["Evidência"],
                    "etapas": [etapa],
                },
                "controle": {
                    "descricao": "Controle",
                    "etapas": [{"tipo": "script", "comando": ["python", "c.py"]}],
                },
            },
            "executores": {"claude": {"comando": ["claude"], "stdin": True}},
        }
        def ev(ac, ex, q):
            return json.dumps(
                {"acao": ac, "executor": ex, "status": "ok", "quando": q}
            )
        eventos = [
            "linha-invalida-json",
            ev("SUP-01", "claude", "2026-12-28T10:00:00"),
            ev("SUP-01", "script", "2026-12-28T10:01:00"),
            ev("controle", "script", "2026-12-28T10:02:00"),
        ]
        projeto = self._criar_projeto(rotas_dict, eventos=eventos)
        fases = {f["nome"]: f for f in rotas.fases(projeto)["fases"]}
        self.assertEqual(fases["SUP-01"]["ultima"]["executor"], "claude")
        self.assertEqual(
            fases["SUP-01"]["ultima"]["ultimo_script"]["executor"], "script"
        )
        leitura = orientacao.ler_orientacao(projeto)
        self.assertEqual(leitura["andamento"], {"entregues": 1, "total": 1})
        self.assertEqual(len(leitura["auxiliares"]), 1)
        self.assertIsNone(leitura["etapas"][0]["executor"]["modelo_efetivo"])

    def test_pureza_sem_escrita_e_fontes_ausentes(self):
        etapa = {"tipo": "ia", "prompt": {"texto": "x"}, "executores": ["claude"]}
        rotas_dict = {
            "acoes": {"etapa1": {"descricao": "Etapa 1", "etapas": [etapa]}},
            "executores": {"claude": {"comando": ["claude"], "stdin": True}},
        }
        projeto = self._criar_projeto(rotas_dict)
        self.assertFalse(armazenamento.caminho("estado.sqlite3").exists())
        leitura = orientacao.ler_orientacao(projeto)
        self.assertFalse(armazenamento.caminho("estado.sqlite3").exists())
        self.assertFalse(
            armazenamento.caminho(f"progresso/{projeto['id']}.json").exists()
        )
        self.assertEqual(leitura["origens"]["motor"], "ausente")
        self.assertEqual(leitura["origens"]["projeto"], "ausente")
        self.assertIsNone(leitura["observabilidade"]["execucoes_confirmadas"])
        self.assertEqual(leitura["observabilidade"]["delegacao"], "Desconhecida")

    def test_queda_entre_efeito_e_registro_e_simulacao_nao_conta(self):
        rotas_dict = {
            "acoes": {
                "SUP-01": {
                    "descricao": "Tarefa 1",
                    "criterios": ["Evidência"],
                    "etapas": [
                        {
                            "tipo": "ia",
                            "prompt": {"texto": "x"},
                            "executores": ["claude"],
                        }
                    ],
                }
            },
            "executores": {"claude": {"comando": ["claude"], "stdin": True}},
        }
        projeto = self._criar_projeto(rotas_dict)
        simulada = execucoes.Execucao(
            projeto, "sim", {}, "fluxo", acao="SUP-01", simulada=True
        )
        execucoes.historico.gravar(simulada.registro_final("ok"), ["simulada"])
        leitura_sim = orientacao.ler_orientacao(projeto)
        self.assertEqual(leitura_sim["andamento"]["entregues"], 0)

        pendente = execucoes.Execucao(projeto, "SUP-01", {}, "fluxo", acao="SUP-01")
        diario.iniciar(pendente)
        leitura_queda = orientacao.ler_orientacao(projeto)
        self.assertEqual(leitura_queda["destaque"]["acao"], "Conferir sessão")
        self.assertFalse(leitura_queda["destaque"]["disparo"])

    def test_seguranca_adaptador_e_controle_local(self):
        temp_ext = tempfile.TemporaryDirectory()
        self.addCleanup(temp_ext.cleanup)
        externo = Path(temp_ext.name)
        segredo = externo / "segredo.json"
        segredo.write_text('{"entrega": "VAZOU"}', encoding="utf-8")

        projeto = self._criar_projeto({"acoes": {}})
        self.assertIsNone(rotas.ler_json_local(projeto, "../segredo.json"))
        self.assertIsNone(rotas.ler_json_local(projeto, str(segredo)))

        link = self.raiz / "atalho.json"
        try:
            link.symlink_to(segredo)
        except (OSError, NotImplementedError):
            pass
        else:
            self.assertIsNone(rotas.ler_json_local(projeto, "atalho.json"))

        grande = self.raiz / "grande.json"
        grande.write_text('{"a": "' + ("x" * 140000) + '"}', encoding="utf-8")
        self.assertIsNone(rotas.ler_json_local(projeto, "grande.json"))

        html_falso = self.raiz / "pagina.html"
        html_falso.write_text("<html><script>alert(1)</script></html>")
        self.assertIsNone(rotas.ler_json_local(projeto, "pagina.html"))

    def test_concorrencia_leitura_e_rotas_http(self):
        rotas_dict = {
            "acoes": {
                "SUP-01": {"descricao": "Etapa 1", "etapas": []},
            }
        }
        projeto = self._criar_projeto(rotas_dict)
        with ThreadPoolExecutor(max_workers=4) as pool:
            resultados = list(
                pool.map(lambda _: orientacao.ler_orientacao(projeto), range(8))
            )
        self.assertTrue(all(r["esquema"] == 1 for r in resultados))

        direto = _chamar("GET", f"/api/projetos/{projeto['id']}/orientacao")
        self.assertEqual(direto["projeto"]["id"], projeto["id"])
        com_resumo = _chamar(
            "GET",
            f"/api/projetos/{projeto['id']}/fluxo",
            consulta={"resumo": ["1"]},
        )
        self.assertIn("orientacao", com_resumo)


if __name__ == "__main__":
    unittest.main()

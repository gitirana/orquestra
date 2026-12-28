import os
import tempfile
import unittest
from unittest import mock

import apoio

from orquestra import erros, planos, projetos, servidor
from orquestra.api import Requisicao


def _chamar(metodo, caminho, corpo=None):
    tratar, grupos = servidor.ROTEADOR.encontrar(metodo, caminho)
    return tratar(Requisicao(corpo or {}), *grupos)


class TestePlanos(unittest.TestCase):
    def setUp(self):
        pasta_dados = tempfile.TemporaryDirectory()
        self.addCleanup(pasta_dados.cleanup)
        ambiente = mock.patch.dict(os.environ, {"ORQUESTRA_DADOS": pasta_dados.name})
        ambiente.start()
        self.addCleanup(ambiente.stop)

    def test_rascunho_sem_pasta_e_respostas_nao_sobrescritas(self):
        criado = planos.salvar({"nome": "Radar de Vagas", "descricao": "App local", "receita": "feature"})
        self.assertEqual(len(criado["id"]), 8)
        self.assertEqual(len(planos.listar()), 1)

        atualizado = planos.salvar({"id": criado["id"], "nome": "Radar de Vagas", "respostas": {"ambiente": "Local no navegador"}})
        self.assertEqual(atualizado["respostas"], {"ambiente": "Local no navegador"})
        self.assertEqual(atualizado["receita"], "feature")
        self.assertEqual(atualizado["descricao"], "App local")

        atualizado2 = planos.salvar({"id": criado["id"], "nome": "Radar de Vagas", "respostas": {"revisao": "Sim, revisão cruzada"}})
        self.assertEqual(atualizado2["respostas"], {"ambiente": "Local no navegador", "revisao": "Sim, revisão cruzada"})

        with self.assertRaises(ValueError):
            planos.salvar({"nome": "   "})

    def test_vincular_preserva_id_e_remove_rascunho(self):
        rascunho = planos.salvar({"nome": "Monitor LLM", "descricao": "Controle de cota"})
        pasta = tempfile.mkdtemp()
        self.addCleanup(lambda: os.rmdir(pasta) if os.path.exists(pasta) else None)

        projeto = planos.vincular(rascunho["id"], {"caminho": pasta})
        self.assertEqual(projeto["id"], rascunho["id"])
        self.assertEqual(projeto["nome"], "Monitor LLM")
        self.assertIsNotNone(projetos.obter(rascunho["id"]))
        self.assertIsNone(planos.obter(rascunho["id"]))

        with self.assertRaises(erros.NaoEncontrado):
            planos.vincular("inexistente", {"caminho": pasta})

    def test_rotas_http_planos_e_estado(self):
        salvo = _chamar("POST", "/api/planos", {"nome": "Ideia HTTP", "receita": "feature"})
        estado = _chamar("GET", "/api/estado")
        self.assertEqual(estado["rascunhos"][0]["id"], salvo["id"])
        self.assertEqual(_chamar("GET", "/api/planos")[0]["nome"], "Ideia HTTP")
        self.assertEqual(_chamar("DELETE", f"/api/planos/{salvo['id']}"), {"ok": True})
        self.assertEqual(_chamar("GET", "/api/planos"), [])

    def test_m2_entrevista_perfis_e_preservacao_cenario_i(self):
        criado = planos.salvar({
            "nome": "Painel Local",
            "descricao": "Acompanhar custos sem nuvem",
            "perfil": "pesquisa",
            "ficha": {"publico": "Uso próprio", "escopo_v1": ["Ler logs", "Mostrar resumo"]},
            "notas_privadas": "SEGREDO_LOCAL_NAO_EXPORTAR",
        })
        enr = planos.enriquecer(criado)
        self.assertEqual(enr["perfil"]["id"], "pesquisa")
        self.assertTrue(enr["perfil_detalhe"]["permite_sem_deploy"])
        self.assertLessEqual(len(enr["lacunas"]["rodada"]), 3)
        self.assertEqual(enr["ficha"]["objetivo"], "Acompanhar custos sem nuvem")

        atualizado = planos.salvar({
            "id": criado["id"],
            "perfil": "interface",
            "respostas": {"ambiente": "Local no navegador"},
        })
        self.assertEqual(atualizado["ficha"]["publico"], "Uso próprio")
        self.assertEqual(atualizado["ficha"]["escopo_v1"], ["Ler logs", "Mostrar resumo"])
        self.assertEqual(atualizado["notas_privadas"], "SEGREDO_LOCAL_NAO_EXPORTAR")
        self.assertEqual(atualizado["perfil"]["id"], "interface")

    def test_m2_revisoes_congelamento_comparacao_e_exportacao(self):
        criado = planos.salvar({
            "nome": "Orquestra M2",
            "ficha": {"objetivo": "V1 inicial", "escopo_v1": ["Rascunho"]},
            "notas_privadas": "CHAVE_SECRETA_PRIVADA",
        })
        r1_prop = planos.propor_revisao(criado["id"], "Proposta inicial")
        self.assertEqual(len(r1_prop["revisoes"]), 1)
        self.assertFalse(r1_prop["revisoes"][0]["congelada"])

        aprovado = planos.aprovar_revisao(criado["id"], 1)
        self.assertEqual(aprovado["revisao_aprovada"], 1)
        self.assertTrue(aprovado["revisoes"][0]["congelada"])
        self.assertFalse(aprovado["revisoes"][0]["autorizacao_publicacao"])

        planos.salvar({
            "id": criado["id"],
            "ficha": {"objetivo": "V2 expandida", "escopo_v1": ["Rascunho", "Comparador"]},
        })
        reaberto = planos.obter(criado["id"])
        self.assertEqual(reaberto["revisoes"][0]["ficha"]["objetivo"], "V1 inicial")

        diff = planos.comparar_revisoes(criado["id"], "R1", "atual")
        self.assertGreaterEqual(diff["alteracoes"], 2)
        obj_diff = next(d for d in diff["diferencas"] if d["campo"] == "ficha.objetivo")
        self.assertEqual(obj_diff["tipo"], "alterado")

        exp = planos.exportar(criado["id"])
        self.assertNotIn("CHAVE_SECRETA_PRIVADA", exp["markdown"])
        self.assertNotIn("CHAVE_SECRETA_PRIVADA", str(exp["json"]))
        self.assertIn("notas_privadas", exp["excluidos"])

    def test_m2_importar_texto_e_auditar_pasta_sem_gravar_cenario_j(self):
        importado = planos.importar_texto({"conteudo": "# Ideia Markdown\nResumo curto\n- Item A\n- Item B"})
        self.assertEqual(importado["nome"], "Ideia Markdown")
        self.assertEqual(importado["ficha"]["escopo_v1"], ["Item A", "Item B"])

        with tempfile.TemporaryDirectory() as pasta:
            readme = os.path.join(pasta, "README.md")
            with open(readme, "w", encoding="utf-8") as f:
                f.write("# Projeto Existente\nDescrição real")
            mtime_antes = os.stat(readme).st_mtime_ns

            fora = tempfile.NamedTemporaryFile(delete=False)
            fora.write(b"SEGREDO_EXTERNO")
            fora.close()
            self.addCleanup(lambda: os.path.exists(fora.name) and os.unlink(fora.name))
            os.symlink(fora.name, os.path.join(pasta, "AGENTS.md"))

            res = _chamar("POST", "/api/planos/importar", {"modo": "pasta", "caminho": pasta, "salvar_rascunho": True})
            aud = res["auditoria"]
            self.assertTrue(aud["somente_leitura"])
            self.assertEqual([a["caminho"] for a in aud["arquivos_encontrados"]], ["README.md"])
            self.assertTrue(any(i["caminho"] == "AGENTS.md" and i["motivo"] == "fora_da_raiz" for i in aud["ignorados"]))
            self.assertEqual(os.stat(readme).st_mtime_ns, mtime_antes)
            self.assertEqual(set(os.listdir(pasta)), {"README.md", "AGENTS.md"})
            self.assertEqual(res["rascunho"]["nome"], os.path.basename(pasta))

    def test_m2_rotas_http_completas(self):
        perfis = _chamar("GET", "/api/planos/perfis")
        self.assertEqual(len(perfis), 4)
        plano = _chamar("POST", "/api/planos", {"nome": "HTTP M2", "perfil": "servico"})
        self.assertEqual(plano["perfil"]["id"], "servico")
        _chamar("POST", f"/api/planos/{plano['id']}/revisoes", {"nota": "R1"})
        aprovado = _chamar("POST", f"/api/planos/{plano['id']}/aprovar", {"numero": 1})
        self.assertEqual(aprovado["revisao_aprovada"], 1)
        comp = _chamar("GET", f"/api/planos/{plano['id']}/comparar")
        self.assertEqual(comp["de"], "R1")
        exp = _chamar("GET", f"/api/planos/{plano['id']}/exportar")
        self.assertIn("# HTTP M2", exp["markdown"])


if __name__ == "__main__":
    unittest.main()

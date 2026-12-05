import unittest

import apoio

from orquestra import notas, referencias


def textos(segmentos):
    return [(s["tipo"], s["texto"]) for s in segmentos]


class TesteSegmentar(unittest.TestCase):
    def test_reconhece_cada_tipo_de_referencia(self):
        linha = "Ver #12, PR #8 e exec:ab12 em `docs/a.md` (https://x.dev/a)."
        self.assertEqual(textos(referencias.segmentar(linha, "dono/repo")), [
            ("texto", "Ver "), ("issue", "#12"), ("texto", ", "), ("pr", "PR #8"), ("texto", " e "),
            ("execucao", "execução ab12"), ("texto", " em "), ("arquivo", "docs/a.md"), ("texto", " ("),
            ("link", "https://x.dev/a"), ("texto", ")."),
        ])

    def test_links_do_github_usam_o_repositorio(self):
        issue, pr = [s for s in referencias.segmentar("#3 PR #4", "dono/repo") if s["tipo"] != "texto"]
        self.assertEqual((issue["url"], pr["url"]), ("https://github.com/dono/repo/issues/3", "https://github.com/dono/repo/pull/4"))

    def test_codigo_que_nao_e_arquivo_e_ancora_nao_viram_issue(self):
        self.assertEqual(textos(referencias.segmentar("rode `npm test` e veja a/#5 e &#39;")),
                         [("texto", "rode "), ("codigo", "npm test"), ("texto", " e veja a/#5 e &#39;")])

    def test_linha_sem_referencias(self):
        self.assertEqual(textos(referencias.segmentar("só texto")), [("texto", "só texto")])


class TesteNotas(unittest.TestCase):
    def test_separa_secoes_e_marcadores(self):
        texto = "Introdução solta\n\n## Objetivo\n- Painel local #2\n\n## Vazia\n\n### Como rodar\npython app.py"
        secoes = notas.estruturar(texto, "d/r")
        self.assertEqual([s["titulo"] for s in secoes], ["Notas", "Objetivo", "Como rodar"])
        item = secoes[1]["itens"][0]
        self.assertTrue(item["marcador"])
        self.assertEqual(textos(item["segmentos"]), [("texto", "Painel local "), ("issue", "#2")])
        self.assertFalse(secoes[2]["itens"][0]["marcador"])

    def test_texto_vazio_e_modelo(self):
        self.assertEqual(notas.estruturar(""), [])
        self.assertEqual(notas.estruturar(notas.modelo()), [])
        self.assertIn("## Objetivo", notas.modelo())

    def test_projeto_ganha_secoes_sem_perder_o_texto(self):
        projeto = notas.com_secoes({"notas": "## A\nx", "repositorio": ""})
        self.assertEqual((projeto["notas"], projeto["secoes"][0]["titulo"]), ("## A\nx", "A"))

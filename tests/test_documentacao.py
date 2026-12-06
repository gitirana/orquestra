import tempfile
import unittest
from pathlib import Path

import apoio

from orquestra import documentacao, erros


def projeto_com(arquivos):
    raiz = Path(tempfile.mkdtemp())
    for nome, texto in arquivos.items():
        arquivo = raiz / nome
        arquivo.parent.mkdir(parents=True, exist_ok=True)
        arquivo.write_text(texto, encoding="utf-8")
    return {"caminho": str(raiz)}


class TesteDocumentacao(unittest.TestCase):
    def test_agrupa_specs_adrs_requisitos_e_guias(self):
        projeto = projeto_com({
            "README.md": "# Meu app\n",
            "specs/002-diario/spec.md": "# Diário\n",
            "docs/adr/004-serverpod.md": "# Serverpod\n",
            "docs/requisitos-mvp.md": "# Requisitos MVP\n",
            "docs/node_modules/x.md": "# x\n",
            "src/ignorado.md": "# fora\n",
        })
        grupos = {g["nome"]: [a["caminho"] for a in g["arquivos"]] for g in documentacao.listar(projeto)["grupos"]}
        self.assertEqual(grupos, {
            "Specs": ["specs/002-diario/spec.md"],
            "Decisões (ADRs)": ["docs/adr/004-serverpod.md"],
            "Requisitos e plano": ["docs/requisitos-mvp.md"],
            "Guias": ["README.md"],
        })

    def test_titulo_vem_do_primeiro_cabecalho_ou_do_nome(self):
        projeto = projeto_com({"docs/a.md": "# Título A\n", "docs/sem-titulo.md": "texto"})
        titulos = [a["titulo"] for g in documentacao.listar(projeto)["grupos"] for a in g["arquivos"]]
        self.assertEqual(sorted(titulos), ["Título A", "sem-titulo"])

    def test_pasta_inexistente_devolve_lista_vazia(self):
        self.assertEqual(documentacao.listar({"caminho": "/nao/existe"}), {"grupos": []})

    def test_abrir_le_o_markdown_e_recusa_fora_do_projeto(self):
        projeto = projeto_com({"docs/a.md": "# A\n", "docs/b.txt": "x"})
        self.assertEqual(documentacao.abrir(projeto, "docs/a.md")["texto"], "# A\n")
        for caminho in ("../fora.md", "docs/b.txt", "docs/nao.md", ""):
            with self.assertRaises(erros.NaoEncontrado):
                documentacao.abrir(projeto, caminho)


if __name__ == "__main__":
    unittest.main()

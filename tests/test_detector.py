import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import apoio

from orquestra import detector, gh
from orquestra.detector import links, readme


def pasta_com(**arquivos):
    raiz = Path(tempfile.mkdtemp())
    for nome, conteudo in arquivos.items():
        arquivo = raiz / nome.replace("__", "/")
        arquivo.parent.mkdir(parents=True, exist_ok=True)
        arquivo.write_text(conteudo, encoding="utf-8")
    return raiz


class TesteDeteccaoLocal(unittest.TestCase):
    def test_detecta_ferramentas_links_e_notas_sem_github(self):
        raiz = pasta_com(**{
            "CLAUDE.md": "Figma: https://www.figma.com/design/abc123/Buffd?node-id=1-2",
            "AGENTS.md": "x",
            "pubspec.yaml": "dependencies:\n  flutter:\n    sdk: flutter\n",
            "README.md": "# App\n\n[![ci](https://img.shields.io/x)](y)\n\nDiário **social** de [jogos](z). Feito em Flutter.\n\n## Mais\n",
        })
        (raiz / ".specify").mkdir()
        dados = detector.detectar(str(raiz))
        self.assertEqual(dados["notas"], "Diário social de jogos. Feito em Flutter.")
        self.assertEqual(dados["links"], [{"rotulo": "Figma: Buffd", "url": "https://www.figma.com/design/abc123/Buffd?node-id=1-2"}])
        for ferramenta in ("Claude Code", "Codex CLI", "GitHub Spec Kit", "Flutter", "Dart", "Figma"):
            self.assertIn(ferramenta, dados["ferramentas"])
        self.assertEqual(dados["repositorio"], "")

    def test_pasta_inexistente(self):
        with self.assertRaises(ValueError):
            detector.detectar("/caminho/que/nao/existe")

    def test_detecta_rotas_e_ferramentas_node(self):
        raiz = pasta_com(**{"scripts__ia__rotas.json": "{}", "package.json": '{"dependencies": {"react": "1", "vite": "2"}}'})
        dados = detector.detectar(str(raiz))
        self.assertEqual(dados["rotas"], "scripts/ia/rotas.json")
        self.assertEqual(dados["ferramentas"], ["Node.js", "React", "Vite"])


class TesteReadme(unittest.TestCase):
    def test_prefere_a_citacao_do_topo(self):
        raiz = pasta_com(**{"README.md": "# X\n\nParágrafo comum com mais de trinta caracteres.\n\n> Frase de efeito do projeto, longa o bastante.\n"})
        self.assertEqual(readme.notas(raiz), "Frase de efeito do projeto, longa o bastante.")

    def test_corta_no_fim_de_uma_frase(self):
        texto = "Primeira frase com algum conteúdo. " * 20
        raiz = pasta_com(**{"README.md": texto})
        notas = readme.notas(raiz)
        self.assertLessEqual(len(notas), readme.LIMITE_NOTAS)
        self.assertTrue(notas.endswith("conteúdo."))

    def test_sem_readme(self):
        self.assertEqual(readme.notas(pasta_com()), "")


class TesteLinks(unittest.TestCase):
    def test_rotulos_por_dominio(self):
        self.assertEqual(links.rotulo("https://app.vercel.app/x"), "Vercel")
        self.assertEqual(links.rotulo("https://www.figma.com/board/k/Mapa-Mental"), "FigJam: Mapa Mental")
        self.assertEqual(links.rotulo("https://www.figma.com/"), "Figma")
        self.assertIsNone(links.rotulo("https://desconhecido.dev"))

    def test_links_nomeados_so_do_topo_do_readme(self):
        raiz = pasta_com(**{"README.md": "[Site](https://meu.dev) ![logo](https://meu.dev/l.png) [CI](https://github.com/a/b)\n"
                                         "[Img](https://meu.dev/a.svg)\n\n## Seção\n\n[Outro](https://outro.dev)\n"})
        self.assertEqual(links.da_pasta(raiz), [{"rotulo": "Site", "url": "https://meu.dev"}])

    def test_sem_repetidos_ignora_barra_e_caixa(self):
        lista = [{"rotulo": "a", "url": "https://X.dev/"}, {"rotulo": "b", "url": "https://x.dev"}]
        self.assertEqual(links.sem_repetidos(lista), [lista[0]])


class TesteRepositorio(unittest.TestCase):
    def criar_repositorio(self, remoto):
        raiz = pasta_com()
        subprocess.run(["git", "init", "-q", str(raiz)], check=True)
        subprocess.run(["git", "-C", str(raiz), "remote", "add", "origin", remoto], check=True)
        return raiz

    def test_usa_o_github_quando_ha_remoto(self):
        raiz = self.criar_repositorio("git@github.com:dono/app.git")
        respostas = {
            "repo": {"url": "https://github.com/dono/app", "homepageUrl": "https://app.vercel.app", "description": "Um app"},
            "api": {"data": {"repository": {"projectsV2": {"nodes": [
                {"number": 3, "title": "Roadmap", "closed": False, "owner": {"__typename": "User", "login": "dono"}},
                {"number": 1, "title": "Velho", "closed": True, "owner": {}}]}}}},
        }
        with mock.patch.object(gh, "consultar_ou_nada", lambda argumentos, timeout: respostas[argumentos[0]]):
            dados = detector.detectar(str(raiz))
        self.assertEqual(dados["repositorio"], "dono/app")
        self.assertEqual(dados["notas"], "Um app")
        self.assertEqual(dados["projeto_github"], {"dono": "dono", "numero": "3"})
        self.assertEqual([l["rotulo"] for l in dados["links"]],
                         ["Repositório", "Vercel", "Issues", "Pull requests", "Project: Roadmap"])

    def test_github_indisponivel_mantem_links_basicos(self):
        raiz = self.criar_repositorio("https://github.com/dono/app")
        with mock.patch.object(gh, "consultar_ou_nada", lambda argumentos, timeout: None):
            dados = detector.detectar(str(raiz))
        self.assertEqual(dados["links"][0], {"rotulo": "Repositório", "url": "https://github.com/dono/app"})
        self.assertIsNone(dados["projeto_github"])


class TesteClienteGh(unittest.TestCase):
    def setUp(self):
        gh.limpar_cache()
        self.chamadas = 0

    def resposta(self, codigo=0, saida="[1]"):
        def rodar(comando, timeout):
            self.chamadas += 1
            return subprocess.CompletedProcess(comando, codigo, saida, "erro do gh")
        return mock.patch.object(gh.processos, "rodar", rodar)

    def test_cache_respeita_ttl_e_forcar(self):
        with self.resposta():
            self.assertEqual(gh.consultar(["pr", "list"], ttl=60), [1])
            gh.consultar(["pr", "list"], ttl=60)
            self.assertEqual(self.chamadas, 1)
            gh.consultar(["pr", "list"], ttl=60, forcar=True)
            self.assertEqual(self.chamadas, 2)

    def test_erros_viram_erro_github(self):
        with self.resposta(codigo=1):
            with self.assertRaisesRegex(gh.ErroGitHub, "erro do gh"):
                gh.consultar(["pr", "list"])
            self.assertIsNone(gh.consultar_ou_nada(["pr", "list"]))
        with self.resposta(saida="não é json"):
            with self.assertRaises(gh.ErroGitHub):
                gh.consultar(["pr", "list"])


if __name__ == "__main__":
    unittest.main()

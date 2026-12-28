import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from orquestra.api import Requisicao, criar_roteador


class PilotControlTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name) / "project"
        self.control_file = root / "atlas" / "controle.json"
        self.control_file.parent.mkdir(parents=True)
        self.routes_file = root / "rotas.json"
        self.project = {"id": "piloto", "caminho": str(root), "rotas": "rotas.json"}
        self.control = {
            "sessao": "Sessão de teste",
            "proximo": "Revisar a entrega",
            "padroes": ["Modelo registrado"],
            "regras": ["Exigir revisão"],
        }
        router = criar_roteador()
        self.handler, self.params = router.encontrar(
            "GET", "/api/projetos/piloto/fluxo"
        )

    def response(self, **routes):
        config = {"acoes": {}, **routes}
        self.routes_file.write_text(json.dumps(config), encoding="utf-8")
        with patch("orquestra.api.fluxo.projeto_ou_404", return_value=self.project):
            return self.handler(Requisicao(), *self.params)

    def write_control(self, **fields):
        record = {**self.control, **fields}
        self.control_file.write_text(json.dumps(record), encoding="utf-8")

    def test_get_exposes_only_informative_fields_with_explicit_opt_in(self):
        self.write_control(aprovacao="aprovar", detrito="sentinela")
        for routes in ({}, {"controle_local": False}, {"controle_local": "true"}):
            with self.subTest(routes=routes):
                self.assertNotIn("controle", self.response(**routes))
        self.assertEqual(
            self.response(controle_local=True)["controle"],
            {**self.control, "origem": "informativo"},
        )

    def test_missing_or_invalid_record_stays_unavailable(self):
        self.assertEqual(self.response(controle_local=True)["controle"], {})
        for invalid in ("{", "[]", json.dumps({**self.control, "regras": [1]})):
            with self.subTest(invalid=invalid):
                self.control_file.write_text(invalid, encoding="utf-8")
                self.assertEqual(self.response(controle_local=True)["controle"], {})

    def test_external_symlink_stays_unavailable(self):
        outside = self.routes_file.parent.parent / "outside.json"
        outside.write_text(json.dumps(self.control), encoding="utf-8")
        try:
            self.control_file.symlink_to(outside)
        except (OSError, NotImplementedError):
            self.skipTest("Symlinks unavailable on this host")
        self.assertEqual(self.response(controle_local=True)["controle"], {})

    def test_custom_adapter_control_path_works_without_atlas_dir(self):
        custom = self.routes_file.parent / "estado" / "controle.json"
        custom.parent.mkdir(parents=True)
        custom.write_text(json.dumps(self.control), encoding="utf-8")
        resposta = self.response(
            controle_local=True,
            adaptador={"controle": "estado/controle.json"},
        )
        self.assertEqual(
            resposta["controle"], {**self.control, "origem": "informativo"}
        )

"""Regressões da estrutura e navegação administrativa, sem banco de dados.

Execute: python3 -m unittest discover -s rmv-4.1/tests -p test_admin_mobile.py
O teste de navegador requer Node 22+ e Google Chrome; os dados são simulados.
"""
import os
from html.parser import HTMLParser
from pathlib import Path
import shutil
import subprocess
import tempfile
from types import SimpleNamespace
import unittest

from jinja2 import Environment, FileSystemLoader, select_autoescape


ROOT = Path(__file__).resolve().parents[1]
VOID = frozenset("area base br col embed hr img input link meta param source track wbr".split())


def render_admin(perfil="dono", areas="[]"):
    env = Environment(loader=FileSystemLoader(ROOT / "templates"),
                      autoescape=select_autoescape(("html",)))
    env.globals.update(g=SimpleNamespace(csp_nonce="teste"),
                       session={"uid": 1, "nome": "Teste", "perfil": perfil})
    return env.get_template("app_3.html").render(
        nome="Teste", perfil=perfil, areas=areas, permissoes="{}")


class PageParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.stack = []
        self.pages = []
        self.rh_panes = []
        self.modals = []

    def handle_starttag(self, tag, attributes):
        attrs = dict(attributes)
        classes = attrs.get("class", "").split()
        if "pg" in classes:
            self.pages.append((attrs.get("id"), list(self.stack)))
        if "data-rh-pane" in attrs:
            self.rh_panes.append((attrs.get("data-rh-pane"), list(self.stack)))
        if "mb" in classes:
            self.modals.append((attrs.get("id"), list(self.stack)))
        if tag not in VOID:
            self.stack.append((tag, attrs.get("id", ""), classes))

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break


class AdminMobileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = render_admin()

    def test_paginas_principais_sao_irmas(self):
        parser = PageParser()
        parser.feed(self.html)
        self.assertGreaterEqual(len(parser.pages), 25)
        expected = {"pg-rh-digital", "pg-operacional", "pg-compras", "pg-beneficios",
                    "pg-sst", "pg-documentos", "pg-controle-ponto", "pg-assinaturas",
                    "pg-empresas", "pg-usuarios", "pg-config", "pg-logs-app",
                    "pg-catalogo-links"}
        self.assertTrue(expected <= {page for page, _ in parser.pages})
        for page_id, ancestors in parser.pages:
            with self.subTest(page=page_id):
                self.assertTrue(ancestors)
                self.assertEqual(ancestors[-1][0], "main")
                self.assertIn("content", ancestors[-1][2])
                self.assertFalse(any("pg" in item[2] for item in ancestors))

    def test_subabas_rh_nao_ficam_dentro_de_outra_subaba(self):
        parser = PageParser()
        parser.feed(self.html)
        names = {name for name, _ in parser.rh_panes}
        self.assertTrue({"ponto", "auditoria-ponto", "painel-dia", "gestao-facil"} <= names)
        for name, ancestors in parser.rh_panes:
            with self.subTest(pane=name):
                self.assertTrue(any(item[1] == "pg-rh" for item in ancestors))
                self.assertFalse(any("rh-pane" in item[2] for item in ancestors))

    def test_modais_nao_ficam_dentro_de_outro_modal_oculto(self):
        parser = PageParser()
        parser.feed(self.html)
        self.assertIn("mod-emp", {name for name, _ in parser.modals})
        for modal, ancestors in parser.modals:
            with self.subTest(modal=modal):
                self.assertFalse(any("mb" in item[2] for item in ancestors))

    @unittest.skipUnless(shutil.which("node") and shutil.which("google-chrome"),
                         "Teste visual requer Node e Google Chrome instalados")
    def test_navegacao_em_navegador_com_apis_simuladas(self):
        temp_root = "/tmp/opencode" if os.path.isdir("/tmp/opencode") else None
        with tempfile.TemporaryDirectory(prefix="admin-mobile-", dir=temp_root) as tmp:
            directory = Path(tmp)
            (directory / "index.html").write_text(self.html, encoding="utf-8")
            (directory / "restrito.html").write_text(render_admin("admin", '["rh"]'), encoding="utf-8")
            (directory / "so_ponto.html").write_text(render_admin("admin", '["controle-ponto"]'), encoding="utf-8")
            (directory / "static").symlink_to(ROOT / "static", target_is_directory=True)
            result = subprocess.run(
                ["node", str(ROOT / "tests" / "admin_mobile_browser.cjs"), str(directory)],
                text=True, capture_output=True, timeout=240, check=False,
            )
            self.assertEqual(result.returncode, 0, result.stdout + "\n" + result.stderr)


if __name__ == "__main__":
    unittest.main()

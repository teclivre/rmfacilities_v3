import unittest
from unittest.mock import patch

import app as app_module
from app import _folha_status_values


class PayrollEmployeeStatusTests(unittest.TestCase):
    def test_active_selection_includes_vacation_status_and_blank_legacy_status(self):
        self.assertEqual(
            _folha_status_values("ativos"),
            ("ativo", "férias", "ferias", ""),
        )

    def test_inactive_selection_includes_inactive_and_dismissed_employees(self):
        self.assertEqual(_folha_status_values("inativos"), ("inativo", "demitido"))

    def test_all_selection_disables_status_filter(self):
        self.assertIsNone(_folha_status_values("todos"))

    def test_rescission_without_explicit_filter_keeps_dismissed_employees(self):
        self.assertEqual(
            _folha_status_values("", "rescisao"),
            ("ativo", "férias", "ferias", "", "demitido"),
        )

    def test_unknown_selection_is_rejected(self):
        with self.assertRaises(ValueError):
            _folha_status_values("desconhecidos")


class PayrollAddEmployeeTests(unittest.TestCase):
    def test_add_response_immediately_contains_persisted_employee_and_total(self):
        with app_module.app.app_context():
            funcionario = app_module.Funcionario(nome="Funcionário de teste", salario=1234.5)
            folha = app_module.FolhaPagamento(nome="Folha de teste", competencia="2026-12", status="rascunho")
            app_module.db.session.add_all([funcionario, folha])
            app_module.db.session.commit()
            funcionario_id, folha_id = funcionario.id, folha.id
        try:
            with app_module.app.test_request_context(json={"funcionario_ids": [funcionario_id]}), \
                 patch.object(app_module, "_folha_lancamentos_func", return_value=(25, 10)):
                response = app_module.api_folhas_add_funcionarios.__wrapped__(folha_id)
                result = response.get_json()
                self.assertEqual(result["adicionados"], 1)
                self.assertEqual(result["folha"]["qtd_funcionarios"], 1)
                self.assertEqual(result["folha"]["itens"][0]["funcionario_id"], funcionario_id)
                self.assertEqual(result["folha"]["itens"][0]["total_pagar"], 1249.5)
                self.assertEqual(result["folha"]["total_valor"], 1249.5)
                app_module.db.session.expire_all()
                self.assertEqual(app_module.db.session.get(app_module.FolhaPagamento, folha_id).itens.count(), 1)
        finally:
            with app_module.app.app_context():
                app_module.db.session.delete(app_module.db.session.get(app_module.FolhaPagamento, folha_id))
                app_module.db.session.delete(app_module.db.session.get(app_module.Funcionario, funcionario_id))
                app_module.db.session.commit()


if __name__ == "__main__":
    unittest.main()

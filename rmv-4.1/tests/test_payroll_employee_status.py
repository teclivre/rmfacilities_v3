import unittest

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


if __name__ == "__main__":
    unittest.main()

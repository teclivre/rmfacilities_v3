import unittest

from app import _parse_rh_lote_selected_ids


class RHLoteSelectionTests(unittest.TestCase):
    def test_requires_explicit_nonempty_selection(self):
        for raw in (None, "", " , "):
            with self.subTest(raw=raw):
                with self.assertRaises(ValueError):
                    _parse_rh_lote_selected_ids(raw)

    def test_parses_selected_employee_ids_and_removes_duplicates(self):
        self.assertEqual(_parse_rh_lote_selected_ids("12, 34,12"), {12, 34})

    def test_rejects_non_numeric_employee_id(self):
        with self.assertRaisesRegex(ValueError, "ID inválido"):
            _parse_rh_lote_selected_ids("12,abc")


if __name__ == "__main__":
    unittest.main()

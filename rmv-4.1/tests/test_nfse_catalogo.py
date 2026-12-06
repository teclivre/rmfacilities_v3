import unittest

import app as app_module
from nfse_catalogo import validar_servico
from werkzeug.exceptions import NotFound


class NfseCatalogTests(unittest.TestCase):
    def setUp(self):
        with app_module.app.app_context():
            companies = [app_module.Empresa(nome="A"), app_module.Empresa(nome="B")]
            app_module.db.session.add_all(companies)
            app_module.db.session.commit()
            self.company_ids = [company.id for company in companies]

    def tearDown(self):
        with app_module.app.app_context():
            for company_id in self.company_ids:
                company = app_module.db.session.get(app_module.Empresa, company_id)
                if company:
                    app_module.db.session.delete(company)
            app_module.db.session.commit()

    @staticmethod
    def dados(**overrides):
        return {
            "codigo": "LIMPEZA", "descricao": "Limpeza {mes_referencia}",
            "valor_unitario": "150.00", "tributacao_nacional": "071001",
            "nbs": "103012900", "cnae": "8121400", "exigibilidade": "exigivel",
            "iss_responsavel": "tomador", "iss_aliquota": "2",
            "inss_retido": True, "inss_aliquota": "11", **overrides,
        }

    def request(self, method, company, data=None, service=None):
        path = f"/api/empresas/{company}/servicos-fiscais"
        with app_module.app.test_request_context(path, method=method, json=data):
            result = app_module.api_servicos_fiscais.__wrapped__(company, service)
            if isinstance(result, tuple):
                return result[0].get_json(), result[1]
            return result.get_json(), 200

    def test_create_update_deactivate_and_isolate_companies(self):
        company, other = self.company_ids
        data, status = self.request("POST", company, self.dados())
        self.assertEqual(status, 201)
        service_id = data["id"]
        self.assertEqual(data["inss_aliquota"], "11")
        self.assertTrue(data["inss_retido"])
        self.assertEqual(self.request("POST", company, self.dados())[1], 409)
        self.assertEqual(self.request("POST", other, self.dados())[1], 201)
        with self.assertRaises(NotFound):
            self.request("GET", other, service=service_id)
        updated, status = self.request("PUT", company, self.dados(valor_unitario="220.50"), service_id)
        self.assertEqual(status, 200)
        self.assertEqual(updated["valor_unitario"], "220.50")
        self.request("DELETE", company, service=service_id)
        self.assertEqual(self.request("GET", company)[0], [])
        self.assertFalse(self.request("GET", company, service=service_id)[0]["ativo"])

    def test_invalid_fiscal_inputs_are_rejected(self):
        for overrides in ({"iss_aliquota": "NaN"}, {"pis_aliquota": "101"},
                          {"tributacao_nacional": "123"}, {"inss_retido": "true"},
                          {"exigibilidade": "suspensa_judicial"},
                          {"valor_unitario": "-1"}, {"cnae": "812"}):
            with self.subTest(overrides=overrides):
                with self.assertRaises(ValueError):
                    validar_servico(self.dados(**overrides))


if __name__ == "__main__":
    unittest.main()

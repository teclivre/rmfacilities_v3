import json
import unittest
from io import BytesIO
from unittest.mock import patch

import app as app_module


class ClienteCnpjTests(unittest.TestCase):
    def setUp(self):
        self.allow = patch.object(app_module, "can_access_request", return_value=True)
        self.allow.start()
        with app_module.app.app_context():
            empresa = app_module.Empresa(
                nome="Empresa cadastrada", razao="Empresa LTDA", cnpj="12.345.678/0001-90",
                contato_nome="Contato empresa", contato_email="contato@example.com", contato_telefone="11999999999",
                email="geral@example.com", telefone="1133333333", cep="12345678", logradouro="Rua A",
                numero="15", complemento="Sala 1", bairro="Centro", cidade="Cidade", estado="SP",
            )
            fornecedor = app_module.Fornecedor(
                nome="Fornecedor mesmo CNPJ", cnpj="12345678000190",
                endereco="Rua do fornecedor, 100", email="fornecedor@example.com",
            )
            app_module.db.session.add_all([empresa, fornecedor])
            app_module.db.session.commit()
            self.empresa_id, self.fornecedor_id = empresa.id, fornecedor.id
        self.cliente_ids = []
        self.client = app_module.app.test_client()
        with self.client.session_transaction() as session:
            session["uid"] = 123

    def tearDown(self):
        with app_module.app.app_context():
            for cliente_id in self.cliente_ids:
                obj = app_module.db.session.get(app_module.Cliente, cliente_id)
                if obj:
                    app_module.db.session.delete(obj)
            for model, ident in ((app_module.Empresa, self.empresa_id), (app_module.Fornecedor, self.fornecedor_id)):
                obj = app_module.db.session.get(model, ident)
                if obj:
                    app_module.db.session.delete(obj)
            app_module.db.session.commit()
        self.allow.stop()

    def add_cliente(self, **updates):
        with app_module.app.app_context():
            dados = {"nome": "Cliente cadastrado", "cnpj": "12.345.678/0001-90", **updates}
            cliente = app_module.Cliente(**dados)
            app_module.db.session.add(cliente)
            app_module.db.session.commit()
            self.cliente_ids.append(cliente.id)

    def test_company_address_and_contact_are_returned_without_external_lookup(self):
        with patch("urllib.request.urlopen") as upstream:
            response = self.client.get("/api/clientes/buscar-cnpj/12345678000190")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), {
            "origem": "empresa", "nome": "Empresa cadastrada", "razao": "Empresa LTDA",
            "responsavel": "Contato empresa", "email": "contato@example.com", "telefone": "11999999999",
            "cep": "12345678", "logradouro": "Rua A", "numero": "15", "complemento": "Sala 1",
            "bairro": "Centro", "cidade": "Cidade", "estado": "SP",
        })
        upstream.assert_not_called()

    def test_existing_client_has_priority_and_duplicates_are_not_guessed(self):
        self.add_cliente(responsavel="Responsável", email="cliente@example.com",
                         logradouro="Rua B", numero_end="23", cidade="Outra")
        with patch("urllib.request.urlopen") as upstream:
            result = self.client.get("/api/clientes/buscar-cnpj/12345678000190").get_json()
        self.assertEqual((result["origem"], result["responsavel"], result["logradouro"], result["numero"]),
                         ("cliente", "Responsável", "Rua B", "23"))
        upstream.assert_not_called()
        self.add_cliente(nome="Outro cliente")
        response = self.client.get("/api/clientes/buscar-cnpj/12345678000190")
        self.assertEqual(response.status_code, 409)
        self.assertIn("mais de um cliente", response.get_json()["erro"])

    def test_supplier_address_is_marked_as_unstructured(self):
        with app_module.app.app_context():
            empresa = app_module.db.session.get(app_module.Empresa, self.empresa_id)
            empresa.cnpj = "10987654000132"
            app_module.db.session.commit()
        result = self.client.get("/api/clientes/buscar-cnpj/12345678000190").get_json()
        self.assertEqual(result["origem"], "fornecedor")
        self.assertTrue(result["endereco_livre"])
        self.assertEqual(result["logradouro"], "Rua do fornecedor, 100")

    def test_missing_local_record_uses_existing_cnpj_provider(self):
        body = json.dumps({
            "status": "OK", "nome": "Empresa externa", "municipio": "Cidade",
            "logradouro": "Rua externa", "telefone": "1133333333",
        }).encode()
        with patch.object(app_module, "_CNPJ_LOOKUP_CACHE", {}, create=True), \
                patch("urllib.request.urlopen", return_value=BytesIO(body)) as upstream:
            result = self.client.get("/api/clientes/buscar-cnpj/12345678000199").get_json()
        self.assertEqual(result["nome"], "Empresa externa")
        self.assertEqual(result["logradouro"], "Rua externa")
        upstream.assert_called_once()

    def test_authentication_and_invalid_cnpj(self):
        self.assertEqual(app_module.app.test_client().get("/api/clientes/buscar-cnpj/12345678000190").status_code, 401)
        with patch.object(app_module, "can_access_request", return_value=False):
            self.assertEqual(self.client.get("/api/clientes/buscar-cnpj/12345678000190").status_code, 403)
        self.assertEqual(self.client.get("/api/clientes/buscar-cnpj/123").status_code, 400)


if __name__ == "__main__":
    unittest.main()

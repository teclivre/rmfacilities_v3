import json
import unittest
from unittest.mock import patch

import app as app_module
from nfse_catalogo import validar_servico


class ContractFiscalServiceTests(unittest.TestCase):
    def setUp(self):
        self.allow = patch.object(app_module, "can_access_request", return_value=True)
        self.allow.start()
        with app_module.app.app_context():
            companies = [app_module.Empresa(nome="Empresa A"), app_module.Empresa(nome="Empresa B")]
            app_module.db.session.add_all(companies)
            app_module.db.session.flush()
            clients = [
                app_module.Cliente(nome="Cliente A", empresa_id=companies[0].id),
                app_module.Cliente(nome="Cliente B", empresa_id=companies[1].id),
            ]
            app_module.db.session.add_all(clients)
            data = validar_servico({
                "codigo": "LIMP", "descricao": "Limpeza {mes_referencia}",
                "tributacao_nacional": "071001", "exigibilidade": "exigivel",
                "iss_responsavel": "tomador", "iss_aliquota": "2",
                "valor_unitario": "150.00",
            })
            services = [
                app_module.ServicoFiscal(empresa_id=company.id, codigo=data["codigo"],
                                        descricao=data["descricao"], ativo=True,
                                        dados=json.dumps(data))
                for company in companies
            ]
            services.append(app_module.ServicoFiscal(
                empresa_id=companies[0].id, codigo="JARD", descricao="Jardinagem", ativo=True,
                dados=json.dumps({**data, "codigo": "JARD", "descricao": "Jardinagem"}),
            ))
            app_module.db.session.add_all(services)
            app_module.db.session.commit()
            self.company_ids = [c.id for c in companies]
            self.client_ids = [c.id for c in clients]
            self.service_ids = [s.id for s in services]
        self.client = app_module.app.test_client()
        with self.client.session_transaction() as session:
            session["uid"] = 123
        self.contract_ids = []
        self.invoice_ids = []

    def tearDown(self):
        with app_module.app.app_context():
            for iid in self.invoice_ids:
                obj = app_module.db.session.get(app_module.FaturamentoEnvio, iid)
                if obj:
                    app_module.db.session.delete(obj)
            app_module.db.session.flush()
            for cid in self.contract_ids:
                obj = app_module.db.session.get(app_module.Contrato, cid)
                if obj:
                    app_module.db.session.delete(obj)
            app_module.db.session.flush()
            for sid in self.service_ids:
                obj = app_module.db.session.get(app_module.ServicoFiscal, sid)
                if obj:
                    app_module.db.session.delete(obj)
            for cid in self.client_ids:
                obj = app_module.db.session.get(app_module.Cliente, cid)
                if obj:
                    app_module.db.session.delete(obj)
            for eid in self.company_ids:
                obj = app_module.db.session.get(app_module.Empresa, eid)
                if obj:
                    app_module.db.session.delete(obj)
            app_module.db.session.commit()
        self.allow.stop()

    def create_contract(self, ids):
        response = self.client.post(
            f"/api/clientes/{self.client_ids[0]}/contratos",
            json={"numero": "TESTE", "limpeza": 100, "servicos_fiscais_ids": ids},
        )
        if response.status_code == 201:
            self.contract_ids.append(response.get_json()["id"])
        return response

    def test_company_scoping_atomicity_and_snapshot(self):
        self.assertEqual(self.create_contract([self.service_ids[1]]).status_code, 400)
        response = self.create_contract([self.service_ids[0]])
        self.assertEqual(response.status_code, 201)
        cid = response.get_json()["id"]
        details = self.client.get(f"/api/contratos/{cid}").get_json()
        self.assertEqual(details["servicos_fiscais_ids"], [self.service_ids[0]])
        self.assertEqual(details["limpeza"], 100)
        with app_module.app.app_context():
            item = app_module.ContratoServicoFiscal.query.filter_by(contrato_id=cid).one()
            original = json.loads(item.dados)
            self.assertEqual(original["iss_aliquota"], "2")
            service = app_module.db.session.get(app_module.ServicoFiscal, self.service_ids[0])
            service.dados = json.dumps({**original, "iss_aliquota": "5"})
            app_module.db.session.commit()
        invalid = self.client.put(f"/api/contratos/{cid}", json={
            "numero": "NÃO DEVE SALVAR", "servicos_fiscais_ids": [self.service_ids[1]],
        })
        self.assertEqual(invalid.status_code, 400)
        self.assertEqual(self.client.get(f"/api/contratos/{cid}").get_json()["numero"], "TESTE")
        self.assertEqual(self.client.put(f"/api/contratos/{cid}", json={"numero": "ALTERADO"}).status_code, 200)
        self.assertEqual(self.client.put(f"/api/contratos/{cid}", json={"servicos_fiscais_ids": [self.service_ids[0]]}).status_code, 200)
        with app_module.app.app_context():
            item = app_module.ContratoServicoFiscal.query.filter_by(contrato_id=cid).one()
            self.assertEqual(json.loads(item.dados)["iss_aliquota"], "2")
        self.assertEqual(self.client.put(f"/api/contratos/{cid}", json={"servicos_fiscais_ids": []}).status_code, 200)
        self.assertEqual(self.client.get(f"/api/contratos/{cid}").get_json()["servicos_fiscais_ids"], [])

    def test_inactive_existing_service_and_company_change_are_safe(self):
        cid = self.create_contract([self.service_ids[0]]).get_json()["id"]
        with app_module.app.app_context():
            service = app_module.db.session.get(app_module.ServicoFiscal, self.service_ids[0])
            service.ativo = False
            app_module.db.session.commit()
        url = f"/api/clientes/{self.client_ids[0]}/servicos-fiscais"
        self.assertEqual([s["id"] for s in self.client.get(url).get_json()["servicos"]], [self.service_ids[2]])
        listed = self.client.get(f"{url}?contrato_id={cid}").get_json()["servicos"]
        self.assertIn({"id": self.service_ids[0], "codigo": "LIMP",
                       "descricao": "Limpeza {mes_referencia}", "ativo": False, "valor_unitario": "150.00"}, listed)
        self.assertEqual(self.create_contract([self.service_ids[0]]).status_code, 400)
        self.assertEqual(self.client.put(f"/api/contratos/{cid}", json={"servicos_fiscais_ids": [self.service_ids[0]]}).status_code, 200)
        self.assertEqual(self.client.put(f"/api/clientes/{self.client_ids[0]}", json={"empresa_id": self.company_ids[1]}).status_code, 409)
        self.assertEqual(self.client.delete(f"/api/empresas/{self.company_ids[0]}").status_code, 409)
        self.assertEqual(self.client.get(f"/api/clientes/{self.client_ids[1]}/servicos-fiscais?contrato_id={cid}").status_code, 404)

    def test_multiple_services_are_saved_and_removed_independently(self):
        response = self.create_contract([self.service_ids[0], self.service_ids[2]])
        self.assertEqual(response.status_code, 201)
        cid = response.get_json()["id"]
        details = self.client.get(f"/api/contratos/{cid}").get_json()
        self.assertCountEqual(details["servicos_fiscais_ids"], [self.service_ids[0], self.service_ids[2]])
        response = self.client.put(f"/api/contratos/{cid}", json={"servicos_fiscais_ids": [self.service_ids[2]]})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.client.get(f"/api/contratos/{cid}").get_json()["servicos_fiscais_ids"], [self.service_ids[2]])

    def test_contract_service_values_are_validated_and_saved_without_changing_tax_snapshot(self):
        cid = self.create_contract([self.service_ids[0], self.service_ids[2]]).get_json()["id"]
        url = f"/api/contratos/{cid}"
        ids = [self.service_ids[0], self.service_ids[2]]
        invalid = self.client.put(url, json={"numero": "NÃO SALVAR", "servicos_fiscais_ids": ids,
                                             "servicos_fiscais_valores": [{"id": ids[0], "valor": "NaN"}]})
        self.assertEqual(invalid.status_code, 400)
        self.assertEqual(self.client.get(url).get_json()["numero"], "TESTE")
        response = self.client.put(url, json={"servicos_fiscais_ids": ids, "servicos_fiscais_valores": [
            {"id": ids[0], "valor": "100.25"}, {"id": ids[1], "valor": "42"},
        ]})
        self.assertEqual(response.status_code, 200)
        saved = self.client.get(url).get_json()["servicos_fiscais_valores"]
        self.assertCountEqual(saved, [{"id": ids[0], "valor": "100.25"}, {"id": ids[1], "valor": "42.00"}])
        with app_module.app.app_context():
            item = app_module.ContratoServicoFiscal.query.filter_by(contrato_id=cid, servico_id=ids[0]).one()
            self.assertEqual(json.loads(item.dados)["iss_aliquota"], "2")

    def test_invalid_ids_and_unauthenticated_lookup(self):
        for value in (None, "1", [True], [self.service_ids[0], self.service_ids[0]]):
            with self.subTest(value=value):
                self.assertEqual(self.create_contract(value).status_code, 400)
        self.assertEqual(app_module.app.test_client().get(
            f"/api/clientes/{self.client_ids[0]}/servicos-fiscais"
        ).status_code, 401)

    def test_invoice_service_discounts_validate_totals_and_preserve_snapshot(self):
        ids = [self.service_ids[0], self.service_ids[2]]
        cid = self.create_contract(ids).get_json()["id"]
        response = self.client.put(f"/api/contratos/{cid}", json={
            "servicos_fiscais_ids": ids,
            "servicos_fiscais_valores": [{"id": ids[0], "valor": "100.25"}, {"id": ids[1], "valor": "49.75"}],
        })
        self.assertEqual(response.status_code, 200)
        with app_module.app.app_context():
            invoice = app_module.FaturamentoEnvio(cliente_id=self.client_ids[0], contrato_id=cid,
                                                   empresa_id=self.company_ids[0], valor=150, desconto=10)
            app_module.db.session.add(invoice)
            app_module.db.session.commit()
            iid = invoice.id
            self.invoice_ids.append(iid)
        url = f"/api/cobranca/faturamento/{iid}/rateio-fiscal"
        loaded = self.client.get(url).get_json()
        self.assertFalse(loaded["salvo"])
        version = loaded["versao"]
        good = [{"id": ids[0], "valor": "7.00"}, {"id": ids[1], "valor": "3.00"}]
        for invalid in (
            good[:1],
            [good[0], good[0]],
            [{"id": ids[0], "valor": "NaN"}, good[1]],
            [{"id": ids[0], "valor": "7.001"}, good[1]],
            [{"id": ids[0], "valor": "6.00"}, good[1]],
        ):
            self.assertNotEqual(self.client.put(url, json={"versao": version, "descontos": invalid}).status_code, 200)
        self.assertEqual(self.client.put(url, json={"versao": version, "descontos": good}).status_code, 200)
        saved = self.client.get(url).get_json()
        self.assertTrue(saved["salvo"])
        self.assertFalse(saved["desatualizado"])
        self.assertEqual([i["desconto"] for i in saved["itens"]], ["7.00", "3.00"])
        with app_module.app.app_context():
            registro = app_module.db.session.get(app_module.FaturamentoRateioFiscal, iid)
            snapshot = json.loads(registro.dados)
            self.assertEqual(snapshot["itens"][0]["fiscal"]["iss_aliquota"], "2")
            invoice = app_module.db.session.get(app_module.FaturamentoEnvio, iid)
            invoice.valor = 151
            app_module.db.session.commit()
        loaded = self.client.get(url).get_json()
        self.assertTrue(loaded["desatualizado"])
        self.assertEqual(self.client.put(url, json={"versao": version, "descontos": good}).status_code, 409)
        self.assertEqual(self.client.put(url, json={"versao": loaded["versao"], "descontos": good}).status_code, 409)
        with app_module.app.app_context():
            registro = app_module.db.session.get(app_module.FaturamentoRateioFiscal, iid)
            self.assertEqual(json.loads(registro.dados), snapshot)
            invoice = app_module.db.session.get(app_module.FaturamentoEnvio, iid)
            invoice.valor = 150
            invoice.desconto = 110
            app_module.db.session.commit()
        excessive = [{"id": ids[0], "valor": "101.00"}, {"id": ids[1], "valor": "9.00"}]
        version = self.client.get(url).get_json()["versao"]
        self.assertEqual(self.client.put(url, json={"versao": version, "descontos": excessive}).status_code, 409)
        with app_module.app.app_context():
            invoice = app_module.db.session.get(app_module.FaturamentoEnvio, iid)
            invoice.desconto = 10
            invoice.status = "enviado"
            app_module.db.session.commit()
        self.assertEqual(self.client.put(url, json={"versao": version, "descontos": good}).status_code, 409)
        with app_module.app.app_context():
            invoice = app_module.db.session.get(app_module.FaturamentoEnvio, iid)
            invoice.status = "pendente"
            invoice.empresa_id = self.company_ids[1]
            app_module.db.session.commit()
        self.assertEqual(self.client.get(url).status_code, 409)
        self.assertEqual(app_module.app.test_client().get(url).status_code, 401)


if __name__ == "__main__":
    unittest.main()

import io
import json
import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import app as app_module
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.serialization import pkcs12
from cryptography.x509.oid import NameOID


class NfseCompanyConfigTests(unittest.TestCase):
    def setUp(self):
        self.secret = patch.dict(os.environ, {"SECRET_KEY": "test-key-not-for-production-123456789"})
        self.secret.start()
        with app_module.app.app_context():
            company = app_module.Empresa(nome="Emissora", cnpj="39416796000101")
            app_module.db.session.add(company)
            app_module.db.session.commit()
            self.company_id = company.id

    def tearDown(self):
        with app_module.app.app_context():
            fiscal = app_module.db.session.get(app_module.EmpresaFiscal, self.company_id)
            if fiscal:
                app_module.db.session.delete(fiscal)
            app_module.NfseDpsSerie.query.filter_by(cnpj="39416796000101").delete()
            company = app_module.db.session.get(app_module.Empresa, self.company_id)
            if company:
                app_module.db.session.delete(company)
            app_module.db.session.commit()
        self.secret.stop()

    def save(self, data, certificate=None, password=""):
        form = {"dados": json.dumps(data)}
        if certificate is not None:
            form["certificado"] = (io.BytesIO(certificate), "cert.pfx")
            form["certificado_senha"] = password
        with app_module.app.test_request_context(method="POST", data=form):
            result = app_module.api_empresa_nfse.__wrapped__(self.company_id)
            if isinstance(result, tuple):
                return result[0].get_json(), result[1]
            return result.get_json(), 200

    @staticmethod
    def config(**updates):
        return {
            "ambiente": "homologacao", "serie": "001", "ultimo_numero": "15",
            "municipio_ibge": "3549904", "regime_tributario": "simples",
            "regime_especial": "0", "simples_nacional": "3", "apuracao_simples": "1",
            "cnae_principal": "8121400", "cnaes_secundarios": ["8122200"],
            "incentivador_cultural": False, "emissao_automatica": False,
            **updates,
        }

    def test_company_configuration_and_atomic_numbering(self):
        result, status = self.save(self.config())
        self.assertEqual(status, 200, result)
        self.assertEqual((result["serie"], result["ultimo_numero"]), ("1", 15))
        self.assertFalse(result["emissao_implementada"])
        def reserve(_):
            with app_module.app.app_context():
                return app_module._nfse_reservar_numero("39416796000101", "homologacao", "00001")
        with ThreadPoolExecutor(max_workers=8) as pool:
            self.assertEqual(sorted(pool.map(reserve, range(16))), list(range(16, 32)))
        result, status = self.save(self.config(ultimo_numero="15", municipio_ibge="1234567"))
        self.assertEqual(status, 400)
        with app_module.app.app_context():
            fiscal = app_module.db.session.get(app_module.EmpresaFiscal, self.company_id)
            self.assertEqual(fiscal.municipio_ibge, "3549904")
            self.assertEqual(app_module._nfse_reservar_numero("39416796000101", "producao", "1"), 1)

    def test_a1_is_encrypted_and_invalid_password_does_not_replace_it(self):
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Emissora")])
        cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
                .serial_number(x509.random_serial_number())
                .not_valid_before(datetime.now(timezone.utc) - timedelta(days=1))
                .not_valid_after(datetime.now(timezone.utc) + timedelta(days=30))
                .sign(key, hashes.SHA256()))
        raw = pkcs12.serialize_key_and_certificates(
            b"empresa", key, cert, None, serialization.BestAvailableEncryption(b"senha"),
        )
        result, status = self.save(self.config(), raw, "senha")
        self.assertEqual(status, 200, result)
        self.assertTrue(result["certificado_configurado"])
        self.assertTrue(result["certificado_validade"])
        self.assertNotIn("certificado_cifrado", result)
        self.assertNotIn("certificado_senha_cifrada", result)
        with app_module.app.app_context():
            fiscal = app_module.db.session.get(app_module.EmpresaFiscal, self.company_id)
            self.assertNotEqual(fiscal.certificado_cifrado, raw)
            self.assertEqual(app_module._nfse_fernet().decrypt(fiscal.certificado_cifrado), raw)
            self.assertEqual(app_module._nfse_fernet().decrypt(fiscal.certificado_senha_cifrada.encode()), b"senha")
        result, status = self.save(self.config(), raw, "errada")
        self.assertEqual(status, 400)
        with app_module.app.app_context():
            fiscal = app_module.db.session.get(app_module.EmpresaFiscal, self.company_id)
            self.assertEqual(app_module._nfse_fernet().decrypt(fiscal.certificado_cifrado), raw)

    def test_invalid_fiscal_values_are_rejected(self):
        for fields in ({"municipio_ibge": "12"}, {"cnaes_secundarios": ["123"]},
                       {"apuracao_simples": "1", "simples_nacional": "2"},
                       {"regime_tributario": "real"}, {"emissao_automatica": "true"},
                       {"serie": "x"}, {"secret_key": "curta"}):
            with self.subTest(fields=fields):
                _, status = self.save(self.config(**fields))
                self.assertEqual(status, 400)

    def test_secret_key_can_be_saved_without_being_returned(self):
        old_secret = app_module.app.secret_key
        key = "nova-chave-segura-com-mais-de-32-caracteres"
        with patch.object(app_module, "_persist_app_secret_key") as persist:
            result, status = self.save(self.config(secret_key=key))
        try:
            self.assertEqual(status, 200, result)
            self.assertTrue(result["secret_key_configurada"])
            self.assertNotIn("secret_key", result)
            self.assertEqual(os.environ["SECRET_KEY"], key)
            self.assertEqual(app_module.app.secret_key, key)
            persist.assert_called_once_with(key)
        finally:
            app_module.app.secret_key = old_secret

    def test_company_config_requires_owner(self):
        client = app_module.app.test_client()
        with client.session_transaction() as session:
            session["uid"] = 123
        with patch.object(app_module, "is_owner_user", return_value=False):
            response = client.get(f"/api/empresas/{self.company_id}/nfse")
        self.assertEqual(response.status_code, 403)

    def test_dps_lookup_uses_saved_company_and_requires_owner(self):
        self.assertEqual(self.save(self.config())[1], 200)
        with app_module.app.app_context():
            fiscal = app_module.db.session.get(app_module.EmpresaFiscal, self.company_id)
            cifrador = app_module._nfse_fernet()
            fiscal.certificado_cifrado = cifrador.encrypt(b"certificado-teste")
            fiscal.certificado_senha_cifrada = cifrador.encrypt(b"senha-teste").decode()
            app_module.db.session.commit()
        client = app_module.app.test_client()
        with client.session_transaction() as session:
            session["uid"] = 123
        url = f"/api/empresas/{self.company_id}/nfse/consultar-dps"
        with patch.object(app_module, "is_owner_user", return_value=False):
            self.assertEqual(client.post(url, json={"numero": "42"}).status_code, 403)
        with patch.object(app_module, "is_owner_user", return_value=True), \
                patch("nfse_sefin.consultar_dps", side_effect=lambda *args: {"situacao": "encontrada", "http_status": 200}) as consulta:
            response = client.post(url, json={"numero": "42"})
            other_response = client.post("/api/empresas/999999999/nfse/consultar-dps", json={"numero": "42"})
            web_response = client.post(url, json={"numero": "21", "serie": "70000"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(other_response.status_code, 404)
        self.assertEqual(response.get_json(), {"situacao": "encontrada", "http_status": 200, "ultimo_numero_sistema": "15"})
        self.assertEqual(web_response.get_json(), {"situacao": "encontrada", "http_status": 200})
        self.assertEqual(consulta.call_count, 2)
        consulta.assert_any_call(
            "homologacao", "3549904", "39416796000101", "1", "42",
            b"certificado-teste", "senha-teste",
        )
        consulta.assert_any_call(
            "homologacao", "3549904", "39416796000101", "70000", "21",
            b"certificado-teste", "senha-teste",
        )

    def test_fiscal_settings_are_separate_for_each_company(self):
        self.assertEqual(self.save(self.config(inscricao_municipal="123"))[1], 200)
        with app_module.app.app_context():
            other = app_module.Empresa(nome="Outra emissora", cnpj="12345678000195")
            app_module.db.session.add(other)
            app_module.db.session.commit()
            other_id = other.id
        try:
            with app_module.app.test_request_context(method="GET"):
                result = app_module.api_empresa_nfse.__wrapped__(other_id).get_json()
            self.assertNotEqual(result.get("inscricao_municipal"), "123")
            self.assertFalse(result["certificado_configurado"])
            self.assertEqual(result["ultimo_numero"], 0)
        finally:
            with app_module.app.app_context():
                app_module.db.session.delete(app_module.db.session.get(app_module.Empresa, other_id))
                app_module.db.session.commit()

    def test_company_removal_does_not_leave_its_certificate_or_settings(self):
        self.assertEqual(self.save(self.config())[1], 200)
        with app_module.app.app_context():
            company = app_module.db.session.get(app_module.Empresa, self.company_id)
            app_module.db.session.delete(company)
            app_module.db.session.commit()
            self.assertIsNone(app_module.db.session.get(app_module.EmpresaFiscal, self.company_id))
            self.assertIsNotNone(app_module.NfseDpsSerie.query.filter_by(cnpj="39416796000101").first())

    def test_enabled_automatic_emission_blocks_billing_without_invoice(self):
        self.assertEqual(self.save(self.config(emissao_automatica=True))[1], 200)
        with app_module.app.app_context():
            item = app_module.FaturamentoEnvio(empresa_id=self.company_id, data_prevista="2026-12-10")
            app_module.db.session.add(item)
            app_module.db.session.commit()
            item_id = item.id
        try:
            with app_module.app.test_request_context(method="POST", json={}):
                with patch.object(app_module, "_faturamento_obter_medicao") as measure:
                    response, status = app_module.api_cobranca_faturamento_enviar.__wrapped__(item_id)
                self.assertEqual(status, 409)
                self.assertIn("não estão disponíveis", response.get_json()["erro"])
                measure.assert_not_called()
            with tempfile.TemporaryDirectory() as root:
                with open(os.path.join(root, "nota.pdf"), "wb") as file:
                    file.write(b"%PDF-nota")
                with app_module.app.app_context():
                    item = app_module.db.session.get(app_module.FaturamentoEnvio, item_id)
                    item.nf_caminho = "nota.pdf"
                    app_module.db.session.commit()
                with app_module.app.test_request_context(method="POST", json={}):
                    with patch.object(app_module, "UPLOAD_ROOT", root), patch.object(app_module, "_faturamento_obter_medicao") as measure:
                        response, status = app_module.api_cobranca_faturamento_enviar.__wrapped__(item_id)
                    self.assertEqual(status, 409)
                    self.assertIn("mesmo com nota anexada", response.get_json()["erro"])
                    measure.assert_not_called()
        finally:
            with app_module.app.app_context():
                app_module.db.session.delete(app_module.db.session.get(app_module.FaturamentoEnvio, item_id))
                app_module.db.session.commit()


if __name__ == "__main__":
    unittest.main()

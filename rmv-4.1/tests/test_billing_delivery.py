import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import app as app_module


class BillingDeliveryTests(unittest.TestCase):
    def test_smtp_send_text_uses_each_semicolon_separated_recipient(self):
        smtp_client = MagicMock()
        smtp_connection = MagicMock()
        smtp_connection.__enter__.return_value = smtp_client
        with (
            patch.object(
                app_module,
                "smtp_cfg",
                return_value={
                    "host": "smtp.example.com",
                    "user": "billing@example.com",
                    "de": "RM Facilities",
                    "port": "587",
                    "tls": "1",
                    "senha": "secret",
                },
            ),
            patch.object(
                app_module,
                "_smtp_normalize_sender",
                return_value={
                    "header_from": "RM Facilities <billing@example.com>",
                    "envelope_from": "billing@example.com",
                },
            ),
            patch.object(app_module.smtplib, "SMTP", return_value=smtp_connection),
            patch.object(
                app_module, "_smtp_exec_with_retry", side_effect=lambda send: send()
            ),
        ):
            app_module.smtp_send_text(
                "financeiro@example.com; gestor@example.com",
                "Faturamento",
                "Segue em anexo.",
            )

        smtp_client.sendmail.assert_called_once()
        destinatarios = smtp_client.sendmail.call_args.args[1]
        self.assertEqual(
            destinatarios,
            ["financeiro@example.com", "gestor@example.com"],
        )

    def test_faturamento_payload_reports_uploaded_invoice_and_boleto(self):
        item = app_module.FaturamentoEnvio(
            nf_caminho="faturamento/1/nota.pdf",
            boleto_caminho="faturamento/1/boleto.pdf",
        )

        payload = item.to_dict()

        self.assertTrue(payload["nf_anexada"])
        self.assertTrue(payload["boleto_anexado"])

    def test_inter_company_config_uses_and_decrypts_company_credentials(self):
        empresa = SimpleNamespace(
            inter_ambiente="producao",
            inter_client_id="company-client",
            inter_client_secret="encrypted-secret",
            inter_cert_arquivo="certificados/inter/7/certificado.p12",
            inter_cert_senha="encrypted-password",
            inter_conta_corrente="123456",
        )
        with (
            patch.object(app_module.db.session, "get", return_value=empresa),
            patch.object(
                app_module,
                "_cert_decrypt_senha",
                side_effect=lambda value: f"decrypted-{value}",
            ),
        ):
            config = app_module._inter_config_for_empresa(7)

        self.assertEqual(config["base"], "https://cdpj.partners.bancointer.com.br")
        self.assertEqual(config["client_id"], "company-client")
        self.assertEqual(config["client_secret"], "decrypted-encrypted-secret")
        self.assertEqual(config["cert_senha"], "decrypted-encrypted-password")
        self.assertEqual(config["conta"], "123456")

    def test_empresa_payload_never_exposes_inter_secrets(self):
        empresa = app_module.Empresa(
            nome="Empresa teste",
            inter_client_secret="secret",
            inter_cert_senha="password",
        )

        payload = empresa.to_dict()

        self.assertNotIn("inter_client_secret", payload)
        self.assertNotIn("inter_cert_senha", payload)

    def test_inter_boleto_payer_uses_saved_address_and_classifies_document(self):
        item = app_module.FaturamentoEnvio(
            cliente_nome="Cliente teste",
            cliente_cnpj="12345678000195",
            cliente_email="financeiro@example.com",
            cliente_endereco="Rua A, 10",
            cliente_bairro="Centro",
            cliente_cidade="São Paulo",
            cliente_estado="SP",
            cliente_cep="01001-000",
            cliente_telefone="11987654321",
        )

        pagador = app_module._faturamento_inter_pagador(
            item, cliente=None, emails=["financeiro@example.com"]
        )

        self.assertEqual(pagador["tipoPessoa"], "JURIDICA")
        self.assertEqual(pagador["cep"], "01001000")
        self.assertEqual(pagador["endereco"], "Rua A, 10")
        self.assertEqual(pagador["ddd"], "11")
        self.assertEqual(pagador["telefone"], "987654321")

    def test_inter_boleto_payer_rejects_missing_address(self):
        item = app_module.FaturamentoEnvio(
            cliente_nome="Cliente teste",
            cliente_cnpj="12345678000195",
        )

        with self.assertRaisesRegex(RuntimeError, "endereço"):
            app_module._faturamento_inter_pagador(item, cliente=None, emails=[])


if __name__ == "__main__":
    unittest.main()

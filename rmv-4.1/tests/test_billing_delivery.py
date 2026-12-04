import unittest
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


if __name__ == "__main__":
    unittest.main()

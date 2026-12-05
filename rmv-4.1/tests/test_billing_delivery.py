import unittest
import base64
import json
import os
import tempfile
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

    def test_delivery_preserves_reviewed_measurement_and_sends_all_attachments(self):
        for automatic in (False, True):
            with self.subTest(automatic=automatic), tempfile.TemporaryDirectory() as root:
                nf = os.path.join(root, "nota.pdf")
                boleto = os.path.join(root, "boleto.pdf")
                with open(nf, "wb") as file:
                    file.write(b"%PDF-nota")
                if not automatic:
                    with open(boleto, "wb") as file:
                        file.write(b"%PDF-boleto")
                item = app_module.FaturamentoEnvio(
                    id=1, medicao_id=10, cliente_nome="Cliente",
                    cliente_cnpj="12345678000195", cliente_email="teste@example.com",
                    cliente_telefone="", cliente_endereco="Rua A", cliente_bairro="Centro",
                    cliente_cidade="São Paulo", cliente_estado="SP", cliente_cep="01001000",
                    competencia="2026-12", data_prevista="2026-12-10", valor=100,
                    desconto=10, status="pendente", nf_caminho="nota.pdf",
                    boleto_caminho="" if automatic else "boleto.pdf",
                    descricao_servico="Descrição original", observacoes="Mensagem",
                )
                medicao = app_module.Medicao(
                    id=10, numero="110/2026", cliente_cnpj=item.cliente_cnpj,
                    empresa_id=None, dt_vencimento=item.data_prevista, desconto=10,
                    servicos=json.dumps([{"desc": "Revisado", "vtot": 100}]),
                )
                pdf_data = app_module.app.response_class(b"%PDF-medicao")
                bank = [
                    {"codigoSolicitacao": "codigo-1"},
                    {"pdf": base64.b64encode(b"%PDF-boleto").decode()},
                ]
                attachments = []

                def capture_email(*args, **kwargs):
                    for anexo in kwargs["anexos"]:
                        with open(anexo["path"], "rb") as file:
                            attachments.append(file.read())

                with (
                    app_module.app.test_request_context(json={}),
                    patch.object(app_module, "UPLOAD_ROOT", root),
                    patch.object(app_module.db, "get_or_404", return_value=item),
                    patch.object(app_module.db.session, "get", return_value=medicao),
                    patch.object(app_module.db.session, "commit"),
                    patch.object(app_module, "_inter_config_for_empresa", return_value={"client_id": "a", "client_secret": "b", "cert_arquivo": "c", "conta": "d"}),
                    patch.object(app_module, "_inter_request", side_effect=bank) as inter,
                    patch.object(app_module, "_build_pdf", return_value=pdf_data) as pdf,
                    patch.object(app_module, "smtp_send_text", side_effect=capture_email),
                    patch.object(app_module, "audit_event"),
                ):
                    response, status = app_module.api_cobranca_faturamento_enviar.__wrapped__(1)

                self.assertEqual(status, 200)
                self.assertTrue(response.get_json()["ok"])
                self.assertEqual(attachments, [b"%PDF-boleto", b"%PDF-nota", b"%PDF-medicao"])
                self.assertEqual(pdf.call_args.args[0]["svcs"][0]["desc"], "Revisado")
                self.assertEqual(inter.call_count, 2 if automatic else 0)

    def test_delivery_without_attachments_sends_only_measurement(self):
        with tempfile.TemporaryDirectory() as root:
            item = app_module.FaturamentoEnvio(
                id=1, medicao_id=10, cliente_nome="Cliente", cliente_cnpj="12345678000195",
                cliente_email="teste@example.com", cliente_telefone="", competencia="2026-12",
                data_prevista="2026-12-10", valor=100, desconto=0, status="pendente",
            )
            medicao = app_module.Medicao(
                id=10, numero="110/2026", cliente_cnpj=item.cliente_cnpj, empresa_id=None,
                dt_vencimento=item.data_prevista, desconto=0,
                servicos=json.dumps([{"desc": "S", "vtot": 100}]),
            )
            names = []
            with (
                app_module.app.test_request_context(json={}),
                patch.object(app_module, "UPLOAD_ROOT", root),
                patch.object(app_module.db, "get_or_404", return_value=item),
                patch.object(app_module.db.session, "get", return_value=medicao),
                patch.object(app_module.db.session, "commit"),
                patch.object(app_module, "_inter_config_for_empresa", return_value={}),
                patch.object(app_module, "_build_pdf", return_value=app_module.app.response_class(b"%PDF-m")),
                patch.object(app_module, "smtp_send_text", side_effect=lambda *a, **k: names.extend(x["name"] for x in k["anexos"])),
                patch.object(app_module, "audit_event"),
            ):
                response, status = app_module.api_cobranca_faturamento_enviar.__wrapped__(1)
        self.assertEqual(status, 200)
        self.assertEqual(len(names), 1)
        self.assertTrue(names[0].startswith("Relatorio_Medicao"))

    def test_existing_measurement_is_reused_without_overwriting_review(self):
        item = app_module.FaturamentoEnvio(medicao_id=10, valor=100, desconto=10)
        medicao = app_module.Medicao(id=10, servicos='[{"desc":"Revisado","vtot":100}]')
        with patch.object(app_module.db.session, "get", return_value=medicao):
            result = app_module._faturamento_obter_medicao(item, None)
        self.assertIs(result, medicao)
        self.assertIn("Revisado", medicao.servicos)

    def test_measurement_can_be_created_before_uploading_nf_with_correct_discount(self):
        item = app_module.FaturamentoEnvio(
            id=1, cliente_nome="Cliente", cliente_cnpj="12345678000195",
            cliente_endereco="Rua A", competencia="2026-12",
            data_prevista="2026-12-10", valor=100, desconto=10,
            descricao_servico="Serviço", observacoes="", status="pendente",
        )
        added = []

        def add(medicao):
            medicao.id = 10
            added.append(medicao)

        with (
            app_module.app.test_request_context(json={}),
            patch.object(app_module.db, "get_or_404", return_value=item),
            patch.object(app_module.db.session, "add", side_effect=add),
            patch.object(app_module.db.session, "flush"),
            patch.object(app_module.db.session, "commit"),
            patch.object(app_module, "prox_num", return_value="110/2026"),
        ):
            response = app_module.api_cobranca_faturamento_medicao.__wrapped__(1)

        self.assertEqual(response.get_json()["medicao_id"], 10)
        self.assertEqual(item.medicao_id, 10)
        self.assertEqual(json.loads(added[0].servicos)[0]["vtot"], 100)
        self.assertEqual(added[0].desconto, 10)

    def test_due_date_fixed_day_rolls_to_next_month_and_days_mode_adds_days(self):
        fixo = SimpleNamespace(tipo_vencimento="dia", dia_vencimento=10, dias_faturamento=30)
        self.assertEqual(app_module._faturamento_vencimento("2026-12-05", fixo), "2026-12-10")
        self.assertEqual(app_module._faturamento_vencimento("2026-12-20", fixo), "2027-01-10")
        fim = SimpleNamespace(tipo_vencimento="dia", dia_vencimento=31, dias_faturamento=0)
        self.assertEqual(app_module._faturamento_vencimento("2027-02-05", fim), "2027-02-28")
        dias = SimpleNamespace(tipo_vencimento="dias", dia_vencimento=0, dias_faturamento=21)
        self.assertEqual(app_module._faturamento_vencimento("2026-12-05", dias), "2026-12-26")

    def test_boleto_value_uses_nf_value_when_attached_else_full_measurement(self):
        item = SimpleNamespace(valor=1000.0, desconto=0.0, nf_caminho="", nf_valor=0)
        self.assertEqual(app_module._fat_valor_boleto(item), 1000.0)
        item.nf_caminho, item.nf_valor = "x.pdf", 870.5
        self.assertEqual(app_module._fat_valor_boleto(item), 870.5)

    def test_registered_inter_boleto_prevents_changing_its_amount(self):
        item = app_module.FaturamentoEnvio(
            id=1, valor=100, desconto=0, cliente_cnpj="12345678000195",
            data_prevista="2026-12-10", inter_codigo="codigo-1",
            inter_status="BOLETO_GERADO",
        )
        with (
            app_module.app.test_request_context(json={"valor": 200}),
            patch.object(app_module.db, "get_or_404", return_value=item),
        ):
            response, status = app_module.api_cobranca_faturamento_editar.__wrapped__(1)
        self.assertEqual(status, 409)
        self.assertIn("Cancele", response.get_json()["erro"])
        self.assertEqual(item.valor, 100)


if __name__ == "__main__":
    unittest.main()

import unittest
import base64
import email
import json
import os
import ssl
import tempfile
from datetime import datetime, timedelta, timezone
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import app as app_module
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.serialization import pkcs12
from cryptography.x509.oid import NameOID


class BillingDeliveryTests(unittest.TestCase):
    def test_avulso_persists_itemized_services_and_description_for_existing_client(self):
        with app_module.app.app_context():
            empresa = app_module.Empresa(nome="Emissora avulsa")
            cliente = app_module.Cliente(nome="Cliente avulso", cnpj="12345678000195")
            app_module.db.session.add_all([empresa, cliente])
            app_module.db.session.commit()
            empresa_id, cliente_id = empresa.id, cliente.id
        item_id = medicao_id = None
        try:
            with app_module.app.test_request_context(json={
                "cliente_cnpj": "12.345.678/0001-95", "empresa_id": empresa_id,
                "cliente_email": "outro@example.com", "competencia": "2026-12",
                "data_prevista": "2026-12-10", "descricao_servico": "Limpeza detalhada",
                "valor": 1, "servicos": [
                    {"desc": "Limpeza e conservação", "valor": 70.50},
                    {"desc": "Jardinagem", "valor": 29.50},
                ],
            }):
                response, status = app_module.api_cobranca_faturamento_avulso.__wrapped__()
                self.assertEqual(status, 201, response.get_json())
                item_id = response.get_json()["item"]["id"]
                medicao_id = response.get_json()["item"]["medicao_id"]
            with app_module.app.app_context():
                item = app_module.db.session.get(app_module.FaturamentoEnvio, item_id)
                medicao = app_module.db.session.get(app_module.Medicao, medicao_id)
                self.assertEqual((item.cliente_id, item.empresa_id, item.valor), (cliente_id, empresa_id, 100))
                self.assertEqual((item.descricao_servico, item.cliente_email), ("Limpeza detalhada", "outro@example.com"))
                self.assertEqual([(s["desc"], s["vtot"]) for s in json.loads(medicao.servicos)],
                                 [("Limpeza e conservação", 70.5), ("Jardinagem", 29.5)])
                self.assertEqual(medicao.observacoes, "Limpeza detalhada")
                self.assertEqual(app_module._fat_valor_boleto(item, medicao), 100)
        finally:
            with app_module.app.app_context():
                for model, ident in ((app_module.FaturamentoEnvio, item_id), (app_module.Medicao, medicao_id),
                                     (app_module.Cliente, cliente_id), (app_module.Empresa, empresa_id)):
                    obj = app_module.db.session.get(model, ident) if ident else None
                    if obj:
                        app_module.db.session.delete(obj)
                app_module.db.session.commit()

    def test_avulso_rejects_invalid_itemized_services(self):
        for servicos in ([], [{"desc": "", "valor": 5}], [{"desc": "Limpeza", "valor": -1}],
                         [{"desc": "Limpeza", "valor": "nan"}], [{"desc": "Limpeza", "valor": 2}]):
            with self.subTest(servicos=servicos), app_module.app.test_request_context(json={"servicos": servicos}):
                response, status = app_module.api_cobranca_faturamento_avulso.__wrapped__()
                self.assertEqual(status, 400, response.get_json())

    def test_cnpj_lookup_ignores_placeholder_and_uses_legal_name(self):
        with app_module.app.app_context():
            empresa = app_module.Empresa(cnpj="39416796000101", nome="Selecione...", razao="Empresa Exemplo LTDA")
            app_module.db.session.add(empresa)
            app_module.db.session.commit()
            empresa_id = empresa.id
        try:
            with app_module.app.test_request_context():
                with patch("urllib.request.urlopen") as upstream:
                    response = app_module.api_cnpj.__wrapped__("39416796000101")
                self.assertEqual(response.get_json()["nome"], "Empresa Exemplo LTDA")
                upstream.assert_not_called()
        finally:
            with app_module.app.app_context():
                app_module.db.session.delete(app_module.db.session.get(app_module.Empresa, empresa_id))
                app_module.db.session.commit()

    def test_cnpj_provider_placeholder_uses_registered_legal_name(self):
        body = json.dumps({
            "status": "OK", "fantasia": "Selecione...", "nome": "Razão Social LTDA",
        }).encode()
        with (
            app_module.app.test_request_context(),
            patch.object(app_module, "_CNPJ_LOOKUP_CACHE", {}, create=True),
            patch("urllib.request.urlopen", return_value=BytesIO(body)),
        ):
            response = app_module.api_cnpj.__wrapped__("23456789000155")
        self.assertEqual(response.get_json()["nome"], "Razão Social LTDA")

    def test_contract_whatsapp_option_defaults_off_and_persists_changes(self):
        with app_module.app.app_context():
            cliente = app_module.Cliente(nome="Cliente de teste")
            app_module.db.session.add(cliente)
            app_module.db.session.commit()
            cliente_id = cliente.id
        contrato_id = None
        try:
            with app_module.app.test_request_context(
                f"/api/clientes/{cliente_id}/contratos", method="POST", json={},
            ):
                response, status = app_module.api_criar_contrato.__wrapped__(cliente_id)
                self.assertEqual(status, 201)
                self.assertFalse(response.get_json()["whatsapp_faturamento"])
                contrato_id = response.get_json()["id"]
            with app_module.app.test_request_context(
                f"/api/contratos/{contrato_id}", method="PUT",
                json={"whatsapp_faturamento": True},
            ):
                response = app_module.api_atualizar_contrato.__wrapped__(contrato_id)
                self.assertTrue(response.get_json()["whatsapp_faturamento"])
            with app_module.app.test_request_context(
                f"/api/contratos/{contrato_id}", method="PUT",
                json={"whatsapp_faturamento": "false"},
            ):
                _, status = app_module.api_atualizar_contrato.__wrapped__(contrato_id)
                self.assertEqual(status, 400)
            with app_module.app.app_context():
                saved = app_module.db.session.get(app_module.Contrato, contrato_id)
                self.assertTrue(saved.whatsapp_faturamento)
        finally:
            with app_module.app.app_context():
                if contrato_id:
                    contrato = app_module.db.session.get(app_module.Contrato, contrato_id)
                    if contrato:
                        app_module.db.session.delete(contrato)
                cliente = app_module.db.session.get(app_module.Cliente, cliente_id)
                if cliente:
                    app_module.db.session.delete(cliente)
                app_module.db.session.commit()

    def test_billing_whatsapp_requires_opt_in_and_does_not_affect_email(self):
        cases = [
            (None, None, "teste@example.com", "11987654321", 200, True, False),
            (False, None, "teste@example.com", "11987654321", 200, True, False),
            (True, None, "teste@example.com", "11987654321", 200, True, True),
            (True, None, "", "11987654321", 200, False, True),
            (False, None, "", "11987654321", 400, False, False),
            (True, None, "teste@example.com", "", 400, False, False),
            (None, True, "", "11987654321", 200, False, True),
            (None, False, "teste@example.com", "11987654321", 200, True, False),
            (True, False, "teste@example.com", "11987654321", 200, True, False),
            (False, True, "teste@example.com", "11987654321", 200, True, True),
            (None, True, "teste@example.com", "", 400, False, False),
        ]
        for enabled, override, email_destino, telefone, expected_status, email_expected, wa_expected in cases:
            with self.subTest(enabled=enabled, override=override, email=email_destino, telefone=telefone), tempfile.TemporaryDirectory() as root:
                with open(os.path.join(root, "boleto.pdf"), "wb") as boleto:
                    boleto.write(b"%PDF-boleto")
                item = app_module.FaturamentoEnvio(
                    id=1, medicao_id=10, contrato_id=11 if enabled is not None else None,
                    cliente_nome="Cliente", cliente_cnpj="12345678000195",
                    cliente_email=email_destino, cliente_telefone=telefone,
                    whatsapp_faturamento=override,
                    competencia="2026-12", data_prevista="2026-12-10",
                    valor=100, desconto=0, status="pendente", boleto_caminho="boleto.pdf",
                )
                medicao = app_module.Medicao(
                    id=10, numero="110/2026", cliente_cnpj="12.345.678/0001-95",
                    dt_vencimento=item.data_prevista, desconto=0,
                    servicos=json.dumps([{"desc": "Revisado", "vtot": 100}]),
                )
                contrato = app_module.Contrato(whatsapp_faturamento=enabled, emails_faturamento="")
                with (
                    app_module.app.test_request_context(json={}),
                    patch.object(app_module, "UPLOAD_ROOT", root),
                    patch.object(app_module.db, "get_or_404", return_value=item),
                    patch.object(app_module.db.session, "get", side_effect=lambda model, _: contrato if model is app_module.Contrato else None),
                    patch.object(app_module.db.session, "commit"),
                    patch.object(app_module, "_faturamento_obter_medicao", return_value=medicao),
                    patch.object(app_module, "_inter_config_for_empresa", return_value={}),
                    patch.object(app_module, "_build_pdf", return_value=app_module.app.response_class(b"%PDF-medicao")),
                    patch.object(app_module, "smtp_send_text", return_value=None) as smtp,
                    patch.object(app_module, "wa_send_pdf") as whatsapp,
                    patch.object(app_module, "wa_send_media_bytes") as whatsapp_media,
                    patch.object(app_module, "audit_event"),
                ):
                    app_module.request.environ["faturamento_inter_background_worker"] = True
                    response, status = app_module.api_cobranca_faturamento_enviar.__wrapped__(1)
                    self.assertEqual(status, expected_status, response.get_json())
                    self.assertEqual(smtp.called, email_expected)
                    self.assertEqual(whatsapp.called, wa_expected)
                    self.assertEqual(whatsapp.call_count, 2 if wa_expected else 0)
                    whatsapp_media.assert_not_called()

    def test_whatsapp_sends_every_available_document_and_records_partial_failure(self):
        for nf_name in ("nota.pdf", "nota.xml"):
            for falha_boleto in (False, True):
                with self.subTest(nf=nf_name, falha=falha_boleto), tempfile.TemporaryDirectory() as root:
                    files = {"boleto.pdf": b"%PDF-boleto", nf_name: b"%PDF-nota" if nf_name.endswith(".pdf") else b"<nf/>"}
                    for name, content in files.items():
                        with open(os.path.join(root, name), "wb") as file:
                            file.write(content)
                    item = app_module.FaturamentoEnvio(
                        id=1, medicao_id=10, cliente_nome="Cliente", cliente_cnpj="12345678000195",
                        cliente_email="teste@example.com", cliente_telefone="11987654321",
                        whatsapp_faturamento=True, data_prevista="2026-12-10",
                        competencia="2026-12", valor=100, desconto=0, status="pendente",
                        nf_caminho=nf_name, nf_valor=90, boleto_caminho="boleto.pdf",
                    )
                    medicao = app_module.Medicao(
                        id=10, numero="123", cliente_cnpj=item.cliente_cnpj,
                        dt_vencimento=item.data_prevista, desconto=0, servicos='[{"vtot":100}]',
                    )
                    docs = []

                    def send_pdf(numero, caminho, nome, caption):
                        with open(caminho, "rb") as file:
                            docs.append((nome, file.read()))
                        if falha_boleto and nome == "boleto.pdf":
                            raise ValueError("erro com dados privados")

                    def send_media(numero, content, nome, mime, caption):
                        docs.append((nome, content))

                    with (
                        app_module.app.test_request_context(json={}),
                        patch.object(app_module, "UPLOAD_ROOT", root),
                        patch.object(app_module.db, "get_or_404", return_value=item),
                        patch.object(app_module.db.session, "get", return_value=medicao),
                        patch.object(app_module.db.session, "commit"),
                        patch.object(app_module, "_extrair_nf_metadata", return_value={}),
                        patch.object(app_module, "_build_pdf", return_value=app_module.app.response_class(b"%PDF-medicao")),
                        patch.object(app_module, "smtp_send_text", return_value=None),
                        patch.object(app_module, "wa_send_pdf", side_effect=send_pdf),
                        patch.object(app_module, "wa_send_media_bytes", side_effect=send_media),
                        patch.object(app_module, "audit_event"),
                    ):
                        app_module.request.environ["faturamento_inter_background_worker"] = True
                        response, status = app_module.api_cobranca_faturamento_enviar.__wrapped__(1)
                    self.assertEqual(status, 200, response.get_json())
                    self.assertEqual([content for _, content in docs], [b"%PDF-boleto", files[nf_name], b"%PDF-medicao"])
                    if falha_boleto:
                        self.assertIn("boleto pelo WhatsApp", item.envio_erro)
                        self.assertIn("Confira os documentos", item.envio_erro)
                        self.assertNotIn("dados privados", item.envio_erro)
                    else:
                        self.assertEqual(item.envio_erro, "")

    def test_whatsapp_without_boleto_does_not_send_only_measurement(self):
        with tempfile.TemporaryDirectory() as root:
            item = app_module.FaturamentoEnvio(
                id=1, medicao_id=10, cliente_nome="Cliente", cliente_cnpj="12345678000195",
                cliente_email="", cliente_telefone="11987654321",
                whatsapp_faturamento=True, data_prevista="2026-12-10", valor=100,
                desconto=0, status="pendente",
            )
            medicao = app_module.Medicao(
                id=10, numero="123", cliente_cnpj=item.cliente_cnpj,
                dt_vencimento=item.data_prevista, desconto=0, servicos='[{"vtot":100}]',
            )
            with (
                app_module.app.test_request_context(json={}),
                patch.object(app_module, "UPLOAD_ROOT", root),
                patch.object(app_module.db, "get_or_404", return_value=item),
                patch.object(app_module.db.session, "get", return_value=medicao),
                patch.object(app_module.db.session, "commit"),
                patch.object(app_module, "_inter_config_for_empresa", return_value={}),
                patch.object(app_module, "smtp_send_text") as smtp,
                patch.object(app_module, "wa_send_pdf") as whatsapp,
                patch.object(app_module, "_build_pdf", return_value=app_module.app.response_class(b"%PDF-medicao")),
                patch.object(app_module, "audit_event"),
            ):
                app_module.request.environ["faturamento_inter_background_worker"] = True
                response, status = app_module.api_cobranca_faturamento_enviar.__wrapped__(1)
                self.assertEqual(status, 400)
                self.assertIn("boleto não está disponível", response.get_json()["erro"])
                self.assertEqual(item.status, "erro")
                smtp.assert_not_called()
                whatsapp.assert_not_called()
                item.cliente_email = "teste@example.com"
                response, status = app_module.api_cobranca_faturamento_enviar.__wrapped__(1)
                self.assertEqual(status, 200, response.get_json())
                smtp.assert_called_once()
                whatsapp.assert_not_called()
                self.assertIn("boleto não está disponível", item.envio_erro)

    def test_whatsapp_api_rejection_in_success_http_response_is_not_accepted(self):
        with (
            patch.object(app_module, "wa_cfg_por_tipo", return_value={
                "url": "https://example.test", "instancia": "teste", "token": "",
            }),
            patch("urllib.request.urlopen", return_value=BytesIO(b'{"status":400,"error":"Bad Request"}')),
            patch.object(app_module, "_wa_marcar_enviado_pelo_sistema") as marcar,
        ):
            with self.assertRaisesRegex(ValueError, "rejeitou"):
                app_module.wa_send_media_bytes("11987654321", b"%PDF-teste", "doc.pdf")
            marcar.assert_not_called()

    def test_worker_persists_partial_whatsapp_failure_after_email_delivery(self):
        with tempfile.TemporaryDirectory() as root:
            for name in ("boleto.pdf", "nota.pdf"):
                with open(os.path.join(root, name), "wb") as file:
                    file.write(b"%PDF-teste")
            with app_module.app.app_context():
                medicao = app_module.Medicao(
                    numero="123", cliente_cnpj="12345678000195",
                    dt_vencimento="2026-12-10", desconto=0, servicos='[{"vtot":100}]',
                )
                app_module.db.session.add(medicao)
                app_module.db.session.flush()
                item = app_module.FaturamentoEnvio(
                    medicao_id=medicao.id, cliente_nome="Cliente", cliente_cnpj="12345678000195",
                    cliente_email="teste@example.com", cliente_telefone="11987654321",
                    whatsapp_faturamento=True, competencia="2026-12", data_prevista="2026-12-10",
                    valor=100, desconto=0, status="pendente", nf_caminho="nota.pdf",
                    nf_valor=90, boleto_caminho="boleto.pdf",
                )
                app_module.db.session.add(item)
                app_module.db.session.commit()
                item_id, medicao_id = item.id, medicao.id
            try:
                with (
                    patch.object(app_module, "UPLOAD_ROOT", root),
                    patch.object(app_module, "_extrair_nf_metadata", return_value={}),
                    patch.object(app_module, "_build_pdf", return_value=app_module.app.response_class(b"%PDF-medicao")),
                    patch.object(app_module, "smtp_send_text", return_value=None) as smtp,
                    patch.object(app_module, "wa_send_pdf", side_effect=[ValueError("rejeitado"), None]) as whatsapp,
                    patch.object(app_module, "wa_send_media_bytes", return_value={}) as nf,
                    patch.object(app_module, "audit_event"),
                ):
                    app_module._faturamento_inter_processar_job(item_id, "http://localhost/")
                with app_module.app.app_context():
                    saved = app_module.db.session.get(app_module.FaturamentoEnvio, item_id)
                    self.assertEqual(saved.status, "enviado")
                    self.assertIn("boleto pelo WhatsApp", saved.envio_erro)
                    self.assertIn("Confira os documentos", saved.envio_erro)
                    self.assertIsNone(saved.inter_retry_at)
                smtp.assert_called_once()
                self.assertEqual(whatsapp.call_count, 2)
                nf.assert_called_once()
            finally:
                with app_module.app.app_context():
                    app_module.db.session.delete(app_module.db.session.get(app_module.FaturamentoEnvio, item_id))
                    app_module.db.session.delete(app_module.db.session.get(app_module.Medicao, medicao_id))
                    app_module.db.session.commit()

    def test_billing_whatsapp_override_is_persisted_and_validated(self):
        with app_module.app.app_context():
            item = app_module.FaturamentoEnvio(
                cliente_nome="Cliente", cliente_cnpj="12345678000195",
                competencia="2026-12", data_prevista="2026-12-10",
                valor=100, desconto=0, status="pendente",
            )
            app_module.db.session.add(item)
            app_module.db.session.commit()
            item_id = item.id
        try:
            for value in (True, False, None):
                with app_module.app.test_request_context(
                    f"/api/cobranca/faturamento/{item_id}", method="PUT",
                    json={"whatsapp_faturamento": value},
                ):
                    response = app_module.api_cobranca_faturamento_editar.__wrapped__(item_id)
                    self.assertIs(response.get_json()["item"]["whatsapp_faturamento"], value)
                with app_module.app.app_context():
                    saved = app_module.db.session.get(app_module.FaturamentoEnvio, item_id)
                    self.assertIs(saved.whatsapp_faturamento, value)
            with app_module.app.test_request_context(
                f"/api/cobranca/faturamento/{item_id}", method="PUT",
                json={"whatsapp_faturamento": "false"},
            ):
                _, status = app_module.api_cobranca_faturamento_editar.__wrapped__(item_id)
                self.assertEqual(status, 400)
            with app_module.app.app_context():
                saved = app_module.db.session.get(app_module.FaturamentoEnvio, item_id)
                saved.inter_retry_lock_until = app_module.utcnow() + timedelta(minutes=5)
                app_module.db.session.commit()
            with app_module.app.test_request_context(
                f"/api/cobranca/faturamento/{item_id}", method="PUT",
                json={"whatsapp_faturamento": True},
            ):
                _, status = app_module.api_cobranca_faturamento_editar.__wrapped__(item_id)
                self.assertEqual(status, 409)
        finally:
            with app_module.app.app_context():
                item = app_module.db.session.get(app_module.FaturamentoEnvio, item_id)
                if item:
                    app_module.db.session.delete(item)
                    app_module.db.session.commit()

    def test_billing_changes_emit_refresh_events_only_on_success(self):
        cases = [
            ("/api/cobranca/faturamento/1/nf", "POST", 200, True),
            ("/api/cobranca/faturamento/1", "PUT", 200, True),
            ("/api/clientes/1/contratos", "POST", 201, True),
            ("/api/contratos/1", "PUT", 200, True),
            ("/api/cobranca/faturamento", "GET", 200, False),
            ("/api/cobranca/faturamento/1", "PUT", 409, False),
            ("/api/contratos-ps/1/status", "PATCH", 200, False),
        ]
        for path, method, status, expected in cases:
            with self.subTest(path=path, method=method, status=status):
                with app_module.app.test_request_context(path, method=method):
                    with patch.object(app_module, "_sse_broadcast") as broadcast:
                        app_module._sse_after(app_module.Response(status=status))
                self.assertEqual(
                    any(call.args[0] == "faturamento" for call in broadcast.call_args_list),
                    expected,
                )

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
        msg = email.message_from_string(smtp_client.sendmail.call_args.args[2])
        self.assertIsNone(msg.get("Reply-To"))

    def test_smtp_sends_html_and_plain_alternatives_with_attachment(self):
        smtp_client = MagicMock()
        smtp_connection = MagicMock()
        smtp_connection.__enter__.return_value = smtp_client
        with tempfile.TemporaryDirectory() as root:
            path = os.path.join(root, "nota.pdf")
            with open(path, "wb") as file:
                file.write(b"%PDF-nota")
            with (
                patch.object(app_module, "smtp_cfg", return_value={
                    "host": "smtp.example.com", "user": "billing@example.com",
                    "de": "RM", "port": "587", "tls": "1", "senha": "secret",
                }),
                patch.object(app_module.smtplib, "SMTP", return_value=smtp_connection),
                patch.object(app_module, "_smtp_exec_with_retry", side_effect=lambda send: send()),
            ):
                app_module.smtp_send_text(
                    "cliente@example.com", "Faturamento", "Texto",
                    anexos=[{"path": path, "name": "nota.pdf"}], corpo_html="<p>HTML</p>",
                    reply_to="faturamento@rmfacilities.com.br",
                )
        msg = email.message_from_string(smtp_client.sendmail.call_args.args[2])
        self.assertEqual(msg["Reply-To"], "faturamento@rmfacilities.com.br")
        self.assertEqual(email.utils.parseaddr(msg["From"])[1], "billing@example.com")
        self.assertEqual(smtp_client.sendmail.call_args.args[0], "billing@example.com")
        parts = msg.get_payload()
        self.assertEqual(msg.get_content_type(), "multipart/mixed")
        self.assertEqual(parts[0].get_content_type(), "multipart/alternative")
        self.assertEqual([p.get_content_type() for p in parts[0].get_payload()],
                         ["text/plain", "text/html"])
        self.assertEqual(parts[1].get_filename(), "nota.pdf")
        self.assertEqual(parts[1].get_payload(decode=True), b"%PDF-nota")

    def test_billing_email_formats_amounts_and_escapes_customer_content(self):
        item = app_module.FaturamentoEnvio(
            cliente_nome="Cliente <Teste>", competencia="2026-12",
            data_prevista="2026-12-10", valor=5837.46, desconto=10,
            observacoes="A & B\nObrigado", nf_caminho="nota.pdf", nf_chave="1" * 50,
        )
        texto, html = app_module._faturamento_email_corpos(
            item, app_module.Medicao(numero="115/2026"), 5000.12,
            "o boleto e a nota fiscal", "https://example.com/doc?a=1&b=2",
        )
        self.assertIn("Prezado(a) Cliente <Teste>", texto)
        self.assertIn("Valor líquido para pagamento: R$ 5.000,12", texto)
        self.assertIn("Chave de acesso da nota fiscal: " + "1" * 50, texto)
        self.assertIn("Cliente &lt;Teste&gt;", html)
        self.assertIn("A &amp; B<br>Obrigado", html)
        self.assertIn("R$ 5.000,12", html)
        self.assertIn("1" * 50, html)
        self.assertIn("10/12/2026", html)
        self.assertIn('href="https://example.com/doc?a=1&amp;b=2"', html)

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

    def test_inter_credentials_decrypt_with_persisted_secret_after_app_secret_rotation(self):
        old_secret = "old-secret-key-" + ("x" * 32)
        new_secret = "new-secret-key-" + ("y" * 32)
        encrypted = app_module._cert_fernet_for_secret(old_secret).encrypt(
            b"client-secret"
        ).decode()
        with tempfile.TemporaryDirectory() as root, patch.dict(
            os.environ, {"DATA_DIR": root}, clear=False
        ), patch.object(app_module.app, "config", {"SECRET_KEY": new_secret}):
            with open(os.path.join(root, ".secret_key"), "w") as file:
                file.write(old_secret)
            self.assertEqual(app_module._cert_decrypt_senha(encrypted), "client-secret")

    def test_inter_global_config_is_not_used_for_new_company_charges(self):
        empresa = app_module.Empresa(id=7, nome="Empresa")
        global_values = {
            "inter_ambiente": "producao", "inter_client_id": "global-id",
            "inter_client_secret": "global-secret", "inter_cert_arquivo": "global.p12",
            "inter_conta_corrente": "999",
        }
        with (
            patch.object(app_module.db.session, "get", return_value=empresa),
            patch.object(app_module, "gc", side_effect=lambda key, default="": global_values.get(key, default)),
        ):
            self.assertEqual(app_module._inter_config_for_empresa(7, permitir_global=False), {})
            self.assertEqual(app_module._inter_config_for_empresa(7)["client_id"], "global-id")
            self.assertEqual(app_module._inter_config_for_empresa(None, permitir_global=False), {})

    @staticmethod
    def inter_pem_pair():
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Empresa teste")])
        cert = (
            x509.CertificateBuilder().subject_name(name).issuer_name(name)
            .public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(datetime.now(timezone.utc) - timedelta(days=1))
            .not_valid_after(datetime.now(timezone.utc) + timedelta(days=30))
            .sign(key, hashes.SHA256())
        )
        return (
            cert.public_bytes(serialization.Encoding.PEM),
            key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()),
        )

    def test_company_inter_accepts_and_securely_stores_pem_pair(self):
        cert, key = self.inter_pem_pair()
        empresa = app_module.Empresa(id=7, nome="Empresa")
        with tempfile.TemporaryDirectory() as root:
            data = {
                "ambiente": "sandbox", "client_id": "id-7", "client_secret": "secret-7",
                "conta_corrente": "123", "cert_sem_senha": "1",
                "certificado": (BytesIO(cert), "inter.crt"),
                "chave_privada": (BytesIO(key), "inter.key"),
            }
            with (
                app_module.app.test_request_context(method="POST", data=data),
                patch.object(app_module, "UPLOAD_ROOT", root),
                patch.object(app_module.db, "get_or_404", return_value=empresa),
                patch.object(app_module.db.session, "commit"),
                patch.object(app_module, "audit_event"),
            ):
                response = app_module.api_empresa_inter_save.__wrapped__(7)
                self.assertTrue(response.get_json()["empresa"]["inter_configurada"])
                caminho = os.path.join(root, empresa.inter_cert_arquivo)
                with open(caminho, "rb") as f:
                    saved_key, saved_cert, _ = pkcs12.load_key_and_certificates(f.read(), None)
                self.assertIsNotNone(saved_key)
                self.assertEqual(saved_cert.subject.rfc4514_string(), "CN=Empresa teste")
                self.assertEqual(os.stat(caminho).st_mode & 0o777, 0o600)
                self.assertNotEqual(empresa.inter_client_secret, "secret-7")
                self.assertEqual(app_module._cert_decrypt_senha(empresa.inter_client_secret), "secret-7")

    def test_company_inter_preserves_pem_chain_for_mtls(self):
        cert, key = self.inter_pem_pair()
        intermediate, _ = self.inter_pem_pair()
        empresa = app_module.Empresa(id=7, nome="Empresa")
        with tempfile.TemporaryDirectory() as root:
            data = {
                "client_id": "id", "client_secret": "secret", "conta_corrente": "123",
                "certificado": (BytesIO(intermediate + cert), "cadeia.crt"),
                "chave_privada": (BytesIO(key), "inter.key"),
            }
            with (
                app_module.app.test_request_context(method="POST", data=data),
                patch.object(app_module, "UPLOAD_ROOT", root),
                patch.object(app_module.db, "get_or_404", return_value=empresa),
                patch.object(app_module.db.session, "commit"),
                patch.object(app_module, "audit_event"),
            ):
                response = app_module.api_empresa_inter_save.__wrapped__(7)
                self.assertTrue(response.get_json()["ok"])
                caminho = os.path.join(root, empresa.inter_cert_arquivo)
                with open(caminho, "rb") as f:
                    _, saved_cert, saved_chain = pkcs12.load_key_and_certificates(f.read(), None)
                self.assertEqual(saved_cert.public_bytes(serialization.Encoding.PEM), cert)
                self.assertEqual(len(saved_chain), 1)
                self.assertEqual(saved_chain[0].public_bytes(serialization.Encoding.PEM), intermediate)

                cfg = {"base": "https://example.invalid", "client_id": "id", "client_secret": "secret",
                       "cert_arquivo": caminho, "cert_senha": "", "conta": "123"}
                context = MagicMock()
                loaded = []
                def capture_chain(filename):
                    with open(filename, "rb") as pem:
                        loaded.extend(x509.load_pem_x509_certificates(pem.read()))
                context.load_cert_chain.side_effect = capture_chain
                response = MagicMock()
                response.__enter__.return_value.read.return_value = b'{"access_token":"token"}'
                with (
                    patch.object(app_module, "_inter_config_for_empresa", return_value=cfg),
                    patch.object(ssl, "create_default_context", return_value=context),
                    patch.object(app_module.urllib.request, "urlopen", return_value=response),
                ):
                    app_module._inter_request("POST", None, empresa_id=7, permitir_global=False)
                self.assertEqual(len(loaded), 2)
                self.assertEqual(loaded[0].public_bytes(serialization.Encoding.PEM), cert)
                self.assertEqual(loaded[1].public_bytes(serialization.Encoding.PEM), intermediate)

    def test_company_inter_keeps_saved_certificate_when_editing_without_files(self):
        cert, key = self.inter_pem_pair()
        empresa = app_module.Empresa(id=7, nome="Empresa", inter_client_id="id")
        with tempfile.TemporaryDirectory() as root:
            data = {
                "ambiente": "producao", "client_id": "id", "client_secret": "secret",
                "conta_corrente": "123", "cert_sem_senha": "1",
                "certificado": (BytesIO(cert), "inter.crt"),
                "chave_privada": (BytesIO(key), "inter.key"),
            }
            with (
                patch.object(app_module, "UPLOAD_ROOT", root),
                patch.object(app_module.db, "get_or_404", return_value=empresa),
                patch.object(app_module.db.session, "commit"),
                patch.object(app_module, "audit_event"),
            ):
                with app_module.app.test_request_context(method="POST", data=data):
                    response = app_module.api_empresa_inter_save.__wrapped__(7)
                self.assertTrue(response.get_json()["empresa"]["inter_cert_disponivel"])
                caminho, senha, segredo = empresa.inter_cert_arquivo, empresa.inter_cert_senha, empresa.inter_client_secret
                with app_module.app.test_request_context(method="POST", data={
                    "ambiente": "producao", "client_id": "id", "conta_corrente": "456",
                }):
                    response = app_module.api_empresa_inter_save.__wrapped__(7)
                self.assertTrue(response.get_json()["empresa"]["inter_cert_disponivel"])
                self.assertEqual((empresa.inter_cert_arquivo, empresa.inter_cert_senha, empresa.inter_client_secret),
                                 (caminho, senha, segredo))
                with open(os.path.join(root, caminho), "rb") as arquivo:
                    saved_key, saved_cert, _ = pkcs12.load_key_and_certificates(arquivo.read(), None)
                self.assertIsNotNone(saved_key)
                self.assertIsNotNone(saved_cert)

    def test_company_inter_reports_configured_but_missing_file(self):
        empresa = app_module.Empresa(
            id=7, nome="Empresa", inter_cert_arquivo="nao-existe/certificado.p12"
        )
        with tempfile.TemporaryDirectory() as root, patch.object(app_module, "UPLOAD_ROOT", root):
            payload = empresa.to_dict()
        self.assertTrue(payload["inter_cert_configurado"])
        self.assertFalse(payload["inter_cert_disponivel"])

    def test_global_inter_keeps_certificate_when_saving_without_a_file(self):
        config = {
            "inter_cert_arquivo": "inter/certificado.p12",
            "inter_cert_senha": "senha",
            "inter_client_secret": "segredo",
        }
        with (
            app_module.app.test_request_context(method="POST", data={
                "ambiente": "producao", "client_id": "id", "conta_corrente": "123",
            }),
            patch.object(app_module, "gc", side_effect=lambda key, default="": config.get(key, default)),
            patch.object(app_module, "sc_cfg", side_effect=lambda key, value: config.update({key: value})),
            patch.object(app_module, "save_upload") as upload,
            patch.object(app_module, "audit_event"),
        ):
            response = app_module.api_save_config_inter.__wrapped__()
        self.assertTrue(response.get_json()["ok"])
        self.assertEqual(config["inter_cert_arquivo"], "inter/certificado.p12")
        self.assertEqual(config["inter_cert_senha"], "senha")
        self.assertEqual(config["inter_client_secret"], "segredo")
        upload.assert_not_called()

    def test_inter_reports_rejected_client_ca_without_disabling_tls_validation(self):
        cfg = {"base": "https://example.invalid", "client_id": "id", "client_secret": "secret",
               "cert_arquivo": __file__, "cert_senha": "", "conta": "123"}
        context = ssl.create_default_context()
        rejected = app_module.urllib.error.URLError(ssl.SSLError("[SSL: TLSV1_ALERT_UNKNOWN_CA]"))
        with (
            patch.object(app_module, "_inter_config_for_empresa", return_value=cfg),
            patch.object(ssl, "create_default_context", return_value=context),
            patch.object(context, "load_cert_chain"),
            patch.object(app_module.urllib.request, "urlopen", side_effect=rejected) as request,
        ):
            with self.assertRaisesRegex(RuntimeError, "certificado.*autoridade certificadora"):
                app_module._inter_request("POST", None, empresa_id=7, permitir_global=False)
        self.assertIs(request.call_args.kwargs["context"], context)
        self.assertTrue(context.check_hostname)
        self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)

    def test_inter_reuses_unexpired_token_per_scope_and_account_but_tests_authentication(self):
        cfg = {"base": "https://example.invalid", "client_id": "id", "client_secret": "secret",
               "cert_arquivo": __file__, "cert_senha": "", "conta": "123"}
        auth = []
        now = [1000.0]

        def urlopen(req, **kwargs):
            response = MagicMock()
            if req.full_url.endswith("/oauth/v2/token"):
                auth.append(req)
                data = {"access_token": f"token-{len(auth)}", "expires_in": 120}
            else:
                data = {"ok": True}
            response.__enter__.return_value.read.return_value = json.dumps(data).encode()
            return response

        with (
            patch.dict(app_module._INTER_TOKEN_CACHE, {}, clear=True),
            patch.object(app_module, "_inter_config_for_empresa", return_value=cfg),
            patch.object(ssl, "create_default_context"),
            patch.object(app_module.time, "monotonic", side_effect=lambda: now[0]),
            patch.object(app_module.urllib.request, "urlopen", side_effect=urlopen),
        ):
            for path in ("/one", "/two"):
                app_module._inter_request("GET", path, scope="boleto-cobranca.read")
            self.assertEqual(len(auth), 1)
            app_module._inter_request("POST", "/other", scope="boleto-cobranca.write")
            self.assertEqual(len(auth), 2)
            app_module._inter_request("POST", None, scope="boleto-cobranca.read")
            self.assertEqual(len(auth), 3)
            cfg["conta"] = "456"
            app_module._inter_request("GET", "/one", scope="boleto-cobranca.read")
            self.assertEqual(len(auth), 4)
            now[0] += 91
            app_module._inter_request("GET", "/one", scope="boleto-cobranca.read")
            self.assertEqual(len(auth), 5)

    def test_inter_invalidates_unauthorized_token_without_retrying_operation(self):
        cfg = {"base": "https://example.invalid", "client_id": "id", "client_secret": "secret",
               "cert_arquivo": __file__, "cert_senha": "", "conta": "123"}
        auth = []
        operations = []

        def urlopen(req, **kwargs):
            response = MagicMock()
            if req.full_url.endswith("/oauth/v2/token"):
                auth.append(req)
                data = {"access_token": f"token-{len(auth)}", "expires_in": 120}
            else:
                operations.append(req)
                if len(operations) == 1:
                    raise app_module.urllib.error.HTTPError(req.full_url, 401, "Unauthorized", {}, BytesIO(b""))
                data = {"ok": True}
            response.__enter__.return_value.read.return_value = json.dumps(data).encode()
            return response

        with (
            patch.dict(app_module._INTER_TOKEN_CACHE, {}, clear=True),
            patch.object(app_module, "_inter_config_for_empresa", return_value=cfg),
            patch.object(ssl, "create_default_context"),
            patch.object(app_module.urllib.request, "urlopen", side_effect=urlopen),
        ):
            with self.assertRaises(app_module.InterHTTPError) as raised:
                app_module._inter_request("POST", "/cobranca/v3/cobrancas", {})
            self.assertEqual(len(operations), 1)
            self.assertEqual(app_module._inter_classificar_falha(raised.exception)["etapa"], "operacao")
            app_module._inter_request("GET", "/other")
        self.assertEqual(len(auth), 2)

    def test_inter_token_cache_tracks_certificate_and_requires_expiry(self):
        response = MagicMock()
        response.__enter__.return_value.read.return_value = b'{"access_token":"token","expires_in":120}'
        with tempfile.TemporaryDirectory() as root:
            path = os.path.join(root, "certificate.pem")
            with open(path, "wb") as file:
                file.write(b"primeiro")
            cfg = {"base": "https://example.invalid", "client_id": "id", "client_secret": "secret",
                   "cert_senha": "", "conta": "123"}
            with (
                patch.dict(app_module._INTER_TOKEN_CACHE, {}, clear=True),
                patch.object(app_module.urllib.request, "urlopen", return_value=response) as urlopen,
            ):
                app_module._inter_token(cfg, None, path, "read")
                app_module._inter_token(cfg, None, path, "read")
                self.assertEqual(urlopen.call_count, 1)
                with open(path, "wb") as file:
                    file.write(b"certificado substituido")
                app_module._inter_token(cfg, None, path, "read")
                self.assertEqual(urlopen.call_count, 2)
                cfg["client_secret"] = "novo"
                response.__enter__.return_value.read.return_value = b'{"access_token":"token"}'
                app_module._inter_token(cfg, None, path, "read")
                app_module._inter_token(cfg, None, path, "read")
                self.assertEqual(urlopen.call_count, 4)

    def test_inter_http_diagnostic_identifies_token_rate_limit(self):
        cfg = {"base": "https://example.invalid", "client_id": "id", "client_secret": "secret",
               "cert_arquivo": __file__, "cert_senha": "", "conta": "123"}
        error = app_module.urllib.error.HTTPError(
            "https://example.invalid/oauth/v2/token", 429, "Too Many Requests", {}, BytesIO(b"")
        )
        with (
            patch.dict(app_module._INTER_TOKEN_CACHE, {}, clear=True),
            patch.object(app_module, "_inter_config_for_empresa", return_value=cfg),
            patch.object(ssl, "create_default_context"),
            patch.object(app_module.urllib.request, "urlopen", side_effect=error),
        ):
            with self.assertRaises(app_module.InterHTTPError) as raised:
                app_module._inter_request("GET", "/cobranca/v3/cobrancas/codigo/pdf")
        self.assertEqual(app_module._inter_classificar_falha(raised.exception), {
            "categoria": "resposta_http", "codigo_http": 429, "etapa": "autenticacao",
        })

    def test_inter_reports_only_known_validation_fields_in_diagnostic(self):
        cfg = {"base": "https://example.invalid", "client_id": "id", "client_secret": "secret",
               "cert_arquivo": __file__, "cert_senha": "", "conta": "123"}
        response = MagicMock()
        response.__enter__.return_value.read.return_value = b'{"access_token":"token"}'
        body = json.dumps({
            "detail": "Dados inválidos.",
            "violacoes": [
                {"propriedade": "numDiasAgenda", "valor": "segredo"},
                {"propriedade": "pagador.cep", "razao": "endereço privado"},
                {"propriedade": "dados-privados", "valor": "segredo"},
                {"propriedade": ["pagador.nome"]},
            ],
        }).encode()
        error = app_module.urllib.error.HTTPError(
            "https://example.invalid", 400, "Bad Request", {}, BytesIO(body)
        )
        with (
            patch.object(app_module, "_inter_config_for_empresa", return_value=cfg),
            patch.object(ssl, "create_default_context") as context,
            patch.object(app_module.urllib.request, "urlopen", side_effect=[response, error]),
        ):
            with self.assertRaises(RuntimeError) as raised:
                app_module._inter_request("POST", "/cobranca/v3/cobrancas", {})
        context.return_value.load_cert_chain.assert_called_once()
        message = str(raised.exception)
        self.assertIn("Campos indicados pelo Inter: numDiasAgenda, pagador.cep", message)
        self.assertNotIn("segredo", message)
        self.assertNotIn("endereço privado", message)
        self.assertNotIn("dados-privados", message)
        self.assertEqual(app_module._inter_classificar_falha(message), {
            "categoria": "resposta_http", "codigo_http": 400,
            "campos": ["numDiasAgenda", "pagador.cep"],
        })

    def test_inter_http_error_retains_response_but_logs_only_redacted_structure(self):
        cfg = {"base": "https://example.invalid", "client_id": "id", "client_secret": "secret",
               "cert_arquivo": __file__, "cert_senha": "", "conta": "123"}
        response = MagicMock()
        response.__enter__.return_value.read.return_value = b'{"access_token":"token"}'
        body = json.dumps({
            "status": 400, "detail": "dado privado",
            "violacoes": [{"propriedade": "pagador.cep", "razao": "CPF privado", "valor": "12345678"}],
            "chave secreta": "segredo",
        })
        error = app_module.urllib.error.HTTPError(
            "https://example.invalid", 400, "Bad Request", {}, BytesIO(body.encode())
        )
        with (
            patch.dict(app_module._INTER_TOKEN_CACHE, {}, clear=True),
            patch.object(app_module, "_inter_config_for_empresa", return_value=cfg),
            patch.object(ssl, "create_default_context"),
            patch.object(app_module.urllib.request, "urlopen", side_effect=[response, error]),
            self.assertLogs(app_module.app.logger, level="WARNING") as logs,
        ):
            with self.assertRaises(app_module.InterHTTPError) as raised:
                app_module._inter_request("GET", "/cobranca/v3/cobrancas/codigo/pdf")
        self.assertEqual(raised.exception.resposta, body)
        texto = " ".join(logs.output) + str(raised.exception)
        self.assertIn("pagador.cep", texto)
        self.assertIn('"violacoes"', texto)
        for secret in ("dado privado", "CPF privado", "12345678", "chave secreta", "segredo"):
            self.assertNotIn(secret, texto)

    def test_inter_emission_claim_runs_after_authentication_before_operation(self):
        cfg = {"base": "https://example.invalid", "client_id": "id", "client_secret": "secret",
               "cert_arquivo": __file__, "cert_senha": "", "conta": "123"}
        callback = MagicMock()
        token = MagicMock()
        token.__enter__.return_value.read.return_value = b'{"access_token":"token"}'
        with (
            patch.dict(app_module._INTER_TOKEN_CACHE, {}, clear=True),
            patch.object(app_module, "_inter_config_for_empresa", return_value=cfg),
            patch.object(ssl, "create_default_context"),
            patch.object(app_module.urllib.request, "urlopen", side_effect=TimeoutError("auth")),
        ):
            with self.assertRaises(TimeoutError):
                app_module._inter_request("POST", "/cobranca/v3/cobrancas", antes_operacao=callback)
        callback.assert_not_called()
        with (
            patch.dict(app_module._INTER_TOKEN_CACHE, {}, clear=True),
            patch.object(app_module, "_inter_config_for_empresa", return_value=cfg),
            patch.object(ssl, "create_default_context"),
            patch.object(app_module.urllib.request, "urlopen", side_effect=[token, TimeoutError("operation")]),
        ):
            with self.assertRaises(TimeoutError):
                app_module._inter_request("POST", "/cobranca/v3/cobrancas", antes_operacao=callback)
        callback.assert_called_once()

    def test_inter_diagnostic_reports_failure_without_sensitive_data(self):
        cert, key = self.inter_pem_pair()
        package = pkcs12.serialize_key_and_certificates(
            b"inter", serialization.load_pem_private_key(key, None),
            x509.load_pem_x509_certificate(cert), None, serialization.NoEncryption()
        )
        empresa = app_module.Empresa(id=7, nome="Empresa", inter_client_id="id-sensivel")
        item = app_module.FaturamentoEnvio(
            id=5, inter_erro="[SSL: TLSV1_ALERT_UNKNOWN_CA] dados-sensiveis", inter_codigo=""
        )
        with tempfile.TemporaryDirectory() as root:
            path = os.path.join(root, "certificate.p12")
            with open(path, "wb") as file:
                file.write(package)
            cfg = {
                "base": "https://cdpj.partners.bancointer.com.br", "client_id": "id-sensivel",
                "client_secret": "segredo-sensivel", "cert_arquivo": path,
                "cert_senha": "", "conta": "conta-sensivel",
            }
            failure = RuntimeError("segredo-sensivel [SSL: TLSV1_ALERT_UNKNOWN_CA]")
            with (
                patch.object(app_module.db.session, "get", return_value=empresa),
                patch.object(app_module, "_inter_config_for_empresa", return_value=cfg),
                patch.object(app_module, "_inter_request", side_effect=failure) as inter,
            ):
                report = app_module._inter_diagnostico(7, item)
        self.assertEqual(report["ambiente"], "producao")
        self.assertEqual(report["origem_configuracao"], "empresa")
        self.assertEqual(report["certificado"]["status"], "carregado")
        self.assertEqual(report["certificado"]["certificados_adicionais"], 0)
        self.assertTrue(report["certificado"]["dentro_da_validade"])
        self.assertEqual(report["autenticacao"]["status"], "falhou")
        self.assertEqual(report["autenticacao"]["falha"]["categoria"], "certificado_cliente_rejeitado_ca_desconhecida")
        self.assertEqual(report["faturamento"]["falha_anterior"]["categoria"], "certificado_cliente_rejeitado_ca_desconhecida")
        inter.assert_called_once_with(
            "POST", None, scope="boleto-cobranca.read boleto-cobranca.write",
            empresa_id=7, permitir_global=False,
        )
        serialized = json.dumps(report)
        for secret in ("id-sensivel", "segredo-sensivel", "conta-sensivel", "dados-sensiveis", path):
            self.assertNotIn(secret, serialized)
        self.assertNotIn("BEGIN CERTIFICATE", serialized)

    def test_inter_charge_diagnostic_reads_status_and_pdf_without_exposing_data(self):
        private_pdf = b"%PDF-Informacoes privadas"
        with patch.object(app_module, "_inter_request", side_effect=[
            {"cobranca": {"situacao": "A_RECEBER", "pagador": {"nome": "Nome privado"}}},
            {"pdf": base64.b64encode(private_pdf).decode()},
        ]) as inter:
            result = app_module._inter_diagnosticar_cobranca("codigo-privado", 7, False)
        self.assertEqual(result, {
            "cobranca": {"status": "consultada", "situacao": "A_RECEBER"},
            "pdf": {"status": "disponivel"},
        })
        self.assertNotIn("privado", json.dumps(result))
        self.assertEqual([call.args[0] for call in inter.call_args_list], ["GET", "GET"])
        self.assertEqual([call.args[1] for call in inter.call_args_list], [
            "/cobranca/v3/cobrancas/codigo-privado",
            "/cobranca/v3/cobrancas/codigo-privado/pdf",
        ])
        self.assertTrue(all(call.kwargs == {
            "scope": "boleto-cobranca.read", "empresa_id": 7, "permitir_global": False,
        } for call in inter.call_args_list))

    def test_inter_charge_diagnostic_reports_processing_and_other_failures(self):
        processing = RuntimeError(
            "Banco Inter retornou HTTP 400: Não foi possível gerar o boleto PDF, "
            "tente novamente após conclusão do processamento da cobrança."
        )
        with patch.object(app_module, "_inter_request", side_effect=[
            {"cobranca": {"situacao": "EM_PROCESSAMENTO"}}, processing,
        ]):
            result = app_module._inter_diagnosticar_cobranca("codigo", None, True)
        self.assertEqual(result["cobranca"]["situacao"], "EM_PROCESSAMENTO")
        self.assertEqual(result["pdf"]["status"], "em_processamento")
        with patch.object(app_module, "_inter_request", side_effect=[
            RuntimeError("Banco Inter retornou HTTP 403: segredo"),
            {"pdf": "não é um PDF"},
        ]):
            result = app_module._inter_diagnosticar_cobranca("codigo", None, True)
        self.assertEqual(result["cobranca"]["falha"], {"categoria": "resposta_http", "codigo_http": 403})
        self.assertEqual(result["pdf"]["status"], "resposta_invalida")
        self.assertNotIn("segredo", json.dumps(result))
        with patch.object(app_module, "_inter_request", side_effect=RuntimeError("Banco Inter retornou HTTP 429")) as inter:
            result = app_module._inter_diagnosticar_cobranca("codigo", None, True)
        self.assertEqual(result["pdf"]["motivo"], "limite_de_requisicoes")
        inter.assert_called_once()

    def test_billing_diagnostic_queries_only_existing_active_charge(self):
        cert, _ = self.inter_pem_pair()
        empresa = app_module.Empresa(id=7, nome="Empresa", inter_client_id="id")
        item = app_module.FaturamentoEnvio(id=5, inter_codigo="codigo", inter_origem="empresa")
        with tempfile.TemporaryDirectory() as root:
            path = os.path.join(root, "certificate.pem")
            with open(path, "wb") as file:
                file.write(cert)
            cfg = {"base": "https://cdpj.partners.bancointer.com.br", "client_id": "id",
                   "client_secret": "secret", "cert_arquivo": path, "cert_senha": "", "conta": "123"}
            with (
                patch.object(app_module.db.session, "get", return_value=empresa),
                patch.object(app_module, "_inter_config_for_empresa", return_value=cfg),
                patch.object(app_module, "_inter_request", return_value={}),
                patch.object(app_module, "_inter_diagnosticar_cobranca", return_value={"pdf": {"status": "disponivel"}}) as charge,
            ):
                report = app_module._inter_diagnostico(7, item)
                self.assertEqual(report["faturamento"]["consulta_inter"]["pdf"]["status"], "disponivel")
                charge.assert_called_once_with("codigo", 7, False)
                charge.reset_mock()
                item.inter_status = "CANCELADO"
                report = app_module._inter_diagnostico(7, item)
                self.assertNotIn("consulta_inter", report["faturamento"])
                charge.assert_not_called()

    def test_inter_diagnostic_incomplete_configuration_does_not_contact_bank(self):
        with (
            patch.object(app_module.db.session, "get", return_value=app_module.Empresa(id=7, nome="Empresa")),
            patch.object(app_module, "_inter_config_for_empresa", return_value={}),
            patch.object(app_module, "_inter_request") as inter,
        ):
            report = app_module._inter_diagnostico(7)
        self.assertEqual(report["autenticacao"]["status"], "nao_executada")
        self.assertEqual(report["autenticacao"]["motivo"], "configuracao_incompleta")
        inter.assert_not_called()

    def test_inter_local_diagnostic_checks_actual_request_without_exposing_values(self):
        item = app_module.FaturamentoEnvio(
            id=5, cliente_id=10, contrato_id=11, medicao_id=12,
            cliente_nome="Nome privado", cliente_cnpj="12345678000195",
            cliente_email="", cliente_telefone="119876543210",
            cliente_endereco="", cliente_bairro="", cliente_cidade="São Paulo",
            cliente_estado="SP", cliente_cep="01001000",
            data_vencimento="2026-12-05", valor=100,
        )
        cliente = SimpleNamespace(
            logradouro="Rua privada", numero_end="1", complemento="", bairro="Centro",
            cidade="", estado="", cep="",
        )
        contrato = SimpleNamespace(emails_faturamento=("x" * 51) + "@example.com")
        medicao = SimpleNamespace(numero="120/2026", servicos='[{"vtot":100}]', desconto=0)
        lookup = {
            app_module.Cliente: cliente, app_module.Contrato: contrato,
            app_module.Medicao: medicao,
        }
        with (
            patch.object(app_module.db.session, "get", side_effect=lambda model, _: lookup[model]),
            patch.object(app_module, "localnow", return_value=datetime(2026, 12, 5, 20, 0)),
        ):
            result = app_module._inter_verificar_cobranca(item, {"conta": "001234-5"})
        self.assertEqual(
            {problem["campo"] for problem in result["problemas"]},
            {"conta", "dataVencimento", "pagador.email", "pagador.telefone"},
        )
        self.assertTrue(result["medicao_verificada"])
        serialized = json.dumps(result, ensure_ascii=False)
        for value in ("Nome privado", "12345678000195", "Rua privada", "001234-5", "@example.com"):
            self.assertNotIn(value, serialized)

    def test_inter_local_diagnostic_accepts_future_date_and_documented_limits(self):
        item = app_module.FaturamentoEnvio(
            cliente_nome="Cliente", cliente_cnpj="12345678000195",
            cliente_email="a@example.com", cliente_endereco="Rua A",
            cliente_bairro="Centro", cliente_cidade="São Paulo", cliente_estado="SP",
            cliente_cep="01001000", data_vencimento="2026-12-06", valor=2.5,
        )
        with patch.object(app_module, "localnow", return_value=datetime(2026, 12, 5, 21, 0)):
            result = app_module._inter_verificar_cobranca(item, {"conta": "12345"})
        self.assertEqual(result["problemas"], [])
        self.assertFalse(result["medicao_verificada"])

    def test_inter_diagnostic_routes_are_owner_only(self):
        client = app_module.app.test_client()
        with client.session_transaction() as sess:
            sess["uid"] = 1
            sess["perfil"] = "usuario"
        with patch.object(app_module, "is_owner_user", return_value=False):
            for path in ("/api/empresas/7/inter/diagnostico", "/api/inter/diagnostico/faturamento/5"):
                with self.subTest(path=path):
                    self.assertEqual(client.post(path, json={}).status_code, 403)

    def test_company_diagnostic_response_is_not_cached(self):
        client = app_module.app.test_client()
        with client.session_transaction() as sess:
            sess["uid"] = 1
            sess["perfil"] = "dono"
        report = {"tipo": "diagnostico_inter", "autenticacao": {"status": "falhou"}}
        with (
            patch.object(app_module, "is_owner_user", return_value=True),
            patch.object(app_module.db, "get_or_404", return_value=app_module.Empresa(id=7, nome="Empresa")),
            patch.object(app_module, "_inter_diagnostico", return_value=report),
        ):
            response = client.post("/api/empresas/7/inter/diagnostico", json={})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), report)
        self.assertEqual(response.headers["Cache-Control"], "no-store")

    def test_company_diagnostic_produces_safe_report_for_real_tls_alert(self):
        cert, key = self.inter_pem_pair()
        package = pkcs12.serialize_key_and_certificates(
            b"inter", serialization.load_pem_private_key(key, None),
            x509.load_pem_x509_certificate(cert), None, serialization.NoEncryption()
        )
        client = app_module.app.test_client()
        with client.session_transaction() as sess:
            sess["uid"] = 1
            sess["perfil"] = "dono"
        with tempfile.TemporaryDirectory() as root:
            path = os.path.join(root, "certificate.p12")
            with open(path, "wb") as file:
                file.write(package)
            empresa = app_module.Empresa(
                id=7, nome="Empresa", inter_ambiente="producao",
                inter_client_id="id-sensivel", inter_client_secret="segredo-sensivel",
                inter_cert_arquivo=path, inter_conta_corrente="conta-sensivel",
            )
            with (
                patch.object(app_module, "is_owner_user", return_value=True),
                patch.object(app_module.db, "get_or_404", return_value=empresa),
                patch.object(app_module.db.session, "get", return_value=empresa),
                patch.object(
                    app_module.urllib.request, "urlopen",
                    side_effect=app_module.urllib.error.URLError(ssl.SSLError("[SSL: TLSV1_ALERT_UNKNOWN_CA]")),
                ) as inter,
            ):
                response = client.post("/api/empresas/7/inter/diagnostico", json={})
            data = response.get_json()
            self.assertEqual(response.status_code, 200)
            self.assertEqual(data["autenticacao"]["falha"]["categoria"], "certificado_cliente_rejeitado_ca_desconhecida")
            self.assertEqual(data["tls"]["verificacao_servidor"], "ativada")
            self.assertEqual(inter.call_count, 1)
            self.assertTrue(inter.call_args.args[0].full_url.endswith("/oauth/v2/token"))
            for secret in ("id-sensivel", "segredo-sensivel", "conta-sensivel", path):
                self.assertNotIn(secret, response.get_data(as_text=True))

    def test_billing_diagnostic_uses_saved_measurement_company(self):
        item = app_module.FaturamentoEnvio(id=5, empresa_id=7, medicao_id=10)
        medicao = app_module.Medicao(id=10, empresa_id=8)
        with (
            app_module.app.test_request_context(method="POST"),
            patch.object(app_module.db, "get_or_404", return_value=item),
            patch.object(app_module.db.session, "get", return_value=medicao),
            patch.object(app_module, "_inter_diagnostico_resposta") as response,
        ):
            app_module.api_faturamento_inter_diagnostico.__wrapped__(5)
        response.assert_called_once_with(8, item)

    def test_old_inter_tls_error_is_explained_when_opening_billing(self):
        item = app_module.FaturamentoEnvio(
            id=1, cliente_nome="Cliente", inter_erro="<urlopen error [SSL: TLSV1_ALERT_UNKNOWN_CA]>"
        )
        with (
            app_module.app.test_request_context(),
            patch.object(app_module.db, "get_or_404", return_value=item),
        ):
            response = app_module.api_cobranca_faturamento_detalhe.__wrapped__(1)
        self.assertIn("certificado apresentado", response.get_json()["item"]["inter_erro"])
        self.assertIn("TLSV1_ALERT_UNKNOWN_CA", item.inter_erro)

    def test_opening_billing_does_not_recalculate_saved_dates(self):
        item = app_module.FaturamentoEnvio(
            id=1,
            status="pendente",
            competencia="2027-01",
            data_prevista="2027-01-01",
            data_vencimento="2027-01-20",
        )
        with (
            app_module.app.test_request_context(),
            patch.object(app_module.db, "get_or_404", return_value=item),
            patch.object(app_module, "_faturamento_recuperar_valor_nf", return_value=False),
            patch.object(app_module.db.session, "commit") as commit,
        ):
            response = app_module.api_cobranca_faturamento_detalhe.__wrapped__(1)
        payload = response.get_json()["item"]
        self.assertEqual(payload["data_prevista"], "2027-01-01")
        self.assertEqual(payload["data_vencimento"], "2027-01-20")
        commit.assert_not_called()

    def test_company_inter_rejects_mismatched_key_without_changing_configuration(self):
        cert, _ = self.inter_pem_pair()
        _, other_key = self.inter_pem_pair()
        empresa = app_module.Empresa(id=7, nome="Empresa", inter_client_id="antigo")
        data = {
            "ambiente": "producao", "client_id": "novo",
            "certificado": (BytesIO(cert), "inter.crt"),
            "chave_privada": (BytesIO(other_key), "inter.key"),
        }
        with (
            app_module.app.test_request_context(method="POST", data=data),
            patch.object(app_module.db, "get_or_404", return_value=empresa),
            patch.object(app_module.db.session, "rollback"),
            patch.object(app_module.db.session, "commit") as commit,
        ):
            response, status = app_module.api_empresa_inter_save.__wrapped__(7)
        self.assertEqual(status, 400)
        self.assertIn("não correspondem", response.get_json()["erro"])
        self.assertEqual(empresa.inter_client_id, "antigo")
        commit.assert_not_called()

    def test_company_inter_accepts_encrypted_p12_and_keeps_secret_when_blank(self):
        cert, key = self.inter_pem_pair()
        package = pkcs12.serialize_key_and_certificates(
            b"inter", serialization.load_pem_private_key(key, None),
            x509.load_pem_x509_certificate(cert), None,
            serialization.BestAvailableEncryption(b"password"),
        )
        empresa = app_module.Empresa(id=7, nome="Empresa", inter_client_secret="old-secret")
        with tempfile.TemporaryDirectory() as root:
            data = {
                "client_id": "id", "conta_corrente": "123", "cert_senha": "password",
                "certificado": (BytesIO(package), "inter.pfx"),
            }
            with (
                app_module.app.test_request_context(method="POST", data=data),
                patch.object(app_module, "UPLOAD_ROOT", root),
                patch.object(app_module.db, "get_or_404", return_value=empresa),
                patch.object(app_module.db.session, "commit"),
                patch.object(app_module, "audit_event"),
            ):
                response = app_module.api_empresa_inter_save.__wrapped__(7)
                self.assertTrue(response.get_json()["ok"])
                self.assertEqual(empresa.inter_client_secret, "old-secret")
                self.assertEqual(app_module._cert_decrypt_senha(empresa.inter_cert_senha), "password")
                with open(os.path.join(root, empresa.inter_cert_arquivo), "rb") as f:
                    self.assertIsNotNone(pkcs12.load_key_and_certificates(f.read(), b"password")[0])

    def test_company_inter_test_uses_only_saved_company_credentials(self):
        with (
            app_module.app.test_request_context(method="POST"),
            patch.object(app_module.db, "get_or_404", return_value=app_module.Empresa(id=7, nome="Empresa")),
            patch.object(app_module, "_inter_request", return_value={}) as request,
        ):
            response = app_module.api_empresa_inter_testar.__wrapped__(7)
        self.assertTrue(response.get_json()["ok"])
        request.assert_called_once_with(
            "POST", None, scope="boleto-cobranca.read boleto-cobranca.write",
            empresa_id=7, permitir_global=False,
        )

    def test_company_inter_test_rejects_non_owner(self):
        client = app_module.app.test_client()
        with client.session_transaction() as sess:
            sess["uid"] = 1
            sess["perfil"] = "usuario"
        with patch.object(app_module, "is_owner_user", return_value=False):
            response = client.post("/api/empresas/7/inter/testar", json={})
        self.assertEqual(response.status_code, 403)

    def test_inter_authentication_test_requests_token_without_creating_charge(self):
        cert, key = self.inter_pem_pair()
        certificate = x509.load_pem_x509_certificate(cert)
        private_key = serialization.load_pem_private_key(key, None)
        package = pkcs12.serialize_key_and_certificates(
            b"inter", private_key, certificate, None, serialization.NoEncryption()
        )
        with tempfile.TemporaryDirectory() as root:
            path = os.path.join(root, "certificate.p12")
            with open(path, "wb") as file:
                file.write(package)
            cfg = {
                "base": "https://example.invalid", "client_id": "id", "client_secret": "secret",
                "cert_arquivo": path, "cert_senha": "", "conta": "123",
            }
            response = MagicMock()
            response.__enter__.return_value.read.return_value = b'{"access_token":"token"}'
            with (
                patch.object(app_module, "_inter_config_for_empresa", return_value=cfg),
                patch.object(app_module.urllib.request, "urlopen", return_value=response) as urlopen,
            ):
                app_module._inter_request(
                    "POST", None, scope="boleto-cobranca.read boleto-cobranca.write",
                    empresa_id=7, permitir_global=False,
                )
            urlopen.assert_called_once()
            sent = urlopen.call_args.args[0]
            self.assertEqual(sent.full_url, "https://example.invalid/oauth/v2/token")
            scope = app_module.urllib.parse.parse_qs(sent.data.decode())["scope"]
            self.assertEqual(scope, ["boleto-cobranca.read boleto-cobranca.write"])

    def test_previous_global_charge_keeps_global_cancellation(self):
        item = app_module.FaturamentoEnvio(
            id=1, empresa_id=7, inter_codigo="antigo", inter_origem="global",
        )
        with (
            patch.object(app_module, "_inter_request", return_value={}) as inter,
        ):
            app_module._faturamento_cancelar_boleto_inter(item, "Cancelamento")
        self.assertIsNone(inter.call_args.kwargs["empresa_id"])
        self.assertEqual(item.inter_status, "CANCELADO")

    def test_company_charge_cancellation_cannot_fallback_to_global(self):
        item = app_module.FaturamentoEnvio(
            id=1, empresa_id=7, inter_codigo="empresa", inter_origem="empresa",
        )
        with patch.object(app_module, "_inter_request", return_value={}) as inter:
            app_module._faturamento_cancelar_boleto_inter(item, "Cancelamento")
        self.assertEqual(inter.call_args.kwargs, {"empresa_id": 7, "permitir_global": False})

    def test_company_setup_marks_existing_global_charges_before_switch(self):
        empresa = app_module.Empresa(id=7, nome="Empresa")
        antigo = app_module.FaturamentoEnvio(id=1, inter_codigo="antigo", inter_origem="")
        query = MagicMock()
        query.outerjoin.return_value = query
        query.filter.return_value = query
        query.all.return_value = [antigo]
        with (
            app_module.app.test_request_context(method="POST", data={"client_id": "novo"}),
            patch.object(app_module.db, "get_or_404", return_value=empresa),
            patch.object(app_module.db.session, "query", return_value=query),
            patch.object(app_module.db.session, "commit"),
            patch.object(app_module, "audit_event"),
        ):
            response = app_module.api_empresa_inter_save.__wrapped__(7)
        self.assertTrue(response.get_json()["ok"])
        self.assertEqual(antigo.inter_origem, "global")

    def test_company_setup_identifies_legacy_charges_by_actual_issuer(self):
        with app_module.app.test_request_context(method="POST", data={"client_id": "novo"}):
            db = app_module.db
            empresa = app_module.Empresa(nome="Empresa A")
            outra = app_module.Empresa(nome="Empresa B")
            db.session.add_all([empresa, outra])
            db.session.flush()
            cliente = app_module.Cliente(nome="Cliente", empresa_id=empresa.id)
            medicao = app_module.Medicao(empresa_id=outra.id)
            db.session.add_all([cliente, medicao])
            db.session.flush()
            historico = app_module.FaturamentoEnvio(cliente_id=cliente.id, inter_codigo="antigo")
            outra_empresa = app_module.FaturamentoEnvio(
                cliente_id=cliente.id, medicao_id=medicao.id, inter_codigo="outra"
            )
            proprio = app_module.FaturamentoEnvio(
                empresa_id=empresa.id, inter_codigo="proprio", inter_origem="empresa"
            )
            db.session.add_all([historico, outra_empresa, proprio])
            db.session.flush()
            try:
                with patch.object(db.session, "commit"), patch.object(app_module, "audit_event"):
                    response = app_module.api_empresa_inter_save.__wrapped__(empresa.id)
                self.assertTrue(response.get_json()["ok"])
                self.assertEqual(historico.inter_origem, "global")
                self.assertFalse(outra_empresa.inter_origem)
                self.assertEqual(proprio.inter_origem, "empresa")
            finally:
                db.session.rollback()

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

    def test_inter_pdf_retries_only_the_processing_response(self):
        processing = RuntimeError(
            "Banco Inter retornou HTTP 400: Não foi possível gerar o boleto PDF, "
            "tente novamente após conclusão do processamento da cobrança."
        )
        with (
            patch.object(app_module, "_inter_request", side_effect=[processing, {"pdf": "ok"}]) as inter,
            patch.object(app_module.time, "sleep") as sleep,
        ):
            result = app_module._inter_obter_pdf("codigo-1", 7, permitir_global=False)
        self.assertEqual(result, {"pdf": "ok"})
        self.assertEqual(inter.call_count, 2)
        self.assertTrue(all(call.args[1] == "/cobranca/v3/cobrancas/codigo-1/pdf"
                            for call in inter.call_args_list))
        sleep.assert_called_once_with(2)
        with (
            patch.object(app_module, "_inter_request", side_effect=RuntimeError("Banco Inter retornou HTTP 400: Conta inválida")) as inter,
            patch.object(app_module.time, "sleep") as sleep,
        ):
            with self.assertRaisesRegex(RuntimeError, "Conta inválida"):
                app_module._inter_obter_pdf("codigo-1", 7, permitir_global=False)
        inter.assert_called_once()
        sleep.assert_not_called()
        with (
            patch.object(app_module, "_inter_request", side_effect=RuntimeError("Banco Inter retornou HTTP 429")) as inter,
            patch.object(app_module.time, "sleep") as sleep,
        ):
            with self.assertRaises(app_module.InterPdfLimiteExcedido):
                app_module._inter_obter_pdf("codigo-1", 7, permitir_global=False)
        inter.assert_called_once()
        sleep.assert_not_called()

    def test_inter_checks_status_before_pdf_and_stops_when_processing_or_failed(self):
        pending = {"cobranca": {"situacao": "EM_PROCESSAMENTO"}}
        with (
            patch.object(app_module, "_inter_request", side_effect=[pending, pending]) as inter,
            patch.object(app_module.time, "sleep") as sleep,
        ):
            with self.assertRaises(app_module.InterPdfEmProcessamento):
                app_module._inter_aguardar_cobranca("codigo-1", 7, False)
        self.assertEqual(inter.call_count, 2)
        self.assertTrue(all(call.args[1] == "/cobranca/v3/cobrancas/codigo-1"
                            for call in inter.call_args_list))
        sleep.assert_called_once_with(1)
        with patch.object(app_module, "_inter_request", return_value={
            "cobranca": {"situacao": "FALHA_EMISSAO"},
        }):
            with self.assertRaisesRegex(RuntimeError, "não está disponível"):
                app_module._inter_aguardar_cobranca("codigo-1", 7, False)

    def test_inter_unknown_emission_is_claimed_only_once(self):
        with app_module.app.test_request_context():
            item = app_module.FaturamentoEnvio(status="pendente", inter_codigo="", inter_status="")
            app_module.db.session.add(item)
            app_module.db.session.commit()
            self.assertTrue(app_module._faturamento_inter_iniciar_emissao(item))
            self.assertEqual(item.inter_status, "EMISSAO_DESCONHECIDA")
            self.assertFalse(app_module._faturamento_inter_iniciar_emissao(item))

    def test_inter_retry_queue_is_durable_and_claimed_once(self):
        now = app_module.utcnow()
        with app_module.app.app_context():
            item = app_module.FaturamentoEnvio(
                status="pendente", inter_codigo="worker-test",
                inter_status="EM_PROCESSAMENTO", inter_retry_at=now,
                inter_retry_base_url="https://portal.example/",
            )
            app_module.db.session.add(item)
            app_module.db.session.commit()
            item_id = item.id
        try:
            with patch.object(app_module, "utcnow", return_value=now + timedelta(seconds=1)):
                self.assertEqual(
                    app_module._faturamento_inter_claim_due(),
                    (item_id, "https://portal.example/"),
                )
                self.assertIsNone(app_module._faturamento_inter_claim_due())
            with app_module.app.app_context():
                saved = app_module.db.session.get(app_module.FaturamentoEnvio, item_id)
                self.assertGreater(saved.inter_retry_lock_until, now)
                self.assertIsNotNone(saved.inter_retry_at)
        finally:
            with app_module.app.app_context():
                saved = app_module.db.session.get(app_module.FaturamentoEnvio, item_id)
                if saved:
                    app_module.db.session.delete(saved)
                    app_module.db.session.commit()

    def test_inter_retry_route_does_not_duplicate_a_queued_request(self):
        queued = SimpleNamespace(
            id=123, status="pendente",
            inter_retry_at=app_module.utcnow() + timedelta(seconds=15),
            inter_retry_lock_until=None,
            to_dict=lambda: {"id": 123, "status": "pendente"},
        )
        with (
            app_module.app.test_request_context(
                "/api/cobranca/faturamento/123/enviar", method="POST", json={},
            ),
            patch.object(app_module.db, "get_or_404", return_value=queued),
            patch.object(app_module, "_inter_request") as inter,
        ):
            response, status = app_module.api_cobranca_faturamento_enviar.__wrapped__(123)
        self.assertEqual(status, 202)
        self.assertTrue(response.get_json()["envio_automatico"])
        inter.assert_not_called()

    def test_worker_emits_downloads_and_emails_after_browser_request_finishes(self):
        with app_module.app.app_context():
            medicao = app_module.Medicao(
                numero="999/2026", cliente_cnpj="12345678000195",
                dt_vencimento="2026-12-10", desconto=0,
                servicos=json.dumps([{"desc": "Revisado", "vtot": 100}]),
            )
            app_module.db.session.add(medicao)
            app_module.db.session.flush()
            item = app_module.FaturamentoEnvio(
                medicao_id=medicao.id, cliente_nome="Cliente",
                cliente_cnpj="12345678000195", cliente_email="teste@example.com",
                competencia="2026-12", data_prevista="2026-12-10",
                valor=100, desconto=0, status="pendente",
            )
            app_module.db.session.add(item)
            app_module.db.session.commit()
            item_id, medicao_id = item.id, medicao.id

        calls = []

        def fake_inter(method, path, *args, **kwargs):
            calls.append((method, path))
            if method == "POST":
                kwargs["antes_operacao"]()
                return {"codigoSolicitacao": "codigo-worker"}
            if path.endswith("/pdf"):
                return {"pdf": base64.b64encode(b"%PDF-boleto").decode()}
            return {"cobranca": {"situacao": "A_RECEBER"}}

        try:
            with (
                tempfile.TemporaryDirectory() as root,
                patch.object(app_module, "UPLOAD_ROOT", root),
                patch.object(app_module, "_inter_config_for_empresa", return_value={
                    "client_id": "id", "client_secret": "secret", "cert_arquivo": "cert", "conta": "123",
                }),
                patch.object(app_module, "_faturamento_inter_pagador", return_value={}),
                patch.object(app_module, "_inter_request", side_effect=fake_inter),
                patch.object(app_module, "_build_pdf", side_effect=lambda *a, **k: app_module.app.response_class(b"%PDF-medicao")),
                patch.object(app_module, "smtp_send_text", return_value=None) as smtp,
                patch.object(app_module, "audit_event"),
            ):
                with app_module.app.test_request_context(
                    f"/api/cobranca/faturamento/{item_id}/enviar",
                    base_url="https://portal.example/", method="POST", json={},
                ):
                    response, status = app_module.api_cobranca_faturamento_enviar.__wrapped__(item_id)
                    self.assertEqual(status, 202)
                    self.assertTrue(response.get_json()["envio_automatico"])
                self.assertEqual(calls, [])
                smtp.assert_not_called()

                job = app_module._faturamento_inter_claim_due()
                self.assertEqual(job, (item_id, "https://portal.example/"))
                app_module._faturamento_inter_processar_job(*job)
                self.assertEqual(len(calls), 1)
                smtp.assert_not_called()
                with app_module.app.app_context():
                    queued = app_module.db.session.get(app_module.FaturamentoEnvio, item_id)
                    self.assertEqual(queued.inter_codigo, "codigo-worker")
                    queued.inter_retry_at = app_module.utcnow()
                    app_module.db.session.commit()
                job = app_module._faturamento_inter_claim_due()
                app_module._faturamento_inter_processar_job(*job)
                smtp.assert_called_once()
                with app_module.app.app_context():
                    completed = app_module.db.session.get(app_module.FaturamentoEnvio, item_id)
                    self.assertEqual(completed.status, "enviado")
                    self.assertIsNone(completed.inter_retry_at)
                    self.assertFalse(completed.inter_retry_enviando)
                self.assertEqual([method for method, _ in calls], ["POST", "GET", "GET"])
        finally:
            with app_module.app.app_context():
                item = app_module.db.session.get(app_module.FaturamentoEnvio, item_id)
                if item:
                    app_module.db.session.delete(item)
                medicao = app_module.db.session.get(app_module.Medicao, medicao_id)
                if medicao:
                    app_module.db.session.delete(medicao)
                app_module.db.session.commit()

    def test_inter_worker_sends_after_pdf_is_ready_without_browser_request(self):
        with app_module.app.app_context():
            item = app_module.FaturamentoEnvio(
                status="pendente", inter_codigo="worker-test",
                inter_status="BOLETO_GERADO", inter_retry_at=app_module.utcnow(),
                inter_retry_lock_until=app_module.utcnow() + timedelta(minutes=5),
                inter_retry_base_url="https://portal.example/",
            )
            app_module.db.session.add(item)
            app_module.db.session.commit()
            item_id = item.id
            pdf_ready = app_module.app.response_class(
                json.dumps({"boleto_pronto": True}), status=202, mimetype="application/json",
            )
            email_sent = app_module.app.response_class(
                json.dumps({"ok": True}), status=200, mimetype="application/json",
            )
        try:
            with patch.object(
                app_module, "_faturamento_inter_worker_request",
                side_effect=[(pdf_ready, 202), (email_sent, 200)],
            ) as worker_request:
                app_module._faturamento_inter_processar_job(item_id, "https://portal.example/")
            self.assertEqual(worker_request.call_count, 2)
            with app_module.app.app_context():
                saved = app_module.db.session.get(app_module.FaturamentoEnvio, item_id)
                self.assertIsNone(saved.inter_retry_at)
                self.assertIsNone(saved.inter_retry_lock_until)
                self.assertEqual(saved.inter_retry_base_url, "")
        finally:
            with app_module.app.app_context():
                saved = app_module.db.session.get(app_module.FaturamentoEnvio, item_id)
                if saved:
                    app_module.db.session.delete(saved)
                    app_module.db.session.commit()

    def test_inter_worker_retries_transient_pdf_gateway_errors_but_not_email_failures(self):
        created = []
        with app_module.app.app_context():
            for inter_status in ("EM_PROCESSAMENTO", "BOLETO_GERADO"):
                item = app_module.FaturamentoEnvio(
                    status="pendente", inter_codigo=f"worker-{inter_status}",
                    inter_status=inter_status, inter_retry_at=app_module.utcnow(),
                    inter_retry_lock_until=app_module.utcnow() + timedelta(minutes=5),
                    inter_retry_base_url="https://portal.example/",
                )
                app_module.db.session.add(item)
                created.append(item)
            app_module.db.session.commit()
            ids = [item.id for item in created]

        def transient_failure(item_id, _base_url):
            with app_module.app.app_context():
                item = app_module.db.session.get(app_module.FaturamentoEnvio, item_id)
                item.status = "erro"
                item.inter_erro = "Banco Inter retornou HTTP 503."
                app_module.db.session.commit()
            response = app_module.app.response_class(
                json.dumps({"erro": "Falha temporária"}), status=502, mimetype="application/json",
            )
            return response, 502

        def email_failure(item_id, _base_url):
            with app_module.app.app_context():
                item = app_module.db.session.get(app_module.FaturamentoEnvio, item_id)
                item.status = "erro"
                item.inter_erro = "Falha SMTP."
                app_module.db.session.commit()
            response = app_module.app.response_class(
                json.dumps({"erro": "Falha SMTP"}), status=502, mimetype="application/json",
            )
            return response, 502

        try:
            with patch.object(
                app_module, "_faturamento_inter_worker_request",
                side_effect=lambda item_id, base_url: (
                    transient_failure(item_id, base_url)
                    if item_id == ids[0] else email_failure(item_id, base_url)
                ),
            ):
                app_module._faturamento_inter_processar_job(ids[0], "https://portal.example/")
                app_module._faturamento_inter_processar_job(ids[1], "https://portal.example/")
            with app_module.app.app_context():
                retry_pdf = app_module.db.session.get(app_module.FaturamentoEnvio, ids[0])
                retry_email = app_module.db.session.get(app_module.FaturamentoEnvio, ids[1])
                self.assertIsNotNone(retry_pdf.inter_retry_at)
                self.assertEqual(retry_pdf.status, "pendente")
                self.assertIsNone(retry_pdf.inter_retry_lock_until)
                self.assertIsNone(retry_email.inter_retry_at)
                self.assertIsNone(retry_email.inter_retry_lock_until)
        finally:
            with app_module.app.app_context():
                for item_id in ids:
                    saved = app_module.db.session.get(app_module.FaturamentoEnvio, item_id)
                    if saved:
                        app_module.db.session.delete(saved)
                app_module.db.session.commit()

    def test_inter_worker_does_not_repeat_an_email_with_uncertain_delivery(self):
        with app_module.app.app_context():
            item = app_module.FaturamentoEnvio(
                status="processando", inter_codigo="worker-uncertain",
                inter_status="BOLETO_GERADO", inter_retry_at=app_module.utcnow(),
                inter_retry_lock_until=app_module.utcnow() + timedelta(minutes=5),
                inter_retry_enviando=True,
                inter_retry_base_url="https://portal.example/",
            )
            app_module.db.session.add(item)
            app_module.db.session.commit()
            item_id = item.id
        try:
            with patch.object(app_module, "_faturamento_inter_worker_request") as worker_request:
                app_module._faturamento_inter_processar_job(item_id, "https://portal.example/")
            worker_request.assert_not_called()
            with app_module.app.app_context():
                saved = app_module.db.session.get(app_module.FaturamentoEnvio, item_id)
                self.assertEqual(saved.status, "erro")
                self.assertIn("Confira se a mensagem foi entregue", saved.inter_erro)
                self.assertIsNone(saved.inter_retry_at)
                self.assertIsNone(saved.inter_retry_lock_until)
        finally:
            with app_module.app.app_context():
                saved = app_module.db.session.get(app_module.FaturamentoEnvio, item_id)
                if saved:
                    app_module.db.session.delete(saved)
                    app_module.db.session.commit()

    def test_inter_timeout_does_not_repeat_uncertain_emission(self):
        with tempfile.TemporaryDirectory() as root, app_module.app.test_request_context(json={}):
            item = app_module.FaturamentoEnvio(
                medicao_id=10, empresa_id=7, cliente_nome="Cliente",
                cliente_cnpj="12345678000195", cliente_email="teste@example.com",
                competencia="2026-12", data_prevista="2026-12-10",
                valor=100, desconto=0, status="pendente",
            )
            app_module.db.session.add(item)
            app_module.db.session.commit()
            medicao = app_module.Medicao(
                id=10, numero="110/2026", cliente_cnpj=item.cliente_cnpj, empresa_id=7,
                dt_vencimento=item.data_prevista, desconto=0,
                servicos=json.dumps([{"desc": "Revisado", "vtot": 100}]),
            )
            def timeout_depois_de_iniciar(*args, **kwargs):
                kwargs["antes_operacao"]()
                raise TimeoutError("timeout")

            with (
                patch.object(app_module, "UPLOAD_ROOT", root),
                patch.object(app_module.db, "get_or_404", return_value=item),
                patch.object(app_module.db.session, "get", return_value=None),
                patch.object(app_module, "_faturamento_obter_medicao", return_value=medicao),
                patch.object(app_module, "_faturamento_inter_pagador", return_value={}),
                patch.object(app_module, "_inter_config_for_empresa", return_value={
                    "client_id": "a", "client_secret": "b", "cert_arquivo": "c", "conta": "d",
                }),
                patch.object(app_module, "_inter_request", side_effect=timeout_depois_de_iniciar) as inter,
                patch.object(app_module, "smtp_send_text") as smtp,
            ):
                app_module.request.environ["faturamento_inter_background_worker"] = True
                _, status = app_module.api_cobranca_faturamento_enviar.__wrapped__(item.id)
                self.assertEqual(status, 502)
                self.assertEqual(item.inter_status, "EMISSAO_DESCONHECIDA")
                response, status = app_module.api_cobranca_faturamento_enviar.__wrapped__(item.id)
                self.assertEqual(status, 409)
                self.assertIn("consulte o banco", response.get_json()["erro"].lower())
                inter.assert_called_once()
                smtp.assert_not_called()

    def test_inter_invalid_pdf_does_not_send_email(self):
        item = app_module.FaturamentoEnvio(
            id=1, medicao_id=10, empresa_id=7, cliente_nome="Cliente",
            cliente_cnpj="12345678000195", cliente_email="teste@example.com",
            competencia="2026-12", data_prevista="2026-12-10", valor=100, desconto=0,
            status="pendente", inter_codigo="codigo-1", inter_origem="empresa",
        )
        medicao = app_module.Medicao(
            id=10, numero="110/2026", cliente_cnpj=item.cliente_cnpj, empresa_id=7,
            dt_vencimento=item.data_prevista, desconto=0,
            servicos=json.dumps([{"desc": "Revisado", "vtot": 100}]),
        )
        with (
            tempfile.TemporaryDirectory() as root,
            app_module.app.test_request_context(json={}),
            patch.object(app_module, "UPLOAD_ROOT", root),
            patch.object(app_module.db, "get_or_404", return_value=item),
            patch.object(app_module.db.session, "get", return_value=None),
            patch.object(app_module.db.session, "commit"),
            patch.object(app_module, "_faturamento_obter_medicao", return_value=medicao),
            patch.object(app_module, "_inter_config_for_empresa", return_value={}),
            patch.object(app_module, "_inter_request", side_effect=[
                {"cobranca": {"situacao": "A_RECEBER"}},
                {"pdf": base64.b64encode(b"nao e pdf").decode()},
            ]),
            patch.object(app_module, "smtp_send_text") as smtp,
        ):
            app_module.request.environ["faturamento_inter_background_worker"] = True
            response, status = app_module.api_cobranca_faturamento_enviar.__wrapped__(1)
            self.assertEqual(status, 502)
            self.assertIn("não retornou o PDF", response.get_json()["erro"])
            smtp.assert_not_called()

    def test_pending_inter_pdf_reuses_charge_and_does_not_send_until_ready(self):
        processing = RuntimeError(
            "Banco Inter retornou HTTP 400: Não foi possível gerar o boleto PDF, "
            "tente novamente após conclusão do processamento da cobrança."
        )
        item = app_module.FaturamentoEnvio(
            id=1, medicao_id=10, empresa_id=7, cliente_nome="Cliente",
            cliente_cnpj="12345678000195", cliente_email="teste@example.com",
            cliente_telefone="", competencia="2026-12", data_prevista="2026-12-10",
            valor=100, desconto=0, status="erro", inter_codigo="codigo-1",
            inter_origem="empresa", inter_status="EM_PROCESSAMENTO", inter_erro=str(processing),
        )
        medicao = app_module.Medicao(
            id=10, numero="110/2026", cliente_cnpj=item.cliente_cnpj, empresa_id=7,
            dt_vencimento=item.data_prevista, desconto=0,
            servicos=json.dumps([{"desc": "Revisado", "vtot": 100}]),
        )
        ready = {"cobranca": {"situacao": "A_RECEBER"}}
        bank = [ready, RuntimeError("Banco Inter retornou HTTP 429"),
                ready, processing, processing, processing,
                ready, {"pdf": base64.b64encode(b"%PDF-boleto").decode()}]
        with (
            tempfile.TemporaryDirectory() as root,
            app_module.app.test_request_context(json={}) as request_ctx,
            patch.object(app_module, "UPLOAD_ROOT", root),
            patch.object(app_module.db, "get_or_404", return_value=item),
            patch.object(app_module.db.session, "get", side_effect=lambda model, _: medicao if model is app_module.Medicao else (None if model is app_module.EmpresaFiscal else app_module.Empresa(id=7, nome="Empresa"))),
            patch.object(app_module.db.session, "commit"),
            patch.object(app_module, "_inter_config_for_empresa", return_value={"client_id": "a", "client_secret": "b", "cert_arquivo": "c", "conta": "d"}),
            patch.object(app_module, "_inter_request", side_effect=bank) as inter,
            patch.object(app_module.time, "sleep"),
            patch.object(app_module, "_build_pdf", return_value=app_module.app.response_class(b"%PDF-medicao")),
            patch.object(app_module, "smtp_send_text") as smtp,
            patch.object(app_module, "audit_event"),
        ):
            response, status = app_module.api_cobranca_faturamento_enviar.__wrapped__(1)
            self.assertEqual(status, 202)
            self.assertTrue(response.get_json()["envio_automatico"])
            inter.assert_not_called()
            smtp.assert_not_called()
            request_ctx.request.environ["faturamento_inter_background_worker"] = True
            response, status = app_module.api_cobranca_faturamento_enviar.__wrapped__(1)
            self.assertEqual(status, 202)
            self.assertIn("um minuto", response.get_json()["mensagem"])
            self.assertEqual(item.inter_codigo, "codigo-1")
            smtp.assert_not_called()
            request_ctx.request.environ["faturamento_inter_background_worker"] = True
            response, status = app_module.api_cobranca_faturamento_enviar.__wrapped__(1)
            self.assertEqual(status, 202)
            self.assertTrue(response.get_json()["processando_inter"])
            self.assertEqual(item.status, "pendente")
            self.assertEqual(item.inter_codigo, "codigo-1")
            self.assertEqual(item.inter_erro, "")
            smtp.assert_not_called()
            response, status = app_module.api_cobranca_faturamento_enviar.__wrapped__(1)
            self.assertEqual(status, 202)
            self.assertTrue(response.get_json()["boleto_pronto"])
            smtp.assert_not_called()
            response, status = app_module.api_cobranca_faturamento_enviar.__wrapped__(1)
            self.assertEqual(status, 200, response.get_json())
            self.assertTrue(response.get_json()["ok"])
            smtp.assert_called_once()
            self.assertEqual(item.status, "enviado")
        self.assertEqual(inter.call_count, 8)
        self.assertTrue(all(call.args[0] == "GET" and "/codigo-1" in call.args[1]
                            for call in inter.call_args_list))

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
                    cliente_telefone="11987654321", cliente_endereco="Rua A", cliente_bairro="Centro",
                    cliente_cidade="São Paulo", cliente_estado="SP", cliente_cep="01001000",
                    competencia="2026-12", data_prevista="2026-12-10", valor=100,
                    desconto=10, status="pendente", nf_caminho="nota.pdf", empresa_id=7,
                    nf_valor=75,
                    boleto_caminho="" if automatic else "boleto.pdf",
                    descricao_servico="Descrição original", observacoes="Mensagem",
                )
                medicao = app_module.Medicao(
                    id=10, numero="110/2026", cliente_cnpj=item.cliente_cnpj,
                    empresa_id=7, dt_vencimento=item.data_prevista, desconto=10,
                    servicos=json.dumps([{"desc": "Revisado", "vtot": 100}]),
                )
                pdf_data = app_module.app.response_class(b"%PDF-medicao")
                bank = [
                    {"codigoSolicitacao": "codigo-1"},
                    {"cobranca": {"situacao": "A_RECEBER"}},
                    {"pdf": base64.b64encode(b"%PDF-boleto").decode()},
                ]
                attachments = []

                def capture_email(*args, **kwargs):
                    for anexo in kwargs["anexos"]:
                        with open(anexo["path"], "rb") as file:
                            attachments.append(file.read())

                with (
                    app_module.app.test_request_context(json={}) as request_ctx,
                    patch.object(app_module, "UPLOAD_ROOT", root),
                    patch.object(app_module.db, "get_or_404", return_value=item),
                    patch.object(app_module.db.session, "get", side_effect=lambda model, _: medicao if model is app_module.Medicao else (None if model is app_module.EmpresaFiscal else app_module.Empresa(id=7, nome="Empresa"))),
                    patch.object(app_module.db.session, "commit"),
                    patch.object(app_module, "_inter_config_for_empresa", return_value={"client_id": "a", "client_secret": "b", "cert_arquivo": "c", "conta": "d"}),
                    patch.object(app_module, "_faturamento_inter_iniciar_emissao", return_value=True),
                    patch.object(app_module, "_inter_request", side_effect=bank) as inter,
                    patch.object(app_module, "_build_pdf", return_value=pdf_data) as pdf,
                    patch.object(app_module, "smtp_send_text", side_effect=capture_email) as smtp,
                    patch.object(app_module, "wa_send_pdf") as whatsapp,
                    patch.object(app_module, "wa_send_media_bytes") as whatsapp_media,
                    patch.object(app_module, "audit_event"),
                ):
                    response, status = app_module.api_cobranca_faturamento_enviar.__wrapped__(1)
                    self.assertEqual(status, 202)
                    self.assertTrue(response.get_json()["envio_automatico"])
                    inter.assert_not_called()
                    smtp.assert_not_called()
                    request_ctx.request.environ["faturamento_inter_background_worker"] = True
                    response, status = app_module.api_cobranca_faturamento_enviar.__wrapped__(1)
                    if automatic:
                        self.assertEqual(status, 202)
                        self.assertTrue(response.get_json()["processando_inter"])
                        self.assertEqual(item.inter_codigo, "codigo-1")
                        self.assertEqual(inter.call_count, 1)
                        smtp.assert_not_called()
                        response, status = app_module.api_cobranca_faturamento_enviar.__wrapped__(1)
                        self.assertEqual(status, 202)
                        self.assertTrue(response.get_json()["boleto_pronto"])
                        smtp.assert_not_called()
                        response, status = app_module.api_cobranca_faturamento_enviar.__wrapped__(1)

                self.assertEqual(status, 200, response.get_json())
                self.assertTrue(response.get_json()["ok"])
                self.assertEqual(attachments, [b"%PDF-boleto", b"%PDF-nota", b"%PDF-medicao"])
                whatsapp.assert_not_called()
                whatsapp_media.assert_not_called()
                self.assertIn("Prezado(a) <strong>Cliente</strong>", smtp.call_args.kwargs["corpo_html"])
                self.assertEqual(smtp.call_args.kwargs["reply_to"], "faturamento@rmfacilities.com.br")
                self.assertEqual(pdf.call_args.args[0]["svcs"][0]["desc"], "Revisado")
                self.assertEqual(pdf.call_args.args[0]["nf_valor_pagamento"], 75)
                self.assertEqual(inter.call_count, 3 if automatic else 0)
                if automatic:
                    self.assertEqual(inter.call_args_list[0].args[2]["numDiasAgenda"], 60)
                    self.assertEqual(inter.call_args_list[0].args[2]["valorNominal"], 75)
                    self.assertEqual(inter.call_args_list[0].args[2]["multa"], {"codigo": "PERCENTUAL", "taxa": 4})
                    self.assertEqual(inter.call_args_list[0].args[2]["mora"], {"codigo": "TAXAMENSAL", "taxa": 2})
                    self.assertEqual(inter.call_args_list[0].kwargs["empresa_id"], 7)
                    self.assertFalse(inter.call_args_list[0].kwargs["permitir_global"])
                    self.assertFalse(inter.call_args_list[1].kwargs["permitir_global"])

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
                patch.object(app_module, "_inter_config_for_empresa", return_value={}) as config,
                patch.object(app_module, "_inter_request") as inter,
                patch.object(app_module, "_build_pdf", return_value=app_module.app.response_class(b"%PDF-m")),
                patch.object(app_module, "smtp_send_text", side_effect=lambda *a, **k: names.extend(x["name"] for x in k["anexos"])),
                patch.object(app_module, "audit_event"),
            ):
                app_module.request.environ["faturamento_inter_background_worker"] = True
                response, status = app_module.api_cobranca_faturamento_enviar.__wrapped__(1)
        self.assertEqual(status, 200)
        self.assertEqual(len(names), 1)
        self.assertTrue(names[0].startswith("Relatorio_Medicao"))
        inter.assert_not_called()
        config.assert_called_once_with(None, permitir_global=False)

    def test_existing_measurement_is_reused_without_overwriting_review(self):
        item = app_module.FaturamentoEnvio(medicao_id=10, valor=100, desconto=10)
        medicao = app_module.Medicao(id=10, servicos='[{"desc":"Revisado","vtot":100}]')
        with patch.object(app_module.db.session, "get", return_value=medicao):
            result = app_module._faturamento_obter_medicao(item, None)
        self.assertIs(result, medicao)
        self.assertIn("Revisado", medicao.servicos)

    def test_billing_recovers_missing_measurement_document_before_scheduling(self):
        cliente = app_module.Cliente(id=4, cnpj="04.517.241/0023-79", empresa_id=7)
        item = app_module.FaturamentoEnvio(
            id=1, medicao_id=10, cliente_id=4, empresa_id=7,
            cliente_cnpj="04517241002379", cliente_nome="Cliente",
            cliente_email="teste@example.com", data_prevista="2026-12-10",
            valor=100, desconto=0, status="pendente",
        )
        medicao = app_module.Medicao(
            id=10, numero="123", cliente_id=4, empresa_id=7, cliente_cnpj="",
            servicos='[{"desc":"Serviço","vtot":100}]',
        )
        with (
            app_module.app.test_request_context(json={}),
            patch.object(app_module.db, "get_or_404", return_value=item),
            patch.object(app_module.db.session, "get", side_effect=lambda model, _: {
                app_module.Cliente: cliente, app_module.Medicao: medicao,
            }.get(model)),
            patch.object(app_module.FaturamentoEnvio, "query") as query,
            patch.object(app_module.db.session, "commit"),
            patch.object(app_module, "_inter_request") as inter,
            patch.object(app_module, "smtp_send_text") as smtp,
        ):
            query.filter_by.return_value.all.return_value = [item]
            response, status = app_module.api_cobranca_faturamento_enviar.__wrapped__(1)
            self.assertEqual(status, 202, response.get_json())
            self.assertTrue(response.get_json()["envio_automatico"])
            self.assertEqual(medicao.cliente_cnpj, "04517241002379")
            inter.assert_not_called()
            smtp.assert_not_called()

    def test_missing_document_recovery_is_persisted_for_existing_billing(self):
        with app_module.app.app_context():
            empresa = app_module.Empresa(nome="Empresa de teste")
            cliente = app_module.Cliente(nome="Cliente de teste", cnpj="04.517.241/0023-79")
            app_module.db.session.add_all([empresa, cliente])
            app_module.db.session.flush()
            cliente.empresa_id = empresa.id
            medicao = app_module.Medicao(
                numero="TESTE-DOCUMENTO", cliente_id=cliente.id, empresa_id=empresa.id,
                cliente_nome=cliente.nome, cliente_cnpj="", servicos='[{"vtot":100}]',
            )
            app_module.db.session.add(medicao)
            app_module.db.session.flush()
            item = app_module.FaturamentoEnvio(
                medicao_id=medicao.id, cliente_id=cliente.id, empresa_id=empresa.id,
                cliente_nome=cliente.nome, cliente_cnpj="04517241002379",
                cliente_email="teste@example.com", data_prevista="2026-12-10",
                valor=100, desconto=0, status="pendente",
            )
            app_module.db.session.add(item)
            app_module.db.session.commit()
            item_id, medicao_id, cliente_id, empresa_id = item.id, medicao.id, cliente.id, empresa.id
        try:
            with (
                app_module.app.test_request_context(json={}),
                patch.object(app_module, "_faturamento_inter_agendar") as agendar,
                patch.object(app_module, "_inter_request") as inter,
                patch.object(app_module, "smtp_send_text") as smtp,
            ):
                response, status = app_module.api_cobranca_faturamento_enviar.__wrapped__(item_id)
                self.assertEqual(status, 202, response.get_json())
                agendar.assert_called_once()
                app_module.db.session.expire_all()
                self.assertEqual(app_module.db.session.get(app_module.Medicao, medicao_id).cliente_cnpj, "04517241002379")
                inter.assert_not_called()
                smtp.assert_not_called()
        finally:
            with app_module.app.app_context():
                for model, ident in ((app_module.FaturamentoEnvio, item_id), (app_module.Medicao, medicao_id),
                                     (app_module.Cliente, cliente_id), (app_module.Empresa, empresa_id)):
                    app_module.db.session.delete(app_module.db.session.get(model, ident))
                app_module.db.session.commit()

    def test_missing_measurement_document_is_not_filled_when_identity_or_safety_is_uncertain(self):
        for scenario in (
            "outro_documento", "documento_existente", "outro_cliente", "outra_empresa",
            "sem_empresa", "assinada", "assinatura_pendente", "boleto_inter",
            "boleto_anexado", "emissao_incerta", "processando", "agendado", "outra_fatura",
            "cancelada", "paga",
        ):
            cliente = app_module.Cliente(id=4, cnpj="04.517.241/0023-79", empresa_id=7)
            item = app_module.FaturamentoEnvio(
                id=1, medicao_id=10, cliente_id=4, empresa_id=7,
                cliente_cnpj="04517241002379", status="pendente",
            )
            medicao = app_module.Medicao(id=10, cliente_id=4, empresa_id=7, cliente_cnpj="")
            vinculados = [item]
            if scenario == "outro_documento": cliente.cnpj = "11111111111"
            if scenario == "documento_existente": medicao.cliente_cnpj = "11111111111"
            if scenario == "outro_cliente": medicao.cliente_id = 5
            if scenario == "outra_empresa": medicao.empresa_id = 8
            if scenario == "sem_empresa": medicao.empresa_id = item.empresa_id = cliente.empresa_id = None
            if scenario == "assinada": medicao.assinatura_status = "assinado"
            if scenario == "assinatura_pendente": medicao.assinatura_status = "pendente"
            if scenario == "boleto_inter": item.inter_codigo, item.inter_status = "codigo", "ATIVO"
            if scenario == "boleto_anexado": item.boleto_caminho = "boleto.pdf"
            if scenario == "emissao_incerta": item.inter_status = "EMISSAO_DESCONHECIDA"
            if scenario == "processando": item.status = "processando"
            if scenario == "agendado": item.inter_retry_at = datetime.now()
            if scenario == "outra_fatura": vinculados.append(app_module.FaturamentoEnvio(id=2))
            if scenario in ("cancelada", "paga"): medicao.status = scenario
            anterior = medicao.cliente_cnpj
            with self.subTest(scenario=scenario), app_module.app.app_context(), \
                 patch.object(app_module.FaturamentoEnvio, "query") as query:
                query.filter_by.return_value.all.return_value = vinculados
                self.assertFalse(app_module._fat_preencher_documento_medicao(item, medicao, cliente))
                self.assertEqual(medicao.cliente_cnpj, anterior)

    def test_new_billing_measurement_requires_client_document(self):
        item = app_module.FaturamentoEnvio(cliente_cnpj="", data_prevista="2026-12-10")
        with app_module.app.test_request_context(json={}), \
             patch.object(app_module.db, "get_or_404", return_value=item):
            response, status = app_module.api_cobranca_faturamento_medicao.__wrapped__(1)
            self.assertEqual(status, 409)
            self.assertIn("CPF/CNPJ", response.get_json()["erro"])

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

    def test_boleto_uses_reviewed_measurement_net_and_requires_invoice_net(self):
        medicao = app_module.Medicao(
            servicos='[{"vtot":120},{"vtot":30}]', desconto=20,
        )
        item = app_module.FaturamentoEnvio(valor=100, desconto=10, nf_caminho="")
        self.assertEqual(app_module._fat_valor_boleto(item, medicao), 130)
        item.nf_caminho = "nota.pdf"
        item.nf_valor = 90
        self.assertEqual(app_module._fat_valor_boleto(item, medicao), 90)
        item.nf_valor = 0
        with self.assertRaisesRegex(ValueError, "líquido da nota fiscal"):
            app_module._fat_valor_boleto(item, medicao)

    def test_inter_emission_uses_measurement_net_when_no_invoice(self):
        item = app_module.FaturamentoEnvio(
            id=1, medicao_id=10, cliente_nome="Cliente", cliente_cnpj="12345678000195",
            cliente_email="teste@example.com", data_prevista="2026-12-10",
            valor=100, desconto=10, status="pendente",
        )
        medicao = app_module.Medicao(
            id=10, numero="123", cliente_cnpj=item.cliente_cnpj,
            dt_vencimento=item.data_prevista, desconto=20,
            servicos='[{"desc":"Serviço revisto","vtot":150}]',
        )
        with (
            app_module.app.test_request_context(json={}),
            patch.object(app_module.db, "get_or_404", return_value=item),
            patch.object(app_module.db.session, "get", return_value=medicao),
            patch.object(app_module.db.session, "commit"),
            patch.object(app_module, "_inter_config_for_empresa", return_value={
                "client_id": "a", "client_secret": "b", "cert_arquivo": "c", "conta": "d",
            }),
            patch.object(app_module, "_faturamento_inter_pagador", return_value={}),
            patch.object(app_module, "_inter_request", return_value={"codigoSolicitacao": "codigo-1"}) as inter,
        ):
            app_module.request.environ["faturamento_inter_background_worker"] = True
            response, status = app_module.api_cobranca_faturamento_enviar.__wrapped__(1)
        self.assertEqual(status, 202, response.get_json())
        self.assertEqual(inter.call_args.args[2]["valorNominal"], 130)

    def test_changing_billing_values_updates_measurement_without_losing_services(self):
        item = app_module.FaturamentoEnvio(
            id=1, medicao_id=10, valor=100, desconto=10, nf_valor=80,
            nf_caminho="nota.pdf", status="pendente",
        )
        medicao = app_module.Medicao(
            id=10, numero="123", valor_bruto=100, desconto=10,
            servicos='[{"desc":"Serviço revisado","vtot":60},{"desc":"Outro","vtot":40}]',
        )
        with (
            app_module.app.test_request_context(json={"valor": 80, "desconto": 5, "nf_valor": 70}),
            patch.object(app_module.db, "get_or_404", return_value=item),
            patch.object(app_module.db.session, "get", return_value=medicao),
            patch.object(app_module.db.session, "commit"),
            patch.object(app_module, "_build_pdf", return_value=app_module.app.response_class(b"%PDF-")) as pdf,
        ):
            response = app_module.api_cobranca_faturamento_editar.__wrapped__(1)
            self.assertTrue(response.get_json()["ok"])
            app_module._fat_pdf_medicao(medicao, item)
        self.assertEqual(item.medicao_id, 10)
        self.assertEqual(_services := json.loads(medicao.servicos), [
            {"desc": "Serviço revisado", "vtot": 60},
            {"desc": "Outro", "vtot": 40},
            {"desc": "Ajuste de valor do faturamento", "unid": "un", "qtd": 1, "vun": -20, "vtot": -20},
        ])
        self.assertEqual(app_module._fat_total_medicao(medicao), 75)
        self.assertEqual(pdf.call_args.args[0]["nf_valor_pagamento"], 70)
        self.assertEqual(pdf.call_args.args[0]["svcs"], _services)

    def test_signed_measurement_and_registered_charge_block_value_changes(self):
        item = app_module.FaturamentoEnvio(id=1, medicao_id=10, valor=100, desconto=0, nf_valor=80)
        medicao = app_module.Medicao(id=10, assinatura_status="assinado", servicos='[{"vtot":100}]')
        with (
            app_module.app.test_request_context(json={"valor": 120}),
            patch.object(app_module.db, "get_or_404", return_value=item),
            patch.object(app_module.db.session, "get", return_value=medicao),
        ):
            response, status = app_module.api_cobranca_faturamento_editar.__wrapped__(1)
        self.assertEqual(status, 409)
        self.assertIn("assinatura", response.get_json()["erro"])
        self.assertEqual(item.valor, 100)
        self.assertEqual(json.loads(medicao.servicos), [{"vtot": 100}])

    def test_measurement_pdf_shows_separate_invoice_net(self):
        from pypdf import PdfReader

        medicao = app_module.Medicao(
            numero="123", tipo="Fatura de Serviços", cliente_nome="Cliente",
            cliente_cnpj="", cliente_end="", cliente_resp="", empresa_nome="Empresa",
            mes_ref="2026-12", dt_emissao="2026-12-01", dt_vencimento="2026-12-10",
            servicos='[{"desc":"Serviço","unid":"un","qtd":1,"vun":80,"vtot":80}]',
            desconto=5, observacoes="", criado_por="",
        )
        item = app_module.FaturamentoEnvio(nf_caminho="nota.pdf", nf_valor=70)
        with app_module.app.test_request_context(), patch.object(app_module, "_fat_boleto_dados", return_value=None):
            pdf = b"".join(app_module._fat_pdf_medicao(medicao, item).response)
        text = "\n".join(page.extract_text() for page in PdfReader(BytesIO(pdf)).pages)
        self.assertIn("Valor bruto dos serviços (medição):", text)
        self.assertIn("80,00", text)
        self.assertIn("Valor da medição após desconto:", text)
        self.assertIn("75,00", text)
        self.assertIn("70,00", text)
        self.assertIn("nota fiscal para pagamento", text)
        self.assertNotIn("VALOR TOTAL A RECEBER:", text)
        self.assertEqual(app_module._fat_valor_boleto(item, medicao), 70)

    def test_measurement_pdf_warns_when_invoice_net_is_missing(self):
        from pypdf import PdfReader

        medicao = app_module.Medicao(
            numero="123", tipo="Medição", cliente_nome="Cliente", mes_ref="2026-12",
            servicos='[{"desc":"Serviço","vtot":100}]', desconto=0,
        )
        item = app_module.FaturamentoEnvio(nf_caminho="nota.pdf", nf_valor=0)
        with app_module.app.test_request_context(), patch.object(app_module, "_fat_boleto_dados", return_value=None):
            pdf = b"".join(app_module._fat_pdf_medicao(medicao, item).response)
        text = "\n".join(page.extract_text() for page in PdfReader(BytesIO(pdf)).pages)
        self.assertIn("Valor líquido da nota fiscal não informado", text)
        self.assertNotIn("VALOR TOTAL A RECEBER:", text)

    def test_measurement_pdf_route_uses_linked_invoice_and_rejects_ambiguous_links(self):
        from pypdf import PdfReader

        with app_module.app.app_context():
            medicao = app_module.Medicao(
                numero="TESTE-PDF", tipo="Medição", cliente_nome="Cliente", mes_ref="2026-12",
                servicos='[{"desc":"Serviço","vtot":100}]', desconto=10,
            )
            app_module.db.session.add(medicao)
            app_module.db.session.flush()
            item = app_module.FaturamentoEnvio(medicao_id=medicao.id, nf_caminho="nota.pdf", nf_valor=85)
            app_module.db.session.add(item)
            app_module.db.session.commit()
            medicao_id, item_id = medicao.id, item.id
        segundo_id = None
        try:
            with app_module.app.test_request_context():
                pdf = b"".join(app_module.api_pdf.__wrapped__(medicao_id).response)
                text = "\n".join(page.extract_text() for page in PdfReader(BytesIO(pdf)).pages)
                self.assertIn("Valor bruto dos serviços (medição):", text)
                self.assertIn("100,00", text)
                self.assertIn("nota fiscal para pagamento", text)
                self.assertIn("85,00", text)
            preview = {
                "medicao_id": medicao_id, "numero": "TESTE-PDF", "tipo": "Medição",
                "cliente_nome": "Cliente", "cliente_cnpj": "", "empresa_id": None,
                "servicos": [{"desc": "Serviço", "vtot": 100}], "mes_ref": "2026-12",
            }
            with app_module.app.test_request_context(json=preview):
                pdf = b"".join(app_module.api_pdf_preview.__wrapped__().response)
                text = "\n".join(page.extract_text() for page in PdfReader(BytesIO(pdf)).pages)
                self.assertIn("90,00", text)
                self.assertIn("85,00", text)
                self.assertIn("nota fiscal para pagamento", text)
            with app_module.app.test_request_context(json={**preview, "cliente_cnpj": "11111111111"}):
                resposta, status = app_module.api_pdf_preview.__wrapped__()
                self.assertEqual(status, 409)
                self.assertIn("CPF/CNPJ", resposta.get_json()["erro"])
            pdf_enviado = []

            def capturar_email(destino, assunto, corpo, anexos):
                with open(anexos[0]["path"], "rb") as arquivo:
                    pdf_enviado.append(arquivo.read())
                self.assertIn("Valor líquido da nota fiscal para pagamento: R$ 85,00", corpo)

            with app_module.app.test_request_context(json={"email": "teste@example.com"}), \
                 patch.object(app_module, "smtp_send_text", side_effect=capturar_email) as smtp, \
                 patch.object(app_module, "audit_event"):
                resposta = app_module.api_medicao_enviar_email.__wrapped__(medicao_id)
                self.assertTrue(resposta.get_json()["ok"], resposta.get_json())
                smtp.assert_called_once()
            text = "\n".join(page.extract_text() for page in PdfReader(BytesIO(pdf_enviado[0])).pages)
            self.assertIn("nota fiscal para pagamento", text)
            self.assertIn("85,00", text)
            with app_module.app.test_request_context():
                segundo = app_module.FaturamentoEnvio(medicao_id=medicao_id, nf_caminho="outra.pdf", nf_valor=90)
                app_module.db.session.add(segundo)
                app_module.db.session.commit()
                segundo_id = segundo.id
                resposta, status = app_module.api_pdf.__wrapped__(medicao_id)
                self.assertEqual(status, 409)
                self.assertIn("mais de um faturamento", resposta.get_json()["erro"])
        finally:
            with app_module.app.app_context():
                for model, ident in ((app_module.FaturamentoEnvio, segundo_id),
                                     (app_module.FaturamentoEnvio, item_id), (app_module.Medicao, medicao_id)):
                    obj = app_module.db.session.get(model, ident) if ident else None
                    if obj:
                        app_module.db.session.delete(obj)
                app_module.db.session.commit()

    def test_measurement_identity_mismatch_explains_fields_and_blocks_delivery(self):
        for doc, empresa, esperado in (
            ("11111111111", 7, "CPF/CNPJ do cliente"),
            ("12345678000195", 8, "empresa prestadora"),
            ("11111111111", 8, "CPF/CNPJ do cliente e empresa prestadora"),
        ):
            item = app_module.FaturamentoEnvio(
                id=1, medicao_id=10, empresa_id=7, cliente_nome="Cliente",
                cliente_cnpj="12345678000195", cliente_email="teste@example.com",
                competencia="2026-12", data_prevista="2026-12-10",
                valor=100, desconto=0, status="pendente",
            )
            medicao = app_module.Medicao(
                id=10, numero="123", cliente_cnpj=doc, empresa_id=empresa,
                servicos='[{"desc":"Serviço","vtot":100}]', desconto=0,
            )
            with self.subTest(esperado=esperado), app_module.app.test_request_context(json={}), \
                 patch.object(app_module.db, "get_or_404", return_value=item), \
                 patch.object(app_module.db.session, "get", return_value=None), \
                 patch.object(app_module.db.session, "commit"), \
                 patch.object(app_module, "_faturamento_obter_medicao", return_value=medicao), \
                 patch.object(app_module, "_inter_request") as inter, \
                 patch.object(app_module, "smtp_send_text") as smtp:
                resposta, status = app_module.api_cobranca_faturamento_enviar.__wrapped__(1)
                self.assertEqual(status, 400)
                self.assertTrue(resposta.get_json()["divergencias_cadastrais"])
                self.assertIn(esperado, resposta.get_json()["erro"])
                self.assertIn("não se refere aos valores", resposta.get_json()["erro"])
                if doc != "12345678000195":
                    self.assertIn(f"CPF/CNPJ na medição: {doc}; no faturamento: 12345678000195", resposta.get_json()["erro"])
                if empresa != 7:
                    self.assertIn(f"Empresa na medição: Empresa (ID {empresa}); no faturamento: Empresa (ID 7)", resposta.get_json()["erro"])
                inter.assert_not_called()
                smtp.assert_not_called()

    def test_extracts_nfse_access_key_and_net_value_from_pdf_text(self):
        chave = "1234567890" * 5
        page = SimpleNamespace(extract_text=lambda **kwargs: (
            f"CHAVE DE ACESSO DA NFS-e\n{chave}\n"
            "VALOR TOTAL DA NFS-e\nR$ 5.834,46\n"
            "VALOR LÍQUIDO DA NFS-e\nR$ 5.075,98\n"
            "VALOR LÍQUIDO DA NFS-e + IBS/CBS\nR$ 0,00"
        ))
        with patch("pypdf.PdfReader", return_value=SimpleNamespace(pages=[page])):
            metadata = app_module._extrair_nf_metadata("nota.pdf")
        self.assertEqual(metadata["nf_chave"], chave)
        self.assertEqual(metadata["nf_valor"], 5075.98)

    def test_does_not_treat_invoice_gross_amount_as_net(self):
        page = SimpleNamespace(extract_text=lambda **kwargs: "VALOR TOTAL DA NOTA R$ 5.834,46")
        with patch("pypdf.PdfReader", return_value=SimpleNamespace(pages=[page])):
            metadata = app_module._extrair_nf_metadata("nota.pdf")
        self.assertNotIn("nf_valor", metadata)

    def test_extracts_nfse_xml_id_and_net_value(self):
        chave = "1234567890" * 5
        with tempfile.TemporaryDirectory() as root:
            path = os.path.join(root, "nota.xml")
            with open(path, "w", encoding="utf-8") as file:
                file.write(f'<NFSe><infNFSe Id="NFS{chave}"><vLiq>5075.98</vLiq></infNFSe></NFSe>')
            metadata = app_module._extrair_nf_metadata(path)
        self.assertEqual(metadata["nf_chave"], chave)
        self.assertEqual(metadata["nf_valor"], 5075.98)

    def test_extracts_national_nfse_key_and_number_from_danfse_layout(self):
        chave = "35499042239416796000101000000000002727017000E2H01"
        texto = (
            "NÚMERO DO DOCUMENTO 12\n"
            "CHAVE DE ACESSO DA NFS-e\n"
            f"{chave}\n"
            "NÚMERO DA NFS-e\n"
            "27\n"
            "SÉRIE DA NFS-e\n"
            "6/2027\n"
            "VALOR LÍQUIDO DA NFS-e\n"
            "R$ 5.786,66\n"
        )
        page = SimpleNamespace(extract_text=lambda **kwargs: texto)
        with patch("pypdf.PdfReader", return_value=SimpleNamespace(pages=[page])):
            metadata = app_module._extrair_nf_metadata("nota.pdf")
        self.assertEqual(metadata["nf_chave"], chave)
        self.assertEqual(metadata["nf_numero"], "27")
        self.assertEqual(metadata["nf_serie"], "6")
        self.assertEqual(metadata["nf_valor"], 5786.66)

    def test_extracts_nfse_number_when_labels_share_a_row(self):
        chave = "35499042239416796000101000000000002727017000E2H01"
        texto = (
            f"CHAVE DE ACESSO DA NFS-e {chave}\n"
            "NÚMERO DA NFS-e        SÉRIE DA NFS-e\n"
            "27                    6/2027\n"
        )
        page = SimpleNamespace(extract_text=lambda **kwargs: texto)
        with patch("pypdf.PdfReader", return_value=SimpleNamespace(pages=[page])):
            metadata = app_module._extrair_nf_metadata("nota.pdf")
        self.assertEqual(metadata["nf_numero"], "27")
        self.assertEqual(metadata["nf_serie"], "6")

    def test_nfse_key_normalization_preserves_letters(self):
        chave = "35499042239416796000101000000000002727017000E2H01"
        self.assertEqual(app_module._nf_chave_normalizar(f" {chave[:20]}-{chave[20:]} "), chave)
        self.assertEqual(app_module._nf_numero_da_chave(chave), "27")

    def test_nfse_number_comes_from_key_when_pdf_has_another_number(self):
        chave = "35499042239416796000101000000000002727017000E2H01"
        page = SimpleNamespace(extract_text=lambda **kwargs: (
            f"NÚMERO DO DOCUMENTO 12\nCHAVE DE ACESSO DA NFS-e\n{chave}"
        ))
        with patch("pypdf.PdfReader", return_value=SimpleNamespace(pages=[page])):
            metadata = app_module._extrair_nf_metadata("nota.pdf")
        self.assertEqual(metadata["nf_numero"], "27")

    def test_extracts_nfse_key_from_filename_when_pdf_text_is_reordered(self):
        chave = "35499042239416796000101000000000002727017000E2H01"
        page = SimpleNamespace(extract_text=lambda **kwargs: "NFS-e sem texto legível")
        with patch("pypdf.PdfReader", return_value=SimpleNamespace(pages=[page])):
            metadata = app_module._extrair_nf_metadata(f"{chave}.pdf")
        self.assertEqual(metadata["nf_chave"], chave)

    def test_extracts_net_value_from_multicolumn_nfse_pdf(self):
        from reportlab.pdfgen import canvas

        with tempfile.TemporaryDirectory() as root:
            path = os.path.join(root, "nota.pdf")
            pdf = canvas.Canvas(path, pagesize=(800, 300))
            pdf.setFont("Helvetica", 8)
            for x, label, value in (
                (20, "Total das Retencoes", "R$ 758,48"),
                (200, "VALOR LIQUIDO DA NFS-e", "R$ 5.075,98"),
                (400, "Total do IBS/CBS", "R$ 0,00"),
                (550, "VALOR LIQUIDO DA NFS-e + IBS/CBS", "R$ 0,00"),
            ):
                pdf.drawString(x, 200, label)
                pdf.drawString(x, 185, value)
            pdf.save()
            metadata = app_module._extrair_nf_metadata(path)
        self.assertEqual(metadata.get("nf_valor"), 5075.98)

    def test_does_not_confuse_combined_tax_total_for_net_invoice(self):
        texto = "VALOR LÍQUIDO DA NFS-e + IBS/CBS\nR$ 0,00"
        self.assertIsNone(app_module._nf_valor_liquido_pdf(texto, texto))

    def test_existing_invoice_recovers_net_value_without_overwriting_review(self):
        with tempfile.TemporaryDirectory() as root:
            path = os.path.join(root, "nota.pdf")
            with open(path, "wb") as file:
                file.write(b"%PDF-nota")
            item = app_module.FaturamentoEnvio(
                status="pendente", nf_caminho="nota.pdf", nf_valor=0,
            )
            with (
                patch.object(app_module, "UPLOAD_ROOT", root),
                patch.object(app_module, "_extrair_nf_metadata", return_value={"nf_valor": 5075.98}) as extract,
            ):
                self.assertTrue(app_module._faturamento_recuperar_valor_nf(item))
                self.assertEqual(item.nf_valor, 5075.98)
                item.nf_valor = 4500
                self.assertFalse(app_module._faturamento_recuperar_valor_nf(item))
                self.assertEqual(item.nf_valor, 4500)
                item.nf_valor = 0
                item.inter_codigo = "codigo-1"
                item.inter_status = "BOLETO_GERADO"
                self.assertFalse(app_module._faturamento_recuperar_valor_nf(item))
                self.assertEqual(extract.call_count, 1)

    def test_billing_details_return_recovered_net_invoice_value(self):
        with tempfile.TemporaryDirectory() as root:
            path = os.path.join(root, "nota.pdf")
            with open(path, "wb") as file:
                file.write(b"%PDF-nota")
            item = app_module.FaturamentoEnvio(
                id=1, status="pendente", nf_caminho="nota.pdf", nf_valor=0,
            )
            with (
                app_module.app.test_request_context(),
                patch.object(app_module, "UPLOAD_ROOT", root),
                patch.object(app_module, "_extrair_nf_metadata", return_value={"nf_valor": 5075.98}),
                patch.object(app_module.db, "get_or_404", return_value=item),
                patch.object(app_module.db.session, "commit") as commit,
            ):
                response = app_module.api_cobranca_faturamento_detalhe.__wrapped__(1)
            self.assertEqual(response.get_json()["item"]["nf_valor"], 5075.98)
            commit.assert_called_once()

    def test_inter_boleto_line_in_pdf_is_extracted(self):
        linha = "07790.00116 12135.669799 09464.063149 2 16640000050759"
        page = SimpleNamespace(extract_text=lambda: f"Inter 077-9 {linha}\nValor do Documento")
        with patch("pypdf.PdfReader", return_value=SimpleNamespace(pages=[page])):
            dados = app_module._boleto_dados_pdf("boleto.pdf")
        self.assertEqual(dados["linha"], linha)
        self.assertEqual(len(dados["barras"]), 44)
        self.assertEqual(dados["pix"], "")

    def test_boleto_line_and_barcode_are_different_formats_of_same_number(self):
        linha = "00191.23454 67890.123457 67890.123457 1 99990000012345"
        barras = "00191999900000123451234567890123456789012345"
        page = SimpleNamespace(extract_text=lambda: linha)
        with patch("pypdf.PdfReader", return_value=SimpleNamespace(pages=[page])):
            dados = app_module._boleto_dados_pdf("boleto.pdf")
        self.assertEqual(dados["linha"], linha)
        self.assertEqual(dados["barras"], barras)

    def test_payment_page_explains_line_and_barcode_formats(self):
        item = app_module.FaturamentoEnvio(
            id=1, cliente_nome="Cliente", competencia="2026-12", data_prevista="2026-12-10",
            valor=100, desconto=0, boleto_caminho="boleto.pdf",
        )
        with (
            app_module.app.test_request_context(),
            patch.object(app_module, "_fat_docs_item", return_value=item),
            patch.object(app_module, "_fat_boleto_dados", return_value={
                "linha": "linha", "barras": "barras", "pix": "",
            }),
        ):
            html = app_module.faturamento_documentos_publico("token")
        self.assertIn("Linha digitável (47 dígitos", html)
        self.assertIn("Código de barras numérico (44 dígitos)", html)
        self.assertIn("representam o mesmo boleto em formatos distintos", html)

    def test_delivery_requires_net_invoice_value(self):
        with tempfile.TemporaryDirectory() as root:
            with open(os.path.join(root, "nota.pdf"), "wb") as file:
                file.write(b"%PDF-nota")
            item = app_module.FaturamentoEnvio(
                id=1, valor=100, desconto=0, status="pendente",
                data_prevista="2026-12-10", nf_caminho="nota.pdf", nf_valor=0,
            )
            with (
                app_module.app.test_request_context(json={}),
                patch.object(app_module, "UPLOAD_ROOT", root),
                patch.object(app_module.db, "get_or_404", return_value=item),
                patch.object(app_module, "_extrair_nf_metadata", return_value={}),
            ):
                response, status = app_module.api_cobranca_faturamento_enviar.__wrapped__(1)
        self.assertEqual(status, 400)
        self.assertIn("valor líquido da nota fiscal", response.get_json()["erro"])
        self.assertEqual(item.status, "pendente")

    def test_registered_inter_boleto_prevents_changing_invoice_value(self):
        item = app_module.FaturamentoEnvio(
            id=1, valor=100, desconto=0, nf_valor=90, inter_codigo="codigo-1",
            inter_status="BOLETO_GERADO",
        )
        with (
            app_module.app.test_request_context(json={"nf_valor": 80}),
            patch.object(app_module.db, "get_or_404", return_value=item),
        ):
            response, status = app_module.api_cobranca_faturamento_editar.__wrapped__(1)
        self.assertEqual(status, 409)
        self.assertEqual(item.nf_valor, 90)

    def test_cancelling_sent_billing_cancels_inter_and_returns_it_to_pending(self):
        from datetime import datetime

        sent_at = datetime(2026, 12, 5, 12, 0)
        item = app_module.FaturamentoEnvio(
            id=1, status="enviado", data_envio=sent_at, medicao_id=10,
            nf_caminho="nota.pdf", boleto_caminho="faturamento/1/boleto_inter_1_123.pdf",
            inter_codigo="codigo-1", inter_status="BOLETO_GERADO",
        )
        medicao = app_module.Medicao(id=10, empresa_id=7)
        with (
            app_module.app.test_request_context(json={}),
            patch.object(app_module.db, "get_or_404", return_value=item),
            patch.object(app_module.db.session, "get", return_value=medicao),
            patch.object(app_module.db.session, "commit"),
            patch.object(app_module, "_inter_request", return_value={}) as inter,
            patch.object(app_module, "audit_event") as audit,
        ):
            response = app_module.api_cobranca_faturamento_cancelar.__wrapped__(1)

        inter.assert_called_once_with(
            "POST", "/cobranca/v3/cobrancas/codigo-1/cancelar",
            {"motivoCancelamento": "Cancelamento do faturamento enviado"}, empresa_id=7,
        )
        self.assertTrue(response.get_json()["retornado_pendente"])
        self.assertEqual(item.status, "pendente")
        self.assertIsNone(item.data_envio)
        self.assertEqual((item.medicao_id, item.nf_caminho, item.boleto_caminho),
                         (10, "nota.pdf", ""))
        self.assertEqual((item.inter_codigo, item.inter_status), ("codigo-1", "CANCELADO"))
        self.assertEqual(audit.call_args.args[-1]["data_envio_anterior"], sent_at.isoformat())

    def test_failed_inter_cancellation_keeps_billing_sent(self):
        item = app_module.FaturamentoEnvio(
            id=1, status="enviado", boleto_caminho="faturamento/1/boleto_inter_1_123.pdf",
            inter_codigo="codigo-1", inter_status="BOLETO_GERADO",
        )
        with (
            app_module.app.test_request_context(json={}),
            patch.object(app_module.db, "get_or_404", return_value=item),
            patch.object(app_module.db.session, "commit"),
            patch.object(app_module, "_inter_request", side_effect=RuntimeError("falha no banco")),
            patch.object(app_module, "audit_event") as audit,
        ):
            response, status = app_module.api_cobranca_faturamento_cancelar.__wrapped__(1)
        self.assertEqual(status, 502)
        self.assertIn("permanece enviado", response.get_json()["erro"])
        self.assertEqual(item.status, "enviado")
        self.assertEqual(item.inter_status, "BOLETO_GERADO")
        self.assertTrue(item.boleto_caminho)
        audit.assert_not_called()

    def test_cancelling_sent_billing_without_inter_keeps_manual_boleto(self):
        item = app_module.FaturamentoEnvio(id=1, status="enviado", boleto_caminho="boleto.pdf")
        with (
            app_module.app.test_request_context(json={}),
            patch.object(app_module.db, "get_or_404", return_value=item),
            patch.object(app_module.db.session, "commit"),
            patch.object(app_module, "_inter_request") as inter,
            patch.object(app_module, "audit_event"),
        ):
            response = app_module.api_cobranca_faturamento_cancelar.__wrapped__(1)
        self.assertTrue(response.get_json()["retornado_pendente"])
        self.assertEqual(item.status, "pendente")
        self.assertEqual(item.boleto_caminho, "boleto.pdf")
        inter.assert_not_called()

    def test_sent_billing_rejects_changes_and_attachment_uploads(self):
        item = app_module.FaturamentoEnvio(id=1, status="enviado", valor=100, desconto=0)
        client = app_module.app.test_client()
        with client.session_transaction() as sess:
            sess["uid"] = 1
            sess["perfil"] = "dono"
        with (
            patch.object(app_module.db.session, "get", return_value=item),
            patch.object(app_module, "_fat_config_valor", return_value=""),
        ):
            for method, path in (
                ("PUT", "/api/cobranca/faturamento/1"),
                ("POST", "/api/cobranca/faturamento/1/nf"),
                ("POST", "/api/cobranca/faturamento/1/boleto"),
                ("POST", "/api/cobranca/faturamento/1/medicao"),
                ("POST", "/api/cobranca/faturamento/1/enviar"),
                ("POST", "/api/cobranca/faturamento/1/excluir"),
            ):
                with self.subTest(path=path):
                    response = client.open(path, method=method, json={"valor": 999, "reenviar": True})
                    self.assertEqual(response.status_code, 409)
                    self.assertIn("Cancele", response.get_json()["erro"])
        self.assertEqual(item.valor, 100)

    def test_cancelling_sent_invoice_revokes_previous_document_link(self):
        item = app_module.FaturamentoEnvio(id=1, status="enviado", documentos_versao="")
        with (
            app_module.app.test_request_context(json={}),
            patch.object(app_module, "_fat_config_valor", return_value=""),
            patch.object(app_module.db.session, "get", return_value=item),
            patch.object(app_module.db, "get_or_404", return_value=item),
            patch.object(app_module.db.session, "commit"),
            patch.object(app_module, "audit_event"),
        ):
            old_token = app_module._fat_docs_serializer().dumps({"id": 1, "versao": ""})
            legacy_token = app_module._fat_docs_serializer().dumps(1)
            self.assertIs(app_module._fat_docs_item(old_token), item)
            self.assertIs(app_module._fat_docs_item(legacy_token), item)
            app_module.api_cobranca_faturamento_cancelar.__wrapped__(1)
            self.assertIsNone(app_module._fat_docs_item(old_token))
            self.assertIsNone(app_module._fat_docs_item(legacy_token))
            new_token = app_module._fat_docs_serializer().dumps({"id": 1, "versao": item.documentos_versao})
            self.assertIs(app_module._fat_docs_item(new_token), item)

    def test_sent_measurement_cannot_be_edited_or_deleted(self):
        medicao = app_module.Medicao(id=10)
        for method in ("PUT", "DELETE"):
            with (
                self.subTest(method=method),
                app_module.app.test_request_context(method=method, json={}),
                patch.object(app_module.db, "get_or_404", return_value=medicao),
                patch.object(app_module.FaturamentoEnvio, "query") as query,
                patch.object(app_module.db.session, "commit") as commit,
            ):
                query.filter_by.return_value.first.return_value = app_module.FaturamentoEnvio(status="enviado")
                response, status = app_module.api_medicao_detalhe.__wrapped__(10)
                self.assertEqual(status, 409)
                self.assertIn("Cancele", response.get_json()["erro"])
                commit.assert_not_called()

    def test_measurement_identity_changes_are_blocked_after_signature_or_charge(self):
        for signature, billing in (
            ("pendente", None),
            ("assinado", None),
            (None, app_module.FaturamentoEnvio(inter_codigo="codigo", inter_status="ATIVO")),
            (None, app_module.FaturamentoEnvio(boleto_caminho="boleto.pdf")),
            (None, app_module.FaturamentoEnvio(inter_status="EMISSAO_DESCONHECIDA")),
            (None, app_module.FaturamentoEnvio(status="processando")),
        ):
            medicao = app_module.Medicao(
                id=10, cliente_cnpj="12.345.678/0001-95", empresa_id=7,
                assinatura_status=signature,
            )
            with (
                self.subTest(signature=signature, billing=billing),
                app_module.app.test_request_context(method="PUT", json={"cliente_cnpj": "11111111111"}),
                patch.object(app_module.db, "get_or_404", return_value=medicao),
                patch.object(app_module.FaturamentoEnvio, "query") as query,
                patch.object(app_module.db.session, "commit") as commit,
            ):
                query.filter_by.return_value.first.return_value = None
                query.filter_by.return_value.all.return_value = [billing] if billing else []
                response, status = app_module.api_medicao_detalhe.__wrapped__(10)
                self.assertEqual(status, 409)
                self.assertTrue(response.get_json()["erro"])
                self.assertEqual(medicao.cliente_cnpj, "12.345.678/0001-95")
                commit.assert_not_called()

    def test_measurement_identity_can_be_corrected_without_changing_status(self):
        medicao = app_module.Medicao(
            id=10, cliente_cnpj="11111111111", empresa_id=None, status="emitida",
        )
        with (
            app_module.app.test_request_context(method="PUT", json={
                "cliente_cnpj": "04.517.241/0023-79", "empresa_id": 7,
            }),
            patch.object(app_module.db, "get_or_404", return_value=medicao),
            patch.object(app_module.FaturamentoEnvio, "query") as query,
            patch.object(app_module.db.session, "commit"),
            patch.object(app_module, "audit_event"),
        ):
            query.filter_by.return_value.first.return_value = None
            query.filter_by.return_value.all.return_value = []
            response = app_module.api_medicao_detalhe.__wrapped__(10)
            self.assertTrue(response.get_json()["ok"])
            self.assertEqual(medicao.cliente_cnpj, "04.517.241/0023-79")
            self.assertEqual(medicao.empresa_id, 7)
            self.assertEqual(medicao.status, "emitida")

    def test_measurement_document_update_rejects_stale_client_or_document(self):
        medicao = app_module.Medicao(id=10, cliente_id=4, cliente_cnpj="11111111111")
        for expected_id, previous in ((5, "11111111111"), (4, "")):
            with (
                self.subTest(expected_id=expected_id, previous=previous),
                app_module.app.test_request_context(method="PUT", json={
                    "cliente_id_esperado": expected_id, "cliente_cnpj_anterior": previous,
                    "cliente_cnpj": "04517241002379",
                }),
                patch.object(app_module.db, "get_or_404", return_value=medicao),
                patch.object(app_module.FaturamentoEnvio, "query") as query,
                patch.object(app_module.db.session, "commit") as commit,
            ):
                query.filter_by.return_value.first.return_value = None
                response, status = app_module.api_medicao_detalhe.__wrapped__(10)
                self.assertEqual(status, 409)
                self.assertIn("foram alterados", response.get_json()["erro"])
                self.assertEqual(medicao.cliente_cnpj, "11111111111")
                commit.assert_not_called()

    def test_removing_pending_billing_with_active_inter_boleto_is_blocked(self):
        item = app_module.FaturamentoEnvio(
            id=1, status="pendente", inter_codigo="codigo-1", inter_status="BOLETO_GERADO",
        )
        with (
            app_module.app.test_request_context(json={}),
            patch.object(app_module.db, "get_or_404", return_value=item),
        ):
            response, status = app_module.api_cobranca_faturamento_excluir.__wrapped__(1)
        self.assertEqual(status, 409)
        self.assertEqual(item.status, "pendente")

    def test_bulk_restore_requires_owner_and_confirmation(self):
        for owner, payload, expected in ((False, {"confirmar": True}, 403), (True, {}, 400)):
            with (
                self.subTest(owner=owner),
                app_module.app.test_request_context(json=payload),
                patch.object(app_module, "is_owner_user", return_value=owner),
                patch.object(app_module.db, "get_or_404") as get_item,
            ):
                response, status = app_module.api_cobranca_faturamento_restaurar.__wrapped__(1)
                self.assertEqual(status, expected)
                self.assertTrue(response.get_json()["erro"])
                get_item.assert_not_called()

    def test_bulk_restore_preview_counts_sent_excluded_and_active_inter(self):
        itens = [
            app_module.FaturamentoEnvio(id=1, status="enviado", inter_codigo="ativo", inter_status="BOLETO_GERADO"),
            app_module.FaturamentoEnvio(id=2, status="excluido", inter_codigo="cancelado", inter_status="CANCELADO"),
        ]
        with (
            app_module.app.test_request_context(),
            patch.object(app_module, "is_owner_user", return_value=True),
            patch.object(app_module.FaturamentoEnvio, "query") as query,
        ):
            query.filter.return_value.order_by.return_value.all.return_value = itens
            result = app_module.api_cobranca_faturamento_restauracao.__wrapped__().get_json()
        self.assertEqual(result["ids"], [1, 2])
        self.assertEqual((result["enviados"], result["excluidos"], result["boletos_inter"]), (1, 1, 1))

    def test_bulk_restore_cancelled_invoice_preserves_contract_and_documents(self):
        item = app_module.FaturamentoEnvio(
            id=1, status="excluido", contrato_id=8, medicao_id=10, nf_caminho="nota.pdf",
            boleto_caminho="faturamento/1/boleto_inter_1_123.pdf",
            inter_codigo="codigo-1", inter_status="BOLETO_GERADO",
        )
        with (
            app_module.app.test_request_context(json={"confirmar": True}),
            patch.object(app_module, "is_owner_user", return_value=True),
            patch.object(app_module.db, "get_or_404", return_value=item),
            patch.object(app_module.db.session, "get", return_value=None),
            patch.object(app_module.db.session, "commit"),
            patch.object(app_module, "_inter_request", return_value={}) as inter,
            patch.object(app_module, "audit_event") as audit,
        ):
            response = app_module.api_cobranca_faturamento_restaurar.__wrapped__(1)
        self.assertTrue(response.get_json()["retornado_pendente"])
        self.assertEqual(item.status, "pendente")
        self.assertEqual((item.contrato_id, item.medicao_id, item.nf_caminho), (8, 10, "nota.pdf"))
        self.assertEqual(item.inter_status, "CANCELADO")
        self.assertEqual(item.boleto_caminho, "")
        self.assertEqual(audit.call_args.args[-1]["status_anterior"], "excluido")
        inter.assert_called_once()

    def test_bulk_restore_leaves_excluded_invoice_when_cancellation_fails(self):
        item = app_module.FaturamentoEnvio(
            id=1, status="excluido", inter_codigo="codigo-1", inter_status="BOLETO_GERADO",
        )
        with (
            app_module.app.test_request_context(json={"confirmar": True}),
            patch.object(app_module, "is_owner_user", return_value=True),
            patch.object(app_module.db, "get_or_404", return_value=item),
            patch.object(app_module.db.session, "commit"),
            patch.object(app_module, "_inter_request", side_effect=RuntimeError("falha no banco")),
            patch.object(app_module, "audit_event"),
        ):
            response, status = app_module.api_cobranca_faturamento_restaurar.__wrapped__(1)
        self.assertEqual(status, 502)
        self.assertIn("permanece excluido", response.get_json()["erro"])
        self.assertEqual(item.status, "excluido")

    def test_reset_requires_owner_and_explicit_confirmation(self):
        for owner, payload, expected in ((False, {"confirmacao": "APAGAR"}, 403), (True, {"confirmar": True}, 400)):
            with (
                self.subTest(owner=owner),
                app_module.app.test_request_context(method="POST", json=payload),
                patch.object(app_module, "is_owner_user", return_value=owner),
                patch.object(app_module, "_fat_config_valor", return_value=""),
                patch.object(app_module, "sc_cfg") as save,
            ):
                response, status = app_module.api_cobranca_faturamento_zerar.__wrapped__()
                self.assertEqual(status, expected)
                self.assertTrue(response.get_json()["erro"])
                save.assert_not_called()

    def test_reset_deletes_invoice_after_inter_cancellation(self):
        item = app_module.FaturamentoEnvio(
            id=3, status="enviado", competencia="2026-12", contrato_id=8,
            medicao_id=10, nf_caminho="nota.pdf",
            boleto_caminho="faturamento/3/boleto_inter_3_123.pdf",
            inter_codigo="codigo-1", inter_status="BOLETO_GERADO",
        )
        with (
            app_module.app.test_request_context(method="POST", json={"confirmacao": "APAGAR"}),
            patch.object(app_module, "is_owner_user", return_value=True),
            patch.object(app_module, "_fat_config_valor", return_value="2026-12"),
            patch.object(app_module.db, "get_or_404", return_value=item),
            patch.object(app_module.db.session, "get", return_value=None),
            patch.object(app_module.db.session, "commit"),
            patch.object(app_module.db.session, "delete") as delete,
            patch.object(app_module.db.session, "add") as add,
            patch.object(app_module, "_inter_request", return_value={}) as inter,
        ):
            response = app_module.api_cobranca_faturamento_zerar_item.__wrapped__(3)
        self.assertTrue(response.get_json()["ok"])
        delete.assert_called_once_with(item)
        self.assertEqual((item.contrato_id, item.medicao_id, item.nf_caminho), (8, 10, "nota.pdf"))
        self.assertEqual(item.inter_status, "CANCELADO")
        self.assertEqual(add.call_args.args[0].evento, "faturamento_apagado_reset")
        inter.assert_called_once()

    def test_reset_deletes_with_persistent_warning_when_inter_cancellation_fails(self):
        item = app_module.FaturamentoEnvio(
            id=3, status="enviado", competencia="2026-12", cliente_nome="Cliente",
            inter_codigo="codigo-1", inter_status="BOLETO_GERADO",
        )
        avisos_config = SimpleNamespace(valor="[]")
        with (
            app_module.app.test_request_context(method="POST", json={"confirmacao": "APAGAR"}),
            patch.object(app_module, "is_owner_user", return_value=True),
            patch.object(app_module, "_fat_config_valor", return_value="2026-12"),
            patch.object(app_module.db, "get_or_404", return_value=item),
            patch.object(app_module.db.session, "commit"),
            patch.object(app_module.db.session, "delete") as delete,
            patch.object(app_module.db.session, "add") as add,
            patch.object(app_module.Config, "query") as config_query,
            patch.object(app_module, "_inter_request", side_effect=RuntimeError("falha no banco")),
        ):
            config_query.filter_by.return_value.first.return_value = avisos_config
            response = app_module.api_cobranca_faturamento_zerar_item.__wrapped__(3)
        self.assertTrue(response.get_json()["ok"])
        self.assertIn("cancelamento não confirmado", response.get_json()["aviso"])
        self.assertIn("codigo-1", json.loads(avisos_config.valor)[0])
        self.assertFalse(add.call_args.args[0].ok)
        delete.assert_called_once_with(item)

    def test_reset_cannot_finish_with_remaining_items(self):
        item = app_module.FaturamentoEnvio(id=3, status="processando")
        with (
            app_module.app.test_request_context(method="POST", json={"confirmacao": "APAGAR"}),
            patch.object(app_module, "is_owner_user", return_value=True),
            patch.object(app_module, "_fat_config_valor", return_value="2026-12"),
            patch.object(app_module, "_fat_reset_itens", return_value=[item]),
            patch.object(app_module.db.session, "commit") as commit,
        ):
            response, status = app_module.api_cobranca_faturamento_zerar_concluir.__wrapped__()
        self.assertEqual(status, 409)
        commit.assert_not_called()

    def test_reset_invalidates_old_document_links_even_if_id_is_reused(self):
        with app_module.app.test_request_context():
            with patch.object(app_module, "_fat_config_valor", return_value=""):
                old_token = app_module._fat_docs_serializer().dumps(3)
            with (
                patch.object(app_module, "_fat_config_valor", return_value="nova-versao"),
                patch.object(app_module.db.session, "get") as get_item,
            ):
                self.assertIsNone(app_module._fat_docs_item(old_token))
                get_item.assert_not_called()

    def test_old_competence_is_empty_without_creating_billing(self):
        def config(key):
            return "2026-12" if key == "faturamento_competencia_inicial" else ""
        with (
            app_module.app.test_request_context("/api/cobranca/faturamento?competencia=2026-11"),
            patch.object(app_module, "_fat_config_valor", side_effect=config),
            patch.object(app_module.db.session, "add") as add,
        ):
            response = app_module.api_cobranca_faturamento.__wrapped__()
        self.assertEqual(response.get_json()["itens"], [])
        add.assert_not_called()

    def test_listing_generates_only_contract_items_and_keeps_manual_billing(self):
        clientes = [
            app_module.Cliente(id=1, nome="Com contrato", status="Ativo", email=""),
            app_module.Cliente(id=2, nome="Sem contrato", status="Ativo", email=""),
        ]
        contratos = [
            app_module.Contrato(id=10, cliente_id=1, numero="C1", status="Ativo"),
            app_module.Contrato(id=11, cliente_id=1, numero="C2", status="Ativo"),
        ]
        avulso = app_module.FaturamentoEnvio(
            id=5, cliente_id=2, cliente_nome="Sem contrato", competencia="2026-12",
            data_prevista="2026-12-05", status="pendente",
        )

        def criar(cliente, contrato, competencia):
            return app_module.FaturamentoEnvio(
                cliente_id=cliente.id, contrato_id=contrato.id, cliente_nome=cliente.nome,
                competencia=competencia, data_prevista="2026-12-05", status="pendente",
            )

        with (
            app_module.app.test_request_context("/api/cobranca/faturamento?competencia=2026-12"),
            patch.object(app_module, "_fat_config_valor", return_value=""),
            patch.object(app_module.FaturamentoEnvio, "query") as faturamentos_query,
            patch.object(app_module.Cliente, "query") as clientes_query,
            patch.object(app_module.Contrato, "query") as contratos_query,
            patch.object(app_module, "_faturamento_item_cliente", side_effect=criar),
            patch.object(app_module.db.session, "add") as add,
            patch.object(app_module.db.session, "commit"),
        ):
            faturamentos_query.filter_by.return_value.filter.return_value.all.return_value = [avulso]
            clientes_query.filter_by.return_value.all.return_value = clientes
            contratos_query.filter_by.return_value.all.return_value = contratos
            response = app_module.api_cobranca_faturamento.__wrapped__()

        self.assertEqual([call.args[0].contrato_id for call in add.call_args_list], [10, 11])
        itens = response.get_json()["itens"]
        self.assertEqual(len(itens), 3)
        self.assertTrue(any(item["id"] == 5 for item in itens))

    def test_billing_date_uses_selected_competence(self):
        cliente = SimpleNamespace(dia_faturamento=31)
        self.assertEqual(app_module._faturamento_previsao(cliente, competencia="2026-12"), "2026-12-31")
        self.assertEqual(app_module._faturamento_previsao(cliente, competencia="2027-02"), "2027-02-28")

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

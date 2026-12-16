import unittest
from unittest.mock import patch, MagicMock
import sys
import base64

# Carregamento seguro para testes em ambientes sem dependências compiladas em C
for _mod in [
    "cryptography", "cryptography.fernet", "cryptography.hazmat",
    "cryptography.hazmat.primitives", "cryptography.hazmat.primitives.ciphers",
    "cryptography.hazmat.primitives.ciphers.aead", "cryptography.x509",
    "xmlsec", "pyHanko", "pyhanko", "pyhanko.pdf_utils",
    "pyhanko.pdf_utils.incremental_writer", "pyhanko.sign", "pyhanko.sign.fields",
    "brotli", "brotlicffi", "zstandard", "lxml", "lxml.etree", "pandas", "PIL",
]:
    if _mod not in sys.modules:
        try:
            __import__(_mod)
        except Exception:
            sys.modules[_mod] = MagicMock()

import app as app_module


class WhatsAppWebhookMediaTests(unittest.TestCase):
    def setUp(self):
        self.app = app_module.app
        self.app.config["TESTING"] = True
        self.client = self.app.test_client()
        with self.app.app_context():
            app_module._wa_clear_dedup_cache()

    def test_webhook_receives_image_message(self):
        payload = {
            "event": "messages.upsert",
            "data": {
                "key": {"remoteJid": "5511999998888@s.whatsapp.net", "fromMe": False, "id": "msg-img-1"},
                "messageType": "imageMessage",
                "message": {
                    "imageMessage": {
                        "mimetype": "image/jpeg",
                        "caption": "Segue a foto do comprovante",
                        "base64": base64.b64encode(b"img-data-bytes").decode("ascii"),
                    }
                },
            },
        }
        with (
            patch.object(app_module, "wa_webhook_authorized", return_value=True),
            patch.object(app_module, "ai_wa_enabled", return_value=True),
            patch.object(app_module, "wa_cfg", return_value={"url": "https://api.test", "instancia": "rm", "token": "tok"}),
            patch.object(app_module, "wa_ai_pause_active", return_value=False),
            patch.object(app_module, "ai_wa_reply", return_value="Comprovante de pagamento validado com sucesso!") as mock_reply,
            patch.object(app_module, "wa_send_text") as mock_send,
        ):
            resp = self.client.post("/webhook/whatsapp", json=payload)
            self.assertEqual(resp.status_code, 200)
            data = resp.get_json()
            self.assertEqual(data.get("ok"), True)
            self.assertTrue(mock_reply.called)
            _, kwargs = mock_reply.call_args
            self.assertEqual(kwargs.get("imagem_bytes"), b"img-data-bytes")
            self.assertEqual(kwargs.get("imagem_mime"), "image/jpeg")
            self.assertTrue(mock_send.called)
            self.assertEqual(mock_send.call_args.args[1], "Comprovante de pagamento validado com sucesso!")

    def test_webhook_receives_pdf_document_message(self):
        payload = {
            "event": "messages.upsert",
            "data": {
                "key": {"remoteJid": "5511999998888@s.whatsapp.net", "fromMe": False, "id": "msg-doc-1"},
                "messageType": "documentMessage",
                "message": {
                    "documentMessage": {
                        "mimetype": "application/pdf",
                        "fileName": "contrato.pdf",
                        "caption": "Segue o contrato assinado",
                        "base64": base64.b64encode(b"%PDF-1.4 mock").decode("ascii"),
                    }
                },
            },
        }
        with (
            patch.object(app_module, "wa_webhook_authorized", return_value=True),
            patch.object(app_module, "ai_wa_enabled", return_value=True),
            patch.object(app_module, "wa_cfg", return_value={"url": "https://api.test", "instancia": "rm", "token": "tok"}),
            patch.object(app_module, "wa_ai_pause_active", return_value=False),
            patch.object(app_module, "ai_wa_reply", return_value="Contrato recebido e conferido.") as mock_reply,
            patch.object(app_module, "wa_send_text") as mock_send,
        ):
            resp = self.client.post("/webhook/whatsapp", json=payload)
            self.assertEqual(resp.status_code, 200)
            data = resp.get_json()
            self.assertEqual(data.get("ok"), True)
            self.assertTrue(mock_reply.called)
            _, kwargs = mock_reply.call_args
            self.assertEqual(kwargs.get("pdf_bytes"), b"%PDF-1.4 mock")
            self.assertEqual(kwargs.get("pdf_nome"), "contrato.pdf")
            self.assertTrue(mock_send.called)

    def test_webhook_receives_docx_document_message(self):
        payload = {
            "event": "messages.upsert",
            "data": {
                "key": {"remoteJid": "5511999998888@s.whatsapp.net", "fromMe": False, "id": "msg-doc-2"},
                "messageType": "documentMessage",
                "message": {
                    "documentMessage": {
                        "mimetype": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                        "fileName": "politica_interna.docx",
                        "caption": "Segue o documento word",
                        "base64": base64.b64encode(b"PK\x03\x04fake-docx").decode("ascii"),
                    }
                },
            },
        }
        with (
            patch.object(app_module, "wa_webhook_authorized", return_value=True),
            patch.object(app_module, "ai_wa_enabled", return_value=True),
            patch.object(app_module, "wa_cfg", return_value={"url": "https://api.test", "instancia": "rm", "token": "tok"}),
            patch.object(app_module, "wa_ai_pause_active", return_value=False),
            patch.object(app_module, "ai_wa_reply", return_value="Documento Word analisado.") as mock_reply,
            patch.object(app_module, "wa_send_text") as mock_send,
        ):
            resp = self.client.post("/webhook/whatsapp", json=payload)
            self.assertEqual(resp.status_code, 200)
            data = resp.get_json()
            self.assertEqual(data.get("ok"), True)
            self.assertTrue(mock_reply.called)
            _, kwargs = mock_reply.call_args
            self.assertEqual(kwargs.get("doc_bytes"), b"PK\x03\x04fake-docx")
            self.assertEqual(kwargs.get("doc_nome"), "politica_interna.docx")
            self.assertTrue(mock_send.called)
            self.assertEqual(mock_send.call_args.args[1], "Documento Word analisado.")

    def test_webhook_audio_without_transcription_sends_friendly_notice(self):
        payload = {
            "event": "messages.upsert",
            "data": {
                "key": {"remoteJid": "5511999998888@s.whatsapp.net", "fromMe": False, "id": "msg-aud-1"},
                "messageType": "audioMessage",
                "message": {
                    "audioMessage": {
                        "mimetype": "audio/ogg",
                    }
                },
            },
        }
        with (
            patch.object(app_module, "wa_webhook_authorized", return_value=True),
            patch.object(app_module, "ai_wa_enabled", return_value=True),
            patch.object(app_module, "wa_cfg", return_value={"url": "https://api.test", "instancia": "rm", "token": "tok"}),
            patch.object(app_module, "wa_ai_pause_active", return_value=False),
            patch.object(app_module, "wa_transcribe_audio", return_value=""),
            patch.object(app_module, "wa_send_text") as mock_send,
        ):
            resp = self.client.post("/webhook/whatsapp", json=payload)
            self.assertEqual(resp.status_code, 200)
            self.assertTrue(mock_send.called)
            msg_enviada = mock_send.call_args.args[1]
            self.assertIn("texto, fotos ou documentos PDF", msg_enviada)

    def test_webhook_deduplication_ignores_retry_with_same_message_id(self):
        app_module._wa_clear_dedup_cache()
        payload = {
            "event": "messages.upsert",
            "data": {
                "key": {"remoteJid": "5511999997777@s.whatsapp.net", "fromMe": False, "id": "msg-retry-test-999"},
                "messageType": "conversation",
                "message": {
                    "conversation": "Olá, preciso de orçamento de limpeza."
                },
            },
        }
        with (
            patch.object(app_module, "wa_webhook_authorized", return_value=True),
            patch.object(app_module, "ai_wa_enabled", return_value=True),
            patch.object(app_module, "wa_cfg", return_value={"url": "https://api.test", "instancia": "rm", "token": "tok"}),
            patch.object(app_module, "wa_ai_pause_active", return_value=False),
            patch.object(app_module, "ai_wa_reply", return_value="Olá! Qual a metragem do local?") as mock_reply,
            patch.object(app_module, "wa_send_text") as mock_send,
        ):
            # 1ª chamada: nova mensagem -> processa
            resp1 = self.client.post("/webhook/whatsapp", json=payload)
            self.assertEqual(resp1.status_code, 200)
            self.assertEqual(mock_reply.call_count, 1)

            # 2ª chamada: retry do webhook com o mesmo message_id -> ignora e retorna 200 sem chamar IA
            resp2 = self.client.post("/webhook/whatsapp", json=payload)
            self.assertEqual(resp2.status_code, 200)
            self.assertEqual(mock_reply.call_count, 1)  # não chamou de novo!

    def test_chat_lock_returns_same_lock_for_same_number(self):
        lock1 = app_module._get_chat_lock("5511999998888")
        lock2 = app_module._get_chat_lock("5511999998888")
        lock3 = app_module._get_chat_lock("5511988887777")
        self.assertIs(lock1, lock2)
        self.assertIsNot(lock1, lock3)


if __name__ == "__main__":
    unittest.main()

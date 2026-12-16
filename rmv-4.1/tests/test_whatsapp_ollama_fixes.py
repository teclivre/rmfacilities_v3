import unittest
from unittest.mock import patch, MagicMock
import sys
import io
import zipfile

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


class WhatsAppOllamaFixesTests(unittest.TestCase):
    def setUp(self):
        self.app = app_module.app
        self.app.config["TESTING"] = True
        self.client = self.app.test_client()
        with self.app.app_context():
            app_module._wa_clear_dedup_cache()

    def test_deduplication_and_webhook_lock(self):
        """Ponto 1: Verifica deduplicação por message_id no webhook e descarte de retries."""
        payload = {
            "event": "messages.upsert",
            "data": {
                "key": {"remoteJid": "5511988887777@s.whatsapp.net", "fromMe": False, "id": "msg-unique-abc-123"},
                "messageType": "conversation",
                "message": {"conversation": "Gostaria de terceirizar limpeza e portaria."},
            },
        }
        with (
            patch.object(app_module, "wa_webhook_authorized", return_value=True),
            patch.object(app_module, "ai_wa_enabled", return_value=True),
            patch.object(app_module, "wa_cfg", return_value={"url": "https://api.test", "instancia": "rm", "token": "tok"}),
            patch.object(app_module, "wa_ai_pause_active", return_value=False),
            patch.object(app_module, "ai_wa_reply", return_value="Olá! Quantos postos de serviço?") as mock_reply,
            patch.object(app_module, "wa_send_text") as mock_send,
        ):
            # 1ª tentativa: mensagem nova -> processa com sucesso e retorna 200
            resp1 = self.client.post("/webhook/whatsapp", json=payload)
            self.assertEqual(resp1.status_code, 200)
            self.assertEqual(mock_reply.call_count, 1)
            self.assertEqual(mock_send.call_count, 1)

            # 2ª tentativa: retry automático do webhook com mesmo id -> ignora e retorna 200 sem chamar IA
            resp2 = self.client.post("/webhook/whatsapp", json=payload)
            self.assertEqual(resp2.status_code, 200)
            self.assertEqual(mock_reply.call_count, 1)
            self.assertEqual(mock_send.call_count, 1)

            # 3ª tentativa: novo retry -> continua ignorando
            resp3 = self.client.post("/webhook/whatsapp", json=payload)
            self.assertEqual(resp3.status_code, 200)
            self.assertEqual(mock_reply.call_count, 1)

    def test_ollama_num_ctx_8192_and_strict_message_alternation(self):
        """Ponto 2: Valida num_ctx 8192, temperature 0.3 e array de messages com até 12 mensagens alternadas."""
        fake_response = {
            "model": "gemma4:e4b",
            "message": {"role": "assistant", "content": "Perfeito, escopo recebido."},
            "done": True,
            "done_reason": "stop",
        }
        with app_module.app.app_context():
            # Simula histórico extenso com 16 mensagens reais no banco
            msgs_hist = []
            for i in range(16):
                m = MagicMock()
                m.conteudo = f"Msg anterior {i}"
                m.direcao = "in" if i % 2 == 0 else "out"
                m.tipo = "texto"
                msgs_hist.append(m)

            # Simula que a mensagem atual já foi adicionada ao final do histórico
            msg_atual = MagicMock()
            msg_atual.conteudo = "Preciso de orçamento para 3 porteiros em Campinas"
            msg_atual.direcao = "in"
            msg_atual.tipo = "texto"
            msgs_hist.append(msg_atual)

            with patch.object(
                app_module,
                "ai_wa_cfg",
                return_value={
                    "enabled": "1",
                    "provider": "ollama",
                    "api_key": "",
                    "ollama_url": "https://maos-ollama.w4w5jj.easypanel.host",
                    "model": "gemma4:e4b",
                    "prompt": "Você é o assistente virtual da RM Facilities.",
                },
            ), patch.object(
                app_module.WhatsAppConversa.query,
                "filter_by",
                return_value=MagicMock(first=lambda: None),
            ), patch.object(
                app_module,
                "_funcionario_por_whatsapp",
                return_value=None,
            ), patch.object(
                app_module,
                "_post_ollama_json",
                return_value=fake_response,
            ) as mock_post:
                res = app_module.ai_wa_reply(
                    "5511999999999",
                    "Preciso de orçamento para 3 porteiros em Campinas",
                    historico=msgs_hist,
                )
                self.assertEqual(res, "Perfeito, escopo recebido.")
                self.assertTrue(mock_post.called)
                _, payload = mock_post.call_args[0]

                # num_ctx: 8192 e temperature: 0.3 obrigatórios
                self.assertEqual(payload["options"]["num_ctx"], 8192)
                self.assertEqual(payload["options"]["temperature"], 0.3)

                messages = payload["messages"]
                # 1. System prompt
                self.assertEqual(messages[0]["role"], "system")

                # 2. Histórico alternado user / assistant
                turnos = messages[1:]
                for idx, t in enumerate(turnos):
                    expected = "user" if idx % 2 == 0 else "assistant"
                    self.assertEqual(t["role"], expected, f"Falha na alternância no turno {idx}: {t}")

                # 3. Não duplicar a mensagem atual
                self.assertEqual(turnos[-1]["role"], "user")
                self.assertIn("Preciso de orçamento para 3 porteiros em Campinas", turnos[-1]["content"])
                ocorrencias = [
                    t for t in turnos if "Preciso de orçamento para 3 porteiros em Campinas" in t["content"]
                ]
                self.assertEqual(len(ocorrencias), 1)

    def test_docx_native_extraction_and_prompt_injection(self):
        """Ponto 3: Valida extração de tabelas e parágrafos de .docx e injeção como [Conteúdo do documento anexo: ...]."""
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
            <w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
                <w:body>
                    <w:p><w:r><w:t>Escopo de Contrato Comercial</w:t></w:r></w:p>
                    <w:tbl>
                        <w:tr>
                            <w:tc><w:p><w:r><w:t>Serviço</w:t></w:r></w:p></w:tc>
                            <w:tc><w:p><w:r><w:t>Quantidade</w:t></w:r></w:p></w:tc>
                            <w:tc><w:p><w:r><w:t>Turno</w:t></w:r></w:p></w:tc>
                        </w:tr>
                        <w:tr>
                            <w:tc><w:p><w:r><w:t>Limpeza Predial</w:t></w:r></w:p></w:tc>
                            <w:tc><w:p><w:r><w:t>4 colaboradores</w:t></w:r></w:p></w:tc>
                            <w:tc><w:p><w:r><w:t>Diurno</w:t></w:r></w:p></w:tc>
                        </w:tr>
                    </w:tbl>
                    <w:p><w:r><w:t>Endereço: Barão Geraldo, Campinas - SP</w:t></w:r></w:p>
                </w:body>
            </w:document>"""
            z.writestr("word/document.xml", xml)

        docx_bytes = buf.getvalue()

        # 1. Testa a extração direta
        texto = app_module._extrair_texto_docx(docx_bytes)
        self.assertIn("Escopo de Contrato Comercial", texto)
        self.assertIn("Serviço | Quantidade | Turno", texto)
        self.assertIn("Limpeza Predial | 4 colaboradores | Diurno", texto)
        self.assertIn("Endereço: Barão Geraldo, Campinas - SP", texto)

        # 2. Testa a injeção em ai_wa_reply com Ollama
        fake_response = {
            "model": "gemma4:e4b",
            "message": {"role": "assistant", "content": "Entendido. Proposta para limpeza em Campinas."},
            "done": True,
            "done_reason": "stop",
        }
        with app_module.app.app_context():
            with patch.object(
                app_module,
                "ai_wa_cfg",
                return_value={
                    "enabled": "1",
                    "provider": "ollama",
                    "api_key": "",
                    "ollama_url": "https://maos-ollama.w4w5jj.easypanel.host",
                    "model": "gemma4:e4b",
                    "prompt": "Você é o assistente virtual da RM Facilities.",
                },
            ), patch.object(
                app_module.WhatsAppConversa.query,
                "filter_by",
                return_value=MagicMock(first=lambda: None),
            ), patch.object(
                app_module,
                "_funcionario_por_whatsapp",
                return_value=None,
            ), patch.object(
                app_module,
                "_post_ollama_json",
                return_value=fake_response,
            ) as mock_post:
                res = app_module.ai_wa_reply(
                    "5511999999999",
                    "Segue o escopo da nossa empresa",
                    doc_bytes=docx_bytes,
                    doc_nome="escopo_servico.docx",
                    doc_mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                )
                self.assertEqual(res, "Entendido. Proposta para limpeza em Campinas.")
                self.assertTrue(mock_post.called)
                _, payload = mock_post.call_args[0]
                user_msg = next((m for m in payload["messages"] if m.get("role") == "user"), None)
                self.assertIsNotNone(user_msg)
                # Formato obrigatório: [Conteúdo do documento anexo: <texto>]
                self.assertIn("[Conteúdo do documento anexo:", user_msg["content"])
                self.assertIn("Limpeza Predial | 4 colaboradores | Diurno", user_msg["content"])
                self.assertIn("Mensagem do usuário: Segue o escopo da nossa empresa", user_msg["content"])


if __name__ == "__main__":
    unittest.main()

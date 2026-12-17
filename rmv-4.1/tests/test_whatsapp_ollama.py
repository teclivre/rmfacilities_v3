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


class WhatsAppOllamaTests(unittest.TestCase):
    def test_provider_norm(self):
        self.assertEqual(app_module.ai_provider_norm("ollama"), "ollama")
        self.assertEqual(app_module.ai_provider_norm("gemma"), "ollama")
        self.assertEqual(app_module.ai_provider_norm("gemma4"), "ollama")
        self.assertEqual(app_module.ai_provider_norm("gemma-4"), "ollama")
        self.assertEqual(app_module.ai_provider_norm("vps"), "ollama")
        self.assertEqual(app_module.ai_provider_norm("openai"), "openai")
        self.assertEqual(app_module.ai_provider_norm("gemini"), "gemini")

    def test_model_norm(self):
        self.assertEqual(app_module.ai_model_norm("ollama", ""), "gemma4:e4b")
        self.assertEqual(app_module.ai_model_norm("ollama", "gemma4:e4b"), "gemma4:e4b")
        self.assertEqual(app_module.ai_model_norm("ollama", "custom-model:latest"), "custom-model:latest")
        self.assertEqual(app_module.ai_model_norm("openai", ""), "gpt-4o-mini")
        self.assertEqual(app_module.ai_model_norm("gemini", ""), "gemini-2.5-flash")

    def test_clean_base64(self):
        self.assertEqual(app_module._clean_base64(b"test-bytes"), base64.b64encode(b"test-bytes").decode())
        self.assertEqual(app_module._clean_base64("data:image/png;base64,aGVsbG8="), "aGVsbG8=")
        self.assertEqual(app_module._clean_base64("  data:image/jpeg;base64,  Zm9v \n"), "Zm9v")
        self.assertEqual(app_module._clean_base64("YWJj"), "YWJj")

    def test_audio_fallback_for_ollama(self):
        with patch.object(
            app_module,
            "ai_wa_cfg",
            return_value={"provider": "ollama", "api_key": "", "model": "gemma4:e4b"},
        ), patch.object(
            app_module,
            "_extract_audio_blob",
            return_value=(b"audio-bytes", "audio/ogg", "audio.ogg"),
        ), patch.object(
            app_module,
            "_transcribe_audio_local",
            return_value="",
        ):
            res = app_module.wa_transcribe_audio({"dummy": "message"})
            self.assertEqual(res, "")

    def test_audio_transcription_local_whisper_for_ollama(self):
        with patch.object(
            app_module,
            "ai_wa_cfg",
            return_value={"provider": "ollama", "api_key": "", "model": "gemma4:e4b"},
        ), patch.object(
            app_module,
            "_extract_audio_blob",
            return_value=(b"audio-bytes", "audio/ogg", "audio.ogg"),
        ), patch.object(
            app_module,
            "_transcribe_audio_local",
            return_value="Olá, preciso da segunda via do meu comprovante",
        ):
            res = app_module.wa_transcribe_audio({"dummy": "message"})
            self.assertEqual(res, "Olá, preciso da segunda via do meu comprovante")

    def test_audio_transcription_fallback_remote_gemini_for_ollama(self):
        with patch.object(
            app_module,
            "ai_wa_cfg",
            return_value={"provider": "ollama", "api_key": "AIzaSyTestGeminiKey", "model": "gemma4:e4b"},
        ), patch.object(
            app_module,
            "_extract_audio_blob",
            return_value=(b"audio-bytes", "audio/ogg", "audio.ogg"),
        ), patch.object(
            app_module,
            "_transcribe_audio_local",
            return_value="",
        ), patch.object(
            app_module,
            "_transcribe_audio_remote",
            return_value="Transcrição remota via Gemini",
        ) as mock_remote:
            res = app_module.wa_transcribe_audio({"dummy": "message"})
            self.assertEqual(res, "Transcrição remota via Gemini")
            self.assertTrue(mock_remote.called)
            args, _ = mock_remote.call_args
            self.assertEqual(args[3], "AIzaSyTestGeminiKey")
            self.assertEqual(args[4], "gemini")

    def test_audio_transcription_fallback_remote_openai_for_ollama(self):
        with patch.object(
            app_module,
            "ai_wa_cfg",
            return_value={"provider": "ollama", "api_key": "sk-testOpenAIKey", "model": "gemma4:e4b"},
        ), patch.object(
            app_module,
            "_extract_audio_blob",
            return_value=(b"audio-bytes", "audio/ogg", "audio.ogg"),
        ), patch.object(
            app_module,
            "_transcribe_audio_local",
            return_value="",
        ), patch.object(
            app_module,
            "_transcribe_audio_remote",
            return_value="Transcrição remota via OpenAI",
        ) as mock_remote:
            res = app_module.wa_transcribe_audio({"dummy": "message"})
            self.assertEqual(res, "Transcrição remota via OpenAI")
            self.assertTrue(mock_remote.called)
            args, _ = mock_remote.call_args
            self.assertEqual(args[3], "sk-testOpenAIKey")
            self.assertEqual(args[4], "openai")

    def test_ai_wa_reply_ollama(self):
        fake_response = {
            "model": "gemma4:e4b",
            "message": {"role": "assistant", "content": "Olá, sou o assistente da RM Facilities!"},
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
                    "temperature": "0.3",
                    "max_tokens": "800",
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
                res = app_module.ai_wa_reply("5511999999999", "Olá")
                self.assertEqual(res, "Olá, sou o assistente da RM Facilities!")
                self.assertTrue(mock_post.called)
                args, kwargs = mock_post.call_args
                endpoint, payload = args[0], args[1]
                self.assertEqual(endpoint, "https://maos-ollama.w4w5jj.easypanel.host/api/chat")
                self.assertEqual(payload["model"], "gemma4:e4b")
                self.assertFalse(payload["think"])
                self.assertFalse(payload["stream"])

    def test_ai_wa_reply_ollama_with_image(self):
        fake_response = {
            "model": "gemma4:e4b",
            "message": {"role": "assistant", "content": "Vejo uma foto do documento de identificação."},
            "done": True,
            "done_reason": "stop",
        }
        raw_image = b"\xff\xd8\xff\xe0\x00\x10JFIF"
        clean_b64 = base64.b64encode(raw_image).decode("ascii")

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
                    "temperature": "0.3",
                    "max_tokens": "800",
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
                    "O que é isso?",
                    imagem_bytes=raw_image,
                    imagem_mime="image/jpeg",
                )
                self.assertEqual(res, "Vejo uma foto do documento de identificação.")
                self.assertTrue(mock_post.called)
                args, kwargs = mock_post.call_args
                endpoint, payload = args[0], args[1]
                timeout = kwargs.get("timeout") if "timeout" in kwargs else (args[2] if len(args) > 2 else 90)
                self.assertEqual(timeout, 90)

                # Verifica que 'images' é um array no objeto de mensagem do usuário com Base64 limpo
                user_msg = next((m for m in payload["messages"] if m.get("role") == "user"), None)
                self.assertIsNotNone(user_msg)
                self.assertIn("images", user_msg)
                self.assertEqual(user_msg["images"], [clean_b64])
                self.assertFalse(user_msg["images"][0].startswith("data:"))

    def test_ai_wa_reply_ollama_with_pdf_extracted_text(self):
        fake_response = {
            "model": "gemma4:e4b",
            "message": {"role": "assistant", "content": "O documento refere-se a uma declaração de comparecimento."},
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
                    "temperature": "0.3",
                    "max_tokens": "800",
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
                "_extrair_texto_pdf",
                return_value="--- Página 1 ---\nDeclaração de comparecimento do funcionário no dia 10/12/2026.",
            ), patch.object(
                app_module,
                "_post_ollama_json",
                return_value=fake_response,
            ) as mock_post:
                res = app_module.ai_wa_reply(
                    "5511999999999",
                    "Pode verificar meu documento?",
                    pdf_bytes=b"%PDF-1.4 mock",
                    pdf_nome="atestado.pdf",
                )
                self.assertEqual(res, "O documento refere-se a uma declaração de comparecimento.")
                self.assertTrue(mock_post.called)
                args, _ = mock_post.call_args
                payload = args[1]
                user_msg = next((m for m in payload["messages"] if m.get("role") == "user"), None)
                self.assertIsNotNone(user_msg)
                self.assertIn("Declaração de comparecimento", user_msg["content"])
                self.assertIn("[Documento PDF anexado: atestado.pdf]", user_msg["content"])

    def test_ai_wa_reply_ollama_with_pdf_empty_fallback(self):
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
                "_extrair_texto_pdf",
                return_value="",  # PDF escaneado sem texto selecionável
            ), patch.object(
                app_module,
                "_post_ollama_json",
            ) as mock_post:
                res = app_module.ai_wa_reply(
                    "5511999999999",
                    "Analise esse PDF",
                    pdf_bytes=b"%PDF-1.4 scanned",
                    pdf_nome="digitalizado.pdf",
                )
                self.assertIn("não foi possível extrair o texto legível", res)
                self.assertIn("digitalizado", res)
                self.assertFalse(mock_post.called)  # Não chamou o servidor para gastar processamento

    def test_ai_wa_reply_gemini_multimodal(self):
        fake_response = {
            "candidates": [
                {
                    "content": {
                        "parts": [{"text": "Resposta Gemini sobre imagem"}]
                    },
                    "finishReason": "STOP",
                }
            ]
        }
        with app_module.app.app_context():
            with patch.object(
                app_module,
                "ai_wa_cfg",
                return_value={
                    "enabled": "1",
                    "provider": "gemini",
                    "api_key": "AIzaTestKey",
                    "model": "gemini-2.5-flash",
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
                "_post_json",
                return_value=fake_response,
            ) as mock_post:
                res = app_module.ai_wa_reply(
                    "5511999999999",
                    "Foto",
                    imagem_bytes=b"jpeg-bytes",
                    imagem_mime="image/jpeg",
                )
                self.assertEqual(res, "Resposta Gemini sobre imagem")
                self.assertTrue(mock_post.called)
                args, _ = mock_post.call_args
                payload = args[1]
                user_contents = payload["contents"][0]["parts"]
                has_inline = any("inline_data" in p for p in user_contents)
                self.assertTrue(has_inline)

    def test_ai_wa_reply_openai_multimodal(self):
        fake_response = {
            "choices": [
                {
                    "message": {"content": "Resposta OpenAI sobre imagem"},
                    "finish_reason": "stop",
                }
            ]
        }
        with app_module.app.app_context():
            with patch.object(
                app_module,
                "ai_wa_cfg",
                return_value={
                    "enabled": "1",
                    "provider": "openai",
                    "api_key": "sk-testOpenAI",
                    "model": "gpt-4o-mini",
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
                "_post_json",
                return_value=fake_response,
            ) as mock_post:
                res = app_module.ai_wa_reply(
                    "5511999999999",
                    "Foto",
                    imagem_bytes=b"jpeg-bytes",
                    imagem_mime="image/jpeg",
                )
                self.assertEqual(res, "Resposta OpenAI sobre imagem")
                self.assertTrue(mock_post.called)
                args, _ = mock_post.call_args
                payload = args[1]
                user_msg = next((m for m in payload["messages"] if m.get("role") == "user"), None)
                self.assertIsNotNone(user_msg)
                self.assertIsInstance(user_msg["content"], list)
                has_img_url = any(isinstance(c, dict) and c.get("type") == "image_url" for c in user_msg["content"])
                self.assertTrue(has_img_url)

    def test_extrair_texto_docx_nativo(self):
        import zipfile, io
        # Cria um arquivo DOCX simulado em memória (formato ZIP com word/document.xml)
        xml_content = (
            b'<?xml version="1.0" encoding="UTF-8"?>'
            b'<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            b'<w:body>'
            b'<w:p><w:r><w:t>Primeiro par\xc3\xa1grafo do contrato de trabalho.</w:t></w:r></w:p>'
            b'<w:p><w:r><w:t>Segundo par\xc3\xa1grafo com cl\xc3\xa1usulas e termos.</w:t></w:r></w:p>'
            b'</w:body>'
            b'</w:document>'
        )
        bio = io.BytesIO()
        with zipfile.ZipFile(bio, "w") as z:
            z.writestr("word/document.xml", xml_content)
        docx_bytes = bio.getvalue()

        texto = app_module._extrair_texto_docx(docx_bytes)
        self.assertIn("Primeiro parágrafo do contrato de trabalho.", texto)
        self.assertIn("Segundo parágrafo com cláusulas e termos.", texto)

    def test_extrair_texto_doc_binario(self):
        # Simula bytes com sequências UTF-16LE legíveis de um arquivo .doc antigo
        sample_text = "Cláusula de rescisão contratual".encode("utf-16le")
        doc_bytes = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 30 + sample_text + b"\x00" * 30
        texto = app_module._extrair_texto_doc_binario(doc_bytes)
        self.assertIn("Cláusula de rescisão contratual", texto)

    def test_extrair_texto_documento_routing(self):
        # Roteamento por extensão
        self.assertEqual(app_module._extrair_texto_documento(b"Hello text", filename="notas.txt"), "Hello text")

    def test_ai_wa_reply_ollama_with_docx(self):
        fake_response = {
            "model": "gemma4:e4b",
            "message": {"role": "assistant", "content": "Analisei o documento Word e está tudo correto."},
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
                "_extrair_texto_documento",
                return_value="Conteúdo do arquivo DOCX sobre políticas internas.",
            ), patch.object(
                app_module,
                "_post_ollama_json",
                return_value=fake_response,
            ) as mock_post:
                res = app_module.ai_wa_reply(
                    "5511999999999",
                    "Verifique este docx",
                    doc_bytes=b"fake-docx-bytes",
                    doc_nome="politica.docx",
                    doc_mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                )
                self.assertEqual(res, "Analisei o documento Word e está tudo correto.")
                self.assertTrue(mock_post.called)
                args, _ = mock_post.call_args
                payload = args[1]
                user_msg = next((m for m in payload["messages"] if m.get("role") == "user"), None)
                self.assertIsNotNone(user_msg)
                self.assertIn("[Conteúdo do documento anexo: Conteúdo do arquivo DOCX sobre políticas internas.]", user_msg["content"])
                self.assertIn("Conteúdo do arquivo DOCX sobre políticas internas.", user_msg["content"])
                self.assertEqual(payload["options"]["num_ctx"], 8192)
                self.assertEqual(payload["options"]["temperature"], 0.3)

    def test_ollama_options_num_ctx_8192_and_history(self):
        fake_response = {
            "model": "gemma4:e4b",
            "message": {"role": "assistant", "content": "Entendido, orçamento para Campinas."},
            "done": True,
            "done_reason": "stop",
        }
        with app_module.app.app_context():
            # Cria mensagens simulando histórico real de mais de 12 mensagens
            msgs_hist = []
            for i in range(15):
                m = MagicMock()
                m.conteudo = f"Mensagem hist {i}"
                m.direcao = "in" if i % 2 == 0 else "out"
                m.tipo = "texto"
                msgs_hist.append(m)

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
                    "Mensagem atual do cliente",
                    historico=msgs_hist,
                )
                self.assertEqual(res, "Entendido, orçamento para Campinas.")
                self.assertTrue(mock_post.called)
                args, _ = mock_post.call_args
                payload = args[1]

                # 1. num_ctx 8192 e temperature 0.3 obrigatórios
                self.assertEqual(payload["options"]["num_ctx"], 8192)
                self.assertEqual(payload["options"]["temperature"], 0.3)

                messages = payload["messages"]
                # 2. Primeira mensagem deve ser system
                self.assertEqual(messages[0]["role"], "system")
                self.assertIn("Você é o assistente", messages[0]["content"])

                # 3. As mensagens seguintes devem alternar user e assistant
                chat_turns = messages[1:]
                for idx, turn in enumerate(chat_turns):
                    expected_role = "user" if idx % 2 == 0 else "assistant"
                    self.assertEqual(turn["role"], expected_role)

                # 4. Último turno deve ser user e conter a mensagem atual sem duplicar
                self.assertEqual(chat_turns[-1]["role"], "user")
                self.assertIn("Mensagem atual do cliente", chat_turns[-1]["content"])

    def test_extrair_texto_docx_nativo_paragrafos_e_tabelas(self):
        import io, zipfile
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
            <w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
                <w:body>
                    <w:p><w:r><w:t>Escopo de Servicos de Portaria</w:t></w:r></w:p>
                    <w:tbl>
                        <w:tr>
                            <w:tc><w:p><w:r><w:t>Posto</w:t></w:r></w:p></w:tc>
                            <w:tc><w:p><w:r><w:t>Escala</w:t></w:r></w:p></w:tc>
                        </w:tr>
                        <w:tr>
                            <w:tc><w:p><w:r><w:t>Portaria Principal</w:t></w:r></w:p></w:tc>
                            <w:tc><w:p><w:r><w:t>12x36</w:t></w:r></w:p></w:tc>
                        </w:tr>
                    </w:tbl>
                    <w:p><w:r><w:t>Cidade: Campinas/SP</w:t></w:r></w:p>
                </w:body>
            </w:document>"""
            z.writestr("word/document.xml", xml)

        texto_extraido = app_module._extrair_texto_docx(buf.getvalue())
        self.assertIn("Escopo de Servicos de Portaria", texto_extraido)
        self.assertIn("Posto | Escala", texto_extraido)
        self.assertIn("Portaria Principal | 12x36", texto_extraido)
        self.assertIn("Cidade: Campinas/SP", texto_extraido)

    def test_ia_gerar_texto_ollama(self):
        fake_response = {
            "model": "gemma4:e4b",
            "message": {"role": "assistant", "content": "Texto gerado para contrato."},
            "done": True,
            "done_reason": "stop",
        }
        with patch.object(
            app_module,
            "ai_wa_cfg",
            return_value={
                "provider": "ollama",
                "api_key": "",
                "ollama_url": "https://maos-ollama.w4w5jj.easypanel.host",
                "model": "gemma4:e4b",
                "temperature": "0.3",
            },
        ), patch.object(
            app_module,
            "_post_ollama_json",
            return_value=fake_response,
        ):
            texto = app_module._ia_gerar_texto("Redija uma cláusula.")
            self.assertEqual(texto, "Texto gerado para contrato.")


if __name__ == "__main__":
    unittest.main()

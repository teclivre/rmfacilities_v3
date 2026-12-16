import unittest
from unittest.mock import patch, MagicMock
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
        self.assertEqual(app_module.ai_model_norm("gemini", ""), "gemini-1.5-flash")

    def test_audio_fallback_for_ollama(self):
        with patch.object(
            app_module,
            "ai_wa_cfg",
            return_value={"provider": "ollama", "api_key": "", "model": "gemma4:e4b"},
        ), patch.object(
            app_module,
            "_extract_audio_blob",
            return_value=(b"audio-bytes", "audio/ogg", "audio.ogg"),
        ):
            res = app_module.wa_transcribe_audio({"dummy": "message"})
            self.assertEqual(res, "")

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

import base64
import unittest
from unittest.mock import patch, MagicMock
import sys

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


class WhatsAppAudioTests(unittest.TestCase):
    def test_transcribes_wrapped_voice_note_from_evolution_media_endpoint(self):
        audio_bytes = b"voice-note-data"
        message_key = {
            "id": "message-id",
            "remoteJid": "5511999998888@s.whatsapp.net",
            "fromMe": False,
        }
        message = {
            "key": message_key,
            "messageType": "audioMessage",
            "message": {
                "ephemeralMessage": {
                    "message": {
                        "audioMessage": {"mimetype": "audio/ogg; codecs=opus"}
                    }
                }
            },
        }
        media_response = {
            "base64": (
                "data:audio/ogg;base64,"
                + base64.b64encode(audio_bytes).decode("ascii")
            ),
            "mimetype": "audio/ogg",
            "fileName": "voice-note.ogg",
        }

        with (
            patch.object(
                app_module,
                "ai_wa_cfg",
                return_value={"provider": "openai", "api_key": "sk-test", "model": ""},
            ),
            patch.object(
                app_module,
                "wa_cfg",
                return_value={
                    "url": "https://evolution.example",
                    "instancia": "rm facilities",
                    "token": "test-token",
                },
            ),
            patch.object(
                app_module, "_post_json", return_value=media_response
            ) as post_json,
            patch.object(
                app_module, "_post_multipart", return_value={"text": "transcricao"}
            ) as post_multipart,
        ):
            transcript = app_module.wa_transcribe_audio(message)

        self.assertEqual(transcript, "transcricao")
        endpoint, payload = post_json.call_args.args[:2]
        self.assertEqual(
            endpoint,
            "https://evolution.example/chat/getBase64FromMediaMessage/rm%20facilities",
        )
        self.assertEqual(payload["message"]["key"], message_key)
        self.assertFalse(payload["convertToMp4"])
        sent_file = post_multipart.call_args.kwargs["files"][0]
        self.assertEqual(sent_file["data"], audio_bytes)
        self.assertEqual(sent_file["filename"], "voice-note.ogg")

    def test_audio_message_type_is_detected_without_inline_audio_object(self):
        self.assertTrue(
            app_module._wa_audio_is_present(
                {"messageType": "audioMessage"},
                {"conversation": ""},
            )
        )


if __name__ == "__main__":
    unittest.main()

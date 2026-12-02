import unittest

from app import _append_funcionario_app_install_instructions


class AppAccessWhatsAppTests(unittest.TestCase):
    def test_legacy_app_access_message_gets_install_link_and_instructions(self):
        message = (
            "Olá, Funcionário!\n\n"
            "Seu acesso ao *Aplicativo RM Facilities* foi criado.\n\n"
            "*Login (CPF):* 12345678901\n"
            "*Senha temporária:* 12345678901\n\n"
            "Por segurança, altere sua senha no primeiro acesso."
        )

        updated = _append_funcionario_app_install_instructions(message)

        self.assertIn(
            "https://play.google.com/store/apps/details?id=rm.funcionario",
            updated,
        )
        self.assertIn("toque em *Instalar*", updated)
        self.assertIn("Entre usando seu CPF", updated)
        self.assertIn("*Senha temporária:* 12345678901", updated)

    def test_existing_link_and_unrelated_messages_are_unchanged(self):
        with_link = (
            "Seu acesso ao *Aplicativo RM Facilities* foi criado.\n"
            "https://play.google.com/store/apps/details?id=rm.funcionario"
        )
        unrelated = "Olá! Esta é uma mensagem comum."

        self.assertEqual(
            _append_funcionario_app_install_instructions(with_link),
            with_link,
        )
        self.assertEqual(_append_funcionario_app_install_instructions(unrelated), unrelated)


if __name__ == "__main__":
    unittest.main()

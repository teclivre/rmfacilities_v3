import unittest
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import patch

import app as app_module


class AppVersionNotificationTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 2, 12, 0, 0)
        self.funcionario = SimpleNamespace(
            id=42,
            app_versao_nome="1.0.0",
            app_versao_code=10,
            app_versao_desatualizada=True,
            app_versao_desatualizada_desde=self.now - timedelta(hours=5, minutes=59),
            app_versao_notificado_em=None,
            app_versao_notificado_code=None,
            telefone="",
        )
        self.policy = {
            "versao_minima": 11,
            "versao_atual": 11,
            "download_url": "https://play.google.com/store/apps/details?id=rm.funcionario",
        }

    def test_notification_is_sent_immediately_when_a_new_version_exists(self):
        with (
            patch.object(app_module, "utcnow", return_value=self.now),
            patch.object(app_module, "_push_notify_funcionario", return_value=True) as push,
        ):
            sent = app_module._app_notify_outdated_version(
                self.funcionario, self.policy
            )

        self.assertTrue(sent)
        push.assert_called_once()
        self.assertEqual(self.funcionario.app_versao_notificado_em, self.now)
        self.assertEqual(self.funcionario.app_versao_notificado_code, 11)

    def test_notification_is_sent_again_for_a_new_server_version(self):
        self.funcionario.app_versao_notificado_em = self.now - timedelta(hours=48)
        self.funcionario.app_versao_notificado_code = 11
        self.policy["versao_minima"] = 12
        self.policy["versao_atual"] = 12
        with (
            patch.object(app_module, "utcnow", return_value=self.now),
            patch.object(app_module, "_push_notify_funcionario", return_value=True) as push,
        ):
            sent = app_module._app_notify_outdated_version(
                self.funcionario, self.policy
            )

        self.assertTrue(sent)
        push.assert_called_once()
        self.assertEqual(self.funcionario.app_versao_notificado_em, self.now)
        self.assertEqual(self.funcionario.app_versao_notificado_code, 12)

    def test_current_app_version_does_not_send_update_notification(self):
        self.funcionario.app_versao_code = self.policy["versao_atual"]
        with patch.object(app_module, "_push_notify_funcionario") as push:
            sent = app_module._app_notify_outdated_version(
                self.funcionario, self.policy
            )

        self.assertFalse(sent)
        push.assert_not_called()

    def test_first_outdated_app_open_sends_notification_immediately(self):
        self.funcionario.app_versao_nome = None
        self.funcionario.app_versao_code = None
        self.funcionario.app_versao_atualizado_em = None
        self.funcionario.app_versao_desatualizada = False
        self.funcionario.app_versao_desatualizada_desde = None
        with (
            patch.object(app_module, "_app_version_policy", return_value=self.policy),
            patch.object(
                app_module,
                "_app_extract_version_info",
                return_value={"versao_nome": "1.0.0", "versao_code": 10},
            ),
            patch.object(app_module, "utcnow", return_value=self.now),
            patch.object(app_module.db.session, "commit"),
            patch.object(app_module, "_push_notify_funcionario") as push,
        ):
            result = app_module._app_track_version(
                self.funcionario, payload={}, notificar=True
            )

        self.assertTrue(result["desatualizada"])
        self.assertTrue(result["notificacao_enviada"])
        self.assertEqual(self.funcionario.app_versao_desatualizada_desde, self.now)
        push.assert_called_once()
        self.assertEqual(self.funcionario.app_versao_notificado_code, 11)


class AppVersionPolicyTests(unittest.TestCase):
    def test_generated_version_file_overrides_stale_configured_current_version(self):
        config = {
            "app_version_minima": "10",
            "app_version_atual": "10",
            "app_download_url": "https://play.google.com/store/apps/details?id=rm.funcionario",
        }
        with (
            patch.object(app_module, "_get_min_version_from_file", return_value=11),
            patch.object(
                app_module,
                "gc",
                side_effect=lambda key, default="": config.get(key, default),
            ),
        ):
            policy = app_module._app_version_policy()

        self.assertEqual(policy["versao_minima"], 10)
        self.assertEqual(policy["versao_atual"], 11)


if __name__ == "__main__":
    unittest.main()

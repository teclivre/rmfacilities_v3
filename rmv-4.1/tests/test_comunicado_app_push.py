import unittest
from types import SimpleNamespace
from unittest.mock import patch

import app as app_module


class ComunicadoAppPushTests(unittest.TestCase):
    def test_push_summary_counts_accepted_missing_tokens_and_failures(self):
        funcionarios = [
            SimpleNamespace(id=1, app_push_token="token-1"),
            SimpleNamespace(id=2, app_push_token=""),
            SimpleNamespace(id=3, app_push_token="token-3"),
        ]

        class FakeQuery:
            def filter_by(self, **_kwargs):
                return self

            def filter(self, *_args):
                return self

            def all(self):
                return funcionarios

        class FakeFuncionario:
            id = object()
            empresa_id = object()
            posto_operacional = object()
            query = FakeQuery()

        comunicado = SimpleNamespace(
            id=25,
            titulo="Aviso importante",
            conteudo="Confira o novo comunicado.",
            url="https://portal.example.com/aviso",
            funcionario_id=None,
            empresa_id=10,
            posto_operacional="Unidade A",
        )
        with (
            patch.object(app_module, "Funcionario", FakeFuncionario),
            patch.object(
                app_module,
                "_push_notify_funcionario",
                side_effect=[True, False],
            ) as push,
        ):
            result = app_module._notificar_comunicado_app(comunicado)

        self.assertEqual(
            result,
            {
                "destinatarios": 3,
                "push_aceitos": 1,
                "sem_token": 1,
                "push_falhou": 1,
            },
        )
        self.assertEqual(push.call_count, 2)
        self.assertEqual(
            push.call_args_list[0].kwargs["data"],
            {
                "tipo": "aviso_geral",
                "comunicado_id": "25",
                "url": "https://portal.example.com/aviso",
            },
        )

    def test_push_exception_is_counted_and_other_recipients_continue(self):
        funcionarios = [
            SimpleNamespace(id=1, app_push_token="token-1"),
            SimpleNamespace(id=2, app_push_token="token-2"),
        ]

        class FakeQuery:
            def filter_by(self, **_kwargs):
                return self

            def filter(self, *_args):
                return self

            def all(self):
                return funcionarios

        class FakeFuncionario:
            id = object()
            empresa_id = object()
            posto_operacional = object()
            query = FakeQuery()

        comunicado = SimpleNamespace(
            id=26,
            titulo="Aviso",
            conteudo="Mensagem",
            url=None,
            funcionario_id=None,
            empresa_id=None,
            posto_operacional=None,
        )
        with (
            patch.object(app_module, "Funcionario", FakeFuncionario),
            patch.object(
                app_module,
                "_push_notify_funcionario",
                side_effect=[RuntimeError("FCM indisponível"), True],
            ) as push,
        ):
            result = app_module._notificar_comunicado_app(comunicado)

        self.assertEqual(result["push_falhou"], 1)
        self.assertEqual(result["push_aceitos"], 1)
        self.assertEqual(push.call_count, 2)


if __name__ == "__main__":
    unittest.main()

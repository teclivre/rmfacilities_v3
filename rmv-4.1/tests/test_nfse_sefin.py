import io
import unittest
import urllib.error
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.serialization import pkcs12
from cryptography.x509.oid import NameOID

import nfse_sefin


class ConsultaSefinTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Teste")])
        cert = (
            x509.CertificateBuilder().subject_name(name).issuer_name(name)
            .public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(datetime.now(timezone.utc) - timedelta(days=1))
            .not_valid_after(datetime.now(timezone.utc) + timedelta(days=1))
            .sign(key, hashes.SHA256())
        )
        cls.pfx = pkcs12.serialize_key_and_certificates(
            b"teste", key, cert, None, serialization.BestAvailableEncryption(b"senha")
        )

    def consulta(self):
        return nfse_sefin.consultar_dps(
            "homologacao", "3549904", "39416796000101", "001", "42", self.pfx, "senha"
        )

    def test_identificador_e_limites(self):
        self.assertEqual(
            nfse_sefin.identificador_dps("3549904", "39416796000101", "001", "42"),
            "DPS354990423941679600010100001000000000000042",
        )
        for numero in ("0", "1/../../nfse", "1234567890123456", 42, None):
            with self.subTest(numero=numero), self.assertRaises(ValueError):
                nfse_sefin.identificador_dps("3549904", "39416796000101", "1", numero)

    @patch("nfse_sefin.urllib.request.build_opener")
    def test_consulta_usa_head_no_ambiente_sem_emitir(self, build_opener):
        resposta = build_opener.return_value.open.return_value.__enter__.return_value
        resposta.status = 200
        self.assertEqual(self.consulta(), {"situacao": "encontrada", "http_status": 200})
        requisicao = build_opener.return_value.open.call_args.args[0]
        self.assertEqual(requisicao.get_method(), "HEAD")
        self.assertEqual(
            requisicao.full_url,
            "https://sefin.producaorestrita.nfse.gov.br/SefinNacional/dps/"
            "DPS354990423941679600010100001000000000000042",
        )
        self.assertEqual(build_opener.return_value.open.call_args.kwargs["timeout"], 20)
        handler = build_opener.call_args.args[0]
        self.assertIsNone(handler.redirect_request(None, None, 302, "", {}, "https://example.com"))

    @patch("nfse_sefin.urllib.request.build_opener")
    def test_404_nao_confirma_existencia_e_outros_erros_sao_explicitos(self, build_opener):
        cliente = build_opener.return_value
        cliente.open.side_effect = urllib.error.HTTPError("url", 404, "", {}, io.BytesIO())
        self.assertEqual(self.consulta(), {"situacao": "http_404", "http_status": 404})
        cliente.open.side_effect = urllib.error.HTTPError("url", 403, "", {}, io.BytesIO())
        with self.assertRaisesRegex(nfse_sefin.SefinErro, "HTTP 403"):
            self.consulta()
        cliente.open.side_effect = urllib.error.URLError("informação sensível")
        with self.assertRaisesRegex(nfse_sefin.SefinErro, "conexão segura") as erro:
            self.consulta()
        self.assertNotIn("informação sensível", str(erro.exception))

    def test_certificado_invalido_e_ambiente_invalido(self):
        with self.assertRaises(nfse_sefin.SefinErro):
            nfse_sefin.consultar_dps("producao", "3549904", "39416796000101", "1", "1", self.pfx, "errada")
        with self.assertRaises(ValueError):
            nfse_sefin.consultar_dps("outro", "3549904", "39416796000101", "1", "1", self.pfx, "senha")


if __name__ == "__main__":
    unittest.main()

import base64
import gzip
import io
import json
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

    def xml_dps(self):
        identificador = nfse_sefin.identificador_dps("3549904", "39416796000101", "1", "42")
        return (
            '<DPS xmlns="http://www.sped.fazenda.gov.br/nfse" '
            'xmlns:ds="http://www.w3.org/2000/09/xmldsig#">'
            f'<infDPS Id="{identificador}"/><ds:Signature><ds:SignedInfo>'
            f'<ds:Reference URI="#{identificador}"/></ds:SignedInfo></ds:Signature></DPS>'
        ).encode()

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

    @patch("nfse_sefin.urllib.request.build_opener")
    def test_envio_transmite_xml_sem_repetir_e_nao_declara_autorizacao(self, build_opener):
        response = build_opener.return_value.open.return_value.__enter__.return_value
        response.status = 201
        response.read.return_value = b'{"chaveAcesso":"teste"}'
        xml = self.xml_dps()
        result = nfse_sefin.enviar_dps_assinada("homologacao", xml, self.pfx, "senha")
        self.assertEqual(result, {"chaveAcesso": "teste"})
        request = build_opener.return_value.open.call_args.args[0]
        self.assertEqual(request.get_method(), "POST")
        self.assertEqual(request.full_url, "https://sefin.producaorestrita.nfse.gov.br/SefinNacional/nfse")
        self.assertEqual(gzip.decompress(base64.b64decode(json.loads(request.data)["dpsXmlGZipB64"])), xml)
        build_opener.return_value.open.assert_called_once()

    @patch("nfse_sefin.urllib.request.build_opener")
    def test_rejeicao_mostra_erros_e_timeout_permanece_incerto(self, build_opener):
        cliente = build_opener.return_value
        erros = [{"Codigo": "E123", "Descricao": "Dado fiscal inválido"}]
        cliente.open.side_effect = urllib.error.HTTPError(
            "url", 400, "", {}, io.BytesIO(json.dumps({"erros": erros}).encode())
        )
        with self.assertRaises(nfse_sefin.SefinRejeicao) as rejeicao:
            nfse_sefin.enviar_dps_assinada("homologacao", self.xml_dps(), self.pfx, "senha")
        self.assertEqual(rejeicao.exception.erros, erros)
        cliente.open.side_effect = urllib.error.URLError("timeout")
        with self.assertRaisesRegex(nfse_sefin.SefinResultadoIncerto, "consulte a DPS"):
            nfse_sefin.enviar_dps_assinada("homologacao", self.xml_dps(), self.pfx, "senha")
        self.assertEqual(cliente.open.call_count, 2)

    @patch("nfse_sefin.urllib.request.build_opener")
    def test_dps_sem_assinatura_e_referencia_correta_nao_e_enviada(self, build_opener):
        for xml in (b"<DPS/>", self.xml_dps().replace(b'URI="#DPS', b'URI="#OUTRO')):
            with self.subTest(xml=xml), self.assertRaises(ValueError):
                nfse_sefin.enviar_dps_assinada("homologacao", xml, self.pfx, "senha")
        build_opener.assert_not_called()

    @patch("nfse_sefin.urllib.request.build_opener")
    def test_consultas_requerem_chave_valida_e_404_nao_prova_ausencia(self, build_opener):
        cliente = build_opener.return_value
        response = cliente.open.return_value.__enter__.return_value
        response.status = 200
        chave = "1" * 50
        response.read.return_value = json.dumps({"chaveAcesso": chave}).encode()
        self.assertEqual(nfse_sefin.obter_chave_dps(
            "homologacao", "3549904", "39416796000101", "1", "42", self.pfx, "senha"
        ), chave)
        self.assertEqual(cliente.open.call_args.args[0].get_method(), "GET")
        nfse_sefin.obter_nfse("homologacao", chave, self.pfx, "senha")
        self.assertTrue(cliente.open.call_args.args[0].full_url.endswith("/nfse/" + chave))
        with self.assertRaises(ValueError):
            nfse_sefin.obter_nfse("homologacao", "../nfse", self.pfx, "senha")
        cliente.open.side_effect = urllib.error.HTTPError("url", 404, "", {}, io.BytesIO(b"{}"))
        with self.assertRaises(nfse_sefin.SefinResultadoIncerto):
            nfse_sefin.obter_chave_dps("homologacao", "3549904", "39416796000101", "1", "42", self.pfx, "senha")

    def test_xml_da_resposta_deve_corresponder_a_dps_e_chave(self):
        identificador = nfse_sefin.identificador_dps("3549904", "39416796000101", "1", "42")
        chave = "1" * 50
        xml = (
            '<NFSe xmlns="http://www.sped.fazenda.gov.br/nfse">'
            f'<infNFSe Id="NFS{chave}"><cStat>100</cStat>'
            f'<DPS><infDPS Id="{identificador}"/></DPS></infNFSe></NFSe>'
        ).encode()
        resposta = {"nfseXmlGZipB64": base64.b64encode(gzip.compress(xml)).decode()}
        resultado = nfse_sefin.extrair_nfse_gerada(resposta, identificador, chave)
        self.assertEqual(resultado["xml"], xml)
        self.assertEqual(resultado["situacao"], "gerada_sem_verificacao_de_eventos")
        with self.assertRaises(nfse_sefin.SefinResultadoIncerto):
            nfse_sefin.extrair_nfse_gerada(resposta, identificador, "2" * 50)
        with self.assertRaises(nfse_sefin.SefinResultadoIncerto):
            nfse_sefin.extrair_nfse_gerada({"nfseXmlGZipB64": "não é gzip"}, identificador, chave)
        resposta["nfseXmlGZipB64"] = base64.b64encode(gzip.compress(b"x" * (2 * 1024 * 1024 + 1))).decode()
        with self.assertRaises(nfse_sefin.SefinResultadoIncerto):
            nfse_sefin.extrair_nfse_gerada(resposta, identificador, chave)


if __name__ == "__main__":
    unittest.main()

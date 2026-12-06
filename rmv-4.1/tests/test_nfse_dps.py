import base64
import copy
import unittest
from datetime import datetime, timedelta, timezone

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.serialization import pkcs12
from cryptography.x509.oid import NameOID
from lxml import etree
import xmlsec

import nfse_dps
from nfse_sefin import SefinErro


class GeracaoDpsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        chave = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        nome = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Certificado de teste")])
        cert = (
            x509.CertificateBuilder().subject_name(nome).issuer_name(nome)
            .public_key(chave.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(datetime.now(timezone.utc) - timedelta(days=1))
            .not_valid_after(datetime.now(timezone.utc) + timedelta(days=1))
            .sign(chave, hashes.SHA256())
        )
        cls.pfx = pkcs12.serialize_key_and_certificates(
            b"teste", chave, cert, None, serialization.BestAvailableEncryption(b"senha")
        )
        cls.cert = cert.public_bytes(serialization.Encoding.PEM)

    def dados(self):
        return {
            "tpAmb": "2", "dhEmi": "2026-12-01T12:00:00-03:00", "verAplic": "RMFacilities",
            "serie": "30", "nDPS": "42", "dCompet": "2026-12-01", "tpEmit": "1", "cLocEmi": "3549904",
            "prest": {"CNPJ": "39416796000101", "regTrib": {"opSimpNac": "1", "regEspTrib": "0"}},
            "toma": {"CNPJ": "11222333000181", "xNome": "Cliente de teste"},
            "serv": {
                "locPrest": {"cLocPrestacao": "3549904"},
                "cServ": {"cTribNac": "071001", "xDescServ": "Serviço de teste"},
            },
            "valores": {
                "vServPrest": {"vServ": "100.00"},
                "vDescCondIncond": {"vDescIncond": "5.00"},
                "trib": {
                    "tribMun": {"tribISSQN": "1", "tpRetISSQN": "2", "pAliq": "2.00"},
                    "totTrib": {"indTotTrib": "0"},
                },
            },
        }

    def verificar(self, xml):
        raiz = etree.fromstring(xml)
        info = raiz.find("{http://www.sped.fazenda.gov.br/nfse}infDPS")
        assinatura = raiz.find("{http://www.w3.org/2000/09/xmldsig#}Signature")
        contexto = xmlsec.SignatureContext()
        contexto.register_id(info, "Id")
        contexto.key = xmlsec.Key.from_memory(self.cert, xmlsec.KeyFormat.CERT_PEM, None)
        contexto.verify(assinatura)
        return raiz, info, assinatura

    def test_gera_e_assina_dps_validada_no_xsd_oficial(self):
        xml = nfse_dps.gerar_dps(self.dados())
        assinada = nfse_dps.assinar_dps(xml, self.pfx, "senha")
        raiz, info, assinatura = self.verificar(assinada)
        identificador = "DPS354990423941679600010100030000000000000042"
        self.assertEqual(info.get("Id"), identificador)
        ns = {"d": "http://www.w3.org/2000/09/xmldsig#", "n": "http://www.sped.fazenda.gov.br/nfse"}
        self.assertEqual(assinatura.find("d:SignedInfo/d:Reference", ns).get("URI"), "#" + identificador)
        digest = hashes.Hash(hashes.SHA1())
        digest.update(etree.tostring(copy.deepcopy(info), method="c14n"))
        self.assertEqual(
            base64.b64decode(assinatura.findtext("d:SignedInfo/d:Reference/d:DigestValue", namespaces=ns)),
            digest.finalize(),
        )
        signed_info = assinatura.find("d:SignedInfo", ns)
        x509.load_pem_x509_certificate(self.cert).public_key().verify(
            base64.b64decode(assinatura.findtext("d:SignatureValue", namespaces=ns)),
            etree.tostring(etree.fromstring(etree.tostring(signed_info)), method="c14n"),
            padding.PKCS1v15(), hashes.SHA1(),
        )
        self.assertEqual(info.findtext("n:valores/n:trib/n:tribMun/n:tpRetISSQN", namespaces=ns), "2")
        self.assertEqual(info.findtext("n:valores/n:vDescCondIncond/n:vDescIncond", namespaces=ns), "5.00")
        info.find("n:valores/n:vServPrest/n:vServ", ns).text = "101.00"
        with self.assertRaises(xmlsec.VerificationError):
            self.verificar(etree.tostring(raiz))

    def test_rejeita_campos_incompletos_invalidos_e_serie_web(self):
        dados = self.dados()
        dados["serie"] = "70000"
        with self.assertRaisesRegex(ValueError, "aplicativo próprio"):
            nfse_dps.gerar_dps(dados)
        dados = self.dados()
        del dados["valores"]["trib"]["totTrib"]
        with self.assertRaisesRegex(ValueError, "leiaute nacional"):
            nfse_dps.gerar_dps(dados)
        dados = self.dados()
        dados["valores"]["vServPrest"]["vServ"] = 100.0
        with self.assertRaisesRegex(ValueError, "texto"):
            nfse_dps.gerar_dps(dados)
        dados = self.dados()
        dados["serv"]["cServ"]["cTribNac"] = "erro"
        with self.assertRaisesRegex(ValueError, "leiaute nacional"):
            nfse_dps.gerar_dps(dados)

    def test_assinatura_rejeita_id_trocado_certificado_invalido_e_reassinatura(self):
        xml = nfse_dps.gerar_dps(self.dados())
        with self.assertRaises(ValueError):
            nfse_dps.assinar_dps(xml.replace(b"000000000000042", b"000000000000043"), self.pfx, "senha")
        with self.assertRaises(SefinErro) as erro:
            nfse_dps.assinar_dps(xml, self.pfx, "senha errada")
        self.assertNotIn("senha errada", str(erro.exception))
        with self.assertRaisesRegex(ValueError, "DTD"):
            nfse_dps.assinar_dps(xml.replace(b"?>", b"?><!DOCTYPE DPS>", 1), self.pfx, "senha")
        assinada = nfse_dps.assinar_dps(xml, self.pfx, "senha")
        with self.assertRaisesRegex(ValueError, "não assinada"):
            nfse_dps.assinar_dps(assinada, self.pfx, "senha")

    def test_reforma_tributaria_so_e_incluida_quando_informada(self):
        dados = self.dados()
        dados["IBSCBS"] = {
            "finNFSe": "0", "cIndOp": "100301", "indDest": "0",
            "valores": {"trib": {"gIBSCBS": {"CST": "000", "cClassTrib": "000001"}}},
        }
        xml = nfse_dps.gerar_dps(dados)
        self.verificar(nfse_dps.assinar_dps(xml, self.pfx, "senha"))
        with self.assertRaises(ValueError):
            sem_cst = copy.deepcopy(dados)
            del sem_cst["IBSCBS"]["valores"]["trib"]["gIBSCBS"]["CST"]
            nfse_dps.gerar_dps(sem_cst)


if __name__ == "__main__":
    unittest.main()

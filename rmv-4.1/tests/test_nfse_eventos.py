import base64
import gzip
import json
import unittest
from unittest.mock import patch

from lxml import etree
import xmlsec

import nfse_eventos
import nfse_sefin
import test_nfse_dps


class PedidoCancelamentoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        test_nfse_dps.GeracaoDpsTests.setUpClass()
        cls.pfx = test_nfse_dps.GeracaoDpsTests.pfx
        cls.cert = test_nfse_dps.GeracaoDpsTests.cert

    def gerar(self, **alteracoes):
        dados = {
            "ambiente": "producao", "chave": "1" * 50,
            "cnpj_autor": "39416796000101", "data_hora": "2026-12-06T15:00:00-03:00",
            "codigo_motivo": "2", "motivo": "Serviço não realizado",
        }
        dados.update(alteracoes)
        return nfse_eventos.gerar_pedido_cancelamento(**dados)

    def verificar(self, xml):
        raiz = etree.fromstring(xml)
        info = raiz.find("{http://www.sped.fazenda.gov.br/nfse}infPedReg")
        assinatura = raiz.find("{http://www.w3.org/2000/09/xmldsig#}Signature")
        contexto = xmlsec.SignatureContext()
        contexto.register_id(info, "Id")
        contexto.key = xmlsec.Key.from_memory(self.cert, xmlsec.KeyFormat.CERT_PEM, None)
        contexto.verify(assinatura)
        return raiz, info, assinatura

    def test_pedido_assinado_corresponde_a_nota_e_ambiente(self):
        for ambiente, tipo in (("producao", "1"), ("homologacao", "2")):
            with self.subTest(ambiente=ambiente):
                xml = nfse_eventos.assinar_pedido_cancelamento(self.gerar(ambiente=ambiente), self.pfx, "senha")
                raiz, info, assinatura = self.verificar(xml)
                identificador = "PRE" + "1" * 50 + "101101"
                self.assertEqual(info.get("Id"), identificador)
                self.assertEqual(info.findtext("{http://www.sped.fazenda.gov.br/nfse}tpAmb"), tipo)
                referencia = assinatura.find("{http://www.w3.org/2000/09/xmldsig#}SignedInfo/{http://www.w3.org/2000/09/xmldsig#}Reference")
                self.assertEqual(referencia.get("URI"), "#" + identificador)
                info.find("{http://www.sped.fazenda.gov.br/nfse}e101101/{http://www.sped.fazenda.gov.br/nfse}xMotivo").text = "Motivo adulterado"
                with self.assertRaises(xmlsec.VerificationError):
                    self.verificar(etree.tostring(raiz))

    def test_rejeita_dados_invalidos_e_identificador_trocado(self):
        for alteracoes in ({"ambiente": "teste"}, {"chave": "123"}, {"cnpj_autor": "123"},
                           {"codigo_motivo": "3"}, {"motivo": "curto"}, {"data_hora": "inválida"}):
            with self.subTest(alteracoes=alteracoes), self.assertRaises(ValueError):
                self.gerar(**alteracoes)
        xml = self.gerar()
        with self.assertRaisesRegex(ValueError, "identificador"):
            nfse_eventos.assinar_pedido_cancelamento(xml.replace(b"PRE" + b"1" * 50, b"PRE" + b"2" * 50), self.pfx, "senha")
        assinada = nfse_eventos.assinar_pedido_cancelamento(xml, self.pfx, "senha")
        with self.assertRaisesRegex(ValueError, "não assinado"):
            nfse_eventos.assinar_pedido_cancelamento(assinada, self.pfx, "senha")

    @patch("nfse_sefin.urllib.request.build_opener")
    def test_transporte_de_evento_nao_confirma_cancelamento(self, abrir):
        response = abrir.return_value.open.return_value.__enter__.return_value
        response.status = 201
        response.read.return_value = b'{"resultado":"recebido"}'
        chave = "1" * 50
        xml = nfse_eventos.assinar_pedido_cancelamento(self.gerar(), self.pfx, "senha")
        resultado = nfse_sefin.enviar_pedido_cancelamento("producao", chave, xml, self.pfx, "senha")
        self.assertEqual(resultado, {"resultado": "recebido"})
        requisicao = abrir.return_value.open.call_args.args[0]
        self.assertEqual(requisicao.get_method(), "POST")
        self.assertTrue(requisicao.full_url.endswith("/nfse/" + chave + "/eventos"))
        corpo = json.loads(requisicao.data)
        self.assertEqual(gzip.decompress(base64.b64decode(corpo["pedidoRegistroEventoXmlGZipB64"])), xml)
        with self.assertRaises(ValueError):
            nfse_sefin.enviar_pedido_cancelamento("homologacao", chave, xml, self.pfx, "senha")
        self.assertEqual(abrir.return_value.open.call_count, 1)
        nfse_sefin.obter_evento_cancelamento("producao", chave, self.pfx, "senha")
        requisicao = abrir.return_value.open.call_args.args[0]
        self.assertEqual(requisicao.get_method(), "GET")
        self.assertTrue(requisicao.full_url.endswith("/nfse/" + chave + "/eventos/101101/1"))


if __name__ == "__main__":
    unittest.main()

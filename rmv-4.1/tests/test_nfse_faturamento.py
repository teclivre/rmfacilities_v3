import base64
import gzip
import json
import os
import threading
import unittest
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

import app as app_module
import nfse_sefin
from nfse_catalogo import validar_servico
import test_nfse_dps


class NfseFaturamentoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        test_nfse_dps.GeracaoDpsTests.setUpClass()
        cls.pfx = test_nfse_dps.GeracaoDpsTests.pfx

    def setUp(self):
        self.secret = patch.dict(os.environ, {"SECRET_KEY": "test-key-not-for-production-123456789"})
        self.secret.start()
        self.owner = patch.object(app_module, "is_owner_user", return_value=True)
        self.allow = patch.object(app_module, "can_access_request", return_value=True)
        self.secret.start()
        self.owner.start()
        self.allow.start()
        self.opcoes = {
            "municipio_prestacao": "3549904", "data_competencia": "2026-12-01",
            "tipo_total_tributos": "nao_informar", "ibs_codigo_operacao": "100301",
            "ibs_finalidade": "0", "ibs_destinatario": "0",
        }
        with app_module.app.app_context():
            empresa = app_module.Empresa(nome="Teste fiscal", cnpj="39416796000101")
            app_module.db.session.add(empresa)
            app_module.db.session.flush()
            cifrador = app_module._nfse_fernet()
            fiscal = app_module.EmpresaFiscal(
                empresa_id=empresa.id, ambiente="homologacao", serie="30", municipio_ibge="3549904",
                simples_nacional="1", regime_especial="0",
                certificado_cifrado=cifrador.encrypt(self.pfx),
                certificado_senha_cifrada=cifrador.encrypt(b"senha").decode(),
            )
            cliente = app_module.Cliente(nome="Cliente de teste", cnpj="11222333000181", empresa_id=empresa.id)
            app_module.db.session.add_all([fiscal, cliente])
            app_module.db.session.flush()
            contrato = app_module.Contrato(cliente_id=cliente.id, numero="TESTE")
            app_module.db.session.add(contrato)
            app_module.db.session.flush()
            self.service_ids = []
            for codigo, valor in (("TESTEA", "100.00"), ("TESTEB", "50.00")):
                dados = validar_servico({
                    "codigo": codigo, "descricao": "Serviço {mes_referencia}", "tributacao_nacional": "071001",
                    "exigibilidade": "exigivel", "iss_responsavel": "nenhum", "iss_aliquota": "2",
                    "valor_unitario": valor, "ibs_cbs_cst": "000", "ibs_cbs_classificacao": "000001",
                })
                servico = app_module.ServicoFiscal(
                    empresa_id=empresa.id, codigo=codigo, descricao=dados["descricao"],
                    ativo=True, dados=json.dumps(dados),
                )
                app_module.db.session.add(servico)
                app_module.db.session.flush()
                contrato.servicos_fiscais.append(app_module.ContratoServicoFiscal(
                    servico_id=servico.id, dados=json.dumps({**servico.to_dict(), "valor_contrato": valor})
                ))
                self.service_ids.append(servico.id)
            item = app_module.FaturamentoEnvio(
                empresa_id=empresa.id, cliente_id=cliente.id, contrato_id=contrato.id,
                cliente_nome=cliente.nome, cliente_cnpj=cliente.cnpj,
                competencia="2026-12", valor=150.0, desconto=10.0, status="pendente",
            )
            app_module.db.session.add(item)
            app_module.db.session.flush()
            itens = app_module._faturamento_itens_fiscais(item)
            for i, desconto in zip(itens, ("6.00", "4.00")):
                i["desconto"] = desconto
            app_module.db.session.add(app_module.FaturamentoRateioFiscal(
                faturamento_id=item.id,
                dados=json.dumps({"valor": str(item.valor), "desconto": str(item.desconto), "itens": itens}),
            ))
            app_module.db.session.commit()
            self.empresa_id, self.cliente_id, self.contrato_id, self.item_id = empresa.id, cliente.id, contrato.id, item.id
        self.client = app_module.app.test_client()
        with self.client.session_transaction() as session:
            session["uid"] = 1
        self.url = f"/api/cobranca/faturamento/{self.item_id}/nfse/homologar"

    def tearDown(self):
        with app_module.app.app_context():
            for nota in app_module.NfseHomologacao.query.filter_by(faturamento_id=self.item_id).all():
                app_module.db.session.delete(nota)
            lote = app_module.db.session.get(app_module.NfseHomologacaoLote, self.item_id)
            if lote:
                app_module.db.session.delete(lote)
            item = app_module.db.session.get(app_module.FaturamentoEnvio, self.item_id)
            if item:
                app_module.db.session.delete(item)
            contrato = app_module.db.session.get(app_module.Contrato, self.contrato_id)
            if contrato:
                app_module.db.session.delete(contrato)
            app_module.db.session.flush()
            for sid in self.service_ids:
                app_module.db.session.delete(app_module.db.session.get(app_module.ServicoFiscal, sid))
            app_module.db.session.delete(app_module.db.session.get(app_module.Cliente, self.cliente_id))
            app_module.db.session.delete(app_module.db.session.get(app_module.Empresa, self.empresa_id))
            serie = app_module.NfseDpsSerie.query.filter_by(cnpj="39416796000101", ambiente="homologacao", serie="30").first()
            if serie:
                app_module.db.session.delete(serie)
            app_module.db.session.commit()
        self.owner.stop()
        self.allow.stop()
        self.secret.stop()

    def resposta_nfse(self, nota, chave):
        ns = "http://www.sped.fazenda.gov.br/nfse"
        raiz = ET.Element(f"{{{ns}}}NFSe")
        info = ET.SubElement(raiz, f"{{{ns}}}infNFSe", Id="NFS" + chave)
        ET.SubElement(info, f"{{{ns}}}cStat").text = "100"
        info.append(ET.fromstring(nota.xml_dps))
        return {"nfseXmlGZipB64": base64.b64encode(gzip.compress(ET.tostring(raiz))).decode()}

    def consultar_nfse(self, ambiente, chave, certificado, senha):
        with app_module.app.app_context():
            nota = app_module.NfseHomologacao.query.filter_by(faturamento_id=self.item_id, numero=int(chave[-1])).one()
            return self.resposta_nfse(nota, chave)

    def test_emite_duas_dps_e_nao_repete_ao_consultar(self):
        with patch.object(nfse_sefin, "enviar_dps_assinada", return_value={}) as enviar, \
             patch.object(nfse_sefin, "obter_chave_dps", side_effect=lambda a, m, c, s, n, cert, senha: "1" * 49 + n), \
             patch.object(nfse_sefin, "obter_nfse", side_effect=self.consultar_nfse):
            resposta = self.client.post(self.url, json=self.opcoes)
            self.assertEqual(resposta.status_code, 200, resposta.get_json())
            notas = resposta.get_json()["notas"]
            self.assertEqual([n["estado"] for n in notas], ["gerada", "gerada"])
            self.assertEqual([n["numero"] for n in notas], ["1", "2"])
            self.assertEqual(enviar.call_count, 2)
            resposta = self.client.post(self.url, json={})
            self.assertEqual([n["estado"] for n in resposta.get_json()["notas"]], ["gerada", "gerada"])
            self.assertEqual(enviar.call_count, 2)
        with app_module.app.app_context():
            item = app_module.db.session.get(app_module.FaturamentoEnvio, self.item_id)
            self.assertFalse(item.boleto_caminho)
            self.assertFalse(item.nf_caminho)
            self.assertEqual(item.status, "pendente")

    def test_timeout_consulta_dps_sem_reenviar(self):
        with patch.object(nfse_sefin, "enviar_dps_assinada", side_effect=nfse_sefin.SefinResultadoIncerto("tempo esgotado")) as enviar, \
             patch.object(nfse_sefin, "obter_chave_dps", side_effect=lambda a, m, c, s, n, cert, senha: "1" * 49 + n), \
             patch.object(nfse_sefin, "obter_nfse", side_effect=self.consultar_nfse):
            resposta = self.client.post(self.url, json=self.opcoes)
            self.assertEqual([n["estado"] for n in resposta.get_json()["notas"]], ["indeterminada", "preparada"])
            resposta = self.client.post(self.url, json={})
            self.assertEqual([n["estado"] for n in resposta.get_json()["notas"]], ["gerada", "indeterminada"])
            resposta = self.client.post(self.url, json={})
            self.assertEqual([n["estado"] for n in resposta.get_json()["notas"]], ["gerada", "gerada"])
            self.assertEqual(enviar.call_count, 2)

    def test_dados_invalidos_nao_reservam_numero_nem_transmitem(self):
        with patch.object(nfse_sefin, "enviar_dps_assinada") as enviar:
            resposta = self.client.post(self.url, json={**self.opcoes, "municipio_prestacao": ""})
            self.assertEqual(resposta.status_code, 400)
            self.assertIn("município", resposta.get_json()["erro"])
            enviar.assert_not_called()
        with app_module.app.app_context():
            self.assertIsNone(app_module.db.session.get(app_module.NfseHomologacaoLote, self.item_id))
            self.assertIsNone(app_module.NfseDpsSerie.query.filter_by(cnpj="39416796000101", ambiente="homologacao", serie="30").first())
            fiscal = app_module.db.session.get(app_module.EmpresaFiscal, self.empresa_id)
            fiscal.ambiente = "producao"
            app_module.db.session.commit()
        self.assertEqual(self.client.post(self.url, json=self.opcoes).status_code, 400)

    def test_rejeicao_interrompe_lote_sem_reenvio(self):
        erros = [{"Codigo": "E123", "Descricao": "Dado fiscal inválido"}]
        with patch.object(nfse_sefin, "enviar_dps_assinada", side_effect=nfse_sefin.SefinRejeicao(400, erros)) as enviar:
            resposta = self.client.post(self.url, json=self.opcoes)
            self.assertEqual([n["estado"] for n in resposta.json["notas"]], ["rejeitada", "preparada"])
            self.assertIn("E123", resposta.json["notas"][0]["retorno"])
            self.client.post(self.url, json={})
            enviar.assert_called_once()

    def test_resposta_invalida_ou_dps_diferente_permanece_indeterminada(self):
        def diferente(ambiente, chave, certificado, senha):
            resposta = self.consultar_nfse(ambiente, chave, certificado, senha)
            xml = gzip.decompress(base64.b64decode(resposta["nfseXmlGZipB64"]))
            resposta["nfseXmlGZipB64"] = base64.b64encode(gzip.compress(xml.replace(b"100.00", b"101.00"))).decode()
            return resposta

        with patch.object(nfse_sefin, "enviar_dps_assinada", return_value={}) as enviar, \
             patch.object(nfse_sefin, "obter_chave_dps", return_value="1" * 50):
            with patch.object(nfse_sefin, "obter_nfse", return_value={"nfseXmlGZipB64": "inválido"}):
                resposta = self.client.post(self.url, json=self.opcoes)
                self.assertEqual([n["estado"] for n in resposta.json["notas"]], ["indeterminada", "preparada"])
            with patch.object(nfse_sefin, "obter_chave_dps", return_value="1" * 49 + "1"), \
                 patch.object(nfse_sefin, "obter_nfse", side_effect=diferente):
                resposta = self.client.post(self.url, json={})
                self.assertEqual(resposta.json["notas"][0]["estado"], "indeterminada")
                self.assertIn("dados diferentes", resposta.json["notas"][0]["retorno"])
            enviar.assert_called_once()

    def test_faturamento_alterado_impede_envio_das_dps_restantes(self):
        with patch.object(nfse_sefin, "enviar_dps_assinada", side_effect=nfse_sefin.SefinResultadoIncerto("tempo esgotado")) as enviar, \
             patch.object(nfse_sefin, "obter_chave_dps", return_value="1" * 49 + "1"), \
             patch.object(nfse_sefin, "obter_nfse", side_effect=self.consultar_nfse):
            self.client.post(self.url, json=self.opcoes)
            with app_module.app.app_context():
                item = app_module.db.session.get(app_module.FaturamentoEnvio, self.item_id)
                item.cliente_nome = "Nome alterado"
                app_module.db.session.commit()
            resposta = self.client.post(self.url, json={})
            self.assertEqual(resposta.status_code, 409)
            self.assertIn("mudaram", resposta.json["erro"])
            enviar.assert_called_once()
            with app_module.app.app_context():
                notas = app_module.NfseHomologacao.query.filter_by(faturamento_id=self.item_id).order_by(app_module.NfseHomologacao.id).all()
                self.assertEqual([n.estado for n in notas], ["gerada", "preparada"])

    def test_erro_no_segundo_servico_reverte_todo_o_lote(self):
        with app_module.app.app_context():
            rateio = app_module.db.session.get(app_module.FaturamentoRateioFiscal, self.item_id)
            dados = json.loads(rateio.dados)
            contrato = app_module.db.session.get(app_module.Contrato, self.contrato_id)
            vinculo = sorted(contrato.servicos_fiscais, key=lambda v: v.servico_id)[1]
            fiscal = json.loads(vinculo.dados)
            fiscal["ibs_cbs_cst"] = ""
            vinculo.dados = json.dumps(fiscal)
            dados["itens"][1]["fiscal"] = fiscal
            rateio.dados = json.dumps(dados)
            app_module.db.session.commit()
        with patch.object(nfse_sefin, "enviar_dps_assinada") as enviar:
            resposta = self.client.post(self.url, json=self.opcoes)
            self.assertEqual(resposta.status_code, 400)
            enviar.assert_not_called()
        with app_module.app.app_context():
            self.assertIsNone(app_module.db.session.get(app_module.NfseHomologacaoLote, self.item_id))
            self.assertEqual(app_module.NfseHomologacao.query.filter_by(faturamento_id=self.item_id).count(), 0)
            self.assertIsNone(app_module.NfseDpsSerie.query.filter_by(cnpj="39416796000101", ambiente="homologacao", serie="30").first())

    def test_permissao_e_certificado_invalido(self):
        with patch.object(app_module, "is_owner_user", return_value=False), \
             patch.object(nfse_sefin, "enviar_dps_assinada") as enviar:
            self.assertEqual(self.client.post(self.url, json=self.opcoes).status_code, 403)
            enviar.assert_not_called()
        with app_module.app.app_context():
            fiscal = app_module.db.session.get(app_module.EmpresaFiscal, self.empresa_id)
            fiscal.certificado_cifrado = app_module._nfse_fernet().encrypt(b"certificado invalido")
            app_module.db.session.commit()
        with patch.object(nfse_sefin, "enviar_dps_assinada") as enviar:
            self.assertEqual(self.client.post(self.url, json=self.opcoes).status_code, 400)
            enviar.assert_not_called()
        with app_module.app.app_context():
            self.assertIsNone(app_module.db.session.get(app_module.NfseHomologacaoLote, self.item_id))

    def test_snapshot_desatualizado_e_faturamento_excluido_nao_transmitem(self):
        with app_module.app.app_context():
            item = app_module.db.session.get(app_module.FaturamentoEnvio, self.item_id)
            item.valor = 151.0
            app_module.db.session.commit()
        with patch.object(nfse_sefin, "enviar_dps_assinada") as enviar:
            resposta = self.client.post(self.url, json=self.opcoes)
            self.assertEqual(resposta.status_code, 400)
            self.assertIn("mudaram", resposta.json["erro"])
            with app_module.app.app_context():
                item = app_module.db.session.get(app_module.FaturamentoEnvio, self.item_id)
                item.valor = 150.0
                item.status = "excluido"
                app_module.db.session.commit()
            self.assertEqual(self.client.post(self.url, json=self.opcoes).status_code, 400)
            enviar.assert_not_called()

    def test_solicitacoes_concorrentes_nao_duplicam_envios(self):
        enviando = threading.Event()
        continuar = threading.Event()

        def enviar(*args):
            enviando.set()
            if not continuar.wait(10):
                raise AssertionError("O segundo pedido não terminou.")
            return {}

        def solicitar():
            client = app_module.app.test_client()
            with client.session_transaction() as session:
                session["uid"] = 1
            return client.post(self.url, json=self.opcoes).status_code

        with patch.object(nfse_sefin, "enviar_dps_assinada", side_effect=enviar) as chamadas, \
             patch.object(nfse_sefin, "obter_chave_dps", side_effect=lambda a, m, c, s, n, cert, senha: "1" * 49 + n), \
             patch.object(nfse_sefin, "obter_nfse", side_effect=self.consultar_nfse), \
             ThreadPoolExecutor(max_workers=2) as pool:
            primeiro = pool.submit(solicitar)
            try:
                self.assertTrue(enviando.wait(10))
                segundo = pool.submit(solicitar)
                self.assertIn(segundo.result(timeout=10), (200, 409))
            finally:
                continuar.set()
            self.assertEqual(primeiro.result(timeout=10), 200)
            self.assertEqual(chamadas.call_count, 2)


if __name__ == "__main__":
    unittest.main()

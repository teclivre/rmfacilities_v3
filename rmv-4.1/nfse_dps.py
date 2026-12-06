"""Geração e assinatura de DPS no leiaute nacional 1.01, sem transmissão."""
import os
import re
from functools import lru_cache

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from lxml import etree
import xmlsec

from nfse_sefin import carregar_certificado, identificador_dps


_NS = "http://www.sped.fazenda.gov.br/nfse"
_DS = "http://www.w3.org/2000/09/xmldsig#"
_SCHEMA = os.path.join(os.path.dirname(__file__), "nfse_schemas", "1.01", "DPS_v1.01.xsd")


@lru_cache(maxsize=1)
def _esquema():
    parser = etree.XMLParser(resolve_entities=False, no_network=True)
    return etree.XMLSchema(etree.parse(_SCHEMA, parser))


def _validar(raiz):
    try:
        _esquema().assertValid(raiz)
    except etree.DocumentInvalid as exc:
        erro = exc.error_log.last_error
        mensagem = erro.message if erro is not None else "estrutura inválida"
        raise ValueError(f"DPS não atende ao leiaute nacional 1.01: {mensagem}") from exc


def _adicionar(pai, campos):
    if not isinstance(campos, dict) or not campos:
        raise ValueError("Informe os campos do grupo da DPS.")
    for nome, valor in campos.items():
        if not isinstance(nome, str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9]*", nome):
            raise ValueError("Nome de campo da DPS inválido.")
        valores = valor if isinstance(valor, list) else [valor]
        if not valores:
            raise ValueError(f"Grupo {nome} vazio.")
        for item in valores:
            no = etree.SubElement(pai, f"{{{_NS}}}{nome}")
            if isinstance(item, dict):
                _adicionar(no, item)
            elif isinstance(item, str) and item:
                no.text = item
            else:
                raise ValueError(f"O campo {nome} deve ser informado como texto não vazio.")


def gerar_dps(informacoes):
    """Gera XML sem assinatura a partir dos campos oficiais, na ordem do XSD.

    Todos os valores fiscais são explícitos; não há cálculo ou escolha automática
    de enquadramento tributário. Cada chave do dicionário é um elemento do XSD.
    """
    if not isinstance(informacoes, dict):
        raise ValueError("Informe os dados da DPS.")
    prestador = informacoes.get("prest")
    if not isinstance(prestador, dict) or informacoes.get("tpEmit") != "1":
        raise ValueError("A DPS deve identificar o prestador como emitente.")
    municipio = informacoes.get("cLocEmi")
    cnpj = prestador.get("CNPJ")
    serie = informacoes.get("serie")
    numero = informacoes.get("nDPS")
    identificador = identificador_dps(municipio, cnpj, serie, numero)
    if not 1 <= int(serie) <= 49999:
        raise ValueError("A série para emissão por aplicativo próprio deve estar entre 1 e 49999.")
    raiz = etree.Element(f"{{{_NS}}}DPS", nsmap={None: _NS}, versao="1.01")
    info = etree.SubElement(raiz, f"{{{_NS}}}infDPS", Id=identificador)
    _adicionar(info, informacoes)
    _validar(raiz)
    return etree.tostring(raiz, encoding="UTF-8", xml_declaration=True)


def assinar_dps(xml, certificado, senha):
    """Assina o infDPS com o certificado A1; não envia nem reserva numeração."""
    if not isinstance(xml, bytes) or not xml or len(xml) > 2 * 1024 * 1024:
        raise ValueError("XML da DPS inválido ou maior que 2 MB.")
    parser = etree.XMLParser(resolve_entities=False, no_network=True)
    try:
        raiz = etree.fromstring(xml, parser)
    except etree.XMLSyntaxError as exc:
        raise ValueError("XML da DPS inválido.") from exc
    if raiz.getroottree().docinfo.doctype:
        raise ValueError("A DPS não pode conter declaração DTD.")
    _validar(raiz)
    infos = raiz.findall(f"{{{_NS}}}infDPS")
    if raiz.tag != f"{{{_NS}}}DPS" or len(infos) != 1 or raiz.find(f"{{{_DS}}}Signature") is not None:
        raise ValueError("Informe uma DPS válida ainda não assinada.")
    info = infos[0]
    emissor = info.find(f"{{{_NS}}}prest/{{{_NS}}}CNPJ")
    try:
        identificador = identificador_dps(
            info.findtext(f"{{{_NS}}}cLocEmi"), emissor.text if emissor is not None else None,
            info.findtext(f"{{{_NS}}}serie"), info.findtext(f"{{{_NS}}}nDPS"),
        )
    except ValueError as exc:
        raise ValueError("A identificação da DPS é inválida.") from exc
    if info.get("Id") != identificador or info.findtext(f"{{{_NS}}}tpEmit") != "1":
        raise ValueError("O identificador da DPS não corresponde ao prestador, município, série e número.")
    if not 1 <= int(info.findtext(f"{{{_NS}}}serie")) <= 49999:
        raise ValueError("A série para emissão por aplicativo próprio deve estar entre 1 e 49999.")
    return _assinar_documento(raiz, info, certificado, senha, _validar, "DPS")


def _assinar_documento(raiz, info, certificado, senha, validar, nome):
    identificador = info.get("Id")
    chave, cert, _ = carregar_certificado(certificado, senha)
    if not isinstance(chave, rsa.RSAPrivateKey):
        raise ValueError(f"A assinatura de {nome} exige certificado A1 com chave RSA.")
    assinatura = xmlsec.template.create(
        raiz, xmlsec.Transform.C14N, xmlsec.Transform.RSA_SHA1
    )
    raiz.append(assinatura)
    referencia = xmlsec.template.add_reference(assinatura, xmlsec.Transform.SHA1, uri=f"#{identificador}")
    xmlsec.template.add_transform(referencia, xmlsec.Transform.ENVELOPED)
    xmlsec.template.add_transform(referencia, xmlsec.Transform.C14N)
    info_chave = xmlsec.template.ensure_key_info(assinatura)
    xmlsec.template.x509_data_add_certificate(xmlsec.template.add_x509_data(info_chave))
    chave_xml = xmlsec.Key.from_memory(
        chave.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()),
        xmlsec.KeyFormat.PEM, None,
    )
    chave_xml.load_cert_from_memory(cert.public_bytes(serialization.Encoding.PEM), xmlsec.KeyFormat.CERT_PEM)
    contexto = xmlsec.SignatureContext()
    contexto.register_id(info, "Id")
    contexto.key = chave_xml
    try:
        contexto.sign(assinatura)
    except xmlsec.Error as exc:
        raise ValueError(f"Não foi possível assinar {nome} com o certificado cadastrado.") from exc
    validar(raiz)
    resultado = etree.tostring(raiz, encoding="UTF-8", xml_declaration=True)
    conferida = etree.fromstring(resultado, etree.XMLParser(resolve_entities=False, no_network=True))
    verificador = xmlsec.SignatureContext()
    verificador.register_id(conferida.find(info.tag), "Id")
    verificador.key = xmlsec.Key.from_memory(cert.public_bytes(serialization.Encoding.PEM), xmlsec.KeyFormat.CERT_PEM, None)
    try:
        verificador.verify(conferida.find(f"{{{_DS}}}Signature"))
    except xmlsec.Error as exc:
        raise ValueError(f"A assinatura gerada para {nome} não pôde ser verificada.") from exc
    return resultado


def _verificar_documento(raiz, info, certificado_confiavel):
    """Verifica assinatura com certificado cujo vínculo de confiança foi validado externamente."""
    assinaturas = raiz.findall(f"{{{_DS}}}Signature")
    referencias = raiz.findall(f"{{{_DS}}}Signature/{{{_DS}}}SignedInfo/{{{_DS}}}Reference")
    if len(assinaturas) != 1 or len(referencias) != 1 or referencias[0].get("URI") != f"#{info.get('Id')}":
        raise ValueError("A assinatura não referencia as informações do documento.")
    contexto = xmlsec.SignatureContext()
    contexto.register_id(info, "Id")
    for transformacao in (xmlsec.Transform.ENVELOPED, xmlsec.Transform.C14N, xmlsec.Transform.SHA1, xmlsec.Transform.SHA256):
        contexto.enable_reference_transform(transformacao)
    for transformacao in (xmlsec.Transform.C14N, xmlsec.Transform.RSA_SHA1, xmlsec.Transform.RSA_SHA256):
        contexto.enable_signature_transform(transformacao)
    try:
        contexto.key = xmlsec.Key.from_memory(certificado_confiavel, xmlsec.KeyFormat.CERT_PEM, None)
        contexto.verify(assinaturas[0])
    except (xmlsec.Error, ValueError) as exc:
        raise ValueError("Não foi possível verificar a assinatura com o certificado confiável.") from exc

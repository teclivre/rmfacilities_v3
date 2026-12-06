"""Preparação e conferência de eventos de cancelamento NFS-e."""
import base64
import gzip
import io
import os
import re
import zlib
from functools import lru_cache

from lxml import etree
from nfse_dps import _adicionar, _assinar_documento, _verificar_documento
from nfse_sefin import SefinResultadoIncerto


_NS = "http://www.sped.fazenda.gov.br/nfse"
_DS = "http://www.w3.org/2000/09/xmldsig#"
_SCHEMA = os.path.join(os.path.dirname(__file__), "nfse_schemas", "1.01", "pedRegEvento_v1.01.xsd")
_SCHEMA_EVENTO = os.path.join(os.path.dirname(__file__), "nfse_schemas", "1.01", "evento_v1.01.xsd")


@lru_cache(maxsize=1)
def _esquema():
    return etree.XMLSchema(etree.parse(_SCHEMA, etree.XMLParser(resolve_entities=False, no_network=True)))


def _validar(raiz):
    try:
        _esquema().assertValid(raiz)
    except etree.DocumentInvalid as exc:
        erro = exc.error_log.last_error
        mensagem = erro.message if erro is not None else "estrutura inválida"
        raise ValueError(f"Pedido de cancelamento não atende ao leiaute nacional 1.01: {mensagem}") from exc


def gerar_pedido_cancelamento(ambiente, chave, cnpj_autor, data_hora, codigo_motivo, motivo):
    """Gera solicitação de evento 101101; não cancela a nota."""
    if ambiente not in ("homologacao", "producao"):
        raise ValueError("Informe o ambiente da NFS-e.")
    if not isinstance(chave, str) or not re.fullmatch(r"[0-9]{50}", chave):
        raise ValueError("Informe a chave de acesso da NFS-e com 50 dígitos.")
    if not isinstance(cnpj_autor, str) or not re.fullmatch(r"[0-9]{14}", cnpj_autor):
        raise ValueError("Informe o CNPJ do autor do pedido de cancelamento.")
    if codigo_motivo not in ("1", "2", "9"):
        raise ValueError("Informe um código de justificativa de cancelamento válido.")
    if not isinstance(motivo, str) or not 15 <= len(motivo.strip()) <= 255:
        raise ValueError("Informe o motivo real do cancelamento com 15 a 255 caracteres.")
    raiz = etree.Element(f"{{{_NS}}}pedRegEvento", nsmap={None: _NS}, versao="1.01")
    info = etree.SubElement(raiz, f"{{{_NS}}}infPedReg", Id=f"PRE{chave}101101")
    _adicionar(info, {
        "tpAmb": "1" if ambiente == "producao" else "2",
        "verAplic": "RMFacilities", "dhEvento": data_hora, "CNPJAutor": cnpj_autor,
        "chNFSe": chave, "e101101": {
            "xDesc": "Cancelamento de NFS-e", "cMotivo": codigo_motivo, "xMotivo": motivo.strip(),
        },
    })
    _validar(raiz)
    return etree.tostring(raiz, encoding="UTF-8", xml_declaration=True)


def assinar_pedido_cancelamento(xml, certificado, senha):
    """Valida e assina o pedido de cancelamento, sem transmiti-lo."""
    if not isinstance(xml, bytes) or not xml or len(xml) > 2 * 1024 * 1024:
        raise ValueError("XML do pedido de cancelamento inválido ou maior que 2 MB.")
    try:
        raiz = etree.fromstring(xml, etree.XMLParser(resolve_entities=False, no_network=True))
    except etree.XMLSyntaxError as exc:
        raise ValueError("XML do pedido de cancelamento inválido.") from exc
    if raiz.getroottree().docinfo.doctype:
        raise ValueError("O pedido de cancelamento não pode conter declaração DTD.")
    _validar(raiz)
    infos = raiz.findall(f"{{{_NS}}}infPedReg")
    if raiz.tag != f"{{{_NS}}}pedRegEvento" or len(infos) != 1 or raiz.find(f"{{{_DS}}}Signature") is not None:
        raise ValueError("Informe um pedido de cancelamento válido ainda não assinado.")
    info = infos[0]
    chave = info.findtext(f"{{{_NS}}}chNFSe")
    if not chave or info.get("Id") != f"PRE{chave}101101" or info.find(f"{{{_NS}}}e101101") is None:
        raise ValueError("O identificador do pedido não corresponde à nota e ao cancelamento.")
    return _assinar_documento(raiz, info, certificado, senha, _validar, "o pedido de cancelamento")


@lru_cache(maxsize=1)
def _esquema_evento():
    return etree.XMLSchema(etree.parse(_SCHEMA_EVENTO, etree.XMLParser(resolve_entities=False, no_network=True)))


def conferir_evento_cancelamento(resposta, ambiente, chave, pedido_assinado, certificado_confiavel):
    """Confere o XML e a assinatura contra certificado já validado externamente.

    Não constrói cadeia ICP-Brasil nem verifica revogação do certificado.
    """
    if ambiente not in ("homologacao", "producao") or not isinstance(chave, str) or not re.fullmatch(r"[0-9]{50}", chave):
        raise ValueError("Ambiente ou chave da NFS-e inválidos.")
    if not isinstance(pedido_assinado, bytes) or not pedido_assinado or len(pedido_assinado) > 2 * 1024 * 1024:
        raise ValueError("Pedido de cancelamento inválido.")
    if not isinstance(certificado_confiavel, bytes) or not certificado_confiavel:
        raise ValueError("Informe o certificado confiável do assinante do evento.")
    compactado = resposta.get("eventoXmlGZipB64") if isinstance(resposta, dict) else None
    try:
        if not isinstance(compactado, str) or len(compactado) > 10 * 1024 * 1024:
            raise ValueError
        binario = base64.b64decode(compactado, validate=True)
        with gzip.GzipFile(fileobj=io.BytesIO(binario)) as arquivo:
            xml = arquivo.read(2 * 1024 * 1024 + 1)
        if not xml or len(xml) > 2 * 1024 * 1024:
            raise ValueError
        parser = etree.XMLParser(resolve_entities=False, no_network=True)
        raiz = etree.fromstring(xml, parser)
        original = etree.fromstring(pedido_assinado, parser)
        if raiz.getroottree().docinfo.doctype or original.getroottree().docinfo.doctype:
            raise ValueError
        _esquema_evento().assertValid(raiz)
        _esquema().assertValid(original)
    except (ValueError, TypeError, OSError, EOFError, zlib.error, etree.XMLSyntaxError, etree.DocumentInvalid) as exc:
        raise SefinResultadoIncerto("A SEFIN não retornou um comprovante de cancelamento válido.") from exc

    ns = f"{{{_NS}}}"
    ds = f"{{{_DS}}}"
    info = raiz.find(f"{ns}infEvento")
    pedido = info.find(f"{ns}pedRegEvento/{ns}infPedReg")
    original_info = original.find(f"{ns}infPedReg")
    identificador = f"EVT{chave}101101001"
    referencia_original = original.findall(f"{ds}Signature/{ds}SignedInfo/{ds}Reference")
    if (info.get("Id") != identificador or info.findtext(f"{ns}ambGer") != "2"
            or info.findtext(f"{ns}nSeqEvento") not in ("1", "01", "001")
            or pedido is None or original_info is None
            or pedido.get("Id") != f"PRE{chave}101101"
            or pedido.findtext(f"{ns}chNFSe") != chave
            or pedido.findtext(f"{ns}tpAmb") != ("1" if ambiente == "producao" else "2")
            or pedido.find(f"{ns}e101101") is None
            or len(referencia_original) != 1 or referencia_original[0].get("URI") != f"#PRE{chave}101101"):
        raise SefinResultadoIncerto("O evento retornado não corresponde à nota ou ao pedido de cancelamento.")

    def estrutura(no):
        return (no.tag, sorted(no.attrib.items()), (no.text or "").strip(), [estrutura(filho) for filho in no])

    if estrutura(pedido) != estrutura(original_info):
        raise SefinResultadoIncerto("O evento retornado contém um pedido de cancelamento diferente.")
    try:
        _verificar_documento(raiz, info, certificado_confiavel)
    except ValueError as exc:
        raise SefinResultadoIncerto("Não foi possível verificar a assinatura do evento com o certificado confiável.") from exc
    return xml

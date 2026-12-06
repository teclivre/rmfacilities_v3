"""Preparação de pedido de cancelamento NFS-e, sem transmissão."""
import os
import re
from functools import lru_cache

from lxml import etree

from nfse_dps import _adicionar, _assinar_documento


_NS = "http://www.sped.fazenda.gov.br/nfse"
_DS = "http://www.w3.org/2000/09/xmldsig#"
_SCHEMA = os.path.join(os.path.dirname(__file__), "nfse_schemas", "1.01", "pedRegEvento_v1.01.xsd")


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

"""Comunicação com a SEFIN Nacional usando certificado A1."""
import base64
import gzip
import io
import json
import os
import re
import ssl
import tempfile
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
import zlib
from datetime import datetime, timezone
from functools import lru_cache

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.serialization import pkcs12
from lxml import etree


_BASES = {
    "homologacao": "https://sefin.producaorestrita.nfse.gov.br/SefinNacional",
    "producao": "https://sefin.nfse.gov.br/SefinNacional",
}


class SefinErro(Exception):
    pass


class SefinResultadoIncerto(SefinErro):
    """A solicitação pode ter sido processada; consulte antes de repetir."""


class SefinRejeicao(SefinErro):
    def __init__(self, http_status, erros):
        self.http_status = http_status
        self.erros = erros
        super().__init__("A SEFIN rejeitou a solicitação.")


class _SemRedirecionamento(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def identificador_dps(municipio, cnpj, serie, numero):
    if not isinstance(municipio, str) or not re.fullmatch(r"[0-9]{7}", municipio):
        raise ValueError("Informe o município emissor com sete dígitos.")
    if not isinstance(cnpj, str) or not re.fullmatch(r"[0-9]{14}", cnpj):
        raise ValueError("Informe o CNPJ da empresa com 14 dígitos.")
    if not isinstance(serie, str) or not re.fullmatch(r"[0-9]{1,5}", serie):
        raise ValueError("Informe a série da DPS com até cinco dígitos.")
    if not isinstance(numero, str) or not re.fullmatch(r"[0-9]{1,15}", numero) or int(numero) == 0:
        raise ValueError("Informe um número de DPS entre 1 e 999999999999999.")
    return f"DPS{municipio}2{cnpj}{int(serie):05d}{int(numero):015d}"


def carregar_certificado(certificado, senha):
    try:
        chave, cert, cadeia = pkcs12.load_key_and_certificates(
            certificado, senha.encode("utf-8") if senha else None
        )
    except (ValueError, TypeError) as exc:
        raise SefinErro("O certificado cadastrado ou sua senha não puderam ser lidos.") from exc
    if not chave or not cert:
        raise SefinErro("O certificado cadastrado não contém chave privada.")
    agora = datetime.now(timezone.utc)
    if not cert.not_valid_before_utc <= agora <= cert.not_valid_after_utc:
        raise SefinErro("O certificado cadastrado está fora do período de validade.")
    return chave, cert, cadeia


def _cliente_mtls(certificado, senha):
    chave, cert, cadeia = carregar_certificado(certificado, senha)
    contexto = ssl.create_default_context()
    with tempfile.TemporaryDirectory(prefix="nfse-mtls-") as pasta:
        caminho = os.path.join(pasta, "certificado.pem")
        with open(caminho, "xb") as arquivo:
            os.fchmod(arquivo.fileno(), 0o600)
            arquivo.write(cert.public_bytes(serialization.Encoding.PEM))
            for intermediario in cadeia or ():
                arquivo.write(intermediario.public_bytes(serialization.Encoding.PEM))
            arquivo.write(chave.private_bytes(
                serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            ))
        try:
            contexto.load_cert_chain(caminho)
        except ssl.SSLError as exc:
            raise SefinErro("Não foi possível preparar o certificado para a conexão segura.") from exc

    return urllib.request.build_opener(
        _SemRedirecionamento(), urllib.request.HTTPSHandler(context=contexto)
    )


def _base(ambiente):
    base = _BASES.get(ambiente)
    if not base:
        raise ValueError("Ambiente NFS-e inválido.")
    return base


def consultar_dps(ambiente, municipio, cnpj, serie, numero, certificado, senha):
    base = _base(ambiente)
    identificador = identificador_dps(municipio, cnpj, serie, numero)
    cliente = _cliente_mtls(certificado, senha)
    req = urllib.request.Request(f"{base}/dps/{identificador}", method="HEAD")
    try:
        with cliente.open(req, timeout=20) as resposta:
            status = resposta.status
    except urllib.error.HTTPError as exc:
        status = exc.code
        exc.close()
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise SefinErro("Não foi possível estabelecer conexão segura com a SEFIN.") from exc
    if status == 200:
        return {"situacao": "encontrada", "http_status": status}
    if status == 404:
        return {"situacao": "http_404", "http_status": status}
    raise SefinErro(f"A SEFIN não concluiu a consulta (HTTP {status}).")


def _requisicao_json(cliente, url, method, dados=None):
    corpo = json.dumps(dados).encode("utf-8") if dados is not None else None
    requisicao = urllib.request.Request(
        url, data=corpo, method=method,
        headers={"Accept": "application/json", **({"Content-Type": "application/json"} if corpo else {})},
    )
    try:
        with cliente.open(requisicao, timeout=30) as resposta:
            status, conteudo = resposta.status, resposta.read(10 * 1024 * 1024 + 1)
    except urllib.error.HTTPError as exc:
        status = exc.code
        try:
            conteudo = exc.read(10 * 1024 * 1024 + 1)
        finally:
            exc.close()
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise SefinResultadoIncerto(
            "A SEFIN não respondeu. O resultado é incerto; consulte a DPS antes de tentar novamente."
        ) from exc
    if len(conteudo) > 10 * 1024 * 1024:
        raise SefinResultadoIncerto("A resposta da SEFIN excede o tamanho permitido; consulte a DPS.")
    try:
        resultado = json.loads(conteudo)
    except (ValueError, UnicodeDecodeError) as exc:
        raise SefinResultadoIncerto(
            f"A SEFIN retornou uma resposta inválida (HTTP {status}); consulte a DPS."
        ) from exc
    if not isinstance(resultado, dict):
        raise SefinResultadoIncerto(f"A resposta da SEFIN é inválida (HTTP {status}); consulte a DPS.")
    if 200 <= status < 300:
        return resultado
    erros = resultado.get("erros")
    if method == "POST" and status in (400, 422) and isinstance(erros, list) and erros:
        raise SefinRejeicao(status, erros)
    erro = resultado.get("erro")
    if method == "POST" and status in (400, 422) and isinstance(erro, dict) and erro:
        raise SefinRejeicao(status, [erro])
    raise SefinResultadoIncerto(f"A SEFIN não confirmou o resultado (HTTP {status}); consulte a DPS.")


def enviar_dps_assinada(ambiente, xml, certificado, senha):
    """Envia XML já assinado; a resposta exige validação independente antes do uso."""
    base = _base(ambiente)
    if not isinstance(xml, bytes) or not xml or len(xml) > 2 * 1024 * 1024:
        raise ValueError("O XML assinado da DPS é inválido ou excede o tamanho permitido.")
    try:
        raiz = ET.fromstring(xml)
    except ET.ParseError as exc:
        raise ValueError("O XML da DPS não pôde ser lido.") from exc
    ns = "{http://www.sped.fazenda.gov.br/nfse}"
    ds = "{http://www.w3.org/2000/09/xmldsig#}"
    infos = raiz.findall(f"{ns}infDPS")
    assinaturas = raiz.findall(f"{ds}Signature")
    if raiz.tag != f"{ns}DPS" or len(infos) != 1 or len(assinaturas) != 1:
        raise ValueError("A DPS precisa conter uma identificação e uma assinatura digital.")
    identificador = infos[0].get("Id", "")
    referencias = assinaturas[0].findall(f"{ds}SignedInfo/{ds}Reference")
    if not re.fullmatch(r"DPS[0-9]{42}", identificador) or len(referencias) != 1 or referencias[0].get("URI") != f"#{identificador}":
        raise ValueError("A assinatura deve referenciar o identificador da DPS.")
    payload = {"dpsXmlGZipB64": base64.b64encode(gzip.compress(xml)).decode("ascii")}
    return _requisicao_json(_cliente_mtls(certificado, senha), f"{base}/nfse", "POST", payload)


def obter_chave_dps(ambiente, municipio, cnpj, serie, numero, certificado, senha):
    base = _base(ambiente)
    identificador = identificador_dps(municipio, cnpj, serie, numero)
    resposta = _requisicao_json(
        _cliente_mtls(certificado, senha), f"{base}/dps/{identificador}", "GET"
    )
    chave = resposta.get("chaveAcesso")
    if (not isinstance(chave, str) or not re.fullmatch(r"[0-9]{50}", chave)
            or resposta.get("idDps") != identificador
            or resposta.get("tipoAmbiente") != (1 if ambiente == "producao" else 2)):
        raise SefinResultadoIncerto("A consulta da DPS não retornou identificação, ambiente e chave válidos.")
    return chave


def obter_nfse(ambiente, chave, certificado, senha):
    base = _base(ambiente)
    if not isinstance(chave, str) or not re.fullmatch(r"[0-9]{50}", chave):
        raise ValueError("A chave de acesso da NFS-e deve ter 50 dígitos.")
    resposta = _requisicao_json(
        _cliente_mtls(certificado, senha), f"{base}/nfse/{chave}", "GET"
    )
    if (resposta.get("chaveAcesso") != chave
            or resposta.get("tipoAmbiente") != (1 if ambiente == "producao" else 2)):
        raise SefinResultadoIncerto("A consulta retornou chave ou ambiente diferente da NFS-e solicitada.")
    return resposta


def enviar_pedido_cancelamento(ambiente, chave, xml, certificado, senha):
    """Envia um pedido já assinado; a resposta não comprova cancelamento."""
    base = _base(ambiente)
    if not isinstance(chave, str) or not re.fullmatch(r"[0-9]{50}", chave):
        raise ValueError("A chave de acesso da NFS-e deve ter 50 dígitos.")
    if not isinstance(xml, bytes) or not xml or len(xml) > 2 * 1024 * 1024:
        raise ValueError("O XML do pedido de cancelamento é inválido ou excede o tamanho permitido.")
    try:
        raiz = ET.fromstring(xml)
    except ET.ParseError as exc:
        raise ValueError("O XML do pedido de cancelamento não pôde ser lido.") from exc
    ns = "{http://www.sped.fazenda.gov.br/nfse}"
    ds = "{http://www.w3.org/2000/09/xmldsig#}"
    infos = raiz.findall(f"{ns}infPedReg")
    assinaturas = raiz.findall(f"{ds}Signature")
    identificador = f"PRE{chave}101101"
    if (raiz.tag != f"{ns}pedRegEvento" or len(infos) != 1 or len(assinaturas) != 1
            or infos[0].get("Id") != identificador or infos[0].findtext(f"{ns}chNFSe") != chave
            or infos[0].findtext(f"{ns}tpAmb") != ("1" if ambiente == "producao" else "2")
            or infos[0].find(f"{ns}e101101") is None):
        raise ValueError("O pedido deve corresponder à nota, ao ambiente e ao cancelamento.")
    referencias = assinaturas[0].findall(f"{ds}SignedInfo/{ds}Reference")
    if len(referencias) != 1 or referencias[0].get("URI") != f"#{identificador}":
        raise ValueError("A assinatura deve referenciar o pedido de cancelamento.")
    payload = {"pedidoRegistroEventoXmlGZipB64": base64.b64encode(gzip.compress(xml)).decode("ascii")}
    return _requisicao_json(_cliente_mtls(certificado, senha), f"{base}/nfse/{chave}/eventos", "POST", payload)


def obter_evento_cancelamento(ambiente, chave, certificado, senha):
    """Consulta o evento de cancelamento; a resposta exige validação independente."""
    base = _base(ambiente)
    if not isinstance(chave, str) or not re.fullmatch(r"[0-9]{50}", chave):
        raise ValueError("A chave de acesso da NFS-e deve ter 50 dígitos.")
    return _requisicao_json(
        _cliente_mtls(certificado, senha), f"{base}/nfse/{chave}/eventos/101101/1", "GET"
    )


def extrair_nfse_gerada(resposta, identificador, chave, dps_assinada=None):
    """Confere identidade e status do XML, sem verificar eventos ou assinatura."""
    if not isinstance(identificador, str) or not re.fullmatch(r"DPS[0-9]{42}", identificador):
        raise ValueError("Identificador de DPS inválido.")
    if not isinstance(chave, str) or not re.fullmatch(r"[0-9]{50}", chave):
        raise ValueError("A chave de acesso da NFS-e deve ter 50 dígitos.")
    compactado = resposta.get("nfseXmlGZipB64") if isinstance(resposta, dict) else None
    try:
        if not isinstance(compactado, str) or len(compactado) > 10 * 1024 * 1024:
            raise ValueError
        binario = base64.b64decode(compactado, validate=True)
        with gzip.GzipFile(fileobj=io.BytesIO(binario)) as arquivo:
            xml = arquivo.read(2 * 1024 * 1024 + 1)
        if len(xml) > 2 * 1024 * 1024:
            raise ValueError
        raiz = ET.fromstring(xml)
    except (ValueError, TypeError, OSError, EOFError, zlib.error, ET.ParseError) as exc:
        raise SefinResultadoIncerto("A SEFIN não retornou um XML de NFS-e válido.") from exc
    ns = "{http://www.sped.fazenda.gov.br/nfse}"
    informacoes = raiz.findall(f"{ns}infNFSe")
    if raiz.tag != f"{ns}NFSe" or len(informacoes) != 1:
        raise SefinResultadoIncerto("A resposta não contém uma NFS-e identificável.")
    info = informacoes[0]
    dps = info.findall(f"{ns}DPS/{ns}infDPS")
    status = info.findall(f"{ns}cStat")
    if (info.get("Id") != f"NFS{chave}" or len(dps) != 1 or dps[0].get("Id") != identificador
            or len(status) != 1 or status[0].text not in {"100", "102", "103", "107"}):
        raise SefinResultadoIncerto("A NFS-e retornada não corresponde à DPS e à chave informadas.")
    if dps_assinada is not None:
        try:
            original = ET.fromstring(dps_assinada).find(f"{ns}infDPS")
        except ET.ParseError as exc:
            raise SefinResultadoIncerto("A DPS enviada não pôde ser conferida.") from exc

        def estrutura(no):
            return (no.tag, sorted(no.attrib.items()), (no.text or "").strip(), [estrutura(filho) for filho in no])

        if original is None or estrutura(original) != estrutura(dps[0]):
            raise SefinResultadoIncerto("A NFS-e encontrada tem dados diferentes da DPS enviada; solicite conferência.")
    return {"xml": xml, "situacao": "gerada_sem_verificacao_de_eventos", "codigo": status[0].text}


@lru_cache(maxsize=1)
def _esquema_nfse():
    caminho = os.path.join(os.path.dirname(__file__), "nfse_schemas", "1.01", "NFSe_v1.01.xsd")
    return etree.XMLSchema(etree.parse(caminho, etree.XMLParser(resolve_entities=False, no_network=True)))


def conferir_assinatura_nfse(resposta, ambiente, identificador, chave, dps_assinada, certificado_confiavel):
    """Confere estrutura e assinatura com certificado já validado externamente.

    Não verifica cadeia ICP-Brasil, revogação nem eventos da NFS-e.
    """
    from nfse_dps import _verificar_documento

    if ambiente not in ("homologacao", "producao"):
        raise ValueError("Ambiente NFS-e inválido.")
    if not isinstance(dps_assinada, bytes) or not dps_assinada:
        raise ValueError("Informe a DPS assinada enviada.")
    if not isinstance(certificado_confiavel, bytes) or not certificado_confiavel:
        raise ValueError("Informe o certificado confiável do assinante da NFS-e.")
    if (not isinstance(resposta, dict) or resposta.get("chaveAcesso") != chave
            or resposta.get("tipoAmbiente") != (1 if ambiente == "producao" else 2)):
        raise SefinResultadoIncerto("A consulta retornou chave ou ambiente diferente da NFS-e solicitada.")
    resultado = extrair_nfse_gerada(resposta, identificador, chave, dps_assinada)
    try:
        raiz = etree.fromstring(resultado["xml"], etree.XMLParser(resolve_entities=False, no_network=True))
        if raiz.getroottree().docinfo.doctype:
            raise ValueError
        _esquema_nfse().assertValid(raiz)
    except (ValueError, etree.XMLSyntaxError, etree.DocumentInvalid) as exc:
        raise SefinResultadoIncerto("A NFS-e retornada não atende ao leiaute nacional.") from exc
    ns = "{http://www.sped.fazenda.gov.br/nfse}"
    info = raiz.find(f"{ns}infNFSe")
    if (info.findtext(f"{ns}ambGer") != "2"
            or info.findtext(f"{ns}DPS/{ns}infDPS/{ns}tpAmb") != ("1" if ambiente == "producao" else "2")):
        raise SefinResultadoIncerto("A NFS-e retornada não corresponde ao ambiente ou ao emissor esperado.")
    try:
        _verificar_documento(raiz, info, certificado_confiavel)
    except ValueError as exc:
        raise SefinResultadoIncerto("Não foi possível verificar a assinatura da NFS-e com o certificado confiável.") from exc
    return resultado

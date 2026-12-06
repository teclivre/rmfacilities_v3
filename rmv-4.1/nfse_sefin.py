"""Consulta de DPS na SEFIN Nacional, sem emissão de documentos."""
import os
import re
import ssl
import tempfile
import urllib.error
import urllib.request
from datetime import datetime, timezone

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.serialization import pkcs12


_BASES = {
    "homologacao": "https://sefin.producaorestrita.nfse.gov.br/SefinNacional",
    "producao": "https://sefin.nfse.gov.br/SefinNacional",
}


class SefinErro(Exception):
    pass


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


def consultar_dps(ambiente, municipio, cnpj, serie, numero, certificado, senha):
    base = _BASES.get(ambiente)
    if not base:
        raise ValueError("Ambiente NFS-e inválido.")
    identificador = identificador_dps(municipio, cnpj, serie, numero)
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

    req = urllib.request.Request(f"{base}/dps/{identificador}", method="HEAD")
    cliente = urllib.request.build_opener(
        _SemRedirecionamento(), urllib.request.HTTPSHandler(context=contexto)
    )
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

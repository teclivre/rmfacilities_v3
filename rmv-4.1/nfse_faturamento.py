"""Preparação explícita dos dados fiscais de uma DPS de homologação."""
import re
from datetime import date
from decimal import Decimal, InvalidOperation


def _decimal(valor, campo, maximo=None):
    try:
        numero = Decimal(str(valor))
        if (not numero.is_finite() or numero < 0 or numero != numero.quantize(Decimal("0.01"))
                or (maximo is not None and numero > maximo)):
            raise ValueError
    except (ValueError, InvalidOperation):
        raise ValueError(f"{campo}: informe um valor válido com até duas casas decimais.") from None
    return f"{numero:.2f}"


def dados_dps_homologacao(empresa, fiscal_empresa, fatura, servico, opcoes, numero, emitida_em):
    """Monta somente operações nacionais simples; casos não suportados são recusados."""
    fiscal = servico["fiscal"]
    if not isinstance(opcoes, dict):
        raise ValueError("Informe os dados fiscais necessários para homologação.")
    municipio = opcoes.get("municipio_prestacao", "")
    if not isinstance(municipio, str) or not re.fullmatch(r"[0-9]{7}", municipio):
        raise ValueError("Informe o município de prestação com sete dígitos IBGE.")
    competencia = opcoes.get("data_competencia", "")
    try:
        if not isinstance(competencia, str) or date.fromisoformat(competencia).isoformat() != competencia:
            raise ValueError
    except ValueError:
        raise ValueError("Informe a data de competência do serviço.") from None
    if not fatura.get("competencia") or competencia[:7] != fatura["competencia"]:
        raise ValueError("A data de competência deve pertencer ao mês do faturamento.")
    if fiscal_empresa.get("ambiente") != "homologacao":
        raise ValueError("O teste só está disponível no ambiente de homologação.")
    if not fiscal_empresa.get("simples_nacional"):
        raise ValueError("Informe a opção do Simples Nacional nos dados fiscais da empresa.")
    if fiscal_empresa["simples_nacional"] == "3" and not fiscal_empresa.get("apuracao_simples"):
        raise ValueError("Informe o regime de apuração do Simples Nacional.")
    tributacao = {
        "exigivel": "1", "nao_incidencia": "4",
        "suspensa_judicial": "1", "suspensa_administrativa": "1",
    }.get(fiscal.get("exigibilidade"))
    if not tributacao:
        raise ValueError("Este teste ainda não suporta a exigibilidade fiscal configurada para o serviço.")
    if fiscal.get("iss_responsavel") not in ("nenhum", "tomador"):
        raise ValueError("Este teste ainda não suporta retenção por intermediário.")
    if Decimal(str(fiscal.get("deducoes", "0"))) != 0:
        raise ValueError("Este teste ainda não suporta deduções fiscais.")
    if fiscal.get("regra_limite_retencao", "nenhuma") != "nenhuma":
        raise ValueError("Este teste ainda não suporta regras de limite de retenção.")
    for tributo in ("pis", "cofins", "csll", "irrf", "inss"):
        if fiscal.get(f"{tributo}_retido") or Decimal(str(fiscal.get(f"{tributo}_aliquota", "0"))) != 0:
            raise ValueError(f"Este teste ainda não suporta a configuração de {tributo.upper()}.")
    if any(Decimal(str(fiscal.get(campo, "0"))) != 0 for campo in ("ibs_estadual", "ibs_municipal", "cbs")):
        raise ValueError("Este teste ainda não suporta alíquotas próprias de IBS/CBS.")
    documento = re.sub(r"[^0-9]", "", fatura.get("cliente_cnpj") or "")
    if len(documento) not in (11, 14) or not (fatura.get("cliente_nome") or "").strip():
        raise ValueError("Informe nome e CPF/CNPJ do tomador no faturamento.")
    prestador = {"CNPJ": empresa["cnpj"]}
    if fiscal_empresa.get("inscricao_municipal"):
        prestador["IM"] = fiscal_empresa["inscricao_municipal"]
    regime = {"opSimpNac": fiscal_empresa["simples_nacional"]}
    if fiscal_empresa.get("apuracao_simples"):
        regime["regApTribSN"] = fiscal_empresa["apuracao_simples"]
    regime["regEspTrib"] = fiscal_empresa["regime_especial"]
    prestador["regTrib"] = regime
    codigo = fiscal["tributacao_nacional"]
    descricao = fiscal["descricao"].replace("{mes_referencia}", fatura["competencia"]).replace(
        "{contrato_numero}", fatura.get("contrato_numero") or ""
    ).strip()
    cserv = {"cTribNac": codigo}
    if fiscal.get("tributacao_municipal"):
        cserv["cTribMun"] = fiscal["tributacao_municipal"]
    cserv["xDescServ"] = descricao
    if fiscal.get("nbs"):
        cserv["cNBS"] = fiscal["nbs"]
    iss = {"tribISSQN": tributacao}
    if fiscal["exigibilidade"].startswith("suspensa_"):
        processo = fiscal.get("processo_suspensao", "")
        if not re.fullmatch(r"[0-9]{30}", processo):
            raise ValueError("O processo de suspensão deve conter 30 dígitos.")
        iss["exigSusp"] = {
            "tpSusp": "1" if fiscal["exigibilidade"] == "suspensa_judicial" else "2",
            "nProcesso": processo,
        }
    iss["tpRetISSQN"] = "2" if fiscal["iss_responsavel"] == "tomador" else "1"
    aliquota = _decimal(fiscal.get("iss_aliquota"), "Alíquota ISS", Decimal("9.99"))
    if Decimal(aliquota):
        iss["pAliq"] = aliquota
    tipo_total = opcoes.get("tipo_total_tributos")
    if tipo_total == "nao_informar":
        total = {"indTotTrib": "0"}
    elif tipo_total == "percentuais":
        total = {"pTotTrib": {
            f"pTotTrib{rotulo}": _decimal(fiscal.get(campo), campo, Decimal("100"))
            for campo, rotulo in (("ibpt_federal", "Fed"), ("ibpt_estadual", "Est"), ("ibpt_municipal", "Mun"))
        }}
    else:
        raise ValueError("Selecione como informar os tributos aproximados; confirme a opção com o contador.")
    valores = {"vServPrest": {"vServ": _decimal(servico["valor"], "Valor do serviço")}}
    desconto = _decimal(servico["desconto"], "Desconto")
    if Decimal(desconto):
        valores["vDescCondIncond"] = {"vDescIncond": desconto}
    valores["trib"] = {"tribMun": iss, "totTrib": total}
    dados = {
        "tpAmb": "2", "dhEmi": emitida_em, "verAplic": "RMFacilities",
        "serie": fiscal_empresa["serie"], "nDPS": str(numero), "dCompet": competencia,
        "tpEmit": "1", "cLocEmi": fiscal_empresa["municipio_ibge"], "prest": prestador,
        "toma": {"CNPJ" if len(documento) == 14 else "CPF": documento, "xNome": fatura["cliente_nome"].strip()},
        "serv": {"locPrest": {"cLocPrestacao": municipio}, "cServ": cserv}, "valores": valores,
    }
    cst, classificacao = fiscal.get("ibs_cbs_cst"), fiscal.get("ibs_cbs_classificacao")
    if cst or classificacao:
        operacao = opcoes.get("ibs_codigo_operacao", "")
        if not cst or not classificacao or not isinstance(operacao, str) or not re.fullmatch(r"[0-9]{6}", operacao):
            raise ValueError("Informe CST, classificação e código de operação IBS/CBS.")
        if opcoes.get("ibs_finalidade") != "0" or opcoes.get("ibs_destinatario") != "0":
            raise ValueError("Este teste somente suporta emissão normal com o tomador como destinatário de IBS/CBS.")
        dados["IBSCBS"] = {
            "finNFSe": opcoes["ibs_finalidade"], "cIndOp": operacao, "indDest": opcoes["ibs_destinatario"],
            "valores": {"trib": {"gIBSCBS": {"CST": cst, "cClassTrib": classificacao}}},
        }
    else:
        raise ValueError("Informe CST e classificação IBS/CBS no serviço fiscal antes do teste.")
    return dados

"""Validação dos parâmetros fiscais informados no catálogo de serviços."""
import re
from decimal import Decimal, InvalidOperation


TRIBUTOS = ("iss", "pis", "cofins", "csll", "irrf", "inss")
PERCENTUAIS = tuple(f"{nome}_aliquota" for nome in TRIBUTOS) + (
    "ibs_estadual", "ibs_municipal", "cbs",
    "ibpt_federal", "ibpt_estadual", "ibpt_municipal",
)


def _decimal(value, name, maximum=None):
    if isinstance(value, bool):
        raise ValueError(f"{name}: informe um número válido.")
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise ValueError(f"{name}: informe um número válido.") from None
    if not amount.is_finite() or amount < 0 or (maximum is not None and amount > maximum):
        raise ValueError(f"{name}: valor fora do intervalo permitido.")
    if amount.as_tuple().exponent < -4:
        raise ValueError(f"{name}: use no máximo quatro casas decimais.")
    return format(amount, "f")


def validar_servico(dados):
    if not isinstance(dados, dict):
        raise ValueError("Dados do serviço inválidos.")
    resultado = {}
    for campo, limite, obrigatorio in (
        ("codigo", 40, True), ("descricao", 2000, True),
        ("tributacao_nacional", 6, True), ("tributacao_municipal", 20, False),
        ("nbs", 9, False), ("cnae", 7, False), ("processo_suspensao", 30, False),
        ("ibs_cbs_cst", 3, False), ("ibs_cbs_classificacao", 6, False),
    ):
        valor = dados.get(campo, "")
        if not isinstance(valor, str):
            raise ValueError(f"{campo}: informe um texto válido.")
        valor = valor.strip()
        if len(valor) > limite or (obrigatorio and not valor):
            raise ValueError(f"{campo}: campo obrigatório ou tamanho inválido.")
        resultado[campo] = valor
    for campo, tamanho in (("tributacao_nacional", 6), ("nbs", 9), ("cnae", 7),
                           ("ibs_cbs_cst", 3), ("ibs_cbs_classificacao", 6)):
        if resultado[campo] and not re.fullmatch(rf"[0-9]{{{tamanho}}}", resultado[campo]):
            raise ValueError(f"{campo}: informe {tamanho} dígitos.")
    exigibilidade = dados.get("exigibilidade")
    if exigibilidade not in ("exigivel", "nao_incidencia", "isencao", "exportacao",
                             "imunidade", "suspensa_judicial", "suspensa_administrativa"):
        raise ValueError("Exigibilidade do ISS inválida.")
    if exigibilidade.startswith("suspensa_") and not resultado["processo_suspensao"]:
        raise ValueError("Informe o processo de suspensão da exigibilidade.")
    resultado["exigibilidade"] = exigibilidade
    retencao = dados.get("iss_responsavel")
    if retencao not in ("nenhum", "tomador", "intermediario"):
        raise ValueError("Responsável pela retenção do ISS inválido.")
    resultado["iss_responsavel"] = retencao
    for campo in ("valor_unitario", "deducoes", "limite_minimo_retencao"):
        resultado[campo] = _decimal(dados.get(campo, "0"), campo, Decimal("999999999.99"))
    for campo in PERCENTUAIS:
        resultado[campo] = _decimal(dados.get(campo, "0"), campo, Decimal("100"))
    for tributo in TRIBUTOS[1:]:
        campo = f"{tributo}_retido"
        valor = dados.get(campo, False)
        if not isinstance(valor, bool):
            raise ValueError(f"{campo}: informe verdadeiro ou falso.")
        resultado[campo] = valor
    regra = dados.get("regra_limite_retencao", "nenhuma")
    if regra not in ("nenhuma", "valor_servico", "valor_retencao"):
        raise ValueError("Regra de limite de retenção inválida.")
    resultado["regra_limite_retencao"] = regra
    ativo = dados.get("ativo", True)
    if not isinstance(ativo, bool):
        raise ValueError("Situação do serviço inválida.")
    resultado["ativo"] = ativo
    return resultado

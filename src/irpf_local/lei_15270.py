"""Deterministic Lei 15.270/2025 simulator using Decimal arithmetic."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from irpf_local.decimal_utils import ZERO, decimal_to_str, quantize_money, to_decimal
from irpf_local.rules_loader import load_rules


def _item(
    *,
    codigo: str,
    valor: Decimal | str | bool,
    legal_basis: list[str],
    status: str,
    nota: str = "",
) -> dict[str, Any]:
    if isinstance(valor, Decimal):
        if codigo.startswith("aliquota_"):
            rendered: Any = decimal_to_str(valor)
        else:
            rendered = decimal_to_str(quantize_money(valor))
    else:
        rendered = valor
    payload = {
        "codigo": codigo,
        "valor": rendered,
        "legal_basis": legal_basis,
        "verification_status": status,
    }
    if nota:
        payload["nota"] = nota
    return payload


def imposto_tabela(base: Decimal, faixas: list[dict[str, Any]]) -> Decimal:
    base = to_decimal(base, name="base")
    if base <= 0:
        return ZERO
    for faixa in faixas:
        teto = faixa["ate"]
        aliquota = to_decimal(faixa["aliquota"])
        deducao = to_decimal(faixa["deducao"])
        if teto is None or base <= to_decimal(teto):
            imposto = base * aliquota - deducao
            return quantize_money(imposto if imposto > 0 else ZERO)
    raise ValueError("progressive table has no open bracket")


def reducao_mensal(renda: Decimal, imposto: Decimal, rules: dict[str, Any]) -> Decimal:
    art = rules["lei_15270"]["art_3a"]
    renda = to_decimal(renda, name="renda_mensal")
    imposto = to_decimal(imposto, name="imposto")
    if renda > to_decimal(art["faixa_linear_ate"]):
        return ZERO
    if renda <= to_decimal(art["isencao_efetiva_ate"]):
        reducao = imposto
    else:
        reducao = to_decimal(art["parcela"]) - (to_decimal(art["coeficiente"]) * renda)
        if reducao < 0:
            reducao = ZERO
    if reducao > imposto:
        reducao = imposto
    return quantize_money(reducao)


def reducao_anual(renda: Decimal, imposto: Decimal, rules: dict[str, Any]) -> Decimal:
    art = rules["lei_15270"]["art_11a"]
    renda = to_decimal(renda, name="renda_anual")
    imposto = to_decimal(imposto, name="imposto")
    if renda > to_decimal(art["faixa_linear_ate"]):
        return ZERO
    if renda <= to_decimal(art["isencao_efetiva_ate"]):
        reducao = imposto
    else:
        reducao = to_decimal(art["parcela"]) - (to_decimal(art["coeficiente"]) * renda)
        if reducao < 0:
            reducao = ZERO
    if reducao > imposto:
        reducao = imposto
    return quantize_money(reducao)


def irrf_dividendos_mensal(dividendos: Decimal, rules: dict[str, Any]) -> Decimal:
    limite = to_decimal(rules["lei_15270"]["art_6a"]["limite_mensal_mesma_pj"])
    aliquota = to_decimal(rules["lei_15270"]["art_6a"]["aliquota"])
    dividendos = to_decimal(dividendos, name="dividendos_mensais")
    if dividendos > limite:
        return quantize_money(dividendos * aliquota)
    return ZERO


def aliquota_minima(rendimentos: Decimal, rules: dict[str, Any]) -> Decimal:
    art = rules["lei_15270"]["art_16a"]
    piso = to_decimal(art["piso"])
    teto = to_decimal(art["teto_aliquota_maxima"])
    maxima = to_decimal(art["aliquota_maxima"])
    rendimentos = to_decimal(rendimentos, name="rendimentos")
    if rendimentos <= piso:
        return ZERO
    if rendimentos >= teto:
        return maxima
    percentual = (rendimentos / to_decimal("60000")) - to_decimal("10")
    if percentual < 0:
        return ZERO
    return percentual / to_decimal("100")


def simular_2026(
    *,
    renda_mensal: Decimal | str | int | None = None,
    renda_anual: Decimal | str | int | None = None,
    dividendos_mensais: Decimal | str | int | None = None,
    rules: dict[str, Any] | None = None,
) -> dict[str, Any]:
    rules = rules or load_rules()
    mensal = to_decimal(renda_mensal, name="renda_mensal") if renda_mensal is not None else None
    anual = to_decimal(renda_anual, name="renda_anual") if renda_anual is not None else None
    dividendos = (
        to_decimal(dividendos_mensais, name="dividendos_mensais")
        if dividendos_mensais is not None
        else ZERO
    )
    if mensal is None and anual is None and dividendos_mensais is None:
        raise ValueError("informe --renda-mensal, --renda-anual e/ou --dividendos-mensais")
    if mensal is not None and mensal < 0:
        raise ValueError("renda_mensal must not be negative")
    if anual is not None and anual < 0:
        raise ValueError("renda_anual must not be negative")
    if dividendos < 0:
        raise ValueError("dividendos_mensais must not be negative")

    itens: list[dict[str, Any]] = []
    desconto_mensal = to_decimal(rules["desconto_simplificado"]["mensal"])
    desconto_anual_limite = to_decimal(rules["desconto_simplificado"]["anual"])

    imposto_mensal_final = ZERO
    if mensal is not None:
        base_mensal = mensal - desconto_mensal
        if base_mensal < 0:
            base_mensal = ZERO
        imposto_tabela_mensal = imposto_tabela(base_mensal, rules["tabela_progressiva_mensal"])
        reducao_m = reducao_mensal(mensal, imposto_tabela_mensal, rules)
        imposto_mensal_final = imposto_tabela_mensal - reducao_m
        basis_3a = list(rules["lei_15270"]["art_3a"]["legal_basis"])
        itens.extend(
            [
                _item(
                    codigo="renda_mensal",
                    valor=mensal,
                    legal_basis=basis_3a,
                    status="verified",
                ),
                _item(
                    codigo="desconto_simplificado_mensal",
                    valor=desconto_mensal if mensal > 0 else ZERO,
                    legal_basis=list(rules["desconto_simplificado"]["legal_basis"]),
                    status="verified",
                    nota="Simulação padrão pelo desconto simplificado mensal de 2026.",
                ),
                _item(
                    codigo="base_mensal",
                    valor=base_mensal,
                    legal_basis=basis_3a,
                    status="verified",
                ),
                _item(
                    codigo="imposto_tabela_mensal",
                    valor=imposto_tabela_mensal,
                    legal_basis=["Lei nº 15.191/2025; tabela progressiva mensal da Receita Federal para 2026."],
                    status="verified",
                ),
                _item(
                    codigo="reducao_art_3a",
                    valor=reducao_m,
                    legal_basis=basis_3a,
                    status="verified",
                ),
                _item(
                    codigo="imposto_mensal_devido",
                    valor=imposto_mensal_final,
                    legal_basis=basis_3a,
                    status="verified",
                ),
            ]
        )

    if anual is None and mensal is not None:
        anual = mensal * 12
        anual_nota = "Renda anual estimada como 12 × renda mensal, por falta de --renda-anual."
        anual_status = "assumption"
    else:
        anual_nota = ""
        anual_status = "verified"

    imposto_anual_final = ZERO
    if anual is not None:
        desconto_anual = anual * to_decimal("0.20")
        if desconto_anual > desconto_anual_limite:
            desconto_anual = desconto_anual_limite
        if desconto_anual > anual:
            desconto_anual = anual
        base_anual = anual - desconto_anual
        imposto_tabela_anual = imposto_tabela(base_anual, rules["tabela_progressiva_anual"])
        reducao_a = reducao_anual(anual, imposto_tabela_anual, rules)
        imposto_anual_final = imposto_tabela_anual - reducao_a
        basis_11a = list(rules["lei_15270"]["art_11a"]["legal_basis"])
        itens.extend(
            [
                _item(
                    codigo="renda_anual",
                    valor=anual,
                    legal_basis=basis_11a,
                    status=anual_status,
                    nota=anual_nota,
                ),
                _item(
                    codigo="desconto_simplificado_anual",
                    valor=desconto_anual,
                    legal_basis=list(rules["desconto_simplificado"]["legal_basis"]),
                    status="verified",
                    nota="20% da renda tributável, limitado a R$ 17.640,00.",
                ),
                _item(
                    codigo="imposto_tabela_anual",
                    valor=imposto_tabela_anual,
                    legal_basis=["Tabela progressiva anual da Receita Federal, exercício 2027 / ano-calendário 2026."],
                    status="verified",
                ),
                _item(
                    codigo="reducao_art_11a",
                    valor=reducao_a,
                    legal_basis=basis_11a,
                    status="verified",
                ),
                _item(
                    codigo="imposto_anual_devido",
                    valor=imposto_anual_final,
                    legal_basis=basis_11a,
                    status="verified",
                ),
            ]
        )

    irrf_div = irrf_dividendos_mensal(dividendos, rules)
    basis_6a = list(rules["lei_15270"]["art_6a"]["legal_basis"])
    itens.extend(
        [
            _item(
                codigo="dividendos_mensais",
                valor=dividendos,
                legal_basis=basis_6a,
                status="verified",
                nota="A simulação assume um único pagador pessoa jurídica no mês.",
            ),
            _item(
                codigo="irrf_dividendos_art_6a",
                valor=irrf_div,
                legal_basis=basis_6a,
                status="verified",
            ),
        ]
    )

    rend_minima = (anual or ZERO) + (dividendos * 12)
    aliq = aliquota_minima(rend_minima, rules)
    imposto_minimo_bruto = quantize_money(rend_minima * aliq)
    irrf_div_anual = irrf_div * 12
    devido_minimo = imposto_minimo_bruto - imposto_anual_final - irrf_div_anual
    if devido_minimo < 0:
        devido_minimo = ZERO
    basis_16a = list(rules["lei_15270"]["art_16a"]["legal_basis"])
    itens.extend(
        [
            _item(
                codigo="base_tributacao_minima_art_16a",
                valor=rend_minima,
                legal_basis=basis_16a,
                status="simplified",
                nota="Base simplificada: renda anual tributável + 12 × dividendos mensais. Exclusões do § 1º não são aplicadas automaticamente.",
            ),
            _item(
                codigo="aliquota_minima_art_16a",
                valor=aliq,
                legal_basis=basis_16a,
                status="verified",
            ),
            _item(
                codigo="imposto_minimo_bruto_art_16a",
                valor=imposto_minimo_bruto,
                legal_basis=basis_16a,
                status="simplified",
            ),
            _item(
                codigo="tributacao_minima_devida_art_16a",
                valor=devido_minimo,
                legal_basis=basis_16a,
                status="simplified",
            ),
            _item(
                codigo="redutor_art_16b",
                valor="nao_calculado",
                legal_basis=[
                    "Lei nº 9.250/1995, art. 16-B: o redutor depende da alíquota efetiva da pessoa jurídica e de demonstrações financeiras."
                ],
                status="requires_additional_data",
            ),
        ]
    )

    return {
        "ano_calendario": 2026,
        "lei": rules["lei_15270"]["lei"],
        "itens": itens,
        "totais": {
            "imposto_mensal_devido": decimal_to_str(quantize_money(imposto_mensal_final)),
            "imposto_anual_devido": decimal_to_str(quantize_money(imposto_anual_final)),
            "irrf_dividendos_mensal": decimal_to_str(quantize_money(irrf_div)),
            "tributacao_minima_devida": decimal_to_str(quantize_money(devido_minimo)),
        },
        "disclaimer": (
            "Simulação independente, sem valor de declaração oficial. "
            "Não substitui profissional habilitado nos termos do Decreto-Lei nº 9.295/1946."
        ),
    }

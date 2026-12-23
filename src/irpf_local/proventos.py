"""Aggregate B3 proventos and apply Lei 15.270/2025 art. 6º-A monthly alerts."""

from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
from typing import Any

from irpf_local.decimal_utils import ZERO, decimal_to_str, quantize_money, to_decimal
from irpf_local.ledger import ProventoEvent
from irpf_local.lei_15270 import irrf_dividendos_mensal
from irpf_local.rules_loader import load_rules


def _month_key(event: ProventoEvent) -> str:
    return f"{event.data.year:04d}-{event.data.month:02d}"


def assess_proventos(
    events: list[ProventoEvent],
    *,
    year: int | None = None,
    rules: dict[str, Any] | None = None,
) -> dict[str, Any]:
    rules = rules or load_rules()
    limite = to_decimal(rules["lei_15270"]["art_6a"]["limite_mensal_mesma_pj"])
    aliquota = to_decimal(rules["lei_15270"]["art_6a"]["aliquota"])
    basis_6a = list(rules["lei_15270"]["art_6a"]["legal_basis"])
    basis_jcp = list(rules["jcp"]["legal_basis"])

    filtered = [
        event
        for event in events
        if year is None or event.data.year == year
    ]
    dividendos = ZERO
    jcp_bruto = ZERO
    jcp_liquido = ZERO
    jcp_irrf = ZERO
    rendimentos_fii = ZERO
    por_pagador_mes: dict[tuple[str, str], Decimal] = defaultdict(lambda: ZERO)
    itens: list[dict[str, Any]] = []

    for event in filtered:
        if event.tipo == "dividendo":
            dividendos += event.valor_bruto
            por_pagador_mes[(_month_key(event), event.pagador or event.ticker)] += event.valor_bruto
        elif event.tipo == "jcp":
            jcp_bruto += event.valor_bruto
            jcp_liquido += event.valor_liquido
            jcp_irrf += event.irrf
        elif event.tipo == "rendimento_fii":
            rendimentos_fii += event.valor_bruto
        itens.append(
            {
                "data": event.data.isoformat(),
                "ano_mes": _month_key(event),
                "ticker": event.ticker,
                "tipo": event.tipo,
                "pagador": event.pagador,
                "quantidade": decimal_to_str(event.quantidade),
                "valor_bruto": decimal_to_str(quantize_money(event.valor_bruto)),
                "valor_liquido": decimal_to_str(quantize_money(event.valor_liquido)),
                "irrf": decimal_to_str(quantize_money(event.irrf)),
                "instituicao": event.instituicao,
            }
        )

    alertas: list[dict[str, Any]] = []
    irrf_art_6a = ZERO
    for (ano_mes, pagador), total in sorted(por_pagador_mes.items()):
        withheld = irrf_dividendos_mensal(total, rules)
        alerta = total > limite
        if alerta:
            irrf_art_6a += withheld
        alertas.append(
            {
                "ano_mes": ano_mes,
                "pagador": pagador,
                "dividendos": decimal_to_str(quantize_money(total)),
                "limite_mensal": decimal_to_str(limite),
                "acima_do_limite": alerta,
                "irrf_art_6a": decimal_to_str(quantize_money(withheld)),
                "aliquota": decimal_to_str(aliquota),
                "legal_basis": basis_6a,
            }
        )

    return {
        "ano": year,
        "itens": itens,
        "totais": {
            "dividendos": decimal_to_str(quantize_money(dividendos)),
            "jcp_bruto": decimal_to_str(quantize_money(jcp_bruto)),
            "jcp_liquido": decimal_to_str(quantize_money(jcp_liquido)),
            "jcp_irrf": decimal_to_str(quantize_money(jcp_irrf)),
            "rendimentos_fii": decimal_to_str(quantize_money(rendimentos_fii)),
            "irrf_dividendos_art_6a": decimal_to_str(quantize_money(irrf_art_6a)),
        },
        "dividendos_por_pagador_mes": alertas,
        "alertas_art_6a": [item for item in alertas if item["acima_do_limite"]],
        "legal_basis": {
            "art_6a": basis_6a,
            "jcp": basis_jcp,
        },
    }

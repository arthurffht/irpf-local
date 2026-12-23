"""Foreign financial investments under Lei 14.754/2023, fully offline."""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

from irpf_local.decimal_utils import ZERO, decimal_to_str, quantize_money, quantize_qty, to_decimal
from irpf_local.i18n import (
    DEFAULT_LANG,
    discriminacao_fields,
    format_amount,
    format_brl,
    format_qty,
    tr,
    translate_static,
)
from irpf_local.rules_loader import load_rules
from irpf_local.tabular import TabularError, load_records, money_field, parse_date, text_field

DISCLAIMER = (
    "Estimativa independente da Lei nº 14.754/2023. A PTAX deve ser informada no arquivo; "
    "este programa não consulta o Banco Central. "
    "Não substitui profissional habilitado nos termos do Decreto-Lei nº 9.295/1946."
)


@dataclass
class ExteriorEvent:
    ticker: str
    pais: str
    operacao: str
    data: date
    quantidade: Decimal
    preco: Decimal
    moeda: str
    ptax: Decimal
    imposto_exterior: Decimal
    taxas: Decimal


@dataclass
class ExteriorPosition:
    quantidade: Decimal = ZERO
    custo_moeda: Decimal = ZERO
    custo_brl: Decimal = ZERO

    @property
    def medio_moeda(self) -> Decimal:
        if self.quantidade == 0:
            return ZERO
        return self.custo_moeda / self.quantidade

    @property
    def medio_brl(self) -> Decimal:
        if self.quantidade == 0:
            return ZERO
        return self.custo_brl / self.quantidade


def _normalize_op(value: str) -> str:
    text = value.strip().lower()
    mapping = {
        "compra": "compra",
        "buy": "compra",
        "c": "compra",
        "venda": "venda",
        "sell": "venda",
        "v": "venda",
        "dividendo": "dividendo",
        "dividend": "dividendo",
        "jscp": "dividendo",
        "rendimento": "dividendo",
    }
    if text not in mapping:
        raise TabularError(f"operação no exterior inválida: {value!r}")
    return mapping[text]


def parse_exterior_records(records: list[dict[str, Any]]) -> list[ExteriorEvent]:
    events: list[ExteriorEvent] = []
    for index, row in enumerate(records, start=1):
        ticker = text_field(row, "ticker", "ativo", "symbol").upper()
        if not ticker:
            raise TabularError(f"linha {index}: ticker ausente")
        operacao = _normalize_op(text_field(row, "operacao", "tipo", "side"))
        quantidade = money_field(row, "quantidade", "qty", "quantity", default="0")
        preco = money_field(row, "preco", "price", "preco_unitario", default=None)
        ptax = money_field(row, "ptax", "cambio", "fx", default=None)
        imposto = money_field(row, "imposto_exterior", "withholding", "tax", "irrf_exterior")
        taxas = money_field(row, "taxas", "fees", "fee")
        if ptax <= 0:
            raise TabularError(f"linha {index}: PTAX deve ser positiva e informada no arquivo")
        if operacao != "dividendo" and quantidade <= 0:
            raise TabularError(f"linha {index}: quantidade deve ser positiva")
        if preco < 0 or imposto < 0 or taxas < 0:
            raise TabularError(f"linha {index}: preço, imposto ou taxas inválidos")
        events.append(
            ExteriorEvent(
                ticker=ticker,
                pais=text_field(row, "pais", "country", default="US").upper() or "US",
                operacao=operacao,
                data=parse_date(text_field(row, "data", "date"), name=f"linha {index} data"),
                quantidade=quantize_qty(quantidade),
                preco=preco,
                moeda=text_field(row, "moeda", "currency", default="USD").upper() or "USD",
                ptax=ptax,
                imposto_exterior=imposto,
                taxas=taxas,
            )
        )
    events.sort(key=lambda item: (item.data, 0 if item.operacao == "compra" else 1, item.ticker))
    return events


def load_exterior(path: Path) -> list[ExteriorEvent]:
    return parse_exterior_records(load_records(path))


def assess_exterior(
    events: list[ExteriorEvent],
    *,
    year: int = 2026,
    prejuizo_anterior: Any = 0,
    rules: dict[str, Any] | None = None,
    lang: str = DEFAULT_LANG,
) -> dict[str, Any]:
    if year < 2000 or year > 2100:
        raise ValueError("ano-calendário inválido")
    rules = rules or load_rules()
    aliquota = to_decimal(rules["lei_14754"]["aliquota"], name="lei_14754.aliquota")
    prejuizo_ant = quantize_money(to_decimal(prejuizo_anterior or 0, name="prejuizo_anterior"))
    if prejuizo_ant < 0:
        raise ValueError("prejuizo_anterior must not be negative")
    positions: dict[str, ExteriorPosition] = {}
    meta: dict[str, dict[str, str]] = {}
    ganhos = ZERO
    perdas = ZERO
    dividendos = ZERO
    imposto_exterior_brl = ZERO
    realizados: list[dict[str, Any]] = []
    rendimentos: list[dict[str, Any]] = []

    for event in events:
        pos = positions.setdefault(event.ticker, ExteriorPosition())
        meta[event.ticker] = {"pais": event.pais, "moeda": event.moeda}
        if event.operacao == "compra":
            custo_moeda = event.quantidade * event.preco + event.taxas
            custo_brl = custo_moeda * event.ptax
            pos.quantidade += event.quantidade
            pos.custo_moeda += custo_moeda
            pos.custo_brl += custo_brl
            continue
        if event.operacao == "dividendo":
            bruto_moeda = event.preco if event.quantidade == 0 else event.quantidade * event.preco
            bruto_brl = bruto_moeda * event.ptax
            retido_brl = event.imposto_exterior * event.ptax
            if event.data.year == year:
                dividendos += bruto_brl
                imposto_exterior_brl += retido_brl
                rendimentos.append(
                    {
                        "data": event.data.isoformat(),
                        "ticker": event.ticker,
                        "pais": event.pais,
                        "bruto_moeda": decimal_to_str(quantize_money(bruto_moeda)),
                        "bruto_brl": decimal_to_str(quantize_money(bruto_brl)),
                        "imposto_exterior_brl": decimal_to_str(quantize_money(retido_brl)),
                        "ptax": decimal_to_str(event.ptax),
                    }
                )
            continue
        if event.quantidade > pos.quantidade:
            raise ValueError(
                f"posição insuficiente em {event.ticker} em {event.data.isoformat()}"
            )
        custo_brl = pos.medio_brl * event.quantidade
        custo_moeda = pos.medio_moeda * event.quantidade
        venda_moeda = event.quantidade * event.preco - event.taxas
        venda_brl = venda_moeda * event.ptax
        resultado = venda_brl - custo_brl
        pos.quantidade -= event.quantidade
        pos.custo_brl -= custo_brl
        pos.custo_moeda -= custo_moeda
        if pos.quantidade == 0:
            pos.custo_brl = ZERO
            pos.custo_moeda = ZERO
        if event.data.year != year:
            continue
        if resultado >= 0:
            ganhos += resultado
        else:
            perdas += -resultado
        imposto_exterior_brl += event.imposto_exterior * event.ptax
        realizados.append(
            {
                "data": event.data.isoformat(),
                "ticker": event.ticker,
                "quantidade": decimal_to_str(event.quantidade),
                "venda_brl": decimal_to_str(quantize_money(venda_brl)),
                "custo_brl": decimal_to_str(quantize_money(custo_brl)),
                "resultado_brl": decimal_to_str(quantize_money(resultado)),
                "ptax": decimal_to_str(event.ptax),
            }
        )

    ganhos = quantize_money(ganhos)
    perdas = quantize_money(perdas)
    dividendos = quantize_money(dividendos)
    imposto_exterior_brl = quantize_money(imposto_exterior_brl)
    resultado_ano = quantize_money(ganhos + dividendos - perdas)
    if resultado_ano < 0:
        prejuizo_usado_ano = ZERO
        base = ZERO
        prejuizo_transportar = quantize_money(-resultado_ano + prejuizo_ant)
    else:
        prejuizo_usado_ano = prejuizo_ant if prejuizo_ant <= resultado_ano else resultado_ano
        base = quantize_money(resultado_ano - prejuizo_usado_ano)
        prejuizo_transportar = quantize_money(prejuizo_ant - prejuizo_usado_ano)
    imposto_bruto = quantize_money(base * aliquota)
    credito = imposto_exterior_brl if imposto_exterior_brl <= imposto_bruto else imposto_bruto
    imposto_pagar = quantize_money(imposto_bruto - credito)

    bens = []
    mapping = rules["pgd"]["bens"]["exterior"]
    for ticker, pos in sorted(positions.items()):
        if pos.quantidade == 0:
            continue
        info = meta.get(ticker, {"pais": "", "moeda": "USD"})

        def texto(idioma: str) -> dict[str, Any]:
            return {
                "quantidade": format_qty(pos.quantidade, idioma),
                "ticker": ticker,
                "pais": info["pais"],
                "moeda": info["moeda"],
                "medio_moeda": format_amount(pos.medio_moeda, idioma),
                "medio": format_brl(pos.medio_brl, idioma),
                "total": format_brl(pos.custo_brl, idioma),
                "ano": year,
            }

        bens.append(
            {
                "ticker": ticker,
                "pais": info["pais"],
                "moeda": info["moeda"],
                "grupo": mapping["grupo"],
                "codigo": mapping["codigo"],
                "grupo_codigo": f"{mapping['grupo']}/{mapping['codigo']}",
                "rotulo": mapping["rotulo"],
                "quantidade": decimal_to_str(pos.quantidade),
                "custo_medio_moeda": decimal_to_str(pos.medio_moeda),
                "custo_medio_brl": decimal_to_str(pos.medio_brl),
                "situacao_31_12": decimal_to_str(quantize_money(pos.custo_brl)),
                **discriminacao_fields("bens.exterior", texto, lang),
            }
        )

    payload = {
        "ano_calendario": year,
        "eventos": len(events),
        "realizados": realizados,
        "dividendos": rendimentos,
        "bens_e_direitos": bens,
        "totais": {
            "ganhos_realizados": decimal_to_str(ganhos),
            "perdas_realizadas": decimal_to_str(perdas),
            "dividendos": decimal_to_str(dividendos),
            "resultado_liquido": decimal_to_str(resultado_ano if resultado_ano > 0 else ZERO),
            "prejuizo_do_ano": decimal_to_str(-resultado_ano if resultado_ano < 0 else ZERO),
            "prejuizo_anterior": decimal_to_str(prejuizo_ant),
            "prejuizo_compensado": decimal_to_str(quantize_money(prejuizo_usado_ano)),
            "prejuizo_a_transportar": decimal_to_str(prejuizo_transportar),
            "base_calculo": decimal_to_str(base),
            "aliquota": decimal_to_str(aliquota),
            "imposto_bruto": decimal_to_str(imposto_bruto),
            "imposto_exterior": decimal_to_str(imposto_exterior_brl),
            "credito_imposto_exterior": decimal_to_str(quantize_money(credito)),
            "imposto_a_pagar": decimal_to_str(imposto_pagar),
        },
        "legal_basis": list(rules["lei_14754"]["legal_basis"]),
        "disclaimer": DISCLAIMER,
    }
    payload = translate_static(payload, lang)
    payload["texto"] = render_exterior_text(payload, lang)
    payload["csv"] = render_exterior_csv(payload)
    return payload


def render_exterior_text(payload: dict[str, Any], lang: str = DEFAULT_LANG) -> str:
    totais = payload["totais"]

    def t(text: str) -> str:
        return tr(text, lang)

    lines = [
        f"{t('Investimentos no exterior')} {payload['ano_calendario']} · {t('Lei nº 14.754/2023')}",
        f"{t('Ganhos')}: {format_brl(totais['ganhos_realizados'], lang)}",
        f"{t('Perdas')}: {format_brl(totais['perdas_realizadas'], lang)}",
        f"{t('Dividendos')}: {format_brl(totais['dividendos'], lang)}",
        f"{t('Base 15%')}: {format_brl(totais['base_calculo'], lang)}",
        f"{t('Imposto bruto')}: {format_brl(totais['imposto_bruto'], lang)}",
        f"{t('Crédito de imposto exterior')}: {format_brl(totais['credito_imposto_exterior'], lang)}",
        f"{t('Imposto a pagar')}: {format_brl(totais['imposto_a_pagar'], lang)}",
        f"{t('Prejuízo a transportar')}: {format_brl(totais['prejuizo_a_transportar'], lang)}",
        "",
        payload["disclaimer"],
    ]
    return "\n".join(lines) + "\n"


def render_exterior_csv(payload: dict[str, Any]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["campo", "valor"])
    for key, value in payload["totais"].items():
        writer.writerow([key, value])
    return buffer.getvalue()


def assess_exterior_path(
    path: Path,
    *,
    year: int = 2026,
    prejuizo_anterior: Any = 0,
    lang: str = DEFAULT_LANG,
) -> dict[str, Any]:
    return assess_exterior(
        load_exterior(path),
        year=year,
        prejuizo_anterior=prejuizo_anterior,
        lang=lang,
    )

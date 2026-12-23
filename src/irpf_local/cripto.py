"""Brazilian-custody crypto average cost, monthly exemption, and PGD holdings."""

from __future__ import annotations

import csv
import io
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

from irpf_local.decimal_utils import ZERO, decimal_to_str, quantize_money, quantize_qty, to_decimal
from irpf_local.i18n import DEFAULT_LANG, discriminacao_fields, format_brl, format_qty, tr, translate_static
from irpf_local.portfolio import Position
from irpf_local.rules_loader import load_rules
from irpf_local.tabular import TabularError, load_records, money_field, parse_date, text_field

DISCLAIMER = (
    "Estimativa independente de criptoativos custodiados no Brasil. "
    "Não substitui profissional habilitado nos termos do Decreto-Lei nº 9.295/1946."
)

STABLECOINS = {
    "USDT",
    "USDC",
    "DAI",
    "BUSD",
    "TUSD",
    "FDUSD",
    "BRZ",
    "PYUSD",
    "USDP",
    "GUSD",
}
BTC_TICKERS = {"BTC", "XBT", "BITCOIN"}


@dataclass
class CriptoEvent:
    data: date
    ativo: str
    operacao: str
    quantidade: Decimal
    preco_unitario: Decimal
    taxas: Decimal


def classificar_cripto(ativo: str) -> str:
    ticker = ativo.strip().upper()
    if ticker in BTC_TICKERS:
        return "cripto_btc"
    if ticker in STABLECOINS:
        return "cripto_stablecoin"
    if ticker:
        return "cripto_altcoin"
    return "cripto_outros"


def _normalize_op(value: str) -> str:
    text = value.strip().lower()
    mapping = {
        "compra": "compra",
        "c": "compra",
        "buy": "compra",
        "venda": "venda",
        "v": "venda",
        "sell": "venda",
        "alienacao": "venda",
        "alienação": "venda",
    }
    if text not in mapping:
        raise TabularError(f"operação de cripto inválida: {value!r}")
    return mapping[text]


def parse_cripto_records(records: list[dict[str, Any]]) -> list[CriptoEvent]:
    events: list[CriptoEvent] = []
    for index, row in enumerate(records, start=1):
        ativo = text_field(row, "ativo", "ticker", "asset", "codigo").upper()
        if not ativo:
            raise TabularError(f"linha {index}: ativo ausente")
        quantidade = money_field(row, "quantidade", "qty", "quantity", default=None)
        preco = money_field(row, "preco_unitario", "preco", "price", "unit_price", default=None)
        taxas = money_field(row, "taxas", "taxa", "fees", "fee")
        if quantidade <= 0 or preco < 0 or taxas < 0:
            raise TabularError(f"linha {index}: quantidade, preço ou taxas inválidos")
        events.append(
            CriptoEvent(
                data=parse_date(text_field(row, "data", "date", "dt"), name=f"linha {index} data"),
                ativo=ativo,
                operacao=_normalize_op(text_field(row, "operacao", "lado", "tipo", "side")),
                quantidade=quantize_qty(quantidade),
                preco_unitario=preco,
                taxas=taxas,
            )
        )
    events.sort(key=lambda item: (item.data, 0 if item.operacao == "compra" else 1, item.ativo))
    return events


def load_cripto(path: Path) -> list[CriptoEvent]:
    return parse_cripto_records(load_records(path))


def imposto_ganho_capital(ganho: Decimal, rules: dict[str, Any]) -> Decimal:
    ganho = to_decimal(ganho, name="ganho")
    if ganho <= 0:
        return ZERO
    restante = ganho
    anterior = ZERO
    imposto = ZERO
    for faixa in rules["ganho_capital"]["faixas"]:
        teto = faixa["ate"]
        aliquota = to_decimal(faixa["aliquota"])
        if teto is None:
            imposto += restante * aliquota
            restante = ZERO
            break
        limite = to_decimal(teto)
        fatia = limite - anterior
        usado = restante if restante <= fatia else fatia
        imposto += usado * aliquota
        restante -= usado
        anterior = limite
        if restante <= 0:
            break
    return quantize_money(imposto)


def assess_cripto(
    events: list[CriptoEvent],
    *,
    year: int = 2026,
    rules: dict[str, Any] | None = None,
    lang: str = DEFAULT_LANG,
) -> dict[str, Any]:
    if year < 2000 or year > 2100:
        raise ValueError("ano-calendário inválido")
    rules = rules or load_rules()
    limite = to_decimal(rules["ganho_capital"]["isencao_cripto_mensal"])
    positions: dict[str, Position] = {}
    meses: dict[str, dict[str, Decimal]] = defaultdict(
        lambda: {"vendas": ZERO, "ganho": ZERO, "prejuizo": ZERO}
    )
    realizados: list[dict[str, Any]] = []
    avisos: list[str] = []

    for event in events:
        pos = positions.setdefault(event.ativo, Position())
        if event.operacao == "compra":
            custo = quantize_money(event.quantidade * event.preco_unitario + event.taxas)
            pos.quantidade += event.quantidade
            pos.custo_total += custo
            continue
        if event.quantidade > pos.quantidade:
            avisos.append(
                f"Posição insuficiente em {event.ativo} em {event.data.isoformat()}: "
                f"venda {decimal_to_str(event.quantidade)} com "
                f"{decimal_to_str(pos.quantidade)} disponível."
            )
            raise ValueError(
                f"posição insuficiente em {event.ativo} em {event.data.isoformat()}"
            )
        medio = pos.preco_medio
        custo = medio * event.quantidade
        venda = event.quantidade * event.preco_unitario - event.taxas
        resultado = venda - custo
        pos.quantidade -= event.quantidade
        pos.custo_total -= custo
        if pos.quantidade == 0:
            pos.custo_total = ZERO
        if event.data.year != year:
            continue
        chave = f"{event.data.year:04d}-{event.data.month:02d}"
        meses[chave]["vendas"] += venda
        if resultado >= 0:
            meses[chave]["ganho"] += resultado
        else:
            meses[chave]["prejuizo"] += -resultado
        realizados.append(
            {
                "data": event.data.isoformat(),
                "ativo": event.ativo,
                "quantidade": decimal_to_str(event.quantidade),
                "valor_venda": decimal_to_str(quantize_money(venda)),
                "custo": decimal_to_str(quantize_money(custo)),
                "resultado": decimal_to_str(quantize_money(resultado)),
            }
        )

    mensal = []
    imposto_ano = ZERO
    ganho_isento = ZERO
    ganho_tributavel = ZERO
    prejuizo_acumulado = ZERO
    for chave in sorted(meses):
        bucket = meses[chave]
        vendas = quantize_money(bucket["vendas"])
        ganho = quantize_money(bucket["ganho"])
        prejuizo = quantize_money(bucket["prejuizo"])
        liquido = quantize_money(ganho - prejuizo)
        isento = vendas <= limite
        compensado = ZERO
        base = ZERO
        imposto = ZERO
        if isento:
            if liquido > 0:
                ganho_isento += liquido
        else:
            if liquido < 0:
                prejuizo_acumulado += -liquido
            else:
                compensado = liquido if prejuizo_acumulado >= liquido else prejuizo_acumulado
                if compensado > liquido:
                    compensado = liquido
                prejuizo_acumulado -= compensado
                base = quantize_money(liquido - compensado)
                imposto = imposto_ganho_capital(base, rules)
                ganho_tributavel += base
                imposto_ano += imposto
        mensal.append(
            {
                "ano_mes": chave,
                "vendas": decimal_to_str(vendas),
                "ganho": decimal_to_str(ganho),
                "prejuizo": decimal_to_str(prejuizo),
                "resultado_liquido": decimal_to_str(liquido),
                "isencao_35k": isento,
                "prejuizo_compensado": decimal_to_str(quantize_money(compensado)),
                "base": decimal_to_str(base),
                "imposto": decimal_to_str(imposto),
                "darf": rules["ganho_capital"]["darf"],
            }
        )

    bens = []
    pgd_map = rules["pgd"]["bens"]
    for ativo, pos in sorted(positions.items()):
        if pos.quantidade == 0:
            continue
        classe = classificar_cripto(ativo)
        mapping = pgd_map[classe]

        def texto(idioma: str) -> dict[str, Any]:
            return {
                "quantidade": format_qty(pos.quantidade, idioma),
                "ticker": ativo,
                "medio": format_brl(pos.preco_medio, idioma),
                "total": format_brl(pos.custo_total, idioma),
                "ano": year,
            }

        bens.append(
            {
                "ativo": ativo,
                "classe": classe,
                "grupo": mapping["grupo"],
                "codigo": mapping["codigo"],
                "grupo_codigo": f"{mapping['grupo']}/{mapping['codigo']}",
                "rotulo": mapping["rotulo"],
                "quantidade": decimal_to_str(pos.quantidade),
                "custo_medio": decimal_to_str(pos.preco_medio),
                "situacao_31_12": decimal_to_str(quantize_money(pos.custo_total)),
                **discriminacao_fields("bens.cripto", texto, lang),
            }
        )

    payload = {
        "ano_calendario": year,
        "eventos": len(events),
        "meses": mensal,
        "realizados": realizados,
        "bens_e_direitos": bens,
        "totais": {
            "ganho_isento": decimal_to_str(quantize_money(ganho_isento)),
            "ganho_tributavel": decimal_to_str(quantize_money(ganho_tributavel)),
            "imposto_devido": decimal_to_str(quantize_money(imposto_ano)),
            "prejuizo_a_compensar": decimal_to_str(quantize_money(prejuizo_acumulado)),
        },
        "avisos": avisos,
        "legal_basis": list(rules["ganho_capital"]["legal_basis"]),
        "disclaimer": DISCLAIMER,
    }
    payload = translate_static(payload, lang)
    payload["texto"] = render_cripto_text(payload, lang)
    payload["csv"] = render_cripto_csv(payload)
    return payload


def render_cripto_text(payload: dict[str, Any], lang: str = DEFAULT_LANG) -> str:
    def t(text: str) -> str:
        return tr(text, lang)

    lines = [
        f"{t('Criptoativos')} {payload['ano_calendario']} · {t('custódia no Brasil')}",
        f"{t('Eventos lidos')}: {payload['eventos']}",
    ]
    for month in payload["meses"]:
        lines.append(
            f"{month['ano_mes']} {t('vendas')}={format_brl(month['vendas'], lang)} "
            f"{t('isenção')}={t('Sim' if month['isencao_35k'] else 'Não')} "
            f"base={format_brl(month['base'], lang)} {t('imposto')}={format_brl(month['imposto'], lang)}"
        )
    lines.append(f"{t('Imposto anual')}: {format_brl(payload['totais']['imposto_devido'], lang)}")
    lines.append(f"{t('Bens e Direitos 31/12')}:")
    for item in payload["bens_e_direitos"]:
        lines.append(
            f"  {item['grupo_codigo']} {item['ativo']} {t('qtd')} {format_qty(item['quantidade'], lang)} "
            f"{t('situação')} {format_brl(item['situacao_31_12'], lang)}"
        )
    lines.extend(["", payload["disclaimer"]])
    return "\n".join(lines) + "\n"


def render_cripto_csv(payload: dict[str, Any]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["ano_mes", "vendas", "isencao_35k", "base", "imposto"])
    for month in payload["meses"]:
        writer.writerow(
            [
                month["ano_mes"],
                month["vendas"],
                month["isencao_35k"],
                month["base"],
                month["imposto"],
            ]
        )
    return buffer.getvalue()


def assess_cripto_path(
    path: Path,
    *,
    year: int = 2026,
    lang: str = DEFAULT_LANG,
) -> dict[str, Any]:
    return assess_cripto(load_cripto(path), year=year, lang=lang)

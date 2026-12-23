"""Weighted average cost, day-trade matching, and monthly realized results."""

from __future__ import annotations

import json
from collections import defaultdict, deque
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from pathlib import Path

from irpf_local.decimal_utils import ZERO, quantize_money, to_decimal
from irpf_local.ledger import CorporateAction
from irpf_local.normalize import TradeEvent
from irpf_local.rules_loader import load_assets, load_rules


@dataclass
class Position:
    quantidade: Decimal = ZERO
    custo_total: Decimal = ZERO

    @property
    def preco_medio(self) -> Decimal:
        if self.quantidade == 0:
            return ZERO
        return self.custo_total / self.quantidade


@dataclass
class RealizedLot:
    data: date
    ticker: str
    classe: str
    modalidade: str
    quantidade: Decimal
    valor_venda: Decimal
    custo: Decimal
    taxas: Decimal
    resultado: Decimal
    instituicao: str


@dataclass
class MonthBucket:
    ano_mes: str
    vendas_acoes_swing: Decimal = ZERO
    resultado_operacoes_comuns: Decimal = ZERO
    resultado_day_trade: Decimal = ZERO
    resultado_fii_fiagro: Decimal = ZERO
    resultado_acoes_swing: Decimal = ZERO
    irrf_swing: Decimal = ZERO
    irrf_day_trade: Decimal = ZERO
    lots: list[RealizedLot] = field(default_factory=list)


def load_posicao_inicial(path: Path | None) -> dict[str, Position]:
    positions: dict[str, Position] = {}
    if path is None:
        return positions
    payload = json.loads(path.read_text(encoding="utf-8"), parse_float=_reject_float, parse_constant=_reject_float)
    if not isinstance(payload, dict):
        raise ValueError("posicao_inicial.json must be an object keyed by ticker")
    for ticker, raw in payload.items():
        if not isinstance(raw, dict):
            raise ValueError(f"position for {ticker} must be an object")
        qty = to_decimal(raw.get("quantidade"), name=f"{ticker}.quantidade")
        if "custo_total" in raw:
            cost = to_decimal(raw["custo_total"], name=f"{ticker}.custo_total")
        elif "preco_medio" in raw:
            cost = qty * to_decimal(raw["preco_medio"], name=f"{ticker}.preco_medio")
        else:
            raise ValueError(f"{ticker} needs custo_total or preco_medio")
        if qty < 0 or cost < 0:
            raise ValueError(f"{ticker} position must not be negative")
        positions[ticker.strip().upper()] = Position(quantidade=qty, custo_total=cost)
    return positions


def _reject_float(value: str) -> Decimal:
    raise TypeError(f"float JSON number {value!r} is not allowed in posicao_inicial.json")


def _lot_cost(quantidade: Decimal, preco: Decimal, taxas: Decimal, lot_qty: Decimal) -> Decimal:
    if quantidade == 0:
        return ZERO
    share = lot_qty / quantidade
    return lot_qty * preco + taxas * share


def _lot_proceeds(quantidade: Decimal, preco: Decimal, taxas: Decimal, lot_qty: Decimal) -> Decimal:
    if quantidade == 0:
        return ZERO
    share = lot_qty / quantidade
    return lot_qty * preco - taxas * share


def _match_day_trade(
    buys: list[TradeEvent], sells: list[TradeEvent]
) -> tuple[list[RealizedLot], list[tuple[TradeEvent, Decimal]], list[tuple[TradeEvent, Decimal]]]:
    buy_q = deque((event, event.quantidade) for event in buys)
    sell_q = deque((event, event.quantidade) for event in sells)
    lots: list[RealizedLot] = []
    while buy_q and sell_q:
        buy, buy_left = buy_q[0]
        sell, sell_left = sell_q[0]
        matched = buy_left if buy_left <= sell_left else sell_left
        custo = _lot_cost(buy.quantidade, buy.preco, buy.taxas, matched)
        venda = _lot_proceeds(sell.quantidade, sell.preco, sell.taxas, matched)
        lots.append(
            RealizedLot(
                data=sell.data,
                ticker=sell.ticker,
                classe=sell.classe,
                modalidade="day_trade",
                quantidade=matched,
                valor_venda=venda,
                custo=custo,
                taxas=ZERO,
                resultado=venda - custo,
                instituicao=sell.instituicao,
            )
        )
        buy_left -= matched
        sell_left -= matched
        if buy_left == 0:
            buy_q.popleft()
        else:
            buy_q[0] = (buy, buy_left)
        if sell_left == 0:
            sell_q.popleft()
        else:
            sell_q[0] = (sell, sell_left)
    leftover_buys = list(buy_q)
    leftover_sells = list(sell_q)
    return lots, leftover_buys, leftover_sells


def _apply_buy(position: Position, event: TradeEvent, quantidade: Decimal) -> None:
    custo = _lot_cost(event.quantidade, event.preco, event.taxas, quantidade)
    position.quantidade += quantidade
    position.custo_total += custo


def _apply_sell(
    position: Position, event: TradeEvent, quantidade: Decimal
) -> RealizedLot:
    if quantidade > position.quantidade:
        raise ValueError(
            f"insufficient position in {event.ticker} on {event.data.isoformat()}: "
            f"tried to sell {quantidade} with {position.quantidade} available"
        )
    medio = position.preco_medio
    custo = medio * quantidade
    venda = _lot_proceeds(event.quantidade, event.preco, event.taxas, quantidade)
    position.quantidade -= quantidade
    position.custo_total -= custo
    if position.quantidade == 0:
        position.custo_total = ZERO
    modalidade = "swing"
    return RealizedLot(
        data=event.data,
        ticker=event.ticker,
        classe=event.classe,
        modalidade=modalidade,
        quantidade=quantidade,
        valor_venda=venda,
        custo=custo,
        taxas=ZERO,
        resultado=venda - custo,
        instituicao=event.instituicao,
    )


def _is_vista(event: TradeEvent) -> bool:
    mercado = event.mercado.replace("À", "A").replace("Á", "A")
    return mercado in {"", "VISTA", "MERCADO A VISTA", "VIS", "AVISTA"}


def apply_corporate_action(position: Position, action: CorporateAction) -> None:
    """Apply a split, reverse split, or bonus without creating a taxable sale."""
    if action.tipo == "desdobramento":
        if position.quantidade == 0:
            raise ValueError(
                f"desdobramento de {action.ticker} em {action.data.isoformat()} sem posição"
            )
        position.quantidade *= action.fator
        return
    if action.tipo == "grupamento":
        if position.quantidade == 0:
            raise ValueError(
                f"grupamento de {action.ticker} em {action.data.isoformat()} sem posição"
            )
        position.quantidade /= action.fator
        return
    if action.tipo == "bonificacao":
        position.quantidade += action.quantidade
        position.custo_total += action.quantidade * action.custo_unitario
        return
    raise ValueError(f"evento corporativo não suportado: {action.tipo}")


def build_monthly_results(
    events: list[TradeEvent],
    *,
    posicao_inicial: dict[str, Position] | None = None,
    rules: dict | None = None,
    assets: dict | None = None,
    acoes_corporativas: list[CorporateAction] | None = None,
    until: date | None = None,
) -> tuple[list[MonthBucket], dict[str, Position]]:
    rules = rules or load_rules()
    assets = assets or load_assets()
    positions = {
        ticker: Position(quantidade=pos.quantidade, custo_total=pos.custo_total)
        for ticker, pos in (posicao_inicial or {}).items()
    }
    trades = [event for event in events if until is None or event.data <= until]
    actions = [
        action
        for action in (acoes_corporativas or [])
        if until is None or action.data <= until
    ]
    by_day: dict[date, list[TradeEvent]] = defaultdict(list)
    for event in trades:
        by_day[event.data].append(event)
    actions_by_day: dict[date, list[CorporateAction]] = defaultdict(list)
    for action in actions:
        actions_by_day[action.data].append(action)

    months: dict[str, MonthBucket] = {}
    irrf_swing_rate = to_decimal(rules["irrf"]["swing_aliquota"])
    irrf_dt_rate = to_decimal(rules["irrf"]["day_trade_aliquota"])
    irrf_dispense = to_decimal(rules["irrf"]["swing_dispensa_mensal"])

    for day in sorted(set(by_day) | set(actions_by_day)):
        for action in actions_by_day.get(day, []):
            position = positions.setdefault(action.ticker, Position())
            apply_corporate_action(position, action)
        day_events = by_day.get(day, [])
        if not day_events:
            continue
        grouped: dict[tuple[str, str], list[TradeEvent]] = defaultdict(list)
        for event in day_events:
            grouped[(event.ticker, event.instituicao)].append(event)

        leftover_buys: list[tuple[TradeEvent, Decimal]] = []
        leftover_sells: list[tuple[TradeEvent, Decimal]] = []
        day_lots: list[RealizedLot] = []

        for (_ticker, _inst), group in grouped.items():
            buys = [event for event in group if event.lado == "C"]
            sells = [event for event in group if event.lado == "V"]
            dt_lots, buys_left, sells_left = _match_day_trade(buys, sells)
            day_lots.extend(dt_lots)
            leftover_buys.extend(buys_left)
            leftover_sells.extend(sells_left)

        for event, qty in leftover_buys:
            position = positions.setdefault(event.ticker, Position())
            _apply_buy(position, event, qty)

        swing_sales_value_by_month: dict[str, Decimal] = defaultdict(lambda: ZERO)
        for event, qty in leftover_sells:
            position = positions.setdefault(event.ticker, Position())
            lot = _apply_sell(position, event, qty)
            day_lots.append(lot)
            if lot.classe in {"acao", "unit"} and _is_vista(event):
                key = f"{event.data.year:04d}-{event.data.month:02d}"
                swing_sales_value_by_month[key] += lot.valor_venda

        month_key = f"{day.year:04d}-{day.month:02d}"
        bucket = months.setdefault(month_key, MonthBucket(ano_mes=month_key))
        for lot in day_lots:
            bucket.lots.append(lot)
            if lot.modalidade == "day_trade":
                bucket.resultado_day_trade += lot.resultado
                if lot.resultado > 0:
                    bucket.irrf_day_trade += lot.resultado * irrf_dt_rate
            elif lot.classe in {"fii", "fiagro"}:
                bucket.resultado_fii_fiagro += lot.resultado
                bucket.irrf_swing += lot.valor_venda * irrf_swing_rate
            else:
                bucket.resultado_operacoes_comuns += lot.resultado
                bucket.irrf_swing += lot.valor_venda * irrf_swing_rate
                if lot.classe in {"acao", "unit"}:
                    bucket.resultado_acoes_swing += lot.resultado
                    bucket.vendas_acoes_swing += lot.valor_venda

        if bucket.irrf_swing <= irrf_dispense:
            # Keep the computed amount for transparency; DARF engine applies the dispensation.
            pass

    ordered = [months[key] for key in sorted(months)]
    for bucket in ordered:
        bucket.vendas_acoes_swing = quantize_money(bucket.vendas_acoes_swing)
        bucket.resultado_operacoes_comuns = quantize_money(bucket.resultado_operacoes_comuns)
        bucket.resultado_day_trade = quantize_money(bucket.resultado_day_trade)
        bucket.resultado_fii_fiagro = quantize_money(bucket.resultado_fii_fiagro)
        bucket.resultado_acoes_swing = quantize_money(bucket.resultado_acoes_swing)
        bucket.irrf_swing = quantize_money(bucket.irrf_swing)
        bucket.irrf_day_trade = quantize_money(bucket.irrf_day_trade)
    return ordered, positions

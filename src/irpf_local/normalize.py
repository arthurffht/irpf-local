"""Canonical trade events and CSV fallback normalization."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from irpf_local.decimal_utils import parse_decimal_text, to_decimal
from irpf_local.rules_loader import load_assets

BUY_TOKENS = {"c", "compra", "buy", "c.", "débito", "debito"}
SELL_TOKENS = {"v", "venda", "sell", "v.", "crédito", "credito"}


@dataclass(frozen=True)
class TradeEvent:
    data: date
    ticker: str
    lado: str
    quantidade: Decimal
    preco: Decimal
    mercado: str
    instituicao: str
    taxas: Decimal
    observacao: str
    classe: str
    source: str

    def dedup_key(self) -> tuple[str, ...]:
        return (
            self.data.isoformat(),
            self.ticker,
            self.lado,
            format(self.quantidade, "f"),
            format(self.preco, "f"),
            format(self.taxas, "f"),
            self.mercado,
            self.instituicao,
            self.observacao,
        )

    @property
    def valor_bruto(self) -> Decimal:
        return self.quantidade * self.preco


def classify_ticker(ticker: str, assets: dict | None = None) -> str:
    catalog = assets if assets is not None else load_assets()
    code = ticker.strip().upper()
    mapped = catalog["ativos"].get(code)
    if mapped:
        return mapped
    if code.endswith("34") or code.endswith("35"):
        return "bdr"
    if code.endswith("11"):
        return "fii"
    return "acao"


def normalize_side(raw: str) -> str:
    token = raw.strip().casefold()
    if token in BUY_TOKENS or token.startswith("compra"):
        return "C"
    if token in SELL_TOKENS or token.startswith("venda"):
        return "V"
    raise ValueError(f"unrecognized trade side: {raw}")


def normalize_row(
    *,
    data: date,
    ticker: str,
    lado: str,
    quantidade: Decimal,
    preco: Decimal,
    mercado: str = "VISTA",
    instituicao: str = "",
    taxas: Decimal | None = None,
    observacao: str = "",
    source: str = "",
    assets: dict | None = None,
) -> TradeEvent:
    qty = to_decimal(quantidade, name="quantidade")
    price = to_decimal(preco, name="preco")
    fee = to_decimal(taxas if taxas is not None else "0", name="taxas")
    if qty <= 0:
        raise ValueError("quantidade must be positive")
    if price < 0:
        raise ValueError("preco must not be negative")
    if fee < 0:
        raise ValueError("taxas must not be negative")
    code = ticker.strip().upper()
    return TradeEvent(
        data=data,
        ticker=code,
        lado=normalize_side(lado),
        quantidade=qty,
        preco=price,
        mercado=(mercado or "VISTA").strip().upper(),
        instituicao=instituicao.strip(),
        taxas=fee,
        observacao=observacao.strip(),
        classe=classify_ticker(code, assets),
        source=source,
    )


def _parse_csv_date(raw: str) -> date:
    text = raw.strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"unrecognized date: {raw}")


def read_trades_csv(path: Path) -> list[TradeEvent]:
    events: list[TradeEvent] = []
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise ValueError(f"{path} has no header")
        fields = {name.strip().casefold(): name for name in reader.fieldnames}

        def pick(row: dict[str, str], *aliases: str) -> str:
            for alias in aliases:
                key = fields.get(alias)
                if key is not None and row.get(key) not in (None, ""):
                    return str(row[key]).strip()
            return ""

        for row in reader:
            ticker = pick(row, "ticker", "codigo", "código", "codigo de negociacao", "ativo")
            if not ticker:
                continue
            taxas_raw = pick(row, "taxas", "taxa", "corretagem", "custos")
            events.append(
                normalize_row(
                    data=_parse_csv_date(pick(row, "data", "data do negocio", "data do negócio")),
                    ticker=ticker,
                    lado=pick(row, "lado", "c/v", "tipo", "tipo de movimentacao", "tipo de movimentação"),
                    quantidade=parse_decimal_text(pick(row, "quantidade", "qtde"), name="quantidade"),
                    preco=parse_decimal_text(pick(row, "preco", "preço"), name="preco"),
                    mercado=pick(row, "mercado") or "VISTA",
                    instituicao=pick(row, "instituicao", "instituição", "corretora"),
                    taxas=parse_decimal_text(taxas_raw, name="taxas") if taxas_raw else to_decimal("0"),
                    observacao=pick(row, "obs", "observacao", "observação"),
                    source=path.name,
                )
            )
    return events

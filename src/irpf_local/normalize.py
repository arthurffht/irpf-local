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
            taxas_raw = pick(row, "taxas", "taxa", "corretagem", "custos", "fees")
            lado = pick(row, "lado", "side", "c/v", "tipo", "tipo de movimentacao", "tipo de movimentação")
            from irpf_local.ledger import classify_movimento

            kind = classify_movimento(lado) if lado else None
            if kind not in {None, "compra", "venda"}:
                continue
            events.append(
                normalize_row(
                    data=_parse_csv_date(pick(row, "data", "data do negocio", "data do negócio", "date")),
                    ticker=ticker,
                    lado=lado,
                    quantidade=parse_decimal_text(pick(row, "quantidade", "qtde", "quantity"), name="quantidade"),
                    preco=parse_decimal_text(pick(row, "preco", "preço", "price"), name="preco"),
                    mercado=pick(row, "mercado") or "VISTA",
                    instituicao=pick(row, "instituicao", "instituição", "corretora", "broker"),
                    taxas=parse_decimal_text(taxas_raw, name="taxas") if taxas_raw else to_decimal("0"),
                    observacao=pick(row, "obs", "observacao", "observação"),
                    source=path.name,
                )
            )
    return events


def _csv_pick(fields: dict[str, str], row: dict[str, str], *aliases: str) -> str:
    for alias in aliases:
        key = fields.get(alias)
        if key is not None and row.get(key) not in (None, ""):
            return str(row[key]).strip()
    return ""


def read_b3_csv(path: Path):
    """Read trades, corporate actions, and proventos from a UTF-8 CSV."""
    from irpf_local.ledger import (
        B3Ledger,
        classify_movimento,
        normalize_corporate_action,
        normalize_provento,
    )

    ledger = B3Ledger()
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise ValueError(f"{path} has no header")
        fields = {name.strip().casefold(): name for name in reader.fieldnames}
        for row in reader:
            ticker = _csv_pick(
                fields, row, "ticker", "codigo", "código", "codigo de negociacao", "código de negociação", "ativo", "produto"
            )
            if not ticker:
                continue
            tipo_raw = _csv_pick(
                fields,
                row,
                "tipo",
                "evento",
                "lado",
                "side",
                "c/v",
                "tipo de movimentacao",
                "tipo de movimentação",
                "tipo de evento",
                "movimentacao",
                "movimentação",
            )
            kind = classify_movimento(tipo_raw) if tipo_raw else None
            data = _parse_csv_date(
                _csv_pick(fields, row, "data", "data do negocio", "data do negócio", "date", "pagamento", "data pagamento")
            )
            instituicao = _csv_pick(fields, row, "instituicao", "instituição", "corretora", "broker")
            if kind in {None, "compra", "venda"}:
                taxas_raw = _csv_pick(fields, row, "taxas", "taxa", "corretagem", "custos", "fees")
                lado = tipo_raw or _csv_pick(fields, row, "lado", "c/v")
                ledger.trades.append(
                    normalize_row(
                        data=data,
                        ticker=ticker,
                        lado=lado,
                        quantidade=parse_decimal_text(
                            _csv_pick(fields, row, "quantidade", "qtde", "quantity"), name="quantidade"
                        ),
                        preco=parse_decimal_text(_csv_pick(fields, row, "preco", "preço", "price"), name="preco"),
                        mercado=_csv_pick(fields, row, "mercado") or "VISTA",
                        instituicao=instituicao,
                        taxas=parse_decimal_text(taxas_raw, name="taxas") if taxas_raw else to_decimal("0"),
                        observacao=_csv_pick(fields, row, "obs", "observacao", "observação"),
                        source=path.name,
                    )
                )
                continue
            if kind in {"desdobramento", "grupamento", "bonificacao"}:
                fator_raw = _csv_pick(fields, row, "fator", "proporcao", "proporção", "ratio")
                qty_raw = _csv_pick(fields, row, "quantidade", "qtde", "quantity")
                custo_raw = _csv_pick(fields, row, "custo", "custo atribuido", "custo atribuído", "preco", "preço", "price")
                ledger.acoes_corporativas.append(
                    normalize_corporate_action(
                        data=data,
                        ticker=ticker,
                        tipo=kind,
                        fator=parse_decimal_text(fator_raw, name="fator") if fator_raw else None,
                        quantidade=parse_decimal_text(qty_raw, name="quantidade") if qty_raw else None,
                        custo_unitario=parse_decimal_text(custo_raw, name="custo") if custo_raw else None,
                        instituicao=instituicao,
                        observacao=_csv_pick(fields, row, "obs", "observacao", "observação"),
                        source=path.name,
                    )
                )
                continue
            qty_raw = _csv_pick(fields, row, "quantidade", "qtde", "quantity")
            valor_raw = _csv_pick(fields, row, "valor", "valor liquido", "valor líquido", "valor da operacao", "valor da operação")
            bruto_raw = _csv_pick(fields, row, "valor_bruto", "valor bruto", "bruto")
            liquido_raw = _csv_pick(fields, row, "valor_liquido", "valor líquido", "liquido", "líquido")
            irrf_raw = _csv_pick(fields, row, "irrf", "imposto retido", "ir")
            ledger.proventos.append(
                normalize_provento(
                    data=data,
                    ticker=ticker,
                    tipo=kind or tipo_raw,
                    quantidade=parse_decimal_text(qty_raw, name="quantidade") if qty_raw else None,
                    valor=parse_decimal_text(valor_raw, name="valor") if valor_raw else None,
                    valor_bruto=parse_decimal_text(bruto_raw, name="valor_bruto") if bruto_raw else None,
                    valor_liquido=parse_decimal_text(liquido_raw, name="valor_liquido") if liquido_raw else None,
                    irrf=parse_decimal_text(irrf_raw, name="irrf") if irrf_raw else None,
                    pagador=_csv_pick(fields, row, "pagador", "fonte pagadora", "emissor") or ticker,
                    instituicao=instituicao,
                    source=path.name,
                )
            )
    ledger.dedup()
    ledger.sort()
    return ledger

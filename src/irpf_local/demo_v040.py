"""Synthetic Zero-PII datasets for deductions, crypto, foreign assets, and audit."""

from __future__ import annotations

import json
from pathlib import Path

from irpf_local.tabular import write_csv

CRIPTO_HEADER = ["data", "ativo", "operacao", "quantidade", "preco_unitario", "taxas"]
CRIPTO_ROWS = [
    ["2026-01-08", "BTC", "compra", "0.20", "350000.00", "40.00"],
    ["2026-01-20", "ETH", "compra", "4.00", "12000.00", "25.00"],
    ["2026-01-22", "USDT", "compra", "2000.00", "5.10", "5.00"],
    ["2026-02-10", "BTC", "venda", "0.05", "380000.00", "20.00"],
    ["2026-03-12", "ETH", "venda", "3.50", "14000.00", "30.00"],
    ["2026-04-05", "SOL", "compra", "40.00", "600.00", "15.00"],
    ["2026-06-18", "SOL", "venda", "10.00", "720.00", "10.00"],
]

EXTERIOR_HEADER = [
    "ticker",
    "pais",
    "operacao",
    "data",
    "quantidade",
    "preco",
    "moeda",
    "ptax",
    "imposto_exterior",
    "taxas",
]
EXTERIOR_ROWS = [
    ["AAPL", "US", "compra", "2026-01-15", "20", "180.00", "USD", "5.20", "0", "1.00"],
    ["VOO", "US", "compra", "2026-02-03", "8", "500.00", "USD", "5.15", "0", "1.00"],
    ["AAPL", "US", "dividendo", "2026-03-10", "20", "0.25", "USD", "5.10", "1.50", "0"],
    ["AAPL", "US", "venda", "2026-05-20", "5", "200.00", "USD", "5.30", "0", "1.00"],
    ["O", "US", "compra", "2026-04-11", "30", "55.00", "USD", "5.25", "0", "1.00"],
    ["O", "US", "dividendo", "2026-07-15", "30", "0.26", "USD", "5.40", "2.34", "0"],
    ["VOO", "US", "venda", "2026-08-08", "2", "480.00", "USD", "5.35", "0", "1.00"],
]


def write_demo_cripto_csv(path: Path) -> Path:
    return write_csv(path, CRIPTO_HEADER, CRIPTO_ROWS)


def write_demo_exterior_csv(path: Path) -> Path:
    return write_csv(path, EXTERIOR_HEADER, EXTERIOR_ROWS)


def demo_cripto_csv_text() -> str:
    lines = [",".join(CRIPTO_HEADER)]
    lines.extend(",".join(row) for row in CRIPTO_ROWS)
    return "\n".join(lines) + "\n"


def demo_exterior_csv_text() -> str:
    lines = [",".join(EXTERIOR_HEADER)]
    lines.extend(",".join(row) for row in EXTERIOR_ROWS)
    return "\n".join(lines) + "\n"


def write_demo_deducoes_json(path: Path) -> Path:
    from irpf_local.deducoes import DEMO_DEDUCOES

    path.write_text(json.dumps(DEMO_DEDUCOES, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path

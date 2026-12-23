"""Offline CSV/JSON readers that keep money as Decimal strings."""

from __future__ import annotations

import csv
import io
import json
from datetime import date, datetime
from pathlib import Path
from typing import Any

from irpf_local.decimal_utils import parse_decimal_text


class TabularError(ValueError):
    """Raised when a local CSV or JSON file cannot be parsed."""


def _reject_json_float(value: str) -> Any:
    raise TabularError(
        f"JSON floating-point number {value!r} is not allowed; store decimals as strings"
    )


def parse_date(value: Any, *, name: str = "data") -> date:
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    text = str(value or "").strip()
    if not text:
        raise TabularError(f"{name} is missing")
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    raise TabularError(f"{name} is not a valid date: {value!r}")


def money_field(row: dict[str, Any], *keys: str, default: str | None = "0") -> Any:
    for key in keys:
        if key in row and row[key] not in (None, ""):
            return parse_decimal_text(row[key], name=key)
    if default is None:
        raise TabularError(f"missing field: {keys[0]}")
    return parse_decimal_text(default, name=keys[0])


def text_field(row: dict[str, Any], *keys: str, default: str = "") -> str:
    for key in keys:
        if key in row and row[key] not in (None, ""):
            return str(row[key]).strip()
    return default


def load_records(path: Path) -> list[dict[str, Any]]:
    suffix = path.suffix.lower()
    if suffix == ".json":
        payload = json.loads(path.read_text(encoding="utf-8"), parse_float=_reject_json_float, parse_constant=_reject_json_float)
        if isinstance(payload, dict):
            for key in ("operacoes", "eventos", "registros", "items"):
                if key in payload:
                    payload = payload[key]
                    break
        if not isinstance(payload, list):
            raise TabularError("JSON deve ser uma lista ou um objeto com a chave operacoes")
        records = []
        for index, item in enumerate(payload):
            if not isinstance(item, dict):
                raise TabularError(f"registro {index} deve ser um objeto")
            records.append(item)
        return records
    if suffix != ".csv":
        raise TabularError("envie um arquivo .csv ou .json")
    text = path.read_text(encoding="utf-8-sig")
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise TabularError("CSV sem cabeçalho")
    return [{(key or "").strip(): (value or "").strip() for key, value in row.items()} for row in reader]


def write_csv(path: Path, header: list[str], rows: list[list[str]]) -> Path:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        writer.writerows(rows)
    return path

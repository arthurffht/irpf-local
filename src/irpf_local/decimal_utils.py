"""Decimal-only numeric helpers. Binary floating point is rejected."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any

TWOPLACES = Decimal("0.01")
EIGHTPLACES = Decimal("0.00000001")
ZERO = Decimal("0")


class FloatRejectedError(TypeError):
    """Raised when a float value is supplied to a Decimal-only API."""


def reject_float(value: Any, *, name: str = "value") -> None:
    if isinstance(value, float):
        raise FloatRejectedError(
            f"{name} must not be a float; pass a decimal string, int, or Decimal"
        )


def _finite(value: Decimal, name: str) -> Decimal:
    if not value.is_finite():
        raise ValueError(f"{name} is not a valid decimal: {value!r}")
    return value


def to_decimal(value: Any, *, name: str = "value") -> Decimal:
    """Convert *value* to Decimal. Floats are rejected explicitly."""
    reject_float(value, name=name)
    if isinstance(value, Decimal):
        return _finite(value, name)
    if isinstance(value, bool):
        raise TypeError(f"{name} must not be a boolean")
    if isinstance(value, int):
        return Decimal(value)
    if isinstance(value, str):
        text = value.strip()
        if not text:
            raise ValueError(f"{name} is empty")
        try:
            return _finite(Decimal(text), name)
        except InvalidOperation as exc:
            raise ValueError(f"{name} is not a valid decimal: {value!r}") from exc
    raise TypeError(f"{name} must be Decimal, int, or str; got {type(value).__name__}")


def parse_decimal_text(value: Any, *, name: str = "value") -> Decimal:
    """Parse spreadsheet or CSV numeric text, including Brazilian formats."""
    reject_float(value, name=name)
    if isinstance(value, Decimal):
        return _finite(value, name)
    if isinstance(value, int) and not isinstance(value, bool):
        return Decimal(value)
    if value is None:
        raise ValueError(f"{name} is missing")
    text = str(value).strip()
    if not text:
        raise ValueError(f"{name} is empty")
    text = text.replace("R$", "").replace(" ", "").replace("\u00a0", "")
    if "," in text and "." in text:
        if text.rfind(",") > text.rfind("."):
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
    elif "," in text:
        text = text.replace(".", "").replace(",", ".")
    try:
        return _finite(Decimal(text), name)
    except InvalidOperation as exc:
        raise ValueError(f"{name} is not a valid decimal: {value!r}") from exc


def money(value: Any, *, name: str = "value") -> Decimal:
    return to_decimal(value, name=name).quantize(TWOPLACES, rounding=ROUND_HALF_UP)


def quantize_money(value: Decimal) -> Decimal:
    reject_float(value, name="value")
    return value.quantize(TWOPLACES, rounding=ROUND_HALF_UP)


def quantize_qty(value: Decimal) -> Decimal:
    reject_float(value, name="value")
    return value.quantize(EIGHTPLACES, rounding=ROUND_HALF_UP)


def decimal_to_str(value: Decimal) -> str:
    reject_float(value, name="value")
    return format(value, "f")

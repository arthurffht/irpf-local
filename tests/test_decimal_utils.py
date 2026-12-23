from __future__ import annotations

import unittest
from decimal import Decimal

from irpf_local.decimal_utils import (
    FloatRejectedError,
    money,
    parse_decimal_text,
    to_decimal,
)


class DecimalUtilsTests(unittest.TestCase):
    def test_rejects_float(self) -> None:
        with self.assertRaises(FloatRejectedError):
            to_decimal(1.23)
        with self.assertRaises(FloatRejectedError):
            parse_decimal_text(1.23)

    def test_accepts_string_and_int(self) -> None:
        self.assertEqual(to_decimal("10.50"), Decimal("10.50"))
        self.assertEqual(to_decimal(10), Decimal(10))

    def test_brazilian_format(self) -> None:
        self.assertEqual(parse_decimal_text("1.234,56"), Decimal("1234.56"))
        self.assertEqual(parse_decimal_text("20.000,01"), Decimal("20000.01"))

    def test_money_half_up(self) -> None:
        self.assertEqual(money("1.225"), Decimal("1.23"))
        self.assertEqual(money("1.224"), Decimal("1.22"))


if __name__ == "__main__":
    unittest.main()

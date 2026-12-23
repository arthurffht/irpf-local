from __future__ import annotations

import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from irpf_local.b3_xlsx import merge_trade_files, read_b3_xlsx
from xlsx_factory import B3_HEADER, write_xlsx


class XlsxReaderTests(unittest.TestCase):
    def test_shared_strings_and_brazilian_numbers(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "jan.xlsx"
            write_xlsx(
                path,
                [
                    B3_HEADER,
                    ["15/01/2026", "Compra", "Mercado à Vista", "", "XP", "PETR4", "100", "10,50", "1.050,00"],
                    ["16/01/2026", "Venda", "Mercado à Vista", "", "XP", "PETR4", "100", "11,00", "1.100,00"],
                ],
                shared=True,
            )
            events = read_b3_xlsx(path)
            self.assertEqual(len(events), 2)
            self.assertEqual(events[0].ticker, "PETR4")
            self.assertEqual(events[0].preco, Decimal("10.50"))
            self.assertEqual(events[1].lado, "V")

    def test_inline_strings(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "inline.xlsx"
            write_xlsx(
                path,
                [
                    B3_HEADER,
                    ["2026-02-10", "C", "VISTA", "", "CLEAR", "VALE3", "10", "50.00", "500.00"],
                ],
                shared=False,
            )
            events = read_b3_xlsx(path)
            self.assertEqual(events[0].quantidade, Decimal("10"))

    def test_merge_and_dedup(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            a = Path(tmp) / "a.xlsx"
            b = Path(tmp) / "b.xlsx"
            rows = [
                B3_HEADER,
                ["15/01/2026", "Compra", "VISTA", "", "XP", "PETR4", "100", "10,00", "1000,00"],
            ]
            write_xlsx(a, rows)
            write_xlsx(
                b,
                rows
                + [["20/02/2026", "Venda", "VISTA", "", "XP", "PETR4", "100", "12,00", "1200,00"]],
            )
            merged = merge_trade_files([a, b])
            self.assertEqual(len(merged), 2)


if __name__ == "__main__":
    unittest.main()

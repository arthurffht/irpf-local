from __future__ import annotations

import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from irpf_local.normalize import read_trades_csv


class CsvNormalizerTests(unittest.TestCase):
    def test_csv_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ops.csv"
            path.write_text(
                "data,lado,ticker,quantidade,preco,instituicao,taxas\n"
                "2026-01-05,C,PETR4,100,10.50,XP,1.20\n"
                "2026-01-06,V,PETR4,100,11.00,XP,0\n",
                encoding="utf-8",
            )
            events = read_trades_csv(path)
            self.assertEqual(len(events), 2)
            self.assertEqual(events[0].taxas, Decimal("1.20"))
            self.assertEqual(events[0].classe, "acao")


if __name__ == "__main__":
    unittest.main()

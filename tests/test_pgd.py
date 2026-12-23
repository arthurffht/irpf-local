from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from irpf_local.cli import main
from irpf_local.demo_portfolio import write_demo_xlsx
from irpf_local.pgd import build_pgd_report


class PgdReportTests(unittest.TestCase):
    def test_demo_pgd_fichas(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = write_demo_xlsx(Path(tmp) / "demo-carteira.xlsx")
            payload = build_pgd_report([path], year=2026)
        tickers = {item["ticker"]: item for item in payload["bens_e_direitos"]}
        self.assertEqual(tickers["PETR4"]["grupo"], "03")
        self.assertEqual(tickers["PETR4"]["codigo"], "01")
        self.assertEqual(tickers["HGLG11"]["grupo"], "07")
        self.assertEqual(tickers["HGLG11"]["codigo"], "03")
        self.assertEqual(tickers["BOVA11"]["grupo"], "07")
        self.assertEqual(tickers["BOVA11"]["codigo"], "09")
        self.assertIn("Discriminação", payload["texto"])
        self.assertIn("PETR4", tickers["PETR4"]["discriminacao"])
        isentos = {item["codigo"]: item["valor"] for item in payload["rendimentos_isentos"]}
        self.assertEqual(isentos["09"], "60120.00")
        self.assertEqual(isentos["26"], "45.00")
        from decimal import Decimal

        self.assertGreater(Decimal(isentos["20"]), Decimal("0"))
        exclusiva = payload["rendimentos_exclusivos"][0]
        self.assertEqual(exclusiva["codigo"], "10")
        self.assertEqual(exclusiva["valor_liquido"], "850.00")
        self.assertTrue(payload["renda_variavel"])
        self.assertTrue(payload["proventos"]["alertas_art_6a"])
        self.assertTrue(payload["legal_basis"])
        self.assertIn("Decreto-Lei nº 9.295/1946", payload["disclaimer"])

    def test_cli_pgd_demo_json_and_text(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            self.assertEqual(main(["pgd", "--demo", "--json", "--year", "2026"]), 0)
        payload = json.loads(buf.getvalue())
        self.assertEqual(payload["ano_calendario"], 2026)
        self.assertTrue(payload["bens_e_direitos"])
        buf = io.StringIO()
        with redirect_stdout(buf):
            self.assertEqual(main(["pgd", "--demo"]), 0)
        text = buf.getvalue()
        self.assertIn("BENS E DIREITOS", text)
        self.assertIn("Código 20", text)
        self.assertIn("DARF 6015", text)


if __name__ == "__main__":
    unittest.main()

from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from irpf_local.cli import main
from irpf_local.cripto import assess_cripto, parse_cripto_records
from irpf_local.demo_v040 import write_demo_cripto_csv


class CriptoTests(unittest.TestCase):
    def test_monthly_exemption_boundary(self) -> None:
        events = parse_cripto_records(
            [
                {
                    "data": "2026-01-05",
                    "ativo": "BTC",
                    "operacao": "compra",
                    "quantidade": "1",
                    "preco_unitario": "30000.00",
                    "taxas": "0",
                },
                {
                    "data": "2026-02-10",
                    "ativo": "BTC",
                    "operacao": "venda",
                    "quantidade": "1",
                    "preco_unitario": "35000.00",
                    "taxas": "0",
                },
            ]
        )
        result = assess_cripto(events, year=2026)
        self.assertEqual(result["meses"][0]["vendas"], "35000.00")
        self.assertTrue(result["meses"][0]["isencao_35k"])
        self.assertEqual(result["totais"]["imposto_devido"], "0.00")

        taxed = assess_cripto(
            parse_cripto_records(
                [
                    {
                        "data": "2026-01-05",
                        "ativo": "BTC",
                        "operacao": "compra",
                        "quantidade": "1",
                        "preco_unitario": "30000.00",
                        "taxas": "0",
                    },
                    {
                        "data": "2026-02-10",
                        "ativo": "BTC",
                        "operacao": "venda",
                        "quantidade": "1",
                        "preco_unitario": "35000.01",
                        "taxas": "0",
                    },
                ]
            ),
            year=2026,
        )
        self.assertFalse(taxed["meses"][0]["isencao_35k"])
        self.assertEqual(taxed["meses"][0]["imposto"], "750.00")

    def test_pgd_codes_and_weighted_average(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = write_demo_cripto_csv(Path(tmp) / "demo-cripto.csv")
            buf = io.StringIO()
            with redirect_stdout(buf):
                self.assertEqual(main(["cripto", "--file", str(path), "--format", "json"]), 0)
        payload = json.loads(buf.getvalue())
        codes = {item["ativo"]: item["grupo_codigo"] for item in payload["bens_e_direitos"]}
        self.assertEqual(codes["BTC"], "08/01")
        self.assertEqual(codes["USDT"], "08/03")
        self.assertEqual(codes["SOL"], "08/02")
        march = next(item for item in payload["meses"] if item["ano_mes"] == "2026-03")
        self.assertFalse(march["isencao_35k"])

    def test_cli_demo(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            self.assertEqual(main(["cripto", "--demo", "--format", "json"]), 0)
        self.assertIn("08/01", buf.getvalue())


if __name__ == "__main__":
    unittest.main()

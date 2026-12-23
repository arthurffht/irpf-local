from __future__ import annotations

import io
import json
import unittest
from contextlib import redirect_stdout
from decimal import Decimal

from irpf_local.cli import main
from irpf_local.exterior import assess_exterior, parse_exterior_records


class ExteriorTests(unittest.TestCase):
    def test_us_withholding_credit_capped_at_fifteen_percent(self) -> None:
        events = parse_exterior_records(
            [
                {
                    "ticker": "AAPL",
                    "pais": "US",
                    "operacao": "dividendo",
                    "data": "2026-03-10",
                    "quantidade": "10",
                    "preco": "10.00",
                    "moeda": "USD",
                    "ptax": "5.00",
                    "imposto_exterior": "30.00",
                }
            ]
        )
        result = assess_exterior(events, year=2026)
        self.assertEqual(result["totais"]["dividendos"], "500.00")
        self.assertEqual(result["totais"]["imposto_bruto"], "75.00")
        self.assertEqual(result["totais"]["imposto_exterior"], "150.00")
        self.assertEqual(result["totais"]["credito_imposto_exterior"], "75.00")
        self.assertEqual(result["totais"]["imposto_a_pagar"], "0.00")

    def test_loss_offset_and_carry_forward(self) -> None:
        events = parse_exterior_records(
            [
                {
                    "ticker": "VOO",
                    "pais": "US",
                    "operacao": "compra",
                    "data": "2026-01-10",
                    "quantidade": "10",
                    "preco": "100.00",
                    "moeda": "USD",
                    "ptax": "5.00",
                    "imposto_exterior": "0",
                },
                {
                    "ticker": "VOO",
                    "pais": "US",
                    "operacao": "venda",
                    "data": "2026-06-10",
                    "quantidade": "10",
                    "preco": "80.00",
                    "moeda": "USD",
                    "ptax": "5.00",
                    "imposto_exterior": "0",
                },
            ]
        )
        result = assess_exterior(events, year=2026)
        self.assertEqual(result["totais"]["perdas_realizadas"], "1000.00")
        self.assertEqual(result["totais"]["prejuizo_a_transportar"], "1000.00")
        self.assertEqual(result["totais"]["imposto_a_pagar"], "0.00")

        gain_events = parse_exterior_records(
            [
                {
                    "ticker": "VOO",
                    "pais": "US",
                    "operacao": "compra",
                    "data": "2026-01-10",
                    "quantidade": "10",
                    "preco": "100.00",
                    "moeda": "USD",
                    "ptax": "5.00",
                    "imposto_exterior": "0",
                },
                {
                    "ticker": "VOO",
                    "pais": "US",
                    "operacao": "venda",
                    "data": "2026-06-10",
                    "quantidade": "10",
                    "preco": "130.00",
                    "moeda": "USD",
                    "ptax": "5.00",
                    "imposto_exterior": "0",
                },
            ]
        )
        carried = assess_exterior(gain_events, year=2026, prejuizo_anterior="1000.00")
        self.assertEqual(carried["totais"]["ganhos_realizados"], "1500.00")
        self.assertEqual(carried["totais"]["prejuizo_compensado"], "1000.00")
        self.assertEqual(carried["totais"]["base_calculo"], "500.00")
        self.assertEqual(carried["totais"]["imposto_a_pagar"], "75.00")
        self.assertEqual(Decimal(carried["totais"]["prejuizo_a_transportar"]), Decimal("0"))

    def test_cli_demo_json(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            self.assertEqual(main(["exterior", "--demo", "--format", "json"]), 0)
        payload = json.loads(buf.getvalue())
        self.assertEqual(payload["ano_calendario"], 2026)
        self.assertTrue(payload["legal_basis"])
        self.assertIn("Lei nº 14.754/2023", payload["disclaimer"])


if __name__ == "__main__":
    unittest.main()

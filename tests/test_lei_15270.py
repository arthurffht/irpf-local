from __future__ import annotations

import unittest
from decimal import Decimal

from irpf_local.decimal_utils import FloatRejectedError
from irpf_local.lei_15270 import (
    aliquota_minima,
    irrf_dividendos_mensal,
    simular_2026,
)
from irpf_local.rules_loader import load_rules


class Lei15270Tests(unittest.TestCase):
    def test_monthly_exemption_at_5000(self) -> None:
        result = simular_2026(renda_mensal="5000.00")
        self.assertEqual(result["totais"]["imposto_mensal_devido"], "0.00")

    def test_monthly_receita_example_6000(self) -> None:
        result = simular_2026(renda_mensal="6000.00")
        by_code = {item["codigo"]: item for item in result["itens"]}
        self.assertEqual(by_code["imposto_tabela_mensal"]["valor"], "574.29")
        self.assertEqual(by_code["reducao_art_3a"]["valor"], "179.75")
        self.assertEqual(result["totais"]["imposto_mensal_devido"], "394.54")
        self.assertEqual(by_code["reducao_art_3a"]["verification_status"], "verified")

    def test_no_reduction_above_7350(self) -> None:
        result = simular_2026(renda_mensal="8000.00")
        by_code = {item["codigo"]: item for item in result["itens"]}
        self.assertEqual(by_code["reducao_art_3a"]["valor"], "0.00")
        self.assertGreater(Decimal(result["totais"]["imposto_mensal_devido"]), Decimal("0"))

    def test_annual_exemption_at_60000(self) -> None:
        result = simular_2026(renda_anual="60000.00")
        self.assertEqual(result["totais"]["imposto_anual_devido"], "0.00")

    def test_dividend_threshold(self) -> None:
        rules = load_rules()
        self.assertEqual(irrf_dividendos_mensal(Decimal("50000.00"), rules), Decimal("0"))
        self.assertEqual(irrf_dividendos_mensal(Decimal("50000.01"), rules), Decimal("5000.00"))

    def test_minimum_tax_aliquot(self) -> None:
        rules = load_rules()
        self.assertEqual(aliquota_minima(Decimal("600000.00"), rules), Decimal("0"))
        self.assertEqual(aliquota_minima(Decimal("1200000.00"), rules), Decimal("0.10"))
        mid = aliquota_minima(Decimal("900000.00"), rules)
        self.assertEqual(mid, Decimal("0.05"))

    def test_rejects_float(self) -> None:
        with self.assertRaises(FloatRejectedError):
            simular_2026(renda_mensal=6000.00)  # type: ignore[arg-type]

    def test_items_have_legal_basis(self) -> None:
        result = simular_2026(
            renda_mensal="7350.00",
            renda_anual="88200.00",
            dividendos_mensais="51000.00",
        )
        for item in result["itens"]:
            self.assertTrue(item["legal_basis"])
            self.assertIn("verification_status", item)


if __name__ == "__main__":
    unittest.main()

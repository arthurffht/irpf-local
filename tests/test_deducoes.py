from __future__ import annotations

import io
import json
import unittest
from contextlib import redirect_stdout
from decimal import Decimal

from irpf_local.cli import main
from irpf_local.deducoes import comparar_modelos, demo_deducoes
from irpf_local.lei_15270 import simular_2026


class DeducoesTests(unittest.TestCase):
    def test_pgbl_twelve_percent_cap(self) -> None:
        result = comparar_modelos(
            renda_tributavel_anual="100000.00",
            pgbl="20000.00",
        )
        self.assertEqual(result["deducoes"]["pgbl_teto"], "12000.00")
        self.assertEqual(result["deducoes"]["pgbl_dedutivel"], "12000.00")
        self.assertEqual(result["deducoes"]["pgbl_excesso"], "8000.00")
        self.assertTrue(any("PGBL" in aviso for aviso in result["avisos"]))

    def test_education_cap_per_person(self) -> None:
        result = comparar_modelos(
            renda_tributavel_anual="90000.00",
            despesas_educacao=[
                {"pessoa": "titular", "valor": "5000.00"},
                {"pessoa": "dependente_1", "valor": "1000.00"},
            ],
        )
        itens = {item["pessoa"]: item for item in result["deducoes"]["educacao_por_pessoa"]}
        self.assertEqual(itens["titular"]["dedutivel"], "3561.50")
        self.assertEqual(itens["titular"]["excesso"], "1438.50")
        self.assertEqual(itens["dependente_1"]["dedutivel"], "1000.00")
        self.assertEqual(result["deducoes"]["educacao_dedutivel"], "4561.50")

    def test_simplified_matches_annual_simulator(self) -> None:
        result = comparar_modelos(renda_tributavel_anual="78000.00")
        simulated = simular_2026(renda_anual="78000.00")
        self.assertEqual(
            result["simplificada"]["imposto_devido"],
            simulated["totais"]["imposto_anual_devido"],
        )
        self.assertEqual(result["simplificada"]["reducao_art_11a"], "974.88")

    def test_annual_reduction_applies_to_both_models(self) -> None:
        result = comparar_modelos(
            renda_tributavel_anual="78000.00",
            despesas_medicas="10000.00",
            irrf_retido="1000.00",
        )
        self.assertGreater(Decimal(result["completa"]["reducao_art_11a"]), Decimal("0"))
        self.assertGreater(Decimal(result["simplificada"]["reducao_art_11a"]), Decimal("0"))
        self.assertEqual(result["completa"]["irrf_e_carne_leao"], "1000.00")

    def test_recommendation_and_effective_rate(self) -> None:
        result = demo_deducoes()
        self.assertIn(result["recomendacao"]["modelo"], {"completa", "simplificada", "empate"})
        self.assertTrue(result["legal_basis"])
        self.assertIn("Decreto-Lei nº 9.295/1946", result["disclaimer"])
        self.assertEqual(result["deducoes"]["desconto_simplificado"], "17640.00")

    def test_cli_demo_json(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            self.assertEqual(main(["deducoes", "--demo", "--format", "json"]), 0)
        payload = json.loads(buf.getvalue())
        self.assertEqual(payload["ano_calendario"], 2026)
        self.assertIn("recomendacao", payload)


if __name__ == "__main__":
    unittest.main()

from __future__ import annotations

import unittest

from irpf_local.rules_loader import check_rules, load_assets, load_rules


class RulesTests(unittest.TestCase):
    def test_check_rules(self) -> None:
        result = check_rules()
        self.assertTrue(result["ok"])
        self.assertEqual(result["darf"], "6015")
        self.assertGreaterEqual(result["ativos"], 10)

    def test_legal_basis_present(self) -> None:
        rules = load_rules()
        self.assertTrue(rules["darf"]["legal_basis"])
        self.assertTrue(rules["lei_15270"]["art_16a"]["legal_basis"])
        assets = load_assets()
        self.assertEqual(assets["ativos"]["PETR4"], "acao")
        self.assertEqual(assets["ativos"]["HGLG11"], "fii")
        self.assertEqual(assets["ativos"]["VGIA11"], "fiagro")


if __name__ == "__main__":
    unittest.main()

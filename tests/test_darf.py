from __future__ import annotations

import json
import tempfile
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path

from irpf_local.darf import assess_months, run_b3
from irpf_local.normalize import normalize_row
from irpf_local.portfolio import build_monthly_results, load_posicao_inicial
from xlsx_factory import B3_HEADER, write_xlsx


def trade(day: date, ticker: str, lado: str, qty: str, preco: str, inst: str = "XP"):
    return normalize_row(
        data=day,
        ticker=ticker,
        lado=lado,
        quantidade=Decimal(qty),
        preco=Decimal(preco),
        instituicao=inst,
    )


class DarfEngineTests(unittest.TestCase):
    def test_exemption_cliff_20000(self) -> None:
        events = [
            trade(date(2026, 1, 5), "PETR4", "C", "1000", "10.00"),
            trade(date(2026, 2, 10), "PETR4", "V", "1000", "20.00"),
        ]
        months, _ = build_monthly_results(events)
        assessed, *_ = assess_months(months)
        feb = next(item for item in assessed if item.ano_mes == "2026-02")
        self.assertEqual(feb.vendas_acoes_swing, Decimal("20000.00"))
        self.assertTrue(feb.isencao_acoes)
        self.assertEqual(feb.imposto_bruto, Decimal("0.00"))

    def test_exemption_cliff_20000_01(self) -> None:
        events = [
            trade(date(2026, 1, 5), "PETR4", "C", "1000", "10.00"),
            trade(date(2026, 2, 10), "PETR4", "V", "1000", "20.01"),
        ]
        months, _ = build_monthly_results(events)
        assessed, *_ = assess_months(months)
        feb = next(item for item in assessed if item.ano_mes == "2026-02")
        self.assertEqual(feb.vendas_acoes_swing, Decimal("20010.00"))
        self.assertFalse(feb.isencao_acoes)
        self.assertGreater(feb.imposto_bruto, Decimal("0.00"))

    def test_darf_accumulation_under_10(self) -> None:
        events = [
            trade(date(2026, 1, 5), "VALE3", "C", "1000", "20.00"),
            trade(date(2026, 3, 10), "VALE3", "V", "1000", "20.04"),
            trade(date(2026, 4, 10), "PETR4", "C", "1000", "10.00"),
            trade(date(2026, 4, 20), "PETR4", "V", "1000", "20.10"),
        ]
        months, _ = build_monthly_results(events)
        assessed, *_ = assess_months(months)
        march = next(item for item in assessed if item.ano_mes == "2026-03")
        april = next(item for item in assessed if item.ano_mes == "2026-04")
        self.assertEqual(march.imposto_apos_irrf, Decimal("6.00"))
        self.assertEqual(march.darf_a_pagar, Decimal("0.00"))
        self.assertEqual(march.darf_acumulado_proximo, Decimal("6.00"))
        self.assertEqual(april.darf_acumulado_anterior, Decimal("6.00"))
        self.assertGreaterEqual(april.darf_a_pagar, Decimal("10.00"))

    def test_loss_buckets_are_isolated(self) -> None:
        events = [
            trade(date(2026, 1, 5), "PETR4", "C", "1000", "30.00"),
            trade(date(2026, 1, 20), "PETR4", "V", "1000", "25.00"),
            trade(date(2026, 2, 5), "HGLG11", "C", "100", "100.00"),
            trade(date(2026, 2, 20), "HGLG11", "V", "100", "150.00"),
            trade(date(2026, 3, 2), "VALE3", "C", "100", "10.00", inst="XP"),
            trade(date(2026, 3, 2), "VALE3", "V", "100", "12.00", inst="XP"),
        ]
        months, _ = build_monthly_results(events)
        assessed, prejuizo, *_ = assess_months(months)
        feb = next(item for item in assessed if item.ano_mes == "2026-02")
        march = next(item for item in assessed if item.ano_mes == "2026-03")
        self.assertGreater(feb.imposto_fii, Decimal("0.00"))
        self.assertEqual(feb.prejuizo_compensado_fii, Decimal("0.00"))
        self.assertGreater(prejuizo["operacoes_comuns"], Decimal("0.00"))
        self.assertGreater(march.imposto_day_trade, Decimal("0.00"))
        self.assertEqual(march.prejuizo_compensado_day_trade, Decimal("0.00"))

    def test_optional_opening_position(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            pos = Path(tmp) / "posicao_inicial.json"
            pos.write_text(
                json.dumps({"PETR4": {"quantidade": "100", "preco_medio": "10.00"}}),
                encoding="utf-8",
            )
            opening = load_posicao_inicial(pos)
            events = [trade(date(2026, 5, 10), "PETR4", "V", "100", "30.00")]
            months, positions = build_monthly_results(events, posicao_inicial=opening)
            assessed, *_ = assess_months(months)
            may = assessed[0]
            self.assertEqual(may.vendas_acoes_swing, Decimal("3000.00"))
            self.assertTrue(may.isencao_acoes)
            self.assertEqual(positions["PETR4"].quantidade, Decimal("0"))

    def test_run_b3_xlsx(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ops.xlsx"
            write_xlsx(
                path,
                [
                    B3_HEADER,
                    ["05/01/2026", "Compra", "VISTA", "", "XP", "PETR4", "1000", "10,00", "10000,00"],
                    ["10/02/2026", "Venda", "VISTA", "", "XP", "PETR4", "1000", "20,01", "20010,00"],
                ],
            )
            report = run_b3([path])
            feb = next(item for item in report.meses if item.ano_mes == "2026-02")
            self.assertFalse(feb.isencao_acoes)
            self.assertEqual(report.eventos, 2)


if __name__ == "__main__":
    unittest.main()

from __future__ import annotations

import tempfile
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path

from irpf_local.b3_xlsx import merge_b3_files, read_b3_workbook
from irpf_local.darf import run_b3
from irpf_local.ledger import normalize_corporate_action, normalize_provento
from irpf_local.normalize import normalize_row, read_b3_csv
from irpf_local.portfolio import Position, apply_corporate_action, build_monthly_results
from irpf_local.proventos import assess_proventos
from xlsx_factory import B3_HEADER, write_xlsx


def trade(day: date, ticker: str, lado: str, qty: str, preco: str):
    return normalize_row(
        data=day,
        ticker=ticker,
        lado=lado,
        quantidade=Decimal(qty),
        preco=Decimal(preco),
        instituicao="CORRETORA DEMO",
    )


class CorporateActionTests(unittest.TestCase):
    def test_split_preserves_cost_basis(self) -> None:
        position = Position(quantidade=Decimal("100"), custo_total=Decimal("3000"))
        apply_corporate_action(
            position,
            normalize_corporate_action(
                data=date(2026, 3, 1),
                ticker="PETR4",
                tipo="desdobramento",
                fator=Decimal("2"),
            ),
        )
        self.assertEqual(position.quantidade, Decimal("200"))
        self.assertEqual(position.custo_total, Decimal("3000"))
        self.assertEqual(position.preco_medio, Decimal("15"))

    def test_reverse_split_preserves_cost_basis(self) -> None:
        position = Position(quantidade=Decimal("90"), custo_total=Decimal("5400"))
        apply_corporate_action(
            position,
            normalize_corporate_action(
                data=date(2026, 4, 1),
                ticker="VALE3",
                tipo="grupamento",
                fator=Decimal("3"),
            ),
        )
        self.assertEqual(position.quantidade, Decimal("30"))
        self.assertEqual(position.custo_total, Decimal("5400"))
        self.assertEqual(position.preco_medio, Decimal("180"))

    def test_bonus_updates_weighted_average(self) -> None:
        position = Position(quantidade=Decimal("100"), custo_total=Decimal("3000"))
        apply_corporate_action(
            position,
            normalize_corporate_action(
                data=date(2026, 5, 1),
                ticker="PETR4",
                tipo="bonificacao",
                quantidade=Decimal("10"),
                custo_unitario=Decimal("0"),
            ),
        )
        self.assertEqual(position.quantidade, Decimal("110"))
        self.assertEqual(position.custo_total, Decimal("3000"))

    def test_split_does_not_create_darf_sale(self) -> None:
        events = [
            trade(date(2026, 1, 5), "PETR4", "C", "100", "10.00"),
            trade(date(2026, 3, 10), "PETR4", "V", "100", "12.00"),
        ]
        actions = [
            normalize_corporate_action(
                data=date(2026, 2, 1),
                ticker="PETR4",
                tipo="desdobramento",
                fator=Decimal("2"),
            )
        ]
        months, positions = build_monthly_results(events, acoes_corporativas=actions)
        self.assertEqual(positions["PETR4"].quantidade, Decimal("100"))
        self.assertEqual(positions["PETR4"].custo_total, Decimal("500.00"))
        march = next(item for item in months if item.ano_mes == "2026-03")
        self.assertEqual(march.vendas_acoes_swing, Decimal("1200.00"))
        self.assertEqual(march.resultado_acoes_swing, Decimal("700.00"))

    def test_xlsx_and_csv_ledger(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            xlsx = Path(tmp) / "carteira.xlsx"
            write_xlsx(
                xlsx,
                [
                    B3_HEADER,
                    ["05/01/2026", "Compra", "VISTA", "", "XP", "PETR4", "100", "10,00", "1000,00"],
                ],
                extra_sheets=[
                    (
                        "Movimentacao",
                        [
                            ["Data", "Tipo de Movimentação", "Código de Negociação", "Quantidade", "Fator", "Preço", "Instituição"],
                            ["01/02/2026", "Desdobramento", "PETR4", "", "2", "", "XP"],
                            ["10/02/2026", "Bonificação", "PETR4", "10", "", "0,00", "XP"],
                        ],
                    ),
                    (
                        "Proventos",
                        [
                            ["Data", "Tipo de Evento", "Código de Negociação", "Quantidade", "Valor", "Pagador", "Instituição"],
                            ["15/02/2026", "Dividendo", "PETR4", "210", "60.000,00", "PETR4", "XP"],
                            ["16/02/2026", "Juros Sobre Capital Próprio", "PETR4", "210", "850,00", "PETR4", "XP"],
                            ["20/02/2026", "Rendimento", "HGLG11", "10", "45,00", "HGLG11", "XP"],
                        ],
                    ),
                ],
            )
            ledger = read_b3_workbook(xlsx)
            self.assertEqual(len(ledger.trades), 1)
            self.assertEqual(len(ledger.acoes_corporativas), 2)
            self.assertEqual(len(ledger.proventos), 3)
            report = run_b3([xlsx])
            self.assertEqual(report.posicoes["PETR4"].quantidade, Decimal("210"))
            self.assertEqual(report.posicoes["PETR4"].custo_total, Decimal("1000.00"))
            resumo = assess_proventos(ledger.proventos, year=2026)
            self.assertEqual(resumo["totais"]["dividendos"], "60000.00")
            self.assertEqual(resumo["totais"]["jcp_liquido"], "850.00")
            self.assertEqual(resumo["totais"]["jcp_bruto"], "1000.00")
            self.assertTrue(resumo["alertas_art_6a"])
            self.assertEqual(resumo["alertas_art_6a"][0]["irrf_art_6a"], "6000.00")

            csv_path = Path(tmp) / "carteira.csv"
            csv_path.write_text(
                "data,tipo,ticker,quantidade,preco,fator,valor,instituicao,pagador\n"
                "2026-01-05,Compra,PETR4,100,10.00,,,XP,\n"
                "2026-02-01,Desdobramento,PETR4,,,2,,XP,\n"
                "2026-02-15,Dividendo,PETR4,200,,,150.00,XP,PETR4\n"
                "2026-03-01,Grupamento,VALE3,,,3,,XP,\n",
                encoding="utf-8",
            )
            # grupamento without position should fail later; keep CSV parse-only here
            parsed = read_b3_csv(csv_path)
            self.assertEqual(len(parsed.trades), 1)
            self.assertEqual(parsed.acoes_corporativas[0].tipo, "desdobramento")
            self.assertEqual(parsed.proventos[0].valor_bruto, Decimal("150.00"))
            merged = merge_b3_files([xlsx, csv_path])
            self.assertGreaterEqual(len(merged.trades), 1)

    def test_jcp_from_net_amount(self) -> None:
        event = normalize_provento(
            data=date(2026, 8, 16),
            ticker="PETR4",
            tipo="Juros Sobre Capital Próprio",
            valor=Decimal("850.00"),
        )
        self.assertEqual(event.valor_liquido, Decimal("850.00"))
        self.assertEqual(event.valor_bruto, Decimal("1000"))
        self.assertEqual(event.irrf, Decimal("150.00"))


if __name__ == "__main__":
    unittest.main()

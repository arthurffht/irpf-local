from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from irpf_local.audit import run_audit
from irpf_local.cli import main
from irpf_local.dossie import render_dossie_html


class AuditTests(unittest.TestCase):
    def test_demo_flags_core_risks(self) -> None:
        payload = run_audit(demo=True)
        codes = {item["codigo"] for item in payload["achados"]}
        self.assertIn("darf_6015_nao_pago", codes)
        self.assertIn("swing_acima_20k", codes)
        self.assertIn("dividendos_art_6a", codes)
        self.assertIn("alta_renda_art_16a", codes)
        self.assertIn("deducao_acima_do_teto", codes)
        self.assertIn("despesas_medicas_elevadas", codes)
        self.assertIn("cripto_acima_35k", codes)
        self.assertIn("exterior_ajuste_15", codes)
        self.assertGreaterEqual(payload["resumo"]["alta"], 1)
        for item in payload["achados"]:
            self.assertIn(item["severidade"], {"alta", "media", "info"})
            self.assertTrue(item["legal_basis"])
            self.assertTrue(item["remediacao"])

    def test_negative_crypto_position(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "quebrado.csv"
            path.write_text(
                "data,ativo,operacao,quantidade,preco_unitario,taxas\n"
                "2026-01-10,BTC,venda,1,100000.00,0\n",
                encoding="utf-8",
            )
            payload = run_audit(cripto_file=path)
        codes = {item["codigo"] for item in payload["achados"]}
        self.assertIn("cripto_posicao_negativa", codes)

    def test_html_dossier_is_self_contained(self) -> None:
        html = render_dossie_html(run_audit(demo=True))
        self.assertIn("Dossiê Fiscal 2026", html)
        self.assertIn("@media print", html)
        self.assertIn("Completa vs Simplificada", html)
        self.assertIn("Checklist de malha fina", html)
        self.assertIn("Decreto-Lei nº 9.295/1946", html)
        self.assertNotIn("http://", html)
        self.assertNotIn("https://", html)
        self.assertNotIn("cdn", html.lower())

    def test_cli_export_html(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "dossie.html"
            buf = io.StringIO()
            with redirect_stdout(buf):
                self.assertEqual(
                    main(["audit", "--demo", "--format", "json", "--export-html", str(target)]),
                    0,
                )
            payload = json.loads(buf.getvalue())
            self.assertGreater(payload["resumo"]["total"], 0)
            html = target.read_text(encoding="utf-8")
            self.assertIn("Dossiê Fiscal 2026", html)


if __name__ == "__main__":
    unittest.main()

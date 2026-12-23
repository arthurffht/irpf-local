from __future__ import annotations

import io
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from irpf_local.cli import main
from xlsx_factory import B3_HEADER, write_xlsx


class CliSmokeTests(unittest.TestCase):
    def test_version(self) -> None:
        with self.assertRaises(SystemExit) as ctx:
            main(["--version"])
        self.assertEqual(ctx.exception.code, 0)

    def test_info_and_rules(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            self.assertEqual(main(["info"]), 0)
            self.assertEqual(main(["rules", "check"]), 0)
        output = buf.getvalue()
        self.assertIn("irpf-local", output)
        self.assertIn("rules ok", output)

    def test_ui_help_and_update(self) -> None:
        with self.assertRaises(SystemExit) as ctx:
            main(["ui", "--help"])
        self.assertEqual(ctx.exception.code, 0)
        buf = io.StringIO()
        with redirect_stdout(buf):
            self.assertEqual(main(["update"]), 0)
        self.assertIn("0.6.0", buf.getvalue())

    def test_v040_cli_demos(self) -> None:
        for command in (
            ["deducoes", "--demo", "--format", "json"],
            ["cripto", "--demo", "--format", "json"],
            ["exterior", "--demo", "--format", "json"],
            ["audit", "--demo", "--format", "json"],
        ):
            buf = io.StringIO()
            with redirect_stdout(buf):
                self.assertEqual(main(command), 0, command)
            self.assertTrue(buf.getvalue().strip())

    def test_simular_json(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = main(["simular-2026", "--renda-mensal", "6000.00", "--json"])
        self.assertEqual(code, 0)
        self.assertIn("imposto_mensal_devido", buf.getvalue())
        self.assertIn("394.54", buf.getvalue())

    def test_b3_fixture(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ops.xlsx"
            write_xlsx(
                path,
                [
                    B3_HEADER,
                    ["05/01/2026", "Compra", "VISTA", "", "XP", "PETR4", "100", "10,00", "1000,00"],
                    ["10/01/2026", "Venda", "VISTA", "", "XP", "PETR4", "100", "12,00", "1200,00"],
                ],
            )
            buf = io.StringIO()
            with redirect_stdout(buf):
                code = main(["b3", str(path), "--json"])
            self.assertEqual(code, 0)
            self.assertIn("2026-01", buf.getvalue())

    def test_simular_json_on_cp1252_stdio(self) -> None:
        env = os.environ.copy()
        env["PYTHONIOENCODING"] = "cp1252"
        completed = subprocess.run(
            [
                sys.executable,
                "-m",
                "irpf_local",
                "simular-2026",
                "--renda-mensal",
                "6500",
                "--json",
            ],
            check=False,
            capture_output=True,
            env=env,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr.decode("utf-8", "replace"))
        payload = completed.stdout.decode("utf-8")
        self.assertIn("imposto_mensal_devido", payload)
        self.assertIn("598.61", payload)


if __name__ == "__main__":
    unittest.main()

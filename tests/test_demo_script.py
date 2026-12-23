from __future__ import annotations

import io
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from irpf_local.b3_xlsx import read_b3_xlsx
from irpf_local.cli import main
from irpf_local.rules_loader import check_rules

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "generate_demo_b3.py"


class DemoScriptTests(unittest.TestCase):
    def test_generate_and_assess_synthetic_workbook(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "demo-b3.xlsx"
            completed = subprocess.run(
                [sys.executable, str(SCRIPT), "--output", str(output)],
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertEqual(completed.returncode, 0, completed.stderr)
            self.assertTrue(output.is_file())
            events = read_b3_xlsx(output)
            self.assertEqual(len(events), 4)
            self.assertEqual({event.ticker for event in events}, {"PETR4", "VALE3"})

            buf = io.StringIO()
            with redirect_stdout(buf):
                code = main(["b3", str(output)])
            self.assertEqual(code, 0)
            text = buf.getvalue()
            self.assertIn("2026-01", text)
            self.assertIn("2026-02", text)
            self.assertIn("DARF 6015", text)

    def test_rules_load_outside_the_repository(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            previous = Path.cwd()
            try:
                os.chdir(tmp)
                result = check_rules()
            finally:
                os.chdir(previous)
        self.assertTrue(result["ok"])
        self.assertEqual(result["darf"], "6015")


if __name__ == "__main__":
    unittest.main()

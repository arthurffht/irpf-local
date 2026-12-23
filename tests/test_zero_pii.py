from __future__ import annotations

import io
import socket
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from irpf_local.cli import main
from irpf_local.darf import run_b3
from irpf_local.lei_15270 import simular_2026
from irpf_local.rules_loader import check_rules
from xlsx_factory import B3_HEADER, write_xlsx


class _BlockedSocket(socket.socket):
    def __init__(self, *args, **kwargs):  # noqa: ANN002, ANN003
        raise AssertionError("network sockets are forbidden in core and CLI flows")


class ZeroPiiTests(unittest.TestCase):
    def test_core_and_cli_do_not_open_sockets(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ops.xlsx"
            write_xlsx(
                path,
                [
                    B3_HEADER,
                    ["05/01/2026", "Compra", "VISTA", "", "XP", "PETR4", "10", "10,00", "100,00"],
                    ["06/01/2026", "Venda", "VISTA", "", "XP", "PETR4", "10", "11,00", "110,00"],
                ],
            )
            with patch("socket.socket", _BlockedSocket), patch(
                "socket.create_connection",
                side_effect=AssertionError("network is forbidden"),
            ):
                check_rules()
                simular_2026(renda_mensal="5000.00", dividendos_mensais="0")
                run_b3([path])
                buf = io.StringIO()
                with redirect_stdout(buf):
                    self.assertEqual(main(["info"]), 0)
                    self.assertEqual(main(["rules", "check"]), 0)
                    self.assertEqual(main(["simular-2026", "--renda-mensal", "6000.00"]), 0)
                    self.assertEqual(main(["b3", str(path)]), 0)
                    self.assertEqual(main(["update"]), 0)
                    self.assertEqual(main(["deducoes", "--demo", "--format", "json"]), 0)
                    self.assertEqual(main(["cripto", "--demo", "--format", "json"]), 0)
                    self.assertEqual(main(["exterior", "--demo", "--format", "json"]), 0)
                    self.assertEqual(main(["audit", "--demo", "--format", "json"]), 0)


if __name__ == "__main__":
    unittest.main()

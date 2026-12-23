from __future__ import annotations

import io
import json
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from irpf_local.cli import main
from irpf_local.update import check_online, format_offline_report, installed_status


class _FakeResponse:
    def __init__(self, payload: dict, status: int = 200) -> None:
        self._payload = json.dumps(payload).encode("utf-8")
        self.status = status

    def read(self) -> bytes:
        return self._payload

    def __enter__(self) -> "_FakeResponse":
        return self

    def __exit__(self, *args: object) -> None:
        return None


class UpdateCommandTests(unittest.TestCase):
    def test_offline_status_and_cli(self) -> None:
        status = installed_status()
        self.assertEqual(status["versao_instalada"], "0.3.0")
        self.assertTrue(status["regras"]["ok"])
        self.assertEqual(status["regras"]["ano_calendario"], 2026)
        report = format_offline_report(status)
        self.assertIn("irpf-local 0.3.0", report)
        self.assertIn("pip install --upgrade git+https://github.com/arthurffht/irpf-local.git", report)
        self.assertIn("desligada", report)
        buf = io.StringIO()
        with redirect_stdout(buf):
            self.assertEqual(main(["update"]), 0)
        output = buf.getvalue()
        self.assertIn("0.3.0", output)
        self.assertIn("2026", output)
        self.assertNotIn("consulta online: há", output)

    def test_check_online_newer_release(self) -> None:
        def opener(request, timeout=5.0):  # noqa: ANN001
            self.assertEqual(timeout, 5.0)
            self.assertIn("releases/latest", request.full_url)
            return _FakeResponse({"tag_name": "v0.4.0"})

        result = check_online(opener=opener)
        self.assertTrue(result["ok"])
        self.assertTrue(result["atualizacao_disponivel"])
        self.assertEqual(result["versao_remota"], "0.4.0")

    def test_check_online_current_release(self) -> None:
        def opener(request, timeout=5.0):  # noqa: ANN001
            return _FakeResponse({"tag_name": "v0.3.0"})

        result = check_online(opener=opener)
        self.assertTrue(result["ok"])
        self.assertFalse(result["atualizacao_disponivel"])

    def test_check_online_missing_release(self) -> None:
        def opener(request, timeout=5.0):  # noqa: ANN001
            raise HTTPError(request.full_url, 404, "Not Found", hdrs=None, fp=None)

        result = check_online(opener=opener)
        self.assertTrue(result["ok"])
        self.assertFalse(result["release_encontrada"])
        self.assertIn("nenhuma release", result["mensagem"])

    def test_check_online_offline_degrades(self) -> None:
        def opener(request, timeout=5.0):  # noqa: ANN001
            raise URLError("offline")

        result = check_online(opener=opener)
        self.assertFalse(result["ok"])
        self.assertFalse(result["online"])

    def test_cli_check_online_uses_helper(self) -> None:
        fake = {
            "ok": True,
            "online": True,
            "mensagem": "a versão instalada 0.2.0 já é a mais recente publicada (v0.2.0)",
        }
        buf = io.StringIO()
        with patch("irpf_local.update.check_online", return_value=fake):
            with redirect_stdout(buf):
                self.assertEqual(main(["update", "--check-online"]), 0)
        self.assertIn("consulta online:", buf.getvalue())

    def test_ui_help(self) -> None:
        with self.assertRaises(SystemExit) as ctx:
            main(["ui", "--help"])
        self.assertEqual(ctx.exception.code, 0)


if __name__ == "__main__":
    unittest.main()

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from irpf_local.mcp_server import IMPORT, RULES, STATUS, Server, redact, serve
from xlsx_factory import B3_HEADER, write_xlsx


def request(method, **params):
    return {"jsonrpc": "2.0", "id": 42, "method": method, "params": params}


def call(name, **arguments):
    return request("tools/call", name=name, arguments=arguments)


def frame(message, framed):
    body = json.dumps(message, ensure_ascii=False).encode()
    if framed:
        return f"Content-Length: {len(body)}\r\n\r\n".encode() + body
    return body + b"\n"


class ProtocolTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.allowed = self.root / "allowed"
        self.allowed.mkdir()
        self.path = self.allowed / "carteira-ação.xlsx"
        self.private = ["321.654.987-00", "Maria Teste", "789123-8", "Banco Exemplo", "32165498700"]
        write_xlsx(self.path, [
            B3_HEADER + ["CPF", "Investidor", "Conta", "Titular"],
            ["15/01/2026", "Compra", "Vista", "", self.private[3], "PETR4", "100", "10,50",
             "1.050,00", *self.private[:3], self.private[4]],
        ], shared=True)
        self.server = Server(False, [self.allowed])

    def test_session_both_transports(self):
        trade = dict(data="2026-01-15", ticker="PETR4", lado="C", quantidade="100", preco="10.50")
        event = dict(data="2026-01-15", operacao="compra", quantidade="1", preco="20.05")
        messages = [
            request("initialize", protocolVersion="2025-06-18"),
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            request("ping"), request("tools/list"), request("resources/list"),
            request("resources/read", uri=STATUS), request("resources/read", uri=RULES),
            call("simulate_lei_15270", renda_mensal="6500.33"),
            call("compare_completa_vs_simplificada", renda_tributavel_anual="120000.01"),
            call("calculate_darf_6015", trades=[trade]),
            call("calculate_crypto_tax", records=[dict(event, ativo="BTC")]),
            call("calculate_offshore_tax", records=[dict(event, ticker="ABC", ptax="5.01")]),
            call("audit_malha_fina", renda_anual="120000.00"),
            call("generate_pgd_fichas", trades=[trade]),
            call(IMPORT, path=str(self.path)),
        ]
        for framed in (False, True):
            with self.subTest(framed=framed):
                output = io.BytesIO()
                serve(io.BytesIO(b"".join(frame(m, framed) for m in messages)), output,
                      False, [self.root / "other", self.allowed])
                output.seek(0)
                results = []
                for message in messages:
                    if "id" not in message:
                        continue
                    if framed:
                        header = output.readline()
                        self.assertTrue(header.startswith(b"Content-Length: "))
                        self.assertEqual(output.readline(), b"\r\n")
                        body = output.read(int(header.split(b":")[1]))
                    else:
                        body = output.readline()
                    reply = json.loads(body)
                    self.assertEqual(reply["id"], 42)
                    self.assertIn("result", reply, message["params"].get("name"))
                    results.append(reply["result"])
                self.assertFalse(output.read())
                self.assertEqual(results[0]["protocolVersion"], "2025-06-18")
                self.assertEqual(results[1], {})
                self.assertEqual({t["name"] for t in results[2]["tools"]},
                                 {m["params"]["name"] for m in messages[7:]})
                self.assertEqual({r["uri"] for r in results[3]["resources"]}, {STATUS, RULES})
                status, rules = [json.loads(r["contents"][0]["text"]) for r in results[4:6]]
                self.assertTrue(status["offline_first"] and status["rules_ok"])
                self.assertEqual(status["filesystem"], "restricted")
                self.assertIn("lei_15270", rules)
                self.assertNotIn("_rules_dir", rules)
                for result in results[6:]:
                    self.assertTrue(result["structuredContent"])
                    self.assertEqual(json.loads(result["content"][1]["text"]), result["structuredContent"])
                imported = results[-1]["structuredContent"]
                self.assertEqual(imported["posicoes"]["PETR4"]["custo_total"], "1050.00")
                self.assertIn("privacy_note", imported)
                self.assertIn("kpis", imported)
                for secret in [*self.private, self.root.name, "carteira-"]:
                    self.assertNotIn(secret, json.dumps(results[-1]))

    def test_cli_no_fs(self):
        messages = [request("tools/list"), call(IMPORT, path=str(self.path))]
        process = subprocess.run(
            [sys.executable, "-m", "irpf_local", "mcp", "--no-fs",
             "--allowed-dir", str(self.root), "--allowed-dir", str(self.allowed)],
            input=b"".join(frame(m, False) for m in messages), capture_output=True, check=True,
            env={**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[1] / "src")},
            timeout=15,
        )
        listing, denied = map(json.loads, process.stdout.splitlines())
        self.assertNotIn(IMPORT, str(listing))
        self.assertIn("--no-fs", denied["error"]["message"])

    def test_invalid_requests(self):
        for message, code in [
            ({}, -32600), (request("missing"), -32601), (call("missing"), -32602),
            (request("resources/read", uri="irpf://missing"), -32002),
            (request("resources/read"), -32602), (request("tools/call"), -32602),
            (call("audit_malha_fina", b3_files=["secret"]), -32602),
            (call("simulate_lei_15270", renda_mensal=1.5), -32602),
            (call("calculate_darf_6015", trades=[{}]), -32602),
        ]:
            self.assertEqual(self.server.reply(frame(message, False))["error"]["code"], code)
        self.assertEqual(self.server.reply(b"{")["error"]["code"], -32700)

    def test_sandbox(self):
        outside = self.root / "outside.xlsx"
        outside.write_bytes(self.path.read_bytes())
        for path in (outside, self.allowed / ".." / outside.name, self.allowed / "missing.xlsx"):
            error = self.server.reply(frame(call(IMPORT, path=str(path)), False))["error"]
            self.assertEqual(error["code"], -32602)
            self.assertNotIn(self.root.name, str(error))
        target = self.root / "external"
        target.mkdir()
        outside.rename(target / outside.name)
        link = self.allowed / "link"
        try:
            link.symlink_to(target, target_is_directory=True)
        except OSError as exc:
            if getattr(exc, "winerror", None) != 1314:
                raise
            # Directory junctions exercise real path resolution without symlink privileges.
            import _winapi

            _winapi.CreateJunction(str(target), str(link))
        self.assert_denied(link / outside.name)

    def assert_denied(self, path):
        error = self.server.reply(frame(call(IMPORT, path=str(path)), False))["error"]
        self.assertEqual(error["code"], -32602)
        self.assertIn("outside", error["message"])

    def test_redact_nested_strings_and_keys(self):
        self.assertEqual(redact({"32165498700": ["CPF 321.654.987-00"]}),
                         {"[redacted]": ["CPF [redacted]"]})

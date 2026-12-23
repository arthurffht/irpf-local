from __future__ import annotations

import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from irpf_local.demo_portfolio import demo_csv_text, write_demo_xlsx
from irpf_local.web_server import CSP, make_server
from xlsx_factory import B3_HEADER, write_xlsx


def _multipart(files: list[tuple[str, bytes, str]]) -> tuple[bytes, str]:
    boundary = "----CadernoFiscalE2EBoundary"
    chunks: list[bytes] = []
    for name, payload, content_type in files:
        chunks.append(f"--{boundary}\r\n".encode("utf-8"))
        chunks.append(
            (
                f'Content-Disposition: form-data; name="file"; filename="{name}"\r\n'
                f"Content-Type: {content_type}\r\n\r\n"
            ).encode("utf-8")
        )
        chunks.append(payload)
        chunks.append(b"\r\n")
    chunks.append(f"--{boundary}--\r\n".encode("utf-8"))
    return b"".join(chunks), f"multipart/form-data; boundary={boundary}"


class EndToEndUiServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.server = make_server("127.0.0.1", 0)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        host, port = cls.server.server_address[:2]
        cls.base = f"http://{host}:{port}"
        cls.token = cls.server.token
        cls.host = host

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=5)

    def _request(
        self,
        path: str,
        *,
        method: str = "GET",
        data: bytes | None = None,
        headers: dict[str, str] | None = None,
        token: str | None = None,
    ):
        req_headers = dict(headers or {})
        if token is not None:
            req_headers["X-IRPF-Token"] = token
        request = urllib.request.Request(
            self.base + path,
            data=data,
            headers=req_headers,
            method=method,
        )
        try:
            with urllib.request.urlopen(request, timeout=15) as response:
                return response.status, dict(response.headers), response.read()
        except urllib.error.HTTPError as exc:
            return exc.code, dict(exc.headers), exc.read()

    def test_loopback_bind_and_security_headers(self) -> None:
        self.assertEqual(self.host, "127.0.0.1")
        status, headers, body = self._request("/")
        self.assertEqual(status, 200)
        csp = headers.get("Content-Security-Policy") or headers.get("Content-security-policy")
        self.assertEqual(csp, CSP)
        self.assertIn("default-src 'self'", csp)
        self.assertEqual(headers.get("X-Content-Type-Options"), "nosniff")
        self.assertEqual(headers.get("Referrer-Policy"), "no-referrer")
        self.assertEqual(headers.get("X-Frame-Options"), "DENY")
        self.assertEqual(headers.get("Cache-Control"), "no-store")
        html = body.decode("utf-8")
        self.assertIn("Caderno Fiscal", html)
        self.assertIn("Fichas PGD", html)
        self.assertIn("Completa vs. Simplificada", html)
        self.assertIn("Cripto &amp; Exterior", html)
        self.assertIn("Auditoria &amp; Dossiê", html)
        self.assertNotIn("https://", html)

    def test_token_enforcement(self) -> None:
        body = json.dumps({"renda_mensal": "6500.00"}).encode("utf-8")
        status, _, raw = self._request(
            "/api/simular-2026",
            method="POST",
            data=body,
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(status, 403)
        self.assertIn("token", raw.decode("utf-8"))
        status, _, _ = self._request(
            "/api/simular-2026",
            method="POST",
            data=body,
            headers={"Content-Type": "application/json"},
            token="token-errado",
        )
        self.assertEqual(status, 403)
        status, _, raw = self._request(
            "/api/simular-2026",
            method="POST",
            data=body,
            headers={"Content-Type": "application/json"},
            token=self.token,
        )
        self.assertEqual(status, 200)
        payload = json.loads(raw.decode("utf-8"))
        self.assertEqual(payload["totais"]["imposto_mensal_devido"], "598.61")

    def test_live_demo_b3_pgd_and_simulator(self) -> None:
        status, _, raw = self._request(
            "/api/b3-demo",
            method="POST",
            data=b"{}",
            token=self.token,
        )
        self.assertEqual(status, 200, raw.decode("utf-8"))
        b3 = json.loads(raw.decode("utf-8"))
        self.assertGreaterEqual(b3["eventos"], 10)
        self.assertGreaterEqual(b3["acoes_corporativas"], 3)
        self.assertGreaterEqual(b3["proventos"], 3)
        self.assertTrue(b3["proventos_resumo"]["alertas_art_6a"])

        status, _, raw = self._request(
            "/api/pgd-demo",
            method="POST",
            data=json.dumps({"year": 2026}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            token=self.token,
        )
        self.assertEqual(status, 200, raw.decode("utf-8"))
        pgd = json.loads(raw.decode("utf-8"))
        self.assertEqual(pgd["ano_calendario"], 2026)
        self.assertTrue(pgd["bens_e_direitos"])
        self.assertIn("texto", pgd)
        self.assertIn("csv", pgd)
        codes = {item["codigo"] for item in pgd["rendimentos_isentos"]}
        self.assertEqual(codes, {"09", "20", "26"})

    def test_v040_tabs_and_endpoints(self) -> None:
        status, _, raw = self._request(
            "/api/deducoes-demo",
            method="POST",
            data=b"{}",
            token=self.token,
        )
        self.assertEqual(status, 200, raw.decode("utf-8"))
        deducoes = json.loads(raw.decode("utf-8"))
        self.assertIn("recomendacao", deducoes)
        self.assertEqual(deducoes["deducoes"]["pgbl_excesso"], "600.00")

        status, _, raw = self._request(
            "/api/cripto-demo",
            method="POST",
            data=b"{}",
            token=self.token,
        )
        self.assertEqual(status, 200, raw.decode("utf-8"))
        cripto = json.loads(raw.decode("utf-8"))
        self.assertTrue(any(item["grupo_codigo"] == "08/01" for item in cripto["bens_e_direitos"]))

        status, _, raw = self._request(
            "/api/exterior-demo",
            method="POST",
            data=json.dumps({"year": 2026}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            token=self.token,
        )
        self.assertEqual(status, 200, raw.decode("utf-8"))
        exterior = json.loads(raw.decode("utf-8"))
        self.assertIn("imposto_a_pagar", exterior["totais"])

        status, _, raw = self._request(
            "/api/pgd-completo-demo",
            method="POST",
            data=json.dumps({"year": 2026}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            token=self.token,
        )
        self.assertEqual(status, 200, raw.decode("utf-8"))
        pgd = json.loads(raw.decode("utf-8"))
        grupos = {item["grupo"] for item in pgd["bens_e_direitos"]}
        self.assertIn("08", grupos)
        self.assertTrue(any(item["ticker"] == "AAPL" for item in pgd["bens_e_direitos"]))

        status, _, raw = self._request(
            "/api/audit-demo",
            method="POST",
            data=b"{}",
            token=self.token,
        )
        self.assertEqual(status, 200, raw.decode("utf-8"))
        audit = json.loads(raw.decode("utf-8"))
        self.assertGreater(audit["resumo"]["total"], 0)

        status, headers, raw = self._request(
            "/api/dossie-demo",
            method="POST",
            data=b"{}",
            token=self.token,
        )
        self.assertEqual(status, 200, raw.decode("utf-8"))
        html = raw.decode("utf-8")
        self.assertIn("Dossiê Fiscal 2026", html)
        self.assertIn("@media print", html)
        self.assertNotIn("https://", html)

    def test_csv_xlsx_upload_and_portuguese_utf8(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            xlsx = Path(tmp) / "negociações-ação.xlsx"
            write_xlsx(
                xlsx,
                [
                    B3_HEADER,
                    ["05/01/2026", "Compra", "Mercado à Vista", "", "CORRETORA DEMO", "PETR4", "100", "10,50", "1.050,00"],
                    ["10/01/2026", "Venda", "Mercado à Vista", "", "CORRETORA DEMO", "PETR4", "100", "12,00", "1.200,00"],
                ],
            )
            csv_path = Path(tmp) / "proventos-ação.csv"
            csv_path.write_text(
                "data,tipo,ticker,quantidade,preco,valor,instituicao,pagador\n"
                "05/01/2026,Compra,PETR4,100,\"10,50\",,CORRETORA DEMO,\n"
                "10/01/2026,Venda,PETR4,100,\"12,00\",,CORRETORA DEMO,\n"
                "15/01/2026,Dividendo,PETR4,100,,\"150,00\",CORRETORA DEMO,PETR4\n",
                encoding="utf-8",
            )
            demo_csv = Path(tmp) / "demo-carteira.csv"
            demo_csv.write_text(demo_csv_text(), encoding="utf-8")
            demo_xlsx = write_demo_xlsx(Path(tmp) / "demo-carteira.xlsx")

            for path, content_type, endpoint in (
                (xlsx, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "/api/b3-upload"),
                (csv_path, "text/csv", "/api/b3-upload"),
                (demo_csv, "text/csv", "/api/pgd-upload"),
                (demo_xlsx, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "/api/pgd-upload"),
            ):
                body, header = _multipart([(path.name, path.read_bytes(), content_type)])
                status, _, raw = self._request(
                    endpoint,
                    method="POST",
                    data=body,
                    headers={"Content-Type": header, "X-IRPF-Year": "2026"},
                    token=self.token,
                )
                self.assertEqual(status, 200, raw.decode("utf-8"))
                payload = json.loads(raw.decode("utf-8"))
                if endpoint == "/api/b3-upload":
                    self.assertEqual(payload["meses"][0]["ano_mes"], "2026-01")
                else:
                    self.assertEqual(payload["ano_calendario"], 2026)
                    self.assertIn("BENS E DIREITOS", payload["texto"])


if __name__ == "__main__":
    unittest.main()

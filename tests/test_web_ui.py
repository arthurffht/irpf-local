from __future__ import annotations

import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from irpf_local.lei_15270 import simular_2026
from irpf_local.web_server import CSP, make_server
from xlsx_factory import B3_HEADER, write_xlsx

WEB_DIR = Path(__file__).resolve().parents[1] / "src" / "irpf_local" / "web"


def _multipart(files: list[tuple[str, bytes, str]]) -> tuple[bytes, str]:
    boundary = "----CadernoFiscalBoundary7f3a"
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


class LocalUiServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.server = make_server("127.0.0.1", 0)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        host, port = cls.server.server_address[:2]
        cls.base = f"http://{host}:{port}"
        cls.token = cls.server.token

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
            with urllib.request.urlopen(request, timeout=10) as response:
                body = response.read()
                return response.status, dict(response.headers), body
        except urllib.error.HTTPError as exc:
            return exc.code, dict(exc.headers), exc.read()

    def test_index_has_csp_token_and_no_external_assets(self) -> None:
        status, headers, body = self._request("/")
        self.assertEqual(status, 200)
        csp = headers.get("Content-Security-Policy") or headers.get("Content-security-policy")
        self.assertEqual(csp, CSP)
        self.assertEqual(headers.get("X-Content-Type-Options"), "nosniff")
        self.assertEqual(headers.get("Referrer-Policy"), "no-referrer")
        html = body.decode("utf-8")
        self.assertIn(self.token, html)
        self.assertIn("Caderno Fiscal", html)
        self.assertIn("Fichas PGD", html)
        self.assertIn("Completa vs. Simplificada", html)
        self.assertIn("Cripto &amp; Exterior", html)
        self.assertIn("Auditoria &amp; Dossiê", html)
        self.assertIn("Imprimir / Salvar PDF", html)
        self.assertIn("Baixar Dossiê HTML", html)
        self.assertIn("Prejuízo acum.", html)
        self.assertIn("Comuns / Day Trade / FII", html)
        self.assertIn("100% Local · 127.0.0.1 · Zero-PII", html)
        self.assertNotIn("__IRPF_TOKEN__", html)
        assets = [
            html,
            (WEB_DIR / "styles.css").read_text(encoding="utf-8"),
            (WEB_DIR / "app.js").read_text(encoding="utf-8"),
        ]
        for text in assets:
            self.assertNotIn("http://", text)
            self.assertNotIn("https://", text)

    def test_static_css_and_js(self) -> None:
        status, headers, body = self._request("/styles.css")
        self.assertEqual(status, 200)
        self.assertIn("text/css", headers.get("Content-Type", ""))
        self.assertIn(b"--paper: #F7F4EC", body)
        self.assertIn(b"--paper: #0B1210", body)
        self.assertIn(b"prefers-reduced-motion", body)
        status, headers, body = self._request("/app.js")
        self.assertEqual(status, 200)
        self.assertIn(b"X-IRPF-Token", body)

    def test_health(self) -> None:
        status, _, body = self._request("/api/health")
        self.assertEqual(status, 200)
        payload = json.loads(body.decode("utf-8"))
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["versao"], "0.4.0")

    def test_simular_requires_token_and_matches_decimal_engine(self) -> None:
        body = json.dumps(
            {
                "renda_mensal": "6000.00",
                "renda_anual": "72000.00",
                "dividendos_mensais": "0",
            }
        ).encode("utf-8")
        status, _, raw = self._request(
            "/api/simular-2026",
            method="POST",
            data=body,
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(status, 403)
        status, _, raw = self._request(
            "/api/simular-2026",
            method="POST",
            data=body,
            headers={"Content-Type": "application/json"},
            token="token-invalido",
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
        expected = simular_2026(
            renda_mensal="6000.00",
            renda_anual="72000.00",
            dividendos_mensais="0",
        )
        self.assertEqual(payload["totais"], expected["totais"])
        self.assertEqual(payload["totais"]["imposto_mensal_devido"], "394.54")
        self.assertEqual(payload["comparacao"]["mensal"]["lei_15270"], "394.54")
        self.assertIn("economia", payload["comparacao"]["mensal"])

    def test_simular_rejects_json_float(self) -> None:
        status, _, raw = self._request(
            "/api/simular-2026",
            method="POST",
            data=b'{"renda_mensal": 6000.00}',
            headers={"Content-Type": "application/json"},
            token=self.token,
        )
        self.assertEqual(status, 400)
        self.assertIn("float", raw.decode("utf-8"))

    def test_b3_demo_and_uploads(self) -> None:
        status, _, _ = self._request("/api/b3-demo", method="POST", data=b"{}")
        self.assertEqual(status, 403)
        status, _, raw = self._request(
            "/api/b3-demo",
            method="POST",
            data=b"{}",
            token=self.token,
        )
        self.assertEqual(status, 200)
        demo = json.loads(raw.decode("utf-8"))
        self.assertGreaterEqual(demo["eventos"], 10)
        self.assertTrue(demo["meses"])
        statuses = {pill for month in demo["meses"] for pill in month["status"]}
        self.assertIn("Isento ≤ R$ 20k", statuses)
        self.assertIn("DARF a pagar", statuses)
        self.assertIn("Acumulado < R$ 10", statuses)
        self.assertIn("operacoes_comuns", demo["prejuizo_acumulado"])
        self.assertIn("day_trade", demo["prejuizo_acumulado"])
        self.assertIn("fii_fiagro", demo["prejuizo_acumulado"])

        with tempfile.TemporaryDirectory() as tmp:
            xlsx = Path(tmp) / "ops.xlsx"
            write_xlsx(
                xlsx,
                [
                    B3_HEADER,
                    ["05/01/2026", "Compra", "VISTA", "", "XP", "PETR4", "100", "10,00", "1000,00"],
                    ["10/01/2026", "Venda", "VISTA", "", "XP", "PETR4", "100", "12,00", "1200,00"],
                ],
            )
            csv_path = Path(tmp) / "ops.csv"
            csv_path.write_text(
                "data,lado,ticker,quantidade,preco,instituicao,taxas\n"
                "2026-01-05,C,PETR4,100,10.50,XP,0\n"
                "2026-01-06,V,PETR4,100,11.00,XP,0\n",
                encoding="utf-8",
            )
            for path, content_type in (
                (xlsx, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
                (csv_path, "text/csv"),
            ):
                body, header = _multipart([(path.name, path.read_bytes(), content_type)])
                status, _, _ = self._request(
                    "/api/b3-upload",
                    method="POST",
                    data=body,
                    headers={"Content-Type": header},
                )
                self.assertEqual(status, 403)
                status, _, raw = self._request(
                    "/api/b3-upload",
                    method="POST",
                    data=body,
                    headers={"Content-Type": header},
                    token=self.token,
                )
                self.assertEqual(status, 200, raw.decode("utf-8"))
                payload = json.loads(raw.decode("utf-8"))
                self.assertEqual(payload["meses"][0]["ano_mes"], "2026-01")

        status, _, raw = self._request(
            "/api/b3-upload",
            method="POST",
            data=b"isto nao e uma planilha",
            headers={
                "Content-Type": "application/octet-stream",
                "X-Filename": "quebrado.xlsx",
            },
            token=self.token,
        )
        self.assertEqual(status, 400)
        self.assertIn("erro", json.loads(raw.decode("utf-8")))

        status, _, raw = self._request(
            "/api/b3-upload",
            method="POST",
            data=b"{",
            headers={"Content-Type": "application/json"},
            token=self.token,
        )
        self.assertEqual(status, 400)

    def test_rules_integrity(self) -> None:
        status, _, raw = self._request("/api/rules")
        self.assertEqual(status, 200)
        payload = json.loads(raw.decode("utf-8"))
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["integridade"]["ano_calendario"], 2026)
        self.assertEqual(payload["integridade"]["darf"], "6015")
        titles = {item["titulo"] for item in payload["citacoes"]}
        self.assertIn("art. 3º-A", titles)
        self.assertIn("art. 16-A", titles)


if __name__ == "__main__":
    unittest.main()

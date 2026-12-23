from __future__ import annotations

import base64
import hashlib
import html
import http.client
import json
import re
import socket
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from irpf_local.demo_portfolio import demo_csv_text, write_demo_xlsx
from irpf_local.web_server import CSP, STATIC_FILES, make_server
from xlsx_factory import B3_HEADER, write_xlsx


POSTS = {
    "simular-2026": {"renda_mensal": "6500.01", "dividendos_mensais": "55000.05"},
    "deducoes": {"renda_anual": "120000.01", "despesas_educacao": ["4000.01"]},
    "audit": {"renda_anual": "650000.01", "deducoes": {"pgbl": "90000.01"}},
    **{name + "-demo": {} for name in (
        "b3", "pgd", "pgd-completo", "deducoes", "cripto", "exterior", "audit", "dossie",
    )},
}
B3_CSV = b"date,side,ticker,quantity,price,broker\n2026-01-02,buy,PETR4,2,10.01,X\n"
UPLOADS = {
    "b3-upload": B3_CSV,
    "pgd-upload": B3_CSV,
    "cripto-upload": b"date,asset,side,quantity,unit_price,fees\n2026-01-02,BTC,buy,1,1234.56,0\n",
    "exterior-upload": b"date,ticker,side,quantity,price,ptax\n2026-01-02,AAPL,buy,1,120.01,5.15\n",
}


def no_float(value):
    raise AssertionError(f"Unexpected JSON number {value}")


def money_fields(node, path=()):
    if isinstance(node, dict):
        for key, value in node.items():
            yield from money_fields(value, path + (key,))
    elif isinstance(node, list):
        for index, value in enumerate(node):
            yield from money_fields(value, path + (index,))
    elif isinstance(node, str) and re.fullmatch(r"-?\d+\.\d+", node):
        yield path, node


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

    def test_every_post_requires_this_servers_token(self) -> None:
        with make_server(port=0) as other:
            self.assertNotEqual(self.token, other.token)
            for endpoint in (*POSTS, *UPLOADS):
                for token in (None, other.token):
                    with self.subTest(endpoint=endpoint, token_present=bool(token)):
                        status, headers, raw = self._request(
                            f"/api/{endpoint}?lang=en", method="POST", data=b"{}", token=token
                        )
                        self.assertEqual(status, 403)
                        self.assertIn("Session expired", json.loads(raw)["erro"])
                        self.assertEqual(headers["Content-Security-Policy"], CSP)
                        self.assertNotIn(self.token.encode(), raw)

    def test_host_and_request_framing(self) -> None:
        for host in ("0.0.0.0", "192.0.2.1", "::1", "example.org"):
            with self.assertRaises(ValueError):
                make_server(host, 0)
        for host in ("", "[127.0.0.1]other", "localhost:invalid", "127.0.0.1.example"):
            status, _, raw = self._request("/?lang=en", headers={"Host": host})
            self.assertEqual(status, 403)
            self.assertNotIn(self.token.encode(), raw)
        for header in ("Content-Length", "Transfer-Encoding"):
            conn = http.client.HTTPConnection(*self.server.server_address, timeout=5)
            self.addCleanup(conn.close)
            conn.putrequest("POST", "/api/audit?lang=en")
            conn.putheader("X-IRPF-Token", self.token)
            conn.putheader("Content-Length", "0")
            conn.putheader(header, "0" if header == "Content-Length" else "chunked")
            conn.endheaders()
            with conn.getresponse() as response:
                self.assertEqual(response.status, 400)
                self.assertEqual(response.getheader("Connection"), "close")
                self.assertIn("invalid", json.loads(response.read())["erro"])

    def test_all_routes_offline_and_localized(self) -> None:
        # Reuse a single connection. Once established, even DNS is unnecessary.
        conn = http.client.HTTPConnection(*self.server.server_address, timeout=10)
        self.addCleanup(conn.close)
        conn.connect()
        with (
            patch.object(socket.socket, "connect", side_effect=AssertionError) as connect,
            patch("socket.getaddrinfo", side_effect=AssertionError) as lookup,
            patch.object(socket.socket, "sendto", side_effect=AssertionError) as sendto,
        ):
            for path in STATIC_FILES:
                conn.request("GET", path)
                with conn.getresponse() as response:
                    self.assertEqual(response.status, 200)
                    self.assertEqual(response.getheader("Content-Security-Policy"), CSP)
                    self.assertNotRegex(response.read(), rb"https?://|@import|url\(")
            for endpoint in ("health", "rules", *POSTS, *UPLOADS):
                results = []
                for query in ("", "?lang=pt-BR", "?lang=en"):
                    with self.subTest(endpoint=endpoint, query=query):
                        path = "/api/" + endpoint + query
                        if endpoint in ("health", "rules"):
                            conn.request("GET", path)
                        else:
                            headers = {"X-IRPF-Token": self.token, "Content-Type": "application/json"}
                            if endpoint in UPLOADS:
                                data = UPLOADS[endpoint]
                                headers["Content-Type"] = "text/csv; charset=utf-8"
                            else:
                                data = json.dumps(POSTS[endpoint]).encode()
                            conn.request("POST", path, data, headers)
                        with conn.getresponse() as response:
                            raw = response.read()
                            self.assertEqual(response.status, 200, raw[:200])
                            self.assertEqual(response.getheader("Content-Security-Policy"), CSP)
                            self.assertEqual(response.getheader("Cache-Control"), "no-store")
                        if endpoint == "dossie-demo":
                            results.append(raw)
                        else:
                            result = json.loads(raw, parse_float=no_float, parse_constant=no_float)
                            if endpoint in UPLOADS:
                                self.assertEqual(result["eventos"], 1)
                            results.append(result)
                self.assertEqual(len(results), 3, endpoint)
                default, pt, en = results
                self.assertEqual(default, pt, endpoint)
                if endpoint != "health":
                    self.assertNotEqual(pt, en, endpoint)
                if isinstance(pt, dict):
                    self.assertLessEqual(pt.keys(), en.keys())
                    self.assertEqual(dict(money_fields(pt)), dict(money_fields(en)), endpoint)
            connect.assert_not_called()
            lookup.assert_not_called()
            sendto.assert_not_called()

    def test_tabular_json_and_multiple_uploads(self) -> None:
        raw = b'[{"date":"2026-01-02","asset":"BTC","side":"buy","quantity":"0.125","price":"100.04"}]'
        for lang in ("en", "pt-BR"):
            endpoint = "/api/cripto-upload?lang=" + lang
            status, _, body = self._request(
                endpoint, method="POST", data=raw, token=self.token,
                headers={"Content-Type": "application/json; charset=utf-8"},
            )
            self.assertEqual(status, 200)
            holding = json.loads(body)["bens_e_direitos"][0]
            self.assertEqual(holding["situacao_31_12"], "12.51")
            files = [(name, raw, "application/json") for name in ("first.json", "second.json")]
            data, content_type = _multipart(files)
            status, _, body = self._request(
                endpoint, method="POST", data=data, token=self.token,
                headers={"Content-Type": content_type},
            )
            self.assertEqual(status, 400)
            self.assertIn("one file" if lang == "en" else "um arquivo", json.loads(body)["erro"])

    def test_decimal_precision_and_localized_errors(self) -> None:
        def post(body, query=""):
            return self._request(
                "/api/simular-2026" + query, method="POST", data=body,
                headers={"Content-Type": "application/json"}, token=self.token,
            )

        for lang in ("en", "pt-BR"):
            for value in (b"1.23", b"1e3", b"NaN", b"-Infinity", b'"NaN"', b'"Infinity"'):
                status, _, raw = post(b'{"lang":"' + lang.encode() + b'","renda_mensal":' + value + b'}')
                self.assertEqual(status, 400, value)
                error = json.loads(raw)
                self.assertEqual(error["erro"], error["detalhe"])
                self.assertRegex(error["erro"], r"floating-point|valid number" if lang == "en"
                                 else r"ponto flutuante|número válido")
            amount = "90071992547409.93"
            status, _, raw = post(json.dumps({"renda_anual": amount}).encode(), "?lang=" + lang)
            self.assertEqual(status, 200)
            payload = json.loads(raw, parse_float=no_float, parse_constant=no_float)
            annual = next(item["valor"] for item in payload["itens"] if item["codigo"] == "renda_anual")
            self.assertEqual(annual, amount)
            for value in payload["comparacao"]["anual"].values():
                self.assertIsInstance(value, str)
                self.assertTrue(Decimal(value).is_finite())

    def test_printable_dossier_policy_and_languages(self) -> None:
        for lang, title, amount, unwanted in (
            ("en", "Tax Dossier", "R$ 3,561.50", r"\b(imposto|dedução|educação|valor|lei|próximo|ações)\b"),
            ("pt-BR", "Dossiê Fiscal", "R$ 3.561,50", r"\b(tax|cap|law|loss|income|checklist|cliff|true|false)\b"),
        ):
            status, headers, raw = self._request(
                "/api/dossie-demo?lang=" + lang, method="POST", data=b"{}", token=self.token
            )
            self.assertEqual(status, 200)
            doc = raw.decode()
            self.assertIn(f"<html lang='{lang}'>", doc)
            self.assertIn(title, doc)
            self.assertIn("fictional data" if lang == "en" else "dados fictícios", doc)
            self.assertIn(amount, doc)
            self.assertIn("@media print", doc)
            self.assertNotRegex(doc, r"<script|https?://|@import|url\(|\sstyle=")
            css, = re.findall(r"(?s)<style>(.*?)</style>", doc)
            digest = base64.b64encode(hashlib.sha256(css.encode()).digest()).decode()
            self.assertIn("sha256-" + digest, headers["Content-Security-Policy"])
            self.assertIn("default-src 'none'", html.unescape(doc))
            self.assertIn("sha256-" + digest, doc)
            self.assertNotRegex(html.unescape(re.sub("<[^>]+>", " ", doc.split("<body>")[1])).lower(), unwanted)
        for directive in ("script-src 'self'", "connect-src 'self'", "object-src 'none'",
                          "base-uri 'none'", "form-action 'none'", "frame-ancestors 'none'"):
            self.assertIn(directive, CSP.split("; "))
        self.assertNotRegex(CSP, r"unsafe-|\*|https?:")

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

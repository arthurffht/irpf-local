from __future__ import annotations

import base64
import hashlib
import http.client
import json
import re
import tempfile
import threading
import unittest
from unittest.mock import patch
import urllib.error
import urllib.request
from pathlib import Path

from irpf_local import __version__
from irpf_local.audit import run_audit
from irpf_local.dossie import PRINT_CSS, render_dossie_html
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

    def test_update_requires_explicit_authenticated_post(self):
        with patch("irpf_local.update.check_online", return_value={
            "ok": True, "release_encontrada": True, "versao_remota": "9.0.0",
            "atualizacao_disponivel": True,
        }) as check:
            with make_server("127.0.0.1", 0):
                self._request("/")
                self._request("/api/health")
                self._request("/api/check-update")
                self._request("/api/check-update", method="POST", data=b"{}")
                check.assert_not_called()
            status, _, body = self._request("/api/check-update", method="POST",
                                            data=b"{}", token=self.token)
            check.assert_called_once_with()
            self.assertEqual(status, 200)
            result = json.loads(body)
            self.assertEqual(result["versao_remota"], "9.0.0")
            self.assertEqual(result["comando_atualizacao"], "pip install --upgrade irpf-local")
            self.assertTrue(result["release_url"].endswith("/releases/latest"))

    def test_project_assets(self):
        index = (WEB_DIR / "index.html").read_text(encoding="utf-8")
        script = (WEB_DIR / "app.js").read_text(encoding="utf-8")
        for control in ("save-project", "load-project", "project-file", "check-update"):
            self.assertIn(f'id="{control}"', index)
            self.assertIn(f'$("{control}")', script)
        self.assertIn('accept=".irpf.json"', index)
        self.assertEqual(script.count('postJson("/api/check-update")'), 1)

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
        self.assertIn("127.0.0.1 · Sem rede", html)
        self.assertIn(f"v{__version__}", html)
        self.assertNotIn("__IRPF_TOKEN__", html)
        self.assertNotIn("__IRPF_VERSION__", html)
        for asset in sorted(WEB_DIR.iterdir()):
            text = asset.read_text(encoding="utf-8")
            for marker in ("http://", "https://", "@import", "url(", "eval(", "new Function"):
                self.assertNotIn(marker, text, asset.name)

    def test_csp_blocks_inline_code_and_allows_only_the_dossier_style(self) -> None:
        self.assertNotIn("unsafe-inline", CSP)
        self.assertNotIn("unsafe-eval", CSP)
        digest = base64.b64encode(hashlib.sha256(PRINT_CSS.encode("utf-8")).digest()).decode("ascii")
        self.assertIn(f"style-src 'self' 'sha256-{digest}';", CSP)
        self.assertIn(f"<style>{PRINT_CSS}</style>", render_dossie_html(run_audit(demo=True)))

        _, _, body = self._request("/")
        html = body.decode("utf-8")
        self.assertIsNone(re.search(r"<script(?![^>]*\bsrc=)", html))
        self.assertIsNone(re.search(r"<style|\sstyle=|\son[a-z]+=", html))
        # Markup built in JavaScript is bound by the same policy.
        script = (WEB_DIR / "app.js").read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"<[a-z][^>`]*\s(?:style|on[a-z]+)=", script))

    def test_shell_has_every_module_and_control(self) -> None:
        _, _, body = self._request("/")
        html = body.decode("utf-8")
        modules = re.findall(r'data-nav="([a-z0-9]+)"', html)
        self.assertEqual(modules, ["simulador", "deducoes", "b3", "cripto", "pgd", "audit", "regras"])
        for module in modules:
            self.assertIn(f'id="workspace-{module}"', html)
            self.assertIn(f'href="#{module}"', html)
        for control in (
            'id="menu-button"',
            'id="rail-toggle"',
            'id="theme-toggle"',
            'data-lang="pt-BR"',
            'data-lang="en"',
        ):
            self.assertIn(control, html)
        icons = set(re.findall(r'<symbol id="(i-[a-z0-9-]+)"', html))
        script = (WEB_DIR / "app.js").read_text(encoding="utf-8")
        used = set(re.findall(r'href="#(i-[a-z0-9-]+)"', html))
        used |= {f"i-{name}" for name in re.findall(r'icon\("([a-z0-9-]+)"\)', script)}
        self.assertLessEqual(used, icons)

    def test_script_targets_exist_in_the_page(self) -> None:
        html = (WEB_DIR / "index.html").read_text(encoding="utf-8")
        script = (WEB_DIR / "app.js").read_text(encoding="utf-8")
        ids = set(re.findall(r'\sid="([^"]+)"', html)) | set(re.findall(r'\sid="([^"$]+)"', script))
        self.assertLessEqual(set(re.findall(r'\$\("([^"]+)"\)', script)), ids)
        actions = set(re.findall(r'data-action="([^"]+)"', html + script))
        self.assertLessEqual(actions, set(re.findall(r'"([a-z0-9-]+)": ', script)))

    def test_same_named_uploads_are_both_read(self) -> None:
        header = "data,lado,ticker,quantidade,preco,instituicao,taxas\n"
        first = (header + "2026-01-05,C,PETR4,100,10.50,XP,0\n").encode("utf-8")
        second = (header + "2026-01-06,V,PETR4,100,11.00,XP,0\n").encode("utf-8")
        body, content_type = _multipart([("ops.csv", first, "text/csv"), ("ops.csv", second, "text/csv")])
        status, _, raw = self._request(
            "/api/b3-upload",
            method="POST",
            data=body,
            headers={"Content-Type": content_type},
            token=self.token,
        )
        self.assertEqual(status, 200, raw.decode("utf-8"))
        self.assertEqual(json.loads(raw.decode("utf-8"))["eventos"], 2)

    def test_rejected_post_does_not_corrupt_the_connection(self) -> None:
        connection = http.client.HTTPConnection(*self.server.server_address[:2], timeout=10)
        self.addCleanup(connection.close)
        connection.request("POST", "/api/simular-2026", body=b'{"renda_mensal": "6500.00"}')
        response = connection.getresponse()
        self.assertEqual(response.status, 403)
        response.read()
        # The refused body must not be parsed as the next request on this socket.
        connection.request("GET", "/api/health")
        response = connection.getresponse()
        self.assertEqual(response.status, 200)
        self.assertTrue(json.loads(response.read())["ok"])

    def test_oversized_post_is_refused_and_closed(self) -> None:
        connection = http.client.HTTPConnection(*self.server.server_address[:2], timeout=10)
        self.addCleanup(connection.close)
        connection.putrequest("POST", "/api/b3-upload")
        connection.putheader("X-IRPF-Token", self.token)
        connection.putheader("Content-Length", str(10 * 1024 * 1024 + 1))
        connection.endheaders()
        response = connection.getresponse()
        self.assertEqual(response.status, 413)
        self.assertEqual(response.getheader("Connection"), "close")

    def test_static_css_and_js(self) -> None:
        status, headers, body = self._request("/styles.css")
        self.assertEqual(status, 200)
        self.assertIn("text/css", headers.get("Content-Type", ""))
        css = body.decode("utf-8")
        for marker in ('data-theme="dark"', "prefers-reduced-motion", "forced-colors", "tabular-nums", "@media print"):
            self.assertIn(marker, css)
        for path in ("/app.js", "/boot.js", "/i18n.js"):
            status, headers, body = self._request(path)
            self.assertEqual(status, 200, path)
            self.assertIn("javascript", headers.get("Content-Type", ""))
            self.assertEqual(headers.get("Content-Security-Policy"), CSP)
        self.assertIn("X-IRPF-Token", (WEB_DIR / "app.js").read_text(encoding="utf-8"))
        self.assertEqual(self._request("/../web_api.py")[0], 404)

    def test_health(self) -> None:
        status, _, body = self._request("/api/health")
        self.assertEqual(status, 200)
        payload = json.loads(body.decode("utf-8"))
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["versao"], __version__)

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

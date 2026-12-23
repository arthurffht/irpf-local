import base64
import gzip
import hashlib
import re
import io
import json
import tarfile
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from irpf_local.demo_portfolio import write_demo_xlsx
from irpf_local.pages_bridge import dispatch_api_request
from test_e2e_ui import POSTS, UPLOADS

ROOT = Path(__file__).resolve().parents[1]


class PagesTests(unittest.TestCase):
    def check_landing(self, output):
        from irpf_local.rules_loader import load_rules

        assets = {name: (output / name).read_bytes()
                  for name in ("index.html", "landing.css", "landing.js", "icon.svg")}
        html = assets["index.html"].decode()
        self.assertIn('href="./app/"', html)
        for path in ("./app/styles.css", "./app/boot.js", "pyodide"):
            self.assertNotIn(path, html.lower())
        self.assertNotIn(b"visibility: hidden", assets["landing.css"])
        self.assertLess(sum(len(gzip.compress(data)) for data in assets.values()), 35000)
        script = assets["landing.js"].decode()
        self.assertNotIn("pyodide", script.lower())
        self.assertIn("prefetch", script)
        self.assertIn('type="range"', html)
        self.assertIn('inputmode="decimal"', html)
        self.assertIn("prefers-reduced-motion", script)
        preview = json.loads(re.search(r"const rules = (.+);", script).group(1))
        rules = load_rules()
        self.assertEqual(preview["brackets"], rules["tabela_progressiva_mensal"])
        self.assertEqual(preview["discount"], rules["desconto_simplificado"]["mensal"])
        for key in ("coeficiente", "parcela", "isencao_efetiva_ate", "faixa_linear_ate"):
            self.assertEqual(preview[key], rules["lei_15270"]["art_3a"][key])

    def check_worker(self, app):
        worker = (app / "sw.js").read_text(encoding="utf-8")
        self.assertNotIn("__REVISION__", worker)
        self.assertNotRegex(worker, r"""cache\s*:\s*["']reload""")
        install = worker.split('addEventListener("activate"')[0]
        self.assertIn("cache.addAll(shell)", install)
        self.assertIn('"./pyodide-worker.js"', install)
        html = (app / "index.html").read_text(encoding="utf-8")
        self.assertIn("worker-src 'self'", html)
        self.assertIn('id="engine-status" role="status"', html)
        self.assertNotIn('<dialog', html)
        self.assertLess(html.index('src="./pyodide-bridge.js"'), html.index('src="./app.js"'))
        bridge = (app / "pyodide-bridge.js").read_text(encoding="utf-8")
        self.assertIn('new Worker("./pyodide-worker.js")', bridge)
        for blocked in ("showModal", "loadPyodide", "runPython", "visibility: hidden"):
            self.assertNotIn(blocked, bridge)
        for term in ("pending.set", "pending.values()", "pending.delete", "retry.onclick", "request.arrayBuffer()"):
            self.assertIn(term, bridge)
        engine = (app / "pyodide-worker.js").read_text(encoding="utf-8")
        for term in ("loadPyodide", "browser_request", "check_rules()", "dispatch(method", "failed: true"):
            self.assertIn(term, engine)
        self.assertLess(engine.index("check_rules()"), engine.index("ready: true"))
        for name in ("styles.css", "pages.css"):
            self.assertNotRegex((app / name).read_text(encoding="utf-8"),
                                r"body\s*\{[^}]*visibility:\s*hidden")
        for path in ("pyodide.asm.wasm", "python_stdlib.zip", "irpf_local.zip", "pyodide.asm.js"):
            self.assertNotIn(path, install)
            self.assertIn(path, worker)
        self.assertIn("cache.put(", worker)
        self.assertIn("hit && runtime.includes(path)", worker)
        self.assertIn("event.waitUntil(refresh", worker)

    def test_sidebar_and_palette(self):
        pages = ROOT / "scripts/pages"
        css = (ROOT / "src/irpf_local/web/styles.css").read_text(encoding="utf-8")
        self.assertNotIn(".local-pill::after", (pages / "pages.css").read_text(encoding="utf-8"))
        for selector in (".sidebar", ".sidebar-foot"):
            self.assertRegex(css, re.escape(selector) + r"\s*\{[^}]*overflow-x:\s*hidden")
        bridge = (pages / "pyodide-bridge.js").read_text(encoding="utf-8")
        for label in ("No navegador · Local", "In browser · Local"):
            self.assertIn(label, bridge)
        landing = (pages / "landing.css").read_text(encoding="utf-8")
        tokens = re.findall(r"--[\w-]+: #[A-F0-9]{6};", landing)
        self.assertEqual(len(tokens), 28)
        for token in tokens:
            self.assertIn(token, css)

    def test_guided_view(self):
        web = ROOT / "src/irpf_local/web"
        page = (web / "index.html").read_text(encoding="utf-8")
        script = (web / "app.js").read_text(encoding="utf-8")
        boot = (web / "boot.js").read_text(encoding="utf-8")
        words = (web / "i18n.js").read_text(encoding="utf-8")
        for mode in ("guided", "complete"):
            self.assertIn(f'id="{mode}"', page)
            self.assertIn(f'$("{mode}").setAttribute("aria-pressed"', script)
        self.assertIn('read("irpf-local-mode")', boot)
        self.assertIn('remember("irpf-local-mode"', script)
        self.assertIn('!modules.includes(name)', script)
        guide = page.split('<section id="guide"', 1)[1].split("</section>", 1)[0]
        for key in ("income", "deductions", "result", "sample", "skip", "open"):
            self.assertIn(f'data-i18n="guide.{key}"', guide)
        for key in set(re.findall(r'"((?:guide|engine)\.\w+)"', page + script)):
            self.assertEqual(words.count(f'"{key}":'), 2, key)
        self.assertIn('href="#pgd"', guide)
        self.assertIn('load("guide", () => postJson("/api/deducoes", body))', script)
        self.assertIn('legalNotes(result.legal_basis, "guide-legal")', script)
        self.assertNotIn("pyodide", page.lower())

    def test_bundle(self):
        # Keep unit tests offline. The deployment build verifies the real runtime.
        with patch.object(sys, "path", [str(ROOT), *sys.path]):
            from scripts import build_pages

            with tempfile.TemporaryDirectory() as tmp:
                archive = Path(tmp) / "runtime.tgz"
                with tarfile.open(archive, "w:gz") as package:
                    for name in build_pages.RUNTIME_FILES:
                        entry = tarfile.TarInfo("package/" + name)
                        entry.size = len(name)
                        package.addfile(entry, io.BytesIO(name.encode()))
                digest = base64.b64encode(hashlib.sha512(archive.read_bytes()).digest())
                integrity = patch.object(build_pages, "INTEGRITY", digest)
                integrity.start()
                self.addCleanup(integrity.stop)
                output = Path(tmp)
                build_pages.build(output, archive)
                app = output / "app"
                self.check_landing(output)
                self.check_worker(app)
                for name in (*build_pages.RUNTIME_FILES, "index.html", "pyodide-bridge.js", "sw.js", "manifest.webmanifest"):
                    self.assertTrue((app / name).stat().st_size)
                self.assertEqual(json.loads((app / "manifest.webmanifest").read_bytes())["scope"], "./")
                for name in ("app.js", "i18n.js", "boot.js", "styles.css"):
                    self.assertEqual((app / name).read_bytes(), (ROOT / "src/irpf_local/web" / name).read_bytes())
                bundle = app / "irpf_local.zip"
                original = bundle.read_bytes()
                build_pages.build(output, archive)
                self.assertEqual(original, bundle.read_bytes())
                with zipfile.ZipFile(bundle) as archive:
                    self.assertIsNone(archive.testzip())
                    self.assertFalse(any("__pycache__" in name for name in archive.namelist()))
                subprocess.run([sys.executable, "-I", "-c", """
import sys, json, importlib.resources
sys.path.insert(0, 'irpf_local.zip')
import irpf_local.pages_bridge
rules = importlib.resources.files('irpf_local') / 'rules'
for name in ('2026.json', 'ativos_b3.json'):
    assert json.loads((rules / name).read_bytes())
"""], cwd=app, check=True)

    @patch("socket.socket", side_effect=AssertionError("Network access"))
    def test_routes(self, socket):
        for route in ("health", "status", "rules", "regras"):
            self.assertEqual(dispatch_api_request("GET", "/api/" + route)[0], 200)
        for route, data in POSTS.items():
            with self.subTest(route=route):
                status, media, result = dispatch_api_request(
                    "POST", "/api/" + route + "?lang=en", json.dumps(data).encode()
                )
                self.assertEqual(status, 200)
                self.assertEqual(media, "text/html" if route == "dossie-demo" else "application/json")
                self.assertTrue(result)
        for route, data in UPLOADS.items():
            with self.subTest(route=route):
                response = dispatch_api_request("POST", "/api/" + route, data, headers={"Content-Type": "text/csv"})
                self.assertEqual(response[0], 200)
        self.assertEqual(dispatch_api_request("POST", "/api/check-update")[2]["modo"], "pages")
        self.assertEqual(dispatch_api_request("POST", "/api/missing")[0], 404)
        self.assertEqual(dispatch_api_request("POST", "/api/simular-2026", b'{"renda_mensal":1.1}')[0], 400)
        socket.assert_not_called()

    def test_guided_balances(self):
        cases = (
            ("0.00", "0.00", "imposto_devido", "0.00"),
            ("69600.00", "3200.00", "imposto_a_restituir", "555.56"),
            ("69600.00", "0.00", "imposto_a_pagar", "2644.44"),
        )
        for income, withheld, field, amount in cases:
            with self.subTest(field=field):
                body = {
                    "renda_tributavel_anual": income, "irrf_retido": withheld,
                    "inss": "0.00", "dependentes": "0", "despesas_medicas": "0.00",
                    "pgbl": "0.00", "despesas_educacao": [{"pessoa": "titular", "valor": "0.00"}],
                }
                status, _, data = dispatch_api_request(
                    "POST", "/api/deducoes?lang=pt-BR", json.dumps(body).encode()
                )
                self.assertEqual(status, 200)
                self.assertTrue(data["legal_basis"])
                best = data["recomendacao"]["modelo"]
                model = data["completa" if best == "completa" else "simplificada"]
                self.assertEqual(model[field], amount)

    def test_workbook(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = write_demo_xlsx(Path(tmp) / "demo.xlsx").read_bytes()
        for route in ("b3", "pgd"):
            path = "/api/" + route + "-upload"
            status, _, payload = dispatch_api_request("POST", path, data)
            self.assertEqual(status, 200)
            self.assertEqual(payload["origem"], "upload")
            body = (b'--demo\r\nContent-Disposition: form-data; name="file"; filename="demo.xlsx"\r\n\r\n'
                    + data + b'\r\n--demo--\r\n')
            headers = {"Content-Type": "multipart/form-data; boundary=demo", "X-IRPF-Year": "2026"}
            self.assertEqual(dispatch_api_request("POST", path, body, headers=headers)[0], 200)

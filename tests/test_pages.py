import base64
import hashlib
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
                self.assertIn('./app/', (output / "index.html").read_text(encoding="utf-8"))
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

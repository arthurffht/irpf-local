"""Build GitHub Pages with the standard library. Use --runtime for offline builds."""

import argparse
import base64
import hashlib
import io
import json
import sys
import tarfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "src/irpf_local"
PAGES = ROOT / "scripts/pages"
VERSION = "0.27.7"
INTEGRITY = "RUSVJlhQdfWfgO9hVHCiXoG+nVZQRS5D9FzgpLJ/VcgGBLSAKoPL8kTiOikxbHQm1kRISeWUBdulEgO26qpSRA=="
RUNTIME_FILES = ("pyodide.js", "pyodide.asm.js", "pyodide.asm.wasm", "pyodide-lock.json", "python_stdlib.zip")


def runtime(app, archive):
    if archive:
        data = archive.read_bytes()
    else:
        url = f"https://registry.npmjs.org/pyodide/-/pyodide-{VERSION}.tgz"
        with urllib.request.urlopen(url, timeout=90) as response:
            data = response.read()
    if hashlib.sha512(data).digest() != base64.b64decode(INTEGRITY):
        raise ValueError("Unexpected Pyodide archive checksum")
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as package:
        for name in RUNTIME_FILES:
            (app / name).write_bytes(package.extractfile("package/" + name).read())


def build(output, archive=None):
    sys.path.insert(0, str(PACKAGE.parent))
    from irpf_local import __version__
    from irpf_local.dossie import DOSSIE_STYLE_HASH
    from irpf_local.rules_loader import load_rules

    app = output / "app"
    app.mkdir(parents=True, exist_ok=True)
    runtime(app, archive)
    with zipfile.ZipFile(app / "irpf_local.zip", "w") as bundle:
        for path in sorted(PACKAGE.rglob("*")):
            if path.suffix == ".py" or (path.parent == PACKAGE / "rules" and path.suffix == ".json"):
                entry = zipfile.ZipInfo(path.relative_to(PACKAGE.parent).as_posix())
                entry.create_system = 3
                bundle.writestr(entry, path.read_bytes().replace(b"\r\n", b"\n"), zipfile.ZIP_DEFLATED)

    for name in ("app.js", "i18n.js", "boot.js", "styles.css"):
        (app / name).write_bytes((PACKAGE / "web" / name).read_bytes())
    rules = load_rules()
    reduction = rules["lei_15270"]["art_3a"]
    preview = {
        "discount": rules["desconto_simplificado"]["mensal"],
        "brackets": rules["tabela_progressiva_mensal"],
        **{key: reduction[key] for key in ("isencao_efetiva_ate", "faixa_linear_ate", "parcela", "coeficiente")},
    }
    script = (PAGES / "landing.js").read_text(encoding="utf-8")
    (output / "landing.js").write_text(script.replace("__RULES__", json.dumps(preview)), encoding="utf-8", newline="\n")
    (output / "index.html").write_bytes((PAGES / "landing.html").read_bytes())
    for name in ("icon.svg", "landing.css"):
        (output / name).write_bytes((PAGES / name).read_bytes())
    for name in ("pyodide-worker.js", "pyodide-bridge.js", "manifest.webmanifest", "icon.svg", "pages.css"):
        (app / name).write_bytes((PAGES / name).read_bytes())

    html = (PACKAGE / "web/index.html").read_text(encoding="utf-8")
    html = html.replace('="/', '="./').replace("__IRPF_TOKEN__", "browser").replace("__IRPF_VERSION__", __version__)
    html = html.replace('  <link rel="stylesheet" href="./styles.css">', f"""  <link rel="icon" href="./icon.svg">
  <link rel="manifest" href="./manifest.webmanifest">
  <link rel="stylesheet" href="./pages.css">
  <meta http-equiv="Content-Security-Policy" content="default-src 'self'; script-src 'self' 'wasm-unsafe-eval'; style-src 'self' 'sha256-{DOSSIE_STYLE_HASH}'; img-src 'self' data:; form-action 'none'; worker-src 'self'; object-src 'none'; base-uri 'none'">
  <link rel="stylesheet" href="./styles.css">
  <link rel="preload" as="script" href="./i18n.js">
  <link rel="preload" as="script" href="./pyodide-bridge.js">
  <link rel="preload" as="script" href="./app.js">""")
    html = html.replace('<main id="main" tabindex="-1">', """<div id="engine-status" role="status">
        <span data-i18n="engine.loading"></span>
        <button class="link-button" hidden data-i18n="engine.retry"></button>
      </div>
      <main id="main" tabindex="-1">""")
    html = html.replace('<script src="./app.js">',
                        '<script src="./pyodide-bridge.js"></script>\n  <script src="./app.js">')
    (app / "index.html").write_text(html, encoding="utf-8", newline="\n")
    worker = (PAGES / "sw.js").read_bytes()
    digest = hashlib.sha256(worker)
    for path in sorted(app.iterdir()):
        if path.is_file() and path.name != "sw.js":
            digest.update(path.read_bytes())
    (app / "sw.js").write_bytes(worker.replace(b"__REVISION__", digest.hexdigest()[:20].encode()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("site"))
    parser.add_argument("--runtime", type=Path, help=f"Local pyodide-{VERSION}.tgz from npm")
    args = parser.parse_args()
    build(args.output, args.runtime)

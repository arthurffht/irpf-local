"""Loopback-only HTTP server for the Caderno Fiscal local UI."""

from __future__ import annotations

import json
import mimetypes
import secrets
import socket
import sys
import tempfile
import threading
import webbrowser
from email.parser import BytesParser
from email.policy import default as email_policy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

from irpf_local import __version__
from irpf_local.demo_portfolio import write_demo_xlsx
from irpf_local.demo_v040 import write_demo_cripto_csv, write_demo_exterior_csv
from irpf_local.web_api import (
    ApiError,
    assess_paths,
    audit_payload,
    cripto_payload,
    deducoes_payload,
    demo_deducoes,
    dossie_html,
    exterior_payload,
    parse_json_object,
    pgd_paths,
    rules_payload,
    simular_payload,
)

WEB_DIR = Path(__file__).resolve().parent / "web"
MAX_UPLOAD_BYTES = 10 * 1024 * 1024
LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}
CSP = (
    "default-src 'self'; script-src 'self' 'unsafe-inline'; "
    "style-src 'self' 'unsafe-inline'; connect-src 'self'; "
    "img-src 'self' data:; object-src 'none'; base-uri 'none'"
)
STATIC_FILES = {
    "/": "index.html",
    "/index.html": "index.html",
    "/styles.css": "styles.css",
    "/app.js": "app.js",
}


class CadernoHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address: tuple[str, int], token: str) -> None:
        super().__init__(address, CadernoHandler)
        self.token = token


def _json_bytes(payload: dict[str, Any]) -> bytes:
    return json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8") + b"\n"


def _safe_filename(name: str, *, allowed: set[str] | None = None) -> str:
    cleaned = Path(name.replace("\\", "/")).name
    if not cleaned or cleaned in {".", ".."}:
        raise ApiError("nome de arquivo inválido")
    suffix = Path(cleaned).suffix.lower()
    permitted = allowed or {".xlsx", ".csv"}
    if suffix not in permitted:
        raise ApiError("envie um arquivo " + " ou ".join(sorted(permitted)))
    return cleaned


def _parse_multipart(
    content_type: str,
    body: bytes,
    *,
    allowed: set[str] | None = None,
) -> list[tuple[str, bytes]]:
    header = f"Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n".encode("utf-8")
    message = BytesParser(policy=email_policy).parsebytes(header + body)
    if not message.is_multipart():
        raise ApiError("envio multipart inválido")
    files: list[tuple[str, bytes]] = []
    for part in message.iter_parts():
        filename = part.get_filename()
        if not filename:
            continue
        payload = part.get_payload(decode=True)
        if payload is None:
            payload = b""
        if not isinstance(payload, (bytes, bytearray)):
            raise ApiError("conteúdo de arquivo inválido")
        files.append((_safe_filename(filename, allowed=allowed), bytes(payload)))
    if not files:
        raise ApiError("nenhum arquivo encontrado no envio")
    return files


class CadernoHandler(BaseHTTPRequestHandler):
    server: CadernoHTTPServer
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A003
        sys.stderr.write("caderno-fiscal: " + (format % args) + "\n")

    def _host_allowed(self) -> bool:
        host = self.headers.get("Host", "")
        if host.startswith("["):
            hostname = host[1:].split("]", 1)[0]
        else:
            hostname = host.split(":", 1)[0]
        return hostname in LOOPBACK_HOSTS or hostname == ""

    def _send(
        self,
        status: int,
        body: bytes,
        content_type: str,
        *,
        extra: dict[str, str] | None = None,
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Content-Security-Policy", CSP)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        if extra:
            for key, value in extra.items():
                self.send_header(key, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _send_json(self, status: int, payload: dict[str, Any]) -> None:
        self._send(status, _json_bytes(payload), "application/json; charset=utf-8")

    def _reject_if_needed(self) -> bool:
        if not self._host_allowed():
            self._send_json(403, {"ok": False, "erro": "host recusado; use 127.0.0.1"})
            return True
        return False

    def _read_body(self) -> bytes:
        length_raw = self.headers.get("Content-Length", "0")
        try:
            length = int(length_raw)
        except ValueError as exc:
            raise ApiError("Content-Length inválido") from exc
        if length < 0:
            raise ApiError("Content-Length inválido")
        if length > MAX_UPLOAD_BYTES:
            raise ApiError("arquivo maior que o limite de 10 MB", status=413)
        return self.rfile.read(length) if length else b""

    def _require_token(self) -> bool:
        provided = self.headers.get("X-IRPF-Token", "")
        expected = self.server.token
        if (
            not provided
            or len(provided) != len(expected)
            or not secrets.compare_digest(provided, expected)
        ):
            self._send_json(403, {"ok": False, "erro": "token ausente ou inválido"})
            return False
        return True

    def do_HEAD(self) -> None:  # noqa: N802
        self.do_GET()

    def do_GET(self) -> None:  # noqa: N802
        if self._reject_if_needed():
            return
        path = unquote(urlparse(self.path).path)
        if path == "/api/health":
            self._send_json(
                200,
                {
                    "ok": True,
                    "versao": __version__,
                    "bind": "127.0.0.1",
                    "zero_pii": True,
                },
            )
            return
        if path == "/api/rules":
            try:
                self._send_json(200, rules_payload())
            except ApiError as exc:
                self._send_json(exc.status, {"ok": False, "erro": str(exc)})
            return
        if path == "/favicon.ico":
            self._send(204, b"", "image/x-icon")
            return
        relative = STATIC_FILES.get(path)
        if relative is None:
            self._send_json(404, {"ok": False, "erro": "não encontrado"})
            return
        target = (WEB_DIR / relative).resolve()
        if WEB_DIR.resolve() not in target.parents and target != WEB_DIR.resolve():
            self._send_json(404, {"ok": False, "erro": "não encontrado"})
            return
        if not target.is_file():
            self._send_json(500, {"ok": False, "erro": "arquivo da interface ausente"})
            return
        data = target.read_bytes()
        if relative == "index.html":
            html = data.decode("utf-8").replace("__IRPF_TOKEN__", self.server.token)
            html = html.replace("__IRPF_VERSION__", __version__)
            data = html.encode("utf-8")
            content_type = "text/html; charset=utf-8"
        else:
            content_type = mimetypes.guess_type(relative)[0] or "application/octet-stream"
            if relative.endswith(".css"):
                content_type = "text/css; charset=utf-8"
            elif relative.endswith(".js"):
                content_type = "text/javascript; charset=utf-8"
        self._send(200, data, content_type)

    def do_POST(self) -> None:  # noqa: N802
        if self._reject_if_needed():
            return
        path = unquote(urlparse(self.path).path)
        if not path.startswith("/api/"):
            self._send_json(404, {"ok": False, "erro": "não encontrado"})
            return
        if not self._require_token():
            return
        try:
            body = self._read_body()
            if path == "/api/simular-2026":
                payload = parse_json_object(body)
                self._send_json(200, simular_payload(payload))
                return
            if path == "/api/b3-demo":
                self._handle_demo()
                return
            if path == "/api/b3-upload":
                self._handle_upload(body)
                return
            if path == "/api/pgd-demo":
                self._handle_pgd_demo(body)
                return
            if path == "/api/pgd-upload":
                self._handle_pgd_upload(body)
                return
            if path == "/api/deducoes":
                payload = parse_json_object(body)
                self._send_json(200, deducoes_payload(payload))
                return
            if path == "/api/deducoes-demo":
                self._send_json(200, demo_deducoes())
                return
            if path == "/api/cripto-demo":
                self._handle_cripto_demo()
                return
            if path == "/api/cripto-upload":
                self._handle_tabular_upload(body, kind="cripto")
                return
            if path == "/api/exterior-demo":
                self._handle_exterior_demo(body)
                return
            if path == "/api/exterior-upload":
                self._handle_tabular_upload(body, kind="exterior")
                return
            if path == "/api/audit-demo":
                self._send_json(200, audit_payload(demo=True))
                return
            if path == "/api/audit":
                payload = parse_json_object(body) if body else {}
                self._send_json(
                    200,
                    audit_payload(
                        demo=bool(payload.get("demo")),
                        renda_anual=payload.get("renda_anual"),
                        deducoes=payload.get("deducoes"),
                    ),
                )
                return
            if path == "/api/dossie-demo":
                html = dossie_html(demo=True).encode("utf-8")
                self._send(200, html, "text/html; charset=utf-8")
                return
            if path == "/api/pgd-completo-demo":
                self._handle_pgd_completo_demo(body)
                return
            self._send_json(404, {"ok": False, "erro": "não encontrado"})
        except ApiError as exc:
            self._send_json(exc.status, {"ok": False, "erro": str(exc)})
        except Exception:
            self._send_json(400, {"ok": False, "erro": "não foi possível processar o pedido"})

    def _handle_demo(self) -> None:
        with tempfile.TemporaryDirectory(prefix="irpf-demo-") as tmp:
            path = write_demo_xlsx(Path(tmp) / "demo-carteira.xlsx")
            payload = assess_paths([path])
            payload["origem"] = "demo-zero-pii"
            payload["aviso"] = (
                "Carteira demonstrativa sintética. Tickers, datas e valores são fictícios."
            )
            self._send_json(200, payload)

    def _handle_upload(self, body: bytes) -> None:
        content_type = self.headers.get("Content-Type", "")
        files: list[tuple[str, bytes]]
        if content_type.startswith("multipart/form-data"):
            files = _parse_multipart(content_type, body)
        elif content_type in {
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "text/csv",
            "application/csv",
            "application/octet-stream",
        }:
            filename = _safe_filename(self.headers.get("X-Filename", "upload.xlsx"))
            files = [(filename, body)]
        else:
            raise ApiError("envie multipart/form-data com um arquivo .xlsx ou .csv")
        with tempfile.TemporaryDirectory(prefix="irpf-upload-") as tmp:
            paths: list[Path] = []
            for name, data in files:
                if len(data) > MAX_UPLOAD_BYTES:
                    raise ApiError("arquivo maior que o limite de 10 MB", status=413)
                target = Path(tmp) / name
                target.write_bytes(data)
                paths.append(target)
            payload = assess_paths(paths)
            payload["origem"] = "upload"
            self._send_json(200, payload)

    def _year_from_body(self, body: bytes) -> int:
        if not body or body.strip() in {b"", b"{}"}:
            return 2026
        content_type = self.headers.get("Content-Type", "")
        if content_type.startswith("application/json"):
            payload = parse_json_object(body)
            year = payload.get("year", payload.get("ano", 2026))
            if isinstance(year, bool) or isinstance(year, float):
                raise ApiError("year deve ser inteiro")
            return int(year)
        return 2026

    def _handle_pgd_demo(self, body: bytes) -> None:
        year = self._year_from_body(body)
        with tempfile.TemporaryDirectory(prefix="irpf-demo-") as tmp:
            path = write_demo_xlsx(Path(tmp) / "demo-carteira.xlsx")
            payload = pgd_paths([path], year=year)
            payload["origem"] = "demo-zero-pii"
            payload["aviso"] = (
                "Carteira demonstrativa sintética. Tickers, datas e valores são fictícios."
            )
            self._send_json(200, payload)

    def _handle_pgd_upload(self, body: bytes) -> None:
        content_type = self.headers.get("Content-Type", "")
        year = 2026
        files: list[tuple[str, bytes]]
        if content_type.startswith("multipart/form-data"):
            files = _parse_multipart(content_type, body)
        elif content_type in {
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "text/csv",
            "application/csv",
            "application/octet-stream",
        }:
            filename = _safe_filename(self.headers.get("X-Filename", "upload.xlsx"))
            files = [(filename, body)]
        else:
            raise ApiError("envie multipart/form-data com um arquivo .xlsx ou .csv")
        year_header = self.headers.get("X-IRPF-Year", "")
        if year_header:
            year = int(year_header)
        with tempfile.TemporaryDirectory(prefix="irpf-upload-") as tmp:
            paths: list[Path] = []
            for name, data in files:
                if len(data) > MAX_UPLOAD_BYTES:
                    raise ApiError("arquivo maior que o limite de 10 MB", status=413)
                target = Path(tmp) / name
                target.write_bytes(data)
                paths.append(target)
            payload = pgd_paths(paths, year=year)
            payload["origem"] = "upload"
            self._send_json(200, payload)

    def _handle_cripto_demo(self) -> None:
        with tempfile.TemporaryDirectory(prefix="irpf-cripto-") as tmp:
            path = write_demo_cripto_csv(Path(tmp) / "demo-cripto.csv")
            payload = cripto_payload(path)
            payload["origem"] = "demo-zero-pii"
            payload["aviso"] = "Carteira cripto demonstrativa sintética. Ativos e valores são fictícios."
            self._send_json(200, payload)

    def _handle_exterior_demo(self, body: bytes) -> None:
        year = self._year_from_body(body)
        with tempfile.TemporaryDirectory(prefix="irpf-exterior-") as tmp:
            path = write_demo_exterior_csv(Path(tmp) / "demo-exterior.csv")
            payload = exterior_payload(path, year=year)
            payload["origem"] = "demo-zero-pii"
            payload["aviso"] = (
                "Carteira exterior demonstrativa sintética. Tickers, PTAX e valores são fictícios."
            )
            self._send_json(200, payload)

    def _handle_pgd_completo_demo(self, body: bytes) -> None:
        year = self._year_from_body(body)
        with tempfile.TemporaryDirectory(prefix="irpf-pgd-completo-") as tmp:
            b3 = write_demo_xlsx(Path(tmp) / "demo-carteira.xlsx")
            cripto = write_demo_cripto_csv(Path(tmp) / "demo-cripto.csv")
            exterior = write_demo_exterior_csv(Path(tmp) / "demo-exterior.csv")
            payload = pgd_paths([b3], year=year, cripto_file=cripto, exterior_file=exterior)
            payload["origem"] = "demo-zero-pii"
            payload["aviso"] = (
                "Fichas demonstrativas com B3, criptoativos e exterior sintéticos."
            )
            self._send_json(200, payload)

    def _handle_tabular_upload(self, body: bytes, *, kind: str) -> None:
        content_type = self.headers.get("Content-Type", "")
        allowed = {".csv", ".json"}
        files: list[tuple[str, bytes]]
        if content_type.startswith("multipart/form-data"):
            files = _parse_multipart(content_type, body, allowed=allowed)
        elif content_type in {"text/csv", "application/csv", "application/json", "application/octet-stream"}:
            filename = _safe_filename(
                self.headers.get("X-Filename", "upload.csv"),
                allowed=allowed,
            )
            files = [(filename, body)]
        else:
            raise ApiError("envie multipart/form-data com um arquivo .csv ou .json")
        year_header = self.headers.get("X-IRPF-Year", "")
        year = int(year_header) if year_header else 2026
        with tempfile.TemporaryDirectory(prefix=f"irpf-{kind}-") as tmp:
            name, data = files[0]
            if len(data) > MAX_UPLOAD_BYTES:
                raise ApiError("arquivo maior que o limite de 10 MB", status=413)
            target = Path(tmp) / name
            target.write_bytes(data)
            if kind == "cripto":
                payload = cripto_payload(target, year=year)
            else:
                payload = exterior_payload(target, year=year)
            payload["origem"] = "upload"
            self._send_json(200, payload)


def _assert_loopback(host: str) -> str:
    normalized = host.strip().lower()
    if normalized in {"127.0.0.1", "localhost"}:
        return "127.0.0.1"
    if normalized in {"::1", "[::1]"}:
        return "::1"
    raise ValueError("o servidor local aceita apenas endereços de loopback (127.0.0.1)")


def _port_free(host: str, port: int) -> bool:
    family = socket.AF_INET6 if host == "::1" else socket.AF_INET
    with socket.socket(family, socket.SOCK_STREAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind((host, port))
        except OSError:
            return False
    return True


def make_server(host: str = "127.0.0.1", port: int = 8765) -> CadernoHTTPServer:
    bind_host = _assert_loopback(host)
    token = secrets.token_urlsafe(24)
    chosen = port
    if port != 0 and not _port_free(bind_host, port):
        chosen = 0
    try:
        server = CadernoHTTPServer((bind_host, chosen), token)
    except OSError:
        if chosen == 0:
            raise
        server = CadernoHTTPServer((bind_host, 0), token)
    return server


def run_ui(
    *,
    host: str = "127.0.0.1",
    port: int = 8765,
    open_browser: bool = True,
) -> int:
    server = make_server(host=host, port=port)
    bound_host, bound_port = server.server_address[:2]
    display_host = "127.0.0.1" if bound_host in {"0.0.0.0", "::"} else bound_host
    url = f"http://{display_host}:{bound_port}/"
    print(f"Caderno Fiscal {__version__}")
    print(f"escutando em {url}")
    print("100% local · loopback · Zero-PII · sem telemetria")
    print("interrompa com Ctrl+C")
    if open_browser:
        try:
            webbrowser.open(url)
        except Exception:
            print("não foi possível abrir o navegador automaticamente", file=sys.stderr)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        thread.join()
    except KeyboardInterrupt:
        print("\nencerrando o Caderno Fiscal")
    finally:
        server.shutdown()
        server.server_close()
    return 0

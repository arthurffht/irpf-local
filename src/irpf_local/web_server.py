"""Loopback-only HTTP server for the Caderno Fiscal local UI."""

from __future__ import annotations

import json
import mimetypes
import os
import re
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
from socketserver import TCPServer
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

from irpf_local import __version__
from irpf_local.demo_portfolio import write_demo_xlsx
from irpf_local.demo_v040 import write_demo_cripto_csv, write_demo_exterior_csv
from irpf_local.dossie import DOSSIE_STYLE_HASH
from irpf_local.i18n import DEFAULT_LANG, localize_error, parse_lang, tr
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
LOOPBACK_HOST = re.compile(r"(?:127\.0\.0\.1|localhost)(?::[0-9]{1,5})?", re.IGNORECASE)
# The dossier preview is an in-page document that inherits this policy. Its one
# stylesheet is allowed by hash, so no inline script or style is ever trusted.
CSP = (
    "default-src 'self'; script-src 'self'; "
    f"style-src 'self' 'sha256-{DOSSIE_STYLE_HASH}'; connect-src 'self'; "
    "img-src 'self' data:; object-src 'none'; base-uri 'none'; "
    "form-action 'none'; frame-ancestors 'none'"
)
STATIC_FILES = {
    "/": "index.html",
    "/index.html": "index.html",
    "/styles.css": "styles.css",
    "/app.js": "app.js",
    "/boot.js": "boot.js",
    "/i18n.js": "i18n.js",
}


class CadernoHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address: tuple[str, int], token: str) -> None:
        super().__init__((_assert_loopback(address[0]), address[1]), CadernoHandler)
        self.token = token

    def server_bind(self) -> None:
        # HTTPServer normally looks up the host name. The numeric loopback
        # address is already known and needs no resolver.
        TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]

    def handle_error(self, request: Any, client_address: Any) -> None:
        # Closing a tab mid-response is normal and needs no traceback.
        if not isinstance(sys.exc_info()[1], ConnectionError):
            super().handle_error(request, client_address)


def _json_bytes(payload: dict[str, Any]) -> bytes:
    return json.dumps(payload, ensure_ascii=False, allow_nan=False, indent=2).encode("utf-8") + b"\n"


def _safe_filename(name: str, *, allowed: set[str] | None = None) -> str:
    cleaned = Path(name.replace("\\", "/")).name
    reserved = os.path.isreserved(cleaned) if hasattr(os.path, "isreserved") else Path(cleaned).is_reserved()
    if not cleaned or cleaned in {".", ".."} or ":" in cleaned or reserved:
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


def _write_uploads(directory: Path, files: list[tuple[str, bytes]]) -> list[Path]:
    """Store uploads in separate folders so equal file names never overwrite."""
    paths: list[Path] = []
    for index, (name, data) in enumerate(files):
        folder = directory / str(index)
        folder.mkdir()
        target = folder / name
        target.write_bytes(data)
        paths.append(target)
    return paths


class CadernoHandler(BaseHTTPRequestHandler):
    server: CadernoHTTPServer
    protocol_version = "HTTP/1.1"
    # Language asked for by the request, or None to keep the original messages.
    requested_lang: str | None = None
    # True while a POST body is still unread.
    body_pending = False

    @property
    def lang(self) -> str:
        return self.requested_lang or DEFAULT_LANG

    def _read_lang(self, body: bytes = b"") -> None:
        """Accept ``?lang=`` on any endpoint, or ``lang`` in a JSON body."""
        values = parse_qs(urlparse(self.path).query).get("lang")
        self.requested_lang = parse_lang(values[0]) if values else None
        if self.requested_lang is None and body.lstrip().startswith(b"{"):
            # Read the language even when a numeric field will fail validation.
            try:
                obj = json.loads(body, parse_float=str, parse_constant=str)
            except (ValueError, RecursionError):
                return
            self.requested_lang = parse_lang(obj.get("lang"))

    def _send_error_json(self, status: int, message: str) -> None:
        payload = {"ok": False, "erro": message}
        if self.requested_lang is not None:
            localized = localize_error(message, self.requested_lang)
            payload = {"ok": False, "erro": localized, "detalhe": localized}
        self._send_json(status, payload)

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A003
        sys.stderr.write("caderno-fiscal: " + (format % args) + "\n")

    def _host_allowed(self) -> bool:
        hosts = self.headers.get_all("Host", [])
        return len(hosts) == 1 and LOOPBACK_HOST.fullmatch(hosts[0]) is not None

    def _send(
        self,
        status: int,
        body: bytes,
        content_type: str,
        *,
        extra: dict[str, str] | None = None,
    ) -> None:
        if self.body_pending:
            self._discard_body()
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Content-Security-Policy", CSP)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        if self.body_pending:
            self.close_connection = True
            self.send_header("Connection", "close")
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
            self._send_error_json(403, "host recusado; use 127.0.0.1")
            return True
        return False

    def _read_body(self) -> bytes:
        length = self._body_length()
        if length is None:
            raise ApiError("Content-Length inválido")
        if length > MAX_UPLOAD_BYTES:
            raise ApiError("arquivo maior que o limite de 10 MB", status=413)
        body = self.rfile.read(length) if length else b""
        self.body_pending = False
        return body

    def _body_length(self) -> int | None:
        lengths = self.headers.get_all("Content-Length", ["0"])
        if "Transfer-Encoding" in self.headers or len(lengths) != 1:
            return None
        return int(lengths[0]) if re.fullmatch(r"[0-9]{1,18}", lengths[0]) else None

    def _discard_body(self) -> None:
        """Drop the body of a refused POST, so it is not read as the next request."""
        remaining = self._body_length()
        if remaining is None or remaining > MAX_UPLOAD_BYTES:
            return
        while remaining:
            chunk = self.rfile.read(min(remaining, 65536))
            if not chunk:
                return
            remaining -= len(chunk)
        self.body_pending = False

    def _require_token(self) -> bool:
        provided = self.headers.get("X-IRPF-Token", "")
        expected = self.server.token
        if (
            not provided
            or not provided.isascii()
            or len(self.headers.get_all("X-IRPF-Token")) != 1
            or len(provided) != len(expected)
            or not secrets.compare_digest(provided, expected)
        ):
            self._send_error_json(403, "token ausente ou inválido")
            return False
        return True

    def _unsupported_method(self) -> None:
        self._read_lang()
        self.close_connection = True
        self._send_error_json(405, "método não permitido")

    do_OPTIONS = do_PUT = do_DELETE = do_PATCH = _unsupported_method

    def do_HEAD(self) -> None:  # noqa: N802
        self.do_GET()

    def do_GET(self) -> None:  # noqa: N802
        self._read_lang()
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
                self._send_json(200, rules_payload(lang=self.lang))
            except ApiError as exc:
                self._send_error_json(exc.status, str(exc))
            return
        if path == "/favicon.ico":
            self._send(204, b"", "image/x-icon")
            return
        relative = STATIC_FILES.get(path)
        if relative is None:
            self._send_error_json(404, "não encontrado")
            return
        target = (WEB_DIR / relative).resolve()
        if WEB_DIR.resolve() not in target.parents and target != WEB_DIR.resolve():
            self._send_error_json(404, "não encontrado")
            return
        if not target.is_file():
            self._send_error_json(500, "arquivo da interface ausente")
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
        self.body_pending = True
        self._read_lang()
        if self._reject_if_needed():
            return
        path = unquote(urlparse(self.path).path)
        if not path.startswith("/api/"):
            self._send_error_json(404, "não encontrado")
            return
        if not self._require_token():
            return
        try:
            body = self._read_body()
            self._read_lang(body)
            if path == "/api/check-update":
                from irpf_local.update import INSTALL_COMMAND, check_online

                self._send_json(200, {
                    **check_online(),
                    "comando_atualizacao": INSTALL_COMMAND,
                    "release_url": "https://github.com/arthurffht/irpf-local/releases/latest",
                })
                return
            if path == "/api/simular-2026":
                payload = parse_json_object(body)
                self._send_json(200, simular_payload(payload, lang=self.lang))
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
                self._send_json(200, deducoes_payload(payload, lang=self.lang))
                return
            if path == "/api/deducoes-demo":
                self._send_json(200, demo_deducoes(self.lang))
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
                self._send_json(200, audit_payload(demo=True, lang=self.lang))
                return
            if path == "/api/audit":
                payload = parse_json_object(body) if body else {}
                self._send_json(
                    200,
                    audit_payload(
                        demo=bool(payload.get("demo")),
                        renda_anual=payload.get("renda_anual"),
                        deducoes=payload.get("deducoes"),
                        lang=self.lang,
                    ),
                )
                return
            if path == "/api/dossie-demo":
                html = dossie_html(demo=True, lang=self.lang).encode("utf-8")
                self._send(200, html, "text/html; charset=utf-8")
                return
            if path == "/api/pgd-completo-demo":
                self._handle_pgd_completo_demo(body)
                return
            self._send_error_json(404, "não encontrado")
        except ApiError as exc:
            self._send_error_json(exc.status, str(exc))
        except Exception:
            self._send_error_json(400, "não foi possível processar o pedido")

    def _handle_demo(self) -> None:
        with tempfile.TemporaryDirectory(prefix="irpf-demo-") as tmp:
            path = write_demo_xlsx(Path(tmp) / "demo-carteira.xlsx")
            payload = assess_paths([path], lang=self.lang)
            payload["origem"] = "demo-zero-pii"
            payload["aviso"] = tr(
                "Carteira demonstrativa sintética. Códigos, datas e valores são fictícios.",
                self.lang,
            )
            self._send_json(200, payload)

    def _handle_upload(self, body: bytes) -> None:
        content_type = self.headers.get("Content-Type", "")
        files: list[tuple[str, bytes]]
        if content_type.startswith("multipart/form-data"):
            files = _parse_multipart(content_type, body)
        elif self.headers.get_content_type() in {
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "text/csv",
            "application/csv",
            "application/octet-stream",
        }:
            suffix = "csv" if self.headers.get_content_type() in {"text/csv", "application/csv"} else "xlsx"
            filename = _safe_filename(self.headers.get("X-Filename", f"upload.{suffix}"))
            files = [(filename, body)]
        else:
            raise ApiError("envie multipart/form-data com um arquivo .xlsx ou .csv")
        with tempfile.TemporaryDirectory(prefix="irpf-upload-") as tmp:
            paths = _write_uploads(Path(tmp), files)
            payload = assess_paths(paths, lang=self.lang)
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
            payload = pgd_paths([path], year=year, lang=self.lang)
            payload["origem"] = "demo-zero-pii"
            payload["aviso"] = tr(
                "Carteira demonstrativa sintética. Códigos, datas e valores são fictícios.",
                self.lang,
            )
            self._send_json(200, payload)

    def _handle_pgd_upload(self, body: bytes) -> None:
        content_type = self.headers.get("Content-Type", "")
        year = 2026
        files: list[tuple[str, bytes]]
        if content_type.startswith("multipart/form-data"):
            files = _parse_multipart(content_type, body)
        elif self.headers.get_content_type() in {
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "text/csv",
            "application/csv",
            "application/octet-stream",
        }:
            suffix = "csv" if self.headers.get_content_type() in {"text/csv", "application/csv"} else "xlsx"
            filename = _safe_filename(self.headers.get("X-Filename", f"upload.{suffix}"))
            files = [(filename, body)]
        else:
            raise ApiError("envie multipart/form-data com um arquivo .xlsx ou .csv")
        year_header = self.headers.get("X-IRPF-Year", "")
        if year_header:
            year = int(year_header)
        with tempfile.TemporaryDirectory(prefix="irpf-upload-") as tmp:
            paths = _write_uploads(Path(tmp), files)
            payload = pgd_paths(paths, year=year, lang=self.lang)
            payload["origem"] = "upload"
            self._send_json(200, payload)

    def _handle_cripto_demo(self) -> None:
        with tempfile.TemporaryDirectory(prefix="irpf-cripto-") as tmp:
            path = write_demo_cripto_csv(Path(tmp) / "demo-cripto.csv")
            payload = cripto_payload(path, lang=self.lang)
            payload["origem"] = "demo-zero-pii"
            payload["aviso"] = tr(
                "Carteira cripto demonstrativa sintética. Ativos e valores são fictícios.",
                self.lang,
            )
            self._send_json(200, payload)

    def _handle_exterior_demo(self, body: bytes) -> None:
        year = self._year_from_body(body)
        with tempfile.TemporaryDirectory(prefix="irpf-exterior-") as tmp:
            path = write_demo_exterior_csv(Path(tmp) / "demo-exterior.csv")
            payload = exterior_payload(path, year=year, lang=self.lang)
            payload["origem"] = "demo-zero-pii"
            payload["aviso"] = tr(
                "Carteira exterior demonstrativa sintética. Códigos, PTAX e valores são fictícios.",
                self.lang,
            )
            self._send_json(200, payload)

    def _handle_pgd_completo_demo(self, body: bytes) -> None:
        year = self._year_from_body(body)
        with tempfile.TemporaryDirectory(prefix="irpf-pgd-completo-") as tmp:
            b3 = write_demo_xlsx(Path(tmp) / "demo-carteira.xlsx")
            cripto = write_demo_cripto_csv(Path(tmp) / "demo-cripto.csv")
            exterior = write_demo_exterior_csv(Path(tmp) / "demo-exterior.csv")
            payload = pgd_paths(
                [b3],
                year=year,
                cripto_file=cripto,
                exterior_file=exterior,
                lang=self.lang,
            )
            payload["origem"] = "demo-zero-pii"
            payload["aviso"] = tr(
                "Fichas demonstrativas com B3, criptoativos e exterior sintéticos.",
                self.lang,
            )
            self._send_json(200, payload)

    def _handle_tabular_upload(self, body: bytes, *, kind: str) -> None:
        content_type = self.headers.get_content_type()
        allowed = {".csv", ".json"}
        files: list[tuple[str, bytes]]
        if content_type.startswith("multipart/form-data"):
            files = _parse_multipart(self.headers["Content-Type"], body, allowed=allowed)
        elif content_type in {"text/csv", "application/csv", "application/json", "application/octet-stream"}:
            filename = _safe_filename(
                self.headers.get("X-Filename", "upload.json" if content_type == "application/json" else "upload.csv"),
                allowed=allowed,
            )
            files = [(filename, body)]
        else:
            raise ApiError("envie multipart/form-data com um arquivo .csv ou .json")
        if len(files) != 1:
            raise ApiError("envie apenas um arquivo")
        year_header = self.headers.get("X-IRPF-Year", "")
        year = int(year_header) if year_header else 2026
        with tempfile.TemporaryDirectory(prefix=f"irpf-{kind}-") as tmp:
            name, data = files[0]
            target = Path(tmp) / name
            target.write_bytes(data)
            if kind == "cripto":
                payload = cripto_payload(target, year=year, lang=self.lang)
            else:
                payload = exterior_payload(target, year=year, lang=self.lang)
            payload["origem"] = "upload"
            self._send_json(200, payload)


def _assert_loopback(host: str) -> str:
    normalized = host.strip().lower()
    if normalized in {"127.0.0.1", "localhost"}:
        return "127.0.0.1"
    raise ValueError("o servidor local aceita apenas endereços de loopback (127.0.0.1)")


def _port_free(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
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

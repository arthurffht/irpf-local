"""Loopback-only HTTP server for the Caderno Fiscal local UI."""

from __future__ import annotations

import json
import mimetypes
import re
import secrets
import socket
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from socketserver import TCPServer
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

from irpf_local import __version__
from irpf_local.dossie import DOSSIE_STYLE_HASH
from irpf_local.i18n import DEFAULT_LANG, localize_error, parse_lang
from irpf_local.pages_bridge import ApiRequest, MAX_UPLOAD_BYTES
from irpf_local.web_api import ApiError, rules_payload

WEB_DIR = Path(__file__).resolve().parent / "web"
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
            request = ApiRequest(self.headers, self.lang)
            media, payload = request.post(path, body)
            if media == "text/html":
                self._send(200, payload.encode("utf-8"), "text/html; charset=utf-8")
            else:
                self._send_json(200, payload)
        except ApiError as exc:
            self._send_error_json(exc.status, str(exc))
        except Exception:
            self._send_error_json(400, "não foi possível processar o pedido")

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

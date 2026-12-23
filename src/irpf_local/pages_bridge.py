"""Socket-free request handling shared by the web UI and static site."""

from __future__ import annotations

import json
import os
import tempfile
from email.message import Message
from email.parser import BytesParser
from email.policy import default as email_policy
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

from irpf_local import __version__
from irpf_local.i18n import DEFAULT_LANG, localize_error, parse_lang, tr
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

MAX_UPLOAD_BYTES = 10 * 1024 * 1024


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


class ApiRequest:
    def __init__(self, headers: Message, lang: str):
        self.headers = headers
        self.lang = lang

    def post(self, path: str, body: bytes) -> tuple[str, dict[str, Any] | str]:
        if path == "/api/simular-2026":
            payload = parse_json_object(body)
            return "application/json", simular_payload(payload, lang=self.lang)
        if path == "/api/b3-demo":
            return "application/json", self._handle_demo()
        if path == "/api/b3-upload":
            return "application/json", self._handle_upload(body)
        if path == "/api/pgd-demo":
            return "application/json", self._handle_pgd_demo(body)
        if path == "/api/pgd-upload":
            return "application/json", self._handle_pgd_upload(body)
        if path == "/api/deducoes":
            payload = parse_json_object(body)
            return "application/json", deducoes_payload(payload, lang=self.lang)
        if path == "/api/deducoes-demo":
            return "application/json", demo_deducoes(self.lang)
        if path == "/api/cripto-demo":
            return "application/json", self._handle_cripto_demo()
        if path == "/api/cripto-upload":
            return "application/json", self._handle_tabular_upload(body, kind="cripto")
        if path == "/api/exterior-demo":
            return "application/json", self._handle_exterior_demo(body)
        if path == "/api/exterior-upload":
            return "application/json", self._handle_tabular_upload(body, kind="exterior")
        if path == "/api/audit-demo":
            return "application/json", audit_payload(demo=True, lang=self.lang)
        if path == "/api/audit":
            payload = parse_json_object(body) if body else {}
            return "application/json", audit_payload(
                demo=bool(payload.get("demo")),
                renda_anual=payload.get("renda_anual"),
                deducoes=payload.get("deducoes"),
                lang=self.lang,
            )
        if path == "/api/dossie-demo":
            html = dossie_html(demo=True, lang=self.lang)
            return "text/html", html
        if path == "/api/pgd-completo-demo":
            return "application/json", self._handle_pgd_completo_demo(body)
        raise ApiError("não encontrado", status=404)

    def _handle_demo(self) -> dict[str, Any]:
        with tempfile.TemporaryDirectory(prefix="irpf-demo-") as tmp:
            path = write_demo_xlsx(Path(tmp) / "demo-carteira.xlsx")
            payload = assess_paths([path], lang=self.lang)
            payload["origem"] = "demo-zero-pii"
            payload["aviso"] = tr(
                "Carteira demonstrativa sintética. Códigos, datas e valores são fictícios.",
                self.lang,
            )
            return payload

    def _handle_upload(self, body: bytes) -> dict[str, Any]:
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
            return payload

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

    def _handle_pgd_demo(self, body: bytes) -> dict[str, Any]:
        year = self._year_from_body(body)
        with tempfile.TemporaryDirectory(prefix="irpf-demo-") as tmp:
            path = write_demo_xlsx(Path(tmp) / "demo-carteira.xlsx")
            payload = pgd_paths([path], year=year, lang=self.lang)
            payload["origem"] = "demo-zero-pii"
            payload["aviso"] = tr(
                "Carteira demonstrativa sintética. Códigos, datas e valores são fictícios.",
                self.lang,
            )
            return payload

    def _handle_pgd_upload(self, body: bytes) -> dict[str, Any]:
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
            return payload

    def _handle_cripto_demo(self) -> dict[str, Any]:
        with tempfile.TemporaryDirectory(prefix="irpf-cripto-") as tmp:
            path = write_demo_cripto_csv(Path(tmp) / "demo-cripto.csv")
            payload = cripto_payload(path, lang=self.lang)
            payload["origem"] = "demo-zero-pii"
            payload["aviso"] = tr(
                "Carteira cripto demonstrativa sintética. Ativos e valores são fictícios.",
                self.lang,
            )
            return payload

    def _handle_exterior_demo(self, body: bytes) -> dict[str, Any]:
        year = self._year_from_body(body)
        with tempfile.TemporaryDirectory(prefix="irpf-exterior-") as tmp:
            path = write_demo_exterior_csv(Path(tmp) / "demo-exterior.csv")
            payload = exterior_payload(path, year=year, lang=self.lang)
            payload["origem"] = "demo-zero-pii"
            payload["aviso"] = tr(
                "Carteira exterior demonstrativa sintética. Códigos, PTAX e valores são fictícios.",
                self.lang,
            )
            return payload

    def _handle_pgd_completo_demo(self, body: bytes) -> dict[str, Any]:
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
            return payload

    def _handle_tabular_upload(self, body: bytes, *, kind: str) -> dict[str, Any]:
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
            return payload



def dispatch_api_request(
    method: str, path: str, body: bytes = b"", lang: str = DEFAULT_LANG,
    headers: dict[str, str] | None = None,
) -> tuple[int, str, dict[str, Any] | str]:
    """Return status, media type and payload. No network or persistent storage."""
    url = urlsplit(path)
    lang = parse_lang(parse_qs(url.query).get("lang", [lang])[0]) or DEFAULT_LANG
    path = url.path
    try:
        if method == "GET" and path in ("/api/health", "/api/status"):
            return 200, "application/json", dict(ok=True, versao=__version__, bind="browser", zero_pii=True)
        if method == "GET" and path in ("/api/rules", "/api/regras"):
            return 200, "application/json", rules_payload(lang=lang)
        if method != "POST":
            raise ApiError("não encontrado", status=404)
        if path == "/api/check-update":
            return 200, "application/json", dict(ok=True, modo="pages", versao_local=__version__, atualizado=True)
        if len(body) > MAX_UPLOAD_BYTES:
            raise ApiError("arquivo maior que o limite de 10 MB", status=413)
        message = Message()
        for key, value in (headers or {}).items():
            message[key] = value
        if "Content-Type" not in message:
            message["Content-Type"] = "application/octet-stream" if path.endswith("-upload") else "application/json"
        request = ApiRequest(message, lang)
        return 200, *request.post(path, body)
    except ApiError as exc:
        status, error = exc.status, str(exc)
    except Exception:
        status, error = 400, "não foi possível processar o pedido"
    return status, "application/json", dict(ok=False, erro=localize_error(error, lang))


def browser_request(method, path, body, headers):
    status, media, payload = dispatch_api_request(method, path, bytes(body.to_py()), headers=json.loads(headers))
    return json.dumps([status, media, payload], allow_nan=False)

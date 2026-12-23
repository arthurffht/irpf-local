"""Offline Model Context Protocol server over binary stdio."""

from __future__ import annotations

import json
import re
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any, BinaryIO

from irpf_local import __version__
from irpf_local.audit import run_audit
from irpf_local.cripto import assess_cripto, parse_cripto_records
from irpf_local.darf import report_to_dict, run_b3
from irpf_local.decimal_utils import to_decimal
from irpf_local.exterior import assess_exterior, parse_exterior_records
from irpf_local.ledger import B3Ledger
from irpf_local.normalize import normalize_row
from irpf_local.pgd import build_pgd_report
from irpf_local.rules_loader import RulesError, load_rules
from irpf_local.update import installed_status
from irpf_local.web_api import assess_paths, deducoes_payload, simular_payload

Obj = dict[str, Any]
TEXT = {"type": "string"}
INTEGER = {"type": "integer"}
YEAR = {"year": INTEGER}
IMPORT = "import_b3_xlsx"
RULES = "irpf://rules/2026"
STATUS = "irpf://status"
RESOURCES = {RULES: "2026 tax rules", STATUS: "Local installation and sandbox"}
VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
CPF = re.compile(r"(?<!\d)\d{3}\.?\d{3}\.?\d{3}-?\d{2}(?!\d)")


def fields(names: str) -> Obj:
    return dict.fromkeys(names.split(), TEXT)


def rows(required: str, optional: str = "") -> Obj:
    return {"type": "array", "minItems": 1, "items": {
        "type": "object", "properties": fields(required + " " + optional),
        "required": required.split(), "additionalProperties": False,
    }}


TRADES = {"trades": rows("data ticker lado quantidade preco", "taxas mercado")}
DEDUCTIONS = {
    **fields("renda_tributavel_anual despesas_medicas inss pgbl pensao_alimenticia "
             "livro_caixa irrf_retido carne_leao"),
    "dependentes": INTEGER, "pessoas_educacao": INTEGER,
    "despesas_educacao": {"type": "array", "items": TEXT},
}
TOOLS = {
    "simulate_lei_15270": ("Simulate 2026 income tax", fields(
        "renda_mensal renda_anual dividendos_mensais"), []),
    "compare_completa_vs_simplificada": ("Compare deduction models", DEDUCTIONS,
                                        ["renda_tributavel_anual"]),
    "calculate_darf_6015": ("Calculate monthly DARF from trades (lado C/V)", TRADES, ["trades"]),
    "calculate_crypto_tax": ("Assess Brazilian crypto purchases and sales", {
        **YEAR, "records": rows("data ativo operacao quantidade preco", "taxas"),
    }, ["records"]),
    "calculate_offshore_tax": ("Assess offshore investments", {
        **YEAR, "prejuizo_anterior": TEXT,
        "records": rows("data ticker operacao preco ptax", "quantidade moeda pais taxas imposto_exterior"),
    }, ["records"]),
    "audit_malha_fina": ("Audit income and deductions", {
        **YEAR, "renda_anual": TEXT, "demo": {"type": "boolean"},
        "deducoes": {"type": "object", "properties": DEDUCTIONS,
                     "required": ["renda_tributavel_anual"], "additionalProperties": False},
    }, []),
    "generate_pgd_fichas": ("Generate PGD forms from trades (lado C/V)", {**TRADES, **YEAR}, ["trades"]),
    IMPORT: ("Import a local B3 XLSX with identity metadata removed", {"path": TEXT}, ["path"]),
}


class RpcError(Exception):
    def __init__(self, code: int, message: str) -> None:
        self.code = code
        super().__init__(message)


def validate(value: Any, schema: Obj) -> None:
    kind = schema["type"]
    types = {"object": dict, "array": list, "string": str, "integer": int, "boolean": bool}
    if type(value) is not types[kind]:
        raise ValueError
    if kind == "object":
        props = schema["properties"]
        if value.keys() - props.keys() or not value.keys() >= set(schema["required"]):
            raise ValueError
        for key, item in value.items():
            validate(item, props[key])
    elif kind == "array":
        if len(value) < schema.get("minItems", 0):
            raise ValueError
        for item in value:
            validate(item, schema["items"])


def trade_ledger(trades: list[Obj]) -> B3Ledger:
    ledger = B3Ledger()
    for row in trades:
        ledger.trades.append(normalize_row(
            data=date.fromisoformat(row["data"]), ticker=row["ticker"], lado=row["lado"],
            quantidade=to_decimal(row["quantidade"]), preco=to_decimal(row["preco"]),
            taxas=to_decimal(row.get("taxas", "0")), mercado=row.get("mercado", "VISTA"),
        ))
    ledger.sort()
    return ledger


def redact(value: Any) -> Any:
    if isinstance(value, dict):
        return {redact(k): redact(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [redact(item) for item in value]
    if isinstance(value, str):
        return CPF.sub("[redacted]", value)
    return value


def summary_text(name: str, data: Obj) -> str:
    if name == IMPORT:
        detail = f"DARF 6015 total de R$ {data['kpis']['darf_6015_total']}"
    elif name == "compare_completa_vs_simplificada":
        rec = data["recomendacao"]
        detail = f"Modelo {rec['modelo']} · economia de R$ {rec['economia']}"
    elif name == "audit_malha_fina":
        detail = f"{data['resumo']['total']} achados na auditoria"
    elif name == "calculate_darf_6015":
        detail = f"DARF 6015 · {len(data['meses'])} meses · {data['eventos']} operações"
    elif "totais" in data:
        totals = data["totais"]
        detail = " · ".join(
            f"{key.replace('_', ' ')} R$ {totals[key]}"
            for key in ("imposto_mensal_devido", "imposto_anual_devido", "imposto_devido",
                        "imposto_a_pagar") if key in totals
        )
    else:
        detail = f"PGD · {len(data['bens_e_direitos'])} bens e direitos"
    return (f"{detail}. Estimativa independente. Não substitui orientação contábil "
            "ou jurídica (Decreto-Lei nº 9.295/1946).")


class Server:
    def __init__(self, no_fs: bool, allowed_dirs: list[Path]) -> None:
        self.no_fs = no_fs
        self.roots = [root.resolve() for root in allowed_dirs]
        self.tools = {
            name: {
                "name": name,
                "description": description + ("" if name == IMPORT else ". Use decimal strings and ISO dates."),
                "inputSchema": {"type": "object", "properties": props,
                                "required": required, "additionalProperties": False},
            }
            for name, (description, props, required) in TOOLS.items()
            if name != IMPORT or not no_fs
        }

    def import_xlsx(self, filename: str) -> Obj:
        raw = Path(filename)
        if raw.anchor.startswith(("\\", "//")):
            raise RpcError(-32602, "Local files only")
        if self.roots and ".." in raw.parts:
            raise ValueError
        path = raw.resolve(strict=True)
        if self.roots and not any(path.is_relative_to(root) for root in self.roots):
            raise RpcError(-32602, "File outside allowed directories")
        if path.suffix.lower() != ".xlsx" or not path.is_file():
            raise ValueError
        report = assess_paths([path])
        # Only calculated fields and normalized security identifiers may leave the importer.
        result = {key: report[key] for key in (
            "eventos", "meses", "kpis", "prejuizo_acumulado", "irrf_saldo", "darf_acumulado",
        )}
        result["posicoes"] = {
            ticker: position for ticker, position in report["posicoes"].items()
            if re.fullmatch(r"[A-Z][A-Z0-9]{3}\d{1,2}[A-Z]?", ticker)
        }
        result["privacy_note"] = "Redacted investor, CPF, account, institution and file metadata."
        return redact(result)

    def calculate(self, name: str, args: Obj) -> Obj:
        if name == IMPORT:
            return self.import_xlsx(args["path"])
        if name == "simulate_lei_15270":
            return simular_payload(args)
        if name == "compare_completa_vs_simplificada":
            return deducoes_payload(args)
        if name == "audit_malha_fina":
            return run_audit(**args)
        if name == "calculate_darf_6015":
            return report_to_dict(run_b3([], ledger=trade_ledger(args["trades"])))
        if name == "generate_pgd_fichas":
            return build_pgd_report(ledger=trade_ledger(args["trades"]), year=args.get("year", 2026))
        records = args.pop("records")
        if name == "calculate_crypto_tax":
            return assess_cripto(parse_cripto_records(records), **args)
        return assess_exterior(parse_exterior_records(records), **args)

    def resource(self, uri: str) -> Obj:
        if uri == RULES:
            rules = load_rules(Path(__file__).with_name("rules"))
            rules.pop("_rules_dir")
            return rules
        if uri == STATUS:
            return {
                "version": __version__, "rules_ok": installed_status()["regras"]["ok"],
                "offline_first": True,
                "filesystem": "disabled" if self.no_fs else "restricted" if self.roots else "enabled",
            }
        raise RpcError(-32002, "Resource not found")

    def dispatch(self, method: str, params: Obj) -> Obj:
        if method == "initialize":
            version = params.get("protocolVersion", VERSIONS[0])
            if not isinstance(version, str):
                raise ValueError
            return {
                "protocolVersion": version if version in VERSIONS else VERSIONS[0],
                "capabilities": {"tools": {}, "resources": {}},
                "serverInfo": {"name": "irpf-local", "version": __version__},
            }
        if method in ("ping", "notifications/initialized"):
            return {}
        if method == "resources/list":
            return {"resources": [{"uri": uri, "name": title, "mimeType": "application/json"}
                                  for uri, title in RESOURCES.items()]}
        if method == "resources/read":
            uri = params["uri"]
            if not isinstance(uri, str):
                raise ValueError
            return {"contents": [{"uri": uri, "mimeType": "application/json",
                                  "text": json.dumps(self.resource(uri), ensure_ascii=False)}]}
        if method == "tools/list":
            return {"tools": list(self.tools.values())}
        if method == "tools/call":
            name = params["name"]
            if self.no_fs and name == IMPORT:
                raise RpcError(-32602, "File imports disabled by --no-fs")
            if name not in self.tools:
                raise RpcError(-32602, "Unknown tool")
            args = params.get("arguments", {})
            tool = self.tools[name]
            validate(args, tool["inputSchema"])
            data = self.calculate(name, args.copy())
            summary = summary_text(name, data)
            return {"structuredContent": data, "content": [
                {"type": "text", "text": summary},
                {"type": "text", "text": json.dumps(data, ensure_ascii=False)},
            ]}
        raise RpcError(-32601, "Method not found")

    def reply(self, raw: bytes) -> Obj | None:
        response: Obj = {"jsonrpc": "2.0", "id": None}
        try:
            request = json.loads(raw.decode("utf-8"), parse_float=Decimal)
        except (ValueError, RecursionError):
            return {**response, "error": {"code": -32700, "message": "Parse error"}}
        if (not isinstance(request, dict) or request.get("jsonrpc") != "2.0"
                or not isinstance(request.get("method"), str)
                or type(request.get("id")) not in (int, str, type(None))):
            return {**response, "error": {"code": -32600, "message": "Invalid request"}}
        if "id" not in request:
            return None
        response["id"] = request["id"]
        try:
            params = request.get("params", {})
            if not isinstance(params, dict):
                raise ValueError
            response["result"] = self.dispatch(request["method"], params)
        except RpcError as exc:
            response["error"] = {"code": exc.code, "message": str(exc)}
        except RulesError:
            response["error"] = {"code": -32603, "message": "Rules validation failed"}
        except (ValueError, TypeError, KeyError, OSError, ArithmeticError, RuntimeError):
            # Parsers may include personal data or absolute paths in exceptions.
            response["error"] = {"code": -32602, "message": "Invalid parameters or unreadable data"}
        except Exception:
            response["error"] = {"code": -32603, "message": "Internal error"}
        return response


def serve(source: BinaryIO, sink: BinaryIO, no_fs: bool, allowed_dirs: list[Path]) -> None:
    server = Server(no_fs, allowed_dirs)
    while line := source.readline():
        if not line.strip():
            continue
        framed = line.lower().startswith(b"content-length:")
        if framed:
            length = line.partition(b":")[2].strip()
            if not length.isdigit() or len(length) > 8:
                return
            while header := source.readline():
                if not header.strip():
                    break
            line = source.read(int(length))
        response = server.reply(line)
        if response is None:
            continue
        body = json.dumps(response, separators=(",", ":")).encode("utf-8")
        if framed:
            sink.write(f"Content-Length: {len(body)}\r\n\r\n".encode("ascii") + body)
        else:
            sink.write(body + b"\n")
        sink.flush()

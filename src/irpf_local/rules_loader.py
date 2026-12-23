"""Load and validate bundled tax-rule JSON using only the standard library."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from irpf_local.decimal_utils import to_decimal

REQUIRED_RULE_KEYS = (
    "ano_calendario",
    "versao",
    "moeda",
    "darf",
    "aliquotas",
    "irrf",
    "isencao_acoes_vista",
    "prejuizo_buckets",
    "jcp",
    "pgd",
    "lei_15270",
    "tabela_progressiva_mensal",
    "tabela_progressiva_anual",
    "desconto_simplificado",
    "deducoes_legais",
    "ganho_capital",
    "lei_14754",
)

REQUIRED_ASSET_KEYS = ("versao", "classes", "ativos")


class RulesError(ValueError):
    """Raised when tax-rule files are missing or invalid."""


def _reject_json_float(value: str) -> Any:
    raise RulesError(
        f"JSON floating-point number {value!r} is not allowed; store decimals as strings"
    )


def _walk_reject_floats(node: Any, path: str) -> None:
    if isinstance(node, float):
        raise RulesError(f"float value at {path} is not allowed")
    if isinstance(node, dict):
        for key, value in node.items():
            _walk_reject_floats(value, f"{path}.{key}")
    elif isinstance(node, list):
        for index, value in enumerate(node):
            _walk_reject_floats(value, f"{path}[{index}]")


def find_rules_dir(explicit: Path | None = None) -> Path:
    candidates: list[Path] = []
    if explicit is not None:
        candidates.append(explicit)
    here = Path(__file__).resolve()
    # Installed wheels ship the JSON next to this module.
    candidates.append(here.parent / "rules")
    # Source checkouts historically kept rules/ at the repository root.
    candidates.extend(
        [
            Path.cwd() / "rules",
            Path.cwd() / "src" / "irpf_local" / "rules",
            here.parents[2] / "rules" if len(here.parents) >= 3 else here.parent,
        ]
    )
    for parent in [Path.cwd(), *Path.cwd().parents]:
        candidates.append(parent / "rules")
        candidates.append(parent / "src" / "irpf_local" / "rules")
    for parent in here.parents:
        candidates.append(parent / "rules")

    seen: set[Path] = set()
    for candidate in candidates:
        resolved = candidate.resolve()
        if resolved in seen:
            continue
        seen.add(resolved)
        if (resolved / "2026.json").is_file() and (resolved / "ativos_b3.json").is_file():
            return resolved
    raise RulesError("could not locate rules/2026.json and rules/ativos_b3.json")


def load_json(path: Path) -> Any:
    text = path.read_text(encoding="utf-8")
    data = json.loads(text, parse_float=_reject_json_float)
    _walk_reject_floats(data, path.name)
    return data


def _require_keys(data: dict[str, Any], keys: tuple[str, ...], label: str) -> None:
    missing = [key for key in keys if key not in data]
    if missing:
        raise RulesError(f"{label} is missing keys: {', '.join(missing)}")


def _require_legal_basis(node: dict[str, Any], label: str) -> None:
    basis = node.get("legal_basis")
    if not isinstance(basis, list) or not basis:
        raise RulesError(f"{label} must include a non-empty legal_basis list")
    if not all(isinstance(item, str) and item.strip() for item in basis):
        raise RulesError(f"{label} legal_basis entries must be non-empty strings")


def validate_rules(rules: dict[str, Any]) -> None:
    _require_keys(rules, REQUIRED_RULE_KEYS, "2026.json")
    if rules["ano_calendario"] != 2026:
        raise RulesError("rules file must describe calendar year 2026")
    if rules["darf"].get("codigo") != "6015":
        raise RulesError("DARF code must be 6015")
    if to_decimal(rules["darf"]["valor_minimo"], name="darf.valor_minimo") != to_decimal(
        "10.00"
    ):
        raise RulesError("DARF minimum must be 10.00")
    _require_legal_basis(rules["darf"], "darf")
    _require_legal_basis(rules["aliquotas"], "aliquotas")
    _require_legal_basis(rules["irrf"], "irrf")
    _require_legal_basis(rules["isencao_acoes_vista"], "isencao_acoes_vista")
    if to_decimal(
        rules["isencao_acoes_vista"]["limite_vendas_mensal"],
        name="isencao_acoes_vista.limite_vendas_mensal",
    ) != to_decimal("20000.00"):
        raise RulesError("stock exemption cliff must be 20000.00")
    for bucket in ("operacoes_comuns", "day_trade", "fii_fiagro"):
        if bucket not in rules["prejuizo_buckets"]:
            raise RulesError(f"missing loss bucket {bucket}")
        _require_legal_basis(rules["prejuizo_buckets"][bucket], f"prejuizo_buckets.{bucket}")
    lei = rules["lei_15270"]
    for article in ("art_3a", "art_6a", "art_11a", "art_16a"):
        if article not in lei:
            raise RulesError(f"lei_15270 is missing {article}")
        _require_legal_basis(lei[article], f"lei_15270.{article}")
    if to_decimal(rules["irrf"]["swing_aliquota"]) != to_decimal("0.00005"):
        raise RulesError("swing IRRF must be 0.00005")
    if to_decimal(rules["irrf"]["day_trade_aliquota"]) != to_decimal("0.01"):
        raise RulesError("day-trade IRRF must be 0.01")
    _require_legal_basis(rules["jcp"], "jcp")
    if to_decimal(rules["jcp"]["irrf_aliquota"], name="jcp.irrf_aliquota") != to_decimal("0.15"):
        raise RulesError("JCP IRRF must be 0.15")
    _require_legal_basis(rules["pgd"], "pgd")
    bens = rules["pgd"].get("bens")
    if not isinstance(bens, dict):
        raise RulesError("pgd.bens must be an object")
    for classe in (
        "acao",
        "unit",
        "fii",
        "etf",
        "fiagro",
        "cripto_btc",
        "cripto_altcoin",
        "cripto_stablecoin",
        "cripto_outros",
        "exterior",
    ):
        mapping = bens.get(classe)
        if not isinstance(mapping, dict) or not mapping.get("grupo") or not mapping.get("codigo"):
            raise RulesError(f"pgd.bens.{classe} must include grupo and codigo")
    _require_legal_basis(rules["desconto_simplificado"], "desconto_simplificado")
    _require_legal_basis(rules["deducoes_legais"], "deducoes_legais")
    _require_legal_basis(rules["ganho_capital"], "ganho_capital")
    _require_legal_basis(rules["lei_14754"], "lei_14754")
    if to_decimal(rules["deducoes_legais"]["dependente_anual"]) != to_decimal("2275.08"):
        raise RulesError("dependent deduction must be 2275.08")
    if to_decimal(rules["deducoes_legais"]["educacao_anual_por_pessoa"]) != to_decimal("3561.50"):
        raise RulesError("education cap must be 3561.50")
    if to_decimal(rules["deducoes_legais"]["pgbl_limite_renda"]) != to_decimal("0.12"):
        raise RulesError("PGBL cap must be 0.12")
    if to_decimal(rules["ganho_capital"]["isencao_cripto_mensal"]) != to_decimal("35000.00"):
        raise RulesError("crypto monthly exemption must be 35000.00")
    if to_decimal(rules["lei_14754"]["aliquota"]) != to_decimal("0.15"):
        raise RulesError("foreign investment rate must be 0.15")
    if to_decimal(rules["desconto_simplificado"]["anual"]) != to_decimal("17640.00"):
        raise RulesError("annual simplified discount cap must be 17640.00")


def validate_assets(assets: dict[str, Any]) -> None:
    _require_keys(assets, REQUIRED_ASSET_KEYS, "ativos_b3.json")
    if not isinstance(assets["ativos"], dict) or not assets["ativos"]:
        raise RulesError("ativos_b3.json must contain a non-empty ativos map")
    classes = assets["classes"]
    for ticker, classe in assets["ativos"].items():
        if classe not in classes:
            raise RulesError(f"ticker {ticker} has unknown class {classe}")


def load_rules(rules_dir: Path | None = None) -> dict[str, Any]:
    directory = find_rules_dir(rules_dir)
    rules = load_json(directory / "2026.json")
    if not isinstance(rules, dict):
        raise RulesError("2026.json must contain an object")
    validate_rules(rules)
    schema_path = directory / "schema.json"
    if schema_path.is_file():
        schema = load_json(schema_path)
        if not isinstance(schema, dict) or "required" not in schema:
            raise RulesError("schema.json must be a JSON Schema object")
    rules["_rules_dir"] = str(directory)
    return rules


def load_assets(rules_dir: Path | None = None) -> dict[str, Any]:
    directory = find_rules_dir(rules_dir)
    assets = load_json(directory / "ativos_b3.json")
    if not isinstance(assets, dict):
        raise RulesError("ativos_b3.json must contain an object")
    validate_assets(assets)
    return assets


def check_rules(rules_dir: Path | None = None) -> dict[str, Any]:
    rules = load_rules(rules_dir)
    assets = load_assets(rules_dir)
    return {
        "ok": True,
        "ano_calendario": rules["ano_calendario"],
        "versao": rules["versao"],
        "darf": rules["darf"]["codigo"],
        "ativos": len(assets["ativos"]),
        "rules_dir": rules["_rules_dir"],
    }

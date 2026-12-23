"""JSON adapters that reuse the Decimal tax engine for the local web UI."""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path
from typing import Any

from irpf_local.audit import run_audit
from irpf_local.cripto import assess_cripto_path
from irpf_local.darf import report_to_dict, run_b3
from irpf_local.decimal_utils import ZERO, decimal_to_str, parse_decimal_text, quantize_money, to_decimal
from irpf_local.deducoes import comparar_modelos, demo_deducoes
from irpf_local.dossie import render_dossie_html
from irpf_local.exterior import assess_exterior_path
from irpf_local.i18n import DEFAULT_LANG, translate_static
from irpf_local.lei_15270 import simular_2026
from irpf_local.pgd import build_pgd_report
from irpf_local.proventos import assess_proventos
from irpf_local.rules_loader import RulesError, check_rules, load_rules


class ApiError(ValueError):
    """Raised when a web API request is malformed."""

    def __init__(self, message: str, *, status: int = 400) -> None:
        super().__init__(message)
        self.status = status


def _reject_json_float(value: str) -> Any:
    raise ApiError(
        f"JSON floating-point number {value!r} is not allowed; send decimals as strings"
    )


def parse_json_object(raw: bytes) -> dict[str, Any]:
    if not raw:
        raise ApiError("corpo JSON vazio")
    try:
        payload = json.loads(raw.decode("utf-8"), parse_float=_reject_json_float, parse_constant=_reject_json_float)
    except UnicodeDecodeError as exc:
        raise ApiError("JSON deve estar em UTF-8") from exc
    except json.JSONDecodeError as exc:
        raise ApiError(f"JSON inválido: {exc.msg}") from exc
    if not isinstance(payload, dict):
        raise ApiError("JSON deve ser um objeto")
    return payload


def _optional_money(payload: dict[str, Any], key: str) -> Decimal | None:
    if key not in payload or payload[key] in (None, ""):
        return None
    value = payload[key]
    if isinstance(value, bool) or isinstance(value, float):
        raise ApiError(f"{key} deve ser texto decimal, nunca float")
    if isinstance(value, int):
        return to_decimal(value, name=key)
    if isinstance(value, str):
        try:
            return parse_decimal_text(value, name=key)
        except ValueError as exc:
            raise ApiError(str(exc)) from exc
    raise ApiError(f"{key} deve ser texto decimal")


def _item_map(result: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {item["codigo"]: item for item in result["itens"]}


def _effective_rate(tax: Decimal, base: Decimal) -> str:
    if base <= 0:
        return "0"
    rate = tax / base
    return decimal_to_str(rate.quantize(Decimal("0.0001")))


def _comparison_block(
    *,
    previous: Decimal,
    current: Decimal,
    base: Decimal,
) -> dict[str, str]:
    savings = previous - current
    if savings < 0:
        savings = ZERO
    return {
        "regra_anterior": decimal_to_str(quantize_money(previous)),
        "lei_15270": decimal_to_str(quantize_money(current)),
        "economia": decimal_to_str(quantize_money(savings)),
        "aliquota_efetiva": _effective_rate(current, base),
    }


def simular_payload(payload: dict[str, Any], *, lang: str = DEFAULT_LANG) -> dict[str, Any]:
    renda_mensal = _optional_money(payload, "renda_mensal")
    renda_anual = _optional_money(payload, "renda_anual")
    dividendos = _optional_money(payload, "dividendos_mensais")
    if renda_mensal is None and renda_anual is None and dividendos is None:
        raise ApiError("informe renda_mensal, renda_anual e/ou dividendos_mensais")
    try:
        result = simular_2026(
            renda_mensal=renda_mensal,
            renda_anual=renda_anual,
            dividendos_mensais=dividendos if dividendos is not None else ZERO,
        )
    except (ValueError, TypeError) as exc:
        raise ApiError(str(exc)) from exc

    items = _item_map(result)
    comparacao: dict[str, Any] = {}
    if "imposto_tabela_mensal" in items and renda_mensal is not None:
        comparacao["mensal"] = _comparison_block(
            previous=to_decimal(items["imposto_tabela_mensal"]["valor"]),
            current=to_decimal(result["totais"]["imposto_mensal_devido"]),
            base=renda_mensal,
        )
    if "imposto_tabela_anual" in items:
        anual_base = to_decimal(items["renda_anual"]["valor"])
        comparacao["anual"] = _comparison_block(
            previous=to_decimal(items["imposto_tabela_anual"]["valor"]),
            current=to_decimal(result["totais"]["imposto_anual_devido"]),
            base=anual_base,
        )
    result["comparacao"] = comparacao
    result["citacoes"] = {
        "art_3a": items.get("reducao_art_3a", {}).get("legal_basis", []),
        "art_6a": items.get("irrf_dividendos_art_6a", {}).get("legal_basis", []),
        "art_11a": items.get("reducao_art_11a", {}).get("legal_basis", []),
        "art_16a": items.get("aliquota_minima_art_16a", {}).get("legal_basis", []),
    }
    lei = load_rules()["lei_15270"]
    result["faixas"] = {
        "mensal": {
            "isencao_efetiva_ate": lei["art_3a"]["isencao_efetiva_ate"],
            "reducao_ate": lei["art_3a"]["faixa_linear_ate"],
        },
    }
    return translate_static(result, lang)


STATUS_LABELS = {
    "isento": "Isento ≤ R$ 20k",
    "darf": "DARF a pagar",
    "acumulado": "Acumulado < R$ 10",
}


def _month_status(month: dict[str, Any]) -> list[str]:
    codes: list[str] = []
    if month.get("isencao_acoes"):
        codes.append("isento")
    if to_decimal(month["darf_a_pagar"]) > 0:
        codes.append("darf")
    elif to_decimal(month["darf_acumulado_proximo"]) > 0:
        codes.append("acumulado")
    return codes


def assess_paths(paths: list[Path], *, lang: str = DEFAULT_LANG) -> dict[str, Any]:
    if not paths:
        raise ApiError("nenhum arquivo enviado")
    try:
        report = run_b3(paths)
    except (RulesError, ValueError, OSError) as exc:
        raise ApiError(str(exc)) from exc
    payload = report_to_dict(report)
    if report.ledger is not None:
        payload["proventos_resumo"] = assess_proventos(report.ledger.proventos)
    else:
        payload["proventos_resumo"] = {"totais": {}, "alertas_art_6a": []}
    darf_total = ZERO
    irrf_total = ZERO
    meses_isentos = 0
    meses = []
    for month in payload["meses"]:
        darf_total += to_decimal(month["darf_a_pagar"])
        irrf_total += to_decimal(month["irrf_utilizado"])
        if month["isencao_acoes"]:
            meses_isentos += 1
        enriched = dict(month)
        enriched["status_codigos"] = _month_status(month)
        enriched["status"] = [STATUS_LABELS[code] for code in enriched["status_codigos"]]
        meses.append(enriched)
    payload["meses"] = meses
    payload["kpis"] = {
        "darf_6015_total": decimal_to_str(quantize_money(darf_total)),
        "meses_isentos": meses_isentos,
        "prejuizo_acumulado": payload["prejuizo_acumulado"],
        "irrf_dedo_duro": decimal_to_str(quantize_money(irrf_total)),
        "irrf_saldo": payload["irrf_saldo"],
        "darf_acumulado": payload["darf_acumulado"],
    }
    payload["limite_isencao"] = load_rules()["isencao_acoes_vista"]["limite_vendas_mensal"]
    payload["origem"] = "sintetico" if any(path.name.startswith("demo-") for path in paths) else "upload"
    payload["disclaimer"] = (
        "Estimativa independente. Não substitui profissional habilitado "
        "nos termos do Decreto-Lei nº 9.295/1946."
    )
    return translate_static(payload, lang)


def pgd_paths(
    paths: list[Path],
    *,
    year: int = 2026,
    cripto_file: Path | None = None,
    exterior_file: Path | None = None,
    lang: str = DEFAULT_LANG,
) -> dict[str, Any]:
    if not paths and cripto_file is None and exterior_file is None:
        raise ApiError("nenhum arquivo enviado")
    try:
        payload = build_pgd_report(
            paths,
            year=year,
            cripto_file=cripto_file,
            exterior_file=exterior_file,
            lang=lang,
        )
    except (RulesError, ValueError, OSError) as exc:
        raise ApiError(str(exc)) from exc
    names = list(paths)
    if cripto_file is not None:
        names.append(cripto_file)
    if exterior_file is not None:
        names.append(exterior_file)
    payload["origem"] = "sintetico" if any(path.name.startswith("demo-") for path in names) else "upload"
    return payload


def deducoes_payload(payload: dict[str, Any], *, lang: str = DEFAULT_LANG) -> dict[str, Any]:
    renda = payload.get("renda_tributavel_anual", payload.get("renda_anual"))
    if renda in (None, ""):
        raise ApiError("informe renda_tributavel_anual")
    try:
        result = comparar_modelos(
            renda_tributavel_anual=_optional_money({"renda": renda}, "renda"),
            dependentes=payload.get("dependentes", 0),
            despesas_medicas=_optional_money(payload, "despesas_medicas") or ZERO,
            despesas_educacao=payload.get("despesas_educacao"),
            pessoas_educacao=payload.get("pessoas_educacao", 1),
            inss=_optional_money(payload, "inss") or ZERO,
            pgbl=_optional_money(payload, "pgbl") or ZERO,
            pensao_alimenticia=_optional_money(payload, "pensao_alimenticia") or ZERO,
            livro_caixa=_optional_money(payload, "livro_caixa") or ZERO,
            irrf_retido=_optional_money(payload, "irrf_retido") or ZERO,
            carne_leao=_optional_money(payload, "carne_leao") or ZERO,
            lang=lang,
        )
    except (ValueError, TypeError) as exc:
        raise ApiError(str(exc)) from exc
    return result


def cripto_payload(
    path: Path,
    *,
    year: int = 2026,
    lang: str = DEFAULT_LANG,
) -> dict[str, Any]:
    try:
        payload = assess_cripto_path(path, year=year, lang=lang)
        payload["limite_isencao"] = load_rules()["ganho_capital"]["isencao_cripto_mensal"]
    except (RulesError, ValueError, OSError) as exc:
        raise ApiError(str(exc)) from exc
    return payload


def exterior_payload(
    path: Path,
    *,
    year: int = 2026,
    prejuizo_anterior: Any = 0,
    lang: str = DEFAULT_LANG,
) -> dict[str, Any]:
    try:
        return assess_exterior_path(
            path,
            year=year,
            prejuizo_anterior=prejuizo_anterior,
            lang=lang,
        )
    except (RulesError, ValueError, OSError) as exc:
        raise ApiError(str(exc)) from exc


def audit_payload(**kwargs: Any) -> dict[str, Any]:
    try:
        return run_audit(**kwargs)
    except (RulesError, ValueError, OSError) as exc:
        raise ApiError(str(exc)) from exc


def dossie_html(**kwargs: Any) -> str:
    return render_dossie_html(audit_payload(**kwargs))


def rules_payload(*, lang: str = DEFAULT_LANG) -> dict[str, Any]:
    try:
        integrity = check_rules()
        rules = load_rules()
    except RulesError as exc:
        raise ApiError(str(exc), status=500) from exc
    lei = rules["lei_15270"]
    citations = []
    for key, title in (
        ("art_3a", "art. 3º-A"),
        ("art_6a", "art. 6º-A"),
        ("art_11a", "art. 11-A"),
        ("art_16a", "art. 16-A"),
    ):
        citations.append(
            {
                "id": key,
                "titulo": title,
                "legal_basis": list(lei[key]["legal_basis"]),
            }
        )
    extra = [
        {"id": "darf", "titulo": "DARF 6015", "legal_basis": list(rules["darf"]["legal_basis"])},
        {
            "id": "isencao",
            "titulo": "Isenção mensal de ações",
            "legal_basis": list(rules["isencao_acoes_vista"]["legal_basis"]),
        },
        {"id": "aliquotas", "titulo": "Alíquotas", "legal_basis": list(rules["aliquotas"]["legal_basis"])},
        {"id": "irrf", "titulo": "IRRF", "legal_basis": list(rules["irrf"]["legal_basis"])},
        {
            "id": "deducoes",
            "titulo": "Deduções legais",
            "legal_basis": list(rules["deducoes_legais"]["legal_basis"]),
        },
        {
            "id": "cripto",
            "titulo": "Criptoativos",
            "legal_basis": list(rules["ganho_capital"]["legal_basis"]),
        },
        {
            "id": "exterior",
            "titulo": "Lei nº 14.754/2023",
            "legal_basis": list(rules["lei_14754"]["legal_basis"]),
        },
    ]
    payload = {
        "ok": True,
        "integridade": {
            "ano_calendario": integrity["ano_calendario"],
            "versao": integrity["versao"],
            "darf": integrity["darf"],
            "ativos": integrity["ativos"],
        },
        "lei": lei["lei"],
        "vigencia": lei["vigencia"],
        "citacoes": citations + extra,
        "atualizacao": {
            "comando": "irpf-local update",
            "instrucao": (
                "As regras de 2026 viajam dentro do pacote instalado. "
                "Para conferir a versão e as instruções de atualização, execute irpf-local update. "
                "A consulta pela rede só ocorre com irpf-local update --check-online ou ao clicar em Verificar atualizações."
            ),
        },
    }
    return translate_static(payload, lang)

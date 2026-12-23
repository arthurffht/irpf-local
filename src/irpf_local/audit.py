"""Malha fina detector for the local IRPF workbook."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

from irpf_local.darf import report_to_dict, run_b3
from irpf_local.decimal_utils import ZERO, decimal_to_str, quantize_money, to_decimal
from irpf_local.deducoes import DEMO_DEDUCOES, comparar_modelos
from irpf_local.demo_portfolio import write_demo_xlsx
from irpf_local.demo_v040 import write_demo_cripto_csv, write_demo_exterior_csv
from irpf_local.i18n import (
    DEFAULT_LANG,
    format_brl,
    format_percent,
    localize_error,
    msg,
    tr,
    translate_static,
)
from irpf_local.lei_15270 import aliquota_minima
from irpf_local.pgd import build_pgd_report
from irpf_local.proventos import assess_proventos
from irpf_local.rules_loader import load_rules
from irpf_local.cripto import assess_cripto_path
from irpf_local.exterior import assess_exterior_path

DISCLAIMER = (
    "Lista independente de risco de malha fina. "
    "Não substitui profissional habilitado nos termos do Decreto-Lei nº 9.295/1946."
)


def _finding(
    codigo: str,
    severidade: str,
    legal_basis: list[str],
    lang: str,
    **params: Any,
) -> dict[str, Any]:
    return {
        "codigo": codigo,
        "severidade": severidade,
        "titulo": msg(f"audit.{codigo}.titulo", lang, **params),
        "detalhe": msg(f"audit.{codigo}.detalhe", lang, **params),
        "legal_basis": legal_basis,
        "remediacao": msg(f"audit.{codigo}.remediacao", lang, **params),
    }


def _medicas_altas(renda: Decimal, medicas: Decimal) -> bool:
    if renda <= 0:
        return medicas > ZERO
    return medicas > quantize_money(renda * Decimal("0.30")) and medicas >= Decimal("20000.00")


def run_audit(
    *,
    year: int = 2026,
    b3_files: list[Path] | None = None,
    cripto_file: Path | None = None,
    exterior_file: Path | None = None,
    deducoes: dict[str, Any] | None = None,
    renda_anual: Any = None,
    darf_pagos: dict[str, Any] | None = None,
    prejuizo_exterior_anterior: Any = 0,
    demo: bool = False,
    rules: dict[str, Any] | None = None,
    lang: str = DEFAULT_LANG,
) -> dict[str, Any]:
    rules = rules or load_rules()

    def brl(value: Any) -> str:
        return format_brl(value, lang)

    findings: list[dict[str, Any]] = []
    b3_payload = None
    darf_report = None
    pgd_payload = None
    cripto_payload = None
    exterior_payload = None
    deducoes_payload = None

    if demo:
        import tempfile

        tmp = tempfile.TemporaryDirectory(prefix="irpf-audit-demo-")
        b3_files = [write_demo_xlsx(Path(tmp.name) / "demo-carteira.xlsx")]
        cripto_file = write_demo_cripto_csv(Path(tmp.name) / "demo-cripto.csv")
        exterior_file = write_demo_exterior_csv(Path(tmp.name) / "demo-exterior.csv")

        demo_inputs = dict(DEMO_DEDUCOES)
        demo_inputs["despesas_medicas"] = "42000.00"
        deducoes_payload = comparar_modelos(**demo_inputs, lang=lang)
        if renda_anual is None:
            renda_anual = "650000.00"
        demo_keep = tmp
    else:
        demo_keep = None

    try:
        if b3_files:
            try:
                darf_report = run_b3(list(b3_files), until=date(year, 12, 31))
                b3_payload = report_to_dict(darf_report)
            except ValueError as exc:
                if not str(exc).startswith(("insufficient position in ", "desdobramento de ", "grupamento de ")):
                    raise
                findings.append(
                    _finding(
                        "posicao_negativa",
                        "alta",
                        [
                            "IN RFB nº 1.585/2015, art. 58: o custo de aquisição é a média ponderada; venda sem posição costuma indicar falta de posição inicial ou evento corporativo."
                        ],
                        lang,
                        erro=localize_error(str(exc), lang),
                    )
                )
            if darf_report is not None:
                pagos = {str(key): to_decimal(value, name=f"darf_pagos.{key}") for key, value in (darf_pagos or {}).items()}
                minimo = to_decimal(rules["darf"]["valor_minimo"])
                for month in darf_report.meses:
                    if not month.ano_mes.startswith(f"{year:04d}-"):
                        continue
                    devido = month.darf_a_pagar
                    pago = pagos.get(month.ano_mes, ZERO)
                    if devido > 0 and pago < devido:
                        findings.append(
                            _finding(
                                "darf_6015_nao_pago",
                                "alta",
                                list(rules["darf"]["legal_basis"]),
                                lang,
                                mes=month.ano_mes,
                                devido=brl(devido),
                                pago=brl(pago),
                            )
                        )
                    if month.darf_acumulado_anterior > 0 and devido >= minimo:
                        findings.append(
                            _finding(
                                "darf_acumulado_cruzou_10",
                                "media",
                                list(rules["darf"]["legal_basis"]),
                                lang,
                                mes=month.ano_mes,
                                anterior=brl(month.darf_acumulado_anterior),
                                devido=brl(devido),
                            )
                        )
                    if (
                        month.vendas_acoes_swing > to_decimal(rules["isencao_acoes_vista"]["limite_vendas_mensal"])
                        and month.ganho_acoes_tributavel > 0
                    ):
                        findings.append(
                            _finding(
                                "swing_acima_20k",
                                "alta",
                                list(rules["isencao_acoes_vista"]["legal_basis"]),
                                lang,
                                mes=month.ano_mes,
                                vendas=brl(month.vendas_acoes_swing),
                                ganho=brl(month.ganho_acoes_tributavel),
                            )
                        )
                if darf_report.ledger is not None:
                    proventos = assess_proventos(darf_report.ledger.proventos, year=year, rules=rules)
                    for alerta in proventos.get("alertas_art_6a") or []:
                        findings.append(
                            _finding(
                                "dividendos_art_6a",
                                "alta",
                                list(rules["lei_15270"]["art_6a"]["legal_basis"]),
                                lang,
                                mes=alerta["ano_mes"],
                                pagador=alerta["pagador"],
                                total=brl(alerta["dividendos"]),
                                irrf=brl(alerta["irrf_art_6a"]),
                            )
                        )

        if cripto_file is not None:
            try:
                cripto_payload = assess_cripto_path(cripto_file, year=year, lang=lang)
            except ValueError as exc:
                if not str(exc).startswith("posição insuficiente em "):
                    raise
                findings.append(
                    _finding(
                        "cripto_posicao_negativa",
                        "alta",
                        list(rules["ganho_capital"]["legal_basis"]),
                        lang,
                        erro=localize_error(str(exc), lang),
                    )
                )
            if cripto_payload is not None:
                limite = to_decimal(rules["ganho_capital"]["isencao_cripto_mensal"])
                for month in cripto_payload["meses"]:
                    if to_decimal(month["vendas"]) > limite:
                        findings.append(
                            _finding(
                                "cripto_acima_35k",
                                "alta",
                                list(rules["ganho_capital"]["legal_basis"]),
                                lang,
                                mes=month["ano_mes"],
                                vendas=brl(month["vendas"]),
                                imposto=brl(month["imposto"]),
                                darf=month["darf"],
                            )
                        )

        if exterior_file is not None:
            try:
                exterior_payload = assess_exterior_path(
                    exterior_file,
                    year=year,
                    prejuizo_anterior=prejuizo_exterior_anterior,
                    lang=lang,
                )
            except ValueError as exc:
                if not str(exc).startswith("posição insuficiente em "):
                    raise
                findings.append(
                    _finding(
                        "exterior_posicao_negativa",
                        "alta",
                        list(rules["lei_14754"]["legal_basis"]),
                        lang,
                        erro=localize_error(str(exc), lang),
                    )
                )
        if exterior_payload is not None:
            imposto = to_decimal(exterior_payload["totais"]["imposto_a_pagar"])
            base = to_decimal(exterior_payload["totais"]["base_calculo"])
            if base > 0:
                findings.append(
                    _finding(
                        "exterior_ajuste_15",
                        "media",
                        list(rules["lei_14754"]["legal_basis"]),
                        lang,
                        base=brl(base),
                        imposto=brl(imposto),
                    )
                )
            elif imposto == 0 and to_decimal(exterior_payload["totais"]["dividendos"]) > 0:
                findings.append(
                    _finding(
                        "exterior_dividendos",
                        "info",
                        list(rules["lei_14754"]["legal_basis"]),
                        lang,
                    )
                )

        # Assess each portfolio before building the combined forms. A missing
        # position in one input must not suppress the other findings.
        if darf_report is not None or cripto_payload is not None or exterior_payload is not None:
            pgd_payload = build_pgd_report(
                year=year,
                darf_report=darf_report,
                cripto_file=cripto_file if cripto_payload is not None else None,
                exterior_file=exterior_file if exterior_payload is not None else None,
                prejuizo_exterior_anterior=prejuizo_exterior_anterior,
                lang=lang,
            )

        if deducoes is not None and deducoes_payload is None:
            renda = deducoes.get("renda_tributavel_anual")
            if renda in (None, ""):
                renda = renda_anual
            if renda is None:
                raise ValueError("informe renda_tributavel_anual para auditar deduções")
            kwargs = dict(deducoes)
            kwargs["renda_tributavel_anual"] = renda
            deducoes_payload = comparar_modelos(lang=lang, **{
                key: kwargs[key]
                for key in kwargs
                if key in {
                    "renda_tributavel_anual",
                    "dependentes",
                    "despesas_medicas",
                    "despesas_educacao",
                    "pessoas_educacao",
                    "inss",
                    "pgbl",
                    "pensao_alimenticia",
                    "livro_caixa",
                    "irrf_retido",
                    "carne_leao",
                }
            })
        if deducoes_payload is None and renda_anual is not None:
            deducoes_payload = comparar_modelos(renda_tributavel_anual=renda_anual, lang=lang)

        if deducoes_payload is not None:
            renda = to_decimal(deducoes_payload["renda_tributavel_anual"])
            if renda_anual is None:
                renda_anual = renda
            for aviso in deducoes_payload.get("avisos") or []:
                findings.append(
                    _finding(
                        "deducao_acima_do_teto",
                        "media",
                        list(rules["deducoes_legais"]["legal_basis"]),
                        lang,
                        aviso=aviso,
                    )
                )
            medicas = to_decimal(deducoes_payload["deducoes"]["despesas_medicas"])
            if _medicas_altas(renda, medicas):
                findings.append(
                    _finding(
                        "despesas_medicas_elevadas",
                        "media",
                        list(rules["deducoes_legais"]["legal_basis"]),
                        lang,
                        medicas=brl(medicas),
                        renda=brl(renda),
                    )
                )

        renda_check = to_decimal(renda_anual, name="renda_anual") if renda_anual not in (None, "") else ZERO
        piso = to_decimal(rules["lei_15270"]["art_16a"]["piso"])
        if renda_check > piso:
            findings.append(
                _finding(
                    "alta_renda_art_16a",
                    "alta",
                    list(rules["lei_15270"]["art_16a"]["legal_basis"]),
                    lang,
                    renda=brl(renda_check),
                    aliquota=format_percent(aliquota_minima(renda_check, rules), lang),
                )
            )

        ordem = {"alta": 0, "media": 1, "info": 2}
        findings.sort(key=lambda item: (ordem.get(item["severidade"], 9), item["codigo"]))
        payload = {
            "ano_calendario": year,
            "idioma": lang,
            "origem": "demo-zero-pii" if demo else "informado",
            "achados": findings,
            "resumo": {
                "alta": sum(1 for item in findings if item["severidade"] == "alta"),
                "media": sum(1 for item in findings if item["severidade"] == "media"),
                "info": sum(1 for item in findings if item["severidade"] == "info"),
                "total": len(findings),
            },
            "b3": b3_payload,
            "pgd": pgd_payload,
            "cripto": cripto_payload,
            "exterior": exterior_payload,
            "deducoes": deducoes_payload,
            "renda_anual": decimal_to_str(renda_check) if renda_anual not in (None, "") else None,
            "legal_basis": [
                "Lei nº 9.430/1996, art. 68",
                "Lei nº 11.033/2004, art. 3º",
                "Lei nº 15.270/2025, arts. 6º-A e 16-A",
                "Lei nº 9.250/1995, art. 8º",
                "Lei nº 14.754/2023",
                "IN RFB nº 1.888/2019",
            ],
            "disclaimer": DISCLAIMER,
        }
        payload = translate_static(payload, lang)
        payload["texto"] = render_audit_text(payload, lang)
        return payload
    finally:
        if demo_keep is not None:
            demo_keep.cleanup()


def render_audit_text(payload: dict[str, Any], lang: str = DEFAULT_LANG) -> str:
    def t(text: str) -> str:
        return tr(text, lang)

    resumo = payload["resumo"]
    lines = [
        f"{t('Auditoria de malha fina')} · {payload['ano_calendario']}",
        (
            f"{t('Achados')}: {resumo['total']} "
            f"({t('alta')} {resumo['alta']}, {t('média')} {resumo['media']}, "
            f"{t('info')} {resumo['info']})"
        ),
        "",
    ]
    if not payload["achados"]:
        lines.append(t("Nenhum risco objetivo foi sinalizado com os dados informados."))
    for item in payload["achados"]:
        lines.append(f"[{t('média' if item['severidade'] == 'media' else item['severidade'])}] {item['titulo']}")
        lines.append(f"  {item['detalhe']}")
        lines.append(f"  {t('Remediação')}: {item['remediacao']}")
    lines.extend(["", payload["disclaimer"]])
    return "\n".join(lines) + "\n"

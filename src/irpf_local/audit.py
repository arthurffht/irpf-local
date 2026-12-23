"""Malha fina detector for the local IRPF workbook."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path
from typing import Any

from irpf_local.darf import report_to_dict, run_b3
from irpf_local.decimal_utils import ZERO, decimal_to_str, quantize_money, to_decimal
from irpf_local.deducoes import comparar_modelos
from irpf_local.demo_portfolio import write_demo_xlsx
from irpf_local.demo_v040 import write_demo_cripto_csv, write_demo_exterior_csv
from irpf_local.lei_15270 import aliquota_minima
from irpf_local.pgd import build_pgd_report
from irpf_local.proventos import assess_proventos
from irpf_local.rules_loader import load_rules
from irpf_local.cripto import assess_cripto_path
from irpf_local.exterior import assess_exterior_path

DISCLAIMER = (
    "Checklist independente de risco de malha fina. "
    "Não substitui profissional habilitado nos termos do Decreto-Lei nº 9.295/1946."
)


def _finding(
    *,
    codigo: str,
    severidade: str,
    titulo: str,
    detalhe: str,
    legal_basis: list[str],
    remediacao: str,
) -> dict[str, Any]:
    return {
        "codigo": codigo,
        "severidade": severidade,
        "titulo": titulo,
        "detalhe": detalhe,
        "legal_basis": legal_basis,
        "remediacao": remediacao,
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
) -> dict[str, Any]:
    rules = rules or load_rules()
    findings: list[dict[str, Any]] = []
    b3_payload = None
    darf_report = None
    pgd_payload = None
    cripto_payload = None
    exterior_payload = None
    deducoes_payload = None
    tmp_paths: list[Path] = []

    if demo:
        import tempfile

        tmp = tempfile.TemporaryDirectory(prefix="irpf-audit-demo-")
        tmp_paths.append(Path(tmp.name))
        b3_files = [write_demo_xlsx(Path(tmp.name) / "demo-carteira.xlsx")]
        cripto_file = write_demo_cripto_csv(Path(tmp.name) / "demo-cripto.csv")
        exterior_file = write_demo_exterior_csv(Path(tmp.name) / "demo-exterior.csv")
        from irpf_local.deducoes import DEMO_DEDUCOES, comparar_modelos

        demo_inputs = dict(DEMO_DEDUCOES)
        demo_inputs["despesas_medicas"] = "42000.00"
        deducoes_payload = comparar_modelos(**demo_inputs)
        renda_anual = renda_anual or "650000.00"
        demo_keep = tmp
    else:
        demo_keep = None

    try:
        if b3_files:
            try:
                darf_report = run_b3(list(b3_files))
                b3_payload = report_to_dict(darf_report)
            except ValueError as exc:
                findings.append(
                    _finding(
                        codigo="posicao_negativa",
                        severidade="alta",
                        titulo="Posição negativa ou quantidade vendida a descoberto",
                        detalhe=str(exc),
                        legal_basis=[
                            "IN RFB nº 1.585/2015, art. 58: o custo de aquisição é a média ponderada; venda sem posição costuma indicar falta de posição inicial ou evento corporativo."
                        ],
                        remediacao=(
                            "Inclua a posição em 31/12 do ano anterior e os eventos de desdobramento, "
                            "grupamento ou bonificação antes de reprocessar a carteira."
                        ),
                    )
                )
            if darf_report is not None:
                pagos = {str(key): to_decimal(value, name=f"darf_pagos.{key}") for key, value in (darf_pagos or {}).items()}
                minimo = to_decimal(rules["darf"]["valor_minimo"])
                acumulado_visto = ZERO
                for month in darf_report.meses:
                    if not month.ano_mes.startswith(f"{year:04d}-"):
                        continue
                    devido = month.darf_a_pagar
                    pago = pagos.get(month.ano_mes, ZERO)
                    if devido > 0 and pago < devido:
                        findings.append(
                            _finding(
                                codigo="darf_6015_nao_pago",
                                severidade="alta",
                                titulo=f"DARF 6015 em aberto em {month.ano_mes}",
                                detalhe=(
                                    f"Imposto apurado {decimal_to_str(quantize_money(devido))}; "
                                    f"pagamento informado {decimal_to_str(quantize_money(pago))}."
                                ),
                                legal_basis=list(rules["darf"]["legal_basis"]),
                                remediacao=(
                                    "Confira o DARF 6015 do mês, some eventual residual abaixo de R$ 10,00 "
                                    "e pague o valor consolidado no prazo."
                                ),
                            )
                        )
                    if month.darf_acumulado_anterior > 0 and devido >= minimo:
                        findings.append(
                            _finding(
                                codigo="darf_acumulado_cruzou_10",
                                severidade="media",
                                titulo=f"Residual abaixo de R$ 10,00 cruzou o mínimo em {month.ano_mes}",
                                detalhe=(
                                    f"Havia {decimal_to_str(month.darf_acumulado_anterior)} acumulado e "
                                    f"o DARF do mês ficou em {decimal_to_str(quantize_money(devido))}."
                                ),
                                legal_basis=list(rules["darf"]["legal_basis"]),
                                remediacao=(
                                    "Some o residual dos meses anteriores ao DARF 6015 do mês em que o total atingir R$ 10,00."
                                ),
                            )
                        )
                    if (
                        month.vendas_acoes_swing > to_decimal(rules["isencao_acoes_vista"]["limite_vendas_mensal"])
                        and month.ganho_acoes_tributavel > 0
                    ):
                        findings.append(
                            _finding(
                                codigo="swing_acima_20k",
                                severidade="alta",
                                titulo=f"Vendas de ações acima de R$ 20.000,00 com lucro em {month.ano_mes}",
                                detalhe=(
                                    f"Vendas {decimal_to_str(month.vendas_acoes_swing)}; "
                                    f"ganho tributável {decimal_to_str(month.ganho_acoes_tributavel)}."
                                ),
                                legal_basis=list(rules["isencao_acoes_vista"]["legal_basis"]),
                                remediacao="Confirme o pagamento do DARF 6015 e o lançamento do ganho na ficha de renda variável.",
                            )
                        )
                    acumulado_visto = month.darf_acumulado_proximo
                if darf_report.ledger is not None:
                    proventos = assess_proventos(darf_report.ledger.proventos, year=year, rules=rules)
                    for alerta in proventos.get("alertas_art_6a") or []:
                        findings.append(
                            _finding(
                                codigo="dividendos_art_6a",
                                severidade="alta",
                                titulo=f"Dividendos acima de R$ 50.000,00 de {alerta['pagador']} em {alerta['ano_mes']}",
                                detalhe=(
                                    f"Total {alerta['dividendos']}; IRRF 10% estimado {alerta['irrf_art_6a']}."
                                ),
                                legal_basis=list(rules["lei_15270"]["art_6a"]["legal_basis"]),
                                remediacao=(
                                    "Confira se a fonte reteve 10% sobre o total pago no mês e lance o IRRF na declaração."
                                ),
                            )
                        )
                try:
                    pgd_payload = build_pgd_report(
                        list(b3_files),
                        year=year,
                        darf_report=darf_report,
                        cripto_file=cripto_file,
                        exterior_file=exterior_file,
                    )
                except TypeError:
                    pgd_payload = build_pgd_report(list(b3_files), year=year, darf_report=darf_report)

        if cripto_file is not None:
            try:
                cripto_payload = assess_cripto_path(cripto_file, year=year)
            except ValueError as exc:
                findings.append(
                    _finding(
                        codigo="cripto_posicao_negativa",
                        severidade="alta",
                        titulo="Posição de criptoativo insuficiente",
                        detalhe=str(exc),
                        legal_basis=list(rules["ganho_capital"]["legal_basis"]),
                        remediacao="Informe compras anteriores ou a posição de abertura antes das vendas.",
                    )
                )
            if cripto_payload is not None:
                limite = to_decimal(rules["ganho_capital"]["isencao_cripto_mensal"])
                for month in cripto_payload["meses"]:
                    if to_decimal(month["vendas"]) > limite:
                        findings.append(
                            _finding(
                                codigo="cripto_acima_35k",
                                severidade="alta",
                                titulo=f"Alienações de criptoativos acima de R$ 35.000,00 em {month['ano_mes']}",
                                detalhe=(
                                    f"Vendas {month['vendas']}; imposto estimado {month['imposto']} "
                                    f"(DARF {month['darf']})."
                                ),
                                legal_basis=list(rules["ganho_capital"]["legal_basis"]),
                                remediacao=(
                                    "Apure o ganho de capital no GCAP, pague o DARF 4600 se houver imposto "
                                    "e leve o resultado à declaração anual."
                                ),
                            )
                        )

        if exterior_file is not None:
            exterior_payload = assess_exterior_path(
                exterior_file,
                year=year,
                prejuizo_anterior=prejuizo_exterior_anterior,
            )
            imposto = to_decimal(exterior_payload["totais"]["imposto_a_pagar"])
            base = to_decimal(exterior_payload["totais"]["base_calculo"])
            if base > 0:
                findings.append(
                    _finding(
                        codigo="exterior_ajuste_15",
                        severidade="media",
                        titulo="Aplicações no exterior com base tributável anual",
                        detalhe=(
                            f"Base {exterior_payload['totais']['base_calculo']}; "
                            f"imposto 15% após crédito {exterior_payload['totais']['imposto_a_pagar']}."
                        ),
                        legal_basis=list(rules["lei_14754"]["legal_basis"]),
                        remediacao=(
                            "Leve ganhos, dividendos, compensação de prejuízo e crédito de imposto pago no exterior "
                            "à ficha da Lei nº 14.754/2023 no ajuste anual."
                        ),
                    )
                )
            elif imposto == 0 and to_decimal(exterior_payload["totais"]["dividendos"]) > 0:
                findings.append(
                    _finding(
                        codigo="exterior_dividendos",
                        severidade="info",
                        titulo="Dividendos no exterior compensados por prejuízo",
                        detalhe="Há dividendos no ano, mas a base anual ficou zerada após perdas.",
                        legal_basis=list(rules["lei_14754"]["legal_basis"]),
                        remediacao="Guarde o demonstrativo de compensação e o prejuízo a transportar.",
                    )
                )

        if deducoes is not None and deducoes_payload is None:
            renda = deducoes.get("renda_tributavel_anual") or renda_anual
            if renda is None:
                raise ValueError("informe renda_tributavel_anual para auditar deduções")
            kwargs = dict(deducoes)
            kwargs["renda_tributavel_anual"] = renda
            deducoes_payload = comparar_modelos(**{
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
            deducoes_payload = comparar_modelos(renda_tributavel_anual=renda_anual)

        if deducoes_payload is not None:
            renda = to_decimal(deducoes_payload["renda_tributavel_anual"])
            if renda_anual is None:
                renda_anual = renda
            for aviso in deducoes_payload.get("avisos") or []:
                findings.append(
                    _finding(
                        codigo="deducao_acima_do_teto",
                        severidade="media",
                        titulo="Dedução acima do teto legal",
                        detalhe=aviso,
                        legal_basis=list(rules["deducoes_legais"]["legal_basis"]),
                        remediacao="Lance somente o valor dedutível e guarde os comprovantes do excesso à parte.",
                    )
                )
            medicas = to_decimal(deducoes_payload["deducoes"]["despesas_medicas"])
            if _medicas_altas(renda, medicas):
                findings.append(
                    _finding(
                        codigo="despesas_medicas_elevadas",
                        severidade="media",
                        titulo="Despesas médicas elevadas em relação à renda",
                        detalhe=(
                            f"Despesas médicas {decimal_to_str(medicas)} sobre renda {decimal_to_str(renda)}."
                        ),
                        legal_basis=list(rules["deducoes_legais"]["legal_basis"]),
                        remediacao=(
                            "Mantenha recibos com CPF/CNPJ do prestador por pelo menos 5 anos e confira "
                            "se cada despesa é dedutível."
                        ),
                    )
                )

        renda_check = to_decimal(renda_anual, name="renda_anual") if renda_anual not in (None, "") else ZERO
        piso = to_decimal(rules["lei_15270"]["art_16a"]["piso"])
        if renda_check > piso:
            aliq = aliquota_minima(renda_check, rules)
            aliq_pct = (aliq * to_decimal("100")).quantize(to_decimal("0.01"))
            findings.append(
                _finding(
                    codigo="alta_renda_art_16a",
                    severidade="alta",
                    titulo="Rendimentos anuais acima de R$ 600.000,00",
                    detalhe=(
                        f"Renda informada {decimal_to_str(quantize_money(renda_check))}; "
                        f"alíquota mínima estimada {decimal_to_str(aliq_pct).replace('.', ',')}%."
                    ),
                    legal_basis=list(rules["lei_15270"]["art_16a"]["legal_basis"]),
                    remediacao=(
                        "Confira a tributação mínima do art. 16-A, o IR já pago na declaração e o IRRF do art. 6º-A."
                    ),
                )
            )

        ordem = {"alta": 0, "media": 1, "info": 2}
        findings.sort(key=lambda item: (ordem.get(item["severidade"], 9), item["codigo"]))
        payload = {
            "ano_calendario": year,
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
            "renda_anual": decimal_to_str(renda_check) if renda_check else None,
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
        payload["texto"] = render_audit_text(payload)
        return payload
    finally:
        if demo_keep is not None:
            demo_keep.cleanup()


def render_audit_text(payload: dict[str, Any]) -> str:
    lines = [
        f"Auditoria de malha fina · {payload['ano_calendario']}",
        (
            f"Achados: {payload['resumo']['total']} "
            f"(alta {payload['resumo']['alta']}, média {payload['resumo']['media']}, "
            f"info {payload['resumo']['info']})"
        ),
        "",
    ]
    if not payload["achados"]:
        lines.append("Nenhum risco objetivo foi sinalizado com os dados informados.")
    for item in payload["achados"]:
        lines.append(f"[{item['severidade']}] {item['titulo']}")
        lines.append(f"  {item['detalhe']}")
        lines.append(f"  Remediação: {item['remediacao']}")
    lines.extend(["", payload["disclaimer"]])
    return "\n".join(lines) + "\n"

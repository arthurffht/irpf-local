"""Self-contained printable fiscal dossier. No CDN, no network."""

from __future__ import annotations

from html import escape
from pathlib import Path
from typing import Any

from irpf_local.audit import run_audit

PRINT_CSS = """
:root { color-scheme: light; }
body { margin: 24px; font-family: "Palatino Linotype", Georgia, serif; color: #0B3D2E; background: #F7F4EC; }
h1, h2 { font-weight: 600; }
h1 { margin-bottom: 4px; letter-spacing: -0.02em; }
.muted { color: #3F534A; }
.card { background: #fff; border: 1px solid #DDD6C7; border-radius: 12px; padding: 16px; margin: 16px 0; }
table { width: 100%; border-collapse: collapse; font-family: Consolas, monospace; font-size: 13px; font-variant-numeric: tabular-nums; }
th, td { text-align: left; border-bottom: 1px solid #DDD6C7; padding: 6px 4px; vertical-align: top; }
.alta { color: #B42318; font-weight: 700; }
.media { color: #B8841E; font-weight: 700; }
.info { color: #0E7A52; font-weight: 700; }
@media print {
  body { background: #fff; margin: 12mm; color: #0B3D2E; }
  .card { box-shadow: none; break-inside: avoid; page-break-inside: avoid; }
  h1, h2 { break-after: avoid; }
  tr { break-inside: avoid; }
  a { color: inherit; text-decoration: none; }
}
"""


def _e(value: Any) -> str:
    return escape("" if value is None else str(value), quote=True)


def _table(headers: list[str], rows: list[list[Any]]) -> str:
    head = "".join(f"<th>{_e(item)}</th>" for item in headers)
    body = []
    for row in rows:
        body.append("<tr>" + "".join(f"<td>{_e(cell)}</td>" for cell in row) + "</tr>")
    if not body:
        body.append(f"<tr><td colspan='{len(headers)}'>Sem lançamentos.</td></tr>")
    return f"<table><thead><tr>{head}</tr></thead><tbody>{''.join(body)}</tbody></table>"


def render_dossie_html(audit: dict[str, Any]) -> str:
    year = audit.get("ano_calendario", 2026)
    parts = [
        "<!DOCTYPE html>",
        "<html lang='pt-BR'><head><meta charset='utf-8'>",
        f"<title>Dossiê Fiscal {year}</title>",
        f"<style>{PRINT_CSS}</style></head><body>",
        f"<h1>Dossiê Fiscal {year}</h1>",
        "<p class='muted'>Caderno local · Zero-PII · valores em Decimal · imprimível</p>",
    ]
    deducoes = audit.get("deducoes") or {}
    if deducoes:
        rec = deducoes.get("recomendacao") or {}
        parts.append("<div class='card'><h2>Completa vs Simplificada</h2>")
        parts.append(f"<p>{_e(rec.get('texto'))}</p>")
        parts.append(
            _table(
                ["Modelo", "Dedução", "Base", "Imposto devido", "A pagar", "A restituir", "Alíquota efetiva"],
                [
                    [
                        "Simplificada",
                        deducoes["simplificada"]["deducao"],
                        deducoes["simplificada"]["base_calculo"],
                        deducoes["simplificada"]["imposto_devido"],
                        deducoes["simplificada"]["imposto_a_pagar"],
                        deducoes["simplificada"]["imposto_a_restituir"],
                        deducoes["simplificada"]["aliquota_efetiva"],
                    ],
                    [
                        "Completa",
                        deducoes["completa"]["deducao"],
                        deducoes["completa"]["base_calculo"],
                        deducoes["completa"]["imposto_devido"],
                        deducoes["completa"]["imposto_a_pagar"],
                        deducoes["completa"]["imposto_a_restituir"],
                        deducoes["completa"]["aliquota_efetiva"],
                    ],
                ],
            )
        )
        parts.append("</div>")

    b3 = audit.get("b3") or {}
    if b3:
        parts.append("<div class='card'><h2>B3 e DARF 6015</h2>")
        parts.append(
            _table(
                ["Mês", "Vendas de ações", "Imposto após IRRF", "DARF 6015", "Acumulado"],
                [
                    [
                        month["ano_mes"],
                        month["vendas_acoes_swing"],
                        month["imposto_apos_irrf"],
                        month["darf_a_pagar"],
                        month["darf_acumulado_proximo"],
                    ]
                    for month in b3.get("meses") or []
                ],
            )
        )
        parts.append("</div>")

    cripto = audit.get("cripto") or {}
    exterior = audit.get("exterior") or {}
    if cripto or exterior:
        parts.append("<div class='card'><h2>Criptoativos e exterior</h2>")
        if cripto:
            parts.append(
                f"<p>Cripto · imposto anual {_e(cripto.get('totais', {}).get('imposto_devido'))}</p>"
            )
            parts.append(
                _table(
                    ["Mês", "Vendas", "Isenção 35 mil", "Base", "Imposto"],
                    [
                        [
                            month["ano_mes"],
                            month["vendas"],
                            month["isencao_35k"],
                            month["base"],
                            month["imposto"],
                        ]
                        for month in cripto.get("meses") or []
                    ],
                )
            )
        if exterior:
            totais = exterior.get("totais") or {}
            parts.append(
                "<p>Exterior · Lei nº 14.754/2023 · "
                f"base {_e(totais.get('base_calculo'))} · "
                f"imposto a pagar {_e(totais.get('imposto_a_pagar'))} · "
                f"crédito {_e(totais.get('credito_imposto_exterior'))}</p>"
            )
        parts.append("</div>")

    pgd = audit.get("pgd") or {}
    if pgd:
        parts.append("<div class='card'><h2>Fichas PGD</h2>")
        parts.append(
            _table(
                ["Grupo/Código", "Ativo", "Quantidade", "Situação 31/12"],
                [
                    [
                        item.get("grupo_codigo"),
                        item.get("ticker") or item.get("ativo"),
                        item.get("quantidade"),
                        item.get("situacao_31_12"),
                    ]
                    for item in pgd.get("bens_e_direitos") or []
                ],
            )
        )
        parts.append("</div>")

    parts.append("<div class='card'><h2>Checklist de malha fina</h2>")
    parts.append(
        _table(
            ["Severidade", "Achado", "Detalhe", "Remediação"],
            [
                [item["severidade"], item["titulo"], item["detalhe"], item["remediacao"]]
                for item in audit.get("achados") or []
            ],
        )
    )
    parts.append("</div>")
    parts.append(f"<p class='muted'>{_e(audit.get('disclaimer'))}</p>")
    parts.append(
        "<p class='muted'>Não substitui profissional habilitado nos termos do Decreto-Lei nº 9.295/1946.</p>"
    )
    parts.append("</body></html>")
    return "".join(parts)


def write_dossie_html(path: Path, audit: dict[str, Any] | None = None, **kwargs: Any) -> Path:
    payload = audit or run_audit(**kwargs)
    path.write_text(render_dossie_html(payload), encoding="utf-8")
    return path

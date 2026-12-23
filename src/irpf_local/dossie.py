"""Self-contained printable fiscal dossier. No CDN, no network."""

from __future__ import annotations

import base64
import hashlib
from html import escape
from pathlib import Path
from typing import Any

from irpf_local.audit import run_audit
from irpf_local.i18n import (
    format_brl,
    format_percent,
    format_qty,
    normalize_lang,
    tr,
)

PRINT_CSS = """
:root { color-scheme: light; }
* { box-sizing: border-box; }
body { margin: 0 auto; max-width: 960px; padding: 40px 32px; background: #fff; color: #18211D;
  font: 14px/1.5 "Segoe UI Variable Text", "Segoe UI", system-ui, -apple-system, "Helvetica Neue", sans-serif; }
header { display: flex; justify-content: space-between; align-items: flex-end; gap: 24px;
  border-bottom: 4px double #0B5D43; padding-bottom: 16px; margin-bottom: 24px; }
h1 { margin: 0; font-size: 28px; line-height: 1.2; letter-spacing: -0.02em; }
h2 { margin: 0 0 8px; font-size: 16px; }
h3 { margin: 0 0 4px; font-size: 14px; }
p { margin: 0 0 8px; }
section { margin: 0 0 28px; }
.muted { color: #56615B; font-size: 12.5px; }
.lead { font-weight: 600; color: #0B5D43; }
.counts { display: flex; gap: 20px; margin: 0; }
.counts div { text-align: right; }
.counts dt { font-size: 12px; color: #56615B; }
.counts dd { margin: 0; font-size: 20px; font-weight: 600; font-variant-numeric: tabular-nums; }
.scroll { overflow-x: auto; }
table { width: 100%; border-collapse: collapse; font-size: 13px; font-variant-numeric: tabular-nums; }
th, td { text-align: left; border-bottom: 1px solid #DDD8CC; padding: 6px 12px 6px 0; vertical-align: top; }
th { color: #56615B; font-weight: 600; font-size: 12px; border-bottom-color: #9AA39D; }
td.num, th.num { text-align: right; white-space: nowrap; }
.finding { border-top: 1px solid #DDD8CC; padding: 12px 0; }
.finding ul { margin: 6px 0 0; padding-left: 18px; }
.tag { display: inline-block; min-width: 52px; margin-right: 8px; font-size: 12px; font-weight: 700; }
.alta { color: #A6271B; }
.media { color: #8A5A00; }
.info { color: #0B5D43; }
footer { border-top: 1px solid #9AA39D; padding-top: 12px; }
@media (max-width: 600px) {
  body { padding: 20px 16px; }
  header { flex-direction: column; align-items: flex-start; }
  .counts div { text-align: left; }
}
@media print {
  @page { margin: 14mm; }
  body { max-width: none; padding: 0; font-size: 11px; }
  table, th { font-size: 10px; }
  th, td { padding-right: 5px; overflow-wrap: anywhere; }
  td.num, th.num { white-space: normal; }
  .scroll { overflow: visible; }
  h2, h3, thead { break-after: avoid; }
  tr, .finding { break-inside: avoid; page-break-inside: avoid; }
}
"""


DOSSIE_STYLE_HASH = base64.b64encode(hashlib.sha256(PRINT_CSS.encode("utf-8")).digest()).decode("ascii")
DOSSIE_CSP = (
    "default-src 'none'; base-uri 'none'; form-action 'none'; "
    f"style-src 'sha256-{DOSSIE_STYLE_HASH}'"
)


def _e(value: Any) -> str:
    return escape("" if value is None else str(value), quote=True)


class _Dossier:
    """Accumulates the document in one language."""

    def __init__(self, lang: str) -> None:
        self.lang = lang
        self.parts: list[str] = []

    def t(self, text: str) -> str:
        return tr(text, self.lang)

    def brl(self, value: Any) -> str:
        return format_brl(value or "0", self.lang)

    def add(self, html: str) -> None:
        self.parts.append(html)

    def title(self, text: str) -> None:
        self.add(f"<h2>{_e(self.t(text))}</h2>")

    def table(self, headers: list[str], rows: list[list[Any]], *, text_columns: set[int]) -> None:
        def css(index: int) -> str:
            return "" if index in text_columns else " class='num'"

        head = "".join(
            f"<th scope='col'{css(index)}>{_e(self.t(label))}</th>"
            for index, label in enumerate(headers)
        )
        body = "".join(
            "<tr>"
            + "".join(f"<td{css(index)}>{_e(cell)}</td>" for index, cell in enumerate(row))
            + "</tr>"
            for row in rows
        )
        if not rows:
            body = f"<tr><td colspan='{len(headers)}'>{_e(self.t('Sem lançamentos.'))}</td></tr>"
        self.add(
            f"<div class='scroll' tabindex='0'><table><thead><tr>{head}</tr></thead>"
            f"<tbody>{body}</tbody></table></div>"
        )


def _header(doc: _Dossier, audit: dict[str, Any], year: Any) -> None:
    resumo = audit.get("resumo") or {}
    counts = "".join(
        f"<div><dt>{_e(doc.t(label))}</dt><dd>{_e(resumo.get(key, 0))}</dd></div>"
        for label, key in (("Alta", "alta"), ("Média", "media"), ("Info", "info"))
    )
    subtitle = doc.t("Caderno Fiscal · gerado neste computador · valores em reais (R$)")
    if audit.get("origem") == "demo-zero-pii":
        subtitle += " · " + doc.t("Demonstração com dados fictícios.")
    title = f"{doc.t('Dossiê Fiscal')} {year}"
    doc.add(
        f"<header><div><h1>{_e(title)}</h1><p class='muted'>{_e(subtitle)}</p></div>"
        f"<dl class='counts'>{counts}</dl></header>"
    )


def _deducoes(doc: _Dossier, deducoes: dict[str, Any]) -> None:
    doc.add("<section>")
    doc.title("Completa vs Simplificada")
    doc.add(f"<p class='lead'>{_e((deducoes.get('recomendacao') or {}).get('texto'))}</p>")
    rows = []
    for label, key in (("Simplificada", "simplificada"), ("Completa", "completa")):
        modelo = deducoes[key]
        rows.append(
            [
                doc.t(label),
                doc.brl(modelo["deducao"]),
                doc.brl(modelo["base_calculo"]),
                doc.brl(modelo["imposto_devido"]),
                doc.brl(modelo["imposto_a_pagar"]),
                doc.brl(modelo["imposto_a_restituir"]),
                format_percent(modelo["aliquota_efetiva"], doc.lang),
            ]
        )
    doc.table(
        [
            "Modelo",
            "Dedução",
            "Base de cálculo",
            "Imposto devido",
            "A pagar",
            "A restituir",
            "Alíquota efetiva",
        ],
        rows,
        text_columns={0},
    )
    doc.add("</section>")


def _b3(doc: _Dossier, b3: dict[str, Any]) -> None:
    doc.add("<section>")
    doc.title("B3 e DARF 6015")
    doc.table(
        ["Mês", "Vendas de ações", "Imposto após IRRF", "DARF", "Acumulado"],
        [
            [
                month["ano_mes"],
                doc.brl(month["vendas_acoes_swing"]),
                doc.brl(month["imposto_apos_irrf"]),
                doc.brl(month["darf_a_pagar"]),
                doc.brl(month["darf_acumulado_proximo"]),
            ]
            for month in b3.get("meses") or []
        ],
        text_columns={0},
    )
    doc.add("</section>")


def _cripto(doc: _Dossier, cripto: dict[str, Any]) -> None:
    doc.add("<section>")
    doc.title("Criptoativos · DARF 4600")
    doc.table(
        ["Mês", "Vendas", "Isenção até R$ 35 mil", "Base", "Imposto"],
        [
            [
                month["ano_mes"],
                doc.brl(month["vendas"]),
                doc.t("Sim" if month["isencao_35k"] else "Não"),
                doc.brl(month["base"]),
                doc.brl(month["imposto"]),
            ]
            for month in cripto.get("meses") or []
        ],
        text_columns={0, 2},
    )
    doc.add("</section>")


def _exterior(doc: _Dossier, exterior: dict[str, Any]) -> None:
    totais = exterior.get("totais") or {}
    doc.add("<section>")
    doc.title("Exterior · Lei nº 14.754/2023")
    doc.table(
        ["Item", "Valor"],
        [
            [doc.t(label), doc.brl(totais.get(key))]
            for label, key in (
                ("Ganhos realizados", "ganhos_realizados"),
                ("Perdas realizadas", "perdas_realizadas"),
                ("Dividendos", "dividendos"),
                ("Base tributável (15%)", "base_calculo"),
                ("Crédito de imposto exterior", "credito_imposto_exterior"),
                ("Imposto a pagar", "imposto_a_pagar"),
                ("Prejuízo a transportar", "prejuizo_a_transportar"),
            )
        ],
        text_columns={0},
    )
    doc.add("</section>")


def _pgd(doc: _Dossier, pgd: dict[str, Any]) -> None:
    doc.add("<section>")
    doc.title("Fichas PGD")
    doc.table(
        ["Grupo/Código", "Ativo", "Discriminação", "Quantidade", "Situação em 31/12"],
        [
            [
                item.get("grupo_codigo"),
                item.get("ticker") or item.get("ativo"),
                item.get("discriminacao_traduzida") or item.get("discriminacao"),
                format_qty(item.get("quantidade") or "0", doc.lang),
                doc.brl(item.get("situacao_31_12")),
            ]
            for item in pgd.get("bens_e_direitos") or []
        ],
        text_columns={0, 1, 2},
    )
    doc.add("</section>")


def _achados(doc: _Dossier, achados: list[dict[str, Any]]) -> None:
    doc.add("<section>")
    doc.title("Verificação de malha fina")
    if not achados:
        texto = doc.t("Nenhum risco objetivo foi sinalizado com os dados informados.")
        doc.add(f"<p>{_e(texto)}</p>")
    labels = {"alta": "Alta", "media": "Média", "info": "Info"}
    for item in achados:
        severidade = item["severidade"]
        basis = "".join(f"<li>{_e(note)}</li>" for note in item.get("legal_basis") or [])
        doc.add(
            f"<article class='finding'><h3><span class='tag {_e(severidade)}'>"
            f"{_e(doc.t(labels.get(severidade, severidade)))}</span>{_e(item['titulo'])}</h3>"
            f"<p>{_e(item['detalhe'])}</p>"
            f"<p><strong>{_e(doc.t('Próximo passo'))}:</strong> {_e(item['remediacao'])}</p>"
            f"<div class='muted'><strong>{_e(doc.t('Base legal'))}</strong><ul>{basis}</ul></div>"
            "</article>"
        )
    doc.add("</section>")


def render_dossie_html(audit: dict[str, Any], lang: str | None = None) -> str:
    """Render *audit* as one HTML file.

    The language defaults to the one the audit was produced in, because the
    findings are already written in it.
    """
    doc = _Dossier(normalize_lang(lang or audit.get("idioma")))
    year = audit.get("ano_calendario", 2026)
    title = f"{doc.t('Dossiê Fiscal')} {year}"
    doc.add(
        f"<!DOCTYPE html><html lang='{doc.lang}'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width, initial-scale=1'>"
        f"<meta http-equiv='Content-Security-Policy' content='{_e(DOSSIE_CSP)}'>"
        f"<title>{_e(title)}</title><style>{PRINT_CSS}</style></head><body>"
    )
    _header(doc, audit, year)
    for key, render in (
        ("deducoes", _deducoes),
        ("b3", _b3),
        ("cripto", _cripto),
        ("exterior", _exterior),
        ("pgd", _pgd),
    ):
        if audit.get(key):
            render(doc, audit[key])
    _achados(doc, audit.get("achados") or [])
    doc.add(f"<footer><p class='muted'>{_e(audit.get('disclaimer'))}</p></footer></body></html>")
    return "".join(doc.parts)


def write_dossie_html(path: Path, audit: dict[str, Any] | None = None, **kwargs: Any) -> Path:
    payload = audit or run_audit(**kwargs)
    path.write_text(render_dossie_html(payload), encoding="utf-8")
    return path

"""Receita Federal PGD copy-ready report built from the local Decimal engine."""

from __future__ import annotations

import csv
import io
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

from irpf_local.darf import DarfReport, run_b3
from irpf_local.decimal_utils import ZERO, decimal_to_str, quantize_money, to_decimal
from irpf_local.i18n import (
    DEFAULT_LANG,
    MESSAGES,
    discriminacao_fields,
    format_brl,
    format_qty,
    msg,
    tr,
    translate_static,
)
from irpf_local.ledger import B3Ledger
from irpf_local.normalize import classify_ticker
from irpf_local.portfolio import Position
from irpf_local.proventos import assess_proventos
from irpf_local.rules_loader import load_assets, load_rules

DISCLAIMER = (
    "Estimativa independente para conferência no PGD da Receita Federal. "
    "Não substitui profissional habilitado nos termos do Decreto-Lei nº 9.295/1946."
)


def _mapping_for(classe: str, rules: dict[str, Any]) -> dict[str, str]:
    bens = rules["pgd"]["bens"]
    mapped = bens.get(classe) or bens.get("acao")
    return {
        "grupo": str(mapped["grupo"]),
        "codigo": str(mapped["codigo"]),
        "rotulo": str(mapped.get("rotulo") or classe),
    }


def _discriminacao(
    *,
    ticker: str,
    classe: str,
    quantidade: Decimal,
    preco_medio: Decimal,
    custo_total: Decimal,
    year: int,
    rotulo: str,
    lang: str,
) -> dict[str, str]:
    unidade = f"unidade.{classe}"
    if unidade not in MESSAGES:
        unidade = "unidade.outros"

    def params(idioma: str) -> dict[str, Any]:
        return {
            "quantidade": format_qty(quantidade, idioma),
            "unidade": msg(unidade, idioma),
            "ticker": ticker,
            "rotulo": tr(rotulo, idioma),
            "medio": format_brl(preco_medio, idioma),
            "total": format_brl(custo_total, idioma),
            "ano": year,
        }

    return discriminacao_fields("bens.b3", params, lang)


def _bens_e_direitos(
    positions: dict[str, Position],
    *,
    year: int,
    rules: dict[str, Any],
    assets: dict[str, Any],
    lang: str = DEFAULT_LANG,
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for ticker, pos in sorted(positions.items()):
        if pos.quantidade == 0:
            continue
        classe = classify_ticker(ticker, assets)
        mapping = _mapping_for(classe, rules)
        medio = pos.preco_medio
        total = pos.custo_total
        rows.append(
            {
                "grupo": mapping["grupo"],
                "codigo": mapping["codigo"],
                "grupo_codigo": f"{mapping['grupo']}/{mapping['codigo']}",
                "rotulo": mapping["rotulo"],
                "ticker": ticker,
                "classe": classe,
                "quantidade": decimal_to_str(pos.quantidade),
                "custo_medio": decimal_to_str(medio),
                "situacao_31_12": decimal_to_str(quantize_money(total)),
                **_discriminacao(
                    ticker=ticker,
                    classe=classe,
                    quantidade=pos.quantidade,
                    preco_medio=quantize_money(medio),
                    custo_total=total,
                    year=year,
                    rotulo=mapping["rotulo"],
                    lang=lang,
                ),
            }
        )
    return rows


def _merge_extra_bens(
    bens: list[dict[str, Any]],
    extra: list[dict[str, Any]],
    *,
    ticker_key: str,
) -> list[dict[str, Any]]:
    merged = list(bens)
    for item in extra:
        merged.append(
            {
                "grupo": item["grupo"],
                "codigo": item["codigo"],
                "grupo_codigo": item["grupo_codigo"],
                "rotulo": item["rotulo"],
                "ticker": item.get("ticker") or item.get(ticker_key),
                "classe": item.get("classe") or "exterior",
                "quantidade": item["quantidade"],
                "custo_medio": item.get("custo_medio") or item.get("custo_medio_brl"),
                "situacao_31_12": item["situacao_31_12"],
                **{
                    key: item[key]
                    for key in ("discriminacao", "discriminacao_traduzida")
                    if key in item
                },
            }
        )
    return merged


def build_pgd_report(
    paths: list[Path] | None = None,
    *,
    year: int = 2026,
    posicao_inicial: Path | None = None,
    ledger: B3Ledger | None = None,
    darf_report: DarfReport | None = None,
    cripto_file: Path | None = None,
    exterior_file: Path | None = None,
    prejuizo_exterior_anterior: Any = 0,
    lang: str = DEFAULT_LANG,
) -> dict[str, Any]:
    if year < 2000 or year > 2100:
        raise ValueError("ano-calendário inválido")
    rules = load_rules()
    assets = load_assets()
    until = date(year, 12, 31)
    report = darf_report or run_b3(
        list(paths or []),
        posicao_inicial=posicao_inicial,
        until=until,
        ledger=ledger,
    )
    loaded = report.ledger or B3Ledger()
    year_months = [month for month in report.meses if month.ano_mes.startswith(f"{year:04d}-")]
    ganhos_isentos = ZERO
    for month in year_months:
        ganhos_isentos += month.ganho_acoes_isento
    proventos = assess_proventos(loaded.proventos, year=year, rules=rules)
    totais = proventos["totais"]
    bens = _bens_e_direitos(report.posicoes, year=year, rules=rules, assets=assets, lang=lang)
    cripto_payload = None
    exterior_payload = None
    if cripto_file is not None:
        from irpf_local.cripto import assess_cripto_path

        cripto_payload = assess_cripto_path(cripto_file, year=year, lang=lang)
        bens = _merge_extra_bens(bens, cripto_payload["bens_e_direitos"], ticker_key="ativo")
    if exterior_file is not None:
        from irpf_local.exterior import assess_exterior_path

        exterior_payload = assess_exterior_path(
            exterior_file,
            year=year,
            prejuizo_anterior=prejuizo_exterior_anterior,
            lang=lang,
        )
        bens = _merge_extra_bens(bens, exterior_payload["bens_e_direitos"], ticker_key="ticker")
    renda_variavel = []
    for month in year_months:
        renda_variavel.append(
            {
                "ano_mes": month.ano_mes,
                "operacoes_comuns": {
                    "resultado": decimal_to_str(month.resultado_operacoes_comuns),
                    "base": decimal_to_str(month.base_comuns),
                    "imposto": decimal_to_str(month.imposto_comuns),
                    "prejuizo_acumulado": decimal_to_str(month.prejuizo_acumulado_comuns),
                    "isencao_acoes": month.isencao_acoes,
                    "ganho_isento": decimal_to_str(month.ganho_acoes_isento),
                },
                "day_trade": {
                    "resultado": decimal_to_str(month.resultado_day_trade),
                    "base": decimal_to_str(month.base_day_trade),
                    "imposto": decimal_to_str(month.imposto_day_trade),
                    "prejuizo_acumulado": decimal_to_str(month.prejuizo_acumulado_day_trade),
                    "irrf": decimal_to_str(month.irrf_day_trade),
                },
                "fii_fiagro": {
                    "resultado": decimal_to_str(month.resultado_fii_fiagro),
                    "base": decimal_to_str(month.base_fii),
                    "imposto": decimal_to_str(month.imposto_fii),
                    "prejuizo_acumulado": decimal_to_str(month.prejuizo_acumulado_fii),
                },
                "irrf_dedo_duro": decimal_to_str(month.irrf_swing),
                "irrf_utilizado": decimal_to_str(month.irrf_utilizado),
                "darf_6015": decimal_to_str(month.darf_a_pagar),
                "darf_acumulado": decimal_to_str(month.darf_acumulado_proximo),
                "vendas_acoes_swing": decimal_to_str(month.vendas_acoes_swing),
            }
        )

    isentos = [
        {
            "codigo": "09",
            "descricao": rules["pgd"]["isentos"]["codigo_09"],
            "valor": totais["dividendos"],
        },
        {
            "codigo": "20",
            "descricao": rules["pgd"]["isentos"]["codigo_20"],
            "valor": decimal_to_str(quantize_money(ganhos_isentos)),
        },
        {
            "codigo": "26",
            "descricao": rules["pgd"]["isentos"]["codigo_26"],
            "valor": totais["rendimentos_fii"],
        },
    ]
    if cripto_payload is not None:
        isentos.append(
            {
                "codigo": "05",
                "descricao": "Ganhos de capital na alienação de criptoativos com vendas mensais até R$ 35.000,00",
                "valor": cripto_payload["totais"]["ganho_isento"],
            }
        )
    exclusiva = [
        {
            "codigo": "10",
            "descricao": rules["pgd"]["exclusiva"]["codigo_10"],
            "valor_bruto": totais["jcp_bruto"],
            "valor_liquido": totais["jcp_liquido"],
            "irrf": totais["jcp_irrf"],
            "valor": totais["jcp_bruto"],
        }
    ]
    payload = {
        "ano_calendario": year,
        "programa": "PGD IRPF",
        "eventos": report.eventos,
        "acoes_corporativas": report.acoes_corporativas,
        "proventos_lidos": report.proventos,
        "bens_e_direitos": bens,
        "rendimentos_isentos": isentos,
        "rendimentos_exclusivos": exclusiva,
        "renda_variavel": renda_variavel,
        "proventos": proventos,
        "cripto": cripto_payload,
        "exterior": exterior_payload,
        "prejuizo_acumulado": {
            key: decimal_to_str(quantize_money(value))
            for key, value in report.prejuizo_acumulado.items()
        },
        "legal_basis": list(rules["pgd"]["legal_basis"])
        + list(rules["isencao_acoes_vista"]["legal_basis"])
        + list(rules["lei_15270"]["art_6a"]["legal_basis"])
        + list(rules["jcp"]["legal_basis"])
        + (list(rules["ganho_capital"]["legal_basis"]) if cripto_payload else [])
        + (list(rules["lei_14754"]["legal_basis"]) if exterior_payload else []),
        "disclaimer": DISCLAIMER,
    }
    payload = translate_static(payload, lang)
    payload["texto"] = render_pgd_text(payload, lang)
    payload["csv"] = render_pgd_csv(payload)
    return payload


def render_pgd_text(payload: dict[str, Any], lang: str = DEFAULT_LANG) -> str:
    year = payload["ano_calendario"]

    def t(text: str) -> str:
        return tr(text, lang)

    lines = [
        f"{t('Fichas PGD · IRPF')} {year}",
        t("Cópia local para o programa da Receita Federal. Valores em reais."),
        "",
        t("BENS E DIREITOS — situação em 31/12"),
    ]
    if not payload["bens_e_direitos"]:
        lines.append(t("Nenhum bem com quantidade em 31/12."))
    for item in payload["bens_e_direitos"]:
        lines.append(
            f"{t('Grupo')} {item['grupo']} {t('Código')} {item['codigo']} · {item['ticker']} · "
            f"{t('qtd')} {format_qty(item['quantidade'], lang)} · {t('custo médio')} {format_brl(item['custo_medio'], lang)} · "
            f"{t('situação')} {format_brl(item['situacao_31_12'], lang)}"
        )
        if "discriminacao_traduzida" in item:
            lines.append(f"{t('Discriminação')}: {item['discriminacao_traduzida']}")
            lines.append(f"PGD text (Portuguese): {item['discriminacao']}")
        else:
            lines.append(f"{t('Discriminação')}: {item['discriminacao']}")
    lines.extend(["", t("RENDIMENTOS ISENTOS E NÃO TRIBUTÁVEIS")])
    for item in payload["rendimentos_isentos"]:
        lines.append(f"{t('Código')} {item['codigo']} · {item['descricao']}: {format_brl(item['valor'], lang)}")
    lines.extend(["", t("RENDIMENTOS SUJEITOS À TRIBUTAÇÃO EXCLUSIVA/DEFINITIVA")])
    for item in payload["rendimentos_exclusivos"]:
        lines.append(
            f"{t('Código')} {item['codigo']} · {item['descricao']}: "
            f"{t('bruto')} {format_brl(item['valor_bruto'], lang)} · {t('líquido')} {format_brl(item['valor_liquido'], lang)} · IRRF {format_brl(item['irrf'], lang)}"
        )
    lines.extend(["", t("RENDA VARIÁVEL — mês a mês")])
    if not payload["renda_variavel"]:
        lines.append(t("Nenhuma operação de renda variável no ano."))
    for month in payload["renda_variavel"]:
        comuns = month["operacoes_comuns"]
        day = month["day_trade"]
        fii = month["fii_fiagro"]
        lines.append(
            f"{month['ano_mes']} · {t('comuns')} {format_brl(comuns['resultado'], lang)} "
            f"({t('prejuízo acum.')} {format_brl(comuns['prejuizo_acumulado'], lang)}) · "
            f"{t('Operações no dia')} {format_brl(day['resultado'], lang)} "
            f"({t('prejuízo acum.')} {format_brl(day['prejuizo_acumulado'], lang)}) · "
            f"FII/Fiagro {format_brl(fii['resultado'], lang)} "
            f"({t('prejuízo acum.')} {format_brl(fii['prejuizo_acumulado'], lang)}) · "
            f"{t('IRRF dedo-duro')} {format_brl(month['irrf_dedo_duro'], lang)} · "
            f"DARF 6015 {format_brl(month['darf_6015'], lang)}"
        )
    if payload.get("cripto"):
        lines.extend(["", t("CRIPTOATIVOS — GANHO DE CAPITAL")])
        lines.append(
            f"{t('Imposto anual')} {format_brl(payload['cripto']['totais']['imposto_devido'], lang)} · "
            f"{t('ganho isento')} {format_brl(payload['cripto']['totais']['ganho_isento'], lang)}"
        )
    if payload.get("exterior"):
        lines.extend(["", t("APLICAÇÕES NO EXTERIOR — LEI Nº 14.754/2023")])
        totais_ext = payload["exterior"]["totais"]
        lines.append(
            f"{t('Base')} {format_brl(totais_ext['base_calculo'], lang)} · {t('imposto a pagar')} {format_brl(totais_ext['imposto_a_pagar'], lang)} · "
            f"{t('crédito exterior')} {format_brl(totais_ext['credito_imposto_exterior'], lang)}"
        )
    alertas = payload["proventos"].get("alertas_art_6a") or []
    lines.extend(["", t("LEI Nº 15.270/2025, ART. 6º-A — DIVIDENDOS POR PAGADOR")])
    if not alertas:
        lines.append(t("Nenhum pagador ultrapassou R$ 50.000,00 em dividendos no mesmo mês."))
    for alerta in alertas:
        lines.append(
            f"{alerta['ano_mes']} · {alerta['pagador']} · "
            f"{t('dividendos')} {format_brl(alerta['dividendos'], lang)} · {t('IRRF 10% estimado')} {format_brl(alerta['irrf_art_6a'], lang)}"
        )
    lines.extend(["", payload["disclaimer"]])
    return "\n".join(lines) + "\n"


def render_pgd_csv(payload: dict[str, Any]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["ficha", "campo", "valor"])
    for item in payload["bens_e_direitos"]:
        prefix = f"bens:{item['ticker']}"
        writer.writerow([prefix, "grupo", item["grupo"]])
        writer.writerow([prefix, "codigo", item["codigo"]])
        writer.writerow([prefix, "quantidade", item["quantidade"]])
        writer.writerow([prefix, "custo_medio", item["custo_medio"]])
        writer.writerow([prefix, "situacao_31_12", item["situacao_31_12"]])
        writer.writerow([prefix, "discriminacao", item["discriminacao"]])
    for item in payload["rendimentos_isentos"]:
        writer.writerow([f"isentos:{item['codigo']}", "valor", item["valor"]])
    for item in payload["rendimentos_exclusivos"]:
        writer.writerow([f"exclusiva:{item['codigo']}", "valor_bruto", item["valor_bruto"]])
        writer.writerow([f"exclusiva:{item['codigo']}", "valor_liquido", item["valor_liquido"]])
    for month in payload["renda_variavel"]:
        writer.writerow([f"rv:{month['ano_mes']}", "darf_6015", month["darf_6015"]])
        writer.writerow([f"rv:{month['ano_mes']}", "irrf_dedo_duro", month["irrf_dedo_duro"]])
    return buffer.getvalue()

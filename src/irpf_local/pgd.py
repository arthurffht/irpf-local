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
from irpf_local.ledger import B3Ledger
from irpf_local.normalize import classify_ticker
from irpf_local.portfolio import Position
from irpf_local.proventos import assess_proventos
from irpf_local.rules_loader import load_assets, load_rules

DISCLAIMER = (
    "Estimativa independente para conferência no PGD da Receita Federal. "
    "Não substitui profissional habilitado nos termos do Decreto-Lei nº 9.295/1946."
)


def _brl(value: Decimal) -> str:
    quantized = quantize_money(value)
    text = f"{quantized:.2f}"
    negative = text.startswith("-")
    raw = text[1:] if negative else text
    whole, frac = raw.split(".")
    grouped = f"{int(whole):,}".replace(",", ".")
    rendered = f"R$ {grouped},{frac}"
    return f"-{rendered}" if negative else rendered


def _qty(value: Decimal) -> str:
    text = format(value.normalize(), "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text.replace(".", ",")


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
) -> str:
    unidade = {
        "acao": "ações",
        "unit": "units",
        "bdr": "BDRs",
        "etf": "cotas de ETF",
        "fii": "cotas de FII",
        "fiagro": "cotas de Fiagro",
    }.get(classe, "ativos")
    return (
        f"{_qty(quantidade)} {unidade} de {ticker} ({rotulo}), "
        f"custo médio de aquisição {_brl(preco_medio)}, "
        f"custo total {_brl(custo_total)}, "
        f"posição em 31/12/{year}."
    )


def _bens_e_direitos(
    positions: dict[str, Position],
    *,
    year: int,
    rules: dict[str, Any],
    assets: dict[str, Any],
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
                "discriminacao": _discriminacao(
                    ticker=ticker,
                    classe=classe,
                    quantidade=pos.quantidade,
                    preco_medio=quantize_money(medio),
                    custo_total=total,
                    year=year,
                    rotulo=mapping["rotulo"],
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
                "discriminacao": item["discriminacao"],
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
    bens = _bens_e_direitos(report.posicoes, year=year, rules=rules, assets=assets)
    cripto_payload = None
    exterior_payload = None
    if cripto_file is not None:
        from irpf_local.cripto import assess_cripto_path

        cripto_payload = assess_cripto_path(cripto_file, year=year)
        bens = _merge_extra_bens(bens, cripto_payload["bens_e_direitos"], ticker_key="ativo")
    if exterior_file is not None:
        from irpf_local.exterior import assess_exterior_path

        exterior_payload = assess_exterior_path(
            exterior_file,
            year=year,
            prejuizo_anterior=prejuizo_exterior_anterior,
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
    payload["texto"] = render_pgd_text(payload)
    payload["csv"] = render_pgd_csv(payload)
    return payload


def render_pgd_text(payload: dict[str, Any]) -> str:
    year = payload["ano_calendario"]
    lines = [
        f"Fichas PGD · IRPF {year}",
        "Cópia local para o programa da Receita Federal. Valores em reais.",
        "",
        "BENS E DIREITOS — situação em 31/12",
    ]
    if not payload["bens_e_direitos"]:
        lines.append("Nenhum bem com quantidade em 31/12.")
    for item in payload["bens_e_direitos"]:
        lines.append(
            f"Grupo {item['grupo']} Código {item['codigo']} · {item['ticker']} · "
            f"qtd {item['quantidade']} · custo médio {decimal_to_str(quantize_money(to_decimal(item['custo_medio'], name='custo_medio')))} · "
            f"situação {item['situacao_31_12']}"
        )
        lines.append(f"Discriminação: {item['discriminacao']}")
    lines.extend(["", "RENDIMENTOS ISENTOS E NÃO TRIBUTÁVEIS"])
    for item in payload["rendimentos_isentos"]:
        lines.append(f"Código {item['codigo']} · {item['descricao']}: {item['valor']}")
    lines.extend(["", "RENDIMENTOS SUJEITOS À TRIBUTAÇÃO EXCLUSIVA/DEFINITIVA"])
    for item in payload["rendimentos_exclusivos"]:
        lines.append(
            f"Código {item['codigo']} · {item['descricao']}: "
            f"bruto {item['valor_bruto']} · líquido {item['valor_liquido']} · IRRF {item['irrf']}"
        )
    lines.extend(["", "RENDA VARIÁVEL — mês a mês"])
    if not payload["renda_variavel"]:
        lines.append("Nenhuma operação de renda variável no ano.")
    for month in payload["renda_variavel"]:
        comuns = month["operacoes_comuns"]
        day = month["day_trade"]
        fii = month["fii_fiagro"]
        lines.append(
            f"{month['ano_mes']} · comuns {comuns['resultado']} "
            f"(prejuízo acum. {comuns['prejuizo_acumulado']}) · "
            f"day trade {day['resultado']} "
            f"(prejuízo acum. {day['prejuizo_acumulado']}) · "
            f"FII/Fiagro {fii['resultado']} "
            f"(prejuízo acum. {fii['prejuizo_acumulado']}) · "
            f"IRRF dedo-duro {month['irrf_dedo_duro']} · "
            f"DARF 6015 {month['darf_6015']}"
        )
    if payload.get("cripto"):
        lines.extend(["", "CRIPTOATIVOS — GANHO DE CAPITAL"])
        lines.append(
            f"Imposto anual {payload['cripto']['totais']['imposto_devido']} · "
            f"ganho isento {payload['cripto']['totais']['ganho_isento']}"
        )
    if payload.get("exterior"):
        lines.extend(["", "APLICAÇÕES NO EXTERIOR — LEI Nº 14.754/2023"])
        totais_ext = payload["exterior"]["totais"]
        lines.append(
            f"Base {totais_ext['base_calculo']} · imposto a pagar {totais_ext['imposto_a_pagar']} · "
            f"crédito exterior {totais_ext['credito_imposto_exterior']}"
        )
    alertas = payload["proventos"].get("alertas_art_6a") or []
    lines.extend(["", "LEI Nº 15.270/2025, ART. 6º-A — DIVIDENDOS POR PAGADOR"])
    if not alertas:
        lines.append("Nenhum pagador ultrapassou R$ 50.000,00 em dividendos no mesmo mês.")
    for alerta in alertas:
        lines.append(
            f"{alerta['ano_mes']} · {alerta['pagador']} · "
            f"dividendos {alerta['dividendos']} · IRRF 10% estimado {alerta['irrf_art_6a']}"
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

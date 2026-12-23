"""Monthly DARF 6015 assessment: exemption cliff, buckets, IRRF, and R$ 10 accumulation."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path

from datetime import date

from irpf_local.b3_xlsx import merge_b3_files
from irpf_local.decimal_utils import ZERO, decimal_to_str, quantize_money, to_decimal
from irpf_local.ledger import B3Ledger, CorporateAction
from irpf_local.normalize import TradeEvent
from irpf_local.portfolio import MonthBucket, Position, build_monthly_results, load_posicao_inicial
from irpf_local.rules_loader import load_assets, load_rules


@dataclass
class DarfMonth:
    ano_mes: str
    vendas_acoes_swing: Decimal
    isencao_acoes: bool
    ganho_acoes_tributavel: Decimal
    ganho_acoes_isento: Decimal
    resultado_acoes_swing: Decimal
    resultado_operacoes_comuns: Decimal
    resultado_day_trade: Decimal
    resultado_fii_fiagro: Decimal
    prejuizo_compensado_comuns: Decimal
    prejuizo_compensado_day_trade: Decimal
    prejuizo_compensado_fii: Decimal
    base_comuns: Decimal
    base_day_trade: Decimal
    base_fii: Decimal
    imposto_comuns: Decimal
    imposto_day_trade: Decimal
    imposto_fii: Decimal
    imposto_bruto: Decimal
    irrf_swing: Decimal
    irrf_day_trade: Decimal
    irrf_utilizado: Decimal
    imposto_apos_irrf: Decimal
    darf_acumulado_anterior: Decimal
    darf_a_pagar: Decimal
    darf_acumulado_proximo: Decimal
    codigo: str
    prejuizo_acumulado_comuns: Decimal = ZERO
    prejuizo_acumulado_day_trade: Decimal = ZERO
    prejuizo_acumulado_fii: Decimal = ZERO
    legal_basis: list[str] = field(default_factory=list)


@dataclass
class DarfReport:
    meses: list[DarfMonth]
    posicoes: dict[str, Position]
    prejuizo_acumulado: dict[str, Decimal]
    irrf_saldo: Decimal
    darf_acumulado: Decimal
    eventos: int
    acoes_corporativas: int = 0
    proventos: int = 0
    ledger: B3Ledger | None = None


def _positive(value: Decimal) -> Decimal:
    return value if value > 0 else ZERO


def _loss(value: Decimal) -> Decimal:
    return -value if value < 0 else ZERO


def assess_months(
    months: list[MonthBucket],
    *,
    rules: dict | None = None,
) -> tuple[list[DarfMonth], dict[str, Decimal], Decimal, Decimal]:
    rules = rules or load_rules()
    limite = to_decimal(rules["isencao_acoes_vista"]["limite_vendas_mensal"])
    aliq_comuns = to_decimal(rules["aliquotas"]["operacoes_comuns"])
    aliq_dt = to_decimal(rules["aliquotas"]["day_trade"])
    aliq_fii = to_decimal(rules["aliquotas"]["fii_fiagro"])
    minimo = to_decimal(rules["darf"]["valor_minimo"])
    codigo = str(rules["darf"]["codigo"])
    irrf_dispense = to_decimal(rules["irrf"]["swing_dispensa_mensal"])

    prejuizo = {
        "operacoes_comuns": ZERO,
        "day_trade": ZERO,
        "fii_fiagro": ZERO,
    }
    irrf_saldo = ZERO
    darf_acumulado = ZERO
    assessed: list[DarfMonth] = []

    for month in months:
        isento = month.vendas_acoes_swing <= limite
        resultado_comuns = month.resultado_operacoes_comuns
        ganho_acoes = month.resultado_acoes_swing
        if isento and ganho_acoes > 0:
            # Exempt stock gains leave the common-operation result; losses stay compensable.
            resultado_comuns = resultado_comuns - ganho_acoes
            ganho_acoes_tributavel = ZERO
            ganho_acoes_isento = ganho_acoes
        else:
            ganho_acoes_tributavel = ganho_acoes if ganho_acoes > 0 else ZERO
            ganho_acoes_isento = ZERO

        def compensate(bucket: str, resultado: Decimal) -> tuple[Decimal, Decimal]:
            if resultado < 0:
                prejuizo[bucket] += -resultado
                return ZERO, ZERO
            used = prejuizo[bucket] if prejuizo[bucket] <= resultado else resultado
            prejuizo[bucket] -= used
            return resultado - used, used

        base_comuns, used_comuns = compensate("operacoes_comuns", resultado_comuns)
        base_dt, used_dt = compensate("day_trade", month.resultado_day_trade)
        base_fii, used_fii = compensate("fii_fiagro", month.resultado_fii_fiagro)

        imposto_comuns = quantize_money(base_comuns * aliq_comuns)
        imposto_dt = quantize_money(base_dt * aliq_dt)
        imposto_fii = quantize_money(base_fii * aliq_fii)
        imposto_bruto = imposto_comuns + imposto_dt + imposto_fii

        irrf_swing = month.irrf_swing if month.irrf_swing > irrf_dispense else ZERO
        irrf_dt = month.irrf_day_trade
        irrf_mes = irrf_swing + irrf_dt
        irrf_disponivel = irrf_saldo + irrf_mes
        irrf_utilizado = irrf_disponivel if irrf_disponivel <= imposto_bruto else imposto_bruto
        irrf_saldo = irrf_disponivel - irrf_utilizado
        imposto_apos = imposto_bruto - irrf_utilizado

        acumulado_anterior = darf_acumulado
        candidato = darf_acumulado + imposto_apos
        if candidato >= minimo:
            darf_pagar = candidato
            darf_acumulado = ZERO
        else:
            darf_pagar = ZERO
            darf_acumulado = candidato

        assessed.append(
            DarfMonth(
                ano_mes=month.ano_mes,
                vendas_acoes_swing=month.vendas_acoes_swing,
                isencao_acoes=isento,
                ganho_acoes_tributavel=quantize_money(ganho_acoes_tributavel),
                ganho_acoes_isento=quantize_money(ganho_acoes_isento),
                resultado_acoes_swing=month.resultado_acoes_swing,
                resultado_operacoes_comuns=month.resultado_operacoes_comuns,
                resultado_day_trade=month.resultado_day_trade,
                resultado_fii_fiagro=month.resultado_fii_fiagro,
                prejuizo_compensado_comuns=quantize_money(used_comuns),
                prejuizo_compensado_day_trade=quantize_money(used_dt),
                prejuizo_compensado_fii=quantize_money(used_fii),
                base_comuns=quantize_money(base_comuns),
                base_day_trade=quantize_money(base_dt),
                base_fii=quantize_money(base_fii),
                imposto_comuns=imposto_comuns,
                imposto_day_trade=imposto_dt,
                imposto_fii=imposto_fii,
                imposto_bruto=imposto_bruto,
                irrf_swing=irrf_swing,
                irrf_day_trade=irrf_dt,
                irrf_utilizado=quantize_money(irrf_utilizado),
                imposto_apos_irrf=quantize_money(imposto_apos),
                darf_acumulado_anterior=quantize_money(acumulado_anterior),
                darf_a_pagar=quantize_money(darf_pagar),
                darf_acumulado_proximo=quantize_money(darf_acumulado),
                codigo=codigo,
                prejuizo_acumulado_comuns=quantize_money(prejuizo["operacoes_comuns"]),
                prejuizo_acumulado_day_trade=quantize_money(prejuizo["day_trade"]),
                prejuizo_acumulado_fii=quantize_money(prejuizo["fii_fiagro"]),
                legal_basis=list(rules["darf"]["legal_basis"])
                + list(rules["isencao_acoes_vista"]["legal_basis"]),
            )
        )

    return assessed, prejuizo, irrf_saldo, darf_acumulado


def run_b3(
    paths: list[Path],
    *,
    posicao_inicial: Path | None = None,
    until: date | None = None,
    ledger: B3Ledger | None = None,
) -> DarfReport:
    rules = load_rules()
    assets = load_assets()
    loaded = ledger if ledger is not None else merge_b3_files(paths)
    if until is not None:
        loaded = loaded.filter_until(until)
    events: list[TradeEvent] = loaded.trades
    actions: list[CorporateAction] = loaded.acoes_corporativas
    opening = load_posicao_inicial(posicao_inicial)
    months, positions = build_monthly_results(
        events,
        posicao_inicial=opening,
        rules=rules,
        assets=assets,
        acoes_corporativas=actions,
        until=until,
    )
    assessed, prejuizo, irrf_saldo, darf_acumulado = assess_months(months, rules=rules)
    return DarfReport(
        meses=assessed,
        posicoes=positions,
        prejuizo_acumulado=prejuizo,
        irrf_saldo=irrf_saldo,
        darf_acumulado=darf_acumulado,
        eventos=len(events),
        acoes_corporativas=len(actions),
        proventos=len(loaded.proventos),
        ledger=loaded,
    )


def report_to_dict(report: DarfReport) -> dict:
    def pos_dict(positions: dict[str, Position]) -> dict:
        out = {}
        for ticker, pos in sorted(positions.items()):
            if pos.quantidade == 0:
                continue
            out[ticker] = {
                "quantidade": decimal_to_str(pos.quantidade),
                "custo_total": decimal_to_str(quantize_money(pos.custo_total)),
                "preco_medio": decimal_to_str(pos.preco_medio),
            }
        return out

    meses = []
    for month in report.meses:
        meses.append(
            {
                "ano_mes": month.ano_mes,
                "codigo_darf": month.codigo,
                "vendas_acoes_swing": decimal_to_str(month.vendas_acoes_swing),
                "isencao_acoes": month.isencao_acoes,
                "ganho_acoes_tributavel": decimal_to_str(month.ganho_acoes_tributavel),
                "ganho_acoes_isento": decimal_to_str(month.ganho_acoes_isento),
                "resultado_acoes_swing": decimal_to_str(month.resultado_acoes_swing),
                "resultado_operacoes_comuns": decimal_to_str(month.resultado_operacoes_comuns),
                "resultado_day_trade": decimal_to_str(month.resultado_day_trade),
                "resultado_fii_fiagro": decimal_to_str(month.resultado_fii_fiagro),
                "base_comuns": decimal_to_str(month.base_comuns),
                "base_day_trade": decimal_to_str(month.base_day_trade),
                "base_fii": decimal_to_str(month.base_fii),
                "imposto_bruto": decimal_to_str(month.imposto_bruto),
                "irrf_utilizado": decimal_to_str(month.irrf_utilizado),
                "imposto_apos_irrf": decimal_to_str(month.imposto_apos_irrf),
                "darf_a_pagar": decimal_to_str(month.darf_a_pagar),
                "darf_acumulado_proximo": decimal_to_str(month.darf_acumulado_proximo),
                "prejuizo_acumulado_comuns": decimal_to_str(month.prejuizo_acumulado_comuns),
                "prejuizo_acumulado_day_trade": decimal_to_str(month.prejuizo_acumulado_day_trade),
                "prejuizo_acumulado_fii": decimal_to_str(month.prejuizo_acumulado_fii),
                "irrf_swing": decimal_to_str(month.irrf_swing),
                "irrf_day_trade": decimal_to_str(month.irrf_day_trade),
                "legal_basis": month.legal_basis,
            }
        )
    return {
        "eventos": report.eventos,
        "acoes_corporativas": report.acoes_corporativas,
        "proventos": report.proventos,
        "meses": meses,
        "posicoes": pos_dict(report.posicoes),
        "prejuizo_acumulado": {
            key: decimal_to_str(quantize_money(value))
            for key, value in report.prejuizo_acumulado.items()
        },
        "irrf_saldo": decimal_to_str(quantize_money(report.irrf_saldo)),
        "darf_acumulado": decimal_to_str(quantize_money(report.darf_acumulado)),
    }

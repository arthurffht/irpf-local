"""Annual Completa vs Simplificada adjustment with Decimal arithmetic."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from irpf_local.decimal_utils import ZERO, decimal_to_str, quantize_money, to_decimal
from irpf_local.lei_15270 import imposto_tabela, reducao_anual
from irpf_local.rules_loader import load_rules

DISCLAIMER = (
    "Estimativa independente do ajuste anual. "
    "Não substitui profissional habilitado nos termos do Decreto-Lei nº 9.295/1946."
)


def _money(value: Any, *, name: str) -> Decimal:
    if value in (None, ""):
        return ZERO
    amount = to_decimal(value, name=name)
    if amount < 0:
        raise ValueError(f"{name} must not be negative")
    return quantize_money(amount)


def _rate(tax: Decimal, base: Decimal) -> Decimal:
    if base <= 0:
        return ZERO
    return (tax / base).quantize(Decimal("0.0001"))


def _educacao_itens(
    despesas: Any,
    *,
    pessoas: int,
    teto: Decimal,
) -> tuple[list[dict[str, str]], Decimal, Decimal, list[str]]:
    avisos: list[str] = []
    itens: list[dict[str, str]] = []
    if despesas in (None, "", []):
        return itens, ZERO, ZERO, avisos
    valores: list[tuple[str, Decimal]] = []
    if isinstance(despesas, list):
        for index, item in enumerate(despesas, start=1):
            if isinstance(item, dict):
                pessoa = str(item.get("pessoa") or f"pessoa_{index}")
                valor = _money(item.get("valor"), name=f"educacao.{pessoa}")
            else:
                pessoa = f"pessoa_{index}"
                valor = _money(item, name=f"educacao[{index}]")
            valores.append((pessoa, valor))
    else:
        total = _money(despesas, name="despesas_educacao")
        count = pessoas if pessoas > 0 else 1
        share = quantize_money(total / Decimal(count))
        allocated = ZERO
        for index in range(count):
            pessoa = "titular" if index == 0 else f"dependente_{index}"
            valor = share if index < count - 1 else quantize_money(total - allocated)
            allocated += valor
            valores.append((pessoa, valor))
    informado = ZERO
    dedutivel = ZERO
    excesso = ZERO
    for pessoa, valor in valores:
        informado += valor
        usado = valor if valor <= teto else teto
        sobra = valor - usado
        dedutivel += usado
        excesso += sobra
        itens.append(
            {
                "pessoa": pessoa,
                "informado": decimal_to_str(valor),
                "dedutivel": decimal_to_str(usado),
                "excesso": decimal_to_str(sobra),
                "teto": decimal_to_str(teto),
            }
        )
        if sobra > 0:
            avisos.append(
                f"Educação de {pessoa}: informado {decimal_to_str(valor)}, "
                f"teto {decimal_to_str(teto)}, excesso não dedutível {decimal_to_str(sobra)}."
            )
    return itens, informado, dedutivel, avisos


def _modelo(
    *,
    nome: str,
    renda: Decimal,
    deducao: Decimal,
    irrf: Decimal,
    rules: dict[str, Any],
) -> dict[str, Any]:
    if deducao > renda:
        deducao = renda
    base = quantize_money(renda - deducao)
    imposto_bruto = imposto_tabela(base, rules["tabela_progressiva_anual"])
    reducao = reducao_anual(renda, imposto_bruto, rules)
    imposto = quantize_money(imposto_bruto - reducao)
    saldo = quantize_money(imposto - irrf)
    pagar = saldo if saldo > 0 else ZERO
    restituir = -saldo if saldo < 0 else ZERO
    return {
        "modelo": nome,
        "renda_tributavel": decimal_to_str(renda),
        "deducao": decimal_to_str(quantize_money(deducao)),
        "base_calculo": decimal_to_str(base),
        "imposto_tabela": decimal_to_str(imposto_bruto),
        "reducao_art_11a": decimal_to_str(reducao),
        "imposto_devido": decimal_to_str(imposto),
        "irrf_e_carne_leao": decimal_to_str(irrf),
        "imposto_a_pagar": decimal_to_str(pagar),
        "imposto_a_restituir": decimal_to_str(restituir),
        "aliquota_efetiva": decimal_to_str(_rate(imposto, renda)),
    }


def comparar_modelos(
    *,
    renda_tributavel_anual: Any,
    dependentes: Any = 0,
    despesas_medicas: Any = 0,
    despesas_educacao: Any = None,
    pessoas_educacao: Any = 1,
    inss: Any = 0,
    pgbl: Any = 0,
    pensao_alimenticia: Any = 0,
    livro_caixa: Any = 0,
    irrf_retido: Any = 0,
    carne_leao: Any = 0,
    rules: dict[str, Any] | None = None,
) -> dict[str, Any]:
    rules = rules or load_rules()
    renda = _money(renda_tributavel_anual, name="renda_tributavel_anual")
    n_dep = int(dependentes or 0)
    if n_dep < 0:
        raise ValueError("dependentes must not be negative")
    medicas = _money(despesas_medicas, name="despesas_medicas")
    previdencia = _money(inss, name="inss")
    pgbl_informado = _money(pgbl, name="pgbl")
    pensao = _money(pensao_alimenticia, name="pensao_alimenticia")
    livro = _money(livro_caixa, name="livro_caixa")
    irrf = quantize_money(
        _money(irrf_retido, name="irrf_retido") + _money(carne_leao, name="carne_leao")
    )
    pessoas = int(pessoas_educacao or 1)
    if pessoas < 1:
        pessoas = 1

    caps = rules["deducoes_legais"]
    teto_educacao = to_decimal(caps["educacao_anual_por_pessoa"])
    por_dependente = to_decimal(caps["dependente_anual"])
    teto_pgbl = quantize_money(renda * to_decimal(caps["pgbl_limite_renda"]))
    educacao_itens, educacao_informada, educacao_dedutivel, avisos = _educacao_itens(
        despesas_educacao,
        pessoas=pessoas,
        teto=teto_educacao,
    )
    pgbl_dedutivel = pgbl_informado if pgbl_informado <= teto_pgbl else teto_pgbl
    pgbl_excesso = quantize_money(pgbl_informado - pgbl_dedutivel)
    if pgbl_excesso > 0:
        avisos.append(
            f"PGBL: informado {decimal_to_str(pgbl_informado)}, "
            f"teto de 12% {decimal_to_str(teto_pgbl)}, "
            f"excesso não dedutível {decimal_to_str(pgbl_excesso)}."
        )
    if livro > renda:
        avisos.append("Livro-caixa limitado à renda tributável anual informada.")
        livro = renda
    dependentes_valor = quantize_money(por_dependente * Decimal(n_dep))
    completa_bruta = quantize_money(
        dependentes_valor
        + medicas
        + educacao_dedutivel
        + previdencia
        + pgbl_dedutivel
        + pensao
        + livro
    )
    limite_simplificado = to_decimal(rules["desconto_simplificado"]["anual"])
    simplificado = quantize_money(renda * to_decimal("0.20"))
    if simplificado > limite_simplificado:
        simplificado = limite_simplificado
    if simplificado > renda:
        simplificado = renda

    completa = _modelo(
        nome="completa",
        renda=renda,
        deducao=completa_bruta,
        irrf=irrf,
        rules=rules,
    )
    simplificada = _modelo(
        nome="simplificada",
        renda=renda,
        deducao=simplificado,
        irrf=irrf,
        rules=rules,
    )
    imposto_completa = to_decimal(completa["imposto_devido"])
    imposto_simplificada = to_decimal(simplificada["imposto_devido"])
    if imposto_completa < imposto_simplificada:
        recomendado = "completa"
        economia = imposto_simplificada - imposto_completa
    elif imposto_simplificada < imposto_completa:
        recomendado = "simplificada"
        economia = imposto_completa - imposto_simplificada
    else:
        recomendado = "empate"
        economia = ZERO

    return {
        "ano_calendario": 2026,
        "renda_tributavel_anual": decimal_to_str(renda),
        "irrf_e_carne_leao": decimal_to_str(irrf),
        "deducoes": {
            "dependentes": n_dep,
            "dependentes_valor": decimal_to_str(dependentes_valor),
            "despesas_medicas": decimal_to_str(medicas),
            "educacao_informada": decimal_to_str(educacao_informada),
            "educacao_dedutivel": decimal_to_str(educacao_dedutivel),
            "educacao_por_pessoa": educacao_itens,
            "inss": decimal_to_str(previdencia),
            "pgbl_informado": decimal_to_str(pgbl_informado),
            "pgbl_teto": decimal_to_str(teto_pgbl),
            "pgbl_dedutivel": decimal_to_str(pgbl_dedutivel),
            "pgbl_excesso": decimal_to_str(pgbl_excesso),
            "pensao_alimenticia": decimal_to_str(pensao),
            "livro_caixa": decimal_to_str(livro),
            "total_completa": decimal_to_str(
                completa_bruta if completa_bruta <= renda else renda
            ),
            "desconto_simplificado": decimal_to_str(simplificado),
            "teto_simplificado": decimal_to_str(limite_simplificado),
        },
        "completa": completa,
        "simplificada": simplificada,
        "recomendacao": {
            "modelo": recomendado,
            "economia": decimal_to_str(quantize_money(economia)),
            "texto": (
                f"O modelo {recomendado} resulta em imposto menor, "
                f"com economia de R$ {decimal_to_str(quantize_money(economia))}."
                if recomendado != "empate"
                else "Os dois modelos resultam no mesmo imposto devido."
            ),
        },
        "avisos": avisos,
        "legal_basis": (
            list(rules["desconto_simplificado"]["legal_basis"])
            + list(rules["deducoes_legais"]["legal_basis"])
            + list(rules["lei_15270"]["art_11a"]["legal_basis"])
        ),
        "disclaimer": DISCLAIMER,
    }


def render_deducoes_text(payload: dict[str, Any]) -> str:
    rec = payload["recomendacao"]
    lines = [
        "Ajuste anual 2026 · Completa vs Simplificada",
        f"Renda tributável: {payload['renda_tributavel_anual']}",
        f"IRRF + carnê-leão: {payload['irrf_e_carne_leao']}",
        "",
        "SIMPLIFICADA",
        f"  desconto: {payload['simplificada']['deducao']}",
        f"  base: {payload['simplificada']['base_calculo']}",
        f"  imposto tabela: {payload['simplificada']['imposto_tabela']}",
        f"  redução art. 11-A: {payload['simplificada']['reducao_art_11a']}",
        f"  imposto devido: {payload['simplificada']['imposto_devido']}",
        f"  a pagar: {payload['simplificada']['imposto_a_pagar']}",
        f"  a restituir: {payload['simplificada']['imposto_a_restituir']}",
        f"  alíquota efetiva: {payload['simplificada']['aliquota_efetiva']}",
        "",
        "COMPLETA",
        f"  deduções: {payload['completa']['deducao']}",
        f"  base: {payload['completa']['base_calculo']}",
        f"  imposto tabela: {payload['completa']['imposto_tabela']}",
        f"  redução art. 11-A: {payload['completa']['reducao_art_11a']}",
        f"  imposto devido: {payload['completa']['imposto_devido']}",
        f"  a pagar: {payload['completa']['imposto_a_pagar']}",
        f"  a restituir: {payload['completa']['imposto_a_restituir']}",
        f"  alíquota efetiva: {payload['completa']['aliquota_efetiva']}",
        "",
        rec["texto"],
    ]
    for aviso in payload["avisos"]:
        lines.append(f"Aviso: {aviso}")
    lines.extend(["", payload["disclaimer"]])
    return "\n".join(lines) + "\n"


DEMO_DEDUCOES = {
    "renda_tributavel_anual": "120000.00",
    "dependentes": 2,
    "despesas_medicas": "8000.00",
    "despesas_educacao": [
        {"pessoa": "titular", "valor": "4000.00"},
        {"pessoa": "dependente_1", "valor": "2000.00"},
    ],
    "inss": "9600.00",
    "pgbl": "15000.00",
    "pensao_alimenticia": "0.00",
    "livro_caixa": "0.00",
    "irrf_retido": "10000.00",
    "carne_leao": "0.00",
}


def demo_deducoes() -> dict[str, Any]:
    payload = comparar_modelos(**DEMO_DEDUCOES)
    payload["origem"] = "demo-zero-pii"
    payload["aviso"] = (
        "Caderno demonstrativo sintético. Nomes, rendas e despesas são fictícios."
    )
    return payload

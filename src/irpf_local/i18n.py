"""Portuguese and English text for human-readable output.

Portuguese is the canonical language of the engine and of every JSON contract.
English is opt-in through a ``lang`` argument. Only prose is translated: keys,
codes, and money fields are identical in both languages.
"""

from __future__ import annotations

import re
from decimal import Decimal
from typing import Any, Callable

from irpf_local.decimal_utils import quantize_money, to_decimal

PT = "pt-BR"
EN = "en"
LANGUAGES = (PT, EN)
DEFAULT_LANG = PT


def parse_lang(value: Any) -> str | None:
    """Return a supported language for a BCP 47-like tag, or None."""
    text = str(value or "").strip().lower().replace("_", "-")
    primary = text.split("-", 1)[0]
    if primary == "en":
        return EN
    if primary == "pt":
        return PT
    return None


def normalize_lang(value: Any, default: str = DEFAULT_LANG) -> str:
    return parse_lang(value) or default


def _separators(lang: str) -> tuple[str, str]:
    return (",", ".") if lang == EN else (".", ",")


def format_amount(value: Any, lang: str = DEFAULT_LANG) -> str:
    """Render a Decimal amount as ``1.234,56`` (pt-BR) or ``1,234.56`` (en)."""
    text = f"{quantize_money(to_decimal(value, name='valor')):.2f}"
    negative = text.startswith("-")
    whole, cents = text.lstrip("-").split(".")
    thousands, point = _separators(lang)
    grouped = f"{int(whole):,}".replace(",", thousands)
    return f"{'-' if negative else ''}{grouped}{point}{cents}"


def format_brl(value: Any, lang: str = DEFAULT_LANG) -> str:
    """Render a Decimal amount as ``R$ 1.234,56`` (pt-BR) or ``R$ 1,234.56`` (en)."""
    text = format_amount(value, lang)
    return f"-R$ {text[1:]}" if text.startswith("-") else f"R$ {text}"


def format_qty(value: Any, lang: str = DEFAULT_LANG) -> str:
    text = format(to_decimal(value, name="quantidade"), "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text.replace(".", _separators(lang)[1])


def format_percent(rate: Any, lang: str = DEFAULT_LANG) -> str:
    """Render a 0-1 rate as a percentage with two decimal places."""
    percent = quantize_money(to_decimal(rate, name="aliquota") * Decimal("100"))
    return f"{percent:.2f}".replace(".", _separators(lang)[1]) + "%"


# ---------------------------------------------------------------------------
# Fixed strings. Keys are the exact Portuguese text used by the engine and by
# rules/2026.json; tests fail when a citation has no English counterpart.
# ---------------------------------------------------------------------------

STATIC_EN: dict[str, str] = {
    # DARF
    "Lei nº 9.430/1996, art. 68, caput: vedada a utilização de DARF para pagamento de tributos de valor inferior a R$ 10,00.": "Law 9.430/1996, art. 68, main clause: a DARF payment slip may not be used for tax amounts below R$ 10.00.",
    "Lei nº 9.430/1996, art. 68, § 1º: o valor inferior a R$ 10,00 deve ser adicionado ao mesmo código de receita dos períodos subsequentes até atingir R$ 10,00 ou mais.": "Law 9.430/1996, art. 68, § 1: an amount below R$ 10.00 is added to the same revenue code in later periods until the total reaches R$ 10.00 or more.",
    "Receita Federal: o imposto mensal sobre ganhos líquidos em bolsa da pessoa física é recolhido no código 6015.": "Receita Federal (Brazil's tax authority): an individual's monthly tax on net exchange gains is paid under code 6015.",
    # Rates and withholding
    "Lei nº 11.033/2004, art. 2º, I: 20% no day trade.": "Law 11.033/2004, art. 2, I: 20% on day trades.",
    "Lei nº 11.033/2004, art. 2º, II: 15% nas demais hipóteses de ganho líquido em bolsa.": "Law 11.033/2004, art. 2, II: 15% on all other net gains on the exchange.",
    "Lei nº 8.668/1993, art. 18: ganhos na alienação de cotas de FII à alíquota de 20%.": "Law 8.668/1993, art. 18: gains on the sale of FII (real-estate fund) units are taxed at 20%.",
    "Lei nº 14.130/2021: Fiagro segue o regime dos FII para rendimentos e, na alienação em bolsa, o ganho líquido permanece fora da isenção de ações.": "Law 14.130/2021: Fiagro (agribusiness funds) follow the FII regime for income; net gains on exchange sales stay outside the stock exemption.",
    "Lei nº 11.033/2004, art. 2º, § 1º, IV: IRRF de 0,005% sobre o valor da alienação no mercado à vista (dedo-duro).": "Law 11.033/2004, art. 2, § 1, IV: 0.005% withholding on the value of cash-market sales (the reporting withholding known as \"dedo-duro\").",
    "Lei nº 11.033/2004, art. 2º, § 4º / IN RFB nº 1.585/2015, art. 63, § 4º: dispensada a retenção cujo valor mensal seja igual ou inferior a R$ 1,00.": "Law 11.033/2004, art. 2, § 4 / Normative Instruction RFB 1.585/2015, art. 63, § 4: no withholding when the monthly amount is R$ 1.00 or less.",
    "Lei nº 9.959/2000, art. 8º: IRRF de 1% sobre o rendimento positivo de day trade.": "Law 9.959/2000, art. 8: 1% withholding on positive day-trade income.",
    "IN RFB nº 1.585/2015, art. 65: day trade é a operação iniciada e encerrada no mesmo dia, com o mesmo ativo, na mesma instituição intermediadora.": "Normative Instruction RFB 1.585/2015, art. 65: a day trade is opened and closed on the same day, in the same asset, through the same broker.",
    # Stock exemption
    "Lei nº 11.033/2004, art. 3º, I: isentos os ganhos líquidos de pessoa física no mercado à vista de ações quando o valor das alienações no mês for igual ou inferior a R$ 20.000,00.": "Law 11.033/2004, art. 3, I: an individual's net gains on cash-market stocks are exempt when total sales in the month are R$ 20,000.00 or less.",
    "IN RFB nº 1.585/2015, art. 59, § 2º: a isenção não se aplica a day trade, ETF de ações, nem a exercício de opções ou liquidação de termo.": "Normative Instruction RFB 1.585/2015, art. 59, § 2: the exemption does not cover day trades, equity ETFs, option exercises, or forward settlements.",
    "O limite é um cliff: R$ 20.000,00 permanece isento; R$ 20.000,01 torna tributável o ganho líquido do mês nessas ações.": "The limit is a cliff: R$ 20,000.00 stays exempt; R$ 20,000.01 makes the month's entire net gain on those stocks taxable.",
    # Loss buckets and average cost
    "Lei nº 9.959/2000, art. 8º, § 6º e IN RFB nº 1.585/2015, art. 64: perdas de operações comuns não compensam ganhos de day trade.": "Law 9.959/2000, art. 8, § 6 and Normative Instruction RFB 1.585/2015, art. 64: regular-trade losses do not offset day-trade gains.",
    "Lei nº 9.959/2000, art. 8º, § 6º: perdas de day trade somente compensam rendimentos de operações da mesma espécie.": "Law 9.959/2000, art. 8, § 6: day-trade losses offset only day-trade income.",
    "Lei nº 8.668/1993, art. 18 e IN RFB nº 1.585/2015, art. 37: ganhos de FII são tributados a 20% e apurados em separado das ações isentas.": "Law 8.668/1993, art. 18 and Normative Instruction RFB 1.585/2015, art. 37: FII gains are taxed at 20% and assessed separately from exempt stocks.",
    "Fiagro negociado em bolsa segue apuração isolada neste programa (bucket fii_fiagro).": "Exchange-traded Fiagro units are assessed in their own bucket in this program (fii_fiagro).",
    "IN RFB nº 1.585/2015, art. 58: no mercado à vista, o custo de aquisição é a média ponderada dos custos unitários.": "Normative Instruction RFB 1.585/2015, art. 58: in the cash market, acquisition cost is the weighted average of unit costs.",
    "Despesas de compra somam-se ao custo; despesas de venda reduzem o valor de alienação.": "Purchase expenses are added to cost; sale expenses reduce the sale value.",
    "IN RFB nº 1.585/2015, art. 58: o custo de aquisição é a média ponderada; venda sem posição costuma indicar falta de posição inicial ou evento corporativo.": "Normative Instruction RFB 1.585/2015, art. 58: acquisition cost is the weighted average; a sale without a position usually means a missing opening position or corporate action.",
    # Interest on equity
    "Lei nº 9.249/1995, art. 9º, § 2º: os juros sobre o capital próprio ficam sujeitos à incidência do imposto de renda na fonte à alíquota de 15%.": "Law 9.249/1995, art. 9, § 2: interest on equity (JCP) is subject to 15% income tax withheld at source.",
    "Lei nº 9.249/1995, art. 9º, § 3º: o imposto retido considera-se tributação exclusiva na declaração da pessoa física.": "Law 9.249/1995, art. 9, § 3: the tax withheld is final in the individual's annual return.",
    # PGD labels
    "Ações (inclusive as provenientes de linha telefônica)": "Stocks (including shares that came with a telephone line)",
    "Ativos negociados em bolsa no Brasil (BDRs, opções e outros)": "Assets traded on the Brazilian exchange (BDRs, options, and others)",
    "Fundos de Investimento Imobiliário": "Real-estate investment funds (FII)",
    "Demais fundos de índice de mercado (ETFs)": "Other market index funds (ETFs)",
    "Demais fundos (Fiagro)": "Other funds (Fiagro, agribusiness)",
    "Criptoativo Bitcoin (BTC)": "Bitcoin (BTC)",
    "Criptoativos conhecidos como altcoins": "Altcoins",
    "Criptoativos conhecidos como stablecoins": "Stablecoins",
    "Outros criptoativos": "Other crypto assets",
    "Ações e aplicações financeiras no exterior": "Stocks and financial investments abroad",
    "Lucros e dividendos recebidos": "Profits and dividends received",
    "Ganhos líquidos em operações no mercado à vista de ações com vendas mensais até R$ 20.000,00": "Net gains on cash-market stocks in months with sales up to R$ 20,000.00",
    "Outros rendimentos isentos e não tributáveis (inclui rendimentos de FII/Fiagro isentos)": "Other exempt and non-taxable income (includes exempt FII/Fiagro income)",
    "Juros sobre capital próprio": "Interest on equity (JCP)",
    "Ganhos de capital na alienação de criptoativos com vendas mensais até R$ 35.000,00": "Capital gains on crypto assets in months with sales up to R$ 35,000.00",
    "Receita Federal, Programa Gerador da Declaração (PGD) IRPF: ficha Bens e Direitos, grupos 03, 04 e 07.": "Receita Federal, PGD (IRPF desktop filing app): Assets and Rights form, groups 03, 04, and 07.",
    "Receita Federal, PGD IRPF: ficha Rendimentos Isentos e Não Tributáveis, códigos 09, 20 e 26.": "Receita Federal, PGD: Exempt and Non-Taxable Income form, codes 09, 20, and 26.",
    "Receita Federal, PGD IRPF: ficha Rendimentos Sujeitos à Tributação Exclusiva/Definitiva, código 10.": "Receita Federal, PGD: Income Subject to Exclusive/Final Taxation form, code 10.",
    "Lei nº 11.033/2004, art. 3º, I: ganhos líquidos isentos no mercado à vista de ações até o limite mensal de alienações.": "Law 11.033/2004, art. 3, I: exempt net gains on cash-market stocks up to the monthly sales limit.",
    "Lei nº 11.033/2004, art. 3º, III: rendimentos distribuídos por FII, nas condições legais, são isentos para pessoa física.": "Law 11.033/2004, art. 3, III: income distributed by FII is exempt for individuals when the statutory conditions are met.",
    "Receita Federal, PGD IRPF: ficha Bens e Direitos, grupo 08 — Criptoativos, códigos 01 (BTC), 02 (altcoins), 03 (stablecoins) e 99 (outros).": "Receita Federal, PGD: Assets and Rights form, group 08 (crypto assets), codes 01 (BTC), 02 (altcoins), 03 (stablecoins), and 99 (other).",
    "Lei nº 14.754/2023: aplicações financeiras no exterior são declaradas pelo custo de aquisição em reais.": "Law 14.754/2023: financial investments abroad are declared at acquisition cost in Brazilian reais.",
    # Simplified discount and itemized deductions
    "Lei nº 15.191/2025 e tabelas da Receita Federal para 2026: desconto simplificado mensal de R$ 607,20.": "Law 15.191/2025 and the Receita Federal tables for 2026: monthly simplified discount of R$ 607.20.",
    "Lei nº 9.250/1995, art. 10, X, incluído pela Lei nº 15.270/2025: limite anual de R$ 17.640,00 a partir do ano-calendário de 2026.": "Law 9.250/1995, art. 10, X, added by Law 15.270/2025: annual cap of R$ 17,640.00 from calendar year 2026.",
    "Lei nº 9.250/1995, art. 10: o desconto simplificado substitui todas as deduções legais e corresponde a 20% dos rendimentos tributáveis, limitado ao teto anual da tabela vigente.": "Law 9.250/1995, art. 10: the simplified discount replaces every itemized deduction and equals 20% of taxable income, up to the annual cap in force.",
    "Lei nº 9.250/1995, art. 8º, II, a: despesas médicas e de saúde são dedutíveis sem teto legal, desde que comprovadas.": "Law 9.250/1995, art. 8, II, a: documented medical and health expenses are deductible with no statutory cap.",
    "Lei nº 9.250/1995, art. 8º, II, b: despesas com instrução do contribuinte e de seus dependentes, até o limite anual individual.": "Law 9.250/1995, art. 8, II, b: education expenses of the taxpayer and dependents, up to the annual cap per person.",
    "Lei nº 9.250/1995, art. 8º, II, c: dedução anual por dependente de R$ 2.275,08.": "Law 9.250/1995, art. 8, II, c: annual deduction of R$ 2,275.08 per dependent.",
    "Lei nº 9.250/1995, art. 8º, II, d: contribuições para a Previdência Social da União, dos Estados, do Distrito Federal e dos Municípios.": "Law 9.250/1995, art. 8, II, d: contributions to federal, state, Federal District, and municipal social security.",
    "Lei nº 9.250/1995, art. 8º, II, e, e Lei nº 9.532/1997, art. 11: contribuições a entidades de previdência privada (PGBL) até 12% do total dos rendimentos tributáveis.": "Law 9.250/1995, art. 8, II, e, and Law 9.532/1997, art. 11: private pension contributions (PGBL) up to 12% of total taxable income.",
    "Lei nº 9.250/1995, art. 8º, II, f: pensão alimentícia paga em face das normas do Direito de Família, quando em cumprimento de decisão judicial, acordo homologado judicialmente ou escritura pública.": "Law 9.250/1995, art. 8, II, f: alimony and child support paid under family law, by court order, court-approved settlement, or public deed.",
    "Lei nº 8.134/1990, art. 6º: livro-caixa do profissional autônomo, limitado à receita da atividade.": "Law 8.134/1990, art. 6: a self-employed professional's cash-book expenses, limited to the income of the activity.",
    # Capital gains and crypto
    "Lei nº 8.981/1995, art. 21, e Lei nº 13.259/2016: ganho de capital da pessoa física às alíquotas progressivas de 15%, 17,5%, 20% e 22,5%.": "Law 8.981/1995, art. 21, and Law 13.259/2016: an individual's capital gains are taxed at progressive rates of 15%, 17.5%, 20%, and 22.5%.",
    "IN RFB nº 1.888/2019: operações com criptoativos devem ser informadas; o ganho na alienação observa as regras de ganho de capital.": "Normative Instruction RFB 1.888/2019: crypto transactions must be reported; gains on disposal follow the capital-gains rules.",
    "Perguntas e Respostas IRPF da Receita Federal: alienações de criptoativos de pequeno valor, até R$ 35.000,00 no mês, são isentas; o limite é um cliff mensal sobre o total alienado.": "Receita Federal IRPF questions and answers: small crypto disposals, up to R$ 35,000.00 in the month, are exempt; the limit is a monthly cliff on total disposals.",
    "Receita Federal: o imposto sobre ganho de capital da pessoa física é recolhido no código 4600.": "Receita Federal: an individual's capital-gains tax is paid under code 4600.",
    # Foreign investments
    "Lei nº 14.754, de 12 de dezembro de 2023": "Law 14.754 of December 12, 2023",
    "Lei nº 14.754/2023, art. 2º: os rendimentos de aplicações financeiras no exterior da pessoa física residente ficam sujeitos à alíquota de 15% na declaração de ajuste anual.": "Law 14.754/2023, art. 2: a resident individual's income from financial investments abroad is taxed at 15% in the annual return.",
    "Lei nº 14.754/2023, art. 3º: o custo de aquisição e os rendimentos são apurados em reais pela cotação de fechamento da moeda divulgada pelo Banco Central (PTAX) na data do fato.": "Law 14.754/2023, art. 3: acquisition cost and income are measured in reais at the Central Bank closing rate (PTAX) on the date of the event.",
    "Lei nº 14.754/2023, art. 4º: o imposto pago no exterior sobre os mesmos rendimentos pode ser compensado até o limite do imposto brasileiro devido.": "Law 14.754/2023, art. 4: tax paid abroad on the same income may be credited up to the Brazilian tax due.",
    "Lei nº 14.754/2023, art. 9º: a perda em aplicações financeiras no exterior pode compensar ganhos e rendimentos da mesma natureza no ano-calendário; o saldo remanescente é transportado para anos seguintes.": "Law 14.754/2023, art. 9: losses on financial investments abroad may offset gains and income of the same kind in the calendar year; any balance is carried forward.",
    # Law 15.270/2025
    "Lei nº 15.270, de 26 de novembro de 2025": "Law 15.270 of November 26, 2025",
    "Lei nº 9.250/1995, art. 3º-A, incluído pela Lei nº 15.270/2025: redução mensal a partir de janeiro de 2026.": "Law 9.250/1995, art. 3-A, added by Law 15.270/2025: monthly reduction from January 2026.",
    "Até R$ 5.000,00: redução de até R$ 312,89, de modo que o imposto devido seja zero.": "Up to R$ 5,000.00: reduction of up to R$ 312.89, which brings the tax due to zero.",
    "De R$ 5.000,01 a R$ 7.350,00: R$ 978,62 − (0,133145 × rendimentos tributáveis mensais).": "From R$ 5,000.01 to R$ 7,350.00: R$ 978.62 − (0.133145 × monthly taxable income).",
    "Acima de R$ 7.350,00: nenhuma redução. A redução fica limitada ao imposto da tabela progressiva mensal.": "Above R$ 7,350.00: no reduction. The reduction is limited to the tax from the monthly progressive table.",
    "Lei nº 9.250/1995, art. 6º-A, incluído pela Lei nº 15.270/2025: lucros e dividendos pagos por uma mesma pessoa jurídica a uma mesma pessoa física residente, acima de R$ 50.000,00 no mês, sujeitam-se a IRRF de 10% sobre o total pago no mês.": "Law 9.250/1995, art. 6-A, added by Law 15.270/2025: profits and dividends paid by one company to one resident individual above R$ 50,000.00 in a month are subject to 10% withholding on the month's total.",
    "§ 1º: vedadas quaisquer deduções da base de cálculo.": "§ 1: no deductions from the tax base are allowed.",
    "§ 3º: não se aplica a resultados apurados até 2025 nem a distribuição aprovada até 31/12/2025, nas condições legais.": "§ 3: does not apply to profits earned up to 2025 or distributions approved by December 31, 2025, under the statutory conditions.",
    "Lei nº 9.250/1995, art. 11-A, incluído pela Lei nº 15.270/2025: redução anual a partir do exercício 2027, ano-calendário 2026.": "Law 9.250/1995, art. 11-A, added by Law 15.270/2025: annual reduction from filing year 2027, calendar year 2026.",
    "Até R$ 60.000,00: redução de até R$ 2.694,15, de modo que o imposto devido seja zero.": "Up to R$ 60,000.00: reduction of up to R$ 2,694.15, which brings the tax due to zero.",
    "De R$ 60.000,01 a R$ 88.200,00: R$ 8.429,73 − (0,095575 × rendimentos tributáveis anuais).": "From R$ 60,000.01 to R$ 88,200.00: R$ 8,429.73 − (0.095575 × annual taxable income).",
    "Acima de R$ 88.200,00: nenhuma redução. A redução fica limitada ao imposto da tabela progressiva anual.": "Above R$ 88,200.00: no reduction. The reduction is limited to the tax from the annual progressive table.",
    "Lei nº 9.250/1995, art. 16-A, incluído pela Lei nº 15.270/2025: tributação mínima quando a soma dos rendimentos do ano-calendário superar R$ 600.000,00.": "Law 9.250/1995, art. 16-A, added by Law 15.270/2025: minimum tax when total income in the calendar year exceeds R$ 600,000.00.",
    "§ 2º, I: alíquota de 10% para rendimentos iguais ou superiores a R$ 1.200.000,00.": "§ 2, I: 10% rate for income of R$ 1,200,000.00 or more.",
    "§ 2º, II: entre R$ 600.000,00 e R$ 1.200.000,00, alíquota % = (REND/60.000) − 10.": "§ 2, II: between R$ 600,000.00 and R$ 1,200,000.00, rate % = (INCOME/60,000) − 10.",
    "§ 3º: do imposto mínimo deduzem-se o IR da declaração, o IRRF sobre rendimentos da base mínima e demais valores legais; se negativo, o devido é zero.": "§ 3: the minimum tax is reduced by the income tax in the return, the withholding on income in the minimum base, and other statutory amounts; if negative, nothing is due.",
    "§ 5º: deduz-se também o IRRF antecipado nos termos do art. 6º-A.": "§ 5: the withholding paid in advance under art. 6-A is also deducted.",
    "O redutor do art. 16-B depende das demonstrações da pessoa jurídica e não é calculado automaticamente nesta versão.": "The art. 16-B reducer depends on the company's financial statements and is not calculated automatically in this version.",
    "Lei nº 9.250/1995, art. 16-B: o redutor depende da alíquota efetiva da pessoa jurídica e de demonstrações financeiras.": "Law 9.250/1995, art. 16-B: the reducer depends on the company's effective rate and financial statements.",
    "Lei nº 15.191/2025; tabela progressiva mensal da Receita Federal para 2026.": "Law 15.191/2025; Receita Federal monthly progressive table for 2026.",
    "Tabela progressiva anual da Receita Federal, exercício 2027 / ano-calendário 2026.": "Receita Federal annual progressive table, filing year 2027 / calendar year 2026.",
    # Simulator notes
    "Simulação padrão pelo desconto simplificado mensal de 2026.": "Default simulation with the 2026 monthly simplified discount.",
    "Renda anual estimada como 12 × renda mensal, por falta de --renda-anual.": "Annual income estimated as 12 × monthly income because no annual figure was given.",
    "20% da renda tributável, limitado a R$ 17.640,00.": "20% of taxable income, capped at R$ 17,640.00.",
    "A simulação assume um único pagador pessoa jurídica no mês.": "The simulation assumes a single corporate payer in the month.",
    "Base simplificada: renda anual tributável + 12 × dividendos mensais. Exclusões do § 1º não são aplicadas automaticamente.": "Simplified base: annual taxable income + 12 × monthly dividends. The § 1 exclusions are not applied automatically.",
    # Short citations used by the audit
    "Lei nº 9.430/1996, art. 68": "Law 9.430/1996, art. 68",
    "Lei nº 11.033/2004, art. 3º": "Law 11.033/2004, art. 3",
    "Lei nº 15.270/2025, arts. 6º-A e 16-A": "Law 15.270/2025, arts. 6-A and 16-A",
    "Lei nº 9.250/1995, art. 8º": "Law 9.250/1995, art. 8",
    "Lei nº 14.754/2023": "Law 14.754/2023",
    "IN RFB nº 1.888/2019": "Normative Instruction RFB 1.888/2019",
    # Rules reference titles
    "art. 3º-A": "art. 3-A · monthly reduction",
    "art. 6º-A": "art. 6-A · dividend withholding",
    "art. 11-A": "art. 11-A · annual reduction",
    "art. 16-A": "art. 16-A · minimum tax",
    "DARF 6015": "DARF 6015 (monthly variable-income tax slip)",
    "Isenção mensal de ações": "Monthly stock-sale exemption",
    "Alíquotas": "Tax rates",
    "IRRF": "IRRF (tax withheld at source)",
    "Deduções legais": "Itemized deductions",
    "Criptoativos": "Crypto assets",
    "As regras de 2026 viajam dentro do pacote instalado. Para conferir a versão e as instruções de atualização, execute irpf-local update. A consulta pela rede só ocorre com irpf-local update --check-online ou ao clicar em Verificar atualizações.": "The 2026 rules ship inside the installed package. To check the version and the update instructions, run irpf-local update. It goes online only with irpf-local update --check-online or when you click Check for updates.",
    # Disclaimers
    "Lista independente de risco de malha fina. Não substitui profissional habilitado nos termos do Decreto-Lei nº 9.295/1946.": "Independent checklist of Malha Fina (tax audit hold) risks. It does not replace a qualified professional under Decree-Law 9.295/1946.",
    "Estimativa independente. Não substitui profissional habilitado nos termos do Decreto-Lei nº 9.295/1946.": "Independent estimate. It does not replace a qualified professional under Decree-Law 9.295/1946.",
    "Estimativa independente do ajuste anual. Não substitui profissional habilitado nos termos do Decreto-Lei nº 9.295/1946.": "Independent estimate of the annual return. It does not replace a qualified professional under Decree-Law 9.295/1946.",
    "Estimativa independente de criptoativos custodiados no Brasil. Não substitui profissional habilitado nos termos do Decreto-Lei nº 9.295/1946.": "Independent estimate for crypto assets held in Brazilian custody. It does not replace a qualified professional under Decree-Law 9.295/1946.",
    "Estimativa independente da Lei nº 14.754/2023. A PTAX deve ser informada no arquivo; este programa não consulta o Banco Central. Não substitui profissional habilitado nos termos do Decreto-Lei nº 9.295/1946.": "Independent estimate under Law 14.754/2023. The PTAX rate must be in the file; this program does not query the Central Bank. It does not replace a qualified professional under Decree-Law 9.295/1946.",
    "Estimativa independente para conferência no PGD da Receita Federal. Não substitui profissional habilitado nos termos do Decreto-Lei nº 9.295/1946.": "Independent estimate for review in the PGD (Receita Federal desktop app). It does not replace a qualified professional under Decree-Law 9.295/1946.",
    "Simulação independente, sem valor de declaração oficial. Não substitui profissional habilitado nos termos do Decreto-Lei nº 9.295/1946.": "Independent simulation with no standing as an official return. It does not replace a qualified professional under Decree-Law 9.295/1946.",
    "Não substitui profissional habilitado nos termos do Decreto-Lei nº 9.295/1946.": "It does not replace a qualified professional under Decree-Law 9.295/1946.",
    # Demo notices
    "Carteira demonstrativa sintética. Códigos, datas e valores são fictícios.": "Synthetic demo portfolio. Trades, dates, and amounts are fictional.",
    "Caderno demonstrativo sintético. Nomes, rendas e despesas são fictícios.": "Synthetic demo household. Income and expenses are fictional.",
    "Carteira cripto demonstrativa sintética. Ativos e valores são fictícios.": "Synthetic crypto demo. Trades and amounts are fictional.",
    "Carteira exterior demonstrativa sintética. Códigos, PTAX e valores são fictícios.": "Synthetic foreign-holdings demo. Trades, PTAX rates, and amounts are fictional.",
    "Fichas demonstrativas com B3, criptoativos e exterior sintéticos.": "Demo forms with synthetic B3, crypto, and foreign holdings.",
    # Monthly status labels
    "Isento ≤ R$ 20k": "Exempt ≤ R$ 20k",
    "DARF a pagar": "DARF due",
    "Acumulado < R$ 10": "Carried < R$ 10",
    # Plain-text reports
    "Ajuste anual 2026 · Completa vs Simplificada": "2026 annual return · Itemized vs. Standard (Completa vs. Simplificada)",
    "Renda tributável": "Taxable income",
    "IRRF + carnê-leão": "Withholding + self-paid monthly tax",
    "SIMPLIFICADA": "STANDARD (SIMPLIFICADA)",
    "COMPLETA": "ITEMIZED (COMPLETA)",
    "desconto": "discount",
    "deduções": "deductions",
    "base": "base",
    "imposto tabela": "table tax",
    "redução art. 11-A": "art. 11-A reduction",
    "imposto devido": "tax due",
    "a pagar": "to pay",
    "a restituir": "refund",
    "alíquota efetiva": "effective rate",
    "Aviso": "Notice",
    "custódia no Brasil": "Brazilian custody",
    "Eventos lidos": "Events read",
    "vendas": "sales",
    "isenção": "exempt",
    "imposto": "tax",
    "Imposto anual": "Annual tax",
    "Bens e Direitos 31/12": "Assets and rights on December 31",
    "qtd": "qty",
    "situação": "balance",
    "Investimentos no exterior": "Investments abroad",
    "Ganhos": "Gains",
    "Perdas": "Losses",
    "Dividendos": "Dividends",
    "Base 15%": "15% base",
    "Imposto bruto": "Gross tax",
    "Crédito de imposto exterior": "Foreign-tax credit",
    "Imposto a pagar": "Tax to pay",
    "Prejuízo a transportar": "Loss carried forward",
    "Fichas PGD · IRPF": "PGD forms · IRPF",
    "Cópia local para o programa da Receita Federal. Valores em reais.": "Local copy for the PGD (Receita Federal desktop app). Amounts in Brazilian reais.",
    "BENS E DIREITOS — situação em 31/12": "ASSETS AND RIGHTS — balance on December 31",
    "Nenhum bem com quantidade em 31/12.": "No holdings on December 31.",
    "Grupo": "Group",
    "Código": "Code",
    "custo médio": "average cost",
    "Discriminação": "Description",
    "RENDIMENTOS ISENTOS E NÃO TRIBUTÁVEIS": "EXEMPT AND NON-TAXABLE INCOME",
    "RENDIMENTOS SUJEITOS À TRIBUTAÇÃO EXCLUSIVA/DEFINITIVA": "INCOME SUBJECT TO EXCLUSIVE/FINAL TAXATION",
    "bruto": "gross",
    "líquido": "net",
    "RENDA VARIÁVEL — mês a mês": "VARIABLE INCOME — month by month",
    "Nenhuma operação de renda variável no ano.": "No variable-income trades in the year.",
    "comuns": "regular",
    "prejuízo acum.": "loss balance",
    "IRRF dedo-duro": "reporting withholding",
    "CRIPTOATIVOS — GANHO DE CAPITAL": "CRYPTO ASSETS — CAPITAL GAINS",
    "ganho isento": "exempt gain",
    "APLICAÇÕES NO EXTERIOR — LEI Nº 14.754/2023": "INVESTMENTS ABROAD — LAW 14.754/2023",
    "imposto a pagar": "tax to pay",
    "crédito exterior": "foreign-tax credit",
    "LEI Nº 15.270/2025, ART. 6º-A — DIVIDENDOS POR PAGADOR": "LAW 15.270/2025, ART. 6-A — DIVIDENDS BY PAYER",
    "Nenhum pagador ultrapassou R$ 50.000,00 em dividendos no mesmo mês.": "No payer exceeded R$ 50,000.00 in dividends in a single month.",
    "dividendos": "dividends",
    "IRRF 10% estimado": "estimated 10% withholding",
    "Auditoria de malha fina": "Malha Fina check (tax audit hold)",
    "Achados": "Findings",
    "alta": "high",
    "média": "medium",
    "media": "medium",
    "Operações no dia": "Day trades",
    "info": "info",
    "Nenhum risco objetivo foi sinalizado com os dados informados.": "No objective risk was flagged with the data provided.",
    "Remediação": "Next step",
    # Dossier
    "Demonstração com dados fictícios.": "Demo with fictional data.",
    "Dossiê Fiscal": "Tax Dossier",
    "Caderno Fiscal · gerado neste computador · valores em reais (R$)": "Caderno Fiscal · generated on this computer · amounts in Brazilian reais (R$)",
    "Sem lançamentos.": "No entries.",
    "Completa vs Simplificada": "Itemized vs. Standard (Completa vs. Simplificada)",
    "Modelo": "Model",
    "Dedução": "Deduction",
    "Base de cálculo": "Tax base",
    "Imposto devido": "Tax due",
    "A pagar": "To pay",
    "A restituir": "Refund",
    "Alíquota efetiva": "Effective rate",
    "Simplificada": "Standard (Simplificada)",
    "Completa": "Itemized (Completa)",
    "B3 e DARF 6015": "B3 and DARF 6015 (monthly variable-income tax slip)",
    "Mês": "Month",
    "Vendas de ações": "Stock sales",
    "Imposto após IRRF": "Tax after withholding",
    "Acumulado": "Carried",
    "Criptoativos · DARF 4600": "Crypto assets · DARF 4600 (capital-gains tax slip)",
    "Vendas": "Sales",
    "Isenção até R$ 35 mil": "Exempt up to R$ 35k",
    "Base": "Base",
    "Imposto": "Tax",
    "Sim": "Yes",
    "Não": "No",
    "Exterior · Lei nº 14.754/2023": "Foreign holdings · Law 14.754/2023",
    "Item": "Item",
    "Valor": "Amount",
    "Ganhos realizados": "Realized gains",
    "Perdas realizadas": "Realized losses",
    "Base tributável (15%)": "Taxable base (15%)",
    "Fichas PGD": "PGD forms (Receita Federal desktop app)",
    "Grupo/Código": "Group/Code",
    "Ativo": "Asset",
    "Quantidade": "Quantity",
    "Situação em 31/12": "Balance on Dec 31",
    "Verificação de malha fina": "Malha Fina checklist (tax audit hold)",
    "Severidade": "Severity",
    "Achado": "Finding",
    "Próximo passo": "Next step",
    "Base legal": "Legal basis",
    "Alta": "High",
    "Média": "Medium",
    "Info": "Info",
    "Total": "Total",
}


# Keep the bundled citations intact on disk. Only change known display
# strings, never arbitrary user input or field names.
STATIC_PT = {
    text: text.replace("day trade é a operação", "operação intradiária é a negociação")
    .replace("no day trade", "nas operações intradiárias")
    .replace("de day trade", "de operações intradiárias")
    .replace("a day trade", "a operações intradiárias")
    .replace("O limite é um cliff", "O limite se aplica ao total de vendas")
    .replace("o limite é um cliff mensal", "o limite incide mensalmente")
    .replace("bucket fii_fiagro", "categoria fii_fiagro")
    for text in STATIC_EN
    if any(term in text for term in ("day trade", "cliff", "bucket"))
}


def tr(text: str, lang: str) -> str:
    """Translate a fixed engine string. Unknown text is returned unchanged."""
    return STATIC_EN.get(text, text) if lang == EN else STATIC_PT.get(text, text)


# User data and stable codes must survive the walk even if they equal a label.
_VERBATIM_KEYS = frozenset(
    {
        "ativo",
        "classe",
        "codigo",
        "csv",
        "discriminacao",
        "instituicao",
        "modelo",
        "pagador",
        "pessoa",
        "severidade",
        "ticker",
        "tipo",
    }
)


def translate_static(node: Any, lang: str) -> Any:
    """Return *node* with every fixed engine string translated."""
    if isinstance(node, dict):
        return {
            key: value if key in _VERBATIM_KEYS else translate_static(value, lang)
            for key, value in node.items()
        }
    if isinstance(node, list):
        return [translate_static(item, lang) for item in node]
    if isinstance(node, str):
        return tr(node, lang)
    return node


# ---------------------------------------------------------------------------
# Sentences with values. Each entry is (pt-BR, en).
# ---------------------------------------------------------------------------

MESSAGES: dict[str, tuple[str, str]] = {
    "deducoes.recomendacao.completa": (
        "A declaração completa resulta em imposto menor, com economia de {economia}.",
        "The itemized model (Completa) results in less tax, saving {economia}.",
    ),
    "deducoes.recomendacao.simplificada": (
        "A declaração simplificada resulta em imposto menor, com economia de {economia}.",
        "The standard model (Simplificada) results in less tax, saving {economia}.",
    ),
    "deducoes.recomendacao.empate": (
        "Os dois modelos resultam no mesmo imposto devido.",
        "Both models result in the same tax due.",
    ),
    "deducoes.educacao": (
        "Educação de {pessoa}: informado {informado}, teto {teto}, excesso não dedutível {excesso}.",
        "Education, {pessoa}: {informado} entered, cap {teto}, {excesso} is not deductible.",
    ),
    "deducoes.pgbl": (
        "PGBL: informado {informado}, teto de 12% {teto}, excesso não dedutível {excesso}.",
        "PGBL (private pension): {informado} entered, 12% cap {teto}, {excesso} is not deductible.",
    ),
    "deducoes.livro_caixa": (
        "Livro-caixa limitado à renda tributável anual informada.",
        "Cash-book expenses are limited to the annual taxable income entered.",
    ),
    "pessoa.titular": ("titular", "taxpayer"),
    "pessoa.dependente": ("dependente {numero}", "dependent {numero}"),
    "pessoa.outra": ("pessoa {numero}", "person {numero}"),
    "bens.b3": (
        "{quantidade} {unidade} de {ticker} ({rotulo}), custo médio de aquisição {medio}, custo total {total}, posição em 31/12/{ano}.",
        "{quantidade} {unidade} of {ticker} ({rotulo}), average acquisition cost {medio}, total cost {total}, position on December 31, {ano}.",
    ),
    "bens.cripto": (
        "{quantidade} {ticker} custodiados no Brasil, custo médio {medio}, custo total {total}, posição em 31/12/{ano}.",
        "{quantidade} {ticker} held in Brazilian custody, average cost {medio}, total cost {total}, position on December 31, {ano}.",
    ),
    "bens.exterior": (
        "{quantidade} {ticker} ({pais}), custo médio {medio_moeda} {moeda} / {medio}, custo total {total} em 31/12/{ano}.",
        "{quantidade} {ticker} ({pais}), average cost {medio_moeda} {moeda} / {medio}, total cost {total} on December 31, {ano}.",
    ),
    "unidade.acao": ("ações", "shares"),
    "unidade.unit": ("certificados de ações", "units"),
    "unidade.bdr": ("BDRs", "BDRs"),
    "unidade.etf": ("cotas de ETF", "ETF units"),
    "unidade.fii": ("cotas de FII", "FII units"),
    "unidade.fiagro": ("cotas de Fiagro", "Fiagro units"),
    "unidade.outros": ("ativos", "units"),
    "audit.posicao_negativa.titulo": (
        "Posição negativa ou quantidade vendida a descoberto",
        "Negative position or shares sold without a holding",
    ),
    "audit.posicao_negativa.detalhe": ("{erro}", "{erro}"),
    "audit.posicao_negativa.remediacao": (
        "Inclua a posição em 31/12 do ano anterior e os eventos de desdobramento, grupamento ou bonificação antes de reprocessar a carteira.",
        "Add the position held on December 31 of the previous year and any splits, reverse splits, or bonus shares, then process the portfolio again.",
    ),
    "audit.darf_6015_nao_pago.titulo": (
        "DARF 6015 em aberto em {mes}",
        "Open DARF 6015 for {mes}",
    ),
    "audit.darf_6015_nao_pago.detalhe": (
        "Imposto apurado {devido}; pagamento informado {pago}.",
        "Tax assessed {devido}; payment reported {pago}.",
    ),
    "audit.darf_6015_nao_pago.remediacao": (
        "Confira o DARF 6015 do mês, some eventual residual abaixo de R$ 10,00 e pague o valor consolidado no prazo.",
        "Check the month's DARF 6015 (monthly variable-income tax slip), add any carried amount below R$ 10.00, and pay the consolidated total on time.",
    ),
    "audit.darf_acumulado_cruzou_10.titulo": (
        "Residual abaixo de R$ 10,00 cruzou o mínimo em {mes}",
        "Carried balance crossed the R$ 10.00 minimum in {mes}",
    ),
    "audit.darf_acumulado_cruzou_10.detalhe": (
        "Havia {anterior} acumulado e o DARF do mês ficou em {devido}.",
        "{anterior} had been carried forward and the month's DARF came to {devido}.",
    ),
    "audit.darf_acumulado_cruzou_10.remediacao": (
        "Some o residual dos meses anteriores ao DARF 6015 do mês em que o total atingir R$ 10,00.",
        "Add the balance from earlier months to the DARF 6015 of the month in which the total reaches R$ 10.00.",
    ),
    "audit.swing_acima_20k.titulo": (
        "Vendas de ações acima de R$ 20.000,00 com lucro em {mes}",
        "Stock sales above R$ 20,000.00 with a gain in {mes}",
    ),
    "audit.swing_acima_20k.detalhe": (
        "Vendas {vendas}; ganho tributável {ganho}.",
        "Sales {vendas}; taxable gain {ganho}.",
    ),
    "audit.swing_acima_20k.remediacao": (
        "Confirme o pagamento do DARF 6015 e o lançamento do ganho na ficha de renda variável.",
        "Confirm that DARF 6015 was paid and that the gain is entered in the variable-income form.",
    ),
    "audit.dividendos_art_6a.titulo": (
        "Dividendos acima de R$ 50.000,00 de {pagador} em {mes}",
        "Dividends above R$ 50,000.00 from {pagador} in {mes}",
    ),
    "audit.dividendos_art_6a.detalhe": (
        "Total {total}; IRRF 10% estimado {irrf}.",
        "Total {total}; estimated 10% withholding {irrf}.",
    ),
    "audit.dividendos_art_6a.remediacao": (
        "Confira se a fonte reteve 10% sobre o total pago no mês e lance o IRRF na declaração.",
        "Check that the payer withheld 10% of the month's total and enter the withholding in the return.",
    ),
    "audit.exterior_posicao_negativa.titulo": (
        "Posição insuficiente no exterior",
        "Insufficient foreign holding",
    ),
    "audit.exterior_posicao_negativa.detalhe": ("{erro}", "{erro}"),
    "audit.exterior_posicao_negativa.remediacao": (
        "Informe as compras anteriores ou a posição inicial antes das vendas.",
        "Add earlier purchases or the opening position before the sales.",
    ),
    "audit.cripto_posicao_negativa.titulo": (
        "Posição de criptoativo insuficiente",
        "Insufficient crypto position",
    ),
    "audit.cripto_posicao_negativa.detalhe": ("{erro}", "{erro}"),
    "audit.cripto_posicao_negativa.remediacao": (
        "Informe compras anteriores ou a posição de abertura antes das vendas.",
        "Add earlier purchases or the opening position before the sales.",
    ),
    "audit.cripto_acima_35k.titulo": (
        "Alienações de criptoativos acima de R$ 35.000,00 em {mes}",
        "Crypto disposals above R$ 35,000.00 in {mes}",
    ),
    "audit.cripto_acima_35k.detalhe": (
        "Vendas {vendas}; imposto estimado {imposto} (DARF {darf}).",
        "Sales {vendas}; estimated tax {imposto} (DARF {darf}).",
    ),
    "audit.cripto_acima_35k.remediacao": (
        "Apure o ganho de capital no GCAP, pague o DARF 4600 se houver imposto e leve o resultado à declaração anual.",
        "Assess the gain in GCAP (Receita Federal capital-gains app), pay DARF 4600 if tax is due, and carry the result to the annual return.",
    ),
    "audit.exterior_ajuste_15.titulo": (
        "Aplicações no exterior com base tributável anual",
        "Investments abroad with an annual taxable base",
    ),
    "audit.exterior_ajuste_15.detalhe": (
        "Base {base}; imposto 15% após crédito {imposto}.",
        "Base {base}; 15% tax after credit {imposto}.",
    ),
    "audit.exterior_ajuste_15.remediacao": (
        "Leve ganhos, dividendos, compensação de prejuízo e crédito de imposto pago no exterior à ficha da Lei nº 14.754/2023 no ajuste anual.",
        "Enter gains, dividends, loss offsets, and the foreign-tax credit in the Law 14.754/2023 form of the annual return.",
    ),
    "audit.exterior_dividendos.titulo": (
        "Dividendos no exterior compensados por prejuízo",
        "Foreign dividends offset by losses",
    ),
    "audit.exterior_dividendos.detalhe": (
        "Há dividendos no ano, mas a base anual ficou zerada após perdas.",
        "There were dividends in the year, but losses brought the annual base to zero.",
    ),
    "audit.exterior_dividendos.remediacao": (
        "Guarde o demonstrativo de compensação e o prejuízo a transportar.",
        "Keep the offset statement and the loss carried forward on file.",
    ),
    "audit.deducao_acima_do_teto.titulo": (
        "Dedução acima do teto legal",
        "Deduction above the statutory cap",
    ),
    "audit.deducao_acima_do_teto.detalhe": ("{aviso}", "{aviso}"),
    "audit.deducao_acima_do_teto.remediacao": (
        "Lance somente o valor dedutível e guarde os comprovantes do excesso à parte.",
        "Enter only the deductible amount and keep receipts for the excess separately.",
    ),
    "audit.despesas_medicas_elevadas.titulo": (
        "Despesas médicas elevadas em relação à renda",
        "High medical expenses relative to income",
    ),
    "audit.despesas_medicas_elevadas.detalhe": (
        "Despesas médicas {medicas} sobre renda {renda}.",
        "Medical expenses {medicas} on income of {renda}.",
    ),
    "audit.despesas_medicas_elevadas.remediacao": (
        "Mantenha recibos com CPF/CNPJ do prestador por pelo menos 5 anos e confira se cada despesa é dedutível.",
        "Keep receipts showing the provider's CPF/CNPJ (tax ID) for at least 5 years and check that each expense is deductible.",
    ),
    "audit.alta_renda_art_16a.titulo": (
        "Rendimentos anuais acima de R$ 600.000,00",
        "Annual income above R$ 600,000.00",
    ),
    "audit.alta_renda_art_16a.detalhe": (
        "Renda informada {renda}; alíquota mínima estimada {aliquota}.",
        "Income entered {renda}; estimated minimum rate {aliquota}.",
    ),
    "audit.alta_renda_art_16a.remediacao": (
        "Confira a tributação mínima do art. 16-A, o IR já pago na declaração e o IRRF do art. 6º-A.",
        "Check the art. 16-A minimum tax, the income tax already paid in the return, and the art. 6-A withholding.",
    ),
}


def msg(key: str, lang: str, **params: Any) -> str:
    template = MESSAGES[key][1 if lang == EN else 0]
    return template.format(**params)


def discriminacao_fields(
    key: str,
    params: Callable[[str], dict[str, Any]],
    lang: str,
) -> dict[str, str]:
    """Build the PGD description of a holding.

    ``discriminacao`` is pasted into an official Brazilian form, so it stays in
    Portuguese. English callers also receive ``discriminacao_traduzida``.
    """
    fields = {"discriminacao": msg(key, PT, **params(PT))}
    if lang != PT:
        fields["discriminacao_traduzida"] = msg(key, lang, **params(lang))
    return fields


def person_label(code: str, lang: str) -> str:
    """Readable name for the education entries (``titular``, ``dependente_1``)."""
    if code == "titular":
        return msg("pessoa.titular", lang)
    match = re.fullmatch(r"(dependente|pessoa)_(\d+)", code)
    if match:
        key = "pessoa.dependente" if match.group(1) == "dependente" else "pessoa.outra"
        return msg(key, lang, numero=match.group(2))
    return code


# ---------------------------------------------------------------------------
# Errors. The engine raises terse messages; people get a sentence with a fix.
# ---------------------------------------------------------------------------

FIELD_LABELS: dict[str, tuple[str, str]] = {
    "renda_mensal": ("renda mensal", "monthly income"),
    "renda_anual": ("renda anual", "annual income"),
    "renda": ("renda anual", "annual income"),
    "renda_tributavel_anual": ("renda tributável anual", "annual taxable income"),
    "dividendos_mensais": ("dividendos mensais", "monthly dividends"),
    "dependentes": ("dependentes", "dependents"),
    "despesas_medicas": ("despesas médicas", "medical expenses"),
    "despesas_educacao": ("despesas com educação", "education expenses"),
    "inss": ("INSS", "INSS"),
    "pgbl": ("PGBL", "PGBL"),
    "pensao_alimenticia": ("pensão alimentícia", "alimony"),
    "livro_caixa": ("livro-caixa", "cash-book expenses"),
    "irrf_retido": ("IRRF retido", "tax withheld"),
    "carne_leao": ("carnê-leão", "self-paid monthly tax"),
    "prejuizo_anterior": ("prejuízo anterior", "previous loss"),
    "quantidade": ("quantidade", "quantity"),
    "preco": ("preço", "price"),
    "preco_unitario": ("preço unitário", "unit price"),
    "taxas": ("taxas", "fees"),
    "taxa": ("taxas", "fees"),
    "valor": ("valor", "amount"),
    "valor_bruto": ("valor bruto", "gross amount"),
    "valor_liquido": ("valor líquido", "net amount"),
    "irrf": ("IRRF", "tax withheld"),
    "fator": ("fator", "ratio"),
    "custo": ("custo", "cost"),
    "ptax": ("PTAX", "PTAX rate"),
    "imposto_exterior": ("imposto exterior", "foreign tax"),
    "data": ("data", "date"),
    "ticker": ("código do ativo", "ticker"),
    "lado": ("tipo de movimentação", "buy/sell side"),
}


def _field(name: str, lang: str) -> str:
    key = name.strip()
    if key.startswith("educacao"):
        key = "despesas_educacao"
    aliases = {
        "qty": "quantidade", "quantity": "quantidade", "price": "preco",
        "unit_price": "preco_unitario", "fees": "taxas", "fee": "taxa",
        "withholding": "imposto_exterior", "tax": "imposto_exterior",
        "irrf_exterior": "imposto_exterior", "fx": "ptax", "cambio": "ptax",
    }
    labels = FIELD_LABELS.get(aliases.get(key, key))
    return labels[1 if lang == EN else 0] if labels else ("input" if lang == EN else "informado")


_ERRORS: list[tuple[str, str, str]] = [
    (
        r"(?:insufficient position in|posição insuficiente em) (?P<ticker>\S+) (?:on|em) (?P<date>[\d-]+)(?:: tried to sell (?P<qty>\S+) with (?P<qty2>\S+) available)?",
        "Posição insuficiente em {ticker} em {date}: a venda é maior que a quantidade em carteira. Inclua as compras anteriores ou a posição inicial.",
        "Insufficient position in {ticker} on {date}: the sale is larger than the quantity held. Add earlier purchases or the opening position.",
    ),
    (
        r"desdobramento de (?P<ticker>\S+) em (?P<date>[\d-]+) sem posição",
        "Desdobramento de {ticker} em {date} sem posição em carteira. Inclua as compras anteriores.",
        "Split of {ticker} on {date} without a holding. Add the earlier purchases.",
    ),
    (
        r"grupamento de (?P<ticker>\S+) em (?P<date>[\d-]+) sem posição",
        "Grupamento de {ticker} em {date} sem posição em carteira. Inclua as compras anteriores.",
        "Reverse split of {ticker} on {date} without a holding. Add the earlier purchases.",
    ),
    (
        r"(?:desdobramento|grupamento) exige fator maior que 1",
        "Desdobramentos e grupamentos precisam de um fator maior que 1.",
        "Splits and reverse splits need a ratio greater than 1.",
    ),
    (
        r"bonificação exige quantidade positiva|custo atribuído da bonificação não pode ser negativo",
        "Bonificações precisam de quantidade positiva e custo zero ou maior.",
        "Bonus shares need a positive quantity and a cost of zero or more.",
    ),
    (
        r"provento (?P<ticker>\S+) sem valor",
        "O provento de {ticker} está sem valor. Preencha a coluna de valor.",
        "The income entry for {ticker} has no amount. Fill in the amount column.",
    ),
    (
        r"valores de provento não podem ser negativos",
        "Proventos não podem ter valor negativo.",
        "Income entries cannot be negative.",
    ),
    (
        r"(?:evento corporativo|provento) não (?:reconhecido|suportado): (?P<value>.*)|unrecognized trade side: (?P<value2>.*)",
        "Tipo de movimentação não reconhecido no arquivo. Use Compra, Venda, Dividendo, JCP, Rendimento, Desdobramento, Grupamento ou Bonificação.",
        "Unrecognized transaction type in the file. Check the transaction type in the original B3 export.",
    ),
    (
        r"(?P<file>.*) is missing columns (?P<columns>[^;]*);.*",
        "{file}: faltam colunas ({columns}). Use a exportação de negociação da Área do Investidor da B3.",
        "{file}: missing columns ({columns}). Use the trade export from the B3 investor area.",
    ),
    (
        r"(?P<file>.*) (?:is not a valid xlsx archive|is not an \.xlsx file)|missing \S+ in workbook|workbook has no sheets|shared string index .*|invalid cell reference: .*",
        "O arquivo não é uma planilha .xlsx válida. Exporte novamente ou salve como .csv.",
        "The file is not a valid .xlsx workbook. Export it again or save it as .csv.",
    ),
    (
        r"unrecognized date: .*|trade date is empty|(?:linha (?P<line>\d+) )?data (?:is missing|is not a valid date: .*)",
        "Data ausente ou inválida no arquivo{at_line}. Use AAAA-MM-DD ou DD/MM/AAAA.",
        "Missing or invalid date in the file{at_line}. Use YYYY-MM-DD or DD/MM/YYYY.",
    ),
    (
        r"missing price for (?P<ticker>\S+) on (?P<date>[\d-]+)",
        "Falta o preço de {ticker} em {date}.",
        "The price of {ticker} on {date} is missing.",
    ),
    (
        r"linha (?P<line>\d+): (?:ativo|ticker) ausente",
        "Linha {line}: falta o código do ativo. Confira os nomes das colunas.",
        "Row {line}: the asset code is missing. Check the column names.",
    ),
    (
        r"linha (?P<line>\d+): PTAX deve ser positiva e informada no arquivo",
        "Linha {line}: informe uma PTAX maior que zero no arquivo.",
        "Row {line}: provide a PTAX rate greater than zero in the file.",
    ),
    (
        r"linha (?P<line>\d+): .*",
        "Linha {line}: quantidade, preço ou taxas inválidos.",
        "Row {line}: invalid quantity, price, or fees.",
    ),
    (
        r"operação (?:de cripto|no exterior) inválida: .*",
        "Operação não reconhecida no arquivo. Use compra, venda ou, no exterior, dividendo.",
        "Unrecognized operation in the file. Use buy, sell or, for foreign holdings, dividend.",
    ),
    (
        r"missing field: (?P<field>\S+)|(?P<field2>[\w.\[\]]+) is (?:missing|empty)",
        "Falta preencher o campo {field}.",
        "The {field} field is missing.",
    ),
    (
        r"(?P<field>[\w.\[\]]+) must (?:not be negative|be positive)",
        "O campo {field} não aceita esse valor: use um número positivo.",
        "The {field} field does not accept that value: use a positive number.",
    ),
    (
        r"(?P<field>[\w.\[\]]+) is not a valid decimal: .*|(?P<field2>\w+) deve ser texto decimal.*",
        "O campo {field} não é um número válido.",
        "The {field} field is not a valid number.",
    ),
    (
        r"invalid literal for int\(\).*|year deve ser inteiro|\w+ must (?:be Decimal, int, or str|not be a (?:boolean|float)).*",
        "Use um número inteiro nos campos de quantidade de pessoas e de ano.",
        "Use a whole number for the people and year fields.",
    ),
    (
        r"JSON floating-point number .*",
        "O JSON traz números de ponto flutuante. Envie valores decimais como texto.",
        "The JSON contains floating-point numbers. Send decimal values as strings.",
    ),
    (
        r"corpo JSON vazio|JSON deve ser um objeto|JSON deve estar em UTF-8|JSON inválido: .*",
        "O pedido deve conter um objeto JSON válido em UTF-8.",
        "Send a valid JSON object encoded in UTF-8.",
    ),
    (
        r"JSON deve .*|registro \d+ deve ser um objeto|Expecting .*|Extra data.*|Invalid .*|Unterminated string.*",
        "O JSON é inválido. Use uma lista de operações em UTF-8.",
        "The JSON is invalid. Use a list of operations encoded in UTF-8.",
    ),
    (
        r"'utf-8' codec can't decode.*",
        "O arquivo não está em UTF-8. Salve o CSV como \"CSV UTF-8\" e tente de novo.",
        "The file is not UTF-8. Save it as \"CSV UTF-8\" and try again.",
    ),
    (
        r"CSV sem cabeçalho|.* has no header",
        "O CSV não tem linha de cabeçalho.",
        "The CSV has no header row.",
    ),
    (
        r"informe renda_mensal.*|informe --renda-mensal.*",
        "Informe a renda mensal, a renda anual ou os dividendos.",
        "Enter a monthly income, an annual income, or dividends.",
    ),
    (
        r"informe renda_tributavel_anual.*",
        "Informe a renda tributável anual.",
        "Enter the annual taxable income.",
    ),
    (
        r"ano-calendário inválido",
        "O ano-calendário é inválido.",
        "The calendar year is invalid.",
    ),
    (
        r"envie apenas um arquivo",
        "Envie apenas um arquivo por vez.",
        "Send one file at a time.",
    ),
    (
        r"nenhum arquivo.*",
        "Nenhum arquivo foi enviado.",
        "No file was sent.",
    ),
    (
        r"envie (?:um arquivo|multipart/form-data com um arquivo) (?P<ext1>\.\w+) ou (?P<ext2>\.\w+)|unsupported file type: .*",
        "Tipo de arquivo não aceito. Envie {ext1} ou {ext2}.",
        "File type not accepted. Send {ext1} or {ext2}.",
    ),
    (
        r"arquivo maior que o limite de 10 MB",
        "O envio passa do limite de 10 MB.",
        "The upload is over the 10 MB limit.",
    ),
    (
        r"nome de arquivo inválido|conteúdo de arquivo inválido|envio multipart inválido|Content-Length inválido",
        "O envio do arquivo é inválido.",
        "The file upload is invalid.",
    ),
    (
        r"token ausente ou inválido",
        "Sessão expirada (token inválido). Recarregue a página.",
        "Session expired (invalid token). Reload the page.",
    ),
    (
        r"host recusado; use 127\.0\.0\.1",
        "Host recusado. Abra a interface em 127.0.0.1.",
        "Host refused. Open the interface at 127.0.0.1.",
    ),
    (
        r"método não permitido",
        "Método não permitido.",
        "Method not allowed.",
    ),
    (
        r"não encontrado|arquivo da interface ausente",
        "Recurso não encontrado.",
        "Resource not found.",
    ),
]
_ERROR_PATTERNS = [(re.compile(pattern, re.DOTALL), pt, en) for pattern, pt, en in _ERRORS]
_GENERIC_ERROR = (
    "Não foi possível processar os dados. Confira as colunas e os valores do arquivo.",
    "The data could not be processed. Check the file's columns and values.",
)


def localize_error(message: str, lang: str) -> str:
    """Map a raw engine or server error to a readable sentence without paths."""
    index = 1 if lang == EN else 0
    for pattern, *templates in _ERROR_PATTERNS:
        match = pattern.fullmatch(message.strip())
        if match is None:
            continue
        groups = {key: value for key, value in match.groupdict().items() if value is not None}
        field = groups.get("field") or groups.get("field2")
        if field:
            groups["field"] = _field(field, lang)
        if "columns" in groups:
            groups["columns"] = ", ".join(
                _field(name, lang) for name in groups["columns"].split(",")
            )
        if "file" in groups:
            groups["file"] = re.split(r"[\\/]", groups["file"])[-1]
        line = groups.get("line")
        row = "row" if lang == EN else "linha"
        groups["at_line"] = f" ({row} {line})" if line else ""
        groups.setdefault("ext1", ".csv")
        groups.setdefault("ext2", ".xlsx")
        return templates[index].format(**groups)
    return _GENERIC_ERROR[index]

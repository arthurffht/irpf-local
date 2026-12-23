# irpf-local

**Brazilian personal income tax, calculated on your own machine.** Why upload B3 spreadsheets, CPF, salary, and crypto history to a paid cloud service when Python's standard library can run the same math locally?

[![CI](https://github.com/arthurffht/irpf-local/actions/workflows/ci.yml/badge.svg)](https://github.com/arthurffht/irpf-local/actions/workflows/ci.yml)
[![Release v0.5.0](https://img.shields.io/github/v/release/arthurffht/irpf-local?label=release)](https://github.com/arthurffht/irpf-local/releases/tag/v0.5.0)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://www.python.org/downloads/)
[![MIT License](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![Zero Dependencies](https://img.shields.io/badge/dependencies-zero-brightgreen.svg)](pyproject.toml)
[![Offline / Zero-PII](https://img.shields.io/badge/offline-Zero--PII-0A7B83.svg)](SECURITY.md)

English · [Português (Brasil)](README.pt-BR.md)

`irpf-local` is a local-first calculator for IRPF, Brazil's personal income tax. It reads trade files from B3, the Brazilian stock exchange; computes average cost in `decimal.Decimal`; assesses DARF 6015, the monthly payment slip for variable-income gains; compares Completa vs. Simplificada, the itemized and standard-deduction annual filing models; prices Brazilian-custody crypto and foreign holdings; flags malha fina risks, the audit hold used by Receita Federal, Brazil's tax authority; and writes copy-ready forms for the PGD, the Receita Federal desktop filing program. Caderno Fiscal, the local notebook UI, binds only to `127.0.0.1`. Runtime dependencies: none. Zero-PII means brokerage files and taxpayer identifiers stay on disk.

## Caderno Fiscal · v0.5.0

Live screenshots from the loopback UI in English; every screen, message, and printed dossier is also available in Brazilian Portuguese. Demo figures are synthetic. The light theme is Papel Moeda (“banknote paper”); the dark theme is Tinta Escura (“dark ink”).

<table>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/screenshots/caderno-completa-vs-simplificada-en.png" alt="Caderno Fiscal light theme: itemized versus standard deduction for a synthetic 2026 household" width="100%">
      <p><strong>Light theme · Completa vs. Simplificada.</strong> Annual taxable income R$&nbsp;120,000.00, two dependents, medical expenses R$&nbsp;8,000.00, education, INSS (social security), and PGBL (private pension). The standard deduction produces R$&nbsp;17,244.34 of tax; the itemized model produces R$&nbsp;10,514.63, a saving of R$&nbsp;6,729.71. Education and PGBL amounts above the statutory caps are flagged beside the field and in the results.</p>
    </td>
    <td width="50%" valign="top">
      <img src="docs/screenshots/caderno-cripto-exterior-dark-en.png" alt="Caderno Fiscal dark theme: monthly crypto assessment with the R$ 35,000 exemption" width="100%">
      <p><strong>Dark theme · Crypto and foreign holdings.</strong> Synthetic crypto ledger, month by month. February sales of R$&nbsp;18,980.00 stay inside the R$&nbsp;35,000.00 exemption. March sales of R$&nbsp;48,970.00 are taxable and DARF&nbsp;4600, the crypto capital-gains slip, shows R$&nbsp;1,042.22. Foreign holdings use the PTAX rate (official USD/BRL quote) printed in the input file; the calculator does not fetch quotes.</p>
    </td>
  </tr>
  <tr>
    <td colspan="2" valign="top">
      <img src="docs/screenshots/caderno-auditoria-dossie-en.png" alt="Caderno Fiscal: malha fina audit with severity counts and printable dossier actions" width="100%">
      <p><strong>Audit and printable dossier.</strong> Demo checklist with 12 findings: 7 high, 5 medium, 0 informational. High-severity items on screen include annual income above R$&nbsp;600,000.00 (Law 15.270/2025 art.&nbsp;16-A, the minimum-tax rule), crypto sales above R$&nbsp;35,000.00 in March 2026, and an open DARF&nbsp;6015 for February 2026. The dossier below the list prints, saves as PDF, or downloads as HTML without leaving this computer.</p>
    </td>
  </tr>
</table>

## Why this exists — the 2026 numbers

| Figure | What it measures | Source |
| --- | --- | --- |
| **44,393,571** | IRPF 2026 returns filed, an all-time record, about **2.4%** above the previous year. **78%** still went through the desktop PGD; **59.8%** used the pre-filled return. | [Receita Federal, June 2026](https://www.gov.br/receitafederal/pt-br/assuntos/noticias/2026/junho/irpf-2026-registra-recorde-de-entrega-de-declaracoes) |
| **~15 million** | People reached by Law 15.270/2025 from January 2026: **10 million** newly exempt up to R$&nbsp;5,000.00 a month, and **5 million** with a gradual reduction up to R$&nbsp;7,350.00 a month. | [Ministério da Fazenda, November 2025](https://www.gov.br/fazenda/pt-br/assuntos/noticias/2025/novembro/presidente-sanciona-lei-que-amplia-isencao-do-imposto-de-renda-para-quem-ganha-ate-r-5-mil) |
| **6.04 million** | Individual investors in variable income on B3 in October 2026, **21%** more than at the end of 2022. | [B3, November 2026](https://www.b3.com.br/pt_br/noticias/renda-variavel-chega-a-6-milhoes-de-investidores-com-avanco-de-mulheres-40-e-regioes-fora-do-sudeste.htm) |
| **141,594 / R$&nbsp;498.5 million** | Taxpayers and delayed refunds in the December 2026 residual malha fina batch, after pendencies were corrected. The same batch also includes residual refunds from earlier years. | [Agência Brasil, December 2026](https://agenciabrasil.ebc.com.br/economia/noticia/2026-12/receita-abre-consulta-lote-da-malha-fina-do-imposto-de-renda) · [Receita Federal, December 2026](https://www.gov.br/receitafederal/pt-br/assuntos/noticias/2026/dezembro/receita-federal-abre-consulta-ao-lote-residual-de-restituicao-do-irpf-2026-nesta-terca-feira-22) |

Law 15.270/2025 also withholds **10%** when dividends from one payer exceed R$&nbsp;50,000.00 in a month (art.&nbsp;6º-A) and applies IRPFM, the minimum personal income tax, when annual income exceeds R$&nbsp;600,000.00 (art.&nbsp;16-A). Source: [Law 15.270/2025](https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2025/lei/l15270.htm).

In the first quarter of 2026, B3 already counted **4 million** investors in cash equities, **3.3 million** in listed funds, and **823.4 thousand** in ETFs. Source: [B3, July 2026](https://www.b3.com.br/pt_br/noticias/avanco-dos-etfs-destacam-evolucao-do-investidor-pessoa-fisica-na-b3.htm).

The filing work is concrete. A household now reconciles B3 trades, corporate actions, real-estate funds, crypto, foreign holdings, and the 2026 statutory reductions. The usual tools are a paid cloud app that ingests the export, or a personal spreadsheet that drifts on binary floats. `irpf-local` keeps the files on disk, stores every money field as a `Decimal` string, and attaches a `legal_basis` citation to every rule.

## Quickstart

Python 3.11 or newer. Two commands:

```bash
pip install git+https://github.com/arthurffht/irpf-local.git
irpf-local ui
```

Prebuilt `irpf_local-0.5.0-py3-none-any.whl` and `irpf_local-0.5.0.tar.gz` are attached to [GitHub Releases v0.5.0](https://github.com/arthurffht/irpf-local/releases/tag/v0.5.0):

```bash
pip install https://github.com/arthurffht/irpf-local/releases/download/v0.5.0/irpf_local-0.5.0-py3-none-any.whl
```

From a clone:

```bash
git clone https://github.com/arthurffht/irpf-local.git
cd irpf-local
python -m pip install .
```

`irpf-local ui` starts a loopback server on `127.0.0.1:8765` (or the next free port) and opens Caderno Fiscal. Use `--no-open` to skip the browser, `--port` to choose a port, and keep `--host` on loopback. The page loads no fonts, CDNs, or analytics.

The `PT-BR | EN` switch in the top bar changes the whole interface, server messages, and the printable dossier. The first visit follows the browser language; `?lang=en` or `?lang=pt` in the address overrides it.

Then run the synthetic demos:

```bash
python scripts/generate_demo_b3.py --output demo-b3.xlsx
irpf-local --version
irpf-local info
irpf-local rules check
irpf-local b3 demo-b3.xlsx
irpf-local pgd --demo --year 2026
irpf-local simular-2026 --renda-mensal 6500 --json
irpf-local deducoes --demo --format json
irpf-local cripto --demo --format json
irpf-local exterior --demo --format json
irpf-local audit --demo --export-html dossie.html
irpf-local audit --demo --lang en --export-html dossier.html
irpf-local update
```

`scripts/generate_demo_b3.py` is standard-library only and writes fictional tickers, dates, and amounts. Do not commit real brokerage exports.

| | Paid cloud tax apps | Manual spreadsheets | **irpf-local** |
| --- | --- | --- | --- |
| Cost | Subscription or per-filing fee | Your time | **R$ 0 · MIT** |
| Where files go | Uploaded to a vendor | Stay on disk, easy to mistype | **Stay on disk · Zero-PII · offline** |
| Math | Opaque | Binary floats and copy-paste | **`decimal.Decimal`; `float` is rejected** |
| Legal trail | Rarely cited per line | Usually none | **`legal_basis` on every calculation** |
| Runtime | Vendor stack | Excel / LibreOffice | **0 third-party runtime dependencies** |
| Tests | Closed | None | **102 tests · Ubuntu, macOS, Windows · Python 3.11–3.13** |
| Platforms | Browser / vendor app | Spreadsheet | **Linux, macOS, Windows, Termux** |

## Capabilities · v0.5.0

1. **Law 15.270/2025 simulator** (`simular-2026`) — monthly and annual reduction, dividend withholding, and a minimum-tax sketch, each line tagged with `legal_basis`.
2. **Itemized vs. standard deduction** (`deducoes`) — 20% simplified discount capped at R$&nbsp;17,640.00, Law 9.250/1995 deductions, art.&nbsp;11-A annual reduction, tax due or refund, and the cheaper model.
3. **B3 trades, corporate actions, income, and DARF 6015** (`b3`) — native `.xlsx` reader, CSV fallback, average cost, R$&nbsp;20,000.00 monthly stock-sale exemption, splits / reverse splits / bonus shares, dividends, interest on equity, real-estate-fund income, withholding offsets, and the R$&nbsp;10.00 DARF accumulation rule.
4. **Crypto (Normative Instruction 1.888/2019) and foreign holdings (Law 14.754/2023)** (`cripto`, `exterior`) — moving average cost, R$&nbsp;35,000.00 monthly crypto exemption, DARF&nbsp;4600, user-supplied PTAX, 15% annual foreign rate, loss carry-forward, and foreign-tax credit capped at 15%.
5. **Copy-ready PGD forms** (`pgd`) — Bens e Direitos (assets and rights), exempt income, exclusive interest on equity, monthly variable income, plus crypto group 08 and foreign year-end holdings.
6. **Malha fina detector and printable tax dossier** (`audit`) — severity, statute, and next step for unpaid DARF, exemption cliffs, missing corporate actions, dividend and IRPFM thresholds, deduction caps, crypto, and foreign income; HTML dossier for print or PDF.
7. **Caderno Fiscal local UI** (`ui`) plus the offline rule checker (`rules check`, `update`) — Portuguese and English, light and dark themes, 360px to wide desktop, loopback only, bundled `2026.json`.

## Engineering guarantees

- Runtime uses the Python 3.11+ standard library only. Third-party runtime dependencies: **zero**.
- Money and quantities are `decimal.Decimal`. `float` is rejected at the CLI and JSON boundary.
- Core and default CLI make **zero network calls**. Tests include a socket guard.
- `irpf-local ui` binds to loopback, checks the `Host` header, requires a per-process token on `POST /api/*`, and sends a strict Content-Security-Policy with no inline scripts or styles.
- Every computed item carries a `legal_basis` citation. If `rules check` fails, the calculator stops.
- **102** automated tests run on Ubuntu, macOS, and Windows across Python 3.11, 3.12, and 3.13.
- Tests and demos use synthetic data only. Real brokerage files never belong in the repository.
- `irpf-local update --check-online` is the only opt-in network check.

## Architecture

```mermaid
flowchart LR
  xlsx["B3 .xlsx / CSV"] --> engine["stdlib Decimal engine"]
  pos["optional opening positions"] --> engine
  rules["2026.json"] --> engine
  engine --> darf["DARF 6015 payment slip"]
  engine --> pgd["PGD filing forms"]
  engine --> lei["Law 15.270/2025 report"]
  engine --> ded["Itemized vs standard deduction"]
  engine --> cx["Crypto and foreign holdings"]
  engine --> audit["Audit-hold check and dossier"]
  engine --> ui["Local notebook UI on 127.0.0.1"]
  engine -.->|"zero network calls"| offline["offline / Zero-PII"]
```

Pipeline: `B3 .xlsx / CSV + optional opening positions` → standard-library `Decimal` engine + bundled `2026.json` → DARF 6015, PGD forms, Law 15.270/2025, itemized vs. standard deduction, crypto, foreign investments, and malha fina audit. `irpf-local ui` serves that same engine on a local page.

## CLI demos

Verified with the synthetic workbook from `scripts/generate_demo_b3.py` (PETR4 and VALE3, January–February 2026). The CLI prints Portuguese labels; the commentary below is in English.

```text
$ irpf-local b3 demo-b3.xlsx
Eventos lidos: 4
2026-01 DARF 6015 vendas_acoes=3200.00 isencao=True imposto=0.00 pagar=0.00 acumulado=0.00
2026-02 DARF 6015 vendas_acoes=25000.00 isencao=False imposto=148.75 pagar=148.75 acumulado=0.00
DARF acumulado residual: 0.00
Aviso: estimativa independente. Não substitui profissional habilitado (Decreto-Lei nº 9.295/1946).
```

January stock sales stay at R$&nbsp;3,200.00, inside the R$&nbsp;20,000.00 exemption. February sales are R$&nbsp;25,000.00, so the monthly gain is taxed and DARF 6015 shows R$&nbsp;148.75 to pay.

Law 15.270/2025 simulation for monthly taxable income of R$&nbsp;6,500.00:

```text
$ irpf-local simular-2026 --renda-mensal 6500
Lei nº 15.270, de 26 de novembro de 2025
renda_mensal: 6500.00 [verified]
desconto_simplificado_mensal: 607.20 [verified]
base_mensal: 5892.80 [verified]
imposto_tabela_mensal: 711.79 [verified]
reducao_art_3a: 113.18 [verified]
imposto_mensal_devido: 598.61 [verified]
renda_anual: 78000.00 [assumption]
desconto_simplificado_anual: 15600.00 [verified]
imposto_tabela_anual: 6255.34 [verified]
reducao_art_11a: 974.88 [verified]
imposto_anual_devido: 5280.46 [verified]
dividendos_mensais: 0.00 [verified]
irrf_dividendos_art_6a: 0.00 [verified]
base_tributacao_minima_art_16a: 78000.00 [simplified]
aliquota_minima_art_16a: 0 [verified]
imposto_minimo_bruto_art_16a: 0.00 [simplified]
tributacao_minima_devida_art_16a: 0.00 [simplified]
redutor_art_16b: nao_calculado [requires_additional_data]
Simulação independente, sem valor de declaração oficial. Não substitui profissional habilitado nos termos do Decreto-Lei nº 9.295/1946.
```

`--json` prints the same items with `legal_basis` citations. Money values in JSON must be strings or integers, never binary floats.

Your own files:

```bash
irpf-local b3 ./negociacoes-jan.xlsx ./negociacoes-fev.xlsx --json
irpf-local b3 ./negociacoes.xlsx --posicao-inicial ./posicao_inicial.json
irpf-local pgd ./negociacoes.xlsx --year 2026 --json
```

`posicao_inicial.json` example:

```json
{
  "PETR4": {"quantidade": "100", "preco_medio": "28.50"}
}
```

## Legal coverage

Tax rules implemented for calendar year 2026 cite, among others:

- Law 11.033/2004 (15% / 20% rates, 0.005% withholding, R$&nbsp;20,000.00 monthly stock exemption)
- Law 9.959/2000 art. 8 (1% day-trade withholding)
- Law 9.430/1996 art. 68 (DARF amounts below R$&nbsp;10.00)
- Law 8.668/1993 art. 18 (real-estate-fund gains at 20%)
- Law 15.270/2025 (monthly/annual reduction, dividend withholding, minimum tax)
- Law 9.250/1995 arts. 8 and 10 (legal deductions and simplified discount)
- Law 8.981/1995 art. 21 / Normative Instruction RFB 1.888/2019 (crypto capital gains)
- Law 14.754/2023 (foreign financial investments at 15%)

Provisional Measure 1.303/2025 expired; the pre-existing exchange rules remain the ones encoded here.

## Contributing

Brazilian and Portuguese-speaking developers are especially welcome. Useful first contributions:

- Add missing B3 tickers to `src/irpf_local/rules/ativos_b3.json` with the correct asset class.
- Expand CSV fixtures and edge cases around the R$&nbsp;20,000.00 exemption cliff.
- Improve Termux / Windows notes after you run the demo on a real machine.
- Tighten Portuguese copy in [README.pt-BR.md](README.pt-BR.md).
- Propose a tax-rule correction with the statute cited — never paste a real tax return.

Read [CONTRIBUTING.md](CONTRIBUTING.md) before opening a pull request. Runtime code stays on the Python 3.11+ standard library. Tests use synthetic data only.

```bash
python -m pip install -e .
python -m unittest discover -s tests -v
```

## AI agent integration (offline-only)

This repository ships local plugin manifests and a skill file:

- `.claude-plugin/plugin.json`
- `.codex-plugin/plugin.json`
- `skills/irpf-local/SKILL.md`

An agent on this machine should call the local CLI, keep brokerage files on disk, and quote `legal_basis` from `--json` output. Personal tax files stay off remote APIs.

## Legal disclaimer

This software is an independent calculator. It is not affiliated with the Receita Federal do Brasil, B3, or any broker. Results are estimates for review by the taxpayer.

Accounting and tax-advisory work reserved to qualified professionals remains subject to **Decree-Law 9.295/1946**. This project does not replace a registered accountant or formal tax advice. Always check the official statute, the Receita Federal guidance, and your own records before paying a DARF or filing a return.

## License

MIT © 2026 Arthur S. Santos

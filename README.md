# irpf-local

**Brazilian IRPF on your machine.** Read B3 trade exports, compute average cost, assess DARF 6015, assemble PGD fichas, compare Completa vs Simplificada, price crypto and foreign investments, audit malha fina risks, and simulate Lei nº 15.270/2025 — offline, `Decimal`-exact, and with zero runtime dependencies.

[![CI](https://github.com/arthurffht/irpf-local/actions/workflows/ci.yml/badge.svg)](https://github.com/arthurffht/irpf-local/actions/workflows/ci.yml)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://www.python.org/downloads/)
[![MIT License](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![Zero Dependencies](https://img.shields.io/badge/dependencies-zero-brightgreen.svg)](pyproject.toml)
[![Offline / Zero-PII](https://img.shields.io/badge/offline-Zero--PII-0A7B83.svg)](SECURITY.md)

English · [Português (Brasil)](README.pt-BR.md)

## Why `irpf-local`?

| | Paid cloud tax apps | Manual spreadsheets | **irpf-local** |
| --- | --- | --- | --- |
| Cost | Subscription or per-filing fee | Your time | **R$ 0** |
| Where files go | Uploaded to a vendor | Stay on disk, easy to mistype | **Stay on disk, Zero-PII, offline** |
| Math | Opaque | Binary floats and copy-paste | **Exact `decimal.Decimal`; `float` is rejected** |
| Legal trail | Rarely cited per line | Usually none | **`legal_basis` on every rule** |
| Platforms | Browser / vendor app | Excel / LibreOffice | **Linux, macOS, Windows, Termux** |
| AI assistants | Often send notes to a remote API | Manual | **Local plugin ready for Codex and Claude** |

The core and default CLI make **zero network calls**. Brokerage files never need to leave the computer. The optional `irpf-local ui` server binds only to loopback. `irpf-local update --check-online` is the only opt-in network check.

## Architecture

```mermaid
flowchart LR
  xlsx["B3 .xlsx / CSV"] --> engine["stdlib Decimal Engine"]
  pos["optional posicao_inicial.json"] --> engine
  rules["2026.json"] --> engine
  engine --> darf["DARF 6015"]
  engine --> pgd["Fichas PGD"]
  engine --> lei["Lei 15.270/2025 report"]
  engine --> ded["Completa vs Simplificada"]
  engine --> cx["Crypto and Lei 14.754/2023"]
  engine --> audit["Malha fina audit and dossier"]
  engine --> ui["Caderno Fiscal UI on 127.0.0.1"]
  engine -.->|"zero network calls"| offline["offline / Zero-PII"]
```

Pipeline: `B3 .xlsx / CSV + optional posicao_inicial.json` → standard-library `Decimal` engine + bundled `2026.json` → DARF 6015, Fichas PGD, Lei nº 15.270/2025, Completa vs Simplificada, crypto, foreign investments, and malha fina audit. `irpf-local ui` serves that same engine on a local page.

## What it does

- Reads B3 Área do Investidor `.xlsx` exports with a native standard-library parser, plus a CSV fallback, including corporate actions and proventos.
- Computes weighted average cost, optional opening positions, and monthly realized results. Splits, reverse splits, and bonus shares keep the total cost basis intact.
- Applies the R$ 20,000.00 monthly stock-sale exemption cliff, isolated loss buckets, IRRF offsets, and DARF 6015 with the R$ 10.00 accumulation rule.
- Builds copy-ready Receita Federal PGD fichas (`irpf-local pgd`) for Bens e Direitos, rendimentos isentos, JCP, and monthly renda variável.
- Flags Lei nº 15.270/2025 art. 6º-A when dividends from the same payer exceed R$ 50,000.00 in a month.
- Simulates Lei nº 15.270/2025 arts. 3º-A, 6º-A, 11-A, and 16-A with `Decimal` arithmetic and a `legal_basis` on each output item.
- Compares declaração **Completa** vs **Simplificada** (`irpf-local deducoes`) with statutory deduction caps and the Lei nº 15.270/2025 annual reduction.
- Assesses Brazilian-custody crypto (`irpf-local cripto`) and foreign financial investments under Lei nº 14.754/2023 (`irpf-local exterior`), including PGD year-end holdings.
- Flags malha fina risks (`irpf-local audit`) and writes a printable HTML dossier.
- Opens **Caderno Fiscal**, a local editorial workbench (`irpf-local ui`) for the 2026 simulator, Completa vs Simplificada, B3/DARF 6015, crypto and foreign investments, Fichas PGD, audit/dossier, and bundled rule citations.
- Runs unit, plugin, and loopback UI end-to-end tests on Ubuntu, macOS, and Windows.
- Reports the installed version and offline upgrade instructions with `irpf-local update`.

## Quickstart

Python 3.11 or newer. No third-party runtime packages.

```bash
pip install git+https://github.com/arthurffht/irpf-local.git
```

Or from a local clone:

```bash
git clone https://github.com/arthurffht/irpf-local.git
cd irpf-local
python -m pip install .
```

Then generate a synthetic workbook and run the calculator:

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
irpf-local ui --no-open
irpf-local update
```

`irpf-local ui` starts a loopback server on `127.0.0.1:8765` (or the next free port) and opens Caderno Fiscal in the browser. Use `--no-open` to skip the browser, `--port` to choose a port, and keep `--host` on loopback. The page never loads fonts, CDNs, or analytics.

The B3 and Fichas PGD workspaces accept a drop of `.xlsx` / `.csv` files or the synthetic Zero-PII demo portfolio, including corporate actions and proventos.

`scripts/generate_demo_b3.py` is standard-library only and writes fictional tickers, dates, and amounts. Do not commit real brokerage exports.

## CLI demos

Verified locally with the synthetic workbook from `scripts/generate_demo_b3.py` (PETR4 and VALE3, January–February 2026):

```text
$ irpf-local b3 demo-b3.xlsx
Eventos lidos: 4
2026-01 DARF 6015 vendas_acoes=3200.00 isencao=True imposto=0.00 pagar=0.00 acumulado=0.00
2026-02 DARF 6015 vendas_acoes=25000.00 isencao=False imposto=148.75 pagar=148.75 acumulado=0.00
DARF acumulado residual: 0.00
Aviso: estimativa independente. Não substitui profissional habilitado (Decreto-Lei nº 9.295/1946).
```

January stock sales stay at R$ 3,200.00, inside the R$ 20,000.00 exemption. February sales are R$ 25,000.00, so the monthly gain is taxed and DARF 6015 shows R$ 148.75 to pay.

Lei nº 15.270/2025 simulation for monthly taxable income of R$ 6,500.00:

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

## Good first issues / how to contribute

Brazilian and Portuguese-speaking developers are especially welcome. Useful first contributions:

- Add missing B3 tickers to `src/irpf_local/rules/ativos_b3.json` with the correct asset class.
- Expand CSV fixtures and edge cases around the R$ 20,000.00 exemption cliff.
- Improve Termux / Windows notes after you run the demo on a real machine.
- Tighten Portuguese copy in [README.pt-BR.md](README.pt-BR.md).
- Propose a tax-rule correction with the statute cited — never paste a real tax return.

Read [CONTRIBUTING.md](CONTRIBUTING.md) before opening a pull request. Runtime code stays on the Python 3.11+ standard library. Tests use synthetic data only.

```bash
python -m pip install -e .
python -m unittest discover -s tests -v
```

## Legal disclaimer

This software is an independent calculator. It is not affiliated with the Receita Federal do Brasil, B3, or any broker. Results are estimates for review by the taxpayer.

Accounting and tax-advisory work reserved to qualified professionals remains subject to **Decreto-Lei nº 9.295/1946**. This project does not replace a registered accountant (CRC) or formal tax advice. Always check the official statute, the Receita Federal guidance, and your own records before paying a DARF or filing a return.

Tax rules implemented for calendar year 2026 cite, among others:

- Lei nº 11.033/2004 (15% / 20% rates, 0.005% IRRF, R$ 20,000.00 monthly stock exemption)
- Lei nº 9.959/2000 art. 8º (1% day-trade IRRF)
- Lei nº 9.430/1996 art. 68 (DARF amounts below R$ 10.00)
- Lei nº 8.668/1993 art. 18 (FII gains at 20%)
- Lei nº 15.270/2025 (monthly/annual reduction, dividend withholding, minimum tax)
- Lei nº 9.250/1995 arts. 8º, 10 and 11-A (legal deductions, simplified discount, annual reduction)
- Lei nº 8.981/1995 art. 21 / Lei nº 13.259/2016 and IN RFB nº 1.888/2019 (crypto capital gains)
- Lei nº 14.754/2023 (foreign financial investments at 15%)

MP 1.303/2025 lost validity; the pre-existing bolsa rules remain the ones encoded here.

## AI agent plugin

This repository ships:

- `.claude-plugin/plugin.json`
- `.codex-plugin/plugin.json`
- `skills/irpf-local/SKILL.md`

Agents must keep brokerage files offline and call the local CLI.

## License

MIT © 2026 Arthur S. Santos

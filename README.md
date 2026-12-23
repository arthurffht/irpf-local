# irpf-local

Local-first Brazilian personal income tax (IRPF) calculator for B3 trades, DARF 6015, and Lei nº 15.270/2025 simulation.

[![CI](https://github.com/arthurffht/irpf-local/actions/workflows/ci.yml/badge.svg)](https://github.com/arthurffht/irpf-local/actions/workflows/ci.yml)

Portuguese documentation: [README.pt-BR.md](README.pt-BR.md)

## What it does

- Reads B3 Área do Investidor `.xlsx` exports with a native standard-library parser, plus a CSV fallback.
- Computes weighted average cost, optional opening positions, and monthly realized results.
- Applies the R$ 20,000.00 monthly stock-sale exemption cliff, isolated loss buckets, IRRF offsets, and DARF 6015 with the R$ 10.00 accumulation rule.
- Simulates Lei nº 15.270/2025 arts. 3º-A, 6º-A, 11-A, and 16-A with `Decimal` arithmetic and a `legal_basis` on each output item.

## Architecture

- **Local-first:** files stay on your machine.
- **Zero-PII:** the core and CLI make no network calls, send no telemetry, and never ask for CPF or broker passwords.
- **Zero runtime dependencies:** Python 3.11+ standard library only.
- **Decimal-only math:** `float` inputs are rejected.
- **Cross-platform paths:** `pathlib.Path` and UTF-8 everywhere.

## Install

```bash
python -m pip install -e .
```

## CLI examples

```bash
irpf-local --version
irpf-local info
irpf-local rules check
irpf-local b3 ./negociacoes-jan.xlsx ./negociacoes-fev.xlsx --json
irpf-local b3 ./negociacoes.xlsx --posicao-inicial ./posicao_inicial.json
irpf-local simular-2026 --renda-mensal 6000.00 --renda-anual 72000.00 --dividendos-mensais 0 --json
```

`posicao_inicial.json` example:

```json
{
  "PETR4": {"quantidade": "100", "preco_medio": "28.50"}
}
```

Money values in JSON must be strings or integers, never binary floats.

## Legal disclaimer

This software is an independent calculator. It is not affiliated with the Receita Federal do Brasil, B3, or any broker. Results are estimates for review by the taxpayer.

Accounting and tax-advisory work reserved to qualified professionals remains subject to **Decreto-Lei nº 9.295/1946**. This project does not replace a registered accountant (CRC) or formal tax advice. Always check the official statute, the Receita Federal guidance, and your own records before paying a DARF or filing a return.

Tax rules implemented for calendar year 2026 cite, among others:

- Lei nº 11.033/2004 (15% / 20% rates, 0.005% IRRF, R$ 20,000.00 monthly stock exemption)
- Lei nº 9.959/2000 art. 8º (1% day-trade IRRF)
- Lei nº 9.430/1996 art. 68 (DARF amounts below R$ 10.00)
- Lei nº 8.668/1993 art. 18 (FII gains at 20%)
- Lei nº 15.270/2025 (monthly/annual reduction, dividend withholding, minimum tax)

MP 1.303/2025 lost validity; the pre-existing bolsa rules remain the ones encoded here.

## AI agent plugin

This repository ships:

- `.claude-plugin/plugin.json`
- `.codex-plugin/plugin.json`
- `skills/irpf-local/SKILL.md`

Agents must keep brokerage files offline and call the local CLI.

## License

MIT © 2026 Arthur S. Santos

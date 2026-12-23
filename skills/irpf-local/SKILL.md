---
name: irpf-local
description: Calculate Brazilian IRPF locally from B3 trade files and simulate Lei 15.270/2025. Use when the user asks about DARF 6015, monthly stock-sale exemption, average cost, or 2026 income-tax reduction. Keep all personal files offline.
---

# irpf-local

Use the local CLI. Do not send brokerage notes, tax returns, or CPF data to any remote API.

## Commands

```bash
python -m irpf_local --version
python -m irpf_local info
python -m irpf_local rules check
python -m irpf_local b3 ./negociacoes.xlsx --json
python -m irpf_local b3 ./jan.xlsx ./fev.xlsx --posicao-inicial ./posicao_inicial.json --json
python -m irpf_local pgd ./negociacoes.xlsx --year 2026 --json
python -m irpf_local pgd --demo --json
python -m irpf_local simular-2026 --renda-mensal 6000.00 --renda-anual 72000.00 --dividendos-mensais 0 --json
python -m irpf_local deducoes --demo --format json
python -m irpf_local cripto --demo --format json
python -m irpf_local exterior --demo --format json
python -m irpf_local audit --demo --format json
python -m irpf_local ui --no-open
python -m irpf_local update
```

## Rules for agents

- Read files only from paths the user provided.
- Prefer `--json` and quote `Decimal` values as strings.
- If the user asks whether they must pay a DARF, show the monthly assessment, the R$ 10.00 accumulation rule (Lei nº 9.430/1996 art. 68), and the legal disclaimer.
- This tool is not a substitute for a registered accountant (Decreto-Lei nº 9.295/1946).

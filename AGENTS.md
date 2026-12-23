# Agent instructions for irpf-local

This repository is a local-first Brazilian IRPF calculator. When you operate on a user's machine:

1. Keep every brokerage file, CSV, and position file on disk. Do not upload, paste, or summarize personal tax data to any remote service.
2. Run the installed CLI (`irpf-local` or `python -m irpf_local`). Do not reimplement tax math in the prompt.
3. Use `--json` when you need structured output.
4. Treat every result as an estimate. Cite the `legal_basis` fields. Remind the user that this is not professional accounting or legal advice (Decreto-Lei nº 9.295/1946).
5. Never invent tax rates. If `rules check` fails, stop and report the error.
6. The core and default CLI are offline. Do not add telemetry or remote rule downloads. `irpf-local ui` is loopback-only. `irpf-local update --check-online` is opt-in.

## Useful commands

```bash
irpf-local --version
irpf-local info
irpf-local rules check
irpf-local b3 caminho/negociacoes.xlsx --json
irpf-local pgd caminho/negociacoes.xlsx --year 2026 --json
irpf-local pgd --demo --json
irpf-local simular-2026 --renda-mensal 6000.00 --dividendos-mensais 0 --json
irpf-local deducoes --demo --format json
irpf-local cripto --demo --format json
irpf-local exterior --demo --format json
irpf-local audit --demo --export-html dossie.html
irpf-local audit --demo --lang en --export-html dossier.html
irpf-local ui --no-open
irpf-local update
```

Money values are `Decimal` strings. Do not convert them to binary floating point.

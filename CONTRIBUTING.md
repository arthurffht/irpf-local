# Contributing to irpf-local

Thank you for helping keep this calculator accurate, local-first, and auditable.

## Ground rules

- Runtime code must use the Python 3.11+ standard library only. Do not add third-party runtime dependencies.
- All money and quantity math must use `decimal.Decimal`. Reject `float` inputs.
- All file I/O must use `pathlib.Path` and explicit UTF-8 encoding.
- Core and the default CLI must not open network sockets or send telemetry. The local UI may bind only to loopback. Online update checks require `--check-online`.
- Do not commit real brokerage notes, tax returns, CPF numbers, or other personal data. Use synthetic fixtures only.
- Tax-rule changes must cite the legal basis (`legal_basis`) and update `src/irpf_local/rules/` plus tests.

## Development setup

```bash
python -m pip install -e .
python -m unittest discover -s tests -v
python -m irpf_local rules check
python scripts/generate_demo_b3.py --output demo-b3.xlsx
irpf-local b3 demo-b3.xlsx
irpf-local pgd --demo --year 2026
irpf-local deducoes --demo
irpf-local cripto --demo
irpf-local exterior --demo
irpf-local audit --demo --export-html dossie.html
```

No extra packages are required to run the library, CLI, or tests. The suite currently contains 113 tests and is run on Ubuntu, macOS, and Windows with Python 3.11, 3.12, and 3.13.

For a browser check, run `irpf-local ui` and open a fresh tab on the local address. Use a separate browser profile with demo data only. Run the contents of `tests/browser_ui.js` in the developer console. The script changes the interface language and replaces form and upload state. It checks all seven modules, the drawer or collapsed sidebar, both languages, exact cents, clipboard values, a synthetic upload and the printable preview. Repeat at phone, tablet and desktop widths, including 960 and 961 pixels.

## Pull requests

1. Keep changes focused and covered by `unittest` cases.
2. Use Conventional Commits in English (`feat:`, `fix:`, `docs:`, `chore:`, `test:`).
3. Describe any tax-rule interpretation and the statute or official page that supports it.
4. Confirm the Zero-PII tests still pass.

## Tax-rule updates

Open a **Tax rule update** issue with:

- the calendar year affected
- the statute, normative instruction, or Receita Federal page
- the old and new values
- whether the change is verified against the official text

Do not paste personal filings into issues or pull requests.

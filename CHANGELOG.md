# Changelog

All notable changes to this project are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project uses [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.7.0] - 2026-12-23

### Changed

- Redesigned the lightweight editorial landing page (about 6.6 KB gzipped) with an interactive 2026 preview of Lei nº 15.270/2025. The landing page and app share light (`Papel Editorial`) and dark (`Grafite Obsidian`) themes.
- The web app at `/app/` now opens in `Modo Guiado`, a three-step guide in plain language. Switch to `Modo Completo` with one click.
- The app interface opens in under 200 ms while a background Web Worker (`pyodide-worker.js`) loads Pyodide. Requests queue automatically during startup and can be retried if loading fails.

### Fixed

- The status pill now fits inside the collapsed sidebar.
- The service worker no longer downloads Pyodide twice on the first visit.

## [0.6.0] - 2026-12-23

### Added

- `irpf-local mcp`, a standard-library Model Context Protocol server over stdio with eight tools and two read-only resources, `irpf://rules/2026` and `irpf://status`. The filesystem sandbox supports `--no-fs` and `--allowed-dir`. Imports use Zero-PII redaction.
- A bilingual editorial landing page and [zero-install web app](https://arthurffht.github.io/irpf-local/) on GitHub Pages. Pyodide (WebAssembly) runs the same Python tax engine in the browser. A service worker and manifest support offline use as a progressive web app.
- Save and reopen local `.irpf.json` projects in the web UI.
- An opt-in “Check for updates” action in the local web UI.
- A public [roadmap](ROADMAP.md).

### Fixed

- `update.py` now recommends `pip install --upgrade irpf-local`.

## [0.5.0] - 2026-12-23

### Added

- Caderno Fiscal in English and Brazilian Portuguese. The `PT-BR | EN` switch covers navigation, forms, validation, results, charts, exports, the rules reference, and the printable dossier, and retranslates loaded results without asking for the files again. The language comes from `?lang=`, then the saved choice, then the browser.
- Optional `lang` on `/api/*`, as a query parameter or JSON field. Without it, responses stay in Portuguese and keep every existing field. Money fields are identical in both languages.
- `irpf-local audit --lang en` for an English audit and dossier.
- Collapsible sidebar on desktop and a drawer on small screens, addressable modules (`#b3`, `#pgd`, ...), drop zones that list the expected columns, sales-versus-limit charts, reviewed-item progress in the audit, and copy buttons that confirm.

### Changed

- Rebuilt the Caderno Fiscal interface with new light and dark themes, inline SVG icons, and layouts from 360px to 1920px.
- Values copied for the PGD use a decimal comma. The *Discriminação* text stays in Portuguese in both languages because it is pasted into the official form.
- Amounts inside sentences are formatted as `R$ 1.234,56` (`R$ 1,234.56` in English). JSON money fields are still plain decimal strings.
- The Content-Security-Policy no longer allows inline styles, plugins, or a changed base URL.

### Fixed

- Two uploaded files with the same name no longer overwrite each other.
- Amounts typed as `4.000,00` are accepted in every field, and cents are no longer dropped.
- A refused `POST` no longer leaves its body to be read as the next request on the same connection.
- The dossier shows localized yes/no labels and identifies synthetic examples. Downloaded copies keep their own restrictive content security policy.
- Annual income and deduction audits work without demo data. An insufficient position no longer blocks the remaining portfolios in a combined audit.
- The drawer keeps keyboard focus, narrow screens wrap large savings, and invalid edits clear outdated results and warnings.
- Upload labels match accepted column names in both languages. Localized API errors no longer include raw diagnostics.
- Financial inputs reject non-finite numbers, including JSON constants.

## [0.4.0] - 2026-12-23

### Added

- `irpf-local deducoes` and the Caderno Fiscal **Completa vs. Simplificada** tab: desconto simplificado de 20% limitado a R$ 17.640,00, deduções legais (dependentes, saúde, educação, INSS, PGBL, pensão judicial e livro-caixa), redução anual do art. 11-A, IRRF/carnê-leão, imposto a pagar ou a restituir, alíquota efetiva e recomendação automática.
- `irpf-local cripto` for Brazilian-custody crypto: moving weighted-average cost, R$ 35.000,00 monthly exemption cliff, progressive capital-gains rates, DARF 4600, and PGD grupo 08 holdings.
- `irpf-local exterior` for Lei nº 14.754/2023: user-supplied PTAX, average cost in foreign currency and BRL, annual 15% tax, loss offset and carry-forward, and foreign-tax credit capped at the Brazilian 15% liability.
- `irpf-local audit` malha fina detector with severity, `legal_basis`, and remediation, plus `irpf-local audit --demo --export-html dossie.html` for a self-contained printable dossier.
- Caderno Fiscal tabs **Cripto & Exterior** and **Auditoria & Dossiê**, including print/PDF and HTML download, and PGD integration of crypto and foreign year-end positions.
- Caderno Fiscal visual overhaul: Papel Moeda / Tinta Escura palettes, editorial type, fluid layout from 360px to wide desktop, reduced-motion support, comparison bars, and printable dossier styling.

### Fixed

- Release workflow job **GitHub Release** now checks out the repository and passes `--repo` so `gh release` can publish wheel and sdist assets.

## [0.3.0] - 2026-12-23

### Added

- `irpf-local pgd` and the Caderno Fiscal **Fichas PGD** tab: year-end Bens e Direitos, rendimentos isentos (códigos 09, 20 e 26), JCP exclusivo (código 10), and monthly renda variável with copy buttons plus JSON/CSV/TXT export.
- Corporate actions (desdobramento, grupamento, bonificação) that preserve total cost basis and do not create DARF sales.
- B3 proventos parsing for dividendos, JCP, and rendimentos de FII, including Lei nº 15.270/2025 art. 6º-A alerts when the same payer exceeds R$ 50.000,00 in a month.
- End-to-end loopback UI tests, plugin manifest checks, and a tag-triggered release workflow for wheel and sdist artifacts.

## [0.2.0] - 2026-12-23

### Added

- Local Caderno Fiscal web UI via `irpf-local ui`, bound to loopback, with a per-process token, strict CSP, and the existing Decimal engine.
- Synthetic Zero-PII demo portfolio, B3 `.xlsx`/`.csv` upload, and client-side JSON/CSV export.
- `irpf-local update` with offline version/rules status and optional `--check-online` GitHub release check.
- Cross-platform CI smoke checks for the UI help, updater, and a live loopback health/API call.

## [0.1.1] - 2026-12-23

### Added

- Bilingual README hero sections, architecture diagram, comparison table, and verified CLI demos.
- Standard-library `scripts/generate_demo_b3.py` for a synthetic, Zero-PII B3 workbook.
- Cross-platform CI install of the built package plus live CLI smoke checks.

### Fixed

- Ship `2026.json`, `ativos_b3.json`, and `schema.json` inside the installed package so `pip install` works outside a source checkout.
- Reconfigure CLI stdout and stderr to UTF-8 so Windows consoles can print legal-basis text that includes U+2212.

## [0.1.0] - 2026-12-23

### Added

- Local-first CLI and Python library for Brazilian personal income tax (IRPF).
- Native standard-library reader for B3 `.xlsx` trade exports, with CSV fallback.
- Weighted average cost, isolated loss buckets, IRRF offsets, and DARF 6015 monthly assessment.
- Deterministic `Decimal` simulator for Lei nº 15.270/2025 arts. 3º-A, 6º-A, 11-A, and 16-A.
- Versioned 2026 tax rules with `legal_basis` citations.
- Zero-PII, offline-first design: core and CLI make no network calls.
- AI agent plugin manifests and skill for local, privacy-preserving use.

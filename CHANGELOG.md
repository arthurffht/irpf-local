# Changelog

All notable changes to this project are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project uses [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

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

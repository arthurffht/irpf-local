# Changelog

All notable changes to this project are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project uses [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.1.0] - 2026-12-23

### Added

- Local-first CLI and Python library for Brazilian personal income tax (IRPF).
- Native standard-library reader for B3 `.xlsx` trade exports, with CSV fallback.
- Weighted average cost, isolated loss buckets, IRRF offsets, and DARF 6015 monthly assessment.
- Deterministic `Decimal` simulator for Lei nº 15.270/2025 arts. 3º-A, 6º-A, 11-A, and 16-A.
- Versioned 2026 tax rules with `legal_basis` citations.
- Zero-PII, offline-first design: core and CLI make no network calls.
- AI agent plugin manifests and skill for local, privacy-preserving use.

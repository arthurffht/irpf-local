# Security and privacy policy

## Zero-PII and offline-first

`irpf-local` is designed so that tax inputs never need to leave the user's machine.

- The core library and default CLI make **zero network calls**.
- There is no telemetry, crash reporting, or analytics.
- `irpf-local ui` binds to loopback (`127.0.0.1`) by default, serves only local assets, checks the `Host` header, requires a per-process token on `POST /api/*`, and sends a strict Content-Security-Policy without `unsafe-inline`.
- `irpf-local update` stays offline unless the user passes `--check-online`.
- Brokerage spreadsheets, CSV files, and `posicao_inicial.json` are read locally and are not uploaded to a remote service.
- The project does not ask for CPF, account passwords, or broker credentials.
- Tests include a socket guard that fails if core or default CLI flows open a network socket.

If a future contribution adds networking, it must be rejected unless it is an optional, clearly separated tool that is off by default. The default CLI path stays offline.

## Supported versions

| Version | Supported |
| ------- | --------- |
| 0.5.x   | Yes       |
| 0.4.x   | No        |
| 0.3.x   | No        |
| 0.2.x   | No        |
| 0.1.x   | No        |

## Reporting a vulnerability

Please report security or privacy issues privately through GitHub Security Advisories on
[arthurffht/irpf-local](https://github.com/arthurffht/irpf-local/security/advisories/new).

Include:

- a description of the issue
- steps to reproduce with **synthetic** data only
- the affected version

Do **not** attach real brokerage notes, tax returns, or documents that contain personal data.

## What this software is not

This project is an independent calculator. It is not affiliated with the Receita Federal, B3, or any broker. Outputs are estimates for review by the taxpayer or a qualified professional, not official filings.

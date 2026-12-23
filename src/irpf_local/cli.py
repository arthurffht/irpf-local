"""Command-line interface for irpf-local."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

from irpf_local import __version__
from irpf_local.darf import report_to_dict, run_b3
from irpf_local.decimal_utils import parse_decimal_text
from irpf_local.lei_15270 import simular_2026
from irpf_local.rules_loader import RulesError, check_rules


def _configure_stdio() -> None:
    """Keep Portuguese legal text printable on Windows consoles."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if not callable(reconfigure):
            continue
        try:
            reconfigure(encoding="utf-8", errors="replace")
        except (OSError, ValueError, AttributeError):
            continue


def _money_arg(value: str) -> str:
    parse_decimal_text(value, name="valor")
    return value


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="irpf-local",
        description="Local-first Brazilian IRPF calculator (offline, Zero-PII).",
    )
    parser.add_argument("--version", action="version", version=f"irpf-local {__version__}")
    sub = parser.add_subparsers(dest="command")

    sub.add_parser("info", help="Show package information")

    rules = sub.add_parser("rules", help="Tax-rule commands")
    rules_sub = rules.add_subparsers(dest="rules_command")
    rules_sub.add_parser("check", help="Validate bundled 2026 rules")

    b3 = sub.add_parser("b3", help="Assess DARF 6015 from B3 xlsx/csv files")
    b3.add_argument("files", nargs="+", type=Path, help="Trade export files")
    b3.add_argument("--posicao-inicial", type=Path, default=None)
    b3.add_argument("--json", action="store_true")

    pgd = sub.add_parser("pgd", help="Build a copy-ready Receita Federal PGD report")
    pgd.add_argument("files", nargs="*", type=Path, help="B3 xlsx/csv files")
    pgd.add_argument("--year", type=int, default=2026)
    pgd.add_argument("--posicao-inicial", type=Path, default=None)
    pgd.add_argument("--json", action="store_true")
    pgd.add_argument("--demo", action="store_true", help="Use the synthetic Zero-PII portfolio")

    sim = sub.add_parser("simular-2026", help="Simulate Lei 15.270/2025 for calendar year 2026")
    sim.add_argument("--renda-mensal", type=_money_arg)
    sim.add_argument("--renda-anual", type=_money_arg)
    sim.add_argument("--dividendos-mensais", type=_money_arg)
    sim.add_argument("--json", action="store_true")

    ui = sub.add_parser("ui", help="Open the local Caderno Fiscal web interface")
    ui.add_argument("--port", type=int, default=8765, help="Loopback port (default: 8765)")
    ui.add_argument("--no-open", action="store_true", help="Do not open a browser window")
    ui.add_argument(
        "--host",
        default="127.0.0.1",
        help="Loopback address only (default: 127.0.0.1)",
    )

    update = sub.add_parser("update", help="Show installed version and offline update instructions")
    update.add_argument(
        "--check-online",
        action="store_true",
        help="Opt in to a GitHub releases check with a 5s timeout",
    )
    return parser


def _print_info() -> None:
    print(f"irpf-local {__version__}")
    print("Local-first Brazilian IRPF calculator")
    print("Runtime: Python standard library only")
    print("Network: disabled in core and default CLI")
    print("PGD: irpf-local pgd arquivo.xlsx --year 2026")
    print("UI: irpf-local ui  (loopback only)")
    print("Update: irpf-local update")
    print("License: MIT")
    print("Repository: https://github.com/arthurffht/irpf-local")


def _print_b3_text(payload: dict) -> None:
    print(f"Eventos lidos: {payload['eventos']}")
    for month in payload["meses"]:
        print(
            f"{month['ano_mes']} DARF {month['codigo_darf']} "
            f"vendas_acoes={month['vendas_acoes_swing']} "
            f"isencao={month['isencao_acoes']} "
            f"imposto={month['imposto_apos_irrf']} "
            f"pagar={month['darf_a_pagar']} "
            f"acumulado={month['darf_acumulado_proximo']}"
        )
    print(f"DARF acumulado residual: {payload['darf_acumulado']}")
    print(
        "Aviso: estimativa independente. Não substitui profissional habilitado "
        "(Decreto-Lei nº 9.295/1946)."
    )


def _print_sim_text(payload: dict) -> None:
    print(payload["lei"])
    for item in payload["itens"]:
        print(f"{item['codigo']}: {item['valor']} [{item['verification_status']}]")
    print(payload["disclaimer"])


def main(argv: Sequence[str] | None = None) -> int:
    _configure_stdio()
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)
    if args.command is None:
        parser.print_help()
        return 0
    try:
        if args.command == "info":
            _print_info()
            return 0
        if args.command == "rules":
            if args.rules_command != "check":
                parser.parse_args(["rules", "--help"])
                return 2
            result = check_rules()
            print(
                f"rules ok: year={result['ano_calendario']} "
                f"version={result['versao']} darf={result['darf']} "
                f"ativos={result['ativos']}"
            )
            return 0
        if args.command == "b3":
            report = run_b3(list(args.files), posicao_inicial=args.posicao_inicial)
            payload = report_to_dict(report)
            if args.json:
                json.dump(payload, sys.stdout, ensure_ascii=False, indent=2)
                sys.stdout.write("\n")
            else:
                _print_b3_text(payload)
            return 0
        if args.command == "pgd":
            from irpf_local.demo_portfolio import write_demo_xlsx
            from irpf_local.pgd import build_pgd_report

            files = list(args.files)
            tmp_dir = None
            try:
                if args.demo:
                    import tempfile

                    tmp_dir = tempfile.TemporaryDirectory(prefix="irpf-pgd-demo-")
                    files = [write_demo_xlsx(Path(tmp_dir.name) / "demo-carteira.xlsx")]
                if not files:
                    raise ValueError("informe arquivos B3 ou use --demo")
                payload = build_pgd_report(
                    files,
                    year=args.year,
                    posicao_inicial=args.posicao_inicial,
                )
            finally:
                if tmp_dir is not None:
                    tmp_dir.cleanup()
            if args.json:
                json.dump(payload, sys.stdout, ensure_ascii=False, indent=2)
                sys.stdout.write("\n")
            else:
                sys.stdout.write(payload["texto"])
            return 0
        if args.command == "ui":
            from irpf_local.web_server import run_ui

            return run_ui(host=args.host, port=args.port, open_browser=not args.no_open)
        if args.command == "update":
            from irpf_local.update import (
                check_online,
                format_offline_report,
                format_online_report,
                installed_status,
            )

            status = installed_status()
            print(format_offline_report(status))
            if args.check_online:
                print(format_online_report(check_online()))
            return 0 if status["regras"].get("ok") else 1
        if args.command == "simular-2026":
            payload = simular_2026(
                renda_mensal=(
                    parse_decimal_text(args.renda_mensal, name="renda_mensal")
                    if args.renda_mensal is not None
                    else None
                ),
                renda_anual=(
                    parse_decimal_text(args.renda_anual, name="renda_anual")
                    if args.renda_anual is not None
                    else None
                ),
                dividendos_mensais=(
                    parse_decimal_text(args.dividendos_mensais, name="dividendos_mensais")
                    if args.dividendos_mensais is not None
                    else None
                ),
            )
            if args.json:
                json.dump(payload, sys.stdout, ensure_ascii=False, indent=2)
                sys.stdout.write("\n")
            else:
                _print_sim_text(payload)
            return 0
    except (RulesError, ValueError, FileNotFoundError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    parser.print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())

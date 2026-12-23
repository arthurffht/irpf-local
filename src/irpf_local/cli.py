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
    pgd.add_argument("--cripto", type=Path, default=None, help="CSV/JSON de criptoativos")
    pgd.add_argument("--exterior", type=Path, default=None, help="CSV/JSON de investimentos no exterior")
    pgd.add_argument("--prejuizo-exterior-anterior", type=_money_arg, default="0")

    deducoes = sub.add_parser("deducoes", help="Compare declaração completa vs simplificada")
    deducoes.add_argument("--renda-anual", type=_money_arg)
    deducoes.add_argument("--dependentes", type=int, default=0)
    deducoes.add_argument("--despesas-medicas", type=_money_arg, default="0")
    deducoes.add_argument("--educacao", action="append", default=[], type=_money_arg)
    deducoes.add_argument("--pessoas-educacao", type=int, default=1)
    deducoes.add_argument("--inss", type=_money_arg, default="0")
    deducoes.add_argument("--pgbl", type=_money_arg, default="0")
    deducoes.add_argument("--pensao", type=_money_arg, default="0")
    deducoes.add_argument("--livro-caixa", type=_money_arg, default="0")
    deducoes.add_argument("--irrf", type=_money_arg, default="0")
    deducoes.add_argument("--carne-leao", type=_money_arg, default="0")
    deducoes.add_argument("--json-input", type=Path, default=None)
    deducoes.add_argument("--demo", action="store_true")
    deducoes.add_argument("--format", choices=("text", "json"), default="text")
    deducoes.add_argument("--json", action="store_true")

    cripto = sub.add_parser("cripto", help="Assess Brazilian-custody crypto gains")
    cripto.add_argument("--file", type=Path, default=None)
    cripto.add_argument("--year", type=int, default=2026)
    cripto.add_argument("--demo", action="store_true")
    cripto.add_argument("--format", choices=("text", "json", "csv"), default="text")
    cripto.add_argument("--json", action="store_true")

    exterior = sub.add_parser("exterior", help="Assess foreign investments under Lei 14.754/2023")
    exterior.add_argument("--file", type=Path, default=None)
    exterior.add_argument("--year", type=int, default=2026)
    exterior.add_argument("--prejuizo-anterior", type=_money_arg, default="0")
    exterior.add_argument("--demo", action="store_true")
    exterior.add_argument("--format", choices=("text", "json", "csv"), default="text")
    exterior.add_argument("--json", action="store_true")

    audit = sub.add_parser("audit", help="Detect malha fina risks and optionally export a dossier")
    audit.add_argument("--demo", action="store_true")
    audit.add_argument("--year", type=int, default=2026)
    audit.add_argument("--b3", nargs="*", type=Path, default=None)
    audit.add_argument("--cripto", type=Path, default=None)
    audit.add_argument("--exterior", type=Path, default=None)
    audit.add_argument("--deducoes", type=Path, default=None)
    audit.add_argument("--renda-anual", type=_money_arg, default=None)
    audit.add_argument("--format", choices=("text", "json"), default="text")
    audit.add_argument("--json", action="store_true")
    audit.add_argument("--export-html", type=Path, default=None)
    audit.add_argument(
        "--lang",
        choices=("pt-BR", "en"),
        default="pt-BR",
        help="Language of the findings and of the HTML dossier (default: pt-BR)",
    )

    sim = sub.add_parser("simular-2026", help="Simulate Lei 15.270/2025 for calendar year 2026")
    sim.add_argument("--renda-mensal", type=_money_arg)
    sim.add_argument("--renda-anual", type=_money_arg)
    sim.add_argument("--dividendos-mensais", type=_money_arg)
    sim.add_argument("--json", action="store_true")

    mcp = sub.add_parser("mcp", help="Serve Model Context Protocol over stdio")
    mcp.add_argument("--no-fs", action="store_true", help="Disable file imports")
    mcp.add_argument("--allowed-dir", type=Path, action="append", default=[], metavar="DIR",
                     help="Restrict imports to this directory (repeatable)")

    ui = sub.add_parser("ui", aliases=["web"], help="Open the local Caderno Fiscal web interface")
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
    print("Deduções: irpf-local deducoes --demo")
    print("Cripto: irpf-local cripto --demo")
    print("Exterior: irpf-local exterior --demo")
    print("Auditoria: irpf-local audit --demo")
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


def _emit(payload: dict, *, fmt: str, as_json: bool, text_key: str = "texto") -> None:
    chosen = "json" if as_json else fmt
    if chosen == "json":
        json.dump(payload, sys.stdout, ensure_ascii=False, indent=2)
        sys.stdout.write("\n")
        return
    if chosen == "csv":
        sys.stdout.write(payload.get("csv") or "")
        return
    sys.stdout.write(payload.get(text_key) or "")


def _run_deducoes(args: argparse.Namespace) -> int:
    from irpf_local.deducoes import comparar_modelos, demo_deducoes, render_deducoes_text

    if args.demo:
        payload = demo_deducoes()
    else:
        data: dict = {}
        if args.json_input is not None:
            raw = json.loads(args.json_input.read_text(encoding="utf-8"), parse_float=_reject_cli_float, parse_constant=_reject_cli_float)
            if not isinstance(raw, dict):
                raise ValueError("JSON de deduções deve ser um objeto")
            data = raw
        renda = data.get("renda_tributavel_anual", args.renda_anual)
        if renda is None:
            raise ValueError("informe --renda-anual, --json-input ou --demo")
        payload = comparar_modelos(
            renda_tributavel_anual=renda,
            dependentes=data.get("dependentes", args.dependentes),
            despesas_medicas=data.get("despesas_medicas", args.despesas_medicas),
            despesas_educacao=data.get("despesas_educacao", args.educacao or None),
            pessoas_educacao=data.get("pessoas_educacao", args.pessoas_educacao),
            inss=data.get("inss", args.inss),
            pgbl=data.get("pgbl", args.pgbl),
            pensao_alimenticia=data.get("pensao_alimenticia", args.pensao),
            livro_caixa=data.get("livro_caixa", args.livro_caixa),
            irrf_retido=data.get("irrf_retido", args.irrf),
            carne_leao=data.get("carne_leao", args.carne_leao),
        )
        payload["texto"] = render_deducoes_text(payload)
    if "texto" not in payload:
        payload["texto"] = render_deducoes_text(payload)
    _emit(payload, fmt=args.format, as_json=args.json)
    return 0


def _reject_cli_float(value: str):
    raise ValueError(f"JSON floating-point number {value!r} is not allowed; store decimals as strings")


def _run_cripto(args: argparse.Namespace) -> int:
    from irpf_local.cripto import assess_cripto_path
    from irpf_local.demo_v040 import write_demo_cripto_csv

    tmp_dir = None
    try:
        path = args.file
        if args.demo:
            import tempfile

            tmp_dir = tempfile.TemporaryDirectory(prefix="irpf-cripto-demo-")
            path = write_demo_cripto_csv(Path(tmp_dir.name) / "demo-cripto.csv")
        if path is None:
            raise ValueError("informe --file ou --demo")
        payload = assess_cripto_path(path, year=args.year)
        if args.demo:
            payload["origem"] = "demo-zero-pii"
    finally:
        if tmp_dir is not None:
            tmp_dir.cleanup()
    _emit(payload, fmt=args.format, as_json=args.json)
    return 0


def _run_exterior(args: argparse.Namespace) -> int:
    from irpf_local.demo_v040 import write_demo_exterior_csv
    from irpf_local.exterior import assess_exterior_path

    tmp_dir = None
    try:
        path = args.file
        if args.demo:
            import tempfile

            tmp_dir = tempfile.TemporaryDirectory(prefix="irpf-exterior-demo-")
            path = write_demo_exterior_csv(Path(tmp_dir.name) / "demo-exterior.csv")
        if path is None:
            raise ValueError("informe --file ou --demo")
        payload = assess_exterior_path(
            path,
            year=args.year,
            prejuizo_anterior=args.prejuizo_anterior,
        )
        if args.demo:
            payload["origem"] = "demo-zero-pii"
    finally:
        if tmp_dir is not None:
            tmp_dir.cleanup()
    _emit(payload, fmt=args.format, as_json=args.json)
    return 0


def _run_audit(args: argparse.Namespace) -> int:
    from irpf_local.audit import run_audit
    from irpf_local.dossie import write_dossie_html

    deducoes = None
    if args.deducoes is not None:
        raw = json.loads(args.deducoes.read_text(encoding="utf-8"), parse_float=_reject_cli_float, parse_constant=_reject_cli_float)
        if not isinstance(raw, dict):
            raise ValueError("JSON de deduções deve ser um objeto")
        deducoes = raw
    payload = run_audit(
        year=args.year,
        b3_files=list(args.b3 or []),
        cripto_file=args.cripto,
        exterior_file=args.exterior,
        deducoes=deducoes,
        renda_anual=parse_decimal_text(args.renda_anual) if args.renda_anual is not None else None,
        demo=args.demo,
        lang=args.lang,
    )
    if args.export_html is not None:
        write_dossie_html(args.export_html, payload)
    _emit(payload, fmt=args.format, as_json=args.json)
    return 0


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
                if not files and args.cripto is None and args.exterior is None:
                    raise ValueError("informe arquivos B3, --cripto, --exterior ou use --demo")
                if not files:
                    files = []
                payload = build_pgd_report(
                    files,
                    year=args.year,
                    posicao_inicial=args.posicao_inicial,
                    cripto_file=args.cripto,
                    exterior_file=args.exterior,
                    prejuizo_exterior_anterior=args.prejuizo_exterior_anterior,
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
        if args.command == "mcp":
            from irpf_local.mcp_server import serve

            serve(sys.stdin.buffer, sys.stdout.buffer, args.no_fs, args.allowed_dir)
            return 0
        if args.command in ("ui", "web"):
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
        if args.command == "deducoes":
            return _run_deducoes(args)
        if args.command == "cripto":
            return _run_cripto(args)
        if args.command == "exterior":
            return _run_exterior(args)
        if args.command == "audit":
            return _run_audit(args)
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
    except (RulesError, ValueError, TypeError, OSError) as exc:
        if args.command == "audit":
            from irpf_local.i18n import localize_error

            print(localize_error(str(exc), args.lang), file=sys.stderr)
        else:
            print(f"error: {exc}", file=sys.stderr)
        return 1
    parser.print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Generate a synthetic B3 trade workbook for demos and CI.

Uses only the Python standard library. Tickers, dates, and amounts are
fictional sample data with no personal information.
"""

from __future__ import annotations

import argparse
import sys
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

B3_HEADER = [
    "Data do Negócio",
    "Tipo de Movimentação",
    "Mercado",
    "Prazo/Vencimento",
    "Instituição",
    "Código de Negociação",
    "Quantidade",
    "Preço",
    "Valor",
]

# Synthetic swing trades: January stays inside the R$ 20,000.00 exemption;
# February stock sales exceed the cliff so DARF 6015 math is visible.
DEMO_ROWS = [
    B3_HEADER,
    ["05/01/2026", "Compra", "Mercado à Vista", "", "CORRETORA DEMO", "PETR4", "200", "28,50", "5.700,00"],
    ["20/01/2026", "Venda", "Mercado à Vista", "", "CORRETORA DEMO", "PETR4", "100", "32,00", "3.200,00"],
    ["03/02/2026", "Compra", "Mercado à Vista", "", "CORRETORA DEMO", "VALE3", "400", "60,00", "24.000,00"],
    ["18/02/2026", "Venda", "Mercado à Vista", "", "CORRETORA DEMO", "VALE3", "400", "62,50", "25.000,00"],
]


def _col_letter(index: int) -> str:
    index += 1
    letters: list[str] = []
    while index:
        index, rem = divmod(index - 1, 26)
        letters.append(chr(65 + rem))
    return "".join(reversed(letters))


def write_xlsx(path: Path, rows: list[list[str]]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    strings: list[str] = []
    string_index: dict[str, int] = {}

    def sst(value: str) -> int:
        if value not in string_index:
            string_index[value] = len(strings)
            strings.append(value)
        return string_index[value]

    sheet_rows = []
    for r_idx, row in enumerate(rows, start=1):
        cells = []
        for c_idx, value in enumerate(row):
            ref = f"{_col_letter(c_idx)}{r_idx}"
            idx = sst(value)
            cells.append(f'<c r="{ref}" t="s"><v>{idx}</v></c>')
        sheet_rows.append(f'<row r="{r_idx}">{"".join(cells)}</row>')

    workbook = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"
 xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
  <sheets><sheet name="Negociacao" sheetId="1" r:id="rId1"/></sheets>
</workbook>
"""
    rels = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>
</Relationships>
"""
    workbook_rels = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>
  <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/sharedStrings" Target="sharedStrings.xml"/>
</Relationships>
"""
    sheet = (
        """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
  <sheetData>
"""
        + "\n".join(sheet_rows)
        + """
  </sheetData>
</worksheet>
"""
    )
    sst_xml = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        f'count="{len(strings)}" uniqueCount="{len(strings)}">',
    ]
    for value in strings:
        sst_xml.append(f"<si><t>{escape(value)}</t></si>")
    sst_xml.append("</sst>")
    content_types = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>
  <Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>
  <Override PartName="/xl/sharedStrings.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sharedStrings+xml"/>
</Types>
"""
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("[Content_Types].xml", content_types)
        archive.writestr("_rels/.rels", rels)
        archive.writestr("xl/workbook.xml", workbook)
        archive.writestr("xl/_rels/workbook.xml.rels", workbook_rels)
        archive.writestr("xl/worksheets/sheet1.xml", sheet)
        archive.writestr("xl/sharedStrings.xml", "\n".join(sst_xml))
    return path


def _ensure_src_on_path() -> None:
    src = Path(__file__).resolve().parents[1] / "src"
    if src.is_dir():
        src_text = str(src)
        if src_text not in sys.path:
            sys.path.insert(0, src_text)


def run_demo(path: Path) -> int:
    _ensure_src_on_path()
    from irpf_local.cli import main

    return main(["b3", str(path)])


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Write a synthetic B3 .xlsx workbook with fictional trades.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("demo-b3-sintetico.xlsx"),
        help="Destination .xlsx path (default: demo-b3-sintetico.xlsx)",
    )
    parser.add_argument(
        "--run",
        action="store_true",
        help="After writing the workbook, run irpf-local b3 on it",
    )
    parser.add_argument(
        "--completo",
        action="store_true",
        help="Write the full Zero-PII demo with corporate actions and proventos",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.completo:
        _ensure_src_on_path()
        from irpf_local.demo_portfolio import write_demo_xlsx

        output = write_demo_xlsx(args.output)
    else:
        output = write_xlsx(args.output, DEMO_ROWS)
    print(f"wrote synthetic B3 workbook: {output}")
    print("no personal data: fictional tickers, institution, dates, and amounts")
    if args.run:
        return run_demo(output)
    print(f"next: irpf-local b3 {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

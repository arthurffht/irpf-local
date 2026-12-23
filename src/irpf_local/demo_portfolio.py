"""Synthetic Zero-PII B3 portfolio used by the local web UI demo."""

from __future__ import annotations

import csv
import io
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

# Fictional trades covering exemption, DARF due, sub-R$ 10 accumulation,
# day trade, FII/FIAGRO, and isolated loss buckets. No personal data.
DEMO_ROWS: list[list[str]] = [
    B3_HEADER,
    ["05/01/2026", "Compra", "Mercado à Vista", "", "CORRETORA DEMO", "PETR4", "200", "28,50", "5.700,00"],
    ["20/01/2026", "Venda", "Mercado à Vista", "", "CORRETORA DEMO", "PETR4", "100", "32,00", "3.200,00"],
    ["03/02/2026", "Compra", "Mercado à Vista", "", "CORRETORA DEMO", "VALE3", "400", "60,00", "24.000,00"],
    ["18/02/2026", "Venda", "Mercado à Vista", "", "CORRETORA DEMO", "VALE3", "400", "62,50", "25.000,00"],
    ["04/03/2026", "Compra", "Mercado à Vista", "", "CORRETORA DEMO", "ITUB4", "700", "30,00", "21.000,00"],
    ["19/03/2026", "Venda", "Mercado à Vista", "", "CORRETORA DEMO", "ITUB4", "700", "30,10", "21.070,00"],
    ["08/04/2026", "Compra", "Mercado à Vista", "", "CORRETORA DEMO", "PETR4", "100", "32,00", "3.200,00"],
    ["08/04/2026", "Venda", "Mercado à Vista", "", "CORRETORA DEMO", "PETR4", "100", "33,00", "3.300,00"],
    ["10/04/2026", "Compra", "Mercado à Vista", "", "CORRETORA DEMO", "HGLG11", "50", "160,00", "8.000,00"],
    ["22/04/2026", "Venda", "Mercado à Vista", "", "CORRETORA DEMO", "HGLG11", "50", "170,00", "8.500,00"],
    ["06/05/2026", "Venda", "Mercado à Vista", "", "CORRETORA DEMO", "PETR4", "100", "25,00", "2.500,00"],
    ["12/05/2026", "Compra", "Mercado à Vista", "", "CORRETORA DEMO", "WEGE3", "50", "40,00", "2.000,00"],
    ["12/05/2026", "Venda", "Mercado à Vista", "", "CORRETORA DEMO", "WEGE3", "50", "38,00", "1.900,00"],
    ["15/05/2026", "Compra", "Mercado à Vista", "", "CORRETORA DEMO", "MXRF11", "100", "10,00", "1.000,00"],
    ["27/05/2026", "Venda", "Mercado à Vista", "", "CORRETORA DEMO", "MXRF11", "100", "9,00", "900,00"],
    ["03/06/2026", "Compra", "Mercado à Vista", "", "CORRETORA DEMO", "VGIA11", "80", "9,50", "760,00"],
    ["18/06/2026", "Venda", "Mercado à Vista", "", "CORRETORA DEMO", "VGIA11", "80", "10,20", "816,00"],
]


def demo_csv_text() -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(
        [
            "data",
            "lado",
            "ticker",
            "quantidade",
            "preco",
            "mercado",
            "instituicao",
            "taxas",
        ]
    )
    for row in DEMO_ROWS[1:]:
        writer.writerow(
            [
                row[0],
                row[1],
                row[5],
                row[6],
                row[7],
                row[2],
                row[4],
                "0",
            ]
        )
    return buffer.getvalue()


def _col_letter(index: int) -> str:
    index += 1
    letters: list[str] = []
    while index:
        index, rem = divmod(index - 1, 26)
        letters.append(chr(65 + rem))
    return "".join(reversed(letters))


def write_demo_xlsx(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    strings: list[str] = []
    string_index: dict[str, int] = {}

    def sst(value: str) -> int:
        if value not in string_index:
            string_index[value] = len(strings)
            strings.append(value)
        return string_index[value]

    sheet_rows = []
    for r_idx, row in enumerate(DEMO_ROWS, start=1):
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


def write_demo_csv(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(demo_csv_text(), encoding="utf-8")
    return path

"""Native .xlsx reader for B3 trade exports. Uses zipfile and ElementTree only."""

from __future__ import annotations

import zipfile
from datetime import date, datetime, timedelta
from pathlib import Path
from xml.etree import ElementTree as ET

from irpf_local.decimal_utils import parse_decimal_text, to_decimal
from irpf_local.normalize import TradeEvent, normalize_row

NS_MAIN = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
NS_REL = {"r": "http://schemas.openxmlformats.org/package/2006/relationships"}
NS_OFFICE_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
EXCEL_EPOCH = date(1899, 12, 30)


class XlsxError(ValueError):
    """Raised when a workbook cannot be parsed as a B3 trade export."""


def _col_index(cell_ref: str) -> int:
    letters = "".join(ch for ch in cell_ref if ch.isalpha())
    if not letters:
        raise XlsxError(f"invalid cell reference: {cell_ref}")
    index = 0
    for char in letters:
        index = index * 26 + (ord(char.upper()) - 64)
    return index - 1


def _excel_serial_to_date(serial: str) -> date:
    number = to_decimal(serial, name="excel_serial")
    days = int(number)
    return EXCEL_EPOCH + timedelta(days=days)


def _local(tag: str) -> str:
    if "}" in tag:
        return tag.rsplit("}", 1)[1]
    return tag


def _read_xml(archive: zipfile.ZipFile, name: str) -> ET.Element:
    try:
        payload = archive.read(name)
    except KeyError as exc:
        raise XlsxError(f"missing {name} in workbook") from exc
    return ET.fromstring(payload)


def _shared_strings(archive: zipfile.ZipFile) -> list[str]:
    if "xl/sharedStrings.xml" not in archive.namelist():
        return []
    root = _read_xml(archive, "xl/sharedStrings.xml")
    values: list[str] = []
    for item in root:
        if _local(item.tag) != "si":
            continue
        texts = [
            node.text or ""
            for node in item.iter()
            if _local(node.tag) == "t"
        ]
        values.append("".join(texts))
    return values


def _first_sheet_path(archive: zipfile.ZipFile) -> str:
    workbook = _read_xml(archive, "xl/workbook.xml")
    sheets = [
        node
        for node in workbook.iter()
        if _local(node.tag) == "sheet"
    ]
    if not sheets:
        raise XlsxError("workbook has no sheets")
    rel_id = sheets[0].attrib.get(f"{{{NS_OFFICE_REL}}}id") or sheets[0].attrib.get("id")
    if not rel_id:
        return "xl/worksheets/sheet1.xml"
    rels = _read_xml(archive, "xl/_rels/workbook.xml.rels")
    for rel in rels:
        if rel.attrib.get("Id") == rel_id:
            target = rel.attrib.get("Target", "worksheets/sheet1.xml")
            if target.startswith("/"):
                return target.lstrip("/")
            if target.startswith("xl/"):
                return target
            return f"xl/{target}"
    return "xl/worksheets/sheet1.xml"


def _cell_text(cell: ET.Element, shared: list[str]) -> str:
    cell_type = cell.attrib.get("t")
    if cell_type == "inlineStr":
        texts = [node.text or "" for node in cell.iter() if _local(node.tag) == "t"]
        return "".join(texts).strip()
    value_node = None
    for child in cell:
        if _local(child.tag) == "v":
            value_node = child
            break
        if _local(child.tag) == "is":
            texts = [node.text or "" for node in child.iter() if _local(node.tag) == "t"]
            return "".join(texts).strip()
    raw = (value_node.text or "").strip() if value_node is not None else ""
    if cell_type == "s":
        if not raw:
            return ""
        index = int(raw)
        try:
            return shared[index]
        except IndexError as exc:
            raise XlsxError(f"shared string index {index} is out of range") from exc
    return raw


def read_sheet_rows(path: Path) -> list[list[str]]:
    if path.suffix.lower() != ".xlsx":
        raise XlsxError(f"{path} is not an .xlsx file")
    if not path.is_file():
        raise XlsxError(f"file not found: {path}")
    try:
        archive = zipfile.ZipFile(path)
    except zipfile.BadZipFile as exc:
        raise XlsxError(f"{path} is not a valid xlsx archive") from exc
    with archive:
        shared = _shared_strings(archive)
        sheet = _read_xml(archive, _first_sheet_path(archive))
        rows: list[list[str]] = []
        for row in sheet.iter():
            if _local(row.tag) != "row":
                continue
            cells: dict[int, str] = {}
            max_index = -1
            for cell in row:
                if _local(cell.tag) != "c":
                    continue
                ref = cell.attrib.get("r", "")
                index = _col_index(ref) if ref else max_index + 1
                cells[index] = _cell_text(cell, shared)
                if index > max_index:
                    max_index = index
            if max_index < 0:
                continue
            rows.append([cells.get(i, "") for i in range(max_index + 1)])
        return rows


def _looks_like_header(row: list[str]) -> bool:
    joined = " ".join(row).casefold()
    markers = (
        "data",
        "ticker",
        "código",
        "codigo",
        "quantidade",
        "preço",
        "preco",
        "movimentação",
        "movimentacao",
        "c/v",
    )
    return any(marker in joined for marker in markers)


def _header_map(header: list[str]) -> dict[str, int]:
    mapping: dict[str, int] = {}
    aliases = {
        "data": ("data do negócio", "data do negocio", "data negócio", "data", "data pregão", "data pregao"),
        "lado": ("tipo de movimentação", "tipo de movimentacao", "c/v", "lado", "movimentação", "movimentacao"),
        "mercado": ("mercado", "tipo mercado", "tipo de mercado"),
        "prazo": ("prazo/vencimento", "prazo", "vencimento"),
        "instituicao": ("instituição", "instituicao", "corretora"),
        "ticker": ("código de negociação", "codigo de negociacao", "código da negociação", "ticker", "ativo", "código"),
        "quantidade": ("quantidade", "qtde", "qtd"),
        "preco": ("preço", "preco", "preço / ajuste", "preco / ajuste", "preço médio"),
        "valor": ("valor", "valor da operação", "valor da operacao", "valor operação"),
        "taxas": ("taxas", "taxa", "corretagem", "custos", "emolumentos"),
        "obs": ("obs", "obs.", "observação", "observacao", "d/c"),
    }
    normalized = [col.strip().casefold() for col in header]
    for field, names in aliases.items():
        for index, col in enumerate(normalized):
            if col in names:
                mapping[field] = index
                break
    return mapping


def _parse_date(raw: str) -> date:
    text = raw.strip()
    if not text:
        raise XlsxError("trade date is empty")
    if text.isdigit() or _is_decimal_serial(text):
        return _excel_serial_to_date(text)
    for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y", "%d/%m/%y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    raise XlsxError(f"unrecognized date: {raw}")


def _is_decimal_serial(text: str) -> bool:
    try:
        number = to_decimal(text, name="serial")
    except (ValueError, TypeError):
        return False
    return number > 20000 and number < 80000 and "." not in text and "," not in text


def _row_to_event(row: list[str], header: dict[str, int], source: str) -> TradeEvent | None:
    def cell(field: str) -> str:
        index = header.get(field)
        if index is None or index >= len(row):
            return ""
        return row[index].strip()

    ticker = cell("ticker")
    if not ticker:
        return None
    lado = cell("lado")
    if not lado:
        return None
    data = _parse_date(cell("data"))
    quantidade = parse_decimal_text(cell("quantidade"), name="quantidade")
    preco_raw = cell("preco")
    valor_raw = cell("valor")
    if preco_raw:
        preco = parse_decimal_text(preco_raw, name="preco")
    elif valor_raw:
        valor = parse_decimal_text(valor_raw, name="valor")
        preco = valor / quantidade
    else:
        raise XlsxError(f"missing price for {ticker} on {data.isoformat()}")
    taxas = parse_decimal_text(cell("taxas"), name="taxas") if cell("taxas") else to_decimal("0")
    return normalize_row(
        data=data,
        ticker=ticker,
        lado=lado,
        quantidade=quantidade,
        preco=preco,
        mercado=cell("mercado") or "VISTA",
        instituicao=cell("instituicao"),
        taxas=taxas,
        observacao=cell("obs"),
        source=source,
    )


def read_b3_xlsx(path: Path) -> list[TradeEvent]:
    rows = read_sheet_rows(path)
    if not rows:
        return []
    header_index = 0
    for index, row in enumerate(rows[:10]):
        if _looks_like_header(row):
            header_index = index
            break
    header = _header_map(rows[header_index])
    required = ("data", "lado", "ticker", "quantidade")
    missing = [field for field in required if field not in header]
    if missing:
        raise XlsxError(
            f"{path} is missing columns {', '.join(missing)}; "
            "expected a B3 Área do Investidor or brokerage trade export"
        )
    events: list[TradeEvent] = []
    for row in rows[header_index + 1 :]:
        if not any(cell.strip() for cell in row):
            continue
        event = _row_to_event(row, header, source=path.name)
        if event is not None:
            events.append(event)
    return events


def merge_trade_files(paths: list[Path]) -> list[TradeEvent]:
    merged: list[TradeEvent] = []
    seen: set[tuple[str, ...]] = set()
    for path in paths:
        suffix = path.suffix.lower()
        if suffix == ".xlsx":
            events = read_b3_xlsx(path)
        elif suffix == ".csv":
            from irpf_local.normalize import read_trades_csv

            events = read_trades_csv(path)
        else:
            raise XlsxError(f"unsupported file type: {path}")
        for event in events:
            key = event.dedup_key()
            if key in seen:
                continue
            seen.add(key)
            merged.append(event)
    merged.sort(key=lambda item: (item.data, item.ticker, item.lado, item.instituicao))
    return merged

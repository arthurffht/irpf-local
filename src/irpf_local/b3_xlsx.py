"""Native .xlsx reader for B3 trade exports. Uses zipfile and ElementTree only."""

from __future__ import annotations

import zipfile
from datetime import date, datetime, timedelta
from pathlib import Path
from xml.etree import ElementTree as ET

from irpf_local.decimal_utils import parse_decimal_text, to_decimal
from irpf_local.ledger import (
    B3Ledger,
    classify_movimento,
    normalize_corporate_action,
    normalize_provento,
)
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


def _sheet_target(archive: zipfile.ZipFile, rel_id: str | None) -> str:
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


def _workbook_sheets(archive: zipfile.ZipFile) -> list[tuple[str, str]]:
    workbook = _read_xml(archive, "xl/workbook.xml")
    sheets = [node for node in workbook.iter() if _local(node.tag) == "sheet"]
    if not sheets:
        raise XlsxError("workbook has no sheets")
    entries: list[tuple[str, str]] = []
    for index, node in enumerate(sheets, start=1):
        name = node.attrib.get("name") or f"sheet{index}"
        rel_id = node.attrib.get(f"{{{NS_OFFICE_REL}}}id") or node.attrib.get("id")
        entries.append((name, _sheet_target(archive, rel_id)))
    return entries


def _first_sheet_path(archive: zipfile.ZipFile) -> str:
    return _workbook_sheets(archive)[0][1]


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


def _rows_from_sheet(sheet: ET.Element, shared: list[str]) -> list[list[str]]:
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


def _open_xlsx(path: Path) -> zipfile.ZipFile:
    if path.suffix.lower() != ".xlsx":
        raise XlsxError(f"{path} is not an .xlsx file")
    if not path.is_file():
        raise XlsxError(f"file not found: {path}")
    try:
        return zipfile.ZipFile(path)
    except zipfile.BadZipFile as exc:
        raise XlsxError(f"{path} is not a valid xlsx archive") from exc


def read_sheet_rows(path: Path) -> list[list[str]]:
    with _open_xlsx(path) as archive:
        shared = _shared_strings(archive)
        sheet = _read_xml(archive, _first_sheet_path(archive))
        return _rows_from_sheet(sheet, shared)


def read_all_sheets(path: Path) -> list[tuple[str, list[list[str]]]]:
    with _open_xlsx(path) as archive:
        shared = _shared_strings(archive)
        sheets: list[tuple[str, list[list[str]]]] = []
        for name, sheet_path in _workbook_sheets(archive):
            sheet = _read_xml(archive, sheet_path)
            sheets.append((name, _rows_from_sheet(sheet, shared)))
        return sheets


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
        "data": ("data do negócio", "data do negocio", "data negócio", "data", "data pregão", "data pregao", "date"),
        "lado": ("tipo de movimentação", "tipo de movimentacao", "c/v", "lado", "movimentação", "movimentacao", "side"),
        "mercado": ("mercado", "tipo mercado", "tipo de mercado"),
        "prazo": ("prazo/vencimento", "prazo", "vencimento"),
        "instituicao": ("instituição", "instituicao", "corretora", "broker"),
        "ticker": (
            "código de negociação",
            "codigo de negociacao",
            "código da negociação",
            "ticker",
            "ativo",
            "código",
            "codigo",
            "produto",
        ),
        "quantidade": ("quantidade", "qtde", "qtd", "quantity"),
        "preco": ("preço", "preco", "preço / ajuste", "preco / ajuste", "preço médio", "price"),
        "valor": ("valor", "valor da operação", "valor da operacao", "valor operação"),
        "taxas": ("taxas", "taxa", "corretagem", "custos", "emolumentos", "fees"),
        "obs": ("obs", "obs.", "observação", "observacao", "d/c"),
        "tipo": ("tipo", "evento", "tipo de evento", "tipo de movimentação", "tipo de movimentacao"),
        "fator": ("fator", "proporcao", "proporção", "ratio"),
        "pagador": ("pagador", "fonte pagadora", "emissor", "produto"),
        "valor_bruto": ("valor bruto", "valor_bruto", "bruto"),
        "valor_liquido": ("valor líquido", "valor liquido", "valor_liquido", "líquido", "liquido"),
        "irrf": ("irrf", "imposto retido", "ir retido"),
        "custo": ("custo atribuído", "custo atribuido", "custo"),
    }
    normalized = [col.strip().casefold() for col in header]
    for field, names in aliases.items():
        for index, col in enumerate(normalized):
            if col in names:
                mapping[field] = index
                break
    return mapping


def extract_ticker(raw: str) -> str:
    text = raw.strip().upper()
    if not text:
        return ""
    token = text.replace("/", " ").replace("-", " ").split()[0]
    cleaned = "".join(ch for ch in token if ch.isalnum())
    return cleaned or text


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

    ticker = extract_ticker(cell("ticker"))
    if not ticker:
        return None
    lado = cell("lado") or cell("tipo")
    if not lado:
        return None
    kind = classify_movimento(lado)
    if kind not in {None, "compra", "venda"}:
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


def _header_index(rows: list[list[str]]) -> int:
    for index, row in enumerate(rows[:10]):
        if _looks_like_header(row):
            return index
    return 0


def _cell(row: list[str], header: dict[str, int], field: str) -> str:
    index = header.get(field)
    if index is None or index >= len(row):
        return ""
    return row[index].strip()


def _parse_sheet_ledger(rows: list[list[str]], *, source: str, sheet_name: str) -> B3Ledger:
    ledger = B3Ledger()
    if not rows:
        return ledger
    header_index = _header_index(rows)
    header = _header_map(rows[header_index])
    sheet_fold = sheet_name.casefold()
    looks_like_trades = all(field in header for field in ("data", "ticker", "quantidade")) and (
        "lado" in header or "tipo" in header
    )
    looks_like_proventos = "provento" in sheet_fold or (
        "ticker" in header and ("valor" in header or "valor_liquido" in header or "valor_bruto" in header)
        and "lado" not in header
    )
    if not looks_like_trades and not looks_like_proventos and "ticker" not in header:
        return ledger
    for row in rows[header_index + 1 :]:
        if not any(cell.strip() for cell in row):
            continue
        ticker = extract_ticker(_cell(row, header, "ticker") or _cell(row, header, "pagador"))
        if not ticker:
            continue
        tipo_raw = _cell(row, header, "lado") or _cell(row, header, "tipo")
        kind = classify_movimento(tipo_raw) if tipo_raw else None
        data_raw = _cell(row, header, "data")
        if not data_raw:
            continue
        data = _parse_date(data_raw)
        instituicao = _cell(row, header, "instituicao")
        if kind in {"desdobramento", "grupamento", "bonificacao"}:
            fator_raw = _cell(row, header, "fator")
            qty_raw = _cell(row, header, "quantidade")
            custo_raw = _cell(row, header, "custo") or _cell(row, header, "preco")
            ledger.acoes_corporativas.append(
                normalize_corporate_action(
                    data=data,
                    ticker=ticker,
                    tipo=kind,
                    fator=parse_decimal_text(fator_raw, name="fator") if fator_raw else None,
                    quantidade=parse_decimal_text(qty_raw, name="quantidade") if qty_raw else None,
                    custo_unitario=parse_decimal_text(custo_raw, name="custo") if custo_raw else None,
                    instituicao=instituicao,
                    observacao=_cell(row, header, "obs") or tipo_raw,
                    source=source,
                )
            )
            continue
        if kind in {"dividendo", "jcp", "rendimento_fii"} or (
            looks_like_proventos and kind not in {"compra", "venda"}
        ):
            qty_raw = _cell(row, header, "quantidade")
            valor_raw = _cell(row, header, "valor")
            bruto_raw = _cell(row, header, "valor_bruto")
            liquido_raw = _cell(row, header, "valor_liquido")
            irrf_raw = _cell(row, header, "irrf")
            ledger.proventos.append(
                normalize_provento(
                    data=data,
                    ticker=ticker,
                    tipo=kind or tipo_raw or "dividendo",
                    quantidade=parse_decimal_text(qty_raw, name="quantidade") if qty_raw else None,
                    valor=parse_decimal_text(valor_raw, name="valor") if valor_raw else None,
                    valor_bruto=parse_decimal_text(bruto_raw, name="valor_bruto") if bruto_raw else None,
                    valor_liquido=parse_decimal_text(liquido_raw, name="valor_liquido") if liquido_raw else None,
                    irrf=parse_decimal_text(irrf_raw, name="irrf") if irrf_raw else None,
                    pagador=_cell(row, header, "pagador") or ticker,
                    instituicao=instituicao,
                    source=source,
                )
            )
            continue
        event = _row_to_event(row, header, source=source)
        if event is not None:
            ledger.trades.append(event)
    return ledger


def read_b3_xlsx(path: Path) -> list[TradeEvent]:
    return read_b3_workbook(path).trades


def read_b3_workbook(path: Path) -> B3Ledger:
    sheets = read_all_sheets(path)
    if not sheets:
        return B3Ledger()
    ledger = B3Ledger()
    parsed_any = False
    for name, rows in sheets:
        if not rows:
            continue
        header_index = _header_index(rows)
        header = _header_map(rows[header_index])
        if "ticker" not in header and "pagador" not in header:
            continue
        parsed_any = True
        ledger.extend(_parse_sheet_ledger(rows, source=path.name, sheet_name=name))
    if not parsed_any:
        rows = sheets[0][1]
        header_index = _header_index(rows) if rows else 0
        header = _header_map(rows[header_index]) if rows else {}
        required = ("data", "lado", "ticker", "quantidade")
        missing = [field for field in required if field not in header]
        raise XlsxError(
            f"{path} is missing columns {', '.join(missing)}; "
            "expected a B3 Área do Investidor or brokerage trade export"
        )
    ledger.dedup()
    ledger.sort()
    return ledger


def merge_b3_files(paths: list[Path]) -> B3Ledger:
    merged = B3Ledger()
    for path in paths:
        suffix = path.suffix.lower()
        if suffix == ".xlsx":
            merged.extend(read_b3_workbook(path))
        elif suffix == ".csv":
            from irpf_local.normalize import read_b3_csv

            merged.extend(read_b3_csv(path))
        else:
            raise XlsxError(f"unsupported file type: {path}")
    merged.dedup()
    merged.sort()
    return merged


def merge_trade_files(paths: list[Path]) -> list[TradeEvent]:
    return merge_b3_files(paths).trades

from __future__ import annotations

import csv
import io
import json
import re
from pathlib import Path
from xml.etree import ElementTree

try:
    from openpyxl import load_workbook
except ImportError:  # pragma: no cover
    load_workbook = None

try:
    from odf import teletype
    from odf.opendocument import load as odf_load
    from odf.table import Table, TableCell, TableRow
except ImportError:  # pragma: no cover
    teletype = None
    odf_load = None
    Table = None
    TableCell = None
    TableRow = None

CADASTRAL_REGEX = re.compile(r"\b\d{2}:\d{2}:\d{6,}:\d{1,7}\b")
CADASTRAL_FLEX_REGEX = re.compile(r"\b(\d{2})[:\-\s_/](\d{2})[:\-\s_/](\d{6,})[:\-\s_/](\d{1,7})\b")


def extract_cadastral_numbers(input_value: str) -> list[str]:
    strict_matches = CADASTRAL_REGEX.findall(input_value or "")
    normalized = [f"{m[0]}:{m[1]}:{m[2]}:{m[3]}" for m in CADASTRAL_FLEX_REGEX.findall(input_value or "")]
    seen: set[str] = set()
    result: list[str] = []
    for number in [*strict_matches, *normalized]:
        value = number.strip()
        if value and value not in seen:
            seen.add(value)
            result.append(value)
    return result


def _extract_from_json(content: str) -> list[str]:
    try:
        payload = json.loads(content)
    except Exception:
        return extract_cadastral_numbers(content)
    return extract_cadastral_numbers(json.dumps(payload, ensure_ascii=False))


def _extract_from_csv(content: str) -> list[str]:
    reader = csv.reader(io.StringIO(content))
    values: list[str] = []
    for row in reader:
        for cell in row:
            values.extend(extract_cadastral_numbers(str(cell)))
    return values


def _extract_from_xml(content: str) -> list[str]:
    try:
        root = ElementTree.fromstring(content)
    except Exception:
        return extract_cadastral_numbers(content)
    text_parts = [node.text or "" for node in root.iter()]
    return extract_cadastral_numbers("\n".join(text_parts))


def _extract_from_xlsx(data: bytes) -> list[str]:
    if load_workbook is None:
        return []
    workbook = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    extracted: list[str] = []
    for sheet in workbook.worksheets:
        for row in sheet.iter_rows(values_only=True):
            for cell in row:
                if cell is None:
                    continue
                extracted.extend(extract_cadastral_numbers(str(cell)))
    return extracted


def _extract_from_ods(data: bytes) -> list[str]:
    if odf_load is None or teletype is None or Table is None or TableRow is None or TableCell is None:
        return []
    temp_file = io.BytesIO(data)
    doc = odf_load(temp_file)
    extracted: list[str] = []
    for table in doc.spreadsheet.getElementsByType(Table):
        for row in table.getElementsByType(TableRow):
            for cell in row.getElementsByType(TableCell):
                text = teletype.extractText(cell)
                extracted.extend(extract_cadastral_numbers(text))
    return extracted


def parse_file_content(file_name: str, file_bytes: bytes) -> list[str]:
    ext = Path(file_name).suffix.lower()
    if ext in {".xls", ".xlsx"}:
        return _extract_from_xlsx(file_bytes)
    if ext == ".ods":
        return _extract_from_ods(file_bytes)

    content = file_bytes.decode("utf-8", errors="ignore")
    if ext == ".csv":
        return _extract_from_csv(content)
    if ext == ".json":
        return _extract_from_json(content)
    if ext == ".xml":
        return _extract_from_xml(content)
    return extract_cadastral_numbers(content)


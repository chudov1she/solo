"""
Генератор сводного XLS-отчёта по лотам torgi.gov.ru.

Сводная таблица: адрес, площадь, описание, дата окончания приёма заявок,
ссылка, задаток, тип сделки, цена за кв.м./мес (аренда) или за кв.м. (продажа).
"""
from __future__ import annotations

import datetime
import os as _os
from pathlib import Path
from typing import Any

import pandas as pd
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from xlsx_fix import fix_xlsx_package, safe_hyperlink_url, sanitize_cell_text

REPORTS_DIR = Path(_os.environ.get("REPORTS_DIR", "reports"))
if not REPORTS_DIR.is_absolute():
    REPORTS_DIR = Path(__file__).parent.parent / REPORTS_DIR

_HEADER_FILL = PatternFill(start_color="1F497D", end_color="1F497D", fill_type="solid")
_HEADER_FONT = Font(color="FFFFFF", bold=True)
_SALE_FILL = PatternFill(start_color="E2EFDA", end_color="E2EFDA", fill_type="solid")
_RENT_FILL = PatternFill(start_color="DDEBF7", end_color="DDEBF7", fill_type="solid")
_LINK_FONT = Font(color="0563C1", underline="single")

TORGI_COLUMNS = [
    "Адрес",
    "Город",
    "Площадь",
    "Описание",
    "Дата окончания приёма заявок",
    "Ссылка",
    "Задаток",
    "Тип сделки",
    "Стартовая цена",
    "Цена за м² (или м²/мес)",
    "Номер лота",
]


def _fmt_price(value: float | None, unit: str) -> str:
    if value is None or value == 0:
        return ""
    if value >= 1_000_000:
        return f"{round(value / 1_000_000, 2)} млн руб{unit}"
    if value >= 1_000:
        return f"{round(value / 1_000)} тыс. руб{unit}"
    return f"{int(value)} руб{unit}"


def _fmt_area(area: float | None) -> str:
    if area is None:
        return ""
    return f"{area:g} м²"


def _fmt_date(dt_str: str | None) -> str:
    if not dt_str:
        return ""
    try:
        dt = datetime.datetime.fromisoformat(dt_str.replace("Z", "+00:00"))
        return dt.strftime("%d.%m.%Y %H:%M")
    except Exception:
        return dt_str[:16] if dt_str else ""


def _is_valid_url(url: str) -> bool:
    from urllib.parse import urlparse

    try:
        r = urlparse(url)
        return bool(r.scheme and r.netloc)
    except Exception:
        return False


def lots_to_rows(lots: list[dict[str, Any]]) -> list[dict]:
    rows = []
    for lot in lots:
        t_type = lot.get("transaction_type", "sale")
        area = lot.get("area")
        start_price = lot.get("start_price") or 0.0
        price_per_sqm = lot.get("price_per_sqm")

        if t_type == "rent":
            price_str = _fmt_price(start_price, "/год")
            ppm_str = _fmt_price(price_per_sqm, "/м²/мес") if price_per_sqm else ""
        else:
            price_str = _fmt_price(start_price, "")
            ppm_str = _fmt_price(price_per_sqm, "/м²") if price_per_sqm else ""

        rows.append(
            {
                "Адрес": sanitize_cell_text(lot.get("address", "")),
                "Город": sanitize_cell_text(lot.get("city", "")),
                "Площадь": _fmt_area(area),
                "Описание": sanitize_cell_text((lot.get("description") or "")[:500]),
                "Дата окончания приёма заявок": _fmt_date(lot.get("bidding_end_time")),
                "Ссылка": lot.get("url", ""),
                "Задаток": _fmt_price(lot.get("deposit"), ""),
                "Тип сделки": "Аренда" if t_type == "rent" else "Продажа",
                "Стартовая цена": price_str,
                "Цена за м² (или м²/мес)": ppm_str,
                "Номер лота": sanitize_cell_text(lot.get("lot_code", "")),
            }
        )
    return rows


def style_torgi_sheet(ws: Worksheet) -> None:
    header = [cell.value for cell in ws[1]]

    for cell in ws[1]:
        cell.fill = _HEADER_FILL
        cell.font = _HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

    ws.row_dimensions[1].height = 32

    col_widths = {
        "Адрес": 40,
        "Город": 18,
        "Площадь": 14,
        "Описание": 55,
        "Дата окончания приёма заявок": 24,
        "Ссылка": 16,
        "Задаток": 16,
        "Тип сделки": 14,
        "Стартовая цена": 20,
        "Цена за м² (или м²/мес)": 22,
        "Номер лота": 18,
    }
    for i, col_name in enumerate(header):
        ws.column_dimensions[get_column_letter(i + 1)].width = col_widths.get(col_name, 16)

    try:
        url_col_letter = get_column_letter(header.index("Ссылка") + 1)
    except ValueError:
        url_col_letter = None

    try:
        type_col_idx = header.index("Тип сделки") + 1
    except ValueError:
        type_col_idx = None

    for row_num in range(2, ws.max_row + 1):
        if type_col_idx:
            t_cell = ws.cell(row=row_num, column=type_col_idx)
            fill = _RENT_FILL if t_cell.value == "Аренда" else _SALE_FILL
            for col_idx in range(1, len(header) + 1):
                ws.cell(row=row_num, column=col_idx).fill = fill

        if url_col_letter:
            cell = ws[f"{url_col_letter}{row_num}"]
            if cell.value and _is_valid_url(str(cell.value)):
                cell.hyperlink = safe_hyperlink_url(str(cell.value))
                cell.value = "Перейти"
                cell.font = _LINK_FONT

        ws.row_dimensions[row_num].height = 40
        for col_idx in range(1, len(header) + 1):
            ws.cell(row=row_num, column=col_idx).alignment = Alignment(
                vertical="top", wrap_text=True
            )


def write_torgi_sheet(ws: Worksheet, lots: list[dict[str, Any]]) -> None:
    rows = lots_to_rows(lots)
    ws.append(TORGI_COLUMNS)
    for row in rows:
        ws.append([row.get(col, "") for col in TORGI_COLUMNS])
    style_torgi_sheet(ws)


def build_torgi_workbook(lots: list[dict[str, Any]], sheet_title: str = "Sheet1") -> Workbook | None:
    if not lots:
        return None
    wb = Workbook()
    ws = wb.active
    ws.title = sheet_title[:31] or "Sheet1"
    write_torgi_sheet(ws, lots)
    return wb


def create_torgi_excel_report(lots: list[dict[str, Any]]) -> Path | None:
    """
    Принимает список нормализованных лотов (из torgi_scraper).
    Возвращает путь к созданному XLS-файлу.
    """
    if not lots:
        print("torgi_excel: нет данных для отчёта.")
        return None

    REPORTS_DIR.mkdir(exist_ok=True)

    rows = lots_to_rows(lots)
    df = pd.DataFrame(rows)
    ts = datetime.datetime.now().strftime("%Y-%m-%d_%H%M%S")
    file_path = REPORTS_DIR / f"torgi_report_{ts}.xlsx"

    df.to_excel(file_path, index=False, engine="openpyxl")
    wb = load_workbook(file_path)
    style_torgi_sheet(wb.active)
    wb.save(file_path)
    file_path.write_bytes(fix_xlsx_package(file_path.read_bytes()))
    print(f"torgi Excel-отчёт создан: {file_path}")
    return file_path

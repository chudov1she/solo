import datetime
import os as _os
from pathlib import Path

import pandas as pd
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from xlsx_fix import fix_xlsx_package, safe_hyperlink_url, sanitize_cell_text

# Путь для сохранения отчетов
REPORTS_DIR = Path(_os.environ.get("REPORTS_DIR", "reports"))
if not REPORTS_DIR.is_absolute():
    REPORTS_DIR = Path(__file__).parent.parent / REPORTS_DIR
_HEADER_FILL = PatternFill(start_color="1F497D", end_color="1F497D", fill_type="solid")
_HEADER_FONT = Font(color="FFFFFF", bold=True)
_ROW_FILL = PatternFill(start_color="DDEBF7", end_color="DDEBF7", fill_type="solid")
_LINK_FONT = Font(color="0563C1", underline="single")

REALTY_COLUMNS = [
    "Адрес",
    "Категория",
    "Площадь, кв.м.",
    "Цена за кв.м.",
    "Итоговая цена",
    "Описание",
    "Ссылка на объявление",
]


def _clean_reports_directory():
    """
    Очищает папку reports, удаляя все файлы для экономии места на сервере.
    """
    if REPORTS_DIR.exists():
        try:
            for file_path in REPORTS_DIR.iterdir():
                if file_path.is_file():
                    file_path.unlink()
                    print(f"Удален файл: {file_path.name}")
                elif file_path.is_dir():
                    import shutil

                    shutil.rmtree(file_path)
                    print(f"Удалена папка: {file_path.name}")
            print("Папка reports очищена успешно")
        except Exception as e:
            print(f"Ошибка при очистке папки reports: {e}")
    else:
        print("Папка reports не существует, создание не требуется")


def _is_valid_url(url):
    """Проверяет, является ли строка валидным URL."""
    try:
        from urllib.parse import urlparse

        result = urlparse(url)
        return all([result.scheme, result.netloc])
    except (ValueError, AttributeError):
        return False


def _format_price(price: float) -> str:
    """Форматирует цену в удобный для чтения формат (тыс. или млн. руб)."""
    if not isinstance(price, (int, float)) or price == 0:
        return "0 руб."

    price = float(price)

    if price >= 1_000_000:
        price_in_millions = round(price / 1_000_000)
        return f"{price_in_millions} млн. руб."
    if price >= 1_000:
        price_in_thousands = round(price / 1_000)
        return f"{price_in_thousands} тыс. руб."
    return f"{int(price)} руб."


def listings_to_rows(listings: list[dict]) -> list[dict]:
    rows: list[dict] = []
    for item in listings:
        city_name = str(item.get("city") or "").strip()
        addr = str(item.get("address") or "").strip()
        full_address = f"{city_name}, {addr}" if city_name and addr else (addr or city_name)
        price = item.get("price") or 0
        area = item.get("area") or 0
        ppm = item.get("price_per_sqm")
        if ppm is None and area:
            try:
                ppm = float(price) / float(area)
            except (TypeError, ValueError, ZeroDivisionError):
                ppm = 0
        rows.append(
            {
                "Адрес": sanitize_cell_text(full_address),
                "Категория": sanitize_cell_text(item.get("category_name") or ""),
                "Площадь, кв.м.": item.get("area") or "",
                "Цена за кв.м.": _format_price(ppm or 0),
                "Итоговая цена": _format_price(price or 0),
                "Описание": sanitize_cell_text(str(item.get("description") or "")[:500]),
                "Ссылка на объявление": item.get("url") or "",
            }
        )
    return rows


def style_realty_sheet(ws: Worksheet) -> None:
    header = [cell.value for cell in ws[1]]
    try:
        url_col_letter = get_column_letter(header.index("Ссылка на объявление") + 1)
    except ValueError:
        url_col_letter = None

    col_widths = {
        "Адрес": 46,
        "Категория": 24,
        "Площадь, кв.м.": 14,
        "Цена за кв.м.": 22,
        "Итоговая цена": 20,
        "Описание": 55,
        "Ссылка на объявление": 20,
    }
    for i, col_name in enumerate(header):
        ws.column_dimensions[get_column_letter(i + 1)].width = col_widths.get(col_name, 18)
        cell = ws.cell(row=1, column=i + 1)
        cell.fill = _HEADER_FILL
        cell.font = _HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    ws.row_dimensions[1].height = 30

    for row_num in range(2, ws.max_row + 1):
        for col_idx in range(1, len(header) + 1):
            ws.cell(row=row_num, column=col_idx).fill = _ROW_FILL
            ws.cell(row=row_num, column=col_idx).alignment = Alignment(
                vertical="top", wrap_text=True
            )
        ws.row_dimensions[row_num].height = 38

        if url_col_letter:
            url_cell = ws[f"{url_col_letter}{row_num}"]
            if url_cell.value and _is_valid_url(str(url_cell.value)):
                href = safe_hyperlink_url(str(url_cell.value))
                url_cell.hyperlink = href
                url_cell.value = "Перейти"
                url_cell.font = _LINK_FONT


def write_realty_sheet(ws: Worksheet, listings: list[dict]) -> None:
    rows = listings_to_rows(listings)
    ws.append(REALTY_COLUMNS)
    for row in rows:
        ws.append([row.get(col, "") for col in REALTY_COLUMNS])
    style_realty_sheet(ws)


def build_realty_workbook(listings: list[dict], sheet_title: str = "Sheet1") -> Workbook | None:
    if not listings:
        return None
    wb = Workbook()
    ws = wb.active
    ws.title = sheet_title[:31] or "Sheet1"
    write_realty_sheet(ws, listings)
    return wb


def create_excel_report(listings: list[dict], city: str = "") -> Path | None:
    """
    Создает Excel-отчет без изображений.
    city: название города (для имени файла)
    """
    if not listings:
        print("Нет данных для создания Excel-отчета.")
        return None

    REPORTS_DIR.mkdir(exist_ok=True)

    rows = listings_to_rows(listings)
    report_df = pd.DataFrame(rows)

    timestamp = datetime.datetime.now().strftime("%Y-%m-%d_%H%M%S")
    city_part = f"_{city.lower().replace(' ', '_')}" if city else ""
    file_path = REPORTS_DIR / f"realty_report{city_part}_{timestamp}.xlsx"

    report_df.to_excel(file_path, index=False, engine="openpyxl")
    wb = load_workbook(file_path)
    style_realty_sheet(wb.active)
    wb.save(file_path)
    fixed = fix_xlsx_package(file_path.read_bytes())
    file_path.write_bytes(fixed)

    print(f"Excel-отчет успешно создан: {file_path}")
    return file_path


if __name__ == "__main__":
    print("Создание тестового Excel-отчета...")

    test_listings = []
    for i in range(1, 11):
        test_listings.append(
            {
                "address": f"Тестовый проспект, {i}",
                "area": 75.5 + i,
                "price_per_sqm": 158940.4 + i * 1000,
                "price": 12000000.0 + i * 100000,
                "description": f"Отличное помещение в центре города #{i}.",
                "url": f"https://example.com/{i}",
                "title": f"Помещение {75.5 + i}м",
                "category_name": "Коммерческая недвижимость",
                "category_color": "red",
            }
        )

    report_path = create_excel_report(test_listings, city="Тестовый город")
    if report_path:
        print(f"Тестовый отчет создан: {report_path}")
    else:
        print("Ошибка при создании тестового отчета")

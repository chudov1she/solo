from __future__ import annotations

from datetime import datetime
from pathlib import Path

from openpyxl import Workbook
from openpyxl.drawing.image import Image as OpenpyxlImage
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from app.services.task_runtime_types import RealEstateObject


EXACT_HEADERS = [
    "№",
    "Наименование",
    "Кадастровый номер",
    "Адрес (местоположение)",
    "Общая площадь, кв. м",
    "Категория",
    "Разрешенное использование",
    "Кадастровая стоимость",
    "Передаваемые права",
    "Правообладатель (собственник)",
    "Обременения (ограничения)",
    "Этаж",
    "Статус объекта",
    "Назначение",
    "Дата регистрации права",
    "Дата обновления информации",
    "Старый кадастровый номер",
    "Дата кадастровой стоимости",
    "Карта",
]

COLUMN_WIDTHS = {
    "A": 8,   # №
    "B": 20,  # Наименование
    "C": 25,  # Кадастровый номер
    "D": 60,  # Адрес (местоположение)
    "E": 18,  # Общая площадь, кв. м
    "F": 25,  # Категория
    "G": 25,  # Разрешенное использование
    "H": 22,  # Кадастровая стоимость
    "I": 30,  # Передаваемые права
    "J": 30,  # Правообладатель (собственник)
    "K": 30,  # Обременения (ограничения)
    "L": 15,  # Этаж
    "M": 18,  # Статус объекта
    "N": 25,  # Назначение
    "O": 22,  # Дата регистрации права
    "P": 25,  # Дата обновления информации
    "Q": 25,  # Старый кадастровый номер
    "R": 25,  # Дата кадастровой стоимости
    "S": 30,  # Карта
}


def _format_area(value: float | None) -> str:
    if value is None:
        return ""
    if value == int(value):
        return str(int(value))
    return f"{value:.2f}".replace(".", ",")


def _format_cost(value: float | None) -> str:
    if value is None:
        return ""
    return f"{value:.2f}".replace(".", ",")


def build_result_preview(
    results: list[RealEstateObject],
    partial: bool,
    *,
    task_id: str,
    map_url_by_cadastral: dict[str, str] | None = None,
) -> dict:
    rows: list[list[str]] = [EXACT_HEADERS]
    map_url_by_cadastral = map_url_by_cadastral or {}
    for idx, item in enumerate(results, start=1):
        data = item.to_dict()
        if item.has_error():
            data["Обременения (ограничения)"] = f"ОШИБКА: {item.error}"
        map_cell = map_url_by_cadastral.get(item.cadastral_number) or ""
        if not map_cell and item.map_image_path:
            map_path = Path(item.map_image_path)
            if map_path.is_file():
                map_cell = f"/storage/tasks/{task_id}/result/maps/{map_path.name}"
            else:
                map_cell = "Да" if item.map_image_path else ""
        rows.append(
            [
                str(idx),
                data["Наименование"],
                data["Кадастровый номер"],
                data["Адрес (местоположение)"],
                data["Общая площадь, кв. м"],
                data["Категория"],
                data["Разрешенное использование"],
                data["Кадастровая стоимость"],
                data["Передаваемые права"],
                data["Правообладатель (собственник)"],
                data["Обременения (ограничения)"],
                data["Этаж"],
                data["Статус объекта"],
                data["Назначение"],
                data["Дата регистрации права"],
                data["Дата обновления информации"],
                data["Старый кадастровый номер"],
                data["Дата кадастровой стоимости"],
                map_cell,
            ]
        )
    return {"sheets": [{"name": "Частичный результат" if partial else "Результат", "rows": rows}]}


def build_excel_report(
    *,
    task_id: str,
    target_dir: Path,
    results: list[RealEstateObject],
    partial: bool,
) -> tuple[str, Path]:
    target_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    report_name = f"{'partial_report' if partial else 'report'}_{task_id}_{stamp}.xlsx"
    output_path = target_dir / report_name

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Результат"
    for idx, header in enumerate(EXACT_HEADERS, start=1):
        cell = sheet.cell(row=1, column=idx, value=header)
        cell.font = Font(bold=True)
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.fill = PatternFill(start_color="E7E6E6", end_color="E7E6E6", fill_type="solid")

    for row_idx, item in enumerate(results, start=2):
        data = item.to_dict()
        if item.has_error():
            data["Обременения (ограничения)"] = f"ОШИБКА: {item.error}"
        sheet.cell(row=row_idx, column=1, value=row_idx - 1)
        sheet.cell(row=row_idx, column=2, value=data["Наименование"])
        sheet.cell(row=row_idx, column=3, value=data["Кадастровый номер"])
        sheet.cell(row=row_idx, column=4, value=data["Адрес (местоположение)"])
        sheet.cell(row=row_idx, column=5, value=data["Общая площадь, кв. м"])
        sheet.cell(row=row_idx, column=6, value=data["Категория"])
        sheet.cell(row=row_idx, column=7, value=data["Разрешенное использование"])
        sheet.cell(row=row_idx, column=8, value=data["Кадастровая стоимость"])
        sheet.cell(row=row_idx, column=9, value=data["Передаваемые права"])
        sheet.cell(row=row_idx, column=10, value=data["Правообладатель (собственник)"])
        sheet.cell(row=row_idx, column=11, value=data["Обременения (ограничения)"])
        sheet.cell(row=row_idx, column=12, value=data["Этаж"])
        sheet.cell(row=row_idx, column=13, value=data["Статус объекта"])
        sheet.cell(row=row_idx, column=14, value=data["Назначение"])
        sheet.cell(row=row_idx, column=15, value=data["Дата регистрации права"])
        sheet.cell(row=row_idx, column=16, value=data["Дата обновления информации"])
        sheet.cell(row=row_idx, column=17, value=data["Старый кадастровый номер"])
        sheet.cell(row=row_idx, column=18, value=data["Дата кадастровой стоимости"])

        map_col = 19
        map_cell = sheet.cell(row=row_idx, column=map_col)
        if item.is_land_plot() and item.map_image_path:
            map_path = Path(item.map_image_path)
            if map_path.exists():
                try:
                    img = OpenpyxlImage(str(map_path))
                    img.width = 200
                    img.height = 120
                    sheet.row_dimensions[row_idx].height = 110
                    col_letter = get_column_letter(map_col)
                    sheet.column_dimensions[col_letter].width = 30
                    img.anchor = f"{col_letter}{row_idx}"
                    sheet.add_image(img)
                except Exception:
                    map_cell.value = "Ошибка загрузки карты"
            else:
                map_cell.value = "Карта не найдена"
        elif item.is_land_plot():
            map_cell.value = "Карта не найдена"

        # Keep row content vertically centered even when row height grows for map images.
        for col_idx in range(1, 20):
            cell = sheet.cell(row=row_idx, column=col_idx)
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

    for col, width in COLUMN_WIDTHS.items():
        sheet.column_dimensions[col].width = width

    workbook.save(output_path)
    return report_name, output_path

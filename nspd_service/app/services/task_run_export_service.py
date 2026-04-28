from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from io import BytesIO
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

from app.models.task import Task


def _msk_tz() -> ZoneInfo | timezone:
    try:
        return ZoneInfo("Europe/Moscow")
    except ZoneInfoNotFoundError:
        return timezone(timedelta(hours=3), name="MSK")


MSK = _msk_tz()


def _format_msk(dt: datetime | None) -> str:
    if dt is None:
        return ""
    normalized = dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)
    return normalized.astimezone(MSK).strftime("%d.%m.%Y, %H:%M:%S")


STAGE_LABELS: dict[str, str] = {
    "queued": "В очереди",
    "parsing": "Разбор входа",
    "api_lookup": "Запросы к API",
    "map_generation": "Карты",
    "excel_build": "Сборка отчёта",
    "done": "Готово",
    "error": "Ошибка",
    "stopped": "Остановлено",
}

STATUS_LABELS: dict[str, str] = {
    "pending": "Ожидает",
    "processing": "Выполняется",
    "completed": "Завершено",
    "warning": "Завершено с предупреждениями",
    "failed": "Ошибка",
    "stopped": "Остановлено",
}

SOURCE_LABELS: dict[str, str] = {
    "text": "Текст",
    "file": "Файл",
}

_INVALID_SHEET_CHARS = re.compile(r"[\[\]*?:\\/]")

SHEET_META = "Прогон"
SHEET_ERRORS = "Ошибки"
SHEET_LOGS = "Журнал"


def _safe_sheet_title(name: str, index: int) -> str:
    cleaned = _INVALID_SHEET_CHARS.sub("_", name or "").strip()
    cleaned = cleaned or f"Лист_{index + 1}"
    return cleaned[:31]


def _cell_str(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    return str(value)


def build_run_export_xlsx(task: Task) -> tuple[bytes, str]:
    """Собирает многостраничный Excel: метаданные прогона, таблица(ы) результата, ошибки, журнал."""
    wb = Workbook()
    default_sheet = wb.active
    wb.remove(default_sheet)

    # --- Лист «Прогон»
    ws_meta = wb.create_sheet(title=SHEET_META)
    meta_rows: list[tuple[str, str]] = [
        ("ID задачи", task.id),
        ("Название", task.title),
        ("Источник", SOURCE_LABELS.get(task.source, task.source)),
        ("Статус", STATUS_LABELS.get(task.status, task.status)),
        ("Этап", STAGE_LABELS.get(task.stage, task.stage)),
        ("Прогресс, %", str(task.progress)),
        ("Создана", _format_msk(task.created_at)),
        ("Обновлена", _format_msk(task.updated_at)),
        ("Автор", task.created_by or ""),
        ("Обработано", str(task.processed_count)),
        ("Успешно", str(task.successful_count)),
        ("Ошибок по объектам", str(task.failed_count)),
        ("Частичный результат", "Да" if task.has_partial_result else "Нет"),
        ("Имя отчёта", task.report_name or ""),
        ("URL отчёта", task.result_file_url or ""),
        ("Текст запроса (фрагмент)", (task.source_text or "")[:32000]),
        ("Кадастровые номера (вход)", ", ".join(task.cadastral_numbers or [])),
    ]
    source_files = task.source_files or []
    if source_files:
        names = "\n".join(s.file_name for s in source_files)
        meta_rows.append(("Исходные файлы", names))
    elif task.source_file_name:
        meta_rows.append(("Исходный файл", task.source_file_name))

    label_font = Font(bold=True)
    label_fill = PatternFill(start_color="E7E6E6", end_color="E7E6E6", fill_type="solid")
    header_fill = PatternFill(start_color="E7E6E6", end_color="E7E6E6", fill_type="solid")
    for r_idx, (label, val) in enumerate(meta_rows, start=1):
        c1 = ws_meta.cell(row=r_idx, column=1, value=label)
        c1.font = label_font
        c1.fill = label_fill
        c1.alignment = Alignment(vertical="top", wrap_text=True)
        c2 = ws_meta.cell(row=r_idx, column=2, value=val)
        c2.alignment = Alignment(vertical="top", wrap_text=True)
    ws_meta.column_dimensions["A"].width = 28
    ws_meta.column_dimensions["B"].width = 80

    # --- Лист(ы) результата из result_preview
    preview = task.result_preview or {}
    sheet_payloads = preview.get("sheets") or []

    if not sheet_payloads:
        ws_empty = wb.create_sheet(title=_safe_sheet_title("Результат", 0))
        ws_empty.append(["Сообщение"])
        ws_empty.append(
            ["Данные результата отсутствуют (прогон не завершён или превью не сформировано)."],
        )
        ws_empty.column_dimensions["A"].width = 80
    else:
        used_sheet_titles: set[str] = set()

        def _unique_sheet_title(base: str) -> str:
            candidate = _safe_sheet_title(base, 0)
            if candidate not in used_sheet_titles:
                used_sheet_titles.add(candidate)
                return candidate
            n = 2
            while True:
                suffix = f"_{n}"
                truncated = candidate[: 31 - len(suffix)] + suffix
                if truncated not in used_sheet_titles:
                    used_sheet_titles.add(truncated)
                    return truncated
                n += 1

        for idx, sp in enumerate(sheet_payloads):
            raw_name = sp.get("name") if isinstance(sp, dict) else None
            title = _unique_sheet_title(str(raw_name or f"Результат_{idx + 1}"))
            ws = wb.create_sheet(title=title)
            rows = sp.get("rows") if isinstance(sp, dict) else None
            if not isinstance(rows, list):
                rows = []
            for row_idx, row in enumerate(rows):
                if isinstance(row, list):
                    ws.append([_cell_str(c) for c in row])
                else:
                    ws.append([_cell_str(row)])
                if row_idx == 0:
                    for cell in ws[row_idx + 1]:
                        cell.font = Font(bold=True)
                        cell.fill = PatternFill(start_color="E7E6E6", end_color="E7E6E6", fill_type="solid")
                        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            if ws.max_row > 0:
                for col in ws.columns:
                    max_len = 0
                    col_letter = col[0].column_letter  # type: ignore[attr-defined]
                    for cell in col:
                        try:
                            le = len(str(cell.value or ""))
                            if le > max_len:
                                max_len = le
                        except Exception:
                            pass
                    ws.column_dimensions[col_letter].width = min(max(max_len + 2, 10), 60)

    # --- Ошибки
    ws_err = wb.create_sheet(title=SHEET_ERRORS)
    ws_err.append(["Кадастровый номер", "Сообщение"])
    for cell in ws_err[1]:
        cell.font = Font(bold=True)
        cell.fill = header_fill
    for err in task.errors or []:
        ws_err.append([err.cadastral_number, err.message])
    ws_err.column_dimensions["A"].width = 22
    ws_err.column_dimensions["B"].width = 80

    # --- Журнал
    ws_logs = wb.create_sheet(title=SHEET_LOGS)
    ws_logs.append(["Время (МСК)", "Уровень", "Этап", "Кадастровый номер", "Сообщение"])
    for cell in ws_logs[1]:
        cell.font = Font(bold=True)
        cell.fill = header_fill
    logs_sorted = sorted(task.logs or [], key=lambda x: x.at)
    for log in logs_sorted:
        stage_label = STAGE_LABELS.get(log.stage or "", log.stage or "") if log.stage else ""
        ws_logs.append(
            [
                _format_msk(log.at),
                log.level,
                stage_label,
                log.cadastral_number or "",
                log.message,
            ]
        )
    for col_letter, w in zip(["A", "B", "C", "D", "E"], [20, 10, 18, 18, 70], strict=False):
        ws_logs.column_dimensions[col_letter].width = w

    buffer = BytesIO()
    wb.save(buffer)
    raw = buffer.getvalue()
    stamp = datetime.now(MSK).strftime("%Y%m%d_%H%M%S")
    filename = f"export_nspd_{task.id}_{stamp}.xlsx"
    return raw, filename

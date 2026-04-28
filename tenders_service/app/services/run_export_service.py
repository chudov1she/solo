from __future__ import annotations

from datetime import datetime, timezone
from io import BytesIO
from urllib.parse import quote
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from sqlalchemy.orm import Session

from app.models.parse_run import ParseRun
from app.models.parse_run_log import ParseRunLog
from app.services import parse_run_service


XLSX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _msk_tz() -> ZoneInfo | timezone:
    try:
        return ZoneInfo("Europe/Moscow")
    except ZoneInfoNotFoundError:
        return timezone.utc


MSK = _msk_tz()
HEADER_FILL = PatternFill(start_color="E7E6E6", end_color="E7E6E6", fill_type="solid")
HEADER_FONT = Font(bold=True)


def _format_dt(value: datetime | None) -> str:
    if value is None:
        return ""
    normalized = value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    return normalized.astimezone(MSK).strftime("%d.%m.%Y %H:%M:%S")


def _safe_text(value: object) -> str:
    if value is None:
        return ""
    return str(value)


def _autosize_columns(ws, max_width: int = 70) -> None:
    if ws.max_row < 1 or ws.max_column < 1:
        return
    for col in ws.columns:
        letter = col[0].column_letter
        width = 10
        for cell in col:
            width = max(width, len(_safe_text(cell.value)) + 2)
        ws.column_dimensions[letter].width = min(width, max_width)


def _apply_header_style(ws, row_idx: int = 1) -> None:
    for cell in ws[row_idx]:
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)


def _regex_summary(item: dict) -> str:
    categories = item.get("regex_categories") or []
    if not categories:
        if item.get("regex_status"):
            return _safe_text(item.get("regex_status"))
        return ""
    parts: list[str] = []
    for cat in categories:
        key = _safe_text(cat.get("category_key"))
        status = _safe_text(cat.get("status"))
        conf = cat.get("confidence")
        conf_text = ""
        if conf is not None:
            try:
                conf_text = f" ({round(float(conf) * 100)}%)"
            except (TypeError, ValueError):
                conf_text = ""
        parts.append(f"{key}: {status}{conf_text}")
    return "; ".join(parts)


def _selection_result(item: dict) -> str:
    selected = item.get("is_selected")
    return "Отобран" if selected else "Не отобран"


def build_run_export_xlsx(db: Session, run: ParseRun) -> tuple[bytes, str]:
    wb = Workbook()
    wb.remove(wb.active)

    ws_meta = wb.create_sheet("Прогон")
    ws_meta.append(["Поле", "Значение"])
    _apply_header_style(ws_meta)
    run_dict = parse_run_service.run_to_dict(run)
    meta_rows = [
        ("ID прогона", run.id),
        ("Статус", run.status),
        ("Тип запуска", run.trigger_type),
        ("ID задачи", run.task_id or ""),
        ("Старт (МСК)", _format_dt(run.started_at)),
        ("Завершение (МСК)", _format_dt(run.finished_at)),
        ("Найдено", run.total_found),
        ("Отобрано", run.total_filtered),
        ("Версия настроек", run.settings_version),
        ("Объединенных запусков", run.joined_run_count),
        ("Ошибка", run.error_text or ""),
        ("Создан", _safe_text(run_dict.get("created_at") or "")),
        ("Обновлен", _safe_text(run_dict.get("updated_at") or "")),
    ]
    for label, value in meta_rows:
        ws_meta.append([label, value])
    ws_meta.column_dimensions["A"].width = 32
    ws_meta.column_dimensions["B"].width = 80

    ws_items = wb.create_sheet("Тендеры")
    ws_items.append(
        [
            "ID",
            "Итог",
            "Площадка",
            "Внешний ID",
            "Название",
            "Компания",
            "Цена",
            "Сумма",
            "Завершение",
            "Категория",
            "Ветка отбора",
            "Цена (проверка)",
            "Причина цены",
            "Regex",
            "LLM",
            "Уверенность LLM, %",
            "Обоснование LLM",
            "Итог отсева",
            "Ссылка",
            "Создано",
        ]
    )
    _apply_header_style(ws_items)
    items, _ = parse_run_service.list_run_items(db, run.id, limit=1_000_000, offset=0, selected="all", sort="id")
    legacy_null = parse_run_service.migration_legacy_null_selection(db, run.id)
    for row in items:
        item = parse_run_service.item_to_dict(row, legacy_null=legacy_null)
        llm_decision = item.get("llm_decision")
        llm_text = "релевантно" if llm_decision is True else ("не релевантно" if llm_decision is False else "")
        llm_conf = item.get("llm_confidence")
        llm_conf_pct = ""
        if llm_conf is not None:
            try:
                llm_conf_pct = round(float(llm_conf) * 100, 2)
            except (TypeError, ValueError):
                llm_conf_pct = ""
        ws_items.append(
            [
                item.get("id"),
                _selection_result(item),
                item.get("platform_code"),
                item.get("external_id"),
                item.get("title"),
                item.get("company"),
                item.get("price_display"),
                item.get("sum"),
                item.get("date_to_display"),
                item.get("category"),
                item.get("selection_category_key"),
                item.get("price_pass"),
                item.get("price_reason_detail"),
                _regex_summary(item),
                llm_text,
                llm_conf_pct,
                item.get("llm_reason"),
                item.get("primary_reason"),
                item.get("href"),
                item.get("created_at"),
            ]
        )
    _autosize_columns(ws_items)

    ws_platforms = wb.create_sheet("Площадки")
    ws_platforms.append(["Площадка", "Найдено", "Отобрано"])
    _apply_header_style(ws_platforms)
    for stat in parse_run_service.list_platform_stats(db, run.id):
        d = parse_run_service.platform_stat_to_dict(stat)
        ws_platforms.append([d.get("platform_code"), d.get("total_found"), d.get("total_filtered")])
    _autosize_columns(ws_platforms, max_width=40)

    ws_logs = wb.create_sheet("Журнал")
    ws_logs.append(["Время", "Уровень", "Этап", "Площадка", "Сообщение"])
    _apply_header_style(ws_logs)
    logs = (
        db.query(ParseRunLog)
        .filter(ParseRunLog.run_id == run.id)
        .order_by(ParseRunLog.created_at.asc())
        .all()
    )
    for log in logs:
        ws_logs.append([_format_dt(log.created_at), log.level, log.stage or "", log.platform_code or "", log.message])
    _autosize_columns(ws_logs)

    buffer = BytesIO()
    wb.save(buffer)
    stamp = datetime.now(MSK).strftime("%Y%m%d_%H%M%S")
    filename = f"tenders_run_export_{run.id}_{stamp}.xlsx"
    return buffer.getvalue(), filename


def content_disposition(filename: str) -> str:
    ascii_name = filename.encode("ascii", errors="ignore").decode("ascii") or "export.xlsx"
    return f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(filename, safe='')}"

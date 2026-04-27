from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import case, or_
from sqlalchemy.orm import Session

from app.constants import CATEGORY_KEYS
from app.models.parse_run import ParseRun, ParseRunItem, ParseRunPlatformStat


def _payload_regex_categories(raw: dict[str, Any]) -> list[dict[str, Any]]:
    """Три regex-ветки из сохранённого enriched payload."""
    out: list[dict[str, Any]] = []
    for k in CATEGORY_KEYS:
        st = raw.get(f"_{k}_status")
        if st is None:
            continue
        cf = raw.get(f"_{k}_confidence")
        try:
            conf_f = float(cf) if cf is not None else None
        except (TypeError, ValueError):
            conf_f = None
        out.append({"category_key": k, "status": st, "confidence": conf_f})
    return out


def _price_reason_human(code: str | None) -> str | None:
    if not code:
        return None
    return {
        "no_amount": "нет суммы / сумма отключена в правилах",
        "below_min_amount": "ниже минимальной суммы в настройках",
        "bad_sum": "некорректная сумма",
    }.get(str(code), str(code))


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def create_run(db: Session, trigger_type: str, task_id: int | None = None) -> ParseRun:
    run = ParseRun(status="queued", trigger_type=trigger_type, task_id=task_id)
    db.add(run)
    db.commit()
    db.refresh(run)
    return run


def get_run(db: Session, run_id: int) -> ParseRun | None:
    return db.get(ParseRun, run_id)


def list_runs(db: Session, *, limit: int = 50, offset: int = 0) -> list[ParseRun]:
    return (
        db.query(ParseRun)
        .order_by(ParseRun.created_at.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )


def increment_joined(db: Session, run_id: int) -> None:
    run = db.get(ParseRun, run_id)
    if run:
        run.joined_run_count = int(run.joined_run_count or 0) + 1
        db.commit()


def migration_legacy_null_selection(db: Session, run_id: int) -> bool:
    """
    После ADD COLUMN passed_filter со значением по умолчанию 0 все строки получили «не отобран»,
    хотя для реально отобранных первичная причина не заполнялась (passed_filter был True в приложении).

    Признак: ни одной строки с passed_filter=True, но total_filtered > 0 и число записей без primary_reason
    не превышает отбор (частично совпадает из‑за краевых случаев вроде одной записи с ложной причиной).
    """
    run_row = db.get(ParseRun, run_id)
    if not run_row:
        return False
    tf = int(run_row.total_filtered or 0)
    if tf <= 0:
        return False
    any_pass = (
        db.query(ParseRunItem.id)
        .filter(ParseRunItem.run_id == run_id, ParseRunItem.passed_filter.is_(True))
        .first()
        is not None
    )
    if any_pass:
        return False
    null_total = (
        db.query(ParseRunItem)
        .filter(ParseRunItem.run_id == run_id, ParseRunItem.primary_reason.is_(None))
        .count()
    )
    return null_total > 0 and null_total <= tf


def repair_passed_filter_after_migration(db: Session) -> int:
    """Одноразово выставляет passed_filter=True строкам без primary_reason (эффект миграции колонки)."""
    n = 0
    runs = db.query(ParseRun).filter(ParseRun.total_filtered > 0).all()
    for run in runs:
        if migration_legacy_null_selection(db, run.id) is False:
            continue
        null_items = (
            db.query(ParseRunItem)
            .filter(ParseRunItem.run_id == run.id, ParseRunItem.primary_reason.is_(None))
            .all()
        )
        for row in null_items:
            row.passed_filter = True
            n += 1
    if n:
        db.commit()
    return n


def list_run_items(
    db: Session,
    run_id: int,
    *,
    limit: int = 100,
    offset: int = 0,
    search: str | None = None,
    platform_code: str | None = None,
    selected: str = "all",
    sort: str = "selected_first",
) -> tuple[list[ParseRunItem], int]:
    q = db.query(ParseRunItem).filter(ParseRunItem.run_id == run_id)

    if search and search.strip():
        term = f"%{search.strip()}%"
        q = q.filter(
            or_(
                ParseRunItem.name.ilike(term),
                ParseRunItem.company.ilike(term),
                ParseRunItem.uniknumber.ilike(term),
            )
        )

    if platform_code and platform_code.strip() and platform_code.strip().lower() != "all":
        q = q.filter(ParseRunItem.platform_code == platform_code.strip())

    sel = (selected or "all").strip().lower()
    legacy_null = migration_legacy_null_selection(db, run_id)
    if sel == "passed":
        if legacy_null:
            q = q.filter(
                or_(
                    ParseRunItem.passed_filter.is_(True),
                    ParseRunItem.llm_result.is_(True),
                    ParseRunItem.primary_reason.is_(None),
                )
            )
        else:
            n_pass_col = q.filter(ParseRunItem.passed_filter.is_(True)).count()
            run_row = db.get(ParseRun, run_id)
            tf = int(run_row.total_filtered or 0) if run_row else 0
            if n_pass_col == 0 and tf > 0:
                q = q.filter(
                    or_(
                        ParseRunItem.passed_filter.is_(True),
                        ParseRunItem.llm_result.is_(True),
                    )
                )
            else:
                q = q.filter(ParseRunItem.passed_filter.is_(True))
    elif sel == "rejected":
        if legacy_null:
            q = q.filter(ParseRunItem.passed_filter.is_(False), ParseRunItem.primary_reason.isnot(None))
        else:
            q = q.filter(ParseRunItem.passed_filter.is_(False))

    total = q.count()

    sort_mode = (sort or "selected_first").strip().lower()
    if sort_mode == "selected_first":
        if legacy_null and sel in ("passed", "all"):
            selected_rank = or_(ParseRunItem.passed_filter.is_(True), ParseRunItem.primary_reason.is_(None))
            q = q.order_by(case((selected_rank, 1), else_=0).desc(), ParseRunItem.id)
        else:
            q = q.order_by(ParseRunItem.passed_filter.desc(), ParseRunItem.id)
    else:
        q = q.order_by(ParseRunItem.id)

    rows = q.offset(offset).limit(limit).all()
    return rows, total


def run_to_dict(run: ParseRun) -> dict[str, Any]:
    return {
        "id": run.id,
        "status": run.status,
        "trigger_type": run.trigger_type,
        "started_at": run.started_at.isoformat() if run.started_at else None,
        "finished_at": run.finished_at.isoformat() if run.finished_at else None,
        "error_text": run.error_text,
        "total_found": run.total_found,
        "total_filtered": run.total_filtered,
        "settings_version": run.settings_version,
        "joined_run_count": run.joined_run_count,
        "task_id": run.task_id,
        "created_at": run.created_at.isoformat() if run.created_at else None,
        "updated_at": run.updated_at.isoformat() if run.updated_at else None,
    }


def platform_stat_to_dict(row: ParseRunPlatformStat) -> dict[str, Any]:
    return {
        "id": row.id,
        "platform_code": row.platform_code,
        "total_found": row.found,  # Переименовано для фронтенда
        "total_filtered": row.filtered,  # Переименовано для фронтенда
        "found": row.found,
        "filtered": row.filtered,
        "started_at": None,
        "finished_at": None,
    }


def item_to_dict(row: ParseRunItem, *, legacy_null: bool = False) -> dict[str, Any]:
    raw: dict[str, Any] = {}
    if row.raw_payload_json:
        try:
            raw = json.loads(row.raw_payload_json)
        except (json.JSONDecodeError, TypeError):
            raw = {}
    regex_categories = _payload_regex_categories(raw)
    selection_key = raw.get("_primary_category_key")
    if not selection_key and row.regex_status and ":" in str(row.regex_status):
        selection_key = str(row.regex_status).split(":", 1)[0]
    price_pass_eff = row.price_pass
    if price_pass_eff is None and "_price_pass" in raw:
        price_pass_eff = bool(raw.get("_price_pass"))

    effective_selected = bool(row.passed_filter) or (
        legacy_null and row.primary_reason is None
    )
    price_code = raw.get("_price_reason") if raw.get("_price_pass") is False else None

    return {
        "id": row.id,
        "platform_code": row.platform_code,
        "item_type": row.item_type,
        "href": row.href,
        "company": row.company,
        "title": row.name,  # Переименовано для фронтенда
        "name": row.name,
        "external_id": row.uniknumber,  # Переименовано для фронтенда
        "uniknumber": row.uniknumber,
        "price_display": row.price_display,
        "sum": float(row.sum) if row.sum is not None else None,
        "date_to_display": row.date_to_display,
        "category": row.category,
        "selection_category_key": selection_key,
        "passed_filter": row.passed_filter,
        "is_selected": effective_selected,
        "price_pass": price_pass_eff if price_pass_eff is not None else row.price_pass,
        "price_reason_code": price_code,
        "price_reason_detail": _price_reason_human(price_code),
        "regex_status": row.regex_status,
        "regex_confidence": float(row.regex_confidence) if row.regex_confidence is not None else None,
        "regex_categories": regex_categories,
        "llm_decision": row.llm_result,  # Переименовано для фронтенда
        "llm_result": row.llm_result,
        "llm_confidence": float(row.llm_confidence) if row.llm_confidence is not None else None,
        "llm_reason": row.llm_reason,
        "primary_reason": row.primary_reason,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


def list_platform_stats(db: Session, run_id: int) -> list[ParseRunPlatformStat]:
    return (
        db.query(ParseRunPlatformStat)
        .filter(ParseRunPlatformStat.run_id == run_id)
        .order_by(ParseRunPlatformStat.id)
        .all()
    )

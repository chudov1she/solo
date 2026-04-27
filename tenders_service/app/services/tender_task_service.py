from __future__ import annotations

import json
from typing import Any

from sqlalchemy.orm import Session

from app.models.platform import Platform
from app.models.tender_task import TenderTask


def _safe_json_obj(raw: str | None) -> dict[str, Any]:
    if not raw:
        return {}
    try:
        v = json.loads(raw)
        return v if isinstance(v, dict) else {}
    except Exception:
        return {}


def _safe_json_codes(raw: str | None) -> list[str]:
    if not raw:
        return []
    try:
        v = json.loads(raw)
        if not isinstance(v, list):
            return []
        return [str(x).strip().lower() for x in v if str(x).strip()]
    except Exception:
        return []


def task_to_dict(t: TenderTask) -> dict[str, Any]:
    return {
        "id": t.id,
        "name": t.name,
        "platform_codes": _safe_json_codes(t.platform_codes_json),
        "days_overrides": _safe_json_obj(t.days_overrides_json),
        "created_at": t.created_at.isoformat() if t.created_at else None,
        "updated_at": t.updated_at.isoformat() if t.updated_at else None,
    }


def list_tasks(db: Session, *, limit: int = 100, offset: int = 0) -> list[TenderTask]:
    return (
        db.query(TenderTask)
        .order_by(TenderTask.created_at.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )


def get_task(db: Session, task_id: int) -> TenderTask | None:
    return db.get(TenderTask, task_id)


def delete_task(db: Session, task_id: int) -> bool:
    t = db.get(TenderTask, task_id)
    if not t:
        return False
    db.delete(t)
    db.commit()
    return True


def create_task(
    db: Session,
    *,
    name: str,
    platform_codes: list[str],
    days_overrides: dict[str, int] | None = None,
) -> TenderTask:
    codes = [str(c).strip().lower() for c in platform_codes if str(c).strip()]
    if not codes:
        raise ValueError("platform_codes must be non-empty")

    known = {str(row[0]).strip().lower() for row in db.query(Platform.code).all()}
    for c in codes:
        if c not in known:
            raise ValueError(f"Unknown platform code: {c}")

    overrides = days_overrides or {}
    clean_overrides: dict[str, int] = {}
    for k, v in overrides.items():
        key = str(k).strip().lower()
        if key in codes:
            clean_overrides[key] = max(0, min(365, int(v)))

    row = TenderTask(
        name=name.strip()[:200] or "Задача",
        platform_codes_json=json.dumps(codes, ensure_ascii=False),
        days_overrides_json=json.dumps(clean_overrides, ensure_ascii=False) if clean_overrides else None,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row

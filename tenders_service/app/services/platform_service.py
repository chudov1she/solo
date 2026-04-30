from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.parse_run import ParseRun, ParseRunPlatformStat
from app.models.platform import Platform


def list_platforms(db: Session) -> list[Platform]:
    return db.query(Platform).order_by(Platform.sort_order, Platform.code).all()


def get_by_code(db: Session, code: str) -> Platform | None:
    return db.query(Platform).filter(Platform.code == code.lower()).first()


def patch_platform(
    db: Session,
    platform: Platform,
    *,
    enabled: bool | None = None,
    days_back: int | None = None,
    display_name: str | None = None,
    config_json: str | None = None,
) -> Platform:
    if enabled is not None:
        platform.enabled = enabled
    if days_back is not None:
        platform.days_back = max(0, int(days_back))
    if display_name is not None:
        platform.display_name = display_name
    if config_json is not None:
        platform.config_json = config_json
    db.commit()
    db.refresh(platform)
    return platform


def platform_to_dict(p: Platform) -> dict[str, Any]:
    return {
        "id": p.id,
        "code": p.code,
        "display_name": p.display_name,
        "enabled": p.enabled,
        "days_back": p.days_back,
        "sort_order": p.sort_order,
        "config_json": p.config_json,
        "created_at": p.created_at.isoformat() if p.created_at else None,
        "updated_at": p.updated_at.isoformat() if p.updated_at else None,
    }


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _to_aware_utc(ts: datetime) -> datetime:
    if ts.tzinfo is None:
        return ts.replace(tzinfo=timezone.utc)
    return ts.astimezone(timezone.utc)


def list_platform_freshness(
    db: Session,
    *,
    warning_hours: int = 24,
    error_hours: int = 48,
    enabled_only: bool = True,
) -> list[dict[str, Any]]:
    w_hours = max(1, int(warning_hours))
    e_hours = max(w_hours + 1, int(error_hours))
    now = _utcnow()

    p_query = db.query(Platform)
    if enabled_only:
        p_query = p_query.filter(Platform.enabled.is_(True))
    platforms = p_query.order_by(Platform.sort_order, Platform.code).all()

    if not platforms:
        return []

    rows = (
        db.query(
            ParseRunPlatformStat.platform_code,
            func.max(ParseRun.finished_at),
        )
        .join(ParseRun, ParseRun.id == ParseRunPlatformStat.run_id)
        .filter(ParseRun.status == "success")
        .group_by(ParseRunPlatformStat.platform_code)
        .all()
    )
    last_success_map: dict[str, datetime] = {str(code): ts for code, ts in rows if code and ts}

    out: list[dict[str, Any]] = []
    for p in platforms:
        ts = last_success_map.get(p.code)
        if ts is None:
            out.append(
                {
                    "code": p.code,
                    "display_name": p.display_name,
                    "enabled": p.enabled,
                    "status": "unknown",
                    "severity": "warning",
                    "message": "Нет успешных прогонов для площадки",
                    "last_success_at": None,
                    "age_hours": None,
                }
            )
            continue

        ts_utc = _to_aware_utc(ts)
        age_hours = (now - ts_utc).total_seconds() / 3600.0
        if age_hours >= e_hours:
            status = "error"
            severity = "critical"
            message = f"Нет успешного сбора более {e_hours} ч"
        elif age_hours >= w_hours:
            status = "warning"
            severity = "warning"
            message = f"Нет успешного сбора более {w_hours} ч"
        else:
            status = "healthy"
            severity = "info"
            message = "Сбор выполняется в пределах SLA"

        out.append(
            {
                "code": p.code,
                "display_name": p.display_name,
                "enabled": p.enabled,
                "status": status,
                "severity": severity,
                "message": message,
                "last_success_at": ts_utc.isoformat(),
                "age_hours": round(age_hours, 1),
            }
        )
    return out

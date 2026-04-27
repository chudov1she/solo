from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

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

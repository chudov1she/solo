from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.deps.api_key import require_api_key
from app.schemas.platforms import PlatformFreshnessOut, PlatformOut, PlatformPatch
from app.services import platform_service

router = APIRouter(prefix="/platforms", tags=["Площадки"], dependencies=[Depends(require_api_key)])


@router.get("", response_model=list[PlatformOut], summary="Список площадок")
def list_platforms(db: Session = Depends(get_db)) -> list[PlatformOut]:
    rows = platform_service.list_platforms(db)
    return [PlatformOut.model_validate(platform_service.platform_to_dict(p)) for p in rows]


@router.patch("/{code}", response_model=PlatformOut, summary="Обновить площадку")
def patch_platform(code: str, body: PlatformPatch, db: Session = Depends(get_db)) -> PlatformOut:
    p = platform_service.get_by_code(db, code)
    if not p:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Platform not found")
    updated = platform_service.patch_platform(
        db,
        p,
        enabled=body.enabled,
        days_back=body.days_back,
        display_name=body.display_name,
        config_json=body.config_json,
    )
    return PlatformOut.model_validate(platform_service.platform_to_dict(updated))


@router.get(
    "/freshness",
    response_model=list[PlatformFreshnessOut],
    summary="Состояние свежести сбора по площадкам",
)
def list_platform_freshness(
    warning_hours: int = 24,
    error_hours: int = 48,
    enabled_only: bool = True,
    db: Session = Depends(get_db),
) -> list[PlatformFreshnessOut]:
    rows = platform_service.list_platform_freshness(
        db,
        warning_hours=warning_hours,
        error_hours=error_hours,
        enabled_only=enabled_only,
    )
    return [PlatformFreshnessOut.model_validate(row) for row in rows]

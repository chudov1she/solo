from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core import runtime as rt
from app.db.session import get_db
from app.deps.api_key import require_api_key
from app.schemas.settings import ServiceSettingsPublic, ServiceSettingsUpdate

router = APIRouter(prefix="/settings", tags=["Настройки"], dependencies=[Depends(require_api_key)])


@router.get("", response_model=ServiceSettingsPublic, summary="Эффективные настройки")
def get_settings(db: Session = Depends(get_db)) -> ServiceSettingsPublic:
    merged = rt.refresh_runtime_settings(db)
    stored = rt.get_stored_keys(db)
    return ServiceSettingsPublic(
        min_tender_amount=int(merged["min_tender_amount"]),
        include_tenders_without_amount=bool(merged["include_tenders_without_amount"]),
        parse_execution_mode=merged["parse_execution_mode"],  # type: ignore[arg-type]
        browser_headless=bool(merged["browser_headless"]),
        browser_timeout_ms=int(merged["browser_timeout_ms"]),
        llm_batch_size=int(merged["llm_batch_size"]),
        settings_version=int(merged["settings_version"]),
        email_send_enabled=bool(merged["email_send_enabled"]),
        email_recipients=str(merged["email_recipients"] or ""),
        email_subject=str(merged["email_subject"] or "Актуальные тендеры"),
        email_send_empty=bool(merged["email_send_empty"]),
        keys_overridden_from_database=stored,
    )


@router.patch("", response_model=ServiceSettingsPublic, summary="Частичное обновление настроек")
def patch_settings(body: ServiceSettingsUpdate, db: Session = Depends(get_db)) -> ServiceSettingsPublic:
    raw = body.model_dump(exclude_unset=True, mode="python")
    if not raw:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Empty body")
    updates: dict = {}
    for k, v in raw.items():
        updates[k] = v
    try:
        rt.upsert_settings(db, updates)
        db.commit()
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    merged = rt.refresh_runtime_settings(db)
    stored = rt.get_stored_keys(db)
    return ServiceSettingsPublic(
        min_tender_amount=int(merged["min_tender_amount"]),
        include_tenders_without_amount=bool(merged["include_tenders_without_amount"]),
        parse_execution_mode=merged["parse_execution_mode"],  # type: ignore[arg-type]
        browser_headless=bool(merged["browser_headless"]),
        browser_timeout_ms=int(merged["browser_timeout_ms"]),
        llm_batch_size=int(merged["llm_batch_size"]),
        settings_version=int(merged["settings_version"]),
        email_send_enabled=bool(merged["email_send_enabled"]),
        email_recipients=str(merged["email_recipients"] or ""),
        email_subject=str(merged["email_subject"] or "Актуальные тендеры"),
        email_send_empty=bool(merged["email_send_empty"]),
        keys_overridden_from_database=stored,
    )

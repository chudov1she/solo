from __future__ import annotations

import asyncio

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core import runtime as rt
from app.core.config import settings
from app.db.session import get_db
from app.deps.api_key import require_api_key
from app.schemas.service_settings import ServiceSettingsPublic, ServiceSettingsUpdate
from app.services import system_state_service
from app.services.map_generator import close_map_generator

router = APIRouter(prefix="/settings", tags=["Настройки"], dependencies=[Depends(require_api_key)])

_KEYS_REQUIRING_MAP_RESET: frozenset[str] = frozenset(
    {
        "playwright_headless",
        "playwright_default_navigation_timeout_ms",
        "playwright_default_timeout_ms",
        "playwright_user_agent",
        "map_browser_debug_log",
        "map_page_settle_seconds",
        "map_page_goto_timeout_ms",
        "map_map_load_timeout_ms",
        "use_map_generation",
    }
)


def _normalize_patch_urls(raw: dict[str, object]) -> dict[str, object | None]:
    out = dict(raw)
    for key in (
        "rosreestr_api_url",
        "rosreestr_lk_api_url",
        "object_storage_endpoint_url",
        "object_storage_public_base_url",
    ):
        if key not in out or out[key] is None:
            continue
        out[key] = str(out[key])
    return out


@router.get(
    "",
    response_model=ServiceSettingsPublic,
    summary="Получить настройки",
    description=(
        "Возвращает эффективные значения: приоритет у значений из БД. "
        "При первом запуске сервиса в таблицу app_settings автоматически записываются "
        "все поддерживаемые ключи из .env / переменных окружения на момент старта процесса."
    ),
)
def get_service_settings(db: Session = Depends(get_db)) -> ServiceSettingsPublic:
    merged = rt.refresh_runtime_settings(db)
    if (settings.rosreestr_api_key or "").strip() and system_state_service.get_api_balance(db) is None:
        system_state_service.refresh_balance_from_lk(db)
        db.commit()
        merged = rt.refresh_runtime_settings(db)
    stored = rt.get_stored_keys(db)
    payload = {**merged, "keys_overridden_from_database": stored}
    return ServiceSettingsPublic.model_validate(payload)


@router.patch(
    "",
    response_model=ServiceSettingsPublic,
    summary="Изменить настройки",
    description=(
        "Частичное обновление. Передайте `null` по ключу, чтобы удалить строку из БД "
        "и снова использовать значение из .env (через merge с дефолтами при старте процесса)."
    ),
)
def patch_service_settings(
    body: ServiceSettingsUpdate,
    db: Session = Depends(get_db),
) -> ServiceSettingsPublic:
    raw = body.model_dump(exclude_unset=True, mode="python")
    if not raw:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Тело запроса пустое")
    updates = _normalize_patch_urls(raw)
    try:
        merged = rt.upsert_settings(db, updates)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    if _KEYS_REQUIRING_MAP_RESET.intersection(updates.keys()):
        try:
            asyncio.run(close_map_generator())
        except RuntimeError:
            pass

    stored = rt.get_stored_keys(db)
    payload = {**merged, "keys_overridden_from_database": stored}
    return ServiceSettingsPublic.model_validate(payload)

from __future__ import annotations

import json
import os
import threading
from typing import Any, Final

from sqlalchemy.orm import Session

from app.core.config import canonical_rosreestr_lk_api_url, settings
from app.db.session import SessionLocal
from app.models.app_setting import AppSetting

_lock = threading.RLock()
_effective: dict[str, Any] = {}

# Ключи, которые можно хранить в БД и менять через API (секреты только из .env).
ALLOWED_KEYS: Final[frozenset[str]] = frozenset(
    {
        "task_execution_mode",
        "api_simulation_mode",
        "use_map_generation",
        "rosreestr_timeout_seconds",
        "rosreestr_api_url",
        "rosreestr_lk_api_url",
        "realtime_token_ttl_seconds",
        "task_created_by",
        "object_storage_enabled",
        "object_storage_endpoint_url",
        "object_storage_region",
        "object_storage_bucket",
        "object_storage_public_base_url",
        "playwright_headless",
        "playwright_default_navigation_timeout_ms",
        "playwright_default_timeout_ms",
        "playwright_user_agent",
        "map_browser_debug_log",
        "map_page_settle_seconds",
        "map_page_goto_timeout_ms",
        "map_map_load_timeout_ms",
    }
)

# Синхронизация в os.environ для map_generator / Playwright (читают getenv).
_ENV_FOR_KEY: Final[dict[str, str]] = {
    "playwright_headless": "PLAYWRIGHT_HEADLESS",
    "playwright_default_navigation_timeout_ms": "PLAYWRIGHT_DEFAULT_NAVIGATION_TIMEOUT_MS",
    "playwright_default_timeout_ms": "PLAYWRIGHT_DEFAULT_TIMEOUT_MS",
    "playwright_user_agent": "PLAYWRIGHT_USER_AGENT",
    "map_browser_debug_log": "MAP_BROWSER_DEBUG_LOG",
    "map_page_settle_seconds": "MAP_PAGE_SETTLE_SECONDS",
    "map_page_goto_timeout_ms": "MAP_PAGE_GOTO_TIMEOUT_MS",
    "map_map_load_timeout_ms": "MAP_MAP_LOAD_TIMEOUT_MS",
}


def _defaults() -> dict[str, Any]:
    return {
        "task_execution_mode": (settings.task_execution_mode or "emulated").strip().lower(),
        "api_simulation_mode": bool(settings.api_simulation_mode),
        "use_map_generation": bool(settings.use_map_generation),
        "rosreestr_timeout_seconds": int(settings.rosreestr_timeout_seconds),
        "rosreestr_api_url": str(settings.rosreestr_api_url),
        "rosreestr_lk_api_url": str(settings.rosreestr_lk_api_url),
        "realtime_token_ttl_seconds": int(settings.realtime_token_ttl_seconds),
        "task_created_by": str(settings.task_created_by),
        "object_storage_enabled": bool(settings.object_storage_enabled),
        "object_storage_endpoint_url": settings.object_storage_endpoint_url,
        "object_storage_region": str(settings.object_storage_region),
        "object_storage_bucket": settings.object_storage_bucket,
        "object_storage_public_base_url": settings.object_storage_public_base_url,
        "playwright_headless": bool(settings.playwright_headless),
        "playwright_default_navigation_timeout_ms": int(settings.playwright_default_navigation_timeout_ms),
        "playwright_default_timeout_ms": int(settings.playwright_default_timeout_ms),
        "playwright_user_agent": settings.playwright_user_agent,
        "map_browser_debug_log": bool(settings.map_browser_debug_log),
        "map_page_settle_seconds": float(settings.map_page_settle_seconds),
        "map_page_goto_timeout_ms": int(settings.map_page_goto_timeout_ms),
        "map_map_load_timeout_ms": int(settings.map_map_load_timeout_ms),
    }


def _coerce_value(key: str, raw: Any) -> Any:
    if key == "task_execution_mode":
        v = str(raw).strip().lower()
        if v not in {"emulated", "real"}:
            raise ValueError("task_execution_mode: допустимо emulated или real")
        return v
    if key in {
        "api_simulation_mode",
        "use_map_generation",
        "object_storage_enabled",
        "playwright_headless",
        "map_browser_debug_log",
    }:
        if isinstance(raw, bool):
            return raw
        if isinstance(raw, str):
            return raw.strip().lower() in ("1", "true", "yes", "on")
        return bool(raw)
    if key in {
        "rosreestr_timeout_seconds",
        "realtime_token_ttl_seconds",
        "playwright_default_navigation_timeout_ms",
        "playwright_default_timeout_ms",
        "map_page_goto_timeout_ms",
        "map_map_load_timeout_ms",
    }:
        v = int(raw)
        if v < 1:
            raise ValueError(f"{key}: должно быть >= 1")
        return v
    if key == "map_page_settle_seconds":
        v = float(raw)
        if v <= 0 or v > 120:
            raise ValueError("map_page_settle_seconds: допустимо (0, 120]")
        return v
    if key in {"rosreestr_api_url", "rosreestr_lk_api_url"}:
        v = str(raw).strip()
        if not v.startswith(("http://", "https://")):
            raise ValueError(f"{key}: ожидается URL http(s)://")
        if key == "rosreestr_lk_api_url":
            v = canonical_rosreestr_lk_api_url(v)
        return v
    if key == "task_created_by":
        v = str(raw).strip()
        if len(v) > 120:
            raise ValueError("task_created_by: не длиннее 120 символов")
        return v
    if key in {"object_storage_endpoint_url", "object_storage_bucket", "object_storage_public_base_url"}:
        if raw is None or raw == "":
            return None
        return str(raw).strip()
    if key == "object_storage_region":
        v = str(raw).strip()
        if not v:
            raise ValueError("object_storage_region: не пусто")
        return v
    if key == "playwright_user_agent":
        if raw is None or str(raw).strip() == "":
            return None
        v = str(raw).strip()
        if len(v) > 512:
            raise ValueError("playwright_user_agent: не длиннее 512 символов")
        return v
    raise ValueError(f"Неизвестный ключ: {key}")


def _apply_playwright_map_env(effective: dict[str, Any]) -> None:
    for internal, env_name in _ENV_FOR_KEY.items():
        if internal not in effective:
            continue
        val = effective[internal]
        if internal == "playwright_user_agent":
            if val:
                os.environ[env_name] = str(val)
            else:
                os.environ.pop(env_name, None)
            continue
        if isinstance(val, bool):
            os.environ[env_name] = "true" if val else "false"
        elif isinstance(val, float):
            os.environ[env_name] = str(val)
        else:
            os.environ[env_name] = str(int(val))


def _load_overrides(db: Session) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for row in db.query(AppSetting).filter(AppSetting.key.in_(ALLOWED_KEYS)).all():
        try:
            parsed = json.loads(row.value)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Некорректный JSON в app_settings[{row.key}]: {exc}") from exc
        out[row.key] = _coerce_value(row.key, parsed)
    return out


def seed_app_settings_from_env_defaults(db: Session) -> int:
    """Создать недостающие строки `app_settings` из текущих дефолтов Settings (.env).

    Идемпотентно: существующие ключи не трогаем. Новые ключи из ALLOWED_KEYS при
    обновлении кода появятся в БД при следующем старте процесса.
    """
    defaults = _defaults()
    missing_in_defaults = ALLOWED_KEYS - defaults.keys()
    if missing_in_defaults:
        raise RuntimeError(
            "_defaults() не синхронизирован с ALLOWED_KEYS, не хватает: "
            + ", ".join(sorted(missing_in_defaults))
        )
    inserted = 0
    for key in sorted(ALLOWED_KEYS):
        if db.get(AppSetting, key) is not None:
            continue
        coerced = _coerce_value(key, defaults[key])
        db.add(AppSetting(key=key, value=json.dumps(coerced, ensure_ascii=False)))
        inserted += 1
    return inserted


def sync_env_controlled_settings(db: Session) -> int:
    """Force critical runtime mode flags from current env defaults on startup."""
    defaults = _defaults()
    controlled_keys = {
        "task_execution_mode",
        "api_simulation_mode",
        "use_map_generation",
        "playwright_headless",
    }
    updated = 0
    for key in controlled_keys:
        payload = json.dumps(_coerce_value(key, defaults[key]), ensure_ascii=False)
        row = db.get(AppSetting, key)
        if row is None:
            db.add(AppSetting(key=key, value=payload))
            updated += 1
            continue
        if row.value != payload:
            row.value = payload
            updated += 1
    return updated


def refresh_runtime_settings(db: Session | None = None) -> dict[str, Any]:
    """Перечитать БД, объединить с .env и обновить os.environ для карты/Playwright."""
    global _effective
    own_session = db is None
    session = db or SessionLocal()
    try:
        overrides = _load_overrides(session)
        merged = _defaults()
        merged.update(overrides)
        merged["task_execution_mode"] = str(merged["task_execution_mode"]).strip().lower()
        if merged["task_execution_mode"] not in {"emulated", "real"}:
            merged["task_execution_mode"] = "emulated"
        merged["rosreestr_timeout_seconds"] = max(15, min(int(merged["rosreestr_timeout_seconds"]), 600))
        merged["realtime_token_ttl_seconds"] = max(30, min(int(merged["realtime_token_ttl_seconds"]), 86_400))
        merged["playwright_default_navigation_timeout_ms"] = max(
            5_000, min(int(merged["playwright_default_navigation_timeout_ms"]), 600_000)
        )
        merged["playwright_default_timeout_ms"] = max(
            5_000, min(int(merged["playwright_default_timeout_ms"]), 600_000)
        )
        merged["map_page_goto_timeout_ms"] = max(5_000, min(int(merged["map_page_goto_timeout_ms"]), 600_000))
        merged["map_map_load_timeout_ms"] = max(5_000, min(int(merged["map_map_load_timeout_ms"]), 600_000))
        _apply_playwright_map_env(merged)
        with _lock:
            _effective = merged
        return dict(merged)
    finally:
        if own_session:
            session.close()


def get_effective_settings() -> dict[str, Any]:
    with _lock:
        if not _effective:
            refresh_runtime_settings()
        return dict(_effective)


def get_stored_keys(db: Session) -> list[str]:
    rows = db.query(AppSetting.key).filter(AppSetting.key.in_(ALLOWED_KEYS)).all()
    return sorted({r[0] for r in rows})


def upsert_settings(db: Session, updates: dict[str, Any]) -> dict[str, Any]:
    for key, raw in updates.items():
        if key not in ALLOWED_KEYS:
            raise ValueError(f"Ключ не поддерживается: {key}")
        if raw is None:
            db.query(AppSetting).filter(AppSetting.key == key).delete(synchronize_session=False)
            continue
        coerced = _coerce_value(key, raw)
        row = db.get(AppSetting, key)
        payload = json.dumps(coerced, ensure_ascii=False)
        if row is None:
            db.add(AppSetting(key=key, value=payload))
        else:
            row.value = payload
    db.commit()
    return refresh_runtime_settings(None)


# Удобные геттеры для сервисов (без передачи Session)
def task_execution_mode() -> str:
    return str(get_effective_settings()["task_execution_mode"])


def api_simulation_mode() -> bool:
    return bool(get_effective_settings()["api_simulation_mode"])


def use_map_generation() -> bool:
    return bool(get_effective_settings()["use_map_generation"])


def rosreestr_timeout_seconds() -> int:
    return int(get_effective_settings()["rosreestr_timeout_seconds"])


def rosreestr_api_url() -> str:
    return str(get_effective_settings()["rosreestr_api_url"])


def rosreestr_lk_api_url() -> str:
    return str(get_effective_settings()["rosreestr_lk_api_url"])


def realtime_token_ttl_seconds() -> int:
    return int(get_effective_settings()["realtime_token_ttl_seconds"])


def task_created_by() -> str:
    return str(get_effective_settings()["task_created_by"])


def object_storage_enabled() -> bool:
    return bool(get_effective_settings()["object_storage_enabled"])


def object_storage_endpoint_url() -> str | None:
    v = get_effective_settings()["object_storage_endpoint_url"]
    return None if v in (None, "") else str(v)


def object_storage_region() -> str:
    return str(get_effective_settings()["object_storage_region"])


def object_storage_bucket() -> str | None:
    v = get_effective_settings()["object_storage_bucket"]
    return None if v in (None, "") else str(v)


def object_storage_public_base_url() -> str | None:
    v = get_effective_settings()["object_storage_public_base_url"]
    return None if v in (None, "") else str(v)

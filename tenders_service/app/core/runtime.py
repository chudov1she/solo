from __future__ import annotations

import json
import threading
from typing import Any, Final

from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.app_setting import AppSetting

_lock = threading.RLock()
_effective: dict[str, Any] = {}

ALLOWED_KEYS: Final[frozenset[str]] = frozenset(
    {
        "min_tender_amount",
        "include_tenders_without_amount",
        "parse_execution_mode",
        "browser_headless",
        "browser_timeout_ms",
        "llm_batch_size",
        "settings_version",
        "email_send_enabled",
        "email_recipients",
        "email_subject",
        "email_send_empty",
    }
)


def _defaults() -> dict[str, Any]:
    return {
        "min_tender_amount": 50_000,
        "include_tenders_without_amount": True,
        "parse_execution_mode": (settings.parse_execution_mode or "mock").strip().lower(),
        "browser_headless": bool(settings.browser_headless),
        "browser_timeout_ms": int(settings.browser_timeout_ms),
        "llm_batch_size": 20,
        "settings_version": 1,
        "email_send_enabled": False,
        "email_recipients": "",
        "email_subject": "Актуальные тендеры",
        "email_send_empty": False,
    }


def _coerce(key: str, raw: str) -> Any:
    if key in {"min_tender_amount", "browser_timeout_ms", "llm_batch_size", "settings_version"}:
        return int(raw)
    if key in {"browser_headless", "include_tenders_without_amount", "email_send_enabled", "email_send_empty"}:
        return raw.strip().lower() in {"1", "true", "yes", "on"}
    return raw


def refresh_runtime_settings(db: Session) -> dict[str, Any]:
    merged = _defaults()
    rows = db.query(AppSetting).filter(AppSetting.key.in_(ALLOWED_KEYS)).all()
    for row in rows:
        if row.key in ALLOWED_KEYS:
            merged[row.key] = _coerce(row.key, row.value)
    with _lock:
        _effective.clear()
        _effective.update(merged)
    return dict(merged)


def get_stored_keys(db: Session) -> list[str]:
    rows = db.query(AppSetting.key).filter(AppSetting.key.in_(ALLOWED_KEYS)).all()
    return sorted({r[0] for r in rows})


def get_effective() -> dict[str, Any]:
    with _lock:
        if _effective:
            return dict(_effective)
    return _defaults()


def upsert_settings(db: Session, updates: dict[str, Any]) -> dict[str, Any]:
    for key, value in updates.items():
        if key not in ALLOWED_KEYS:
            raise ValueError(f"Unknown setting key: {key}")
        if value is None:
            db.execute(delete(AppSetting).where(AppSetting.key == key))
            continue
        if key in {"min_tender_amount", "browser_timeout_ms", "llm_batch_size", "settings_version"}:
            v = int(value)
            if v < 0:
                raise ValueError(f"Invalid value for {key}")
            store = str(v)
        elif key in {"browser_headless", "include_tenders_without_amount", "email_send_enabled", "email_send_empty"}:
            store = "true" if bool(value) else "false"
        elif key == "parse_execution_mode":
            s = str(value).strip().lower()
            if s not in {"mock", "real"}:
                raise ValueError("parse_execution_mode must be mock or real")
            store = s
        else:
            store = str(value)
        row = db.get(AppSetting, key)
        if row:
            row.value = store
        else:
            db.add(AppSetting(key=key, value=store))
    return refresh_runtime_settings(db)


def seed_app_settings_from_env_defaults(db: Session) -> None:
    """При первом старте заполняем app_settings значениями из env/дефолтов (как в nspd)."""
    defaults = _defaults()
    for key, val in defaults.items():
        if db.get(AppSetting, key) is None:
            if isinstance(val, bool):
                s = "true" if val else "false"
            else:
                s = str(val)
            db.add(AppSetting(key=key, value=s))


def sync_env_controlled_settings(db: Session) -> None:
    """Force critical runtime mode flags from current env defaults on startup."""
    defaults = _defaults()
    controlled_keys = {"parse_execution_mode", "browser_headless"}
    for key in controlled_keys:
        val = defaults[key]
        if isinstance(val, bool):
            store = "true" if val else "false"
        else:
            store = str(val)
        row = db.get(AppSetting, key)
        if row is None:
            db.add(AppSetting(key=key, value=store))
        else:
            row.value = store


def effective_int(key: str, default: int) -> int:
    v = get_effective().get(key, default)
    try:
        return int(v)
    except (TypeError, ValueError):
        return default

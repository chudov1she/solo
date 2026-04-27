"""Снимок настроек на момент прогона (воспроизводимость)."""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy.orm import Session

from app.core import runtime as runtime_settings
from app.models.llm_profile import LlmProfile
from app.models.platform import Platform
from app.models.regex_rule import RegexFilterRule
from app.models.tender_task import TenderTask


def build_snapshot(db: Session) -> dict[str, Any]:
    merged = runtime_settings.refresh_runtime_settings(db)
    platforms = (
        db.query(Platform)
        .order_by(Platform.sort_order, Platform.code)
        .all()
    )
    rules = (
        db.query(RegexFilterRule)
        .filter(RegexFilterRule.enabled.is_(True))
        .order_by(RegexFilterRule.sort_order, RegexFilterRule.id)
        .all()
    )
    profiles = (
        db.query(LlmProfile)
        .filter(LlmProfile.enabled.is_(True))
        .order_by(LlmProfile.id)
        .all()
    )
    return {
        "min_tender_amount": merged.get("min_tender_amount", 50_000),
        "parse_execution_mode": merged.get("parse_execution_mode", "mock"),
        "browser_headless": merged.get("browser_headless", True),
        "browser_timeout_ms": merged.get("browser_timeout_ms", 30_000),
        "llm_batch_size": merged.get("llm_batch_size", 20),
        "settings_version": merged.get("settings_version", 1),
        "platforms": [
            {
                "code": p.code,
                "display_name": p.display_name,
                "enabled": p.enabled,
                "days_back": p.days_back,
                "config_json": p.config_json,
            }
            for p in platforms
        ],
        "regex_rules": [
            {
                "id": r.id,
                "name": r.name,
                "target_field": r.target_field,
                "pattern": r.pattern,
                "category": r.category,
                "rule_kind": r.rule_kind,
                "sort_order": r.sort_order,
            }
            for r in rules
        ],
        "llm_profiles": [
            {
                "id": pr.id,
                "name": pr.name,
                "category": pr.category,
                "system_prompt": pr.system_prompt,
                "model_override": pr.model_override,
            }
            for pr in profiles
        ],
    }


def snapshot_json(snapshot: dict[str, Any]) -> str:
    return json.dumps(snapshot, ensure_ascii=False, default=str)


def build_snapshot_for_task(db: Session, task: TenderTask) -> dict[str, Any]:
    """
    Снимок как при обычном прогоне, но в platforms только выбранные в задаче коды,
    все они считаются включёнными; days_back можно переопределить по площадке.
    """
    base = build_snapshot(db)
    try:
        codes_list = json.loads(task.platform_codes_json)
    except Exception:
        codes_list = []
    if not isinstance(codes_list, list):
        codes_list = []
    allowed = {str(c).strip().lower() for c in codes_list if str(c).strip()}

    overrides: dict[str, int] = {}
    if task.days_overrides_json:
        try:
            raw = json.loads(task.days_overrides_json)
            if isinstance(raw, dict):
                for k, v in raw.items():
                    try:
                        overrides[str(k).strip().lower()] = int(v)
                    except (TypeError, ValueError):
                        pass
        except Exception:
            pass

    new_platforms: list[dict[str, Any]] = []
    for p in base.get("platforms") or []:
        code = str(p.get("code") or "").strip().lower()
        if code not in allowed:
            continue
        row = dict(p)
        row["enabled"] = True
        if code in overrides:
            row["days_back"] = max(0, min(365, overrides[code]))
        new_platforms.append(row)

    base["platforms"] = new_platforms
    base["_task_id"] = task.id
    base["_task_name"] = task.name
    return base


def build_snapshot_for_run(db: Session, *, task_id: int | None) -> dict[str, Any]:
    if task_id is None:
        return build_snapshot(db)
    task = db.get(TenderTask, task_id)
    if not task:
        return build_snapshot(db)
    return build_snapshot_for_task(db, task)

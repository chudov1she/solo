"""
Предопределённые данные → в SQLite/БД при первом `init_db()`.

Актуальное содержимое начального наполнения хранится в **`seed_snapshot.py`** (зафиксированный
снимок строк для пустых таблиц). Его можно пересобрать после правок regex-паттернов или констант:

    cd tenders_service && python scripts/build_seed_snapshot.py

Исходники для пересборки: `legacy_regex_seed.py`, `seed_defaults.py` (площадки и LLM-промпты).

| Функция | Таблица | Условие вставки |
|---------|---------|------------------|
| `seed_app_settings_from_env_defaults` (runtime) | `app_settings` | нет строки по ключу |
| `seed_platforms_if_empty` | `platforms` | таблица пуста |
| `seed_llm_profiles_if_empty` | `llm_profiles` | таблица пуста |
| `seed_regex_rules_if_empty` | `regex_filter_rules` | таблица пуста |
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.db.seed_snapshot import (
    SNAPSHOT_LLM_PROFILE_ROWS,
    SNAPSHOT_PLATFORM_ROWS,
    SNAPSHOT_REGEX_RULE_ROWS,
)
from app.models.llm_profile import LlmProfile
from app.models.platform import Platform
from app.models.regex_rule import RegexFilterRule


def seed_platforms_if_empty(db: Session) -> None:
    if db.query(Platform).limit(1).first() is not None:
        return
    for i, (code, name, days, en) in enumerate(SNAPSHOT_PLATFORM_ROWS):
        db.add(
            Platform(
                code=code,
                display_name=name,
                enabled=en,
                days_back=days,
                sort_order=i,
            )
        )


def seed_regex_rules_if_empty(db: Session) -> None:
    if db.query(RegexFilterRule).limit(1).first() is not None:
        return
    for name, target_field, pattern, category, rule_kind, sort_order in SNAPSHOT_REGEX_RULE_ROWS:
        db.add(
            RegexFilterRule(
                name=name,
                target_field=target_field,
                pattern=pattern,
                category=category,
                rule_kind=rule_kind,
                enabled=True,
                sort_order=sort_order,
            )
        )


def seed_llm_profiles_if_empty(db: Session) -> None:
    if db.query(LlmProfile).limit(1).first() is not None:
        return
    for name, category, system_prompt, enabled in SNAPSHOT_LLM_PROFILE_ROWS:
        db.add(
            LlmProfile(
                name=name,
                category=category,
                system_prompt=system_prompt,
                enabled=enabled,
            )
        )

#!/usr/bin/env python3
"""
Перезаписывает app/db/seed_snapshot.py данными из текущей БД (DATABASE_URL).

Используйте после настройки площадок / LLM / regex через API, чтобы закрепить это как начальный seed.

    cd tenders_service && python scripts/export_seed_from_database.py

Требует непустые таблицы platforms, llm_profiles, regex_filter_rules (или будет записан только то, что есть).
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def main() -> None:
    from sqlalchemy.orm import Session

    from app.db.session import SessionLocal
    from app.models.llm_profile import LlmProfile
    from app.models.platform import Platform
    from app.models.regex_rule import RegexFilterRule

    db: Session = SessionLocal()
    try:
        platforms = db.query(Platform).order_by(Platform.sort_order, Platform.id).all()
        llms = db.query(LlmProfile).order_by(LlmProfile.id).all()
        rules = (
            db.query(RegexFilterRule)
            .order_by(RegexFilterRule.category, RegexFilterRule.sort_order, RegexFilterRule.id)
            .all()
        )

        platform_rows = [(p.code, p.display_name, p.days_back, p.enabled) for p in platforms]
        llm_rows = [(p.name, p.category, p.system_prompt, p.enabled) for p in llms]
        regex_rows = [
            (r.name, r.target_field, r.pattern, r.category, r.rule_kind, r.sort_order) for r in rules
        ]

        out = ROOT / "app" / "db" / "seed_snapshot.py"
        parts: list[str] = [
            "# -*- coding: utf-8 -*-",
            '"""',
            "Замороженный снимок начальных данных для пустой БД.",
            "",
            "Сгенерировано из текущей БД: scripts/export_seed_from_database.py",
            "Пересборка из кода (legacy + seed_defaults): scripts/build_seed_snapshot.py",
            '"""',
            "",
            "from __future__ import annotations",
            "",
            "# (code, display_name, days_back, enabled)",
            f"SNAPSHOT_PLATFORM_ROWS: list[tuple[str, str, int, bool]] = {platform_rows!r}",
            "",
            "# (name, category, system_prompt, enabled)",
            f"SNAPSHOT_LLM_PROFILE_ROWS: list[tuple[str, str, str, bool]] = {llm_rows!r}",
            "",
            "# (name, target_field, pattern, category, rule_kind, sort_order)",
            f"SNAPSHOT_REGEX_RULE_ROWS: list[tuple[str, str, str, str, str, int]] = {regex_rows!r}",
            "",
        ]
        out.write_text("\n".join(parts), encoding="utf-8")
        print(
            f"Wrote {out.relative_to(ROOT)} — "
            f"platforms={len(platform_rows)}, llm={len(llm_rows)}, regex={len(regex_rows)}"
        )
    finally:
        db.close()


if __name__ == "__main__":
    main()

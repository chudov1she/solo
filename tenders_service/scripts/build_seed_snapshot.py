#!/usr/bin/env python3
"""Пересобирает app/db/seed_snapshot.py из legacy_regex_seed и констант seed.py."""

from __future__ import annotations

from pathlib import Path

# запуск из корня tenders_service: python scripts/build_seed_snapshot.py
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def main() -> None:
    from app.db.legacy_regex_seed import all_legacy_seed_rows
    from app.db.seed_defaults import (
        BUSINESS_FINANCE_PROMPT,
        MARKET_RESEARCH_PROMPT,
        PLATFORM_ROWS,
        VALUATION_PROMPT,
    )

    regex_rows = list(all_legacy_seed_rows())
    llm_rows: list[tuple[str, str, str, bool]] = [
        ("Оценка стоимости", "valuation", VALUATION_PROMPT, True),
        ("Маркетинговые исследования", "market_research", MARKET_RESEARCH_PROMPT, True),
        ("Бизнес-планы и финмоделирование", "business_finance", BUSINESS_FINANCE_PROMPT, True),
    ]

    out = ROOT / "app" / "db" / "seed_snapshot.py"
    parts: list[str] = [
        "# -*- coding: utf-8 -*-",
        '"""',
        "Замороженный снимок начальных данных для пустой БД.",
        "",
        "Используется только если таблицы пусты (init_db / seed_*_if_empty).",
        "Пересборка после правок legacy или платформ:",
        "  cd tenders_service && python scripts/build_seed_snapshot.py",
        '"""',
        "",
        "from __future__ import annotations",
        "",
        "# (code, display_name, days_back, enabled)",
        f"SNAPSHOT_PLATFORM_ROWS: list[tuple[str, str, int, bool]] = {PLATFORM_ROWS!r}",
        "",
        "# (name, category, system_prompt, enabled)",
        f"SNAPSHOT_LLM_PROFILE_ROWS: list[tuple[str, str, str, bool]] = {llm_rows!r}",
        "",
        "# (name, target_field, pattern, category, rule_kind, sort_order)",
        f"SNAPSHOT_REGEX_RULE_ROWS: list[tuple[str, str, str, str, str, int]] = {regex_rows!r}",
        "",
    ]
    out.write_text("\n".join(parts), encoding="utf-8")
    print(f"Wrote {out.relative_to(ROOT)} — regex rules: {len(regex_rows)}")


if __name__ == "__main__":
    main()

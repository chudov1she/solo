"""Добавление колонки passed_filter в parse_run_items (SQLite)."""

from __future__ import annotations

from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine


def migrate_parse_run_items(engine: Engine) -> None:
    insp = inspect(engine)
    if not insp.has_table("parse_run_items"):
        return
    cols = {c["name"] for c in insp.get_columns("parse_run_items")}
    if "passed_filter" in cols:
        return
    with engine.begin() as conn:
        conn.execute(
            text("ALTER TABLE parse_run_items ADD COLUMN passed_filter BOOLEAN NOT NULL DEFAULT 0")
        )


def migrate_regex_target_field_legacy(engine: Engine) -> None:
    """Старые значения name/description → title/combined для согласованности с API."""
    insp = inspect(engine)
    if not insp.has_table("regex_filter_rules"):
        return
    with engine.begin() as conn:
        conn.execute(
            text("UPDATE regex_filter_rules SET target_field = 'title' WHERE target_field IN ('name', 'Name')")
        )
        conn.execute(
            text(
                "UPDATE regex_filter_rules SET target_field = 'combined' WHERE target_field IN ('description', 'Description')"
            )
        )

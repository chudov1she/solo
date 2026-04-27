"""Миграция таблицы regex_filter_rules со старой схемы (mode) на category + rule_kind."""

from __future__ import annotations

import logging
from typing import Any

from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine

logger = logging.getLogger(__name__)


def migrate_regex_filter_rules(engine: Engine) -> None:
    insp = inspect(engine)
    tables = insp.get_table_names()
    if "regex_filter_rules" not in tables:
        return
    cols = {c["name"]: c for c in insp.get_columns("regex_filter_rules")}
    if "category" in cols and "rule_kind" in cols:
        return

    logger.info("Migrating regex_filter_rules: adding category, rule_kind")
    with engine.begin() as conn:
        if "category" not in cols:
            conn.execute(
                text(
                    "ALTER TABLE regex_filter_rules ADD COLUMN category VARCHAR(32) NOT NULL DEFAULT 'valuation'"
                )
            )
        if "rule_kind" not in cols:
            conn.execute(
                text(
                    "ALTER TABLE regex_filter_rules ADD COLUMN rule_kind VARCHAR(32) NOT NULL DEFAULT 'negative'"
                )
            )
        if "mode" in cols:
            conn.execute(
                text(
                    """
                    UPDATE regex_filter_rules
                    SET rule_kind = CASE WHEN lower(mode) = 'include' THEN 'positive' ELSE 'negative' END,
                        category = 'valuation'
                    """
                )
            )
            try:
                conn.execute(text("ALTER TABLE regex_filter_rules DROP COLUMN mode"))
            except Exception:
                logger.warning("Could not DROP COLUMN mode (ignored if unsupported)")

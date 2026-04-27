"""Добавление tender_tasks и колонки parse_runs.task_id (SQLite)."""

from __future__ import annotations

import logging

from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine

logger = logging.getLogger(__name__)


def migrate_tender_tasks(engine: Engine) -> None:
    insp = inspect(engine)
    tables = set(insp.get_table_names())

    if "parse_runs" in tables:
        cols = {c["name"] for c in insp.get_columns("parse_runs")}
        if "task_id" not in cols:
            logger.info("Adding parse_runs.task_id")
            with engine.begin() as conn:
                conn.execute(text("ALTER TABLE parse_runs ADD COLUMN task_id INTEGER"))

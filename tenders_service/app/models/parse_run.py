from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class ParseRun(Base):
    __tablename__ = "parse_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="queued", index=True)
    trigger_type: Mapped[str] = mapped_column(String(32), nullable=False, default="api", index=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    total_found: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_filtered: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    settings_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    joined_run_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    task_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    settings_snapshot_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    platform_stats: Mapped[list["ParseRunPlatformStat"]] = relationship(
        back_populates="run", cascade="all, delete-orphan"
    )
    items: Mapped[list["ParseRunItem"]] = relationship(back_populates="run", cascade="all, delete-orphan")
    logs: Mapped[list["ParseRunLog"]] = relationship(back_populates="run", cascade="all, delete-orphan")


class ParseRunPlatformStat(Base):
    __tablename__ = "parse_run_platform_stats"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("parse_runs.id", ondelete="CASCADE"), nullable=False, index=True)
    platform_code: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    found: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    filtered: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    run: Mapped["ParseRun"] = relationship(back_populates="platform_stats")


class ParseRunItem(Base):
    __tablename__ = "parse_run_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("parse_runs.id", ondelete="CASCADE"), nullable=False, index=True)
    platform_code: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    item_type: Mapped[str] = mapped_column(String(16), nullable=False, default="tender")
    href: Mapped[str | None] = mapped_column(String(1000), nullable=True, index=True)
    company: Mapped[str | None] = mapped_column(String(500), nullable=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    uniknumber: Mapped[str | None] = mapped_column(String(100), nullable=True)
    price_display: Mapped[str | None] = mapped_column(String(100), nullable=True)
    sum: Mapped[Decimal | None] = mapped_column(Numeric(15, 2), nullable=True)
    date_to_display: Mapped[str | None] = mapped_column(String(100), nullable=True)
    category: Mapped[str | None] = mapped_column(String(200), nullable=True)
    passed_filter: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    primary_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    price_pass: Mapped[bool | None] = mapped_column(nullable=True)
    regex_status: Mapped[str | None] = mapped_column(String(128), nullable=True)
    regex_confidence: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    llm_result: Mapped[bool | None] = mapped_column(nullable=True)
    llm_confidence: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    llm_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    raw_payload_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    run: Mapped["ParseRun"] = relationship(back_populates="items")

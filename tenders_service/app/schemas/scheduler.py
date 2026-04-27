from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class SchedulerJobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    trigger_type: Literal["cron", "interval"]
    cron_expr: str | None
    interval_seconds: int | None
    timezone: str
    enabled: bool
    config: dict[str, Any]
    last_run_at: str | None = None
    next_run_at: str | None = None
    created_at: str | None = None
    updated_at: str | None = None


class SchedulerJobCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    trigger_type: Literal["cron", "interval"] = "cron"
    cron_expr: str | None = Field(default=None, max_length=120)
    interval_seconds: int | None = Field(default=None, ge=10, le=86400 * 7)
    timezone: str = "Europe/Moscow"
    enabled: bool = True
    config: dict[str, Any] = Field(default_factory=dict)


class SchedulerJobPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, max_length=120)
    trigger_type: Literal["cron", "interval"] | None = None
    cron_expr: str | None = None
    interval_seconds: int | None = Field(default=None, ge=10, le=86400 * 7)
    timezone: str | None = None
    enabled: bool | None = None
    config: dict[str, Any] | None = None

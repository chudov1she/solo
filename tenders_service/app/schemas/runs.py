from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class ParseRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    status: str
    trigger_type: str
    task_id: int | None = None
    started_at: str | None = None
    finished_at: str | None = None
    error_text: str | None = None
    total_found: int
    total_filtered: int
    settings_version: int
    joined_run_count: int
    created_at: str | None = None
    updated_at: str | None = None


class ParseRunTriggerResponse(BaseModel):
    joined: bool
    run_id: int
    status: str | None = None
    result: dict | None = None


class RunCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    wait: bool = False
    task_id: int | None = None

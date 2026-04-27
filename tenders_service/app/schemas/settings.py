from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ServiceSettingsPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    min_tender_amount: int = Field(ge=0)
    include_tenders_without_amount: bool
    parse_execution_mode: Literal["mock", "real"]
    browser_headless: bool
    browser_timeout_ms: int = Field(ge=1000, le=600_000)
    llm_batch_size: int = Field(ge=1, le=200)
    settings_version: int = Field(ge=1)
    email_send_enabled: bool
    email_recipients: str
    email_subject: str
    email_send_empty: bool
    keys_overridden_from_database: list[str]


class ServiceSettingsUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    min_tender_amount: int | None = Field(default=None, ge=0)
    include_tenders_without_amount: bool | None = None
    parse_execution_mode: Literal["mock", "real"] | None = None
    browser_headless: bool | None = None
    browser_timeout_ms: int | None = Field(default=None, ge=1000, le=600_000)
    llm_batch_size: int | None = Field(default=None, ge=1, le=200)
    settings_version: int | None = Field(default=None, ge=1)
    email_send_enabled: bool | None = None
    email_recipients: str | None = None
    email_subject: str | None = None
    email_send_empty: bool | None = None

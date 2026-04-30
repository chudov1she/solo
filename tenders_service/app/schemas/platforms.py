from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class PlatformOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    display_name: str
    enabled: bool
    days_back: int = Field(ge=0, le=365)
    sort_order: int
    config_json: str | None = None
    created_at: str | None = None
    updated_at: str | None = None


class PlatformPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool | None = None
    days_back: int | None = Field(default=None, ge=0, le=365)
    display_name: str | None = Field(default=None, max_length=200)
    config_json: str | None = None


class PlatformFreshnessOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code: str
    display_name: str
    enabled: bool
    status: str
    severity: str
    message: str
    last_success_at: str | None = None
    age_hours: float | None = None

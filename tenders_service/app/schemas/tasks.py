from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class TenderTaskCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=200)
    platform_codes: list[str] = Field(min_length=1)
    days_overrides: dict[str, int] | None = None


class TenderTaskOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    platform_codes: list[str]
    days_overrides: dict[str, int] = Field(default_factory=dict)
    created_at: str | None = None
    updated_at: str | None = None

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class LlmProfileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    category: str
    system_prompt: str
    enabled: bool
    model_override: str | None = None
    created_at: str | None = None
    updated_at: str | None = None


class LlmProfileCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    category: str = Field(min_length=1, max_length=64)
    system_prompt: str = Field(min_length=10)
    enabled: bool = True
    model_override: str | None = Field(default=None, max_length=120)


class LlmProfilePatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, max_length=200)
    category: str | None = Field(default=None, max_length=64)
    system_prompt: str | None = None
    enabled: bool | None = None
    model_override: str | None = None


class LlmTestRequest(BaseModel):
    names: list[str] = Field(min_length=1, max_length=5)

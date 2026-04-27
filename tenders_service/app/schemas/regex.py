from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


RegexCategory = Literal["valuation", "market_research", "business_finance"]
RegexRuleKind = Literal["negative", "positive", "high_confidence"]


class RegexRuleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    target_field: Literal["title", "company", "combined"]
    pattern: str
    category: RegexCategory
    rule_kind: RegexRuleKind
    enabled: bool
    sort_order: int
    created_at: str | None = None
    updated_at: str | None = None


class RegexRuleCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    target_field: Literal["title", "company", "combined"] = "title"
    pattern: str = Field(min_length=1)
    category: RegexCategory = "valuation"
    rule_kind: RegexRuleKind = "negative"
    enabled: bool = True
    sort_order: int = 0


class RegexRulePatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, max_length=200)
    target_field: Literal["title", "company", "combined"] | None = None
    pattern: str | None = None
    category: RegexCategory | None = None
    rule_kind: RegexRuleKind | None = None
    enabled: bool | None = None
    sort_order: int | None = None


class RegexTestRequest(BaseModel):
    text: str = Field(min_length=1, max_length=50_000)
    category: RegexCategory | None = Field(
        default=None,
        description="Если задано — тест только этой категории; иначе три категории сразу.",
    )


class RegexTestCategoryBlock(BaseModel):
    status: str
    confidence: float | None = None
    matched_rules: list[dict[str, Any]] = Field(default_factory=list)


class RegexFiltersGrouped(BaseModel):
    """Три категории как в TendersParser (keyword_filter + category_filter)."""

    valuation: list[RegexRuleOut] = Field(default_factory=list)
    market_research: list[RegexRuleOut] = Field(default_factory=list)
    business_finance: list[RegexRuleOut] = Field(default_factory=list)


class RegexTestResponse(BaseModel):
    """Ответ теста: либо одна категория (поля верхнего уровня), либо блок categories."""

    text: str | None = None
    status: str | None = None
    confidence: float | None = None
    matched_rules: list[dict[str, Any]] | None = None
    categories: dict[str, RegexTestCategoryBlock] | None = None

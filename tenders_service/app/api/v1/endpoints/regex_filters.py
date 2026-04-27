from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.deps.api_key import require_api_key
from app.schemas.regex import (
    RegexFiltersGrouped,
    RegexRuleCreate,
    RegexRuleOut,
    RegexRulePatch,
    RegexTestCategoryBlock,
    RegexTestRequest,
    RegexTestResponse,
)
from app.services import regex_service

router = APIRouter(prefix="/regex-filters", tags=["Regex"], dependencies=[Depends(require_api_key)])


@router.get("", response_model=list[RegexRuleOut], summary="Список правил (опционально одна категория)")
def list_rules(
    db: Session = Depends(get_db),
    category: str | None = Query(
        None,
        description="valuation | market_research | business_finance",
    ),
) -> list[RegexRuleOut]:
    rows = regex_service.list_rules(db, category=category)
    return [RegexRuleOut.model_validate(regex_service.rule_to_dict(r)) for r in rows]


@router.get("/grouped", response_model=RegexFiltersGrouped, summary="Правила по трём категориям (как в legacy)")
def list_rules_grouped(db: Session = Depends(get_db)) -> RegexFiltersGrouped:
    g = regex_service.list_rules_grouped(db)
    return RegexFiltersGrouped(
        valuation=[RegexRuleOut.model_validate(x) for x in g.get("valuation", [])],
        market_research=[RegexRuleOut.model_validate(x) for x in g.get("market_research", [])],
        business_finance=[RegexRuleOut.model_validate(x) for x in g.get("business_finance", [])],
    )


@router.post("", response_model=RegexRuleOut, summary="Создать правило")
def create_rule(body: RegexRuleCreate, db: Session = Depends(get_db)) -> RegexRuleOut:
    r = regex_service.create_rule(
        db,
        name=body.name,
        target_field=body.target_field,
        pattern=body.pattern,
        category=body.category,
        rule_kind=body.rule_kind,
        enabled=body.enabled,
        sort_order=body.sort_order,
    )
    return RegexRuleOut.model_validate(regex_service.rule_to_dict(r))


@router.patch("/{rule_id}", response_model=RegexRuleOut, summary="Обновить правило")
def patch_rule(rule_id: int, body: RegexRulePatch, db: Session = Depends(get_db)) -> RegexRuleOut:
    r = regex_service.get_rule(db, rule_id)
    if not r:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Rule not found")
    data = body.model_dump(exclude_unset=True)
    updated = regex_service.patch_rule(db, r, **data)
    return RegexRuleOut.model_validate(regex_service.rule_to_dict(updated))


@router.delete("/{rule_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Удалить правило")
def delete_rule(rule_id: int, db: Session = Depends(get_db)) -> None:
    r = regex_service.get_rule(db, rule_id)
    if not r:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Rule not found")
    regex_service.delete_rule(db, r)


@router.post("/test", response_model=RegexTestResponse, summary="Проверить текст по regex (1 или 3 категории)")
def test_regex(body: RegexTestRequest, db: Session = Depends(get_db)) -> RegexTestResponse:
    rules = regex_service.list_rules(db)
    raw = regex_service.test_text(body.text, rules, category=body.category)
    if body.category:
        return RegexTestResponse(
            text=body.text,
            status=raw.get("status"),
            confidence=raw.get("confidence"),
            matched_rules=raw.get("matched_rules"),
        )
    cats_out: dict[str, RegexTestCategoryBlock] = {}
    for k, v in (raw.get("categories") or {}).items():
        cats_out[k] = RegexTestCategoryBlock(
            status=v.get("status", "no"),
            confidence=v.get("confidence"),
            matched_rules=v.get("matched_rules") or [],
        )
    return RegexTestResponse(text=body.text, categories=cats_out)

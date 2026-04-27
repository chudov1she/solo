from __future__ import annotations

import re
from collections import defaultdict
from typing import Any

from sqlalchemy.orm import Session

from app.constants import CATEGORY_KEYS
from app.models.regex_rule import RegexFilterRule
from app.services import filter_pipeline

VALID_RULE_KINDS = {"negative", "positive", "high_confidence"}
VALID_TARGET_FIELDS = {"title", "company", "combined"}


def validate_regex_pattern(pattern: str) -> None:
    """Validate that a regex pattern is safe and compiles correctly."""
    if not pattern or not pattern.strip():
        raise ValueError("Regex pattern cannot be empty")
    
    try:
        re.compile(pattern)
    except re.error as e:
        raise ValueError(f"Invalid regex pattern: {e}") from e


def validate_category(category: str) -> None:
    """Validate that category is one of the allowed categories."""
    normalized = category.strip().lower()
    if normalized not in CATEGORY_KEYS:
        raise ValueError(f"Invalid category: {category}. Must be one of: {', '.join(CATEGORY_KEYS)}")


def validate_rule_kind(rule_kind: str) -> None:
    """Validate that rule kind is one of the allowed kinds."""
    normalized = rule_kind.strip().lower()
    if normalized not in VALID_RULE_KINDS:
        raise ValueError(f"Invalid rule kind: {rule_kind}. Must be one of: {', '.join(VALID_RULE_KINDS)}")


def validate_target_field(target_field: str) -> None:
    """Validate that target field is one of the allowed fields."""
    if target_field not in VALID_TARGET_FIELDS:
        raise ValueError(f"Invalid target field: {target_field}. Must be one of: {', '.join(VALID_TARGET_FIELDS)}")


def list_rules(db: Session, *, category: str | None = None) -> list[RegexFilterRule]:
    q = db.query(RegexFilterRule).order_by(RegexFilterRule.category, RegexFilterRule.sort_order, RegexFilterRule.id)
    if category:
        q = q.filter(RegexFilterRule.category == category.strip().lower())
    return q.all()


def list_rules_grouped(db: Session) -> dict[str, list[dict[str, Any]]]:
    rows = list_rules(db)
    g: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in rows:
        g[r.category].append(rule_to_dict(r))
    return dict(g)


def get_rule(db: Session, rule_id: int) -> RegexFilterRule | None:
    return db.get(RegexFilterRule, rule_id)


def create_rule(
    db: Session,
    *,
    name: str,
    target_field: str,
    pattern: str,
    category: str,
    rule_kind: str,
    enabled: bool,
    sort_order: int,
) -> RegexFilterRule:
    validate_regex_pattern(pattern)
    validate_category(category)
    validate_rule_kind(rule_kind)
    validate_target_field(target_field)
    
    r = RegexFilterRule(
        name=name,
        target_field=target_field,
        pattern=pattern,
        category=category.strip().lower(),
        rule_kind=rule_kind.strip().lower(),
        enabled=enabled,
        sort_order=sort_order,
    )
    db.add(r)
    db.commit()
    db.refresh(r)
    return r


def patch_rule(db: Session, rule: RegexFilterRule, **kwargs: Any) -> RegexFilterRule:
    if "pattern" in kwargs:
        validate_regex_pattern(kwargs["pattern"])
    if "category" in kwargs:
        validate_category(kwargs["category"])
    if "rule_kind" in kwargs:
        validate_rule_kind(kwargs["rule_kind"])
    if "target_field" in kwargs:
        validate_target_field(kwargs["target_field"])
    
    for k in ("name", "target_field", "pattern", "category", "rule_kind", "enabled", "sort_order"):
        if k in kwargs:
            v = kwargs[k]
            if k in ("category", "rule_kind") and isinstance(v, str):
                v = v.strip().lower()
            setattr(rule, k, v)
    db.commit()
    db.refresh(rule)
    return rule


def delete_rule(db: Session, rule: RegexFilterRule) -> None:
    db.delete(rule)
    db.commit()


def rule_to_dict(r: RegexFilterRule) -> dict[str, Any]:
    return {
        "id": r.id,
        "name": r.name,
        "target_field": r.target_field,
        "pattern": r.pattern,
        "category": r.category,
        "rule_kind": r.rule_kind,
        "enabled": r.enabled,
        "sort_order": r.sort_order,
        "created_at": r.created_at.isoformat() if r.created_at else None,
        "updated_at": r.updated_at.isoformat() if r.updated_at else None,
    }


def test_text(
    text: str,
    rules: list[RegexFilterRule],
    *,
    category: str | None = None,
) -> dict[str, Any]:
    enabled_rows = [r for r in rules if r.enabled]
    dicts = [rule_to_dict(r) for r in enabled_rows]
    if category:
        cat = category.strip().lower()
        return filter_pipeline.classify_text_one_category(text, dicts, cat)
    return filter_pipeline.classify_text_all_categories(text, dicts)

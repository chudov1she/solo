"""
Фильтры как в TendersParser ParserRunner:
- минимальная сумма;
- три параллельных regex-классификатора (valuation / market_research / business_finance),
  каждый с наборами negative → high_confidence → подсчёт positive (yes/maybe/no);
- LLM по приоритету: оценка → маркетинг → бизнес (исключая уже принятые по href).
"""

from __future__ import annotations

import re
import time
from collections import defaultdict
from decimal import Decimal
from typing import Any

from app.constants import CATEGORY_KEYS, KEY_TO_RU
from app.services import llm_client


def _target_text(tender: dict[str, Any], target_field: str) -> str:
    name = str(tender.get("name") or "")
    company = str(tender.get("company") or "")
    tf = (target_field or "title").strip().lower()
    if tf == "title":
        return name
    if tf == "company":
        return company
    # combined (+ legacy: любое иное значение трактуем как объединённое поле)
    return f"{company}\n{name}"


def apply_min_amount(
    tender: dict[str, Any], 
    min_amount: int, 
    *, 
    platform_code: str = "",
    include_without_amount: bool = True,
) -> tuple[bool, str | None]:
    """
    Фильтр по минимальной сумме.
    - russneft: всегда пропускаем
    - нет суммы / 0: зависит от include_without_amount
    - иначе: >= min_amount
    """
    raw = tender.get("sum")
    if platform_code == "russneft":
        return True, None
    if raw is None or raw == "" or raw == 0:
        return include_without_amount, "no_amount" if not include_without_amount else None
    try:
        val = Decimal(str(raw))
    except Exception:
        return False, "bad_sum"
    passed = val >= Decimal(min_amount)
    return passed, None if passed else "below_min_amount"


def _rule_matches(rule: dict[str, Any], tender: dict[str, Any]) -> bool:
    try:
        pattern = rule.get("pattern") or ""
        if not pattern:
            return False
        field = rule.get("target_field") or "title"
        text = _target_text(tender, field)
        return bool(re.search(pattern, text, re.IGNORECASE | re.MULTILINE))
    except re.error:
        return False


def group_rules_by_category_and_kind(rules: list[dict[str, Any]]) -> dict[str, dict[str, list[dict[str, Any]]]]:
    out: dict[str, dict[str, list[dict[str, Any]]]] = {
        "valuation": {"negative": [], "high_confidence": [], "positive": []},
        "market_research": {"negative": [], "high_confidence": [], "positive": []},
        "business_finance": {"negative": [], "high_confidence": [], "positive": []},
    }
    for r in rules:
        cat = str(r.get("category") or "valuation").lower()
        if cat not in out:
            cat = "valuation"
        kind = str(r.get("rule_kind") or "negative").lower()
        if kind not in ("negative", "positive", "high_confidence"):
            kind = "negative"
        out[cat][kind].append(r)
    for cat in out:
        for kind in out[cat]:
            out[cat][kind].sort(key=lambda x: (x.get("sort_order", 0), x.get("id", 0)))
    return out


def classify_category_for_tender(
    tender: dict[str, Any],
    grouped: dict[str, list[dict[str, Any]]],
) -> tuple[str, float]:
    """
    Логика как _classify_generic в category_filter / regex_classify в keyword_filter.
    Возвращает (yes|no|maybe, confidence).
    """
    negatives = grouped.get("negative") or []
    highs = grouped.get("high_confidence") or []
    positives = grouped.get("positive") or []

    for rule in negatives:
        if _rule_matches(rule, tender):
            return "no", 0.90

    for rule in highs:
        if _rule_matches(rule, tender):
            return "yes", 0.97

    hits = sum(1 for rule in positives if _rule_matches(rule, tender))
    if hits == 0:
        return "no", 0.95
    if hits == 1:
        return "maybe", 0.55
    return "yes", min(0.70 + hits * 0.05, 0.92)


def _profile_by_category(profiles: list[dict[str, Any]], cat: str) -> dict[str, Any] | None:
    for p in profiles:
        if p.get("category") == cat:
            return p
    return None


def _run_llm_branch(
    candidates: list[dict[str, Any]],
    profile: dict[str, Any] | None,
    batch_size: int,
    *,
    fallback_regex_yes: bool,
    branch_key: str,
) -> list[dict[str, Any]]:
    """Возвращает тендеры, прошедшие LLM по этой ветке (как в legacy)."""
    if not candidates:
        return []
    out: list[dict[str, Any]] = []
    if not profile:
        if fallback_regex_yes:
            for item in candidates:
                if item.get(f"_{branch_key}_status") == "yes":
                    item[f"_llm_{branch_key}"] = {"skipped": True, "reason": "no_llm_profile", "result": True}
                    out.append(item)
        return out

    prompt = str(profile.get("system_prompt") or "")
    model = profile.get("model_override") or None
    for i in range(0, len(candidates), batch_size):
        if i > 0:
            time.sleep(2)
        batch = candidates[i : i + batch_size]
        names = [str(t.get("name") or "") for t in batch]
        try:
            results = llm_client.classify_batch(names, prompt, model=model)
            for item, res in zip(batch, results):
                item[f"_llm_{branch_key}"] = dict(res)
                if bool(res.get("result")) and float(res.get("confidence") or 0) >= 0.5:
                    out.append(item)
        except Exception:
            for item in batch:
                if fallback_regex_yes and item.get(f"_{branch_key}_status") == "yes":
                    item[f"_llm_{branch_key}"] = {"result": True, "confidence": 0.5, "reason": "llm_exception_fallback"}
                    out.append(item)
    return out


def run_pipeline(
    snapshot: dict[str, Any], raw_by_platform: dict[str, list[dict[str, Any]]]
) -> tuple[dict[str, list[dict[str, Any]]], list[dict[str, Any]]]:
    min_amt = int(snapshot.get("min_tender_amount") or 0)
    include_without_amount = bool(snapshot.get("include_tenders_without_amount", True))
    rules_raw = snapshot.get("regex_rules") or []
    grouped_all = group_rules_by_category_and_kind(rules_raw)
    profiles: list[dict[str, Any]] = snapshot.get("llm_profiles") or []
    batch_size = max(1, int(snapshot.get("llm_batch_size") or 20))

    flat: list[dict[str, Any]] = []
    for platform_code, items in raw_by_platform.items():
        for it in items:
            t = dict(it)
            t["_platform_code"] = platform_code
            # По умолчанию считаем, что это тендер. Некоторые источники (ASV, InterRAO) возвращают новости.
            t["item_type"] = str(t.get("item_type") or "tender").strip().lower()
            flat.append(t)

    after_price: list[dict[str, Any]] = []
    for t in flat:
        if str(t.get("item_type") or "tender").lower() != "tender":
            # Новости не участвуют в тендерном пайплайне (цена/regex/LLM) и не могут быть "отобраны".
            t["_price_pass"] = True
            t["_price_reason"] = None
            continue
        ok, reason = apply_min_amount(
            t, 
            min_amt, 
            platform_code=str(t.get("_platform_code") or ""),
            include_without_amount=include_without_amount,
        )
        t["_price_pass"] = ok
        t["_price_reason"] = reason
        if ok:
            after_price.append(t)

    for t in after_price:
        for cat in CATEGORY_KEYS:
            st, conf = classify_category_for_tender(t, grouped_all[cat])
            t[f"_{cat}_status"] = st
            t[f"_{cat}_confidence"] = conf

    final: list[dict[str, Any]] = []
    processed_hrefs: set[str] = set()

    def add_final(item: dict[str, Any], cat_key: str) -> None:
        href = str(item.get("href") or "")
        if href and href in processed_hrefs:
            return
        if href:
            processed_hrefs.add(href)
        # Итог отбора — на объекте из flat/after_price (тот же ref), чтобы потом сохранить в БД.
        item["category"] = KEY_TO_RU[cat_key]
        item["_primary_category_key"] = cat_key
        item["_regex_status"] = f"{cat_key}:{item.get(f'_{cat_key}_status')}"
        item["_regex_confidence"] = item.get(f"_{cat_key}_confidence")
        final.append(dict(item))

    val_prof = _profile_by_category(profiles, "valuation")
    val_cand = [t for t in after_price if t.get("_valuation_status") in ("yes", "maybe")]
    for item in _run_llm_branch(val_cand, val_prof, batch_size, fallback_regex_yes=True, branch_key="valuation"):
        add_final(item, "valuation")

    m_prof = _profile_by_category(profiles, "market_research")
    m_cand = [
        t
        for t in after_price
        if t.get("_market_research_status") in ("yes", "maybe")
        and str(t.get("href") or "") not in processed_hrefs
    ]
    for item in _run_llm_branch(m_cand, m_prof, batch_size, fallback_regex_yes=True, branch_key="market_research"):
        add_final(item, "market_research")

    b_prof = _profile_by_category(profiles, "business_finance")
    b_cand = [
        t
        for t in after_price
        if t.get("_business_finance_status") in ("yes", "maybe")
        and str(t.get("href") or "") not in processed_hrefs
    ]
    for item in _run_llm_branch(b_cand, b_prof, batch_size, fallback_regex_yes=True, branch_key="business_finance"):
        add_final(item, "business_finance")

    filtered_by_platform: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for t in final:
        code = str(t.get("_platform_code") or "")
        filtered_by_platform[code].append(t)

    # Порядок совпадает с обходом raw в parse_executor — для сопоставления с исходными тендерами.
    return dict(filtered_by_platform), flat


def classify_text_one_category(text: str, rules: list[dict[str, Any]], category: str) -> dict[str, Any]:
    """Для API /regex-filters/test: одна категория."""
    tender = {"name": text, "company": "", "category": category}
    subset = [r for r in rules if str(r.get("category") or "valuation") == category]
    grouped = group_rules_by_category_and_kind(subset)[category]
    status, conf = classify_category_for_tender(tender, grouped)
    matched: list[dict[str, Any]] = []
    for r in subset:
        if not r.get("enabled", True):
            continue
        if _rule_matches(r, tender):
            matched.append(
                {
                    "id": r.get("id"),
                    "name": r.get("name"),
                    "rule_kind": r.get("rule_kind"),
                    "category": r.get("category"),
                    "pattern": r.get("pattern"),
                    "target_field": r.get("target_field"),
                }
            )
    return {"status": status, "confidence": conf, "matched_rules": matched}


def classify_text_all_categories(text: str, rules: list[dict[str, Any]]) -> dict[str, Any]:
    tender = {"name": text, "company": "", "category": ""}
    grouped_all = group_rules_by_category_and_kind(rules)
    out: dict[str, Any] = {"text": text, "categories": {}}
    for cat in CATEGORY_KEYS:
        st, conf = classify_category_for_tender(tender, grouped_all[cat])
        matched = []
        for r in rules:
            if str(r.get("category") or "valuation") != cat:
                continue
            if not r.get("enabled", True):
                continue
            if _rule_matches(r, tender):
                matched.append(
                    {
                        "id": r.get("id"),
                        "name": r.get("name"),
                        "rule_kind": r.get("rule_kind"),
                        "pattern": r.get("pattern"),
                        "target_field": r.get("target_field"),
                    }
                )
        out["categories"][cat] = {"status": st, "confidence": conf, "matched_rules": matched}
    return out

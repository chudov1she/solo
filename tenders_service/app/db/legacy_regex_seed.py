"""
Паттерны из TendersParser: keyword_filter.py (оценка) и category_filter.py (маркетинг, финмодели).
Используются для начального заполнения БД (seed).
"""

from __future__ import annotations

# (rule_kind, pattern, short_name_suffix) — name в БД: "{category} {kind} #{n}"

VALUATION_POSITIVE: list[str] = [
    r"оценк[аеуи]\b",
    r"оценочн",
    r"рыночн\w*\s+стоимост",
    r"стоимост\w*\s+\w+\s*(имущества|объект|участк|здани|помещени|сооружени|ленты|обор)",
    r"отчёт\s+об\s+оценк",
    r"отчет\s+об\s+оценк",
    r"независим\w+\s+оценк",
    r"оценка\s+(рыночной|стоимости|имущества|недвижимости|земельного|объекта|движимого)",
    r"оценить\s+стоимость",
    r"определени[еяю]\s+стоимости",
    r"кадастров\w+\s+(стоимост|оценк)",
    r"оценка\s+арендн",
]

VALUATION_NEGATIVE: list[str] = [
    r"оценка\s+(качества|персонала|поставщик|рисков|соответстви|эффективности|компетенц|знаний|уровня)",
    r"оценочн\w+\s+(лист|карт)",
    r"независимая\s+экспертиза\s+(материал|продукц|качеств)",
    r"технический\s+(надзор|аудит)",
    r"оценка\s+ущерба\s+от\s+пожар",
    r"оценка\s+уязвимост",
    r"оценка\s+квалификаци",
    r"независимая\s+оценка\s+квалификаци",
    r"центр\s+оценки\s+квалификаци",
    r"профессиональн\w+\s+экзамен",
    r"оценк\w*\s+условий\s+труда",
    r"специальн\w+\s+оценк\w*\s+условий",
    r"соут\b",
    r"оценки\s+квалификации\s+сотрудников",
    r"оценк\w*\s+бюджета",
    r"для\s+оценки\s+бюджета",
    r"расценка\s+з",
    r"оценк\w*\s+соответстви\w*\s+лифт",
    r"техническ\w+\s+освидетельствовани",
    r"оценк\w*\s+профессиональных\s+рисков",
    r"оценк\w*\s+технического\s+состояни",
    r"запрос\s+рыночной\s+стоимости\s+запчаст",
    r"обследование\s+технического\s+состояни",
    r"кадастровых\s+работ",
    r"технического\s+плана",
]

VALUATION_HIGH: list[str] = [
    r"услуг\w*\s+по\s+оценк",
    r"оценка\s+рыночной\s+стоимости",
    r"отчёт\s+об\s+оценк",
    r"отчет\s+об\s+оценк",
    r"оценка\s+объект[аов]\s+недвижимости",
    r"оценка\s+земельного\s+участка",
    r"оценка\s+(движимого|недвижимого)\s+имущества",
]

MARKET_HIGH: list[str] = [
    r"маркетингов\w*\s+исследован",
    r"исследован\w*\s+рынк",
    r"анализ\w*\s+рынк",
    r"конъюнктур\w*\s+рынк",
    r"информационно-аналитическ\w*\s+исследован",
    r"обзор\w*\s+рынк",
    r"маркетингов\w*\s+анализ",
]

MARKET_POSITIVE: list[str] = [
    r"маркетинг",
    r"рынок",
    r"исследован",
    r"обзор",
    r"анализ",
    r"мониторинг",
    r"спрос",
    r"конкурент",
    r"потребител",
    r"ценов\w*\s+мониторинг",
]

MARKET_NEGATIVE: list[str] = [
    r"лабораторн\w*\s+исследован",
    r"социологическ\w*\s+исследован",
    r"дегустац",
    r"отбор\w*\s+образц",
    r"пищев\w*\s+продукц",
    r"медицинск",
    r"клиническ",
    r"инженерн",
    r"геологическ",
    r"экологическ",
    r"научн",
]

BUSINESS_HIGH: list[str] = [
    r"бизнес-?план",
    r"финансов\w*\s+модел",
    r"финансово-?экономическ\w*\s+обоснован",
    r"экономическ\w*\s+обоснован",
    r"расчет\w*\s+тариф",
    r"тарифн\w*\s+модел",
    r"бюджет\w*\s+движени\w*\s+денежн\w*\s+средств",
    r"технико-экономическ\w*\s+обоснован",
    r"инвестиционн\w*\s+модел",
]

BUSINESS_POSITIVE: list[str] = [
    r"финанс",
    r"экономик",
    r"бюджет",
    r"инвестиц",
    r"расчет",
    r"обоснован",
    r"модел",
    r"планирован",
    r"тарифообразован",
    r"окупаемост",
]

BUSINESS_NEGATIVE: list[str] = [
    r"оценк\w*\s+рыночн\w*\s+стоимост",
    r"отчет\w*\s+об\s+оценк",
    r"отч[её]т\w*\s+об\s+оценк",
    r"аудит",
    r"бухгалтер",
    r"инженерн",
    r"конструктор",
    r"геолог",
    r"эколог",
    r"сметн",
    r"строительно-монтажн",
]


def _rows_for_category(
    category: str,
    kind: str,
    patterns: list[str],
    base_order: int,
) -> list[tuple[str, str, str, str, str, int]]:
    """name, target_field, pattern, category, rule_kind, sort_order"""
    out: list[tuple[str, str, str, str, str, int]] = []
    labels = {"negative": "негатив", "positive": "позитив", "high_confidence": "высокая_уверенность"}
    label = labels.get(kind, kind)
    for i, pat in enumerate(patterns):
        out.append(
            (
                f"{category} {label} #{i + 1}",
                "title",
                pat,
                category,
                kind,
                base_order + i,
            )
        )
    return out


def all_legacy_seed_rows() -> list[tuple[str, str, str, str, str, int]]:
    o = 0
    rows: list[tuple[str, str, str, str, str, int]] = []
    rows += _rows_for_category("valuation", "negative", VALUATION_NEGATIVE, o)
    o += len(VALUATION_NEGATIVE)
    rows += _rows_for_category("valuation", "high_confidence", VALUATION_HIGH, o)
    o += len(VALUATION_HIGH)
    rows += _rows_for_category("valuation", "positive", VALUATION_POSITIVE, o)
    o += len(VALUATION_POSITIVE)

    rows += _rows_for_category("market_research", "negative", MARKET_NEGATIVE, o)
    o += len(MARKET_NEGATIVE)
    rows += _rows_for_category("market_research", "high_confidence", MARKET_HIGH, o)
    o += len(MARKET_HIGH)
    rows += _rows_for_category("market_research", "positive", MARKET_POSITIVE, o)
    o += len(MARKET_POSITIVE)

    rows += _rows_for_category("business_finance", "negative", BUSINESS_NEGATIVE, o)
    o += len(BUSINESS_NEGATIVE)
    rows += _rows_for_category("business_finance", "high_confidence", BUSINESS_HIGH, o)
    o += len(BUSINESS_HIGH)
    rows += _rows_for_category("business_finance", "positive", BUSINESS_POSITIVE, o)
    return rows

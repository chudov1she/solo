"""Подписи категорий как в legacy ParserRunner (для поля category у тендера)."""

VALUATION_CATEGORY_RU = "Оценка стоимости"
MARKET_RESEARCH_CATEGORY_RU = "Исследование рынка"
BUSINESS_FINANCE_CATEGORY_RU = "Бизнес-планирование и финмодели"

CATEGORY_KEYS = ("valuation", "market_research", "business_finance")

KEY_TO_RU = {
    "valuation": VALUATION_CATEGORY_RU,
    "market_research": MARKET_RESEARCH_CATEGORY_RU,
    "business_finance": BUSINESS_FINANCE_CATEGORY_RU,
}

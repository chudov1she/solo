"""
Shim вместо legacy src/config.py: только то, что импортируют парсеры.
MIN_PRICE синхронизируется из tenders_service перед запуском (см. platform_fetchers).
"""

MIN_PRICE: int = 50_000


def set_min_price(value: int) -> None:
    global MIN_PRICE
    MIN_PRICE = int(value)

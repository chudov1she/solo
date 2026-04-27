"""Сбор сырых тендеров: mock или real (реестр + Playwright)."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from app.core.config import settings
from app.parsing.browser_manager import BrowserManager
from app.parsing.registry import collect_real

logger = logging.getLogger(__name__)


def _mock_items_for_platform(code: str, display_name: str) -> list[dict[str, Any]]:
    return [
        {
            "company": f"Заказчик ({display_name})",
            "name": f"[mock] Оценка рыночной стоимости имущества — {code}",
            "href": f"https://example.invalid/tenders/{code}/1",
            "sum": 250_000,
            "category": "Оценка стоимости",
            "uniknumber": f"{code.upper()}-MOCK-1",
        },
        {
            "company": "ООО Тест",
            "name": f"[mock] Канцтовары и расходные материалы — {code}",
            "href": f"https://example.invalid/tenders/{code}/2",
            "sum": 45_000,
            "category": "Оценка стоимости",
            "uniknumber": f"{code.upper()}-MOCK-2",
        },
    ]


def collect_mock(snapshot: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    out: dict[str, list[dict[str, Any]]] = {}
    for p in snapshot.get("platforms") or []:
        if not p.get("enabled"):
            continue
        code = str(p.get("code") or "")
        name = str(p.get("display_name") or code)
        out[code] = _mock_items_for_platform(code, name)
    return out


async def _collect_real_async(snapshot: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    headless = bool(snapshot.get("browser_headless", settings.browser_headless))
    timeout = int(snapshot.get("browser_timeout_ms", 30_000))
    bm = BrowserManager(headless=headless, timeout=timeout)
    await bm.start()
    try:
        return await collect_real(snapshot, bm)
    finally:
        await bm.close()


def collect_real_blocking(snapshot: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    return asyncio.run(_collect_real_async(snapshot))


def collect_raw_blocking(snapshot: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    mode = str(snapshot.get("parse_execution_mode") or "mock").lower()
    if mode == "real":
        logger.info("Raw collection: real mode")
        return collect_real_blocking(snapshot)
    logger.info("Raw collection: mock mode")
    return collect_mock(snapshot)

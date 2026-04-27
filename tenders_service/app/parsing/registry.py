"""
Реестр fetcher'ов: `platform_fetchers` + опциональные overrides через `register_fetcher`.
"""

from __future__ import annotations

import json
import logging
from typing import Any, Awaitable, Callable

from app.parsing.browser_manager import BrowserManager
from app.parsing.platform_fetchers import PLATFORM_FETCHERS, get_fetcher as get_builtin_fetcher

logger = logging.getLogger(__name__)

Fetcher = Callable[[BrowserManager, int, dict[str, Any]], Awaitable[list[dict[str, Any]]]]

_OVERRIDES: dict[str, Fetcher] = {}


def register_fetcher(code: str, fn: Fetcher) -> None:
    _OVERRIDES[code.lower()] = fn


def get_fetcher(code: str) -> Fetcher | None:
    c = code.lower()
    if c in _OVERRIDES:
        return _OVERRIDES[c]
    return get_builtin_fetcher(c)


async def collect_real(
    snapshot: dict[str, Any],
    browser: BrowserManager,
) -> dict[str, list[dict[str, Any]]]:
    out: dict[str, list[dict[str, Any]]] = {}
    min_global = int(snapshot.get("min_tender_amount") or 50_000)
    for p in snapshot.get("platforms") or []:
        if not p.get("enabled"):
            continue
        code = str(p.get("code") or "")
        days = int(p.get("days_back") or 7)
        cfg: dict[str, Any] = {"min_tender_amount": min_global}
        if p.get("config_json"):
            try:
                extra = json.loads(p["config_json"])
                if isinstance(extra, dict):
                    cfg.update(extra)
            except Exception:
                pass
        fetcher = get_fetcher(code)
        if not fetcher:
            logger.info("No fetcher for platform %s, skip", code)
            out.setdefault(code, [])
            continue
        try:
            items = await fetcher(browser, days, cfg)
            out[code] = list(items or [])
        except Exception:
            logger.exception("Fetcher failed for %s", code)
            out[code] = []
    return out

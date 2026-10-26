"""
Парсеры площадок (перенесённые из TendersParser): пакет `app.parsing.tenders_parser`.
MIN_PRICE в shim `tenders_parser.config` выставляется из snapshot перед запуском.
"""

from __future__ import annotations

from typing import Any, Awaitable, Callable

from app.parsing.browser_manager import BrowserManager
from app.parsing.tenders_parser import config as tcfg
from app.parsing.tenders_parser.parsers import (
    AisGzParser,
    AsvParser,
    B2BCenterParser,
    EtpComitaParser,
    FabrikantParser,
    GPBParser,
    InterRaoParser,
    LsrParser,
    NovatekParser,
    PikParser,
    RoseltorgParser,
    RtsTenderParser,
    RusalParser,
    RussNeftParser,
    RzdParser,
    SberbankAstParser,
    SiburParser,
    TekTorgParser,
    TenderProParser,
    UralkhimParser,
    VebRfParser,
    ZakupkiGovParser,
)

Fetcher = Callable[[BrowserManager, int, dict[str, Any]], Awaitable[list[dict[str, Any]]]]


def _apply_min_to_shim(cfg: dict[str, Any]) -> None:
    tcfg.set_min_price(int(cfg.get("min_tender_amount", 50_000)))


async def _parse_to_dicts(parser) -> list[dict[str, Any]]:
    raw = await parser.parse()
    if not raw:
        return []
    out: list[dict[str, Any]] = []
    for row in raw:
        if isinstance(row, dict):
            out.append(row)
        elif hasattr(row, "__dict__"):
            d = {k: v for k, v in vars(row).items() if not k.startswith("_")}
            out.append(d)
        else:
            out.append({"name": str(row), "href": ""})
    return out


async def fetch_demo(_bm: BrowserManager, days_back: int, _cfg: dict[str, Any]) -> list[dict[str, Any]]:
    _ = days_back
    return [
        {
            "company": "Демо Заказчик",
            "name": "Оценка рыночной стоимости объекта недвижимости для целей залога",
            "href": "https://example.com/tender/demo-1",
            "sum": 1_500_000,
            "category": "Оценка стоимости",
            "uniknumber": "DEMO-1",
        },
        {
            "company": "Демо Заказчик",
            "name": "Закупка канцелярских товаров для офиса",
            "href": "https://example.com/tender/demo-2",
            "sum": 80_000,
            "category": "Оценка стоимости",
            "uniknumber": "DEMO-2",
        },
    ]


def _std_parser(cls):
    async def inner(bm: BrowserManager, days: int, cfg: dict[str, Any]) -> list[dict[str, Any]]:
        _apply_min_to_shim(cfg)
        return await _parse_to_dicts(cls(bm, days_back=days))

    return inner


async def fetch_roseltorg(bm: BrowserManager, days: int, cfg: dict[str, Any]) -> list[dict[str, Any]]:
    _apply_min_to_shim(cfg)
    return await _parse_to_dicts(RoseltorgParser(bm, days_back=days, min_price=tcfg.MIN_PRICE))


async def fetch_fabrikant(bm: BrowserManager, days: int, cfg: dict[str, Any]) -> list[dict[str, Any]]:
    _apply_min_to_shim(cfg)
    return await _parse_to_dicts(FabrikantParser(bm, days_back=days))


async def fetch_etp_comita(bm: BrowserManager, days: int, cfg: dict[str, Any]) -> list[dict[str, Any]]:
    _apply_min_to_shim(cfg)
    return await _parse_to_dicts(EtpComitaParser(bm, days_back=days))


async def fetch_rts_tender(bm: BrowserManager, days: int, cfg: dict[str, Any]) -> list[dict[str, Any]]:
    _apply_min_to_shim(cfg)
    return await _parse_to_dicts(RtsTenderParser(bm, days_back=days))


async def fetch_russneft(bm: BrowserManager, days: int, cfg: dict[str, Any]) -> list[dict[str, Any]]:
    _apply_min_to_shim(cfg)
    return await _parse_to_dicts(RussNeftParser(bm, days_back=days))


async def fetch_zakupki_gov(bm: BrowserManager, days: int, cfg: dict[str, Any]) -> list[dict[str, Any]]:
    _apply_min_to_shim(cfg)
    return await _parse_to_dicts(ZakupkiGovParser(bm, days_back=days))


def _cfg_nonempty_str(cfg: dict[str, Any], key: str) -> str | None:
    """Пустая строка в cfg трактуем как «не задано» — парсер подставит env."""
    raw = cfg.get(key)
    if raw is None:
        return None
    s = str(raw).strip()
    return s if s else None


async def fetch_b2bcenter(bm: BrowserManager, days: int, cfg: dict[str, Any]) -> list[dict[str, Any]]:
    _apply_min_to_shim(cfg)
    login = _cfg_nonempty_str(cfg, "b2bcenter_login")
    password = _cfg_nonempty_str(cfg, "b2bcenter_password")
    return await _parse_to_dicts(
        B2BCenterParser(bm, days_back=days, login=login, password=password)
    )


PLATFORM_FETCHERS: dict[str, Fetcher] = {
    "demo": fetch_demo,
    "gpb": _std_parser(GPBParser),
    "tektorg": _std_parser(TekTorgParser),
    "roseltorg": fetch_roseltorg,
    "novatek": _std_parser(NovatekParser),
    "rusal": _std_parser(RusalParser),
    "pik": _std_parser(PikParser),
    "lsr": _std_parser(LsrParser),
    "tender_pro": _std_parser(TenderProParser),
    "uralkhim": _std_parser(UralkhimParser),
    "b2bcenter": fetch_b2bcenter,
    "veb_rf": _std_parser(VebRfParser),
    "ais_gz": _std_parser(AisGzParser),
    "asv": _std_parser(AsvParser),
    "inter_rao": _std_parser(InterRaoParser),
    "sibur": _std_parser(SiburParser),
    "rzd": _std_parser(RzdParser),
    "sberbank_ast": _std_parser(SberbankAstParser),
    "fabrikant": fetch_fabrikant,
    "etp_comita": fetch_etp_comita,
    "rts_tender": fetch_rts_tender,
    "russneft": fetch_russneft,
    "zakupki_gov": fetch_zakupki_gov,
}


def get_fetcher(code: str) -> Fetcher | None:
    return PLATFORM_FETCHERS.get(code.strip().lower())

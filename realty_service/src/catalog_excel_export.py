"""Excel-выгрузка каталога в формате отчётов из email (realty / torgi)."""

from __future__ import annotations

import datetime
import io
from typing import Any, Literal

from openpyxl import Workbook
from sqlalchemy.orm import Session

import database as db
from excel_generator import write_realty_sheet
from torgi_excel_generator import write_torgi_sheet
from xlsx_fix import fix_xlsx_package


def _sources_of(prop: db.Property) -> set[str]:
    return {s.strip() for s in (prop.sources or "").split(",") if s.strip()}


def _property_to_listing(prop: db.Property) -> dict[str, Any]:
    area = float(prop.area or 0)
    price = float(prop.current_price or 0)
    ppm = (price / area) if area else 0.0
    return {
        "city": prop.city or "",
        "address": prop.address or "",
        "category_name": prop.category_name or "",
        "area": prop.area,
        "price_per_sqm": ppm,
        "price": price,
        "description": prop.description or "",
        "url": prop.current_url or "",
    }


def _property_to_lot(prop: db.Property, legacy: db.TorgiLot | None) -> dict[str, Any]:
    area = prop.area if prop.area is not None else (legacy.area if legacy else None)
    start_price = (
        prop.current_price
        if prop.current_price is not None
        else (legacy.start_price if legacy else None)
    )
    price_per_sqm = legacy.price_per_sqm if legacy else None
    if price_per_sqm is None and area and start_price:
        try:
            t_type = (prop.transaction_type or (legacy.transaction_type if legacy else None) or "sale")
            if t_type == "rent":
                # в email-отчёте для аренды price_per_sqm — за м²/мес; без legacy не угадываем
                price_per_sqm = None
            else:
                price_per_sqm = float(start_price) / float(area)
        except (TypeError, ValueError, ZeroDivisionError):
            price_per_sqm = None

    return {
        "address": (legacy.address if legacy and legacy.address else None) or prop.address or "",
        "city": (legacy.city if legacy and legacy.city else None) or prop.city or "",
        "area": area,
        "description": (legacy.description if legacy and legacy.description else None)
        or prop.description
        or "",
        "bidding_end_time": legacy.bidding_end_time if legacy else None,
        "url": (legacy.url if legacy and legacy.url else None) or prop.current_url or "",
        "deposit": legacy.deposit if legacy else None,
        "transaction_type": prop.transaction_type
        or (legacy.transaction_type if legacy else None)
        or "sale",
        "start_price": start_price or 0.0,
        "price_per_sqm": price_per_sqm,
        "lot_code": prop.lot_code or (legacy.lot_code if legacy else "") or "",
    }


def _legacy_by_lot_code(session: Session, props: list[db.Property]) -> dict[str, db.TorgiLot]:
    codes = [p.lot_code for p in props if p.lot_code]
    if not codes:
        return {}
    rows = session.query(db.TorgiLot).filter(db.TorgiLot.lot_code.in_(codes)).all()
    return {r.lot_code: r for r in rows if r.lot_code}


def build_catalog_export_workbook(
    session: Session,
    props: list[db.Property],
    source: Literal["ads", "torgi", "all"] = "all",
) -> tuple[Workbook | None, str]:
    """
    Собирает XLS как в письмах:
    - ads → realty_report_*
    - torgi → torgi_report_*
    - all → два листа: Объявления + Торги
    """
    ts = datetime.datetime.now().strftime("%Y-%m-%d_%H%M%S")

    ads_props = [p for p in props if "ads" in _sources_of(p)]
    torgi_props = [p for p in props if "torgi" in _sources_of(p)]

    if source == "ads":
        ads_props, torgi_props = ads_props, []
    elif source == "torgi":
        ads_props, torgi_props = [], torgi_props

    listings = [_property_to_listing(p) for p in ads_props]
    legacy_map = _legacy_by_lot_code(session, torgi_props)
    lots = [
        _property_to_lot(p, legacy_map.get(p.lot_code or ""))
        for p in torgi_props
    ]

    if not listings and not lots:
        return None, f"catalog_report_{ts}.xlsx"

    wb = Workbook()
    # Убираем дефолтный лист после заполнения первого.
    default = wb.active

    if source == "ads":
        default.title = "Sheet1"
        write_realty_sheet(default, listings)
        return wb, f"realty_report_{ts}.xlsx"

    if source == "torgi":
        default.title = "Sheet1"
        write_torgi_sheet(default, lots)
        return wb, f"torgi_report_{ts}.xlsx"

    # all
    if listings and lots:
        default.title = "Объявления"
        write_realty_sheet(default, listings)
        ws_torgi = wb.create_sheet("Торги")
        write_torgi_sheet(ws_torgi, lots)
        return wb, f"catalog_report_{ts}.xlsx"

    if listings:
        default.title = "Sheet1"
        write_realty_sheet(default, listings)
        return wb, f"realty_report_{ts}.xlsx"

    default.title = "Sheet1"
    write_torgi_sheet(default, lots)
    return wb, f"torgi_report_{ts}.xlsx"


def workbook_to_bytes(wb: Workbook) -> bytes:
    buf = io.BytesIO()
    wb.save(buf)
    return fix_xlsx_package(buf.getvalue())

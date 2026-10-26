"""Каталог объектов для веб-карты: Property + история цен.

Семантика дат (MSK):
- объект попадает в выборку, если есть хотя бы одна PriceObservation
  с observed_at в запрошенном периоде;
- «сегодня» = календарный день Europe/Moscow.
"""

from __future__ import annotations

import datetime
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

import database as db
from map_generator import _get_coordinates_list

MSK = ZoneInfo("Europe/Moscow")

# Фоллбек, если Nominatim недоступен / таймаут — объект всё равно попадает на карту.
_CITY_CENTER_COORDS: dict[str, tuple[float, float]] = {
    "Санкт-Петербург": (59.9386, 30.3141),
    "Ленинградская область": (59.9386, 30.3141),
    "Москва": (55.7558, 37.6176),
    "Московская область": (55.7558, 37.6176),
}


def _now_iso() -> str:
    return datetime.datetime.now(tz=MSK).isoformat()


def _normalize_area(area: float | None) -> float:
    if area is None:
        return 0.0
    return round(float(area), 2)


def _merge_sources(existing: str | None, source: str) -> str:
    parts = {p.strip() for p in (existing or "").split(",") if p.strip()}
    parts.add(source)
    return ",".join(sorted(parts))


def _resolve_lat_lng(
    address: str,
    coords: dict | None,
    city: str,
    *,
    geocode: bool = True,
) -> tuple[float | None, float | None]:
    if coords and "lat" in coords and "lng" in coords:
        try:
            return float(coords["lat"]), float(coords["lng"])
        except (TypeError, ValueError):
            pass
    if geocode and address:
        try:
            resolved = _get_coordinates_list(address, None)
            if resolved:
                return float(resolved[0]), float(resolved[1])
        except Exception as exc:
            print(f"catalog geocode failed address={address!r}: {exc}")
    center = _CITY_CENTER_COORDS.get((city or "").strip())
    if center:
        return center[0], center[1]
    return None, None


def upsert_property_observation(
    session: Session,
    *,
    address: str,
    area: float | None,
    price: float | None,
    url: str,
    source: str,
    city: str = "",
    description: str = "",
    category_id: int | None = None,
    category_name: str | None = None,
    category_color: str | None = None,
    transaction_type: str | None = None,
    lot_code: str | None = None,
    coords: dict | None = None,
    title: str | None = None,
    image_url: str | None = None,
    geocode: bool = True,
) -> tuple[db.Property, bool]:
    """Создать/обновить Property и при необходимости записать observation.

    Returns:
        (property, is_first_observation) — is_first_observation=True если объект новый
        или это первая запись цены для него в этом смысле «нового» для дайджеста.
    """
    address = (address or "").strip()
    area_n = _normalize_area(area)
    now = _now_iso()
    price_val = float(price) if price is not None else None

    prop = (
        session.query(db.Property)
        .filter_by(address=address, area=area_n)
        .first()
    )
    created_property = False
    if prop is None:
        created_property = True
        lat, lng = _resolve_lat_lng(address, coords, city, geocode=geocode)
        prop = db.Property(
            address=address,
            area=area_n,
            city=city or "",
            lat=lat,
            lng=lng,
            current_price=price_val,
            current_url=url or "",
            current_title=title,
            # torgi file-store не отдаём в UI (TLS / proxy quota).
            current_image_url=None if source == "torgi" else image_url,
            description=description or "",
            sources=source,
            category_id=category_id,
            category_name=category_name,
            category_color=category_color,
            transaction_type=transaction_type,
            lot_code=lot_code,
            first_seen_at=now,
            last_seen_at=now,
        )
        session.add(prop)
        session.flush()
    else:
        prop.last_seen_at = now
        prop.sources = _merge_sources(prop.sources, source)
        if url:
            prop.current_url = url
        if title:
            prop.current_title = title
        if source == "torgi":
            prop.current_image_url = None
        elif image_url:
            prop.current_image_url = image_url
        if description:
            prop.description = description
        if city:
            prop.city = city
        if category_id is not None:
            prop.category_id = category_id
        if category_name:
            prop.category_name = category_name
        if category_color:
            prop.category_color = category_color
        if transaction_type:
            prop.transaction_type = transaction_type
        if lot_code:
            prop.lot_code = lot_code
        if price_val is not None:
            prop.current_price = price_val
        # Явные coords (например point с torgi) всегда перекрывают фоллбек-центр города.
        if coords and "lat" in coords and "lng" in coords:
            try:
                prop.lat = float(coords["lat"])
                prop.lng = float(coords["lng"])
            except (TypeError, ValueError):
                pass
        elif prop.lat is None or prop.lng is None:
            lat, lng = _resolve_lat_lng(address, None, city, geocode=geocode)
            if lat is not None and lng is not None:
                prop.lat, prop.lng = lat, lng

    should_record = False
    if price_val is not None:
        last_obs = (
            session.query(db.PriceObservation)
            .filter_by(property_id=prop.id)
            .order_by(db.PriceObservation.observed_at.desc(), db.PriceObservation.id.desc())
            .first()
        )
        if last_obs is None or last_obs.price != price_val or (url and last_obs.url != url):
            # Новая цена или новый URL при той же цене — фиксируем точку истории
            # (перезаведённое объявление).
            if last_obs is None or last_obs.price != price_val:
                should_record = True
            elif url and last_obs.url != url:
                # Тот же price, новый url — всё равно observation для last_seen фильтра,
                # но без дубля цены: пишем только если url сменился и мы хотим трек.
                # По ТЗ важна история изменения цены; url-only не дублируем цену.
                should_record = False
                prop.current_url = url
            if should_record:
                session.add(
                    db.PriceObservation(
                        property_id=prop.id,
                        price=price_val,
                        url=url or prop.current_url or "",
                        source=source,
                        observed_at=now,
                        title=title,
                        image_url=None if source == "torgi" else image_url,
                    )
                )
        else:
            # тот же price+url — только touch last_seen
            pass
    elif created_property:
        # Без цены всё равно отметим первое появление
        session.add(
            db.PriceObservation(
                property_id=prop.id,
                price=None,
                url=url or "",
                source=source,
                observed_at=now,
                title=title,
                image_url=None if source == "torgi" else image_url,
            )
        )
        should_record = True

    session.flush()
    is_new_for_digest = created_property or (
        should_record
        and session.query(db.PriceObservation).filter_by(property_id=prop.id).count() == 1
    )
    return prop, is_new_for_digest or created_property


def migrate_legacy_into_catalog(session: Session) -> None:
    """Одноразовая миграция listings / torgi_lots → properties + observations."""
    for listing in session.query(db.Listing).all():
        existing = (
            session.query(db.Property)
            .filter_by(address=listing.address, area=_normalize_area(listing.area))
            .first()
        )
        if existing:
            continue
        upsert_property_observation(
            session,
            address=listing.address,
            area=listing.area,
            price=listing.price,
            url=listing.url,
            source="ads",
            city=listing.city or "",
            description=listing.description or "",
            category_id=listing.category_id,
            category_name=listing.category_name,
            category_color=listing.category_color,
            geocode=False,
        )
        # сохранить first_seen из legacy
        prop = (
            session.query(db.Property)
            .filter_by(address=listing.address, area=_normalize_area(listing.area))
            .first()
        )
        if prop and listing.first_seen_date:
            prop.first_seen_at = listing.first_seen_date
            for obs in session.query(db.PriceObservation).filter_by(property_id=prop.id):
                obs.observed_at = listing.first_seen_date

    for lot in session.query(db.TorgiLot).all():
        area = lot.area if lot.area is not None else 0.0
        existing = None
        if lot.lot_code:
            existing = (
                session.query(db.Property)
                .filter_by(lot_code=lot.lot_code)
                .first()
            )
        if existing is None:
            existing = (
                session.query(db.Property)
                .filter_by(address=lot.address, area=_normalize_area(area))
                .first()
            )
        if existing:
            existing.sources = _merge_sources(existing.sources, "torgi")
            if lot.lot_code:
                existing.lot_code = lot.lot_code
            continue
        upsert_property_observation(
            session,
            address=lot.address,
            area=area,
            price=lot.start_price,
            url=lot.url or "",
            source="torgi",
            city=lot.city or "",
            description=lot.description or "",
            transaction_type=lot.transaction_type,
            lot_code=lot.lot_code,
            geocode=False,
        )
        prop = (
            session.query(db.Property)
            .filter_by(address=lot.address, area=_normalize_area(area))
            .first()
        )
        if prop and lot.first_seen_date:
            prop.first_seen_at = lot.first_seen_date
            for obs in session.query(db.PriceObservation).filter_by(property_id=prop.id):
                obs.observed_at = lot.first_seen_date

    session.commit()


def parse_msk_day_bounds(
    date_from: str | None,
    date_to: str | None,
    *,
    today: bool = False,
) -> tuple[datetime.datetime | None, datetime.datetime | None]:
    """Вернуть inclusive start / exclusive end в aware UTC-comparable MSK datetimes."""
    if today:
        start = datetime.datetime.now(tz=MSK).replace(
            hour=0, minute=0, second=0, microsecond=0
        )
        end = start + datetime.timedelta(days=1)
        return start, end

    start = end = None
    if date_from:
        d = datetime.date.fromisoformat(date_from)
        start = datetime.datetime(d.year, d.month, d.day, tzinfo=MSK)
    if date_to:
        d = datetime.date.fromisoformat(date_to)
        end = datetime.datetime(d.year, d.month, d.day, tzinfo=MSK) + datetime.timedelta(
            days=1
        )
    return start, end


def observation_in_range(
    observed_at: str,
    start: datetime.datetime | None,
    end: datetime.datetime | None,
) -> bool:
    if start is None and end is None:
        return True
    try:
        raw = observed_at
        if raw.endswith("Z"):
            raw = raw[:-1] + "+00:00"
        dt = datetime.datetime.fromisoformat(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=MSK)
        else:
            dt = dt.astimezone(MSK)
    except ValueError:
        return False
    if start is not None and dt < start:
        return False
    if end is not None and dt >= end:
        return False
    return True


def _public_image_url(url: str | None) -> str | None:
    """Не отдаём file-store torgi в UI (браузерный TLS / лимит proxy)."""
    if not url:
        return None
    if "torgi.gov.ru" in url:
        return None
    return url


def property_to_dict(prop: db.Property) -> dict[str, Any]:
    return {
        "id": prop.id,
        "address": prop.address,
        "area": prop.area,
        "city": prop.city,
        "lat": prop.lat,
        "lng": prop.lng,
        "current_price": prop.current_price,
        "current_url": prop.current_url,
        "current_title": getattr(prop, "current_title", None),
        "current_image_url": _public_image_url(getattr(prop, "current_image_url", None)),
        "description": prop.description,
        "sources": [s for s in (prop.sources or "").split(",") if s],
        "category_id": prop.category_id,
        "category_name": prop.category_name,
        "category_color": prop.category_color,
        "transaction_type": prop.transaction_type,
        "lot_code": prop.lot_code,
        "first_seen_at": prop.first_seen_at,
        "last_seen_at": prop.last_seen_at,
    }

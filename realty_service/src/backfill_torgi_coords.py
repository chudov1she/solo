"""Одноразовый backfill координат для уже сохранённых torgi-объектов.

Берёт point из detail API torgi.gov.ru (через proxy.market).
Запуск:
  PYTHONPATH=/app python backfill_torgi_coords.py
"""

from __future__ import annotations

import database as db
from torgi_scraper import _extract_point_coords, _torgi_get
from settings import get_settings
import time


# Известные «центры города», которыми мы затыкали дыры раньше.
_CITY_FALLBACKS = {
    (59.9386, 30.3141),
    (55.7558, 37.6176),
}


def _is_fallback(lat: float | None, lng: float | None) -> bool:
    if lat is None or lng is None:
        return True
    for flat, flng in _CITY_FALLBACKS:
        if abs(lat - flat) < 1e-6 and abs(lng - flng) < 1e-6:
            return True
    return False


def main() -> None:
    settings = get_settings()
    # Не вызываем init_db(): migrate_legacy может снова пойти в Nominatim.
    session = next(db.get_db())
    props = (
        session.query(db.Property)
        .filter(db.Property.sources.like("%torgi%"))
        .all()
    )
    print(f"torgi properties: {len(props)}", flush=True)
    updated = 0
    skipped = 0
    failed = 0

    for idx, prop in enumerate(props, start=1):
        if not _is_fallback(prop.lat, prop.lng):
            skipped += 1
            continue
        lot_code = (prop.lot_code or "").strip()
        if not lot_code:
            failed += 1
            continue
        try:
            detail = _torgi_get(
                url=f"{settings.torgi_api_base_url}/{lot_code}",
                params={},
                timeout=settings.torgi_request_timeout_seconds,
                headers={"Accept": "application/json"},
            )
            coords = _extract_point_coords(detail)
            if not coords:
                failed += 1
                print(f"no point lot={lot_code}", flush=True)
                continue
            prop.lat = coords["lat"]
            prop.lng = coords["lng"]
            # Адрес не трогаем: у разных помещений одного здания estateAddress
            # одинаковый → UNIQUE(address, area) может конфликтовать.
            session.commit()
            updated += 1
        except Exception as exc:
            session.rollback()
            failed += 1
            print(f"fail lot={lot_code}: {exc}", flush=True)
        if idx % 10 == 0:
            print(
                f"progress {idx}/{len(props)} updated={updated} "
                f"skipped={skipped} failed={failed}",
                flush=True,
            )
        time.sleep(0.4)

    print(
        f"done updated={updated} skipped={skipped} failed={failed}",
        flush=True,
    )
    session.close()


if __name__ == "__main__":
    main()

"""Каталог объектов для веб-карты.

Фильтр дат: объект виден, если last_seen_at в периоде (MSK)
или есть PriceObservation.observed_at в периоде.
«today=1» = календарный день Europe/Moscow.
"""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

import database as db
from api.deps import require_api_token
from catalog_excel_export import build_catalog_export_workbook, workbook_to_bytes
from catalog_store import (
    _public_image_url,
    observation_in_range,
    parse_msk_day_bounds,
    property_to_dict,
)

router = APIRouter(
    prefix="/objects",
    tags=["objects"],
    dependencies=[Depends(require_api_token)],
)


class PriceHistoryItem(BaseModel):
    id: int
    price: float | None
    url: str
    source: str
    observed_at: str
    title: str | None = None
    image_url: str | None = None


class PropertyOut(BaseModel):
    id: int
    address: str
    area: float
    city: str
    lat: float | None
    lng: float | None
    current_price: float | None
    current_url: str
    current_title: str | None = None
    current_image_url: str | None = None
    description: str | None = None
    sources: list[str] = Field(default_factory=list)
    category_id: int | None = None
    category_name: str | None = None
    category_color: str | None = None
    transaction_type: str | None = None
    lot_code: str | None = None
    first_seen_at: str
    last_seen_at: str


class PropertyDetailOut(PropertyOut):
    price_history: list[PriceHistoryItem] = Field(default_factory=list)


class ObjectsListResponse(BaseModel):
    total: int
    items: list[PropertyOut]


def _session() -> Session:
    db.init_db()
    return next(db.get_db())


def _iso_in_range(iso: str | None, start, end) -> bool:
    if not iso:
        return False
    return observation_in_range(iso, start, end)


def _query_filtered_properties(
    session: Session,
    *,
    source: str | None,
    today: bool,
    date_from: str | None,
    date_to: str | None,
    only_with_coords: bool,
    search: str | None = None,
) -> list[db.Property]:
    start, end = parse_msk_day_bounds(date_from, date_to, today=today)
    q = session.query(db.Property)
    props = q.order_by(db.Property.last_seen_at.desc()).all()
    needle = (search or "").strip().lower()

    result: list[db.Property] = []
    for prop in props:
        sources = {s.strip() for s in (prop.sources or "").split(",") if s.strip()}
        if source and source != "all" and source not in sources:
            continue
        if only_with_coords and (prop.lat is None or prop.lng is None):
            continue
        if needle:
            hay = " ".join(
                [
                    str(prop.address or ""),
                    str(getattr(prop, "current_title", None) or ""),
                    str(prop.city or ""),
                    str(prop.description or ""),
                    str(prop.lot_code or ""),
                    str(prop.category_name or ""),
                    str(prop.current_url or ""),
                ]
            ).lower()
            if needle not in hay:
                continue

        if start is not None or end is not None:
            in_last_seen = _iso_in_range(prop.last_seen_at, start, end)
            in_first_seen = _iso_in_range(prop.first_seen_at, start, end)
            obs_hit = False
            if not in_last_seen and not in_first_seen:
                for obs in (
                    session.query(db.PriceObservation)
                    .filter_by(property_id=prop.id)
                    .all()
                ):
                    if observation_in_range(obs.observed_at, start, end):
                        obs_hit = True
                        break
            if not (in_last_seen or in_first_seen or obs_hit):
                continue

        result.append(prop)
    return result


@router.get("", response_model=ObjectsListResponse, summary="Список объектов для карты")
def list_objects(
    source: Literal["ads", "torgi", "all"] | None = Query(
        "all", description="Фильтр источника"
    ),
    today: bool = Query(False, description="Только за сегодня (MSK)"),
    date_from: str | None = Query(None, description="YYYY-MM-DD (MSK inclusive)"),
    date_to: str | None = Query(None, description="YYYY-MM-DD (MSK inclusive)"),
    with_coords: bool = Query(True, description="Только с координатами для карты"),
    search: str | None = Query(None, description="Поиск по адресу/названию/городу/описанию"),
    limit: int | None = Query(
        None, ge=1, le=5000, description="Размер страницы; без limit — все"
    ),
    offset: int = Query(0, ge=0, description="Смещение для ленивой подгрузки"),
) -> ObjectsListResponse:
    session = _session()
    try:
        props = _query_filtered_properties(
            session,
            source=source,
            today=today,
            date_from=date_from,
            date_to=date_to,
            only_with_coords=with_coords,
            search=search,
        )
        total = len(props)
        page = props[offset : offset + limit] if limit is not None else props[offset:]
        items = [PropertyOut.model_validate(property_to_dict(p)) for p in page]
        return ObjectsListResponse(total=total, items=items)
    finally:
        session.close()


@router.get(
    "/export.xlsx",
    summary="Выгрузка Excel по текущим фильтрам",
    response_class=Response,
)
def export_objects_xlsx(
    source: Literal["ads", "torgi", "all"] | None = Query("all"),
    today: bool = Query(False),
    date_from: str | None = Query(None),
    date_to: str | None = Query(None),
    search: str | None = Query(None),
) -> Response:
    """Выгрузка в формате email-отчётов (realty_report / torgi_report)."""
    session = _session()
    try:
        src = source or "all"
        props = _query_filtered_properties(
            session,
            source=src,
            today=today,
            date_from=date_from,
            date_to=date_to,
            only_with_coords=False,
            search=search,
        )
        wb, filename = build_catalog_export_workbook(session, props, source=src)
        if wb is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Нет объектов для выгрузки по выбранным фильтрам",
            )
        return Response(
            content=workbook_to_bytes(wb),
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )
    finally:
        session.close()


@router.get(
    "/{object_id}",
    response_model=PropertyDetailOut,
    summary="Карточка объекта с историей цен",
)
def get_object(object_id: int) -> PropertyDetailOut:
    session = _session()
    try:
        prop = session.query(db.Property).filter_by(id=object_id).first()
        if not prop:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")
        history = (
            session.query(db.PriceObservation)
            .filter_by(property_id=prop.id)
            .order_by(db.PriceObservation.observed_at.asc(), db.PriceObservation.id.asc())
            .all()
        )
        data = property_to_dict(prop)
        data["price_history"] = [
            {
                "id": h.id,
                "price": h.price,
                "url": h.url,
                "source": h.source,
                "observed_at": h.observed_at,
                "title": h.title,
                "image_url": _public_image_url(h.image_url),
            }
            for h in history
        ]
        return PropertyDetailOut.model_validate(data)
    finally:
        session.close()

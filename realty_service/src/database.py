from __future__ import annotations

import datetime
from pathlib import Path

from sqlalchemy import Column, Float, Index, Integer, String, Text, UniqueConstraint, create_engine
from sqlalchemy.orm import Session, declarative_base, sessionmaker

from settings import get_settings


settings = get_settings()
db_file = Path(__file__).parent.parent / settings.db_path
sqlalchemy_database_url = f"sqlite:///{db_file.resolve()}"

engine = create_engine(sqlalchemy_database_url, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


class Listing(Base):
    __tablename__ = "listings"

    id = Column(Integer, primary_key=True, index=True)
    address = Column(String, nullable=False)
    area = Column(Float, nullable=False)
    price = Column(Float)
    url = Column(String, nullable=False, unique=True)
    description = Column(String)
    first_seen_date = Column(String, default=lambda: datetime.datetime.now().isoformat())
    city = Column(String, nullable=False, default="")
    category_id = Column(Integer, nullable=True)
    category_name = Column(String, nullable=True)
    category_color = Column(String, nullable=True)

    __table_args__ = (
        UniqueConstraint("address", "area", name="_address_area_uc"),
        Index("ix_address_area", "address", "area"),
    )


class RunHistory(Base):
    __tablename__ = "run_history"

    id = Column(Integer, primary_key=True, index=True)
    started_at = Column(String, nullable=False)
    finished_at = Column(String, nullable=True)
    status = Column(String, nullable=False, index=True)
    total_ads = Column(Integer, default=0)
    total_filtered_ads = Column(Integer, default=0)
    total_new_listings = Column(Integer, default=0)
    reports_generated = Column(Integer, default=0)
    emails_sent = Column(Integer, default=0)
    error_message = Column(Text, nullable=True)
    details_json = Column(Text, nullable=True)


class AppSetting(Base):
    __tablename__ = "app_settings"

    id = Column(Integer, primary_key=True, index=True)
    key = Column(String, nullable=False, unique=True, index=True)
    value_json = Column(Text, nullable=False)
    updated_at = Column(
        String,
        nullable=False,
        default=lambda: datetime.datetime.now().isoformat(),
    )


class TorgiLot(Base):
    __tablename__ = "torgi_lots"

    id = Column(Integer, primary_key=True, index=True)
    lot_code = Column(String, nullable=False, index=True)
    address = Column(String, nullable=False)
    area = Column(Float, nullable=True)
    description = Column(Text, nullable=True)
    transaction_type = Column(String, nullable=False)  # "sale" | "rent"
    start_price = Column(Float, nullable=True)
    price_per_sqm = Column(Float, nullable=True)
    deposit = Column(Float, nullable=True)
    bidding_end_time = Column(String, nullable=True)
    url = Column(String, nullable=True)
    city = Column(String, nullable=True)
    first_seen_date = Column(String, default=lambda: datetime.datetime.now().isoformat())

    __table_args__ = (
        UniqueConstraint("lot_code", name="_torgi_lot_code_uc"),
        Index("ix_torgi_lot_code", "lot_code"),
    )


class TorgiRunHistory(Base):
    __tablename__ = "torgi_run_history"

    id = Column(Integer, primary_key=True, index=True)
    started_at = Column(String, nullable=False)
    finished_at = Column(String, nullable=True)
    status = Column(String, nullable=False, index=True)
    total_lots = Column(Integer, default=0)
    new_lots = Column(Integer, default=0)
    emails_sent = Column(Integer, default=0)
    error_message = Column(Text, nullable=True)
    details_json = Column(Text, nullable=True)


class Property(Base):
    """Канонический объект каталога (ключ: address + area)."""

    __tablename__ = "properties"

    id = Column(Integer, primary_key=True, index=True)
    address = Column(String, nullable=False)
    area = Column(Float, nullable=False)
    city = Column(String, nullable=False, default="")
    lat = Column(Float, nullable=True)
    lng = Column(Float, nullable=True)
    current_price = Column(Float, nullable=True)
    current_url = Column(String, nullable=False, default="")
    current_title = Column(String, nullable=True)
    current_image_url = Column(String, nullable=True)
    description = Column(Text, nullable=True)
    sources = Column(String, nullable=False, default="")  # "ads", "torgi", "ads,torgi"
    category_id = Column(Integer, nullable=True)
    category_name = Column(String, nullable=True)
    category_color = Column(String, nullable=True)
    transaction_type = Column(String, nullable=True)
    lot_code = Column(String, nullable=True, index=True)
    first_seen_at = Column(String, nullable=False)
    last_seen_at = Column(String, nullable=False)

    __table_args__ = (
        UniqueConstraint("address", "area", name="_property_address_area_uc"),
        Index("ix_property_address_area", "address", "area"),
        Index("ix_property_last_seen", "last_seen_at"),
    )


class PriceObservation(Base):
    """Точка истории цены / появления объекта."""

    __tablename__ = "price_observations"

    id = Column(Integer, primary_key=True, index=True)
    property_id = Column(Integer, nullable=False, index=True)
    price = Column(Float, nullable=True)
    url = Column(String, nullable=False, default="")
    source = Column(String, nullable=False)  # ads | torgi
    observed_at = Column(String, nullable=False, index=True)
    title = Column(String, nullable=True)
    image_url = Column(String, nullable=True)

    __table_args__ = (Index("ix_obs_property_observed", "property_id", "observed_at"),)


def _ensure_property_media_columns() -> None:
    """SQLite create_all не добавляет новые колонки в существующие таблицы."""
    with engine.begin() as conn:
        rows = conn.exec_driver_sql("PRAGMA table_info(properties)").fetchall()
        existing = {row[1] for row in rows}
        if "current_title" not in existing:
            conn.exec_driver_sql("ALTER TABLE properties ADD COLUMN current_title VARCHAR")
        if "current_image_url" not in existing:
            conn.exec_driver_sql(
                "ALTER TABLE properties ADD COLUMN current_image_url VARCHAR"
            )


def _backfill_property_media_from_observations() -> None:
    """Один раз подтянуть title/image из последних observations на Property."""
    session = SessionLocal()
    try:
        props = (
            session.query(Property)
            .filter(
                (Property.current_image_url.is_(None))
                | (Property.current_image_url == "")
                | (Property.current_title.is_(None))
                | (Property.current_title == "")
            )
            .all()
        )
        updated = 0
        for prop in props:
            obs = (
                session.query(PriceObservation)
                .filter_by(property_id=prop.id)
                .order_by(PriceObservation.observed_at.desc(), PriceObservation.id.desc())
                .first()
            )
            if not obs:
                continue
            changed = False
            if not prop.current_title and obs.title:
                prop.current_title = obs.title
                changed = True
            if (
                not prop.current_image_url
                and obs.image_url
                and "torgi.gov.ru" not in (obs.image_url or "")
            ):
                prop.current_image_url = obs.image_url
                changed = True
            if changed:
                updated += 1
        if updated:
            session.commit()
            print(f"Backfilled media for {updated} properties")
    except Exception as exc:
        session.rollback()
        print(f"Property media backfill skipped/failed: {exc}")
    finally:
        session.close()


def init_db() -> None:
    db_file.parent.mkdir(exist_ok=True)
    Base.metadata.create_all(bind=engine)
    try:
        _ensure_property_media_columns()
        _backfill_property_media_from_observations()
    except Exception as exc:
        print(f"Property media columns migrate skipped/failed: {exc}")
    session = SessionLocal()
    try:
        from catalog_store import migrate_legacy_into_catalog

        migrate_legacy_into_catalog(session)
    except Exception as exc:
        session.rollback()
        print(f"Catalog migration skipped/failed: {exc}")
    finally:
        session.close()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def is_listing_new(db: Session, address: str, area: float) -> bool:
    return db.query(Listing).filter_by(address=address, area=area).first() is None


def is_torgi_lot_new(db: Session, lot_code: str) -> bool:
    return db.query(TorgiLot).filter_by(lot_code=lot_code).first() is None


def add_torgi_lot(db: Session, lot: dict) -> TorgiLot:
    new_lot = TorgiLot(
        lot_code=lot["lot_code"],
        address=lot.get("address", ""),
        area=lot.get("area"),
        description=lot.get("description", ""),
        transaction_type=lot.get("transaction_type", "sale"),
        start_price=lot.get("start_price"),
        price_per_sqm=lot.get("price_per_sqm"),
        deposit=lot.get("deposit"),
        bidding_end_time=lot.get("bidding_end_time"),
        url=lot.get("url", ""),
        city=lot.get("city", ""),
    )
    db.add(new_lot)
    db.commit()
    db.refresh(new_lot)
    return new_lot


def add_listing(db: Session, ad: dict) -> Listing:
    new_listing = Listing(
        address=ad["address"],
        area=ad["area"],
        price=ad["price"],
        url=ad["url"],
        description=ad.get("description", ""),
        city=ad.get("city", ""),
        category_id=ad.get("category_id"),
        category_name=ad.get("category_name"),
        category_color=ad.get("category_color"),
    )
    db.add(new_listing)
    db.commit()
    db.refresh(new_listing)
    return new_listing
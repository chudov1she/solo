from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class EmailSentHref(Base):
    """Ссылки на тендеры, уже отправленные по email (дедупликация между прогонами)."""

    __tablename__ = "email_sent_hrefs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    href: Mapped[str] = mapped_column(String(2000), nullable=False, unique=True, index=True)
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

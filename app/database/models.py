from datetime import datetime, timezone
from sqlalchemy import BigInteger, Boolean, DateTime, String, Text, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def utc_now() -> datetime:
    """Return the current timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    tg_id: Mapped[int] = mapped_column(BigInteger, unique=True)
    joined_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class MediaCache(Base):
    __tablename__ = "media_cache"
    __table_args__ = (
        UniqueConstraint("url_id", "media_type", name="uq_media_cache_url_type"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    url_id: Mapped[str] = mapped_column(String(32), index=True)
    raw_url: Mapped[str] = mapped_column(Text)
    media_type: Mapped[str] = mapped_column(String(10))
    tg_file_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    send_as_document: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    downloaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.config import DATABASE_URL
from app.database.models import Base, MediaCache, User

_engine: AsyncEngine | None = None
_session_maker: async_sessionmaker[AsyncSession] | None = None


def get_engine() -> AsyncEngine:
    """Lazily create and return the async SQLAlchemy engine."""
    global _engine
    if _engine is None:
        _engine = create_async_engine(DATABASE_URL, echo=False)
    return _engine


def get_session_maker() -> async_sessionmaker[AsyncSession]:
    """Lazily create and return the async session factory."""
    global _session_maker
    if _session_maker is None:
        _session_maker = async_sessionmaker(get_engine(), expire_on_commit=False)
    return _session_maker


async def init_db() -> None:
    """Create database tables if they do not exist."""
    async with get_engine().begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def close_db() -> None:
    """Dispose the async database engine cleanly."""
    global _engine, _session_maker
    if _engine is not None:
        await _engine.dispose()
        _engine = None
        _session_maker = None


async def register_user(tg_id: int) -> None:
    """Register a Telegram user if not already present."""
    session_maker = get_session_maker()
    try:
        async with session_maker() as session:
            async with session.begin():
                result = await session.execute(select(User).where(User.tg_id == tg_id))
                if not result.scalar_one_or_none():
                    session.add(User(tg_id=tg_id))
    except IntegrityError:
        pass


async def get_cached_media(url_id: str, media_type: str) -> MediaCache | None:
    """Fetch a cached media entry by url_id and media_type."""
    session_maker = get_session_maker()
    async with session_maker() as session:
        result = await session.execute(
            select(MediaCache).where(
                MediaCache.url_id == url_id,
                MediaCache.media_type == media_type,
            )
        )
        return result.scalar_one_or_none()


async def save_url_formats_to_cache(
    url_id: str,
    raw_url: str,
    media_types: Sequence[str] = ("video", "audio", "photo"),
) -> None:
    """Persist URL cache entries for the requested media formats in one transaction."""
    session_maker = get_session_maker()
    async with session_maker() as session:
        async with session.begin():
            existing_result = await session.execute(
                select(MediaCache.media_type).where(MediaCache.url_id == url_id)
            )
            existing_types = set(existing_result.scalars().all())
            for media_type in media_types:
                if media_type not in existing_types:
                    session.add(
                        MediaCache(url_id=url_id, raw_url=raw_url, media_type=media_type)
                    )


async def save_url_to_cache(url_id: str, raw_url: str, media_type: str) -> None:
    """Persist a single URL/format entry if it does not exist yet."""
    try:
        await save_url_formats_to_cache(url_id, raw_url, (media_type,))
    except IntegrityError:
        pass


async def update_file_id_in_cache(
    url_id: str,
    media_type: str,
    file_id: str,
    send_as_document: bool = False,
) -> None:
    """Store the uploaded Telegram file_id and delivery mode for future cache hits."""
    session_maker = get_session_maker()
    async with session_maker() as session:
        async with session.begin():
            result = await session.execute(
                select(MediaCache).where(
                    MediaCache.url_id == url_id,
                    MediaCache.media_type == media_type,
                )
            )
            cache_entry = result.scalar_one_or_none()
            if cache_entry:
                cache_entry.tg_file_id = file_id
                cache_entry.send_as_document = send_as_document

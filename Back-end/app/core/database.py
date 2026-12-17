"""Async database session management."""
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy.orm import declarative_base
from app.core.config import get_settings

Base = declarative_base()

_engine = None
_AsyncSessionLocal = None


def get_engine():
    global _engine
    if _engine is None:
        settings = get_settings()
        url = settings.database_url
        # Convert postgresql:// to postgresql+asyncpg://
        if url.startswith("postgresql://"):
            url = url.replace("postgresql://", "postgresql+asyncpg://", 1)
        _engine = create_async_engine(url, echo=False, pool_pre_ping=True)
    return _engine


async def get_session():
    """Yield an async database session."""
    url = get_settings().database_url
    if not url or "YOUR_DB_PASSWORD" in url:
        raise HTTPException(503, "Database connection is not configured")
    engine = get_engine()
    global _AsyncSessionLocal
    if _AsyncSessionLocal is None:
        _AsyncSessionLocal = async_sessionmaker(engine, expire_on_commit=False)
    async with _AsyncSessionLocal() as session:
        yield session


async def dispose_engine():
    global _engine, _AsyncSessionLocal
    if _engine is not None:
        await _engine.dispose()
        _engine = _AsyncSessionLocal = None

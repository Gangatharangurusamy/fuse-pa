from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from config import settings


async_engine: AsyncEngine | None = None
async_session_factory: async_sessionmaker[AsyncSession] | None = None


def init_database() -> None:
    global async_engine, async_session_factory

    if not settings.DATABASE_URL:
        raise RuntimeError("DATABASE_URL is not configured")

    async_engine = create_async_engine(settings.DATABASE_URL, pool_pre_ping=True)
    async_session_factory = async_sessionmaker(
        bind=async_engine,
        expire_on_commit=False,
        class_=AsyncSession,
    )


@asynccontextmanager
async def get_async_session() -> AsyncGenerator[AsyncSession, None]:
    if async_session_factory is None:
        init_database()

    if async_session_factory is None:
        raise RuntimeError("Database is not initialized")

    async with async_session_factory() as session:
        yield session

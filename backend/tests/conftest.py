"""Shared test fixtures.

Tests use a scripted *test double* for the model provider so the orchestration
protocol can be verified without live credentials. The double is defined in
tests/fake_provider.py and is never imported by production code paths.
"""
from __future__ import annotations

import asyncio
import os
from pathlib import Path

import pytest

TEST_DB = Path(__file__).resolve().parent / "test_mdt.db"

os.environ.setdefault("MDT_DATABASE_URL", f"sqlite+aiosqlite:///{TEST_DB.as_posix()}")
os.environ.setdefault("MDT_JWT_SECRET", "test-secret-value-for-tests-only-32b")

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine  # noqa: E402

from app.core import config as config_module  # noqa: E402
from app.core.db import Base  # noqa: E402
from tests.fake_provider import ScriptedProvider  # noqa: E402


@pytest.fixture(scope="session")
def event_loop():
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest.fixture(scope="session", autouse=True)
def _clean_database():
    if TEST_DB.exists():
        TEST_DB.unlink()
    yield
    if TEST_DB.exists():
        TEST_DB.unlink()


@pytest.fixture
async def db_session():
    settings = config_module.get_settings()
    engine = create_async_engine(settings.database_url, future=True)
    # Full isolation: every test starts from an empty schema.
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    session_maker = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    async with session_maker() as session:
        yield session
        await session.rollback()
    await engine.dispose()


@pytest.fixture
def provider() -> ScriptedProvider:
    return ScriptedProvider()

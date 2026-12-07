import pytest_asyncio

from pamirgo.db import init_db, make_engine, make_sessionmaker


@pytest_asyncio.fixture
async def sessionmaker():
    engine = make_engine("sqlite+aiosqlite:///:memory:")
    await init_db(engine)
    yield make_sessionmaker(engine)
    await engine.dispose()


@pytest_asyncio.fixture
async def session(sessionmaker):
    async with sessionmaker() as s:
        async with s.begin():
            yield s

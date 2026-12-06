import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.db import Session, engine
from app.main import app


@pytest_asyncio.fixture(autouse=True)
async def dispose_engine():
    yield
    await engine.dispose()


@pytest_asyncio.fixture
async def client():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test",
                           follow_redirects=False) as http:
        yield http


@pytest_asyncio.fixture
async def logged(client):
    response = await client.post(
        "/login", data={"login": "registrar", "password": "portal"})
    assert response.status_code == 302
    return client


@pytest_asyncio.fixture
async def db():
    async with Session() as session:
        yield session

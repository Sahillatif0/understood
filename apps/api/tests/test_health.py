import asyncio

from httpx import ASGITransport, AsyncClient, Response
from pytest import MonkeyPatch
from sqlalchemy.exc import OperationalError

from app.main import app


async def request(path: str) -> Response:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://localhost") as client:
        return await client.get(path)


def test_liveness() -> None:
    response = asyncio.run(request("/healthz"))
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_readiness_hides_database_failure(monkeypatch: MonkeyPatch) -> None:
    def unavailable() -> None:
        raise OperationalError(None, None, RuntimeError("connection details"))

    monkeypatch.setattr("app.main.get_engine", unavailable)
    response = asyncio.run(request("/readyz"))
    assert response.status_code == 503
    assert response.json() == {"status": "unavailable"}

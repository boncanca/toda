import asyncio
import json

from httpx import ASGITransport, AsyncClient

from bootstrap.app import create_app
from config.settings import Settings
from routes.console import main


def test_health_api() -> None:
    async def request_health() -> None:
        transport = ASGITransport(app=create_app(Settings(app_name="Test TODA")))
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/api/v1/health")
            assert response.status_code == 200
            assert response.json() == {"status": "ok", "service": "Test TODA"}

    asyncio.run(request_health())


def test_cli_health(capsys, monkeypatch) -> None:
    monkeypatch.setenv("TODA_APP_NAME", "Test TODA")
    main(["health"])
    assert json.loads(capsys.readouterr().out) == {"status": "ok", "service": "Test TODA"}

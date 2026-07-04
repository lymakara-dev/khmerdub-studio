"""System endpoint contract tests."""

import asyncio
from typing import Any

from httpx import ASGITransport, AsyncClient

from backend.app.config import Settings
from backend.app.main import create_app


def test_system_endpoint_reports_runtime_information(settings: Settings) -> None:
    """System endpoint returns backend identity in the success contract."""

    async def request_system() -> tuple[int, dict[str, Any], str | None]:
        app = create_app(settings)
        transport = ASGITransport(app=app)
        async with (
            app.router.lifespan_context(app),
            AsyncClient(transport=transport, base_url="http://testserver") as client,
        ):
            response = await client.get("/api/v1/system")
        return (
            response.status_code,
            response.json(),
            response.headers.get("x-request-id"),
        )

    status_code, payload, request_id = asyncio.run(request_system())

    assert status_code == 200
    assert payload["success"] is True
    data = payload["data"]
    assert data["name"] == settings.app_name
    assert data["version"] == settings.app_version
    assert data["environment"] == "test"
    assert data["python_version"]
    assert data["platform"]
    assert request_id

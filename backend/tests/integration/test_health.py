"""Health endpoint contract tests."""

import asyncio

from httpx import ASGITransport, AsyncClient

from backend.app.config import Settings
from backend.app.main import create_app


def test_health_endpoint_reports_database_connection(settings: Settings) -> None:
    """Health endpoint returns the versioned success contract."""

    async def request_health() -> tuple[int, dict[str, object]]:
        app = create_app(settings)
        transport = ASGITransport(app=app)
        async with (
            app.router.lifespan_context(app),
            AsyncClient(
                transport=transport,
                base_url="http://testserver",
            ) as client,
        ):
            response = await client.get("/api/v1/health")
        return response.status_code, response.json()

    status_code, payload = asyncio.run(request_health())

    assert status_code == 200
    assert payload == {
        "success": True,
        "data": {"status": "healthy", "database": "connected"},
        "meta": {},
    }

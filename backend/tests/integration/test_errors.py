"""Structured error envelope tests."""

import asyncio
from typing import Any

from fastapi import FastAPI, HTTPException, status
from httpx import ASGITransport, AsyncClient

from backend.app.api.errors import register_exception_handlers


def _build_app() -> FastAPI:
    """Build a minimal app exercising the shared exception handlers."""
    app = FastAPI()
    register_exception_handlers(app)

    @app.get("/structured")
    def structured() -> None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "NOT_FOUND",
                "message": "The resource is missing.",
                "recoverable": True,
            },
        )

    @app.get("/plain")
    def plain() -> None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Denied")

    @app.get("/items/{item_id}")
    def item(item_id: int) -> None:
        return None

    @app.get("/boom")
    def boom() -> None:
        raise RuntimeError("unexpected failure")

    return app


async def _get(
    path: str, *, raise_app_exceptions: bool = True
) -> tuple[int, dict[str, Any]]:
    app = _build_app()
    transport = ASGITransport(app=app, raise_app_exceptions=raise_app_exceptions)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.get(path)
    return response.status_code, response.json()


def test_structured_http_exception_uses_error_envelope() -> None:
    """A dict detail is rendered as the standard structured error."""
    status_code, payload = asyncio.run(_get("/structured"))

    assert status_code == 404
    assert payload == {
        "success": False,
        "error": {
            "code": "NOT_FOUND",
            "message": "The resource is missing.",
            "recoverable": True,
        },
    }


def test_plain_http_exception_uses_error_envelope() -> None:
    """A string detail falls back to a generic HTTP error code."""
    status_code, payload = asyncio.run(_get("/plain"))

    assert status_code == 403
    assert payload["success"] is False
    assert payload["error"]["code"] == "HTTP_ERROR"
    assert payload["error"]["message"] == "Denied"
    assert payload["error"]["recoverable"] is False


def test_validation_error_uses_error_envelope() -> None:
    """Invalid request parameters produce the validation error envelope."""
    status_code, payload = asyncio.run(_get("/items/not-an-int"))

    assert status_code == 422
    assert payload["error"]["code"] == "VALIDATION_ERROR"
    assert payload["error"]["recoverable"] is True


def test_unexpected_error_uses_error_envelope() -> None:
    """Unhandled exceptions produce a safe internal error envelope."""
    status_code, payload = asyncio.run(
        _get("/boom", raise_app_exceptions=False)
    )

    assert status_code == 500
    assert payload["error"]["code"] == "INTERNAL_ERROR"
    assert payload["error"]["recoverable"] is False

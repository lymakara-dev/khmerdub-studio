"""FastAPI application entry point."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from backend.app.api.errors import register_exception_handlers
from backend.app.api.middleware import RequestContextMiddleware
from backend.app.api.router import api_router
from backend.app.application.queue.engine import (
    dispose_queue_engine,
    get_scheduler,
    initialize_queue_engine,
)
from backend.app.application.queue.recovery import run_startup_recovery
from backend.app.application.settings_startup import apply_settings_overrides
from backend.app.config import Settings, get_settings
from backend.app.infrastructure.database.session import (
    dispose_database,
    initialize_database,
)
from backend.app.infrastructure.logging import configure_logging
from backend.app.providers.plugin_loader import validate_plugin_configuration

LOGGER = logging.getLogger(__name__)


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure the backend application."""
    app_settings = settings or get_settings()
    configure_logging(app_settings.log_level, app_settings.log_directory)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        LOGGER.info("Backend startup started")
        try:
            initialize_database(app_settings)
            # ADR-0019: stored settings overrides must apply after the
            # database exists (the rows live there) and BEFORE the queue
            # engine — whose construction consumes the retry/concurrency
            # settings and builds the provider registry — so every
            # construction-time consumer sees the effective values.
            apply_settings_overrides(app_settings)
            validate_plugin_configuration(app_settings)
            initialize_queue_engine(app_settings)
            recovery_report = run_startup_recovery()
            LOGGER.info("Queue recovery report: %s", recovery_report)
            # The queue starts only via the engine's own API surface (WP-1
            # brief): this is that call site, made after recovery restores
            # the queue and before any request can reach the queue/jobs
            # endpoints.
            await get_scheduler().start()
        except Exception:
            LOGGER.exception("Backend startup failed")
            raise
        LOGGER.info("Backend startup completed")
        try:
            yield
        finally:
            await get_scheduler().stop()
            dispose_queue_engine()
            dispose_database()
            LOGGER.info("Backend shutdown completed")

    application = FastAPI(
        title=app_settings.app_name,
        version=app_settings.app_version,
        lifespan=lifespan,
    )
    application.add_middleware(RequestContextMiddleware)
    register_exception_handlers(application)
    application.dependency_overrides[get_settings] = lambda: app_settings
    application.include_router(api_router)
    return application


app = create_app()

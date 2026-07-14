"""Plugin discovery read endpoint (ADR-0022).

Read-only: ``GET /plugins`` reports every discovered plugin's identity
and load status. Enabling a plugin is a ``Settings.enabled_plugins``
change via the existing Phase 19 settings API, not a mutation here.
"""

from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from backend.app.api.schemas import SuccessResponse
from backend.app.config import Settings, get_settings
from backend.app.providers.plugin_loader import (
    DiscoveredPlugin,
    default_discover_plugins,
    parse_enabled_plugins,
)
from backend.app.providers.registry import ProviderCategory

router = APIRouter(prefix="/plugins", tags=["plugins"])


class PluginData(BaseModel):
    """One discovered plugin's identity and load status."""

    name: str
    version: str | None
    provider_type: ProviderCategory | None
    status: str
    error: str | None
    enabled: bool


def _to_data(plugin: DiscoveredPlugin, enabled_names: tuple[str, ...]) -> PluginData:
    manifest = plugin.manifest
    name = manifest.name if manifest is not None else plugin.plugin_dir.name
    is_enabled = manifest is not None and manifest.name in enabled_names
    reported_status = (
        "disabled" if plugin.status == "loaded" and not is_enabled else plugin.status
    )
    return PluginData(
        name=name,
        version=manifest.version if manifest is not None else None,
        provider_type=manifest.provider_type if manifest is not None else None,
        status=reported_status,
        error=plugin.error,
        enabled=is_enabled,
    )


@router.get(
    "",
    response_model=SuccessResponse[list[PluginData]],
    summary="List every discovered plugin and its load status",
)
def list_plugins(
    settings: Annotated[Settings, Depends(get_settings)],
) -> SuccessResponse[list[PluginData]]:
    """Return every plugin found under ``<data_directory>/plugins/``."""
    discovered = default_discover_plugins(settings.data_directory / "plugins")
    enabled_names = parse_enabled_plugins(settings.enabled_plugins)
    return SuccessResponse(
        data=[_to_data(plugin, enabled_names) for plugin in discovered]
    )

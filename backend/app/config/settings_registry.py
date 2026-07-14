"""Whitelisted user-tunable settings registry (ADR-0019).

The registry declares — in code, not schema — which :class:`Settings`
fields the settings API and the startup override pass may touch. Every
key maps to an existing pydantic field, so types, coercion, and
constraints are the field's own: :func:`validate_value` funnels every
candidate value through ``Settings``' pydantic assignment validator
rather than re-implementing any validation here. Keys outside this
whitelist are rejected by the API and ignored (with a warning) at
startup, keeping every stored setting typed, validated, and actually
consumed by something.
"""

from dataclasses import dataclass
from typing import Literal, get_origin

from backend.app.config.settings import Settings


@dataclass(frozen=True, slots=True)
class RegisteredSetting:
    """One user-tunable ``Settings`` field exposed via the settings API.

    ``requires_restart`` is true for every backend-consumed key: the
    process-wide ``Settings`` object is read at construction time (queue
    engine, provider registry) and stored overrides apply once at
    startup, so changes take effect on the next launch (ADR-0019).
    ``ui_theme`` is the exception — the renderer consumes it live.
    """

    key: str
    requires_restart: bool


REGISTERED_SETTINGS: tuple[RegisteredSetting, ...] = (
    RegisteredSetting(key="queue_max_retries", requires_restart=True),
    RegisteredSetting(key="queue_ai_concurrency", requires_restart=True),
    RegisteredSetting(key="queue_render_concurrency", requires_restart=True),
    RegisteredSetting(key="whisper_model", requires_restart=True),
    RegisteredSetting(key="whisper_device", requires_restart=True),
    RegisteredSetting(key="ollama_host", requires_restart=True),
    RegisteredSetting(key="ollama_translation_model", requires_restart=True),
    RegisteredSetting(key="ollama_refinement_model", requires_restart=True),
    RegisteredSetting(key="mms_tts_model", requires_restart=True),
    RegisteredSetting(key="mms_tts_device", requires_restart=True),
    RegisteredSetting(key="preserve_intermediate_media", requires_restart=True),
    RegisteredSetting(key="enabled_plugins", requires_restart=True),
    RegisteredSetting(key="ui_theme", requires_restart=False),
)

_BY_KEY: dict[str, RegisteredSetting] = {
    registered.key: registered for registered in REGISTERED_SETTINGS
}


def is_registered(key: str) -> bool:
    """Return whether ``key`` is a whitelisted user-tunable setting."""
    return key in _BY_KEY


def get_registered(key: str) -> RegisteredSetting:
    """Return the registration for ``key`` (``KeyError`` when unknown)."""
    return _BY_KEY[key]


def registered_type_name(key: str) -> str:
    """Return the public type name of a whitelisted key.

    Derived from the pydantic field annotation: plain ``int``/``bool``/
    ``str`` report themselves; ``Literal`` fields (``ui_theme``) report
    ``str`` — every whitelisted literal enumerates strings, and the
    literal's choices stay enforced by :func:`validate_value`.
    """
    annotation = Settings.model_fields[_BY_KEY[key].key].annotation
    if get_origin(annotation) is Literal:
        return "str"
    if annotation in (int, bool, str):
        return annotation.__name__
    raise TypeError(f"Unsupported registered setting type for {key!r}")


def default_value(key: str) -> bool | int | str:
    """Return the pydantic default for a whitelisted key."""
    _BY_KEY[key]  # unknown keys raise KeyError, mirroring the other helpers
    default: bool | int | str = Settings.model_fields[key].get_default(
        call_default_factory=True
    )
    return default


def validate_value(key: str, value: object) -> bool | int | str:
    """Coerce and validate a candidate value for a whitelisted key.

    Reuses the ``Settings`` field's own pydantic validation — assignment
    validation on a throwaway defaults-only instance
    (``model_construct`` never reads the environment) — so constraints
    (``ge``/``le`` ranges, ``Literal`` choices, lax string coercion for
    stored ``"5"``/``"true"`` values) are exactly the field's. Raises
    ``KeyError`` for unknown keys and ``pydantic.ValidationError`` for
    invalid values; returns the coerced value.
    """
    _BY_KEY[key]
    scratch = Settings.model_construct()
    Settings.__pydantic_validator__.validate_assignment(scratch, key, value)
    coerced: bool | int | str = getattr(scratch, key)
    return coerced


def serialize_value(value: object) -> str:
    """Serialize a validated value to its stored string form.

    Booleans store as ``"true"``/``"false"`` and everything else as
    ``str(value)`` — forms :func:`validate_value` round-trips losslessly.
    """
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)

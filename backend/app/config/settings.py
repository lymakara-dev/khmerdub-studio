"""Environment-backed configuration for the backend."""

from functools import lru_cache
from pathlib import Path
from typing import Literal, Self

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Validated runtime settings loaded from defaults and environment."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_prefix="KHMERDUB_",
        extra="ignore",
    )

    app_name: str = "KhmerDub Studio Backend"
    app_version: str = "0.1.0"
    environment: Literal["development", "test", "production"] = "development"
    host: str = "127.0.0.1"
    port: int = Field(default=8000, ge=1, le=65535)
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    log_directory: Path = Path("logs/application")
    data_directory: Path = Path("backend/data")
    database_url: str | None = None

    # Queue engine (part 10, Scheduler / Retry Policy / Resource Manager).
    queue_max_retries: int = Field(default=3, ge=0)
    queue_ai_concurrency: int = Field(default=1, ge=1)
    queue_render_concurrency: int = Field(default=1, ge=1)
    queue_min_free_disk_bytes: int = Field(default=2 * 1024**3, ge=0)
    queue_max_cpu_load_ratio: float = Field(default=0.9, gt=0.0)
    queue_min_free_ram_bytes: int = Field(default=1024**3, ge=0)

    # Speech recognition provider (ADR-0011; part 23 recommends large-v3
    # on the target hardware, configurable down for constrained machines).
    whisper_model: str = "large-v3"
    whisper_device: str = "auto"
    whisper_compute_type: str = "auto"

    # Diarization provider (ADR-0012). Gates a one-time local model
    # download from Hugging Face Hub for the gated pretrained
    # ``pyannote/speaker-diarization-3.1`` pipeline — NOT the same risk
    # category as Phase 18's deferred cloud-provider API key storage
    # (that guards a recurring billed cloud call; this guards a one-time
    # local model fetch), so a plain settings field is the right weight.
    # ``None`` (the default) makes ``PyannoteDiarizationProvider`` fall
    # back to a single implicit speaker rather than fail the stage.
    huggingface_token: str | None = None

    # Translation provider (ADR-0013; part 23 recommends ``qwen3:14b`` on
    # the target hardware). Ollama is genuinely available in this
    # environment (unlike Phase 10's gated Pyannote pipeline), so these
    # settings are plain overridable defaults, not a precondition gate.
    # A missing/unpulled model is not auto-pulled (ADR-0013: a multi-
    # gigabyte download should be an explicit, visible user action) — it
    # surfaces as a retryable ``PROVIDER_UNAVAILABLE`` stage failure.
    ollama_host: str = "http://localhost:11434"
    ollama_translation_model: str = "qwen3:14b"

    # Refinement pass (ADR-0014): a second, distinct LLM pass over
    # already-translated Khmer text (grammar/terminology/phrasing
    # polish), not a second translation. A separate setting from
    # ``ollama_translation_model`` so the two passes can be tuned
    # independently later, even though both default to the same model
    # today (part 23).
    ollama_refinement_model: str = "qwen3:14b"

    # TTS provider (ADR-0015): facebook/mms-tts-khm, a Hugging Face VITS
    # model genuinely trained on Khmer, chosen over part 23's recommended
    # XTTS after verifying XTTS does not officially support Khmer at all.
    # LICENSE RISK, recorded here so it is visible in code, not just the
    # ADR: this checkpoint is CC-BY-NC-4.0 (non-commercial only) — shipping
    # it as the default TTS provider means a commercial release of
    # KhmerDub Studio cannot rely on it as configured without either a
    # different license arrangement with Meta/the model's rights holder or
    # replacing the default model before a commercial launch. Accepted for
    # the project's current non-commercial phase; must be revisited before
    # any commercial-release decision.
    mms_tts_model: str = "facebook/mms-tts-khm"
    mms_tts_device: str = "auto"

    # Derived-media cleanup (ADR-0017, Phase 17): when true, the
    # post-render ``cleanup_derived_media`` pass is skipped entirely —
    # superseded ``tts/`` WAVs, stray ``.stretched.wav`` files, and
    # prior-run rendering diagnostics are all preserved for debugging
    # (part 09's "unless debugging is enabled"). Env-configurable via
    # ``KHMERDUB_PRESERVE_INTERMEDIATE_MEDIA`` like every other setting;
    # no UI surface (the Settings phase owns that).
    preserve_intermediate_media: bool = False

    # Appearance (ADR-0019): stored backend-side so the app keeps one
    # settings store, but consumed only by the renderer (a ``dark`` class
    # on the document root; ``system`` resolves the OS preference
    # client-side). The one whitelisted setting that does NOT require a
    # restart — the renderer applies it live.
    ui_theme: Literal["light", "dark", "system"] = "system"

    @model_validator(mode="after")
    def resolve_database_url(self) -> Self:
        """Derive the default SQLite URL from the configured data directory."""
        if self.database_url is None:
            database_path = (self.data_directory / "khmerdub.sqlite3").resolve()
            self.database_url = f"sqlite:///{database_path.as_posix()}"
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the validated process configuration."""
    return Settings()

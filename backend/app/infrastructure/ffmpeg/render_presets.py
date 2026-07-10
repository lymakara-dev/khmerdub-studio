"""Render quality presets for the Phase 16 encode step (ADR-0016, part 22).

The four spec presets (``draft``/``standard``/``high_quality``/
``archival``) as encoder-parameter maps for both ``h264_nvenc`` and
``libx264``, with ``standard`` as the stage's default (ADR-0016).
Presets are named quality *tiers*, not bitrate contracts — NVENC and
libx264 output quality/size at the same named preset legitimately
differ (ADR-0016 Risks). Wiring preset choice to user-facing Settings
is the Settings phase's job, not this phase's.

This module is pure data: no subprocess, no paths, no ``Settings`` —
``render.py`` looks arguments up here when building its command line.
"""

from typing import Final

#: The four spec preset names (docs/specifications/rendering/ffmpeg.md,
#: Export Presets), in ascending quality order.
RENDER_PRESET_NAMES: Final[tuple[str, ...]] = (
    "draft",
    "standard",
    "high_quality",
    "archival",
)

#: The stage's default preset (ADR-0016).
DEFAULT_RENDER_PRESET: Final[str] = "standard"

# Both encoders use constant-quality rate control (NVENC ``-rc vbr``
# with ``-cq``, libx264 ``-crf``) so a preset means "this quality tier"
# regardless of source complexity, and the encoder speed knob scales
# with the tier (draft = fastest, archival = slowest/highest quality).
_PRESET_ARGUMENTS: Final[dict[str, dict[str, tuple[str, ...]]]] = {
    "h264_nvenc": {
        "draft": ("-preset", "p1", "-rc", "vbr", "-cq", "33"),
        "standard": ("-preset", "p4", "-rc", "vbr", "-cq", "23"),
        "high_quality": ("-preset", "p6", "-rc", "vbr", "-cq", "19"),
        "archival": ("-preset", "p7", "-rc", "vbr", "-cq", "15"),
    },
    "libx264": {
        "draft": ("-preset", "ultrafast", "-crf", "28"),
        "standard": ("-preset", "medium", "-crf", "23"),
        "high_quality": ("-preset", "slow", "-crf", "19"),
        "archival": ("-preset", "veryslow", "-crf", "15"),
    },
}

#: The video encoders this phase supports (ADR-0016: ``h264_nvenc``
#: preferred, ``libx264`` fallback, nothing else until the future
#: export-stage phase).
SUPPORTED_VIDEO_ENCODERS: Final[tuple[str, ...]] = tuple(_PRESET_ARGUMENTS)


def encoder_arguments(encoder: str, preset: str) -> tuple[str, ...]:
    """Return the ffmpeg arguments for ``preset`` on ``encoder``.

    Raises :class:`ValueError` for an unknown encoder or preset name —
    ``render.py`` converts that into its structured
    ``VideoRenderError`` so callers of the render wrapper never see a
    raw ``ValueError``.
    """
    presets = _PRESET_ARGUMENTS.get(encoder)
    if presets is None:
        raise ValueError("unknown video encoder")
    arguments = presets.get(preset)
    if arguments is None:
        raise ValueError("unknown render preset")
    return arguments

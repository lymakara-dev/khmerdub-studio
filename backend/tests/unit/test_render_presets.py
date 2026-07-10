"""Render-preset map integrity tests (ADR-0016, part 22)."""

import pytest

from backend.app.infrastructure.ffmpeg.render_presets import (
    DEFAULT_RENDER_PRESET,
    RENDER_PRESET_NAMES,
    SUPPORTED_VIDEO_ENCODERS,
    encoder_arguments,
)


def test_the_four_spec_presets_exist_in_order() -> None:
    """The four ADR-0016 preset names ship, in ascending quality order."""
    assert RENDER_PRESET_NAMES == ("draft", "standard", "high_quality", "archival")


def test_standard_is_the_default_preset() -> None:
    """ADR-0016 names ``standard`` as the stage's default tier."""
    assert DEFAULT_RENDER_PRESET == "standard"
    assert DEFAULT_RENDER_PRESET in RENDER_PRESET_NAMES


def test_both_encoders_are_supported() -> None:
    """The map covers exactly the ADR-0016 encoder pair."""
    assert set(SUPPORTED_VIDEO_ENCODERS) == {"h264_nvenc", "libx264"}


@pytest.mark.parametrize("encoder", ["h264_nvenc", "libx264"])
@pytest.mark.parametrize(
    "preset", ["draft", "standard", "high_quality", "archival"]
)
def test_every_encoder_preset_pair_yields_usable_arguments(
    encoder: str, preset: str
) -> None:
    """Every pair resolves to a non-empty, well-formed argument tuple."""
    arguments = encoder_arguments(encoder, preset)

    assert isinstance(arguments, tuple)
    assert arguments
    assert len(arguments) % 2 == 0  # flag/value pairs
    assert all(isinstance(argument, str) and argument for argument in arguments)
    assert arguments[0] == "-preset"


@pytest.mark.parametrize("encoder", ["h264_nvenc", "libx264"])
def test_presets_are_distinct_quality_tiers_per_encoder(encoder: str) -> None:
    """No two named tiers share identical encoder parameters."""
    argument_sets = [
        encoder_arguments(encoder, preset) for preset in RENDER_PRESET_NAMES
    ]

    assert len(set(argument_sets)) == len(RENDER_PRESET_NAMES)


def test_unknown_encoder_raises_value_error() -> None:
    """An unsupported encoder name is rejected."""
    with pytest.raises(ValueError):
        encoder_arguments("libx265", "standard")


def test_unknown_preset_raises_value_error() -> None:
    """An unsupported preset name is rejected."""
    with pytest.raises(ValueError):
        encoder_arguments("libx264", "ultra")

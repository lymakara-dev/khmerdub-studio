"""Path validation tests (part 15, File System Security)."""

from pathlib import Path

import pytest

from backend.app.infrastructure.filesystem.path_validation import (
    PathValidationError,
    validate_media_path,
)


def test_valid_regular_file_resolves(tmp_path: Path) -> None:
    """A real, absolute, regular file path resolves without error."""
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"fake-bytes")

    resolved = validate_media_path(str(video))

    assert resolved == video.resolve()


def test_empty_path_is_rejected() -> None:
    """An empty or blank path is rejected before any filesystem access."""
    with pytest.raises(PathValidationError):
        validate_media_path("   ")


def test_relative_path_is_rejected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A relative path is rejected; only absolute paths are accepted."""
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"fake-bytes")
    monkeypatch.chdir(tmp_path)

    with pytest.raises(PathValidationError):
        validate_media_path("clip.mp4")


def test_path_traversal_segments_are_rejected(tmp_path: Path) -> None:
    """A path containing '..' segments is rejected outright."""
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"fake-bytes")
    traversal_path = tmp_path / "sub" / ".." / "clip.mp4"

    with pytest.raises(PathValidationError):
        validate_media_path(str(traversal_path))


def test_nonexistent_path_is_rejected(tmp_path: Path) -> None:
    """A path that does not exist on disk is rejected."""
    with pytest.raises(PathValidationError):
        validate_media_path(str(tmp_path / "missing.mp4"))


def test_directory_is_rejected(tmp_path: Path) -> None:
    """A directory is rejected: only regular files are accepted."""
    directory = tmp_path / "not_a_file"
    directory.mkdir()

    with pytest.raises(PathValidationError):
        validate_media_path(str(directory))


def test_symlink_within_same_directory_is_accepted(tmp_path: Path) -> None:
    """A symlink whose target lives in its own directory is not an escape."""
    target = tmp_path / "clip.mp4"
    target.write_bytes(b"fake-bytes")
    link = tmp_path / "link.mp4"
    link.symlink_to(target)

    resolved = validate_media_path(str(link))

    assert resolved == target.resolve()


def test_symlink_escaping_its_directory_is_rejected(tmp_path: Path) -> None:
    """A symlink whose real target lives outside its own directory is rejected."""
    real_dir = tmp_path / "real"
    real_dir.mkdir()
    target = real_dir / "clip.mp4"
    target.write_bytes(b"fake-bytes")

    other_dir = tmp_path / "other"
    other_dir.mkdir()
    link = other_dir / "link.mp4"
    link.symlink_to(target)

    with pytest.raises(PathValidationError):
        validate_media_path(str(link))

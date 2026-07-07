"""Streamed SHA-256 checksum tests (ADR-0009)."""

import hashlib
from pathlib import Path

from backend.app.infrastructure.filesystem.checksum import compute_sha256


def test_checksum_matches_full_file_sha256(tmp_path: Path) -> None:
    """The streamed digest matches a direct whole-file SHA-256 hash."""
    content = b"a" * 5000 + b"b" * 5000
    video = tmp_path / "clip.bin"
    video.write_bytes(content)

    digest = compute_sha256(video, chunk_size=64)

    assert digest == hashlib.sha256(content).hexdigest()


def test_identical_content_produces_the_same_checksum(tmp_path: Path) -> None:
    """Two files with identical bytes produce identical checksums."""
    content = b"same-content" * 100
    first = tmp_path / "first.bin"
    second = tmp_path / "second.bin"
    first.write_bytes(content)
    second.write_bytes(content)

    assert compute_sha256(first) == compute_sha256(second)


def test_different_content_produces_different_checksums(tmp_path: Path) -> None:
    """Files differing only in their middle bytes hash differently."""
    first = tmp_path / "first.bin"
    second = tmp_path / "second.bin"
    first.write_bytes(b"x" * 1000 + b"A" + b"x" * 1000)
    second.write_bytes(b"x" * 1000 + b"B" + b"x" * 1000)

    assert compute_sha256(first) != compute_sha256(second)


def test_chunked_reads_do_not_change_the_result(tmp_path: Path) -> None:
    """A small chunk size must not change the resulting digest."""
    content = bytes(range(256)) * 50
    video = tmp_path / "clip.bin"
    video.write_bytes(content)

    whole = compute_sha256(video, chunk_size=len(content) * 2)
    chunked = compute_sha256(video, chunk_size=17)

    assert whole == chunked == hashlib.sha256(content).hexdigest()

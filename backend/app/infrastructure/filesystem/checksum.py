"""Streamed SHA-256 checksum helper (ADR-0009).

The checksum is a full-file streamed SHA-256 hash, never a sampled or
partial hash, and the file is never loaded whole into memory (part 05:
stream large media files).
"""

import hashlib
from pathlib import Path

_DEFAULT_CHUNK_SIZE = 1024 * 1024  # 1 MiB


def compute_sha256(path: Path, *, chunk_size: int = _DEFAULT_CHUNK_SIZE) -> str:
    """Return the hex-encoded SHA-256 digest of the file at ``path``.

    Reads the file in fixed-size chunks so memory use stays constant
    regardless of file size.
    """
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(chunk_size):
            digest.update(chunk)
    return digest.hexdigest()

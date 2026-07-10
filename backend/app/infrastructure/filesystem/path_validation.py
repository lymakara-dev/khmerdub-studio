"""Safe path resolution for user-supplied import and export paths (part 15).

Import paths originate from a native file dialog or a client-side folder
walk (ADR-0009), so the backend must revalidate them before touching the
filesystem: reject path traversal segments, symlinks whose real target
escapes the directory the path claims to live in, and anything that is
not a plain regular file (directories, devices, sockets, FIFOs).

Export destinations (ADR-0018) get the mirrored treatment — part 15
names "Export paths" alongside import paths — with the file checks
swapped for directory ones: the destination must be an absolute,
existing, writable directory.
"""

import os
from pathlib import Path


class PathValidationError(Exception):
    """Raised when a supplied path fails safety validation.

    Carries only a short, generic ``reason`` — callers must never log the
    offending path itself (part 15: never log full user paths).
    """

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def validate_media_path(raw_path: str) -> Path:
    """Validate ``raw_path`` and return its resolved, safe form.

    Raises :class:`PathValidationError` for every rejection case instead
    of letting filesystem exceptions bubble up, so callers can treat any
    failure uniformly as a validation outcome rather than a crash.
    """
    if not raw_path or not raw_path.strip():
        raise PathValidationError("path must not be empty")

    candidate = Path(raw_path)
    if not candidate.is_absolute():
        raise PathValidationError("path must be absolute")
    if ".." in candidate.parts:
        raise PathValidationError("path traversal segments are not allowed")

    try:
        resolved = candidate.resolve(strict=True)
    except OSError as exc:
        raise PathValidationError("path does not exist or is inaccessible") from exc

    try:
        parent_resolved = candidate.parent.resolve(strict=True)
    except OSError as exc:
        raise PathValidationError("path does not exist or is inaccessible") from exc

    if resolved.parent != parent_resolved:
        raise PathValidationError("symlink escapes its containing directory")

    if not resolved.is_file():
        raise PathValidationError("path is not a regular file")

    return resolved


def validate_export_directory(raw_path: str) -> Path:
    """Validate an export destination and return its resolved, safe form.

    Mirrors :func:`validate_media_path`'s posture for a user-chosen
    output folder (ADR-0018; part 15's "Export paths"): the path must be
    non-empty, absolute, free of traversal segments, must resolve to an
    existing directory without a symlink escaping its claimed parent,
    and must be writable by this process. Raises
    :class:`PathValidationError` for every rejection case instead of
    letting filesystem exceptions bubble up.
    """
    if not raw_path or not raw_path.strip():
        raise PathValidationError("path must not be empty")

    candidate = Path(raw_path)
    if not candidate.is_absolute():
        raise PathValidationError("path must be absolute")
    if ".." in candidate.parts:
        raise PathValidationError("path traversal segments are not allowed")

    try:
        resolved = candidate.resolve(strict=True)
    except OSError as exc:
        raise PathValidationError("path does not exist or is inaccessible") from exc

    try:
        parent_resolved = candidate.parent.resolve(strict=True)
    except OSError as exc:
        raise PathValidationError("path does not exist or is inaccessible") from exc

    if resolved != parent_resolved and resolved.parent != parent_resolved:
        raise PathValidationError("symlink escapes its containing directory")

    if not resolved.is_dir():
        raise PathValidationError("path is not a directory")

    if not os.access(resolved, os.W_OK | os.X_OK):
        raise PathValidationError("directory is not writable")

    return resolved

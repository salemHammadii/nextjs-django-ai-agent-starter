"""Local, content-addressed file storage.

A folder, not an object store. The module isolates three properties that must
survive a later move to S3:

1. **The schema keeps a relative key**, never a URL (`sha256/ab/cdef....pdf`).
2. **Writes are atomic**: bytes go to a temp file then `os.replace` (atomic on
   one filesystem). Without it, two uploaders of the same PDF write at once and
   the Celery worker can read a half-written file.
3. **The path stays under the root.** The key is hexadecimal so it is already
   safe; we still check, because the check costs one comparison.
"""
from __future__ import annotations

import hashlib
import os
import tempfile
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

from django.conf import settings


def storage_root() -> Path:
    """Absolute storage root, independent of the working directory.

    A relative `STORAGE_ROOT` is anchored on the repository root, so the same
    `.env` gives the same folder whether Django runs from `backend/`, from the
    repo root, or in a container. The backend AND the Celery worker MUST point at
    the same folder.
    """
    root = Path(settings.STORAGE_ROOT).expanduser()
    if not root.is_absolute():
        root = Path(settings.BASE_DIR).parent / root
    return root.resolve()


def _resolve(key: str) -> Path:
    target = (storage_root() / key).resolve()
    if storage_root() not in target.parents:
        raise ValueError(f"Storage key escapes the root: {key!r}")
    return target


@dataclass(frozen=True)
class StoredFile:
    key: str
    sha256: str
    size: int


def _chunks(stream: BinaryIO, size: int = 64 * 1024) -> Iterator[bytes]:
    while chunk := stream.read(size):
        yield chunk


def save(stream: BinaryIO, extension: str = "") -> StoredFile:
    """Write `stream` and return its content-addressed key (idempotent)."""
    digest, total = hashlib.sha256(), 0
    root = storage_root()
    root.mkdir(parents=True, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(dir=root, prefix=".upload-")
    try:
        with os.fdopen(fd, "wb") as tmp:
            for chunk in _chunks(stream):
                digest.update(chunk)
                total += len(chunk)
                tmp.write(chunk)
        sha = digest.hexdigest()
        suffix = "." + extension.lower().lstrip(".") if extension else ""
        key = f"sha256/{sha[:2]}/{sha[2:]}{suffix}"
        target = _resolve(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        os.replace(tmp_path, target)  # same content -> same name -> overwriting is idempotent
        return StoredFile(key=key, sha256=sha, size=total)
    except Exception:
        Path(tmp_path).unlink(missing_ok=True)
        raise


def open_file(key: str) -> BinaryIO:
    return open(_resolve(key), "rb")


def path_of(key: str) -> Path:
    return _resolve(key)


def delete(key: str) -> None:
    """Remove a blob. Callers must check no other row still uses the key."""
    _resolve(key).unlink(missing_ok=True)

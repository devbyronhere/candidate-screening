"""The one place that touches uploaded files (docs/decisions/document-upload-storage.md).

Everything else asks for a photo by its stored name, so moving them to a private bucket changes
this file only. Names are random, and never the candidate's name or the name their file had. A
name that isn't one of ours is refused before it gets near the disk.
"""

from __future__ import annotations

import os
import re
import secrets
from pathlib import Path

from screening.settings import REPO_ROOT, Settings

_NAME_BYTES = 16
_NAME_RE = re.compile(rf"[0-9a-f]{{{_NAME_BYTES * 2}}}\.jpg")


def _folder(settings: Settings) -> Path:
    folder = Path(settings.uploads_dir)
    return folder if folder.is_absolute() else REPO_ROOT / folder


def _path(settings: Settings, name: str) -> Path:
    if _NAME_RE.fullmatch(name) is None:
        raise ValueError("not a stored photo's name")
    return _folder(settings) / name


def save_photo(settings: Settings, jpeg: bytes) -> str:
    """Write a new file, readable only by the app's own user, and return its name. A write that
    fails half way, such as on a full disk, leaves nothing behind."""
    folder = _folder(settings)
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    name = f"{secrets.token_hex(_NAME_BYTES)}.jpg"
    # O_EXCL: never overwrites a file, and never follows a link someone left in its place.
    descriptor = os.open(_path(settings, name), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(descriptor, "wb") as file:
            file.write(jpeg)
    except Exception:
        delete_photo(settings, name)
        raise
    return name


def read_photo(settings: Settings, name: str) -> bytes | None:
    """None when the file is gone, for example on a database restored without its files."""
    try:
        return _path(settings, name).read_bytes()
    except FileNotFoundError:
        return None


def delete_photo(settings: Settings, name: str) -> None:
    _path(settings, name).unlink(missing_ok=True)

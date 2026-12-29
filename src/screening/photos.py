"""Turn whatever was uploaded into a clean JPEG, or refuse it
(docs/decisions/document-upload-storage.md).

    bytes ─► size ─► really a JPEG or PNG? ─► pixels ─► decode ─► shrink, turn ─► new JPEG
             too_big   not_a_photo      too_many_pixels   not_a_photo

The saved file is drawn again from the pixels alone. Nothing else in the original survives: not
where it was taken, not the phone's serial number, not a script hidden after the picture.

Memory is the risk, since a 200 KB file can hold 50 megapixels. A phone's JPEG is unpacked at a
reduced size, so 50 is fine. A PNG, or a JPEG stored in several scans, has to be unpacked whole,
so it gets a lower limit. Everything after that works on the shrunk picture.
"""

from __future__ import annotations

from io import BytesIO
from typing import Literal

from PIL import Image, ImageOps

from screening.settings import Settings

PhotoProblem = Literal["empty", "too_big", "too_many_pixels", "not_a_photo"]

_START_OF_SCAN = 0xDA
# Many phones put a second picture in the file, for HDR or depth. Pillow calls that JPEG an MPO, and
# opens the first one.
_JPEGS = ("JPEG", "MPO")


class PhotoRefused(Exception):
    def __init__(self, problem: PhotoProblem) -> None:
        super().__init__(problem)
        self.problem: PhotoProblem = problem


def max_upload_bytes(settings: Settings) -> int:
    return int(settings.upload_max_mb * 1024 * 1024)


def clean_photo(data: bytes, settings: Settings) -> bytes:
    """The photo as a fresh JPEG. Slow and hungry on a big photo, so call it off the event loop
    and only a few at a time (``upload_max_parallel``)."""
    if not data:
        raise PhotoRefused("empty")
    if len(data) > max_upload_bytes(settings):
        raise PhotoRefused("too_big")
    side = settings.upload_photo_max_side_px
    try:
        with Image.open(BytesIO(data), formats=settings.upload_allowed_types) as photo:
            # All from the file's header, before any of the picture is unpacked.
            most = settings.upload_max_megapixels
            if photo.format not in _JPEGS or _in_several_scans(photo, data):
                most = min(most, settings.upload_max_megapixels_whole)
            if photo.width * photo.height > most * 1_000_000:
                raise PhotoRefused("too_many_pixels")
            shrink = min(1, side / max(photo.size))
            # A big JPEG unpacks at a half, a quarter or an eighth, never below what we keep.
            photo.draft("RGB", (int(photo.width * shrink) or 1, int(photo.height * shrink) or 1))
            photo.load()
            photo.thumbnail((side, side))  # before turning it, which makes a second copy
            clean = _pixels_only(ImageOps.exif_transpose(photo))
    except PhotoRefused:
        raise
    except Image.DecompressionBombError as exc:
        raise PhotoRefused("too_many_pixels") from exc
    except Exception as exc:
        # A broken or hostile file can fail anywhere in the decoder, with any error.
        raise PhotoRefused("not_a_photo") from exc
    out = BytesIO()
    clean.save(out, "JPEG", quality=settings.upload_jpeg_quality)
    return out.getvalue()


def _in_several_scans(photo: Image.Image, data: bytes) -> bool:
    """Whether the decoder has to hold the whole JPEG at full size, however small we want it:
    a progressive one, or one whose first scan leaves out some of its colours."""
    if photo.info.get("progressive"):
        return True
    at = 2  # past the start marker; each block is FF, its kind, then its length
    while at + 4 < len(data) and data[at] == 0xFF:
        if data[at + 1] == 0xFF:  # padding
            at += 1
        elif data[at + 1] == _START_OF_SCAN:
            return data[at + 4] < len(photo.getbands())
        else:
            at += 2 + int.from_bytes(data[at + 2 : at + 4])
    return True  # not laid out like a phone's photo, so assume the worst


def _pixels_only(image: Image.Image) -> Image.Image:
    """A new picture with the old one drawn on it, see-through parts white. Saving the original
    instead would carry over its comment and colour profile."""
    clean = Image.new("RGB", image.size, "white")
    if image.has_transparency_data:
        layer = image.convert("RGBA")
        clean.paste(layer, mask=layer)
    else:
        clean.paste(image.convert("RGB"))
    return clean

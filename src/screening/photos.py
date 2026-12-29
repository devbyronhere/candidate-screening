"""Turn whatever was uploaded into a clean JPEG, or refuse it
(docs/decisions/document-upload-storage.md).

    bytes ─► size ─► really a JPEG or PNG? ─► pixels ─► decode ─► new picture ─► JPEG
             too_big   not_a_photo              too_big    not_a_photo

The saved file is drawn again from the pixels alone. Nothing else in the original survives: not
where it was taken, not the phone's serial number, not a script hidden after the picture.
"""

from __future__ import annotations

from io import BytesIO
from typing import Literal

from PIL import Image, ImageOps

from screening.settings import Settings

PhotoProblem = Literal["empty", "too_big", "not_a_photo"]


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
            # From the file's header, before any of the picture is unpacked.
            if photo.width * photo.height > settings.upload_max_megapixels * 1_000_000:
                raise PhotoRefused("too_big")
            photo.draft("RGB", (side, side))  # a big JPEG unpacks at a reduced size
            photo.load()
            upright = ImageOps.exif_transpose(photo)
            upright.thumbnail((side, side))
            clean = _pixels_only(upright)
    except PhotoRefused:
        raise
    except Image.DecompressionBombError as exc:
        raise PhotoRefused("too_big") from exc
    except Exception as exc:
        # A broken or hostile file can fail anywhere in the decoder, with any error.
        raise PhotoRefused("not_a_photo") from exc
    out = BytesIO()
    clean.save(out, "JPEG", quality=settings.upload_jpeg_quality)
    return out.getvalue()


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

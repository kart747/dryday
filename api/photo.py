"""Turn an uploaded photo file into pixels and a focal length. In memory only."""

from __future__ import annotations

import io

import numpy as np
from PIL import Image, ImageOps

from mapping.capture import focal_from_35mm

_EXIF_IFD, _FOCAL_35MM = 0x8769, 0xA405


class UnreadablePhoto(ValueError):
    """The upload is not a whole photo in a format we can open."""


def read_photo(data: bytes) -> tuple[np.ndarray, float | None]:
    """RGB uint8 pixels turned the way EXIF says, and the focal length in those pixels.

    The focal length is None if the file has none. Gives the same as `mapping.capture`'s
    `load_photo` and `read_info`, which need a file on disk.
    """
    try:
        with Image.open(io.BytesIO(data)) as opened:
            focal_35mm = _focal_35mm(opened)
            image = np.array(ImageOps.exif_transpose(opened).convert("RGB"))
    except Exception as error:  # Pillow raises many types for damaged files
        raise UnreadablePhoto(str(error)) from error
    height, width = image.shape[:2]
    return image, focal_from_35mm(focal_35mm, (width, height)) if focal_35mm > 0 else None


def _focal_35mm(image: Image.Image) -> float:
    """0 if unknown. Damaged EXIF must not reject a photo that can be seen."""
    try:
        return float(image.getexif().get_ifd(_EXIF_IFD).get(_FOCAL_35MM) or 0)
    except Exception:
        return 0

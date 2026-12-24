"""Read the mapping photos and drop the blurred ones."""

from __future__ import annotations

import math
from collections.abc import Collection
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

PHOTO_SUFFIXES = {".jpg", ".jpeg", ".png"}
UNREADABLE_SUFFIXES = {".heic", ".heif"}
PHONE_FOCAL_35MM = 26.0  # usual phone main camera, the first guess when EXIF has none
DIAGONAL_35MM = math.hypot(36, 24)
SHARPNESS_SIDE_PX = 1024
# A photo this much less sharp than the typical one in the set counts as blurred.
MIN_RELATIVE_SHARPNESS = 0.3

_EXIF_IFD, _GPS_IFD = 0x8769, 0x8825
_MODEL, _TAKEN, _FOCAL_35MM = 0x0110, 0x9003, 0xA405


@dataclass(frozen=True)
class PhotoInfo:
    """What the photo file says about itself. None means the file does not say."""

    name: str
    size: tuple[int, int]  # (width, height) after EXIF rotation
    focal_px: float | None
    camera_model: str | None
    taken_on: str | None  # YYYY-MM-DD
    lat: float | None
    lon: float | None


def list_photos(photos_dir: Path) -> list[Path]:
    """All photos in the folder, sorted by name."""
    files = sorted(p for p in Path(photos_dir).iterdir() if p.is_file())
    unreadable = [p.name for p in files if p.suffix.lower() in UNREADABLE_SUFFIXES]
    if unreadable:
        raise ValueError(f"convert HEIC photos to JPEG first (keep the EXIF): {unreadable[:5]}")
    return [p for p in files if p.suffix.lower() in PHOTO_SUFFIXES]


def load_photo(path: Path) -> np.ndarray:
    """RGB uint8 array, turned the way EXIF says."""
    with Image.open(path) as image:
        return np.array(ImageOps.exif_transpose(image).convert("RGB"))


def focal_from_35mm(focal_35mm: float, size: tuple[int, int]) -> float:
    return focal_35mm / DIAGONAL_35MM * math.hypot(*size)


def _degrees(value, ref, negative: str) -> float | None:
    try:
        d, m, s = (float(v) for v in value)
    except (TypeError, ValueError, ZeroDivisionError):
        return None
    degrees = d + m / 60 + s / 3600
    if not math.isfinite(degrees):
        return None
    return -degrees if str(ref).strip("\0 ").upper() == negative else degrees


def read_info(path: Path) -> PhotoInfo:
    with Image.open(path) as image:
        exif = image.getexif()
        size = ImageOps.exif_transpose(image).size
    details, gps = exif.get_ifd(_EXIF_IFD), exif.get_ifd(_GPS_IFD)

    focal_35mm = float(details.get(_FOCAL_35MM) or 0)
    taken = str(details.get(_TAKEN) or "")[:10].replace(":", "-")
    lat, lon = _degrees(gps.get(2), gps.get(1), "S"), _degrees(gps.get(4), gps.get(3), "W")
    if lat is None or lon is None or (lat == 0 and lon == 0):  # some phones write 0, 0
        lat = lon = None
    return PhotoInfo(
        name=path.name,
        size=size,
        focal_px=focal_from_35mm(focal_35mm, size) if focal_35mm > 0 else None,
        camera_model=str(exif.get(_MODEL) or "").strip("\0 ") or None,
        taken_on=taken if len(taken) == 10 and taken[:4] > "1990" else None,
        lat=lat,
        lon=lon,
    )


def sharpness(image: np.ndarray) -> float:
    """Variance of the Laplacian at a fixed size. Only comparable within one photo set."""
    gray = Image.fromarray(image).convert("L")
    gray.thumbnail((SHARPNESS_SIDE_PX, SHARPNESS_SIDE_PX))
    g = np.asarray(gray, dtype=np.float32)
    laplacian = g[:-2, 1:-1] + g[2:, 1:-1] + g[1:-1, :-2] + g[1:-1, 2:] - 4 * g[1:-1, 1:-1]
    return float(laplacian.var())


def find_blurred(scores: dict[str, float], keep: Collection[str] = ()) -> list[str]:
    """Names of photos far less sharp than the set's median.

    Photos in `keep` stay: a person marked points in them, so they are usable.
    """
    if not scores:
        return []
    limit = MIN_RELATIVE_SHARPNESS * float(np.median(list(scores.values())))
    return [name for name, score in scores.items() if score < limit and name not in keep]

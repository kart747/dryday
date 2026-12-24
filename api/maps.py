"""Find the map bundles on disk and pick the nearest one."""

from __future__ import annotations

import logging
import math
from pathlib import Path

from core.types import MapBundle, MapInfo

log = logging.getLogger("uvicorn.error")  # the logger uvicorn prints


def load_maps(maps_dir: Path) -> dict[str, MapBundle]:
    """The newest version of each map that loads, by map id.

    A map that does not load is left out, never shown as a street without drains. An older
    version is used only while nobody has confirmed the newer one. If a confirmed version is
    damaged, the older one may lack its drains, so the whole map is left out.
    """
    from mapping.bundle import load_bundle, parse_bundle_path

    versions = []
    for folder in Path(maps_dir).glob("*/v*"):
        try:
            versions.append((*parse_bundle_path(folder), folder))
        except (ValueError, OSError, RuntimeError) as error:  # RuntimeError is a looping link
            log.warning("Skipped %s: %s", folder, error)

    bundles: dict[str, MapBundle] = {}
    settled = set()
    for map_id, _, folder in sorted(versions, reverse=True):
        if map_id in settled:
            continue
        if (folder / "hazards.json").exists():
            settled.add(map_id)
        try:
            bundles[map_id] = load_bundle(folder)
        except Exception as error:  # one bad map must not stop the others
            log.warning("Map %s did not load: %s", folder, error)
    return dict(sorted(bundles.items()))


def in_range(degrees: float | None, limit: float) -> bool:
    return degrees is not None and abs(degrees) <= limit  # False for NaN


def nearest(maps: list[MapInfo], lat: float, lon: float) -> MapInfo | None:
    """The closest map by great-circle distance. Maps without usable GPS are skipped."""

    def separation(info: MapInfo) -> float:
        a, b = math.radians(lat), math.radians(info.lat)
        dlon = math.radians(info.lon - lon)
        return math.sin((b - a) / 2) ** 2 + math.cos(a) * math.cos(b) * math.sin(dlon / 2) ** 2

    placed = [m for m in maps if in_range(m.lat, 90) and in_range(m.lon, 180)]
    return min(placed, key=separation, default=None)

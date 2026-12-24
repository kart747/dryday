"""Find the map bundles on disk and pick the nearest one."""

from __future__ import annotations

import logging
import math
from pathlib import Path

from core.types import MapBundle, MapInfo

log = logging.getLogger("uvicorn.error")  # the logger uvicorn prints


def load_maps(maps_dir: Path) -> dict[str, MapBundle]:
    """The newest version of each map that loads, by map id.

    A map that does not load is left out, never shown as a street without drains.
    """
    from mapping.bundle import load_bundle, parse_bundle_path

    versions = []
    for folder in Path(maps_dir).glob("*/v*"):
        try:
            versions.append((*parse_bundle_path(folder), folder))
        except ValueError as error:
            log.warning("Skipped %s: %s", folder, error)

    bundles: dict[str, MapBundle] = {}
    for map_id, _, folder in sorted(versions, reverse=True):
        if map_id in bundles:
            continue
        try:
            bundles[map_id] = load_bundle(folder)
        except Exception as error:  # one bad map must not stop the others
            log.warning("Map %s did not load: %s", folder, error)
    return dict(sorted(bundles.items()))


def nearest(maps: list[MapInfo], lat: float, lon: float) -> MapInfo | None:
    """The closest map by great-circle distance. Maps without GPS are skipped."""

    def separation(info: MapInfo) -> float:
        a, b = math.radians(lat), math.radians(info.lat)
        dlon = math.radians(info.lon - lon)
        return math.sin((b - a) / 2) ** 2 + math.cos(a) * math.cos(b) * math.sin(dlon / 2) ** 2

    placed = [m for m in maps if m.lat is not None and m.lon is not None]
    return min(placed, key=separation, default=None)

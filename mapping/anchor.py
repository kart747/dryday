"""Put confirmed drain outlines on the road plane and write hazards.json.

uv run python -m mapping.anchor <drains.json> maps/<map_id>/v<n>

A person draws and confirms every outline (tools/review_drains.py). Nothing here finds,
changes or confirms a drain by itself.
"""

from __future__ import annotations

import argparse
import json
import os
from collections.abc import Callable
from datetime import date
from itertools import combinations
from pathlib import Path

import numpy as np
from pydantic import BaseModel, Field, field_validator

from core.types import Hazard
from mapping.bundle import parse_bundle_path
from mapping.marks import MarksError, pixel_ray

MAX_SPREAD_M = 0.15  # from PLAN.md: photos that disagree by more reject the drain
# Photos from one spot always agree, even when the drain is not at road level. Half a metre
# apart, a drain 0.35 m off the road shows up as more than 0.15 m of disagreement.
MIN_BASELINE_M = 0.5
MIN_AREA_M2 = 0.01  # 10 x 10 cm. Smaller is a slip of the mouse
EDGE_SAMPLES = 200

Log = Callable[[str], None]


class AnchorError(ValueError):
    """A drain cannot be placed on the road reliably."""


class PhotoOutline(BaseModel):
    """The drain's edge in one photo: corners in order, original photo pixels."""

    photo: str
    px: list[tuple[float, float]] = Field(min_length=3)


class ConfirmedDrain(BaseModel):
    """One entry of drains.json. `confirmed_by` and `confirmed_at` come from a person."""

    id: str = Field(min_length=1)
    type: str = "open_drain"
    landmark: str | None = None
    outlines: list[PhotoOutline]
    confirmed_by: str = Field(min_length=1)
    confirmed_at: str

    @field_validator("confirmed_at")
    @classmethod
    def _is_a_date(cls, value: str) -> str:
        return date.fromisoformat(value).isoformat()


def load_map(bundle_dir: Path):
    """The 3D map of a bundle that may not have hazards.json yet."""
    import pycolmap

    parse_bundle_path(bundle_dir)
    return pycolmap.Reconstruction(Path(bundle_dir) / "sfm")


def photos_in_map(rec) -> list[str]:
    """Only these photos can be outlined. Blurred and unmatched ones are not in the map."""
    return sorted(image.name for image in rec.images.values() if image.has_pose)


def cast_outline(image, px) -> np.ndarray:
    """(N, 3) corners in metres where the photo pixels hit the road plane, y = 0."""
    camera = image.camera
    centre = image.projection_center()
    corners = []
    for x, y in px:
        if not (0 <= x <= camera.width and 0 <= y <= camera.height):
            raise AnchorError(f"[{x:.0f}, {y:.0f}] is outside {image.name}")
        try:
            ray = pixel_ray(image, (x, y))
        except MarksError as error:
            raise AnchorError(str(error)) from error
        if centre[1] <= 0 or ray[1] >= -1e-6:
            raise AnchorError(f"[{x:.0f}, {y:.0f}] in {image.name} is not on the road")
        point = centre - ray * centre[1] / ray[1]
        point[1] = 0.0
        corners.append(point)
    return np.array(corners)


def _check_shape(corners: np.ndarray, photo: str) -> None:
    x, z = corners[:, 0], corners[:, 2]
    area = abs(np.dot(x, np.roll(z, -1)) - np.dot(z, np.roll(x, -1))) / 2
    points = corners[:, [0, 2]]
    n = len(points)

    def side(a, b, c):
        return np.sign((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]))

    for i, j in combinations(range(n), 2):
        if j - i in (1, n - 1):
            continue  # neighbouring edges share a corner
        a, b, c, d = points[i], points[(i + 1) % n], points[j], points[(j + 1) % n]
        if side(a, b, c) != side(a, b, d) and side(c, d, a) != side(c, d, b):
            raise AnchorError(f"the outline in {photo} crosses itself. Click the corners in order")
    if area < MIN_AREA_M2:
        raise AnchorError(f"the outline in {photo} covers only {area * 1e4:.0f} cm2 of road")


def outline_distance(a: np.ndarray, b: np.ndarray) -> float:
    """Largest gap between two outlines in metres (Hausdorff distance of their edges).

    People start at different corners and click different numbers of them, so corners
    cannot be compared one to one.
    """

    def one_way(p, q):
        steps = np.linspace(0, 1, EDGE_SAMPLES, endpoint=False)[:, None, None]
        samples = (p + steps * (np.roll(p, -1, axis=0) - p)).reshape(-1, 1, 3)
        edges = np.roll(q, -1, axis=0) - q
        length2 = np.maximum((edges**2).sum(1), 1e-18)
        along = np.clip(((samples - q) * edges).sum(2) / length2, 0, 1)
        gaps = np.linalg.norm(samples - (q + along[:, :, None] * edges), axis=2)
        return gaps.min(1).max()

    return float(max(one_way(a, b), one_way(b, a)))


def _metres_per_pixel(image, corners: np.ndarray) -> float:
    """How far a one-pixel slip moves the outline along the road."""
    centre = image.projection_center()
    distance2 = ((corners.mean(0) - centre) ** 2).sum()
    return distance2 / (centre[1] * image.camera.mean_focal_length())


def anchor_drain(rec, drain: ConfirmedDrain) -> Hazard:
    """Place one drain. Raises AnchorError if the photos cannot be trusted to agree.

    The outline comes from the photo with the sharpest view of that piece of road. The
    others check it, and the largest disagreement is stored as `anchor_spread_m`.
    """
    names = [outline.photo for outline in drain.outlines]
    if len(set(names)) != len(names):
        raise AnchorError("one photo has two outlines of this drain")
    images = {image.name: image for image in rec.images.values() if image.has_pose}
    missing = sorted(set(names) - images.keys())
    if missing:
        raise AnchorError(f"not in the map: {', '.join(missing)}. Outline it in other photos")
    if len(names) < 2:
        raise AnchorError("outline the drain in at least 2 photos")

    cast = {}
    for outline in drain.outlines:
        cast[outline.photo] = cast_outline(images[outline.photo], outline.px)
        _check_shape(cast[outline.photo], outline.photo)

    centres = [images[name].projection_center() for name in names]
    baseline = max(np.linalg.norm(a - b) for a, b in combinations(centres, 2))
    if baseline < MIN_BASELINE_M:
        raise AnchorError(
            f"the photos were taken only {baseline:.2f} m apart, so they cannot check each "
            f"other. Outline it in photos at least {MIN_BASELINE_M} m apart"
        )

    gaps = {(a, b): outline_distance(cast[a], cast[b]) for a, b in combinations(names, 2)}
    (a, b), spread = max(gaps.items(), key=lambda item: item[1])
    if spread > MAX_SPREAD_M:
        raise AnchorError(
            f"{a} and {b} disagree by {spread:.2f} m, limit {MAX_SPREAD_M} m. Check both "
            "outlines, and that the drain's edge is at road level"
        )

    best = min(names, key=lambda name: _metres_per_pixel(images[name], cast[name]))
    return Hazard(
        id=drain.id,
        type=drain.type,
        landmark=drain.landmark,
        outline_m=[tuple(round(float(v), 4) for v in corner) for corner in cast[best]],
        anchor_spread_m=round(spread, 4),
        source_photos=sorted(names),
        confirmed_by=drain.confirmed_by,
        confirmed_at=drain.confirmed_at,
    )


def anchor_drains(rec, drains: list[ConfirmedDrain]) -> list[Hazard]:
    """Place all drains, or raise with every problem listed.

    One bad drain stops the rest on purpose. Skipping it would make the app say "no mapped
    drain in this view" about a drain a person has confirmed.
    """
    if not drains:
        raise AnchorError("no drains given")
    ids = [drain.id for drain in drains]
    if len(set(ids)) != len(ids):
        repeated = sorted({i for i in ids if ids.count(i) > 1})
        raise AnchorError(f"drain ids are used twice: {repeated}")
    hazards, problems = [], []
    for drain in drains:
        try:
            hazards.append(anchor_drain(rec, drain))
        except AnchorError as error:
            problems.append(f"{drain.id}: {error}")
    if problems:
        raise AnchorError("no hazards.json written.\n" + "\n".join(problems))
    return hazards


def write_hazards(
    drains_path: Path, bundle_dir: Path, replace: bool = False, log: Log = print
) -> Path:
    """drains.json in, hazards.json in the map bundle out."""
    out = Path(bundle_dir) / "hazards.json"
    if out.exists() and not replace:
        raise FileExistsError(f"{out} exists. Pass replace=True (--replace) to write it again")
    drains = [ConfirmedDrain.model_validate(d) for d in json.loads(Path(drains_path).read_text())]
    hazards = anchor_drains(load_map(bundle_dir), drains)

    # Write next to the target and rename, so a crash never leaves half a file.
    partial = out.with_name(".hazards.json.partial")
    partial.write_text(json.dumps([hazard.model_dump() for hazard in hazards], indent=2) + "\n")
    os.replace(partial, out)
    for hazard in hazards:
        log(f"{hazard.id}: photos agree within {hazard.anchor_spread_m:.2f} m")
    log(f"wrote {out}")
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description="Write hazards.json from confirmed outlines")
    parser.add_argument("drains", type=Path, help="drains.json from tools/review_drains.py")
    parser.add_argument("bundle_dir", type=Path, help="maps/<map_id>/v<n>")
    parser.add_argument("--replace", action="store_true", help="overwrite hazards.json")
    args = parser.parse_args()
    write_hazards(args.drains, args.bundle_dir, args.replace)


if __name__ == "__main__":
    main()

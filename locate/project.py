"""Draw mapped drains on the photo and put their position into words. No model, no GPU.

Call these only after the safety gate passed. Poses are map to camera, as in core/geometry.py.
The principal point is the photo centre.
"""

from __future__ import annotations

import math

import numpy as np

from core.geometry import project_points
from core.types import Hazard, HazardView

NEARBY_M = 5.0
WATER_M = 0.5  # the danger zone covers the drain at road level and seen through this much water
NEAR_M = 0.1  # anything closer to the camera plane counts as behind the camera
CIRCLE = 16  # corners used to round off the grown danger zone


def _depth(points: np.ndarray, rotation, translation) -> np.ndarray:
    return points @ rotation[2] + translation[2]


def _clip(points: np.ndarray, inside: np.ndarray) -> np.ndarray:
    """Cut a polygon along the line where `inside` (one signed value per corner) is 0."""
    out = []
    for i in range(len(points)):
        a, b, da, db = points[i - 1], points[i], inside[i - 1], inside[i]
        if (da >= 0) != (db >= 0):
            out.append(a + (b - a) * da / (da - db))
        if db >= 0:
            out.append(b)
    return np.array(out).reshape(-1, points.shape[1])


def _clip_to_photo(px: np.ndarray, image_size: tuple[int, int]) -> np.ndarray:
    for axis, limit in enumerate(image_size):
        px = _clip(px, px[:, axis])
        px = _clip(px, limit - px[:, axis])
    return px


def _area(polygon: np.ndarray) -> float:
    if len(polygon) < 3:
        return 0.0
    x, y = (polygon - polygon[0]).T
    return abs(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1))) / 2


def _convex_hull(points: np.ndarray) -> np.ndarray:
    points = np.unique(points, axis=0)

    def half(ordered):
        chain = []
        for p in ordered:
            while len(chain) > 1:
                (ax, ay), (bx, by) = chain[-1] - chain[-2], p - chain[-2]
                if ax * by - ay * bx > 0:
                    break
                chain.pop()
            chain.append(p)
        return chain[:-1]

    return np.array(half(points) + half(points[::-1]))


def _danger_zone(outline: np.ndarray, margin_m: float, project, depth) -> np.ndarray:
    """The outline grown by `margin_m`, from the road up to WATER_M, as one convex shape.

    A bent drain also gets the road inside its bend. That warns too much, never too little.
    """
    angles = 2 * np.pi * np.arange(CIRCLE) / CIRCLE
    # Slightly larger, so that the 16 straight sides stay outside the true circle.
    radius = margin_m / math.cos(math.pi / CIRCLE)
    ring = radius * np.column_stack([np.cos(angles), np.zeros(CIRCLE), np.sin(angles)])
    base = (outline[:, None] + ring).reshape(-1, 3)
    points = np.vstack([base, base + [0, WATER_M, 0]])

    inside = depth(points) - NEAR_M
    front, back = points[inside >= 0], points[inside < 0]
    if len(back):  # add the places where the shape crosses the plane in front of the camera
        da, db = inside[inside >= 0][:, None, None], inside[inside < 0][None, :, None]
        crossings = front[:, None] + (back[None] - front[:, None]) * da / (da - db)
        front = np.vstack([front, crossings.reshape(-1, 3)])
    return _convex_hull(project(front))


def _nearest(outline: np.ndarray, spot: np.ndarray) -> np.ndarray:
    """From a spot on the road to the drain's nearest edge, as (x, z). Zero inside the drain."""
    a = outline[:, [0, 2]] - spot
    edge = np.roll(a, -1, axis=0) - a
    along = -(a * edge).sum(1) / np.maximum((edge**2).sum(1), 1e-18)
    closest = a + np.clip(along, 0, 1)[:, None] * edge
    b = a + edge
    crosses = (a[:, 1] > 0) != (b[:, 1] > 0)  # a ray along +x, to test if the spot is inside
    x = a[crosses, 0] - a[crosses, 1] * edge[crosses, 0] / edge[crosses, 1]
    if (x > 0).sum() % 2:
        return np.zeros(2)
    return closest[np.linalg.norm(closest, axis=1).argmin()]


def _where(offset: np.ndarray, rotation: np.ndarray) -> tuple[bool, str]:
    """Words for a road offset (x, z) from the camera, and whether it is ahead."""
    if not offset.any():
        return False, "where you are standing"
    forward = rotation[2]
    if np.hypot(forward[0], forward[2]) < 0.2:  # looking almost straight down or up
        forward = rotation[1] * np.sign(forward[1])
    ahead = offset @ forward[[0, 2]]
    right = offset @ [-forward[2], forward[0]]
    angle = math.degrees(math.atan2(right, ahead))
    side = "on your right" if angle > 0 else "on your left"
    if abs(angle) < 60:
        return True, "ahead" if abs(angle) < 10 else f"ahead, {side}"
    if abs(angle) <= 120:
        return False, side
    return False, "behind you" if abs(angle) > 170 else f"behind you, {side}"


def _sentence(hazard: Hazard, offset: np.ndarray, rotation: np.ndarray) -> str:
    """Such as "About 3 m ahead, on your left, near the blue shutter"."""
    distance = math.floor(np.linalg.norm(offset) * 2) / 2  # rounded down: never sound further
    ahead, where = _where(offset, rotation)
    if not offset.any():
        text = f"Right {where}"
    else:
        text = f"About {distance:g} m" if distance >= 1 else "Less than 1 m"
        text += f" {where}" if ahead else f" away, {where}"
    return f"{text}, near the {hazard.landmark}" if hazard.landmark else text


def _camera_spot(rotation: np.ndarray, translation: np.ndarray) -> np.ndarray:
    return (-rotation.T @ translation)[[0, 2]]


def project_hazards(
    hazards: list[Hazard],
    rotation,
    translation,
    focal_px: float,
    image_size: tuple[int, int],
    uncertainty_m: float,
) -> list[HazardView]:
    """The drains whose outline is at least partly in the photo.

    `outline_px` has the corners of `outline_m` in the same order, also those outside the photo.
    It is cut only where corners are behind the camera. The danger zone ends at the photo's edge.
    """
    rotation, translation = np.asarray(rotation, float), np.asarray(translation, float)
    centre = (image_size[0] / 2, image_size[1] / 2)

    def project(points):
        return project_points(points, rotation, translation, focal_px, centre)

    def depth(points):
        return _depth(points, rotation, translation)

    views = []
    for hazard in hazards:
        outline = np.array(hazard.outline_m, float)
        front = _clip(outline, depth(outline) - NEAR_M)
        if len(front) < 3:
            continue
        # _clip starts at the first corner it keeps, so an uncut outline keeps its order.
        outline_px = project(front)
        if _area(_clip_to_photo(outline_px, image_size)) == 0:
            continue
        margin = uncertainty_m + hazard.anchor_spread_m
        zone = _clip_to_photo(_danger_zone(outline, margin, project, depth), image_size).round(1)
        zone = zone[(zone != np.roll(zone, 1, axis=0)).any(1)]  # rounding can repeat a corner
        offset = _nearest(outline, _camera_spot(rotation, translation))
        views.append(
            HazardView(
                id=hazard.id,
                outline_px=outline_px.round(1).tolist(),
                danger_zone_px=zone.tolist(),
                direction=_sentence(hazard, offset, rotation),
            )
        )
    return views


def nearby_hazards(
    hazards: list[Hazard],
    rotation,
    translation,
    focal_px: float,
    image_size: tuple[int, int],
    uncertainty_m: float,
) -> list[dict]:
    """Drains close to the person that the photo does not fully show, nearest first."""
    rotation, translation = np.asarray(rotation, float), np.asarray(translation, float)
    centre = (image_size[0] / 2, image_size[1] / 2)
    near = []
    for hazard in hazards:
        outline = np.array(hazard.outline_m, float)
        if (_depth(outline, rotation, translation) >= NEAR_M).all():
            px = project_points(outline, rotation, translation, focal_px, centre)
            if ((px >= 0) & (px <= image_size)).all():
                continue
        offset = _nearest(outline, _camera_spot(rotation, translation))
        distance = float(np.linalg.norm(offset))
        if distance <= NEARBY_M + uncertainty_m:
            near.append(
                {
                    "id": hazard.id,
                    "distance_m": round(distance, 1),
                    "direction": _where(offset, rotation)[1],
                }
            )
    return sorted(near, key=lambda item: item["distance_m"])

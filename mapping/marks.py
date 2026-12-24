"""marks.json: the hand-made points that set the map's scale and road plane."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from pydantic import BaseModel, Field

MIN_RAY_ANGLE_DEG = 1.5  # below this the depth of a marked spot is mostly noise
MAX_CLICK_ERROR = 0.01  # of the photo's long side, about 10 px at 1024
MIN_ROAD_SPOTS = 3
MIN_ROAD_SPREAD = 0.05  # second widest direction over the widest. 0 is a straight line
MAX_ROAD_RESIDUAL_M = 0.10  # RMS distance of the road spots from the fitted plane
CAMERA_HEIGHT_M = (0.5, 3.0)  # a person holding a phone, with room for a raised arm


class MarksError(ValueError):
    """marks.json cannot give a trustworthy scale or road plane."""


class Mark(BaseModel):
    photo: str
    px: tuple[float, float]


class Scale(BaseModel):
    distance_m: float = Field(gt=0, allow_inf_nan=False)
    a: list[Mark] = Field(min_length=2)
    b: list[Mark] = Field(min_length=2)


class Marks(BaseModel):
    scale: Scale
    road_points: list[list[Mark]] = Field(min_length=MIN_ROAD_SPOTS)

    def photos(self) -> set[str]:
        spots = [self.scale.a, self.scale.b, *self.road_points]
        return {mark.photo for spot in spots for mark in spot}


@dataclass(frozen=True)
class RoadFrame:
    """Old map to metres: x_new = scale * rotation @ x_old + translation."""

    scale: float
    rotation: np.ndarray
    translation: np.ndarray
    road_residual_m: float
    road_spots: int

    def apply(self, points: np.ndarray) -> np.ndarray:
        return self.scale * np.asarray(points) @ self.rotation.T + self.translation


def read_marks(path: Path, sizes: dict[str, tuple[int, int]]) -> Marks:
    """Read and check marks.json. `sizes` has (width, height) for every photo in the folder."""
    marks = Marks.model_validate(json.loads(Path(path).read_text()))
    for spot in [marks.scale.a, marks.scale.b, *marks.road_points]:
        for mark in spot:
            if mark.photo not in sizes:
                raise MarksError(f"marks.json names {mark.photo}, which is not in the folder")
            (x, y), (width, height) = mark.px, sizes[mark.photo]
            if not (0 <= x <= width and 0 <= y <= height):
                raise MarksError(f"mark {mark.px} is outside {mark.photo} ({width} x {height})")
    return marks


def pixel_ray(image, px) -> np.ndarray:
    """Unit direction from the camera through a photo pixel, in map axes."""
    xy = image.camera.cam_from_img(np.asarray(px, float))
    if xy is None:  # the lens model cannot be undone this far from the centre
        raise MarksError(f"{list(px)} is too close to the edge of {image.name} to be used")
    ray = image.cam_from_world().rotation.matrix().T @ np.array([*xy, 1.0])
    return ray / np.linalg.norm(ray)


def triangulate(rec, observations: list[tuple[str, tuple[float, float]]]) -> np.ndarray:
    """3D position of one spot seen in 2 or more photos, in the map's own units.

    Raises MarksError if the photos cannot give a reliable position. A disagreeing
    click is an error and never dropped silently: it may be the correct one.
    """
    images = {image.name: image for image in rec.images.values() if image.has_pose}
    seen = [(images[name], np.array(px, float)) for name, px in observations if name in images]
    if len({image.name for image, _ in seen}) < 2:
        names = sorted({name for name, _ in observations})
        raise MarksError(f"spot needs 2 different photos that are in the map, marked in {names}")

    centres, rays = [], []
    for image, px in seen:
        centres.append(image.projection_center())
        rays.append(pixel_ray(image, px))
    centres, rays = np.array(centres), np.array(rays)

    cosines = np.clip(rays @ rays.T, -1, 1)
    angle = np.degrees(np.arccos(cosines.min()))
    if angle < MIN_RAY_ANGLE_DEG:
        raise MarksError(
            f"photos {[i.name for i, _ in seen]} see the spot from almost the same direction "
            f"({angle:.1f} degrees apart). Mark it in photos taken further apart"
        )

    # Closest point to all rays. Dividing by the distance makes it minimise the angle
    # error, so a near and a far photo count fairly.
    across = np.eye(3) - rays[:, :, None] * rays[:, None, :]
    weights = np.ones(len(rays))
    for _ in range(10):
        a = (weights[:, None, None] * across).sum(0)
        b = (weights[:, None, None] * across @ centres[:, :, None]).sum(0)[:, 0]
        point = np.linalg.solve(a, b)
        weights = 1 / np.maximum(((point - centres) ** 2).sum(1), 1e-12)

    for image, px in seen:
        projected = image.project_point(point)  # None when behind the camera
        limit = MAX_CLICK_ERROR * max(image.camera.width, image.camera.height)
        if projected is None or np.linalg.norm(projected - px) > limit:
            off = "behind the camera" if projected is None else (
                f"{np.linalg.norm(projected - px):.0f} px off, limit {limit:.0f}"
            )
            raise MarksError(
                f"marks disagree about one spot: {image.name} at {px.tolist()} is {off}. "
                f"Check it is the same spot in {[i.name for i, _ in seen]}"
            )
    return point


def _triangulate_mark(rec, spot: list[Mark]) -> np.ndarray:
    return triangulate(rec, [(mark.photo, mark.px) for mark in spot])


def road_frame(rec, marks: Marks) -> RoadFrame:
    """Metres, road at y = 0, y up, right-handed. +z runs along the walk through the lane."""
    end_a, end_b = _triangulate_mark(rec, marks.scale.a), _triangulate_mark(rec, marks.scale.b)
    length = np.linalg.norm(end_a - end_b)
    if length < 1e-9:
        raise MarksError("both ends of the tape are at the same place")
    scale = marks.scale.distance_m / length

    road, problems = [], []
    for spot in marks.road_points:
        try:
            road.append(_triangulate_mark(rec, spot))
        except MarksError as error:
            problems.append(str(error))
    if len(road) < MIN_ROAD_SPOTS:
        raise MarksError(f"only {len(road)} usable road spots, need {MIN_ROAD_SPOTS}: {problems}")
    road = np.array(road)

    centre = road.mean(0)
    _, spread, axes = np.linalg.svd(road - centre, full_matrices=False)
    if spread[1] < MIN_ROAD_SPREAD * spread[0]:
        raise MarksError("road spots are almost in a line. Mark spots on both sides of the lane")
    residual = float(scale * np.sqrt(np.mean(((road - centre) @ axes[2]) ** 2)))
    if residual > MAX_ROAD_RESIDUAL_M:
        raise MarksError(
            f"road spots are {residual:.2f} m off a flat road, limit {MAX_ROAD_RESIDUAL_M} m"
        )

    cameras = np.array([i.projection_center() for i in rec.images.values() if i.has_pose])
    up = axes[2]
    if np.median((cameras - centre) @ up) < 0:
        up = -up

    # Walking direction: the widest spread of the cameras, seen from above.
    flat = cameras - cameras.mean(0)
    flat = flat - np.outer(flat @ up, up)
    ordered = [i for i in sorted(rec.images.values(), key=lambda i: i.name) if i.has_pose]
    walk = np.linalg.svd(flat, full_matrices=False)[2][0]
    walk = walk - (walk @ up) * up
    walk /= np.linalg.norm(walk)
    if (ordered[-1].projection_center() - ordered[0].projection_center()) @ walk < 0:
        walk = -walk
    rotation = np.array([np.cross(up, walk), up, walk])

    # Origin on the road, below the first photo.
    start = ordered[0].projection_center()
    origin = start - ((start - centre) @ up) * up
    frame = RoadFrame(scale, rotation, -scale * rotation @ origin, residual, len(road))

    height = float(np.median(frame.apply(cameras)[:, 1]))
    if not CAMERA_HEIGHT_M[0] <= height <= CAMERA_HEIGHT_M[1]:
        raise MarksError(
            f"the photos would be {height:.2f} m above the road, expected "
            f"{CAMERA_HEIGHT_M[0]} to {CAMERA_HEIGHT_M[1]} m. Check the tape distance and marks"
        )
    return frame

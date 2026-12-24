"""The data shapes from CONTRACT.md. Plain data only, never import a model here.

Pydantic models are the JSON shapes. Dataclasses hold arrays and stay in memory.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

import numpy as np
from pydantic import BaseModel, Field

# Exact wording from CONTRACT.md. Never show any of these in green.
MESSAGE_DRAIN = "Open drain here. Don't step here."
MESSAGE_NO_DRAIN = "No mapped drain in this view. This does not mean it is safe."
MESSAGE_NEARBY = "Open drain near you, outside this photo. Don't walk through the water."
MESSAGE_REFUSED = "Can't locate this street. Don't walk through the water."

PointPx = tuple[float, float]
PointM = tuple[float, float, float]


class MapRef(BaseModel):
    """The map a result came from."""

    id: str
    version: int
    captured_on: str


class MapInfo(MapRef):
    """One entry of `GET /v1/maps`. lat and lon are None if the map has no GPS."""

    lat: float | None = None
    lon: float | None = None


class Hazard(BaseModel):
    """One confirmed drain in `hazards.json`. Metres, road plane at y = 0."""

    id: str
    type: str
    landmark: str | None = None
    outline_m: list[PointM] = Field(min_length=3)
    anchor_spread_m: float
    source_photos: list[str]
    confirmed_by: str
    confirmed_at: str


class HazardView(BaseModel):
    """One drain drawn on the user's photo, in original photo pixels."""

    id: str
    outline_px: list[PointPx]
    danger_zone_px: list[PointPx]
    direction: str


class Quality(BaseModel):
    """What the safety gate looks at. None means it was never computed.

    inliers, inlier_ratio and cells count each query keypoint once.
    """

    inliers: int | None = None
    inlier_ratio: float | None = None
    cells: int | None = None
    uncertainty_m: float | None = None
    camera_height_m: float | None = None


class Timing(BaseModel):
    mask: float = 0
    match: float = 0
    pose: float = 0


class LocalizeResult(BaseModel):
    status: Literal["located", "refused"]
    result_id: str | None = None
    reason: str | None = None
    map: MapRef | None = None
    hazards: list[HazardView] = Field(default_factory=list)
    nearby_hazards: list[dict] = Field(default_factory=list)
    quality: Quality | None = None
    message: str
    timing_ms: Timing | None = None


@dataclass(frozen=True)
class GateDecision:
    """Pass, or refuse with one reason code per failed check."""

    passed: bool
    reasons: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class Features:
    """Local features of one photo.

    keypoints:   (N, 2) float32, x then y, in original photo pixels. The top-left
                 corner of the photo is (0, 0) and the centre of the first pixel is
                 (0.5, 0.5). This is COLMAP's convention, so no shift is needed.
    descriptors: (N, D) float32
    image_size:  (width, height) of the original photo. Matching needs it, so save
                 it next to the keypoints in features.h5.
    """

    keypoints: np.ndarray
    descriptors: np.ndarray
    image_size: tuple[int, int]

    def __len__(self) -> int:
        return len(self.keypoints)


@dataclass(frozen=True)
class MapBundle:
    """One loaded `maps/<map_id>/v<n>/` folder. Read-only at runtime."""

    info: MapInfo
    path: Path
    hazards: list[Hazard]
    features: dict[str, Features]  # by photo name, same keypoint order as sfm points2D
    reconstruction: Any  # pycolmap.Reconstruction. Any keeps core/ free of pycolmap

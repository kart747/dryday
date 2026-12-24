"""Decide if an answer was right, and tune the safety gate. No models here."""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from itertools import product

import numpy as np

from core.types import Hazard, HazardView, LocalizeResult, Quality
from eval.splits import OTHER_STREET, TestPhoto
from mapping.anchor import outline_distance

WRONG_M = 0.5  # a marker further off than this is wrong. Same as the gate's uncertainty limit


class ScoreError(ValueError):
    """An answer cannot be scored."""


@dataclass(frozen=True)
class Limits:
    """The gate's limits. The defaults are the start values in CONTRACT.md."""

    inliers: int = 30
    inlier_ratio: float = 0.25
    cells: int = 4
    uncertainty_m: float = 0.5

    def allow(self, quality: Quality) -> bool:
        """Missing or NaN values never pass."""
        return self.allow_matches(quality) and _at_most(quality.uncertainty_m, self.uncertainty_m)

    def allow_matches(self, quality: Quality) -> bool:
        """Only the checks that a flat warp has too."""
        return (
            _at_least(quality.inliers, self.inliers)
            and _at_least(quality.inlier_ratio, self.inlier_ratio)
            and _at_least(quality.cells, self.cells)
        )


def _at_least(value, limit) -> bool:
    return value is not None and value >= limit


def _at_most(value, limit) -> bool:
    return value is not None and value <= limit


# Only the start values or stricter. A few dozen photos cannot show that a looser gate is safe.
# The camera height range is physical, so it is not tuned.
TUNING_STEPS = {
    "inliers": (30, 40, 50, 75, 100, 150),
    "inlier_ratio": (0.25, 0.3, 0.35, 0.4, 0.5, 0.6),
    "cells": (4, 5, 6, 8),
    "uncertainty_m": (0.5, 0.4, 0.3, 0.2, 0.1),
}


@dataclass(frozen=True)
class Outcome:
    """One photo's answer next to the truth."""

    photo: str
    set: str
    located: bool
    seconds: float
    reason: str | None = None
    quality: Quality = field(default_factory=Quality)
    errors_m: dict[str, float] = field(default_factory=dict)  # by drain. inf: not on the road
    wrong: str | None = None  # why a located answer is wrong

    def as_json(self) -> dict:
        errors = {k: round(v, 3) if math.isfinite(v) else None for k, v in self.errors_m.items()}
        return asdict(self) | {"quality": self.quality.model_dump(), "errors_m": errors}


def _apply(h: np.ndarray, points: np.ndarray) -> np.ndarray:
    return np.column_stack([points, np.ones(len(points))]) @ h.T


def _road_to_photo(road: np.ndarray, px: np.ndarray) -> np.ndarray:
    """3x3 matrix from road metres (x, z) to pixels, positive in front of the camera."""

    def normaliser(p):
        centre = p.mean(0)
        scale = math.sqrt(2) / max(np.linalg.norm(p - centre, axis=1).mean(), 1e-12)
        return np.array([[scale, 0, -scale * centre[0]], [0, scale, -scale * centre[1]], [0, 0, 1]])

    to_a, to_b = normaliser(road), normaliser(px)
    rows = []
    for (x, z, _), (u, v, _) in zip(_apply(to_a, road), _apply(to_b, px), strict=True):
        rows.append([x, z, 1, 0, 0, 0, -u * x, -u * z, -u])
        rows.append([0, 0, 0, x, z, 1, -v * x, -v * z, -v])
    _, sizes, vectors = np.linalg.svd(np.array(rows))
    if len(road) < 4 or sizes[7] < 1e-6 * sizes[0]:
        raise ScoreError("needs a drain with 4 corners, no 3 of them in a line")
    h = np.linalg.inv(to_b) @ vectors[-1].reshape(3, 3) @ to_a
    return h if _apply(h, road)[:, 2].sum() > 0 else -h


def marker_errors(
    views: list[HazardView], hazards: dict[str, Hazard], truth: dict[str, list]
) -> dict[str, float]:
    """Metres on the road between each drain's marker and its true outline.

    The app returns no camera position, but `outline_m` and `outline_px` are the same corners,
    so they give the road plane as the app saw it. The true outline is cast through that.
    On synthetic cameras this is within about 20% of the error from the true camera up to 0.5 m.
    """
    pairs = []
    for view in views:
        road = np.array(hazards[view.id].outline_m)[:, [0, 2]]
        if len(road) != len(view.outline_px):  # partly behind the camera the app found
            return {v.id: math.inf for v in views if v.id in truth}
        pairs.append((road, np.array(view.outline_px, float)))
    from_photo = np.linalg.inv(_road_to_photo(*(np.vstack(side) for side in zip(*pairs))))

    errors = {}
    for view in views:
        if view.id not in truth:
            continue
        cast = _apply(from_photo, np.array(truth[view.id], float))
        if (cast[:, 2] <= 0).any():  # above the horizon
            errors[view.id] = math.inf
            continue
        x, z = (cast[:, :2] / cast[:, 2:]).T
        errors[view.id] = outline_distance(
            np.column_stack([x, np.zeros(len(x)), z]), np.array(hazards[view.id].outline_m)
        )
    return errors


def check_hazards(hazards: list[Hazard]) -> None:
    """Find a drain that cannot be scored before the photos run, not after."""
    for hazard in hazards:
        corners = np.array(hazard.outline_m)[:, [0, 2]]
        try:
            _road_to_photo(corners, corners)
        except ScoreError as error:
            raise ScoreError(f"{hazard.id}: {error}") from error


def judge(
    photo: TestPhoto, result: LocalizeResult, hazards: list[Hazard], seconds: float
) -> Outcome:
    """Compare one answer with the truth."""
    common = {
        "photo": photo.photo,
        "set": photo.set,
        "seconds": round(seconds, 3),
        "quality": result.quality or Quality(),
    }
    if result.status == "refused":
        return Outcome(located=False, reason=result.reason, **common)

    shown = {view.id for view in result.hazards}
    # The field arrives in core/types.py with task 9. Until then nobody is warned.
    warned = {near.id for near in getattr(result, "nearby_hazards", [])}
    errors = {}
    if photo.set == OTHER_STREET:
        wrong = "accepted a street that is not in the map"
    else:
        if shown & photo.drains.keys():
            errors = marker_errors(result.hazards, {h.id: h for h in hazards}, photo.drains)
        if photo.drains.keys() - shown:
            wrong = "said nothing about a drain in view"
        elif set(photo.nearby_drains) - shown - warned:
            wrong = "said nothing about a drain just outside the photo"
        elif shown - photo.drains.keys():
            wrong = "marked a drain that is not in view"
        elif max(errors.values(), default=0) > WRONG_M:
            wrong = f"marker more than {WRONG_M} m off"
        else:
            wrong = None
    return Outcome(located=True, errors_m=errors, wrong=wrong, **common)


def tune(outcomes: list[Outcome]) -> Limits:
    """The limits with the fewest wrong answers, then the most right ones, then the loosest."""
    located = [o for o in outcomes if o.located]

    def cost(steps):
        limits = Limits(**{name: TUNING_STEPS[name][i] for name, i in zip(TUNING_STEPS, steps)})
        kept = [o for o in located if limits.allow(o.quality)]
        wrong = sum(o.wrong is not None for o in kept)
        return (wrong, wrong - len(kept), sum(steps)), limits

    choices = product(*(range(len(values)) for values in TUNING_STEPS.values()))
    return min((cost(steps) for steps in choices), key=lambda item: item[0])[1]


def apply_limits(outcome: Outcome, allowed: bool) -> Outcome:
    """What the user would have seen with a stricter gate."""
    if not outcome.located or allowed:
        return outcome
    return Outcome(
        outcome.photo,
        outcome.set,
        located=False,
        seconds=outcome.seconds,
        reason="tuned_gate",
        quality=outcome.quality,
    )


@dataclass(frozen=True)
class Summary:
    """The four numbers from PLAN.md, with the counts behind them."""

    photos: int
    in_lane: int
    located: int  # of in_lane
    wrong: int  # of all photos
    median_error_m: float | None
    worst_error_m: float | None
    seconds: float


def summarise(outcomes: list[Outcome]) -> Summary:
    in_lane = [o for o in outcomes if o.set != OTHER_STREET]
    errors = [error for o in outcomes for error in o.errors_m.values()]
    return Summary(
        photos=len(outcomes),
        in_lane=len(in_lane),
        located=sum(o.located for o in in_lane),
        wrong=sum(o.wrong is not None for o in outcomes),
        median_error_m=float(np.median(errors)) if errors else None,
        worst_error_m=max(errors) if errors else None,
        seconds=float(np.median([o.seconds for o in outcomes])),
    )

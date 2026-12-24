import math
from dataclasses import asdict

import numpy as np
import pytest

from core.gate import evaluate
from core.types import LocalizeResult, Quality
from eval.score import (
    TUNING_STEPS,
    Limits,
    Outcome,
    ScoreError,
    check_hazards,
    judge,
    marker_errors,
    summarise,
    tune,
)
from eval.splits import TestPhoto
from tests.eval.conftest import DRAIN, view
from tests.mapping.conftest import look

GOOD = {"inliers": 200, "inlier_ratio": 0.7, "cells": 9, "uncertainty_m": 0.1, "camera_height_m": 1.5}


def truth(query, i=0, **changes):
    return TestPhoto.model_validate({
        "photo": query.names[i], "set": "tarp", "scene": "s", "marked_by": "synthetic",
        "nearby_drains": [],
        "drains": {"synthetic-01": view(query, i).outline_px},
    } | changes)


def located(*views):
    return LocalizeResult(status="located", hazards=views, quality=Quality(**GOOD), message="")


@pytest.mark.parametrize("off", [0, 0.1, 0.4, 0.8])
def test_error_is_in_metres_on_the_road(query, hazard, off):
    """The app is right about its position, and the true drain is `off` metres away."""
    true_px = view(query, 0, DRAIN + [off, 0, 0]).outline_px
    errors = marker_errors([view(query, 0)], {hazard.id: hazard}, {hazard.id: true_px})
    assert errors[hazard.id] == pytest.approx(off, abs=1e-3)


def test_error_with_a_wrong_camera_position(query, hazard):
    """The app thinks it stands 0.4 m to the side, so the marker is 0.4 m off."""
    shown = view(query, 0)
    query.centres[0] = query.centres[0] + [0.4, 0, 0]
    errors = marker_errors([shown], {hazard.id: hazard}, {hazard.id: view(query, 0).outline_px})
    assert errors[hazard.id] == pytest.approx(0.4, abs=0.01)


def test_true_drain_above_the_horizon_is_infinitely_wrong(query, hazard):
    sky = [[100, 10], [200, 10], [200, 40], [100, 40]]
    errors = marker_errors([view(query, 0)], {hazard.id: hazard}, {hazard.id: sky})
    assert math.isinf(errors[hazard.id])


def test_clipped_marker_is_wrong(query, hazard):
    clipped = view(query, 0, DRAIN[:3])
    outcome = judge(truth(query), located(clipped), [hazard], 1.0)
    assert outcome.wrong == "marker more than 0.5 m off"
    assert outcome.as_json()["errors_m"] == {hazard.id: None}


@pytest.mark.parametrize("start", range(4))
def test_clipped_marker_that_still_has_four_corners_is_wrong(query, hazard, start):
    """The app thinks it stands over the drain, so the two near corners are behind it."""
    shown = truth(query)
    query.centres[0] = np.array([0.0, 1.5, 6.6])
    query.rotations[0] = look(query.centres[0], [0.0, 1.4, 12.0])
    near, far = DRAIN[:2], DRAIN[[3, 2]]
    cut = near + (far - near) * 0.5  # the drain's sides where the clip cuts them, z = 6.75
    corners = np.roll([cut[0], cut[1], DRAIN[2], DRAIN[3]], start, axis=0)
    outcome = judge(shown, located(view(query, 0, corners)), [hazard], 1.0)
    assert outcome.wrong == "marker more than 0.5 m off"


def test_drain_that_cannot_be_measured_is_found_early(hazard):
    check_hazards([hazard])
    in_line = [DRAIN[0], (DRAIN[0] + DRAIN[1]) / 2, DRAIN[1], DRAIN[2]]
    for corners in (DRAIN[:3], np.array(in_line)):
        bad = hazard.model_copy(update={"outline_m": corners.tolist()})
        with pytest.raises(ScoreError, match="4 corners"):
            check_hazards([bad])


def test_every_kind_of_wrong_answer(query, hazard):
    right = view(query, 0)
    far = view(query, 0, DRAIN + [0.7, 0, 0])
    street = truth(query, set="other_street", drains={})
    for photo, result, wrong in [
        (truth(query), located(right), None),
        (truth(query, drains={}), located(), None),
        (truth(query), located(far), "marker more than 0.5 m off"),
        (truth(query), located(), "said nothing about a drain in view"),
        (truth(query, drains={}), located(right), "marked a drain that is not in view"),
        (street, located(), "accepted a street that is not in the map"),
    ]:
        assert judge(photo, result, [hazard], 1.0).wrong == wrong


def test_drain_just_outside_the_photo_must_be_mentioned(query, hazard):
    photo = truth(query, drains={}, nearby_drains=[hazard.id])
    silent = "said nothing about a drain just outside the photo"
    assert judge(photo, located(), [hazard], 1.0).wrong == silent
    near = {"id": hazard.id, "distance_m": 1.8, "direction": "behind you, on your left"}
    warning = located().model_copy(update={"nearby_hazards": [near]})
    assert judge(photo, warning, [hazard], 1.0).wrong is None


def test_refusing_is_never_wrong(query, hazard):
    refused = LocalizeResult(status="refused", reason="too_few_cells", message="")
    outcome = judge(truth(query), refused, [hazard], 1.0)
    assert (outcome.located, outcome.wrong, outcome.reason) == (False, None, "too_few_cells")


def answer(wrong=None, set="tarp", **quality):
    return Outcome("p", set, True, 1.0, quality=Quality(**GOOD | quality), wrong=wrong)


def test_tuning_removes_wrong_answers_and_keeps_right_ones():
    right = [answer(inliers=n) for n in (45, 60, 200)]
    assert tune(right) == Limits()  # nothing wrong, nothing changes
    assert tune([*right, answer("off", inliers=35)]) == Limits(inliers=40)
    # Removing this one by inliers would cost a right answer. The ratio does it for free.
    assert tune([*right, answer("off", inliers=55, inlier_ratio=0.38)]) == Limits(inlier_ratio=0.4)


def test_tuning_puts_wrong_answers_before_right_ones():
    limits = tune([answer(inliers=n) for n in (35, 45, 60)] + [answer("off", inliers=90)])
    assert limits == Limits(inliers=100)


def test_missing_and_nan_never_pass():
    assert Limits().allow(Quality(**GOOD))
    for name in ("inliers", "inlier_ratio", "cells", "uncertainty_m"):
        assert not Limits().allow(Quality(**GOOD | {name: None}))
    assert not Limits().allow(Quality(**GOOD | {"uncertainty_m": math.nan}))


def test_our_start_values_are_the_real_gates():
    """Tuning only sees photos the real gate let through, and must never pick a looser gate."""
    start = asdict(Limits())
    assert evaluate(Quality(**GOOD | start)).passed
    for name, step in [("inliers", -1), ("inlier_ratio", -0.001), ("cells", -1), ("uncertainty_m", 0.001)]:
        assert not evaluate(Quality(**GOOD | {name: start[name] + step})).passed
    assert {name: steps[0] for name, steps in TUNING_STEPS.items()} == start


def test_summary_counts():
    refused = Outcome("p", "tarp", False, 3.0)
    good = Outcome("p", "tarp", True, 1.0, errors_m={"d": 0.1})
    bad = Outcome("p", "dusk", True, 2.0, errors_m={"d": 0.9}, wrong="off")
    street = Outcome("p", "other_street", True, 2.0, wrong="street")
    s = summarise([refused, good, bad, street])
    assert (s.photos, s.in_lane, s.located, s.wrong, s.seconds) == (4, 3, 2, 2, 2.0)
    assert (s.median_error_m, s.worst_error_m) == (pytest.approx(0.5), 0.9)
    assert summarise([refused]).median_error_m is None

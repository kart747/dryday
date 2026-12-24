import numpy as np

from eval import flat_warp
from eval.score import marker_errors
from tests.eval.conftest import photo_of, view


def run(query, bundle, hazard, i=1):
    result = flat_warp.localize(photo_of(i), bundle)
    errors = None
    if result.hazards:
        true_px = view(query, i).outline_px
        errors = marker_errors(result.hazards, {hazard.id: hazard}, {hazard.id: true_px})
    return result, errors


def only(lane, query, bundle, keep):
    """The same lane with only some of its points."""
    lane.points = query.points = lane.points[keep]
    for i, name in enumerate(lane.names):
        bundle.features[name] = lane.features(i)


def test_exact_when_everything_matched_is_on_the_road(lane, query, bundle, hazard, fake_features):
    only(lane, query, bundle, lane.points[:, 1] == 0)
    result, errors = run(query, bundle, hazard)
    assert result.status == "located"
    assert errors[hazard.id] < 0.1


def test_wrong_when_a_wall_is_matched(lane, query, bundle, hazard, fake_features):
    """Why DryDay uses a 3D map: a warp fitted on a wall misplaces the drain on the road."""
    lane.points[:, 0] = np.where(lane.points[:, 1] > 0, 2.5, lane.points[:, 0])
    only(lane, query, bundle, lane.points[:, 1] > 0)
    result, errors = run(query, bundle, hazard)
    assert result.status == "located"
    assert errors[hazard.id] > 0.5


def test_refuses_without_evidence(lane, query, bundle, hazard, fake_features):
    only(lane, query, bundle, np.arange(len(lane.points)) < 12)
    assert run(query, bundle, hazard)[0].status == "refused"
    only(lane, query, bundle, np.zeros(len(lane.points), bool))
    result, _ = run(query, bundle, hazard)
    assert (result.status, result.quality) == ("refused", None)

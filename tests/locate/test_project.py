"""SYNTHETIC cameras and drains only. No real measurement is involved."""

import numpy as np
import pytest

from core.geometry import project_points
from core.types import Hazard
from eval.score import marker_errors
from locate.project import nearby_hazards, project_hazards

SIZE, FOCAL = (1024, 768), 780.0


def camera(at=(0, 1.5, 0), yaw=0.0, pitch=0.0):
    """Degrees. Yaw turns right from +z, pitch looks down."""
    yaw, pitch = np.radians([yaw, pitch])
    # y up and right-handed: with +z ahead, the right hand is at -x.
    forward = np.array([-np.sin(yaw) * np.cos(pitch), -np.sin(pitch), np.cos(yaw) * np.cos(pitch)])
    right = np.array([-np.cos(yaw), 0, -np.sin(yaw)])
    rotation = np.array([right, np.cross(forward, right), forward])
    return rotation, -rotation @ np.array(at, float)


def drain(x=0.0, z=6.0, width=0.6, length=1.5, spread=0.0, **more):
    """`x` is metres to the right of the camera at the origin."""
    a, b = -x - width / 2, -x + width / 2
    outline = [(a, 0, z), (b, 0, z), (b, 0, z + length), (a, 0, z + length)]
    return Hazard(
        **{"id": "drain-01", "type": "open_drain", "outline_m": outline}
        | {"anchor_spread_m": spread, "source_photos": ["synthetic"]}
        | {"confirmed_by": "synthetic", "confirmed_at": "2026-12-25"}
        | more
    )


def view(hazard, pose, uncertainty=0.1):
    found = project_hazards([hazard], *pose, FOCAL, SIZE, uncertainty)
    return found[0] if found else None


def near(hazard, pose, uncertainty=0.0):
    found = nearby_hazards([hazard], *pose, FOCAL, SIZE, uncertainty)
    return found[0] if found else None


def inside(polygon, points):
    """Even-odd rule, with one pixel of slack because the corners are rounded."""
    a = np.array(polygon)
    edge = np.roll(a, -1, axis=0) - a
    to = points[:, None] - a
    crosses = (to[..., 1] < 0) != (to[..., 1] < edge[:, 1])
    with np.errstate(divide="ignore", invalid="ignore"):
        left = to[..., 0] < edge[:, 0] * to[..., 1] / edge[:, 1]
    along = np.clip((to * edge).sum(2) / (edge**2).sum(1), 0, 1)
    gap = np.linalg.norm(to - along[..., None] * edge, axis=2).min(1)
    return ((crosses & left).sum(1) % 2 == 1) | (gap < 1)


def test_the_inside_check_itself():
    square = [(0, 0), (10, 0), (10, 10), (0, 10)]
    points = np.array([(5, 5), (10.5, 5), (12, 5), (5, -3), (-4, 10)])
    assert inside(square, points).tolist() == [True, True, False, False, False]


def test_a_drain_on_the_right_is_drawn_on_the_right():
    found = view(drain(x=1.0, z=5), camera())
    # 1.5 m up and 5 m ahead: 780 * 1.5 / 5 px below the centre.
    np.testing.assert_allclose(found.outline_px[0], [512 + 780 * 1.3 / 5, 384 + 234], atol=0.1)
    assert found.direction == "About 5 m ahead"
    assert view(drain(x=2.0, z=5), camera()).direction == "About 5 m ahead, on your right"


def test_corners_keep_their_order_even_outside_the_photo():
    hazard = drain(x=0, z=2.0, length=4)
    found = view(hazard, camera())
    assert len(found.outline_px) == 4 and max(y for _, y in found.outline_px) > SIZE[1]
    assert marker_errors([found], {hazard.id: hazard}, {hazard.id: found.outline_px})[
        hazard.id
    ] == pytest.approx(0, abs=0.01)
    assert near(hazard, camera())["distance_m"] == 2.0  # only partly shown, so also listed


def test_an_outline_partly_behind_the_camera_is_cut_and_finite():
    found = view(drain(x=1.0, z=-3, length=12), camera())
    assert np.isfinite(found.outline_px).all() and np.isfinite(found.danger_zone_px).all()
    assert found.direction == "Less than 1 m away, on your right"


@pytest.mark.parametrize("pose", [camera(yaw=180), camera(yaw=90), camera(pitch=-40)])
def test_a_drain_outside_the_photo_is_not_drawn_but_listed(pose):
    assert view(drain(z=3), pose) is None
    assert near(drain(z=3), pose)["distance_m"] == 3.0


def test_danger_zone_covers_the_grown_drain_from_road_to_water():
    """Random cameras. Every grown point that is in the photo must be inside the zone."""
    rng = np.random.default_rng(0)
    shown = cut = 0
    for _ in range(400):
        hazard = drain(rng.uniform(-3, 3), rng.uniform(-4, 9), length=5, spread=rng.uniform(0, 0.15))
        pose = camera((0, rng.uniform(0.8, 2.2), 0), rng.uniform(-40, 40), rng.uniform(-10, 40))
        uncertainty = rng.uniform(0, 0.5)
        found = view(hazard, pose, uncertainty)
        if found is None:
            continue
        shown += 1
        cut += (np.array(hazard.outline_m) @ pose[0][2] + pose[1][2] < 0.1).any()
        corners = np.array(hazard.outline_m)
        angle = rng.uniform(0, 2 * np.pi, 300)
        points = rng.dirichlet(np.full(4, 0.3), 300) @ corners
        points += (uncertainty + hazard.anchor_spread_m) * np.column_stack(
            [np.cos(angle), np.zeros(300), np.sin(angle)]
        )
        points[:, 1] = rng.uniform(0, 0.5, 300)
        points = points[points @ pose[0][2] + pose[1][2] > 0.11]
        px = project_points(points, *pose, FOCAL, (512, 384))
        px = px[((px >= 0) & (px <= SIZE)).all(1)]
        assert inside(found.danger_zone_px, px).all()
        zone = np.array(found.danger_zone_px)
        assert ((zone >= 0) & (zone <= SIZE)).all()
    assert shown > 100 and cut > 10


def test_uncertainty_and_spread_both_grow_the_zone():
    def width(**more):
        zone = np.array(view(drain(spread=more.get("spread", 0)), camera(), more["u"]).danger_zone_px)
        return np.ptp(zone[:, 0])

    assert width(u=0.1) < width(u=0.4) < width(u=0.4, spread=0.15)
    assert width(u=0.4) == pytest.approx(width(u=0.3, spread=0.1), abs=0.3)


@pytest.mark.parametrize(
    ("yaw", "words"),
    [
        (180, "behind you"),
        (150, "behind you, on your left"),
        (-150, "behind you, on your right"),
        (90, "on your left"),
        (-90, "on your right"),
        (50, "ahead, on your left"),
    ],
)
def test_direction_words(yaw, words):
    """The drain is 2 m along +z. Turning right puts it on the left."""
    assert near(drain(z=2, length=0.4, width=0.2), camera(yaw=yaw))["direction"] == words


@pytest.mark.parametrize("pitch", [89.9, -89.9])
def test_direction_when_the_phone_points_straight_down_or_up(pitch):
    assert near(drain(z=2), camera(pitch=pitch))["direction"] == "ahead"


def test_distance_limit_grows_with_uncertainty_and_uses_the_nearest_edge():
    behind = camera(yaw=180)
    assert near(drain(z=4.9, length=30), behind)["distance_m"] == 4.9
    assert near(drain(z=5.3), behind, 0.2) is None
    assert near(drain(z=5.3), behind, 0.4)["distance_m"] == 5.3


def test_standing_on_the_drain():
    on_it = drain(z=-1, length=2)
    assert near(on_it, camera()) == {
        "id": "drain-01",
        "distance_m": 0.0,
        "direction": "where you are standing",
    }
    assert view(on_it, camera(pitch=60)).direction == "Right where you are standing"


def test_a_fully_visible_drain_is_not_listed_and_nearest_comes_first():
    assert near(drain(z=4), camera()) is None
    hazards = [drain(z=4, id="far"), drain(z=1, id="close")]
    found = nearby_hazards(hazards, *camera(yaw=180), FOCAL, SIZE, 0)
    assert [item["id"] for item in found] == ["close", "far"]


def test_sentence_with_landmark_never_sounds_further_than_it_is():
    found = view(drain(x=1.2, z=3.4, landmark="blue shutter"), camera())
    assert found.direction == "About 3.5 m ahead, on your right, near the blue shutter"
    assert view(drain(z=3.4), camera()).direction == "About 3 m ahead"

"""SYNTHETIC maps only. The matcher is a fake, so these tests check the bookkeeping, not ALIKED."""

import numpy as np
import pycolmap
import pytest

from core.types import Features, MapBundle, MapInfo
from locate import features
from locate.match import match_to_map

SIZE = (1024, 768)


def as_features(keypoints, point_ids):
    """The descriptor is the 3D point's number, so the fake matcher knows the truth."""
    keypoints = np.array(keypoints, np.float32).reshape(-1, 2)
    return Features(keypoints, np.array(point_ids, np.float32).reshape(-1, 1), SIZE)


def fake_match(a, b):
    same = a.descriptors[:, None, 0] == b.descriptors[None, :, 0]
    return np.argwhere(same & (a.descriptors[:, None, 0] >= 0))


@pytest.fixture
def bundle(monkeypatch):
    """5 map photos of 60 points, plus 10 keypoints per photo that have no 3D point."""
    monkeypatch.setattr(features, "match", fake_match)
    pycolmap.set_random_seed(0)
    options = pycolmap.SyntheticDatasetOptions()
    options.num_rigs, options.num_frames_per_rig = 1, 5
    options.num_points3D, options.num_points2D_without_point3D = 60, 10
    reconstruction = pycolmap.synthesize_dataset(options)
    by_photo = {
        image.name: as_features(
            [p.xy for p in image.points2D],
            [p.point3D_id if p.has_point3D() else -1 for p in image.points2D],
        )
        for image in reconstruction.images.values()
    }
    info = MapInfo(id="synthetic", version=1, captured_on="2026-12-25")
    return MapBundle(info, None, [], by_photo, reconstruction)


def query_for(point_ids):
    return as_features([(10 * i + 0.5, 5.5) for i in range(len(point_ids))], point_ids)


def test_each_keypoint_gets_its_own_3d_point(bundle):
    ids = sorted(bundle.reconstruction.points3D)[:40]
    found = match_to_map(query_for(ids), bundle)
    assert found.keypoint_ids.tolist() == list(range(40))
    np.testing.assert_allclose(
        found.points_3d, [bundle.reconstruction.points3D[i].xyz for i in ids]
    )
    np.testing.assert_allclose(found.points_2d, [(10 * i + 0.5, 5.5) for i in range(40)])


def test_a_keypoint_matched_in_many_photos_counts_once(bundle):
    ids = sorted(bundle.reconstruction.points3D)[:40]
    found = match_to_map(query_for(ids), bundle)
    assert found.votes.sum() > 40  # many photos agree
    assert len(found) == len(np.unique(found.keypoint_ids)) == 40


def test_keypoints_without_a_match_are_left_out(bundle):
    ids = sorted(bundle.reconstruction.points3D)[:3]
    found = match_to_map(query_for([999_999, ids[0], 999_998, ids[2]]), bundle)
    assert found.keypoint_ids.tolist() == [1, 3]
    np.testing.assert_allclose(found.points_2d, [(10.5, 5.5), (30.5, 5.5)])


def test_map_keypoints_without_a_3d_point_are_ignored(bundle, monkeypatch):
    def only_unmapped(a, b):
        return np.argwhere(np.tile(b.descriptors[:, 0] == -1, (len(a), 1)))

    monkeypatch.setattr(features, "match", only_unmapped)
    assert len(match_to_map(query_for([1, 2]), bundle)) == 0


def test_the_3d_point_most_photos_agree_on_wins(bundle, monkeypatch):
    """One photo gives a wrong 3D point, all others give the right one."""
    points = bundle.reconstruction.points3D
    right, wrong = sorted(points)[:2]
    odd_one_out = next(iter(bundle.features.values()))

    def one_photo_is_wrong(a, b):
        return np.argwhere(b.descriptors.T == (wrong if b is odd_one_out else right))

    monkeypatch.setattr(features, "match", one_photo_is_wrong)
    found = match_to_map(query_for([right]), bundle)
    np.testing.assert_allclose(found.points_3d, [points[right].xyz])
    assert found.votes.tolist() == [4]


def test_a_tie_goes_to_the_point_seen_in_more_map_photos(bundle, monkeypatch):
    reconstruction = bundle.reconstruction
    short, long = sorted(reconstruction.points3D)[:2]  # the lower id would win without the rule
    seen = [(e.image_id, e.point2D_idx) for e in reconstruction.points3D[short].track.elements]
    for image_id, keypoint in seen[2:]:
        reconstruction.delete_observation(image_id, keypoint)
    says_short, says_long = (reconstruction.images[i].name for i, _ in seen[:2])
    votes = {id(bundle.features[says_short]): short, id(bundle.features[says_long]): long}

    def one_vote_each(a, b):
        return np.argwhere(b.descriptors.T == votes.get(id(b), np.nan))

    monkeypatch.setattr(features, "match", one_vote_each)
    found = match_to_map(query_for([short]), bundle)
    np.testing.assert_allclose(found.points_3d, [reconstruction.points3D[long].xyz])
    assert found.votes.tolist() == [1]


@pytest.mark.parametrize("point_ids", [[], [999_999]])
def test_nothing_found_gives_empty_arrays_with_the_right_shape(bundle, point_ids):
    found = match_to_map(query_for(point_ids), bundle)
    assert len(found) == 0
    assert found.points_2d.shape == (0, 2) and found.points_3d.shape == (0, 3)


def test_result_solves_to_the_true_camera(bundle):
    """End to end on synthetic geometry: photo 1 as the query must land on photo 1's pose."""
    image = next(iter(bundle.reconstruction.images.values()))
    camera = bundle.reconstruction.cameras[image.camera_id]
    found = match_to_map(bundle.features[image.name], bundle)
    pose = pycolmap.estimate_and_refine_absolute_pose(found.points_2d, found.points_3d, camera)
    true = image.cam_from_world()
    np.testing.assert_allclose(pose["cam_from_world"].translation, true.translation, atol=0.01)

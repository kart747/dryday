"""Match one photo against every photo in a map bundle, giving 2D-to-3D pairs for the pose."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from core.types import Features, MapBundle
from locate import features


@dataclass(frozen=True)
class MapMatches:
    """One row per keypoint of the user's photo, so counting rows counts evidence once.

    keypoint_ids: (N,) int64, rows of the query's `Features.keypoints`, ascending
    points_2d:    (N, 2) float64, original photo pixels, same convention as `Features`
    points_3d:    (N, 3) float64, map coordinates in metres
    votes:        (N,) int64, how many map photos gave this same pair
    """

    keypoint_ids: np.ndarray
    points_2d: np.ndarray
    points_3d: np.ndarray
    votes: np.ndarray

    def __len__(self) -> int:
        return len(self.keypoint_ids)


def match_to_map(query: Features, bundle: MapBundle) -> MapMatches:
    """Find which 3D map point each keypoint of the user's photo shows.

    One keypoint can match different 3D points in different map photos. The one most map
    photos agree on wins. On a tie it is the one seen in more map photos while mapping.
    """
    points3d = bundle.reconstruction.points3D
    candidates = []  # (query keypoint, 3D point id), one row per map photo that says so
    for image in bundle.reconstruction.images.values():
        map_points = image.points2D
        for keypoint, map_keypoint in features.match(query, bundle.features[image.name]).tolist():
            if map_points[map_keypoint].has_point3D():
                candidates.append((keypoint, map_points[map_keypoint].point3D_id))
    if not candidates:
        return MapMatches(
            np.empty(0, np.int64), np.empty((0, 2)), np.empty((0, 3)), np.empty(0, np.int64)
        )

    pairs, votes = np.unique(np.array(candidates, np.int64), axis=0, return_counts=True)
    seen_in = np.array([points3d[i].track.length() for i in pairs[:, 1].tolist()])
    order = np.lexsort((-seen_in, -votes, pairs[:, 0]))  # by keypoint, best candidate first
    keypoint_ids, first = np.unique(pairs[order, 0], return_index=True)
    best = order[first]
    return MapMatches(
        keypoint_ids,
        query.keypoints[keypoint_ids].astype(np.float64),
        np.array([points3d[i].xyz for i in pairs[best, 1].tolist()], np.float64),
        votes[best],
    )

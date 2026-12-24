"""A SYNTHETIC lane with known geometry. No real photo or measurement is involved."""

import json
from dataclasses import dataclass, field

import numpy as np
import pytest
from PIL import Image

from core.types import Features

WIDTH, HEIGHT, FOCAL = 1024, 768, 780.0
CAMERA_HEIGHT = 1.5


def look(centre, target):
    """Map-to-camera rotation for a level camera. Map y is up, camera y is down."""
    forward = np.subtract(target, centre) / np.linalg.norm(np.subtract(target, centre))
    right = np.cross(forward, [0, 1, 0])
    right /= np.linalg.norm(right)
    return np.array([right, np.cross(forward, right), forward])


@dataclass
class Lane:
    points: np.ndarray
    centres: np.ndarray
    rotations: list
    names: list
    noise_px: float = 0.3
    rng: np.random.Generator = field(default_factory=lambda: np.random.default_rng(0))

    def project(self, i, points):
        cam = (np.atleast_2d(points) - self.centres[i]) @ self.rotations[i].T
        with np.errstate(divide="ignore", invalid="ignore"):
            px = FOCAL * cam[:, :2] / cam[:, 2:] + [WIDTH / 2, HEIGHT / 2]
        inside = (cam[:, 2] > 0.3) & (px > 1).all(1) & (px < [WIDTH - 1, HEIGHT - 1]).all(1)
        return px, inside

    def features(self, i):
        px, inside = self.project(i, self.points)
        ids = np.flatnonzero(inside)
        # The descriptor is the point's number, so the fake matcher is exact.
        px = px[ids] + self.rng.normal(0, self.noise_px, (len(ids), 2))
        return Features(px.astype(np.float32), ids[:, None].astype(np.float32), (WIDTH, HEIGHT))

    def spot(self, point, photos=None, limit=4):
        """One marks.json spot: the same physical point clicked in several photos."""
        seen = [i for i in range(len(self.names)) if self.project(i, point)[1][0]]
        chosen = photos or [seen[k] for k in np.linspace(0, len(seen) - 1, limit).astype(int)]
        return [
            {"photo": self.names[i], "px": self.project(i, point)[0][0].tolist()} for i in chosen
        ]

    def marks(self, distance_m=3.0):
        # Tape along the road, 3 m long. Road spots on both sides.
        road = [(-1.2, 0, 5), (1.1, 0, 5.5), (-1.0, 0, 7), (1.3, 0, 8), (0.2, 0, 6), (-1.3, 0, 9)]
        return {
            "scale": {
                "distance_m": distance_m,
                "a": self.spot((-1.0, 0, 5)),
                "b": self.spot((-1.0, 0, 8)),
            },
            "road_points": [self.spot(p) for p in road],
        }


def fake_match(a, b):
    _, i, j = np.intersect1d(a.descriptors[:, 0], b.descriptors[:, 0], return_indices=True)
    return np.column_stack([i, j]).astype(np.int64)


@pytest.fixture
def lane():
    rng = np.random.default_rng(1)
    n = 500
    walls = [
        np.column_stack([side * rng.uniform(2.2, 3.2, n), rng.uniform(0, 4, n), rng.uniform(1, 18, n)])
        for side in (-1, 1)
    ]
    road = np.column_stack([rng.uniform(-2, 2, 200), np.zeros(200), rng.uniform(1, 18, 200)])
    centres = np.array(
        [[0.9 * (-1) ** i, CAMERA_HEIGHT + 0.05 * np.sin(i), 0.6 * i] for i in range(12)]
    )
    rotations = [look(c, [-c[0], 0.9, c[2] + 5]) for c in centres]
    names = [f"synthetic_{i:02d}.png" for i in range(12)]
    return Lane(np.vstack([*walls, road]), centres, rotations, names)


@pytest.fixture
def lane_photos(lane, tmp_path, monkeypatch):
    """A folder of placeholder photos. ALIKED and LightGlue are replaced by the known geometry."""
    from locate import features

    folder = tmp_path / "photos"
    folder.mkdir()
    texture = np.random.default_rng(2).integers(0, 255, (HEIGHT, WIDTH, 3), np.uint8)
    for i, name in enumerate(lane.names):
        texture[0, 0] = i  # tells the fake extractor which photo this is
        Image.fromarray(texture).save(folder / name)
    (folder / "marks.json").write_text(json.dumps(lane.marks()))
    monkeypatch.setattr(features, "extract", lambda image, mask=None: lane.features(image[0, 0, 0]))
    monkeypatch.setattr(features, "match", fake_match)
    return folder


@pytest.fixture
def true_map(lane):
    """The lane as a perfect pycolmap map, already in metres."""
    import pycolmap

    rec = pycolmap.Reconstruction()
    camera = pycolmap.Camera.create_from_model_name(1, "SIMPLE_RADIAL", FOCAL, WIDTH, HEIGHT)
    rec.add_camera_with_trivial_rig(camera)
    for i, name in enumerate(lane.names):
        pose = pycolmap.Rigid3d(
            pycolmap.Rotation3d(lane.rotations[i]), -lane.rotations[i] @ lane.centres[i]
        )
        image = pycolmap.Image(name=name, camera_id=1, image_id=i + 1)
        rec.add_image_with_trivial_frame(image, pose)
    return rec

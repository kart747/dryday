"""Write and load map bundles, `maps/<map_id>/v<n>/`. See CONTRACT.md."""

from __future__ import annotations

import json
import re
from pathlib import Path

import h5py
import numpy as np

from core.types import Features, Hazard, MapBundle, MapInfo


def parse_bundle_path(path: Path) -> tuple[str, int]:
    """`maps/lane01/v1` gives ("lane01", 1)."""
    path = Path(path).resolve()
    found = re.fullmatch(r"v([1-9]\d*)", path.name)
    if not found:
        raise ValueError(f"a bundle folder must look like maps/<map_id>/v<n>, got {path}")
    return path.parent.name, int(found[1])


def write_features(path: Path, features: dict[str, Features]) -> None:
    with h5py.File(path, "w") as file:
        for name, f in features.items():
            group = file.create_group(name)
            group["keypoints"] = f.keypoints
            group["descriptors"] = f.descriptors
            group.attrs["image_size"] = f.image_size


def read_features(path: Path) -> dict[str, Features]:
    with h5py.File(path, "r") as file:
        return {
            name: Features(
                group["keypoints"][()],
                group["descriptors"][()],
                tuple(int(v) for v in group.attrs["image_size"]),
            )
            for name, group in file.items()
        }


def load_bundle(path: Path) -> MapBundle:
    """Load one bundle. Fails loudly on anything incomplete, since a silent gap hides drains."""
    import pycolmap

    path = Path(path)
    map_id, version = parse_bundle_path(path)
    info = MapInfo.model_validate(json.loads((path / "manifest.json").read_text()))
    if (info.id, info.version) != (map_id, version):
        raise ValueError(f"{path} holds map {info.id} v{info.version}")

    hazards_path = path / "hazards.json"
    if not hazards_path.exists():
        raise FileNotFoundError(f"{hazards_path} is missing: nobody has confirmed the drains yet")
    hazards = [Hazard.model_validate(h) for h in json.loads(hazards_path.read_text())]

    features = read_features(path / "features.h5")
    reconstruction = pycolmap.Reconstruction(path / "sfm")
    check_same_keypoints(reconstruction, features)
    return MapBundle(info, path, hazards, features, reconstruction)


def check_same_keypoints(reconstruction, features: dict[str, Features]) -> None:
    """sfm points2D and features.h5 must be the same list, or matches hit the wrong 3D points."""
    images = {image.name: image for image in reconstruction.images.values()}
    if images.keys() != features.keys():
        raise ValueError(f"sfm and features differ: {sorted(images.keys() ^ features.keys())[:5]}")
    for name, image in images.items():
        points = np.array([p.xy for p in image.points2D]).reshape(-1, 2)
        keypoints = features[name].keypoints
        if points.shape != keypoints.shape or not np.allclose(points, keypoints, atol=0.01):
            raise ValueError(f"sfm and features.h5 have different keypoints for {name}")

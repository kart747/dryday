"""Real models behind the route, on a SYNTHETIC picture and map. Says nothing about real lanes."""

import io
import json

import numpy as np
import pytest
from PIL import Image

from api import locating
from core.types import MESSAGE_DRAIN

load_models = locating.load_models  # before make_client replaces it
WIDTH, HEIGHT, FOCAL_35MM = 2000, 1500, 26
FOCAL = FOCAL_35MM / np.hypot(36, 24) * np.hypot(WIDTH, HEIGHT)
CENTRE = np.array([WIDTH / 2, HEIGHT / 2])
ROTATION = np.diag([-1.0, -1.0, 1.0])  # level camera looking along +z, map y is up
TRANSLATION = np.array([0, 1.5, 0])  # 1.5 m above the road


def picture():
    rng = np.random.default_rng(0)
    pixels = np.full((HEIGHT, WIDTH, 3), 128, np.uint8)
    for _ in range(400):
        x, y = rng.integers(0, WIDTH - 80), rng.integers(0, HEIGHT - 80)
        w, h = rng.integers(20, 160, 2)
        pixels[y : y + h, x : x + w] = rng.integers(0, 255, 3)
    return pixels


def write_map(folder, pixels):
    """One map photo of the same picture. Each keypoint gets a made-up depth, so the 3D points
    and the camera fit exactly and the true drain position is known."""
    import pycolmap

    from locate import features
    from mapping.bundle import write_features

    found = features.extract(pixels)
    keypoints = found.keypoints.astype(np.float64)
    depth = np.random.default_rng(1).uniform(4, 12, len(keypoints))
    camera_points = np.c_[(keypoints - CENTRE) / FOCAL, np.ones(len(keypoints))] * depth[:, None]

    reconstruction = pycolmap.Reconstruction()
    reconstruction.add_camera_with_trivial_rig(
        pycolmap.Camera(
            camera_id=1, model="SIMPLE_PINHOLE", width=WIDTH, height=HEIGHT, params=[FOCAL, *CENTRE]
        )
    )
    image = pycolmap.Image(name="synthetic.png", keypoints=keypoints, camera_id=1, image_id=1)
    pose = pycolmap.Rigid3d(pycolmap.Rotation3d(ROTATION), TRANSLATION)
    reconstruction.add_image_with_trivial_frame(image, pose)
    for i, point in enumerate((camera_points - TRANSLATION) @ ROTATION):
        track = pycolmap.Track()
        track.add_element(1, i)
        reconstruction.add_point3D(point, track, np.zeros(3, np.uint8))
    reconstruction.write(folder / "sfm")
    write_features(folder / "features.h5", {"synthetic.png": found})


@pytest.mark.gpu
def test_a_photo_sent_to_the_api_is_located(make_client, add_map, monkeypatch):
    import torch

    if not torch.cuda.is_available():
        pytest.skip("no CUDA")
    pixels = picture()
    folder = add_map("synthetic")
    write_map(folder, pixels)
    drain = np.array([[-0.4, 0, 6], [0.4, 0, 6], [0.4, 0, 7], [-0.4, 0, 7]])
    hazard = json.loads((folder / "hazards.json").read_text())[0] | {"outline_m": drain.tolist()}
    (folder / "hazards.json").write_text(json.dumps([hazard]))

    exif = Image.Exif()
    exif.get_ifd(0x8769)[0xA405] = FOCAL_35MM
    file = io.BytesIO()
    Image.fromarray(pixels).save(file, "JPEG", quality=90, exif=exif)

    client = make_client()
    load_models()
    response = client.post(
        "/v1/localize", files={"photo": file.getvalue()}, data={"map_id": "synthetic"}
    )
    body = response.json()
    assert (body["status"], body["message"]) == ("located", MESSAGE_DRAIN), body
    in_camera = drain @ ROTATION.T + TRANSLATION
    truth = FOCAL * in_camera[:, :2] / in_camera[:, 2:] + CENTRE
    np.testing.assert_allclose(body["hazards"][0]["outline_px"], truth, atol=10)
    assert body["quality"]["camera_height_m"] == pytest.approx(1.5, abs=0.05)
    assert body["timing_ms"]["mask"] > 0

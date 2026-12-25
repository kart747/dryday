"""Rehearse the whole chain on public sample photos. SAMPLE DATA, never lane results.

1. uv run python -m eval.rehearsal build <map name>
2. uv run python -m eval.rehearsal locate <map name> own    (left-out photos of that place)
   uv run python -m eval.rehearsal locate <map name> other  (photos of other places)
3. uv run python -m eval.rehearsal table
4. uv run python -m eval.rehearsal demo     (after `build electro`: the backup demo, eval/backup_demo.md)

Photos: ETH3D (https://www.eth3d.net, CC BY-NC-SA 4.0), whose camera positions were measured with
a laser scanner. Unpack `<scene>_dslr_undistorted.7z` in `data/sample_eth3d_<scene>/`.
The marks and drains a person would click are SYNTHETIC here: they are computed from the laser
positions, with click noise. There are no real drains in these photos.
"""

from __future__ import annotations

import argparse
import json
import shutil
import threading
import zlib
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import numpy as np
from PIL import Image

from eval.score import judge
from eval.splits import TestPhoto
from mapping import anchor, bundle, capture, reconstruct

DATA = Path(__file__).parents[1] / "data"
WORK = DATA / "rehearsal"
SIDE_PX = 2048  # photos are made smaller once, the features use 1024 px anyway
CLICK_NOISE_PX = 2.0
DRAIN_M = (0.6, 1.5)
OUTLINE_WITHIN_M = 6.0  # from further away, 2 px of click noise is enough to reject the drain
WRONG_M = 0.5
SCENES = ("courtyard", "facade", "electro", "terrace", "delivery_area")
# Every third photo is left out of the map and located later. facade_left maps only one wing of
# the building, so the other wing, which looks nearly the same, must be refused or placed right.
MAPS = {
    "courtyard": ("courtyard", None),
    "facade": ("facade", None),
    "electro": ("electro", None),
    "terrace": ("terrace", None),
    "facade_left": ("facade", [*range(12), *range(44, 51)]),
}
OTHERS_PER_SCENE = 12  # photos of each other place, but all of them for the lookalikes
LOOKALIKES = {"courtyard": "facade", "facade": "courtyard", "facade_left": "courtyard"}

# The backup demo, on the electro map. SYNTHETIC drains on open pavement next to the wall, chosen
# by looking at the photos, because `make_drains` also puts drains across doorways.
DEMO = DATA / "backup_demo"
DEMO_WALL = np.array([[-4.9, 0, 3.22], [-9.34, 0, 5.68]])  # two spots at the foot of the wall
DEMO_ALONG_M = {"synthetic-1": 2.2, "synthetic-2": 5.4}  # from the first spot to the drain's middle
DEMO_FROM_WALL_M = 0.8
DEMO_CREDITS = """SAMPLE DATA, a simulation. Not our street, not a real flood, no real drains.

Photos: ETH3D, https://www.eth3d.net, places "electro" and "terrace". Schoeps et al., "A Multi-View
Stereo Benchmark with High-Resolution Images and Multi-Camera Videos", CVPR 2017.
Licence: CC BY-NC-SA 4.0, https://creativecommons.org/licenses/by-nc-sa/4.0/
Changed by us: photos made smaller (dry/), muddy water painted by a script (painted/, other_place/),
and a 3D map computed from other photos of electro (maps/). The changed photos and the map have the
same licence. No warranty, see the licence.
The drains in the map are made up. Nobody confirmed a drain there.
"""


@dataclass(frozen=True)
class Scene:
    """Laser-measured cameras of one place, turned so that the ground is y = 0 and y is up."""

    name: str
    photos: list[str]
    cameras: dict  # photo -> (R, t, K, (width, height)), map to camera, in SIDE_PX pixels
    ground: np.ndarray  # (N, 3) measured points on the ground
    seen_ground: dict[str, dict[int, np.ndarray]]  # photo -> ground point row -> pixel

    def centre(self, photo: str) -> np.ndarray:
        rotation, translation, *_ = self.cameras[photo]
        return -rotation.T @ translation

    def project(self, photo: str, points: np.ndarray) -> np.ndarray | None:
        """Pixels, or None unless every point is inside the photo."""
        rotation, translation, k, (width, height) = self.cameras[photo]
        seen = points @ rotation.T + translation
        if (seen[:, 2] < 0.1).any():
            return None
        px = (seen @ k.T)[:, :2] / seen[:, 2:]
        return px if ((px >= 0) & (px <= (width, height))).all() else None


def _ground_plane(points: np.ndarray, cameras: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Normal and one point of the ground. ETH3D has z up, and nobody marked the ground."""
    below = points[:, 2] - np.median(cameras[:, 2])
    near = np.linalg.norm(points[:, None, :2] - cameras[None, :, :2], axis=2).min(1) < 10
    points = points[(below > -2.4) & (below < -0.9) & near]
    rng, best = np.random.default_rng(0), (0, None, None)
    for _ in range(3000):
        a, b, c = points[rng.choice(len(points), 3, replace=False)]
        normal = np.cross(b - a, c - a)
        normal /= max(np.linalg.norm(normal), 1e-12)
        normal *= np.sign(normal[2])
        if normal[2] > 0.985:
            count = int((abs((points - a) @ normal) < 0.03).sum())
            best = max(best, (count, normal, a), key=lambda item: item[0])
    return best[1], best[2]


def load_scene(name: str) -> Scene:
    import pycolmap

    rec = pycolmap.Reconstruction(
        DATA / f"sample_eth3d_{name}" / name / "dslr_calibration_undistorted"
    )
    points = {i: p.xyz for i, p in rec.points3D.items()}
    xyz = np.array(list(points.values()))
    normal, origin = _ground_plane(
        xyz, np.array([i.projection_center() for i in rec.images.values()])
    )
    side = np.cross(normal, [0.0, 1.0, 0.0])
    side /= np.linalg.norm(side)
    turn = np.array([side, normal, np.cross(side, normal)])  # ETH3D axes to y up, right-handed

    on_ground = {i: turn @ (p - origin) for i, p in points.items() if abs((p - origin) @ normal) < 0.02}
    rows = {i: row for row, i in enumerate(on_ground)}
    cameras, seen = {}, {}
    for image in sorted(rec.images.values(), key=lambda i: i.name):
        photo, camera = Path(image.name).name, image.camera
        pose = image.cam_from_world()
        rotation = pose.rotation.matrix() @ turn.T
        translation = pose.rotation.matrix() @ origin + pose.translation
        scale = SIDE_PX / max(camera.width, camera.height)
        k = camera.calibration_matrix() * scale
        k[2, 2] = 1
        size = (round(camera.width * scale), round(camera.height * scale))
        cameras[photo] = (rotation, translation, k, size)
        seen[photo] = {
            rows[p.point3D_id]: p.xy * scale for p in image.points2D if p.point3D_id in rows
        }
    return Scene(name, list(cameras), cameras, np.array(list(on_ground.values())), seen)


def small_photo(scene: Scene, photo: str) -> Path:
    """A smaller copy that says its focal length in EXIF, as a phone photo does."""
    out = WORK / "photos" / scene.name / photo
    if not out.exists():
        out.parent.mkdir(parents=True, exist_ok=True)
        *_, k, size = scene.cameras[photo]
        source = DATA / f"sample_eth3d_{scene.name}" / scene.name / "images"
        with Image.open(source / "dslr_images_undistorted" / photo) as opened:
            opened.draft("RGB", size)
            image = opened.convert("RGB").resize(size, Image.Resampling.LANCZOS)
        exif = Image.Exif()
        exif[0x0110] = "ETH3D sample"
        exif.get_ifd(0x8769)[0xA405] = round(k[0, 0] * capture.DIAGONAL_35MM / np.hypot(*size))
        image.save(out, quality=95, exif=exif)
    return out


def split_photos(name: str, scene: Scene) -> tuple[list[str], list[str]]:
    """Photos for the map, and photos of the same place to locate."""
    chosen = MAPS[name][1]
    if chosen is None:
        left_out = scene.photos[1::3]
    else:
        left_out = [p for i, p in enumerate(scene.photos) if i not in chosen]
    return [p for p in scene.photos if p not in left_out], left_out


def _spread_out(points: np.ndarray, count: int) -> list[int]:
    chosen = [int(np.argmin(np.linalg.norm(points - points.mean(0), axis=1)))]
    while len(chosen) < count:
        gaps = np.linalg.norm(points[:, None] - points[chosen][None], axis=2).min(1)
        chosen.append(int(gaps.argmax()))
    return chosen


def make_marks(scene: Scene, photos: list[str], rng: np.random.Generator) -> dict:
    """SYNTHETIC marks.json: 8 ground spots with click noise, and the distance between two."""
    usable = {}
    for row in range(len(scene.ground)):
        views = [p for p in photos if row in scene.seen_ground[p]]
        rays = [scene.centre(p) - scene.ground[row] for p in views]
        rays = [r / np.linalg.norm(r) for r in rays]
        if len(views) < 2:
            continue
        cosines = np.array(rays) @ np.array(rays).T
        a, b = np.unravel_index(cosines.argmin(), cosines.shape)
        if np.degrees(np.arccos(np.clip(cosines[a, b], -1, 1))) > 5:
            usable[row] = (views[a], views[b])
    rows = list(usable)
    picked = [rows[i] for i in _spread_out(scene.ground[rows], 8)]

    def spot(row):
        noisy = {p: scene.seen_ground[p][row] + rng.normal(0, CLICK_NOISE_PX, 2) for p in usable[row]}
        return [{"photo": p, "px": px.tolist()} for p, px in noisy.items()]

    a, b = picked[0], picked[1]
    length = float(np.linalg.norm(scene.ground[a] - scene.ground[b]))
    return {
        "scale": {"distance_m": length, "a": spot(a), "b": spot(b)},
        "road_points": [spot(row) for row in picked],
    }


def make_drains(scene: Scene, photos: list[str], test: list[str]) -> dict[str, np.ndarray]:
    """SYNTHETIC drains: up to 3 rectangles on open ground that many test photos show."""
    width, length = DRAIN_M
    shape = np.array([[0, 0, 0], [width, 0, 0], [width, 0, length], [0, 0, length]])
    shape = shape - shape.mean(0)

    def views(corners, names, within=10.0):
        near = [p for p in names if np.linalg.norm(scene.centre(p) - corners.mean(0)) < within]
        return [p for p in near if scene.project(p, corners) is not None]

    options = []
    for point in scene.ground[:: max(1, len(scene.ground) // 400)]:
        corners = shape + point * [1, 0, 1]
        if _photo_pair(scene, views(corners, photos, OUTLINE_WITHIN_M)):
            options.append((len(views(corners, test)), corners))
    drains = []
    for _, corners in sorted(options, key=lambda o: -o[0]):
        if all(np.linalg.norm(corners.mean(0) - d.mean(0)) > 2.5 for d in drains):
            drains.append(corners)
    return {f"synthetic-{i}": d for i, d in enumerate(drains[:3], 1)}


def _photo_pair(scene: Scene, photos: list[str]) -> tuple[str, str] | None:
    """The first two photos at least 1 m apart, as a person would pick for outlining."""
    for i, a in enumerate(photos):
        for b in photos[i + 1 :]:
            if np.linalg.norm(scene.centre(a) - scene.centre(b)) >= 1:
                return a, b
    return None


def outline_drains(
    scene: Scene, in_map: list[str], drains: dict[str, np.ndarray], rng: np.random.Generator, day: str
) -> list[dict]:
    """SYNTHETIC drains.json: each drain outlined with click noise in the two nearest map photos."""
    entries = []
    for drain, corners in drains.items():
        near = sorted(in_map, key=lambda p: np.linalg.norm(scene.centre(p) - corners.mean(0)))
        pair = _photo_pair(scene, [p for p in near if scene.project(p, corners) is not None])
        size = np.array(scene.cameras[pair[0]][3])
        outlines = []
        for photo in pair:
            px = scene.project(photo, corners) + rng.normal(0, CLICK_NOISE_PX, (4, 2))
            outlines.append({"photo": photo, "px": np.clip(px, 0, size).tolist()})
        entries.append(
            {"id": drain, "outlines": outlines, "confirmed_by": "SYNTHETIC", "confirmed_at": day}
        )
    return entries


def build(name: str) -> None:
    scene = load_scene(MAPS[name][0])
    photos, test = split_photos(name, scene)
    rng = np.random.default_rng(zlib.crc32(name.encode()))
    folder = WORK / name
    shutil.rmtree(folder, ignore_errors=True)
    (folder / "photos").mkdir(parents=True)
    for photo in photos:
        shutil.copy(small_photo(scene, photo), folder / "photos" / photo)
    (folder / "photos" / "marks.json").write_text(json.dumps(make_marks(scene, photos, rng)))
    out = folder / "maps" / f"sample-{name.replace('_', '-')}" / "v1"
    reconstruct.build_map(folder / "photos", out, captured_on="2017-01-01")

    in_map = anchor.photos_in_map(anchor.load_map(out))
    drains = make_drains(scene, in_map, test)
    entries = outline_drains(scene, in_map, drains, rng, "2017-01-01")
    (folder / "drains.json").write_text(json.dumps(entries))
    anchor.write_hazards(folder / "drains.json", out)
    truth = {drain: corners.tolist() for drain, corners in drains.items()}
    (folder / "truth.json").write_text(json.dumps(truth))


def _angle(rotation: np.ndarray) -> float:
    return float(np.degrees(np.arccos(np.clip((np.trace(rotation) - 1) / 2, -1, 1))))


def compare_with_laser(scene: Scene, loaded) -> tuple[np.ndarray, np.ndarray, dict[str, float]]:
    """Rotation and shift from laser metres to map metres, and how far off each map photo is.

    Walls that look the same can fold a map, so the fit uses the largest group of photos that
    agree about the rotation. There is no scaling, so a wrong map scale counts as an error.
    """
    images = [i for i in loaded.reconstruction.images.values() if i.has_pose]
    turns = [i.cam_from_world().rotation.matrix().T @ scene.cameras[i.name][0] for i in images]
    agree = np.array([[_angle(a.T @ b) < 2 for b in turns] for a in turns])
    group = agree[agree.sum(1).argmax()]
    ours = np.array([i.projection_center() for i in images])
    laser = np.array([scene.centre(i.name) for i in images])
    a, b = ours[group], laser[group]
    u, _, vt = np.linalg.svd((a - a.mean(0)).T @ (b - b.mean(0)))
    rotation = u @ np.diag([1, 1, np.linalg.det(u @ vt)]) @ vt
    shift = a.mean(0) - rotation @ b.mean(0)
    off = np.linalg.norm(laser @ rotation.T + shift - ours, axis=1)
    return rotation, shift, {i.name: float(gap) for i, gap in zip(images, off)}


def _truth(scene: Scene, photo: str, drains: dict[str, np.ndarray]) -> TestPhoto | None:
    """Which synthetic drains this photo shows. None if the frame cuts one, as in CONTRACT.md."""
    rotation, translation, k, (width, height) = scene.cameras[photo]
    shown, nearby = {}, []
    for drain, corners in drains.items():
        px = scene.project(photo, corners)
        if px is not None:
            shown[drain] = px.tolist()
            continue
        seen = corners @ rotation.T + translation
        front = seen[seen[:, 2] > 0.1]
        flat = (front @ k.T)[:, :2] / front[:, 2:]
        if ((flat >= 0) & (flat <= (width, height))).all(1).any():
            return None
        camera = scene.centre(photo) * [1, 0, 1]
        if np.linalg.norm(corners - camera, axis=1).min() < 5:
            nearby.append(drain)
    return TestPhoto(
        photo=photo, set="tarp", scene=photo, drains=shown, nearby_drains=nearby, marked_by="SYNTHETIC"
    )


def locate(name: str, part: str) -> None:
    from locate import features, mask, match, pipeline, pose
    from tools.paint_water import paint_file

    scene = load_scene(MAPS[name][0])
    folder = WORK / name
    loaded = bundle.load_bundle(folder / "maps" / f"sample-{name.replace('_', '-')}" / "v1")
    drains = {d: np.array(c) for d, c in json.loads((folder / "truth.json").read_text()).items()}
    turn, shift, off = compare_with_laser(scene, loaded)
    wrong = sum(gap > WRONG_M for gap in off.values())
    print(
        f"{name}: {wrong} of {len(off)} map photos are more than {WRONG_M} m from their laser "
        f"position, median {np.median(list(off.values())):.3f} m"
    )

    # Several photos are solved at once on the CPU, but only one at a time uses the GPU.
    solved, gpu = threading.local(), threading.Lock()
    solve = pose.localize

    def one_at_a_time(function):
        def wrapped(*args, **kwargs):
            with gpu:
                return function(*args, **kwargs)

        return wrapped

    def remember(*args):  # the app does not return the camera position, so listen in
        result = solve(*args)
        solved.centre = -result[0].T @ result[1]
        return result

    pose.localize = remember
    mask.class_mask = one_at_a_time(mask.class_mask)
    features.extract = one_at_a_time(features.extract)
    match.match_to_map = one_at_a_time(match.match_to_map)
    pool, jobs = ThreadPoolExecutor(4), []

    def run(*args, **kwargs):
        jobs.append(pool.submit(locate_one, *args, **kwargs))

    def locate_one(path: Path, group: str, use_mask=True, focal=True, truth=None, centre=None) -> dict:
        focal_px = capture.read_info(path).focal_px if focal else None
        solved.centre = None
        result = pipeline.localize(capture.load_photo(path), loaded, focal_px, use_mask=use_mask)
        row = {
            "map": name, "photo": path.name, "group": group, "located": result.status == "located",
            "reason": result.reason, "quality": result.quality.model_dump(), "wrong": None,
        }  # fmt: skip
        if centre is None:
            row["wrong"] = "place is not in the map" if row["located"] else None
        elif solved.centre is not None:
            row["camera_error_m"] = float(np.linalg.norm(solved.centre - centre))
            if row["located"] and row["camera_error_m"] > WRONG_M:
                row["wrong"] = f"camera more than {WRONG_M} m off"
        if truth is not None and row["located"]:
            outcome = judge(truth, result, loaded.hazards, seconds=0)  # not timed here
            row["marker_error_m"] = {k: v if np.isfinite(v) else None for k, v in outcome.errors_m.items()}
            row["wrong"] = outcome.wrong or row["wrong"]
        return row

    in_map = set(loaded.features)
    _, test = split_photos(name, scene)
    locate_one(small_photo(scene, test[0]), "warm-up")  # loads the models once
    for photo in test if part == "own" else []:
        path, truth = small_photo(scene, photo), _truth(scene, photo, drains)
        centre = turn @ scene.centre(photo) + shift
        assert photo not in in_map
        run(path, "dry", truth=truth, centre=centre)
        if MAPS[name][1] is not None:
            continue
        run(path, "dry, no mask", use_mask=False, truth=truth, centre=centre)
        run(path, "dry, focal unknown", focal=False, truth=truth, centre=centre)
        painted = folder / "painted" / photo
        painted.parent.mkdir(exist_ok=True)
        try:  # the paint tool has its own class_mask, so hold the GPU for it
            with gpu:
                paint_file(path, painted, list(truth.drains.values()) if truth else [])
        except ValueError:  # hardly any ground in this photo
            continue
        run(painted, "painted water", truth=truth, centre=centre)
        run(painted, "painted water, no mask", use_mask=False, truth=truth, centre=centre)

    for other in SCENES if part == "other" else []:
        if other == scene.name:
            continue
        place = load_scene(other)
        alike = LOOKALIKES.get(name) == other
        step = 1 if alike else max(1, len(place.photos) // OTHERS_PER_SCENE)
        for photo in place.photos[::step]:
            run(small_photo(place, photo), "lookalike place" if alike else "other place")
    (folder / f"rows_{part}.json").write_text(json.dumps([job.result() for job in jobs], indent=1))


def demo_drains() -> dict[str, np.ndarray]:
    """The demo's SYNTHETIC drains in laser metres, with the long side along the wall."""
    start, end = DEMO_WALL
    along = (end - start) / np.linalg.norm(end - start)
    away = np.cross(along, [0.0, 1.0, 0.0])  # from the wall towards the cameras
    width, length = DRAIN_M
    across, side = away * width / 2, along * length / 2
    drains = {}
    for drain, distance in DEMO_ALONG_M.items():
        middle = start + along * distance + away * DEMO_FROM_WALL_M
        corners = [-side - across, side - across, side + across, -side + across]
        drains[drain] = middle + np.array(corners)
    return drains


def demo() -> None:
    """Write the backup demo folder: the electro map with the demo drains, photos and credits."""
    from tools.paint_water import paint_file

    scene, drains = load_scene("electro"), demo_drains()
    shutil.rmtree(DEMO, ignore_errors=True)
    out = DEMO / "maps" / "sample-electro" / "v1"
    shutil.copytree(WORK / "electro" / "maps" / "sample-electro" / "v1", out)
    # The photos have no date, and the app shows this text to people, so don't make one up.
    manifest = json.loads((out / "manifest.json").read_text())
    manifest["captured_on"] = "an unknown date (public sample photos)"
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")

    in_map = anchor.photos_in_map(anchor.load_map(out))
    day = date.today().isoformat()
    entries = outline_drains(scene, in_map, drains, np.random.default_rng(0), day)
    (DEMO / "drains.json").write_text(json.dumps(entries, indent=2))
    anchor.write_hazards(DEMO / "drains.json", out, replace=True)
    (DEMO / "CREDITS.txt").write_text(DEMO_CREDITS)

    for folder in ("dry", "painted", "other_place"):
        (DEMO / folder).mkdir()
    for photo in split_photos("electro", scene)[1]:
        dry = small_photo(scene, photo)
        shutil.copy(dry, DEMO / "dry" / photo)
        shown = [px for c in drains.values() if (px := scene.project(photo, c)) is not None]
        _paint_or_say(paint_file, dry, DEMO / "painted" / photo, shown)
    place = load_scene("terrace")
    for photo in split_photos("terrace", place)[1]:
        _paint_or_say(paint_file, small_photo(place, photo), DEMO / "other_place" / photo, [])


def _paint_or_say(paint_file, source: Path, target: Path, outlines: list) -> None:
    try:
        paint_file(source, target, outlines)
    except ValueError as error:
        print(f"Not painted: {error}")


def table() -> str:
    lines = [
        "| map | photos | located | wrong | median camera error | worst camera error "
        "| median marker error | worst marker error | most inliers when refused |",
        "|---|---|---|---|---|---|---|---|---|",
    ]

    def cell(values, pick):
        return f"{pick(values):.2f} m" if values else "-"

    for name in MAPS:
        files = sorted((WORK / name).glob("rows_*.json"), reverse=True)
        rows = [row for file in files for row in json.loads(file.read_text())]
        for group in dict.fromkeys(row["group"] for row in rows):
            here = [row for row in rows if row["group"] == group]
            located = [row for row in here if row["located"]]
            camera = [row["camera_error_m"] for row in located if "camera_error_m" in row]
            marker = [e for r in located for e in r.get("marker_error_m", {}).values() if e is not None]
            refused = [row["quality"]["inliers"] for row in here if not row["located"]]
            lines.append(
                f"| {name}: {group} | {len(here)} | {len(located)} "
                f"| {sum(row['wrong'] is not None for row in here)} "
                f"| {cell(camera, np.median)} | {cell(camera, max)} "
                f"| {cell(marker, np.median)} | {cell(marker, max)} | {max(refused, default='-')} |"
            )
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("command", choices=["build", "locate", "table", "demo"])
    parser.add_argument("name", choices=list(MAPS), nargs="?")
    parser.add_argument("part", choices=["own", "other"], nargs="?")
    args = parser.parse_args()
    if args.command == "table":
        print(table())
    elif args.command == "demo":
        demo()
    elif args.name is None or (args.command == "locate" and args.part is None):
        parser.error("build needs a map name, locate a map name and a part")
    elif args.command == "build":
        build(args.name)
    else:
        locate(args.name, args.part)


if __name__ == "__main__":
    main()

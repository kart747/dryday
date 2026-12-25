"""Build a map bundle from dry-day photos.

uv run python -m mapping.reconstruct <photos_dir> maps/<map_id>/v<n>
"""

from __future__ import annotations

import argparse
import json
import shutil
import tempfile
from collections import Counter
from collections.abc import Callable, Collection
from datetime import date
from itertools import combinations
from pathlib import Path

import numpy as np

from core.types import Features
from locate import features as local_features
from mapping import bundle, capture, marks
from mapping.capture import PhotoInfo

MIN_PHOTOS = 3
MIN_MATCHES = 15  # COLMAP ignores photo pairs with fewer
MIN_SHARE_IN_MAP = 0.5
MIN_VIDEO_PART = 10  # pictures. A fast turn splits a video, and each part is a map of its own
# Signs of a folded map, chosen on public sample photos: see "Folded maps" in eval/rehearsal.md.
FOLD_MIN_MATCHES = 100
FOLD_MIN_TURN_DEG = 20.0
FOLD_MIN_SHARE = 0.15
SEED = 0

Log = Callable[[str], None]


def match_all(
    features: dict[str, Features], log: Log = print, neighbours: int | None = None
) -> dict[tuple[str, str], np.ndarray]:
    """Match every photo with every other. One lane is small enough for that.

    With `neighbours`, only photos at most that many places apart. For pictures from one video, where
    two that look alike but are far apart in time are often two different walls, which folds the map.
    """
    order = {name: place for place, name in enumerate(features)}
    pairs = [
        (a, b)
        for a, b in combinations(features, 2)
        if neighbours is None or order[b] - order[a] <= neighbours
    ]
    matches = {}
    for done, (a, b) in enumerate(pairs, 1):
        found = local_features.match(features[a], features[b])
        if len(found) >= MIN_MATCHES:
            matches[a, b] = found
        if done % 250 == 0 or done == len(pairs):
            log(f"matched {done} of {len(pairs)} pairs, {len(matches)} usable")
    return matches


def _write_database(path: Path, features, matches, infos: dict[str, PhotoInfo]) -> None:
    import pycolmap

    with pycolmap.Database.open(path) as db:
        camera_ids, image_ids = {}, {}
        for name, f in features.items():
            info = infos[name]
            # Photos from the same phone and lens share one camera, which steadies the solve.
            key = (info.camera_model, f.image_size, round(info.focal_px or 0))
            if key not in camera_ids:
                focal = info.focal_px or capture.focal_from_35mm(
                    capture.PHONE_FOCAL_35MM, f.image_size
                )
                camera = pycolmap.Camera.create_from_model_name(
                    len(camera_ids) + 1, "SIMPLE_RADIAL", focal, *f.image_size
                )
                camera.has_prior_focal_length = info.focal_px is not None
                camera_ids[key] = db.write_camera(camera, use_camera_id=True)
                rig = pycolmap.Rig(rig_id=camera_ids[key])
                rig.add_ref_sensor(camera.sensor_id)
                db.write_rig(rig, use_rig_id=True)
            image_id = len(image_ids) + 1
            image = pycolmap.Image(name=name, camera_id=camera_ids[key], image_id=image_id)
            image_ids[name] = db.write_image(image, use_image_id=True)
            frame = pycolmap.Frame(frame_id=image_id, rig_id=camera_ids[key])
            frame.add_data_id(image.data_id)
            db.write_frame(frame, use_frame_id=True)
            db.write_keypoints(image_id, f.keypoints)
        for (a, b), found in matches.items():
            db.write_matches(image_ids[a], image_ids[b], found.astype(np.uint32))


def _read_turns(path: Path, pairs) -> dict[tuple[str, str], tuple[int, np.ndarray]]:
    """Per photo pair: matches that fit, and the turn from a to b by those two photos alone."""
    import pycolmap

    turns = {}
    with pycolmap.Database.open(path) as db:
        ids = {image.name: image.image_id for image in db.read_all_images()}
        for a, b in pairs:
            found = db.read_two_view_geometry(ids[a], ids[b])
            if found.cam2_from_cam1 is not None:
                turn = found.cam2_from_cam1.rotation.matrix()
                turns[a, b] = (len(found.inlier_matches), turn)
    return turns


def photos_against_map(rec, turns: dict[tuple[str, str], tuple[int, np.ndarray]]) -> list[str]:
    """Photos whose own matches say they point another way than in the map: it may be folded.

    Blind to a map that slipped along the lane without turning, and to weakly matched photos.
    """
    in_map = {
        i.name: i.cam_from_world().rotation.matrix() for i in rec.images.values() if i.has_pose
    }
    total, against = Counter(), Counter()
    for (a, b), (count, turn) in turns.items():
        if count < FOLD_MIN_MATCHES or a not in in_map or b not in in_map:
            continue
        gap = turn @ (in_map[b] @ in_map[a].T).T
        degrees = np.degrees(np.arccos(np.clip((np.trace(gap) - 1) / 2, -1, 1)))
        for name in (a, b):
            total[name] += count
            against[name] += count if degrees > FOLD_MIN_TURN_DEG else 0
    return sorted(name for name in total if against[name] >= FOLD_MIN_SHARE * total[name])


def reconstruct(
    features, matches, infos: dict[str, PhotoInfo], log: Log = print, marked: Collection[str] = ()
):
    """Camera positions and 3D points, in arbitrary units.

    Returns the model with the most `marked` photos, or else the largest, and the turns between photo pairs for `photos_against_map`.
    """
    import pycolmap

    if not matches:
        raise ValueError("no two photos match. Take overlapping photos, one per step")
    pycolmap.set_random_seed(SEED)
    with tempfile.TemporaryDirectory(prefix="dryday-") as folder:
        work = Path(folder)
        _write_database(work / "database.db", features, matches, infos)
        (work / "pairs.txt").write_text("".join(f"{a} {b}\n" for a, b in matches))
        two_view = pycolmap.TwoViewGeometryOptions()
        two_view.ransac.random_seed = SEED
        two_view.compute_relative_pose = True
        pycolmap.verify_matches(work / "database.db", work / "pairs.txt", two_view)
        turns = _read_turns(work / "database.db", matches)

        options = pycolmap.IncrementalPipelineOptions()
        options.min_model_size = MIN_PHOTOS
        options.extract_colors = False  # needs the image files, and ignores EXIF rotation
        options.random_seed = SEED
        (work / "sfm").mkdir()
        models = pycolmap.incremental_mapping(work / "database.db", work, work / "sfm", options)
    if not models:
        raise ValueError("no 3D map could be built. Add photos with more overlap and texture")

    def rank(model):
        names = {image.name for image in model.images.values() if image.has_pose}
        return len(names & set(marked)), len(names)

    best = max(models.values(), key=rank)
    log(
        f"{len(models)} model(s), the one kept has {best.num_reg_images()} of {len(features)} photos, "
        f"{best.num_points3D()} points, {best.compute_mean_reprojection_error():.2f} px error"
    )
    return best, turns


def _capture_date(infos: list[PhotoInfo], given: str | None) -> str:
    if given:
        return date.fromisoformat(given).isoformat()
    days = Counter(info.taken_on for info in infos if info.taken_on)
    if not days:
        raise ValueError("photos have no date in EXIF. Pass captured_on (YYYY-MM-DD)")
    return days.most_common(1)[0][0]


def _median_gps(infos: list[PhotoInfo]) -> tuple[float | None, float | None]:
    spots = [(info.lat, info.lon) for info in infos if info.lat is not None]
    if not spots:
        return None, None
    lat, lon = np.median(spots, axis=0)
    return round(float(lat), 6), round(float(lon), 6)


def walk_size(centres: np.ndarray) -> tuple[float, float]:
    """Length and width in metres of the ground the photos were taken from."""
    flat = centres[:, [0, 2]] - centres[:, [0, 2]].mean(0)
    axes = np.linalg.svd(flat, full_matrices=False)[2]
    along, across = np.ptp(flat @ axes.T, axis=0)
    return float(along), float(across)


def build_map(
    photos_dir: Path,
    out_dir: Path,
    captured_on: str | None = None,
    log: Log = print,
    neighbours: int | None = None,
) -> Path:
    """Photos plus marks.json in, map bundle out. Writes no hazards.json: a person confirms those.

    captured_on is only needed when the photos lost their EXIF date. neighbours: see match_all.
    """
    import pycolmap

    photos_dir, out_dir = Path(photos_dir), Path(out_dir)
    map_id, version = bundle.parse_bundle_path(out_dir)
    if out_dir.exists():
        raise FileExistsError(f"{out_dir} exists. Maps are never changed: use v{version + 1}")

    # Check everything a person has to fix before the slow part.
    paths = {path.name: path for path in capture.list_photos(photos_dir)}
    if len(paths) < MIN_PHOTOS:
        raise ValueError(f"need at least {MIN_PHOTOS} photos in {photos_dir}, found {len(paths)}")
    infos = {name: capture.read_info(path) for name, path in paths.items()}
    day = _capture_date(list(infos.values()), captured_on)
    marked = marks.read_marks(photos_dir / "marks.json", {n: i.size for n, i in infos.items()})

    scores = {name: capture.sharpness(capture.load_photo(path)) for name, path in paths.items()}
    blurred = capture.find_blurred(scores, keep=marked.photos())
    if blurred:
        log(f"dropped {len(blurred)} blurred: {', '.join(blurred)}")
    features = {}
    for name, path in paths.items():
        if name not in blurred:
            features[name] = local_features.extract(capture.load_photo(path))
    log(f"features from {len(features)} photos")

    # A video can fall apart into good maps of its parts. Then the part with the marks is the right one.
    is_video = neighbours is not None
    rec, turns = reconstruct(
        features,
        match_all(features, log, neighbours),
        infos,
        log,
        marked=marked.photos() if is_video else (),
    )
    against = photos_against_map(rec, turns)
    in_map = {image.name for image in rec.images.values() if image.has_pose}
    outside = sorted(features.keys() - in_map)
    needed = MIN_VIDEO_PART if is_video else MIN_SHARE_IN_MAP * len(features)
    if len(in_map) < needed:
        raise ValueError(
            f"only {len(in_map)} of {len(features)} photos fit together. Missing: {outside}"
        )
    if outside:
        log(f"not in the map: {', '.join(outside)}")

    frame = marks.road_frame(rec, marked)
    rec.transform(
        pycolmap.Sim3d(frame.scale, pycolmap.Rotation3d(frame.rotation), frame.translation)
    )
    centres = np.array([i.projection_center() for i in rec.images.values() if i.has_pose])
    heights, walk = centres[:, 1], walk_size(centres)
    lat, lon = _median_gps([infos[name] for name in in_map])
    manifest = {
        "id": map_id,
        "version": version,
        "captured_on": day,
        "lat": lat,
        "lon": lon,
        "scale_m_per_unit": frame.scale,
        "models": {
            "features": "aliked-n16",
            "matcher": "lightglue-aliked",
            "pycolmap": pycolmap.__version__,
        },
        "stats": {
            "photos_given": len(paths),
            "photos_blurred": blurred,
            "photos_not_in_map": outside,
            "points": rec.num_points3D(),
            "reprojection_error_px": round(rec.compute_mean_reprojection_error(), 3),
            "road_spots": frame.road_spots,
            "road_residual_m": round(frame.road_residual_m, 4),
            "camera_height_m": [round(float(v), 2) for v in (min(heights), max(heights))],
            "walk_m": [round(v, 1) for v in walk],
            "photos_against_map": against,
            "neighbours": neighbours,  # then only pictures close in time could speak against the map
        },
    }

    # Write next to the target and rename, so a crash never leaves half a map.
    out_dir.parent.mkdir(parents=True, exist_ok=True)
    partial = Path(tempfile.mkdtemp(prefix=".partial-", dir=out_dir.parent))
    try:
        (partial / "sfm").mkdir()
        rec.write(partial / "sfm")
        kept = {name: features[name] for name in sorted(in_map)}
        bundle.write_features(partial / "features.h5", kept)
        bundle.check_same_keypoints(pycolmap.Reconstruction(partial / "sfm"), kept)
        (partial / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
        partial.chmod(0o755)  # mkdtemp makes it private
        partial.rename(out_dir)
    except BaseException:
        shutil.rmtree(partial, ignore_errors=True)
        raise
    if against:
        log(
            f"WARNING: this map may be folded. {len(against)} photo(s) point another way in the map "
            f"than their own matches say: {', '.join(against)}"
        )
    # Walls that look the same can fold a map without that warning, see eval/rehearsal.md.
    log(
        f"CHECK: the photos cover {walk[0]:.1f} m x {walk[1]:.1f} m of ground. If that is not the "
        "size of the real walk, the map is folded: do not use it"
    )
    log(f"wrote {out_dir}. Next: confirm the drains, which writes hazards.json")
    return out_dir


def main() -> None:
    parser = argparse.ArgumentParser(description="Build a map bundle from dry-day photos")
    parser.add_argument("photos_dir", type=Path, help="folder with the photos and marks.json")
    parser.add_argument("out_dir", type=Path, help="maps/<map_id>/v<n>")
    parser.add_argument("--captured-on", help="YYYY-MM-DD, if the photos have no EXIF date")
    parser.add_argument(
        "--neighbours",
        type=int,
        help="for pictures from one video: match each only with this many before and after it",
    )
    args = parser.parse_args()
    if args.neighbours is not None and args.neighbours < 1:
        parser.error("--neighbours must be 1 or more")
    build_map(args.photos_dir, args.out_dir, args.captured_on, neighbours=args.neighbours)


if __name__ == "__main__":
    main()

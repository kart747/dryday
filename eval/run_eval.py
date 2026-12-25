"""Measure DryDay on test photos with known drain positions.

1. uv run python -m eval.run_eval split
2. uv run python -m eval.run_eval tune   <photos_dir> maps/<map_id>/v<n>
3. uv run python -m eval.run_eval report <photos_dir> maps/<map_id>/v<n>

`tune` sees only the tuning half and freezes the gate in gate.json. `report` sees only the
other half and writes report.md and results.json. Run `report` once, after everything is frozen.

Too few photos to tune on? Decide it before seeing any result: `split --no-tuning` tests every
photo with the start limits from CONTRACT.md. Skip `tune` then, it refuses.
"""

from __future__ import annotations

import argparse
import json
import math
import time
from collections.abc import Callable
from dataclasses import asdict
from datetime import date
from pathlib import Path

import numpy as np

from core.types import LocalizeResult, MapBundle
from eval import flat_warp
from eval.score import (
    WRONG_M,
    Limits,
    Outcome,
    Summary,
    apply_limits,
    check_hazards,
    judge,
    summarise,
    tune,
)
from eval.splits import OTHER_STREET, Splits, SplitsError, TestPhoto, assign_halves, read_splits
from mapping.bundle import load_bundle
from mapping.capture import load_photo, read_info

EVAL_DIR = Path(__file__).parent
Locator = Callable[[np.ndarray, MapBundle, float | None], LocalizeResult]


def _flat(image, bundle, focal_px):
    return flat_warp.localize(image, bundle)


def _no_mask(image, bundle, focal_px):
    from locate import pipeline

    return pipeline.localize(image, bundle, focal_px=focal_px, use_mask=False)


def _full(image, bundle, focal_px):
    from locate import pipeline

    return pipeline.localize(image, bundle, focal_px=focal_px)


def _no_focal(image, bundle, focal_px):
    """An iPhone photo taken in our app probably arrives without EXIF (issue #19)."""
    return _full(image, bundle, None)


FLAT, FULL = "Flat warp", "Full DryDay"
VERSIONS: dict[str, Locator] = {
    FLAT: _flat,
    "3D without masking": _no_mask,
    FULL: _full,
    "Full DryDay, focal length unknown": _no_focal,
}


def check_photos(photos: list[TestPhoto], photos_dir: Path, bundle: MapBundle) -> None:
    """Find every mistake in the test set before the slow part starts."""
    check_hazards(bundle.hazards)
    known = {hazard.id for hazard in bundle.hazards}
    problems = []
    for photo in photos:
        path = Path(photos_dir) / photo.photo
        if photo.photo in bundle.features:
            problems.append(f"{photo.photo} is in the map. Test photos never go into the map")
        unknown = sorted((photo.drains.keys() | set(photo.nearby_drains)) - known)
        if unknown:
            problems.append(f"{photo.photo}: no such drain {unknown}")
        if not path.exists():
            problems.append(f"{path} is missing")
            continue
        width, height = read_info(path).size
        corners = [corner for px in photo.drains.values() for corner in px]
        if not all(0 <= x <= width and 0 <= y <= height for x, y in corners):
            problems.append(f"{photo.photo}: an outline leaves the photo ({width} x {height})")
    if problems:
        raise SplitsError("\n".join(problems))


def run_photos(
    locator: Locator, photos: list[TestPhoto], photos_dir: Path, bundle: MapBundle
) -> list[Outcome]:
    outcomes = []
    for i, photo in enumerate(photos):
        path = Path(photos_dir) / photo.photo
        image, focal_px = load_photo(path), read_info(path).focal_px
        if i == 0:
            locator(image, bundle, focal_px)  # loads the models, so it is not timed
        start = time.perf_counter()
        result = locator(image, bundle, focal_px)
        outcomes.append(judge(photo, result, bundle.hazards, time.perf_counter() - start))
    return outcomes


def _open_map(splits: Splits, bundle_dir: Path) -> MapBundle:
    bundle = load_bundle(bundle_dir)
    if bundle.info.id != splits.map_id:
        raise SplitsError(f"the truth is for {splits.map_id}, the map is {bundle.info.id}")
    return bundle


def split_photos(splits_path: Path, gate_path: Path, no_tuning: bool) -> Splits:
    """Fill in the halves. Without tuning, also freeze the start limits, so `tune` refuses.

    gate.json remembers the choice, so photos added later are tested too.
    """
    splits = read_splits(splits_path)
    untuned = gate_path.exists() and not json.loads(gate_path.read_text())["tuned_on"]
    if no_tuning and not untuned:
        if gate_path.exists():
            raise FileExistsError(f"{gate_path} exists: the gate was already tuned")
        if any(photo.half == "tune" for photo in splits.photos):
            raise SplitsError(
                "the photos are already split for tuning. Only if `tune` never ran: remove every "
                f'"half" from {splits_path} and split again'
            )
        frozen = {"limits": asdict(Limits()), "tuned_on": []}
        gate_path.write_text(json.dumps(frozen, indent=2) + "\n")
    splits = assign_halves(splits, tuning=not (no_tuning or untuned))
    splits_path.write_text(splits.model_dump_json(indent=2) + "\n")
    return splits


def tune_gate(splits_path: Path, photos_dir: Path, bundle_dir: Path, gate_path: Path) -> Limits:
    if gate_path.exists():
        if not json.loads(gate_path.read_text())["tuned_on"]:
            raise SplitsError("these photos were split with --no-tuning. Run `report` next")
        raise FileExistsError(f"{gate_path} exists: the gate is frozen. Delete it to tune again")
    splits = read_splits(splits_path)
    photos, bundle = splits.half("tune"), _open_map(splits, bundle_dir)
    check_photos(photos, photos_dir, bundle)
    outcomes = run_photos(_full, photos, photos_dir, bundle)
    limits = tune(outcomes)
    left = [apply_limits(o, limits.allow(o.quality)) for o in outcomes]
    frozen = {
        "limits": asdict(limits),
        "tuned_on": sorted(photo.photo for photo in photos),
        "wrong_before": sum(o.wrong is not None for o in outcomes),
        "wrong_after": sum(o.wrong is not None for o in left),
        "located_before": sum(o.located for o in outcomes),
        "located_after": sum(o.located for o in left),
    }
    gate_path.write_text(json.dumps(frozen, indent=2) + "\n")
    return limits


def _metres(value: float | None) -> str:
    if value is None:
        return "no marker shown"
    return f"{value:.2f} m" if math.isfinite(value) else "not on the road"


def _row(name: str, s: Summary) -> str:
    share = f"{s.located} of {s.in_lane} ({s.located / s.in_lane:.0%})" if s.in_lane else "none"
    return (
        f"| {name} | {share} | {_metres(s.median_error_m)} | {_metres(s.worst_error_m)} "
        f"| {s.wrong} of {s.photos} | {s.seconds:.2f} s |"
    )


def _device() -> str:
    import torch

    from locate.features import _device as chosen

    return torch.cuda.get_device_name() if chosen().startswith("cuda") else "CPU"


def render(
    about: str, map_ref: str, frozen: dict, runs: dict[str, list[Outcome]], with_focal: int
) -> str:
    full = runs[FULL]
    head = "| | located | median error | worst error | confident wrong | time per photo |"
    lines = [
        "# DryDay evaluation",
        "",
        f"**Test photos:** {about}",
        "",
        f"Map {map_ref}. {len(full)} photos, none used for the map or for tuning. "
        f"Run on {date.today().isoformat()}, {_device()}.",
        "",
        "## All versions, same photos",
        "",
        head,
        "|---|---|---|---|---|---|",
        *(_row(name, summarise(outcomes)) for name, outcomes in runs.items()),
        "",
        "## Full DryDay by test set",
        "",
        head,
        "|---|---|---|---|---|---|",
    ]
    for name in dict.fromkeys(o.set for o in full):
        label = "other_street (must refuse)" if name == OTHER_STREET else name
        lines.append(_row(label, summarise([o for o in full if o.set == name])))
    lines += ["", "## Every wrong answer", ""]
    wrong = [f"- {n}: `{o.photo}` {o.wrong}" for n, run in runs.items() for o in run if o.wrong]
    lines += wrong or ["None on these photos."]
    limits = ", ".join(f"{name} {value}" for name, value in frozen["limits"].items())
    if frozen["tuned_on"]:
        tuning = (
            f"Tuned on {len(frozen['tuned_on'])} other photos, where it took "
            f"wrong answers from {frozen['wrong_before']} to {frozen['wrong_after']} and located "
            f"photos from {frozen['located_before']} to {frozen['located_after']}."
        )
    else:
        tuning = (
            "Nothing was tuned, because there are too few photos: these are the start limits "
            "from CONTRACT.md, and every test photo is in this report."
        )
    lines += [
        "",
        "## How to read this",
        "",
        "- **Located:** share of photos from the mapped lane that got an answer, right or wrong.",
        f"- **Confident wrong:** the app answered, and the marker was more than {WRONG_M} m off, "
        "a drain in view or within 5 m was not mentioned, a marker had no drain, or the street is not in the map.",
        "- **Error:** largest gap on the road between the marker and the outline a person drew. "
        "It is measured through the camera position the app found, so large errors are rough.",
        "- **Time:** median per photo, without loading the models.",
        f"- **Focal length:** {with_focal} of {len(full)} photos say theirs in EXIF. The "
        "'focal length unknown' row ignores it, because iPhone photos taken in our app "
        "probably arrive without it.",
        f"- **Gate:** {limits}. {tuning} The flat warp has "
        "no position uncertainty or camera height, so it skips those two checks.",
        "",
    ]
    return "\n".join(lines)


def write_report(
    splits_path: Path, photos_dir: Path, bundle_dir: Path, gate_path: Path, out_dir: Path
) -> Path:
    if not gate_path.exists():
        raise FileNotFoundError(f"{gate_path} is missing. Tune and freeze the gate first")
    frozen = json.loads(gate_path.read_text())
    limits = Limits(**frozen["limits"])
    splits = read_splits(splits_path)
    photos = splits.half("test")
    seen = sorted({photo.photo for photo in photos} & set(frozen["tuned_on"]))
    if seen:
        raise SplitsError(f"the gate was tuned on photos in the test half: {seen}")
    bundle = _open_map(splits, bundle_dir)
    check_photos(photos, photos_dir, bundle)

    runs = {}
    for name, locator in VERSIONS.items():
        allow = limits.allow_matches if name == FLAT else limits.allow
        runs[name] = [
            apply_limits(outcome, allow(outcome.quality))
            for outcome in run_photos(locator, photos, photos_dir, bundle)
        ]
    results = {
        "about": splits.about,
        "limits": frozen["limits"],
        "versions": {name: [o.as_json() for o in run] for name, run in runs.items()},
    }
    with_focal = sum(read_info(Path(photos_dir) / p.photo).focal_px is not None for p in photos)
    map_ref = f"{bundle.info.id} v{bundle.info.version}"
    text = render(splits.about, map_ref, frozen, runs, with_focal)
    (out_dir / "results.json").write_text(json.dumps(results, indent=2, allow_nan=False) + "\n")
    report = out_dir / "report.md"
    report.write_text(text)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("command", choices=["split", "tune", "report"])
    parser.add_argument("photos_dir", type=Path, nargs="?")
    parser.add_argument("bundle_dir", type=Path, nargs="?")
    parser.add_argument("--splits", type=Path, default=EVAL_DIR / "splits.json")
    parser.add_argument(
        "--no-tuning", action="store_true", help="with split: test every photo, tune nothing"
    )
    args = parser.parse_args()
    out_dir = args.splits.parent
    if args.no_tuning and args.command != "split":
        parser.error("--no-tuning belongs to split")
    if args.command == "split":
        splits = split_photos(args.splits, out_dir / "gate.json", args.no_tuning)
        halves = [photo.half for photo in splits.photos]
        print(f"{halves.count('tune')} photos to tune on, {halves.count('test')} to test")
        return
    if args.photos_dir is None or args.bundle_dir is None:
        parser.error(f"{args.command} needs photos_dir and bundle_dir")
    paths = (args.splits, args.photos_dir, args.bundle_dir, out_dir / "gate.json")
    if args.command == "tune":
        print(f"frozen in {paths[3]}: {tune_gate(*paths)}")
    else:
        print(f"wrote {write_report(*paths, out_dir)}")


if __name__ == "__main__":
    main()

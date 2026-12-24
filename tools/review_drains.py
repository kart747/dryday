"""A page on this computer where a person marks photos by hand. Nothing here finds a drain.

1. uv run python -m tools.review_drains marks  <photos_dir>                       marks.json
2. uv run python -m tools.review_drains drains <photos_dir> maps/<map_id>/v<n>    drains.json, hazards.json
3. uv run python -m tools.review_drains truth  <photos_dir> maps/<map_id>/v<n>    eval/splits.json

Step 1 comes before the map is built, step 2 after. Step 3 is for the test photos.
"""

from __future__ import annotations

import argparse
import json
import os
from collections.abc import Callable
from pathlib import Path

import numpy as np
from fastapi import Body, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from pydantic import ValidationError
from starlette.middleware.trustedhost import TrustedHostMiddleware

from mapping import anchor, marks
from mapping.bundle import load_bundle
from mapping.capture import list_photos, read_info

PAGE = Path(__file__).with_suffix(".html")
SPLITS = Path(__file__).parents[1] / "eval" / "splits.json"
GOOD_ROAD_SPOTS = 6  # CONTRACT.md asks for this many, 3 is the minimum


def _write_checked(target: Path, data, check: Callable[[Path], object]) -> None:
    """Replace `target` only when `check` accepts the new file, so a mistake loses nothing."""
    partial = target.with_name(f".{target.name}.partial")
    try:
        partial.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        check(partial)
        os.replace(partial, target)
    finally:
        partial.unlink(missing_ok=True)


def _need_text(value, what: str) -> None:
    if not str(value or "").strip():
        raise ValueError(f"{what} is empty")


class Session:
    """One mode of the page: which photos to show and which file to write."""

    mode: str
    target: Path

    def __init__(self, photos_dir: Path):
        self.photos_dir = Path(photos_dir)
        self.photos = {path.name: path for path in list_photos(self.photos_dir)}
        if not self.photos:
            raise ValueError(f"no photos in {photos_dir}")
        self.sizes = {name: read_info(path).size for name, path in self.photos.items()}

    def version(self) -> str:
        """Changes when the file does, so the page never restores clicks made for an older one."""
        return str(self.target.stat().st_mtime_ns) if self.target.exists() else "none"

    def describe(self) -> dict:
        saved = json.loads(self.target.read_text("utf-8")) if self.target.exists() else None
        return {
            "mode": self.mode,
            "target": str(self.target.resolve()),
            "version": self.version(),
            "photos": [{"name": n, "size": self.sizes[n]} for n in self.photos],
            "saved": saved,
        }

    def save(self, data, replace: bool) -> str:
        raise NotImplementedError


class MarksSession(Session):
    mode = "marks"

    def __init__(self, photos_dir: Path):
        super().__init__(photos_dir)
        self.target = self.photos_dir / "marks.json"

    def _check(self, path: Path) -> None:
        found = marks.read_marks(path, self.sizes)
        for spot in [found.scale.a, found.scale.b, *found.road_points]:
            if len({mark.photo for mark in spot}) < 2:
                raise ValueError(f"a spot is marked only in {spot[0].photo}, it needs 2 photos")

    def save(self, data, replace: bool) -> str:
        _write_checked(self.target, data, self._check)
        spots = len(data["road_points"])
        few = "" if spots >= GOOD_ROAD_SPOTS else f" {GOOD_ROAD_SPOTS} or more are better."
        return f"Saved {self.target} with {spots} road spots.{few} Next: build the map."


class DrainsSession(Session):
    mode = "drains"

    def __init__(self, photos_dir: Path, bundle_dir: Path):
        super().__init__(photos_dir)
        self.bundle_dir = Path(bundle_dir)
        self.target = self.photos_dir / "drains.json"
        self.map = anchor.load_map(self.bundle_dir)
        in_map = anchor.photos_in_map(self.map)
        missing = [name for name in in_map if name not in self.photos]
        if missing:
            raise ValueError(f"these map photos are not in {photos_dir}: {missing[:5]}")
        cameras = {image.name: image.camera for image in self.map.images.values()}
        other = [n for n in in_map if self.sizes[n] != (cameras[n].width, cameras[n].height)]
        if other:
            raise ValueError(f"not the photos this map was built from, sizes differ: {other[:5]}")
        self.photos = {name: self.photos[name] for name in in_map}

    def check(self, data: dict) -> str:
        """What the map says about one drain while the person is still clicking."""
        # The two confirmation fields are only here to fill the shape. This is never written.
        drain = anchor.ConfirmedDrain(
            id=data["id"],
            outlines=data["outlines"],
            confirmed_by="nobody yet",
            confirmed_at="0001-01-01",
        )
        hazard = anchor.anchor_drain(self.map, drain)
        corners = np.array(hazard.outline_m)
        sides = np.linalg.norm(corners - np.roll(corners, -1, axis=0), axis=1)
        text = (
            f"The photos agree within {hazard.anchor_spread_m:.2f} m. "
            f"Sides on the road: {', '.join(f'{side:.2f}' for side in sides)} m."
        )
        if any(len(outline.px) < 4 for outline in drain.outlines):
            text += " Use 4 corners, or the evaluation cannot measure this drain."
        return text

    def _check_file(self, path: Path) -> None:
        for entry in json.loads(path.read_text("utf-8")):
            drain = anchor.ConfirmedDrain.model_validate(entry)
            _need_text(drain.confirmed_by, f"{drain.id}: the name of who confirmed it")

    def save(self, data, replace: bool) -> str:
        _write_checked(self.target, data, self._check_file)
        hazards = self.bundle_dir / "hazards.json"
        if hazards.exists() and not replace:
            before = {hazard["id"] for hazard in json.loads(hazards.read_text("utf-8"))}
            gone = sorted(before - {entry["id"] for entry in data})
            raise FileExistsError(
                f"This map already has {len(before)} confirmed drains. Replace them?"
                + (f" This REMOVES {', '.join(gone)}." if gone else "")
            )
        anchor.write_hazards(self.target, self.bundle_dir, replace=replace)
        return f"Saved {len(data)} drains in {self.target} and {hazards}."


class TruthSession(Session):
    mode = "truth"

    def __init__(self, photos_dir: Path, bundle_dir: Path, splits_path: Path = SPLITS):
        super().__init__(photos_dir)
        self.target = Path(splits_path)
        self.bundle = load_bundle(bundle_dir)
        used = sorted(self.photos.keys() & self.bundle.features.keys())
        if used:
            raise ValueError(f"test photos never go into the map, but it has {used[:5]}")

    def describe(self) -> dict:
        saved = super().describe()
        if saved["saved"] and saved["saved"]["map_id"] != self.bundle.info.id:
            raise ValueError(f"{self.target} is for map {saved['saved']['map_id']}")
        drains = [{"id": h.id, "landmark": h.landmark} for h in self.bundle.hazards]
        return saved | {"drains": drains}

    def _check(self, path: Path) -> None:
        from eval.run_eval import check_photos
        from eval.splits import read_splits

        splits = read_splits(path)
        _need_text(splits.about, "what these photos are")
        for photo in splits.photos:
            _need_text(photo.marked_by, f"{photo.photo}: the name of who marked it")
            _need_text(photo.scene, f"{photo.photo}: the scene")
            for drain_id, px in photo.drains.items():
                if not _is_convex_quad(px):
                    raise ValueError(
                        f"{photo.photo}, {drain_id}: click 4 corners in order around the edge, "
                        "with no 3 in a line"
                    )
        check_photos(splits.photos, self.photos_dir, self.bundle)

    def save(self, data, replace: bool) -> str:
        # Halves come from the file and never from the page, so nobody can pick the test photos.
        halves = {}
        if self.target.exists():
            saved = json.loads(self.target.read_text("utf-8"))
            halves = {photo["photo"]: photo.get("half") for photo in saved["photos"]}
        photos = [photo | {"half": halves.get(photo["photo"])} for photo in data["photos"]]
        splits = {"about": data["about"], "map_id": self.bundle.info.id, "photos": photos}
        _write_checked(self.target, splits, self._check)
        return f"Saved {len(photos)} photos in {self.target}. Next: python -m eval.run_eval split"


def _is_convex_quad(px) -> bool:
    if len(px) != 4:
        return False
    corners = np.array(px, float)
    ahead = np.roll(corners, -1, axis=0) - corners
    after = np.roll(ahead, -1, axis=0)
    turns = ahead[:, 0] * after[:, 1] - ahead[:, 1] * after[:, 0]
    return bool((turns > 1).all() or (turns < -1).all())


def _explain(error: ValueError) -> str:
    if not isinstance(error, ValidationError):
        return str(error)
    lines = (f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in error.errors())
    return "\n".join(lines)


def create_app(session: Session) -> FastAPI:
    app = FastAPI(openapi_url=None)
    # Without this, any website open in the browser could reach the page under its own name.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])

    def refuse(status: int, message: str) -> JSONResponse:
        # drains.json can be saved although hazards.json was refused, so the version may be new.
        return JSONResponse({"message": message, "version": session.version()}, status)

    @app.exception_handler(ValueError)
    def mistake(request: Request, error: ValueError):
        return refuse(422, _explain(error))

    @app.exception_handler(FileExistsError)
    def ask_first(request: Request, error: FileExistsError):
        return refuse(409, str(error))

    @app.get("/")
    def page():
        return FileResponse(PAGE)

    @app.get("/api/session")
    def describe():
        return session.describe()

    @app.get("/photo/{name}")
    def photo(name: str):
        if name not in session.photos:
            raise HTTPException(404)
        return FileResponse(session.photos[name])

    if isinstance(session, DrainsSession):

        @app.post("/api/check")
        def check(data: dict = Body()):
            return {"message": session.check(data)}

    @app.post("/api/save")
    def save(data: dict | list = Body(), replace: bool = False):
        return {"message": session.save(data, replace), "version": session.version()}

    return app


def main() -> None:
    import uvicorn

    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("mode", choices=["marks", "drains", "truth"])
    parser.add_argument("photos_dir", type=Path)
    parser.add_argument("bundle_dir", type=Path, nargs="?", help="maps/<map_id>/v<n>")
    parser.add_argument("--splits", type=Path, default=SPLITS, help="only for truth")
    parser.add_argument("--port", type=int, default=8020)
    args = parser.parse_args()
    if args.mode != "marks" and args.bundle_dir is None:
        parser.error(f"{args.mode} needs bundle_dir")
    if args.mode == "marks":
        session = MarksSession(args.photos_dir)
    elif args.mode == "drains":
        session = DrainsSession(args.photos_dir, args.bundle_dir)
    else:
        session = TruthSession(args.photos_dir, args.bundle_dir, args.splits)
    print(f"Open http://localhost:{args.port} in a browser. Stop with Ctrl+C.")
    uvicorn.run(create_app(session), host="127.0.0.1", port=args.port, log_level="warning")


if __name__ == "__main__":
    main()

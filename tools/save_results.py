"""Fill the judges' page with real answers: send photos to the running API and save what it says.

uv run python -m tools.save_results lane01 --photo tarp.jpg "Tarp over the drain" --photo ...

Each run replaces the whole page in web/public/saved. If any photo gets no real answer, nothing
is written. A refusal by the safety checks is a real answer and is saved like the others.

Photos made by someone else need `--credit "Who, and what we changed"`, and `--credit-link NAME URL`
for the source and the licence. The page shows them next to every photo.

`--dry FLOODED DRY` adds a picture from the same spot without the water. The page can then take the
water away under the marker. Only the flooded one is sent to the API.

The saved photos are public. They are small and hold no EXIF, so no GPS, but look at each one
for faces and number plates. This script does not hide them.
"""

from __future__ import annotations

import argparse
import json
import os
import re
from pathlib import Path

import httpx
from PIL import Image

from api.photo import read_photo
from core.types import LocalizeResult
from tools.paint_water import MADE_BY

OUT = Path(__file__).parents[1] / "web" / "public" / "saved"
LONG_SIDE_PX = 1600
TIMEOUT_S = 120
_SOFTWARE = 0x0131


class NotSaved(Exception):
    """Nothing was written, and why."""


def _is_painted(path: Path) -> bool:
    with Image.open(path) as image:
        return image.getexif().get(_SOFTWARE) == MADE_BY or path.stem.endswith("_painted")


def _public_name(path: Path, taken: set[str]) -> str:
    """A name that works in a link, different from the others also on Windows."""
    stem = re.sub(r"[^A-Za-z0-9_-]+", "_", path.stem).strip("_") or "photo"
    name, number = f"{stem}.jpg", 2
    while name.lower() in taken:
        name, number = f"{stem}-{number}.jpg", number + 1
    taken.add(name.lower())
    return name


def _files(entries: list[dict]) -> list[str]:
    """Every picture the entries use, each photo followed by its dry view."""
    return [entry[key] for entry in entries for key in ("photo", "dry") if key in entry]


def _ask(client: httpx.Client, map_id: str, path: Path, data: bytes) -> dict:
    """The API's answer about the original file, which still has its focal length."""
    response = client.post("/v1/localize", files={"photo": data}, data={"map_id": map_id})
    if response.status_code != 200:
        raise NotSaved(f"{path}: the API answered {response.status_code}")
    body = response.json()
    result = LocalizeResult.model_validate(body)
    # Only the safety checks fill in `quality`. Without it the photo was never really checked,
    # and the page must not show that as DryDay refusing a street.
    if result.quality is None:
        raise NotSaved(f"{path}: not checked, the API says {result.reason}")
    return body


def save_results(
    client: httpx.Client,
    map_id: str,
    photos: list[tuple[Path, str]],
    out: Path,
    credit: dict | None = None,
    dry: dict[Path, Path] | None = None,
) -> list[dict]:
    """Replace the page in `out` with these (photo, caption) pairs. Returns its entries.

    `credit` is `{text, links: [{text, url}]}`, for photos that are not ours.
    `dry` has the same view without water for some of the photos.
    """
    dry = dry or {}
    if unknown := dry.keys() - {path for path, _ in photos}:
        raise NotSaved(f"--dry names a photo that is not given with --photo: {sorted(map(str, unknown))}")
    if not client.get("/healthz").raise_for_status().json()["models_loaded"]:
        raise NotSaved("the API has no models loaded, or runs with DRYDAY_STUB=1 (stub answers)")

    out.mkdir(parents=True, exist_ok=True)
    listing = out / "results.json"
    old = json.loads(listing.read_text(encoding="utf-8")) if listing.exists() else []
    # New photos never reuse a name, so the old page stays whole until results.json is replaced.
    taken = {name.lower() for name in [*os.listdir(out), *_files(old)]}

    entries, pictures = [], []
    for path, caption in photos:
        if not caption.strip():
            raise NotSaved(f"{path}: write a caption that says what the photo shows")
        if path.resolve().parent == out.resolve():
            raise NotSaved(f"{path}: use the original photo, not a file from the page's own folder")
        data = path.read_bytes()
        result = _ask(client, map_id, path, data)
        pixels, _ = read_photo(data)
        if _is_painted(path) and not caption.lower().startswith("synthetic"):
            caption = f"Synthetic painted water: {caption}"
        picture = Image.fromarray(pixels)  # from bare pixels, so no metadata can come along
        width, height = picture.size
        picture.thumbnail((LONG_SIDE_PX, LONG_SIDE_PX), Image.Resampling.LANCZOS)
        pictures.append(picture)
        entry = {"photo": _public_name(path, taken)}
        if path in dry:
            pixels, _ = read_photo(dry[path].read_bytes())
            same_view = Image.fromarray(pixels)
            if same_view.size != (width, height):
                raise NotSaved(f"{dry[path]}: not the same size as {path}, so the marker would be off")
            same_view.thumbnail((LONG_SIDE_PX, LONG_SIDE_PX), Image.Resampling.LANCZOS)
            entry["dry"] = _public_name(dry[path], taken)
            pictures.append(same_view)
        entries.append(
            {
                **entry,
                "width": width,
                "height": height,
                "caption": caption,
                "result": result,
                **({"credit": credit} if credit else {}),
            }
        )

    partial = out / ".results.json.partial"
    try:
        for name, picture in zip(_files(entries), pictures, strict=True):
            picture.save(out / name, "JPEG", quality=85)
        text = json.dumps(entries, indent=2, ensure_ascii=False) + "\n"
        partial.write_text(text, encoding="utf-8")
        os.replace(partial, listing)
    except BaseException:  # also Ctrl+C
        for name in [partial.name, *_files(entries)]:
            (out / name).unlink(missing_ok=True)
        raise
    for name in _files(old):
        (out / Path(name).name).unlink(missing_ok=True)
    return entries


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("map_id")
    parser.add_argument(
        "--photo", nargs=2, action="append", required=True, metavar=("FILE", "CAPTION")
    )
    parser.add_argument(
        "--dry", nargs=2, type=Path, action="append", default=[], metavar=("FLOODED", "DRY")
    )
    parser.add_argument("--credit", help="who made the photos, and what we changed")
    parser.add_argument(
        "--credit-link", nargs=2, action="append", default=[], metavar=("NAME", "URL")
    )
    parser.add_argument("--api", default="http://localhost:8000")
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()
    photos = [(Path(file), caption) for file, caption in args.photo]
    links = [{"text": name, "url": url} for name, url in args.credit_link]
    if links and not args.credit:
        parser.error("--credit-link needs --credit")
    if not all(link["url"].startswith("https://") for link in links):
        parser.error("--credit-link needs a URL that starts with https://")
    credit = {"text": args.credit, "links": links} if args.credit else None
    try:
        with httpx.Client(base_url=args.api, timeout=TIMEOUT_S) as client:
            entries = save_results(client, args.map_id, photos, args.out, credit, dict(args.dry))
    except (NotSaved, httpx.HTTPError, OSError, ValueError) as error:
        raise SystemExit(f"Not saved: {error}") from error
    for entry in entries:
        result = entry["result"]
        print(f"{entry['photo']}: {result['status']} {result.get('reason', '')} {result['message']}")
    print(f"Saved in {args.out}. Look at each photo for faces and number plates before you commit.")


if __name__ == "__main__":
    main()

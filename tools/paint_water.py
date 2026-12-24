"""Paint flood water with mirrored buildings on the tarp photos in eval/splits.json.

uv run python -m tools.paint_water <test photos folder>

Every tarp photo gets a copy next to it, `<name>_painted.jpg`, and an entry in splits.json with
the outlines a person already drew. The size and EXIF stay, so the outlines and the focal length
still fit. Painted photos are SYNTHETIC. Look at each one before using it.

The water lies where the mask model sees ground, plus the drain outlines. It is flat, at road
level, and hides the road completely. Mirroring straight down is exact for upright walls and a
level phone, and only roughly right for a tilted one.
"""

from __future__ import annotations

import argparse
import os
import zlib
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageOps

from eval.splits import Splits, TestPhoto, read_splits
from locate.mask import GROUND, class_mask

SPLITS = Path(__file__).parents[1] / "eval" / "splits.json"
MADE_BY = "DryDay tools/paint_water.py: SYNTHETIC painted water"
MUD = np.array([128, 108, 82], np.float32)
MIRROR_FAR, MIRROR_NEAR = 0.8, 0.4  # share of mirror image, the rest is mud
MIN_WATER = 0.05  # of the photo. Less means the ground was not found
_ORIENTATION, _SOFTWARE = 0x0112, 0x0131


def water_cover(ground: np.ndarray, outlines: list) -> np.ndarray:
    """How much water covers each pixel, 0 to 1, with a soft edge. Outlines are fully covered."""
    height, width = ground.shape
    soft = Image.fromarray(ground.astype(np.uint8) * 255)
    # The mask comes from a small image. Its steps would show up in the reflection.
    soft = soft.filter(ImageFilter.GaussianBlur(max(height, width) / 400))
    cover = np.clip(np.asarray(soft, np.float32) / 255 * 4 - 1.5, 0, 1)
    drains = Image.new("L", (width, height))
    for px in outlines:
        ImageDraw.Draw(drains).polygon([tuple(corner) for corner in px], fill=1, outline=1)
    return np.maximum(cover, np.asarray(drains, np.float32))


def _waves(size: tuple[int, int], rng: np.random.Generator) -> np.ndarray:
    """Smooth noise around 0, wide and flat like ripples seen from the side."""
    height, width = size
    total = np.zeros(size, np.float32)
    for rows, columns in ((40, 8), (160, 24)):
        noise = Image.fromarray(rng.normal(size=(rows, columns)).astype(np.float32))
        total += np.asarray(noise.resize((width, height), Image.Resampling.BICUBIC))
    return total / 2


def paint(image: np.ndarray, cover: np.ndarray, seed: int) -> np.ndarray:
    """RGB uint8 photo with water painted wherever `cover` is above 0."""
    height, width = cover.shape
    wet = cover > 0
    if not wet.any():
        return image.copy()
    y, x = np.mgrid[:height, :width].astype(np.int32)

    # In each column, water mirrors what stands right above its own top edge.
    starts = wet.copy()
    starts[1:] &= ~wet[:-1]
    edge = np.maximum.accumulate(np.where(starts, y, 0), axis=0)
    rng = np.random.default_rng(seed)
    swing = (y - edge) * 0.04  # ripples close to the phone look larger
    from_y = np.rint(2 * edge - 1 - y + swing * _waves(cover.shape, rng)).astype(np.int32)
    from_x = np.rint(x + swing * _waves(cover.shape, rng)).astype(np.int32)
    mirror = image[np.clip(from_y, 0, height - 1), np.clip(from_x, 0, width - 1)]

    # Shallow angles, far away, mirror more. Nothing is known above the photo's top edge.
    top = int(np.argmax(wet.any(axis=1)))
    near = (y - top) / max(height - top, 1)
    share = MIRROR_FAR + (MIRROR_NEAR - MIRROR_FAR) * near
    share *= np.clip(from_y / (height * 0.15), 0, 1)
    light = float(image[wet].mean()) / float(MUD.mean())  # a dusk photo gets dark water
    mud = np.clip(MUD * light, 0, 255)

    share, cover = share[..., None].astype(np.float32), cover[..., None]
    water = mirror * share + mud * (1 - share)
    return np.rint(water * cover + image * (1 - cover)).astype(np.uint8)


def paint_file(source: Path, target: Path, outlines: list) -> float:
    """Write the painted copy. Returns the share of the photo that is water now."""
    with Image.open(source) as opened:
        exif, icc = opened.getexif(), opened.info.get("icc_profile")
        kind = "PNG" if opened.format == "PNG" else "JPEG"  # some phone JPEGs open as "MPO"
        image = np.array(ImageOps.exif_transpose(opened).convert("RGB"))
    cover = water_cover(class_mask(image, GROUND), outlines)
    share = float(cover.mean())
    if share < MIN_WATER:
        raise ValueError(f"{source.name}: only {share:.0%} of it looks like ground")
    painted = Image.fromarray(paint(image, cover, zlib.crc32(source.name.encode())))
    exif[_ORIENTATION], exif[_SOFTWARE] = 1, MADE_BY  # the pixels are upright now
    quality = {"quality": 95, "subsampling": 0} if kind == "JPEG" else {}
    painted.save(target, kind, exif=exif, icc_profile=icc, **quality)
    return share


def _write(splits: Splits, path: Path) -> None:
    partial = path.with_name(f".{path.name}.partial")
    partial.write_text(splits.model_dump_json(indent=2) + "\n", encoding="utf-8")
    os.replace(partial, path)


def paint_all(photos_dir: Path, splits_path: Path) -> list[str]:
    """Paint every tarp photo that has no copy yet. Returns the problems, one per photo."""
    splits = read_splits(splits_path)
    listed = {photo.photo for photo in splits.photos}
    problems = []
    for photo in [p for p in splits.photos if p.set == "tarp"]:
        source = Path(photos_dir) / photo.photo
        target = source.with_name(f"{source.stem}_painted{source.suffix}")
        if target.name in listed:
            continue
        if target.exists():
            problems.append(f"{target} exists but is not in {splits_path}. Look at it, then move it")
            continue
        try:
            share = paint_file(source, target, list(photo.drains.values()))
        except (OSError, ValueError) as error:
            problems.append(str(error))
            continue
        # Same phone position, so the same scene, outlines and half.
        copy: TestPhoto = photo.model_copy(update={"photo": target.name, "set": "painted_water"})
        splits.photos.append(copy)
        _write(splits, splits_path)  # after each photo, so a stop in between loses nothing
        print(f"{target}: {share:.0%} water")
    return problems


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("photos_dir", type=Path)
    parser.add_argument("--splits", type=Path, default=SPLITS)
    args = parser.parse_args()
    problems = paint_all(args.photos_dir, args.splits)
    if problems:
        raise SystemExit("Not painted:\n" + "\n".join(problems))


if __name__ == "__main__":
    main()

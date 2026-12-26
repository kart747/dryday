"""Draw a made-up street, dry and flooded, to show the photo check without anyone's photos.

uv run python -m tools.drawn_street data/drawn

NOT EVIDENCE for a real street or a real flood. The street, the water and the drain are drawn by
this file. What it is good for: every position is known exactly, so the marker's error can be
measured, and the pictures belong to nobody, so they can be public. The answers come from the
same models and the same safety gate as for a real photo.

Writes <out>/map with the dry photos, marks.json and drains.json, and <out>/new with photos that
are not in the map.

uv run python -m tools.drawn_street data/drawn --check maps/drawn-street/v1

Draws 20 new flooded photos of the mapped street and 20 of another one, asks the photo check about
each, and prints how far the markers are from the true drain.
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

SIZE = (1600, 1200)
FOCAL_35MM = 26  # like the main camera of a phone
FOCAL_PX = FOCAL_35MM * math.hypot(*SIZE) / math.hypot(36, 24)
PX_PER_M = 170
HALF_WIDTH, WALL_HEIGHT, LENGTH = 2.6, 6.5, 17.0
WATER_M = 0.22
DRAIN = np.array([[0.75, 0, 6.2], [-0.15, 0, 6.2], [-0.15, 0, 7.5], [0.75, 0, 7.5]])  # its corners
SIGNS = ["TEA", "BOOKS", "TAILOR", "MILK", "KEYS", "PAPER", "RICE", "RADIO", "BREAD", "PAINT", "SHOES", "CLOCKS"]
MAPPED, OTHER = 7, 99  # seeds
UP = np.array([0.0, 1.0, 0.0])
# Metres, y up, z along the street, x to the left, so the axes are right-handed like in the maps.


def _grain(rng, picture: Image.Image, strength: float) -> np.ndarray:
    """Fine and coarse noise, because flat colours give no features."""
    pixels = np.asarray(picture, np.float32)
    height, width = pixels.shape[:2]
    noise = rng.normal(0, strength, (height, width, 1))
    for cell in (6, 24, 90):
        small = rng.normal(0, 1, (height // cell + 2, width // cell + 2)).astype(np.float32)
        big = Image.fromarray(small).resize((width, height), Image.Resampling.BICUBIC)
        noise = noise + strength * np.asarray(big)[..., None]
    return np.clip(pixels + noise, 0, 255)


def _colour(rng, low=70, high=215) -> tuple[int, int, int]:
    """Muted, like old paint: mostly one brightness with a little colour."""
    light, tint = rng.uniform(low, high), rng.uniform(-1, 1, 3) * (0.2 * (high - low))
    warm = np.array([10, 0, -12])
    return tuple(int(v) for v in np.clip(light + tint + warm, 0, 255))


def _window(rng, draw, x, y, w, h) -> None:
    frame, glass = _colour(rng), tuple(int(v) for v in rng.integers(25, 80, 3))
    draw.rectangle([x, y, x + w, y + h], fill=frame)
    border = max(6, w // 14)
    draw.rectangle([x + border, y + border, x + w - border, y + h - border], fill=glass)
    columns, rows = int(rng.integers(2, 6)), int(rng.integers(1, 5))
    for i in range(1, columns):
        at = x + w * i / columns
        draw.line([at, y, at, y + h], fill=frame, width=border // 2 + 2)
    for i in range(1, rows):
        at = y + h * i / rows
        draw.line([x, at, x + w, at], fill=frame, width=border // 2 + 2)
    draw.rectangle([x - 12, y + h, x + w + 12, y + h + 14], fill=_colour(rng, 120, 230))


def _wall(rng, width_m: float, height_m: float) -> np.ndarray:
    """A row of different houses."""
    width, height = int(width_m * PX_PER_M), int(height_m * PX_PER_M)
    picture = Image.new("RGB", (width, height))
    draw = ImageDraw.Draw(picture)
    x = 0
    while x < width:
        house = int(rng.uniform(2.3, 3.8) * PX_PER_M)
        base = np.array(_colour(rng, 110, 225))
        draw.rectangle([x, 0, x + house, height], fill=tuple(base.tolist()))
        if rng.random() < 0.5:  # bricks
            brick_h, brick_w = int(rng.integers(13, 22)), int(rng.integers(36, 60))
            for row, top in enumerate(range(0, height, brick_h)):
                for left in range(x - (row % 2) * brick_w // 2, x + house, brick_w):
                    shade = np.clip(base * rng.uniform(0.72, 1.02), 0, 255).astype(int)
                    box = [max(x, left), top, min(x + house, left + brick_w) - 3, top + brick_h - 3]
                    if box[2] > box[0]:
                        draw.rectangle(box, fill=tuple(shade.tolist()))
        door_w, door_h = int(rng.uniform(0.8, 1.15) * PX_PER_M), int(rng.uniform(1.95, 2.3) * PX_PER_M)
        door_x = x + int(rng.uniform(0.1, 0.9) * (house - door_w))
        door = _colour(rng, 40, 170)
        draw.rectangle([door_x - 9, height - door_h - 9, door_x + door_w + 9, height], fill=_colour(rng))
        draw.rectangle([door_x, height - door_h, door_x + door_w, height], fill=door)
        for i in range(int(rng.integers(2, 5))):
            top = height - door_h + 18 + i * door_h // 5
            draw.rectangle([door_x + 16, top, door_x + door_w - 16, top + door_h // 7], outline=_colour(rng), width=5)
        for top_m in (1.1, 3.4):
            for _ in range(2):
                w, h = int(rng.uniform(0.6, 1.1) * PX_PER_M), int(rng.uniform(0.8, 1.3) * PX_PER_M)
                left, top = x + int(rng.uniform(0.05, 0.95) * (house - w)), int(top_m * PX_PER_M)
                if top_m < 3 or left + w < door_x or left > door_x + door_w:
                    _window(rng, draw, left, top, w, h)
        sign_y = height - door_h - int(0.62 * PX_PER_M)
        sign_w = int(rng.uniform(1.3, 2.0) * PX_PER_M)
        sign_x = x + int(rng.uniform(0, 1) * (house - sign_w))
        draw.rectangle([sign_x, sign_y, sign_x + sign_w, sign_y + int(0.46 * PX_PER_M)], fill=_colour(rng, 20, 120))
        font = ImageFont.load_default(size=int(0.36 * PX_PER_M))
        draw.text((sign_x + 14, sign_y + 4), str(rng.choice(SIGNS)), fill=_colour(rng, 200, 255), font=font)
        for _ in range(4):  # posters
            w, h = int(rng.uniform(0.2, 0.45) * PX_PER_M), int(rng.uniform(0.3, 0.6) * PX_PER_M)
            left, top = x + int(rng.uniform(0, 1) * (house - w)), height - int(rng.uniform(0.9, 1.9) * PX_PER_M)
            draw.rectangle([left, top, left + w, top + h], fill=_colour(rng, 150, 250))
            for _ in range(5):
                a, b = np.sort(rng.integers(0, w, 2)), np.sort(rng.integers(0, h, 2))
                shape = [left + int(a[0]), top + int(b[0]), left + int(a[1]) + 2, top + int(b[1]) + 2]
                (draw.ellipse if rng.random() < 0.5 else draw.rectangle)(shape, fill=_colour(rng, 20, 240))
        for _ in range(3):  # cracks and cables
            points = np.cumsum(rng.normal(0, 22, (9, 2)), axis=0) + [x + rng.uniform(0, house), rng.uniform(0, height)]
            draw.line([tuple(p) for p in points.tolist()], fill=_colour(rng, 20, 110), width=3)
        x += house
    return _grain(rng, picture, 6)


def _road(rng, width_m: float, length_m: float, drain: bool) -> np.ndarray:
    """Seen from above, far end at the top, left side at the left."""
    width, height = int(width_m * PX_PER_M), int(length_m * PX_PER_M)
    picture = Image.new("RGB", (width, height), (118, 113, 106))
    draw = ImageDraw.Draw(picture)
    for _ in range(170):
        x, y, r = rng.uniform(0, width), rng.uniform(0, height), rng.uniform(4, 60)
        shade = int(rng.integers(82, 146))
        draw.ellipse([x - r, y - r * 0.6, x + r, y + r * 0.6], fill=(shade, shade - 3, shade - 9))
    for _ in range(60):
        points = np.cumsum(rng.normal(0, 26, (8, 2)), axis=0) + [rng.uniform(0, width), rng.uniform(0, height)]
        draw.line([tuple(p) for p in points.tolist()], fill=(66, 63, 60), width=3)
    if drain:
        left, right = ((width_m / 2 - DRAIN[:, 0].max()) * PX_PER_M, (width_m / 2 - DRAIN[:, 0].min()) * PX_PER_M)
        top, bottom = (length_m - DRAIN[:, 2].max()) * PX_PER_M, (length_m - DRAIN[:, 2].min()) * PX_PER_M
        draw.rectangle([left - 14, top - 14, right + 14, bottom + 14], fill=(168, 164, 156))
        draw.rectangle([left, top, right, bottom], fill=(13, 13, 15))
        for i in range(5):  # light on the wall inside, so it reads as a hole
            draw.line([left + 6, top + 6 + i * 7, right - 6, top + 6 + i * 7], fill=(62 - i * 10,) * 3, width=6)
    return _grain(rng, picture, 5)


class Street:
    """Flat pieces in 3D: top left corner, the way to the right, the way down, and a picture."""

    def __init__(self, seed: int, drain: bool):
        import torch

        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        rng = np.random.default_rng(seed)
        self.pieces = []
        w, h, z = HALF_WIDTH, WALL_HEIGHT, LENGTH
        self._add([w, h, 0], [0, 0, z], [0, -h, 0], _wall(rng, z, h))
        self._add([-w, h, z], [0, 0, -z], [0, -h, 0], _wall(rng, z, h))
        self._add([w, h, z], [-2 * w, 0, 0], [0, -h, 0], _wall(rng, 2 * w, h))
        self._add([w, 0, z], [-2 * w, 0, 0], [0, 0, -z], _road(np.random.default_rng(seed + 1), 2 * w, z, drain))
        # Balconies, steps and pillars, so the street is not only flat walls.
        for _ in range(16):
            side = rng.choice([-1, 1])
            at, deep = rng.uniform(2.5, z - 1.2), rng.uniform(0.15, 0.55)
            kind = rng.integers(3)
            low, high, wide = [(2.7, 3.3, 1.3), (0, 0.32, 1.0), (0, 2.6, 0.28)][kind]
            self._box(rng, side, at, at + wide, low, high, deep)

    def _add(self, corner, right, down, picture) -> None:
        import torch

        put = lambda v: torch.tensor(np.asarray(v, np.float32), device=self.device)  # noqa: E731
        self.pieces.append((put(corner), put(right), put(down), put(picture)))

    def _box(self, rng, side, z0, z1, y0, y1, deep) -> None:
        paint = Image.new("RGB", (220, 220), _colour(rng, 90, 210))
        draw = ImageDraw.Draw(paint)
        for _ in range(12):
            a, b = np.sort(rng.integers(0, 220, 2)), np.sort(rng.integers(0, 220, 2))
            draw.rectangle([int(a[0]), int(b[0]), int(a[1]), int(b[1])], outline=_colour(rng, 30, 230), width=5)
        face = _grain(rng, paint, 6)
        wall, front = side * HALF_WIDTH, side * (HALF_WIDTH - deep)
        length, tall, out = z1 - z0, y1 - y0, wall - front
        near, far = (z0, length) if side > 0 else (z1, -length)
        self._add([front, y1, near], [0, 0, far], [0, -tall, 0], face)
        self._add([max(wall, front), y1, z0], [-abs(out), 0, 0], [0, -tall, 0], face)
        self._add([max(wall, front), y1, z1], [-abs(out), 0, 0], [0, 0, -length], face)
        self._add([max(wall, front), y0, z1], [-abs(out), 0, 0], [0, 0, -length], face)

    def look(self, origin, rays, start=1e-3):
        """Colour (N, 3) and distance along each ray, from `start` on. Sky where nothing is hit."""
        import torch

        best = torch.full(rays.shape[:1], 1e9, device=self.device)
        lift = (rays[:, 1] / rays.norm(dim=1)).clamp(0, 1)[:, None]
        colour = torch.tensor([205.0, 210, 214], device=self.device) - 45 * lift
        for corner, right, down, picture in self.pieces:
            normal = torch.linalg.cross(right, down)
            along = ((corner - origin) @ normal) / (rays @ normal)
            hit = origin + rays * along[:, None] - corner
            u, v = hit @ right / (right @ right), hit @ down / (down @ down)
            seen = (along > start) & (along < best) & (u >= 0) & (u < 1) & (v >= 0) & (v < 1)
            height, width = picture.shape[:2]
            colour[seen] = picture[(v[seen] * height).long(), (u[seen] * width).long()]
            best = torch.where(seen, along, best)
        return colour, best


def camera(x: float, y: float, z: float, yaw: float, pitch: float):
    """Rotation and translation, map to camera. Yaw to the left and pitch down, in degrees."""
    yaw, pitch = math.radians(yaw), math.radians(pitch)
    forward = np.array([math.sin(yaw) * math.cos(pitch), -math.sin(pitch), math.cos(yaw) * math.cos(pitch)])
    right = np.cross(forward, UP)
    right /= np.linalg.norm(right)
    rotation = np.array([right, np.cross(forward, right), forward])
    return rotation, -rotation @ np.array([x, y, z])


def draw(street: Street, pose, flooded: bool, seed: int, samples: int = 2) -> Image.Image:
    """One photo. A flood covers the road, mirrors the houses and hides the drain."""
    import torch

    rotation, translation = pose
    width, height = SIZE[0] * samples, SIZE[1] * samples
    put = lambda v: torch.tensor(np.asarray(v, np.float32), device=street.device)  # noqa: E731
    origin = put(-rotation.T @ translation)
    y, x = torch.meshgrid(torch.arange(height, device=street.device), torch.arange(width, device=street.device), indexing="ij")
    flat = torch.stack([(x + 0.5) / samples - SIZE[0] / 2, (y + 0.5) / samples - SIZE[1] / 2, torch.full_like(x, 1, dtype=torch.float32) * FOCAL_PX], -1)
    rays = flat.reshape(-1, 3) @ put(rotation)
    colour, distance = street.look(origin, rays)
    if flooded:
        along = (WATER_M - origin[1]) / rays[:, 1]
        wet = (along > 0) & (along < distance)
        at = origin + rays[wet] * along[wet, None]
        wave = 0.012 * (torch.sin(at[:, 0] * 23 + 5 * torch.sin(at[:, 2] * 7)) + torch.sin(at[:, 2] * 31 + at[:, 0] * 9))
        ray = rays[wet] / rays[wet].norm(dim=1, keepdim=True)
        mirrored = ray * put([1, -1, 1]) + torch.stack([wave, torch.zeros_like(wave), wave], -1)
        # They seem to come from the camera's mirror image. What lies before the water is skipped,
        # or the road and the drain would shine through from below.
        below = put([1, -1, 1]) * origin + put([0, 2 * WATER_M, 0])
        seen, _ = street.look(below, mirrored, along[wet] * rays[wet].norm(dim=1))
        share = (0.12 + 0.75 * (1 - ray[:, 1].abs()) ** 4)[:, None]
        mud = put([112, 88, 60]) + 260 * wave[:, None]
        colour[wet] = mud * (1 - share) + seen * share
        colour = colour * put([0.80, 0.83, 0.88])  # a dull, rainy day
    pixels = colour.reshape(height, width, 3).reshape(SIZE[1], samples, SIZE[0], samples, 3).mean((1, 3))
    noise = np.random.default_rng(seed).normal(0, 3, (SIZE[1], SIZE[0], 3))
    return Image.fromarray(np.clip(pixels.cpu().numpy() + noise, 0, 255).astype(np.uint8))


def save(picture: Image.Image, path: Path) -> None:
    exif = Image.Exif()
    exif[0x010E] = "Drawn by tools/drawn_street.py. Not a real street."
    details = exif.get_ifd(0x8769)
    details[0xA405] = FOCAL_35MM
    details[0x920A] = FOCAL_35MM / 6.0
    details[0x9003] = "2026:12:26 12:00:00"
    picture.save(path, "JPEG", quality=93, exif=exif)


def project(pose, points: np.ndarray) -> np.ndarray:
    """Pixels, with NaN for points behind the camera or outside the photo."""
    rotation, translation = pose
    at = points @ rotation.T + translation
    with np.errstate(divide="ignore", invalid="ignore"):
        px = at[:, :2] / at[:, 2:] * FOCAL_PX + np.array(SIZE) / 2
    outside = (at[:, 2] < 0.3) | (px < 0).any(1) | (px > SIZE).any(1)
    px[outside] = np.nan
    return px


# (name, street, flooded, camera). None of these is in the map.
NEW = [
    ("flood-1", "mapped", True, (0.5, 1.55, 1.7, -4, 10)),
    ("dry-1", "mapped", False, (0.5, 1.55, 1.7, -4, 10)),
    ("flood-2", "mapped", True, (-0.9, 1.42, 3.0, 9, 13)),
    ("dry-2", "mapped", False, (-0.9, 1.42, 3.0, 9, 13)),
    ("other-street", "other", True, (0.3, 1.5, 2.0, -3, 10)),
]


def random_camera(rng):
    """Someone standing in the street, looking along it."""
    return camera(rng.uniform(-1.4, 1.4), rng.uniform(1.35, 1.7), rng.uniform(0.6, 4.2), rng.uniform(-15, 15), rng.uniform(5, 15))


def marker_error(outline_px, pose) -> float:
    """Metres on the road from the middle of the marker to the middle of the true drain."""
    rotation, translation = pose
    centre = -rotation.T @ translation
    rays = np.c_[(np.array(outline_px) - np.array(SIZE) / 2) / FOCAL_PX, np.ones(len(outline_px))] @ rotation
    corners = centre - rays * (centre[1] / rays[:, 1])[:, None]
    return float(np.linalg.norm(corners.mean(0) - DRAIN.mean(0)))


def check(bundle_dir: Path, count: int = 20) -> None:
    from api import locating
    from mapping.bundle import load_bundle

    bundle = load_bundle(bundle_dir)
    locating.load_models()
    rng = np.random.default_rng(5)
    for title, street in [("the mapped street", Street(MAPPED, True)), ("another street", Street(OTHER, False))]:
        located, errors = 0, []
        for i in range(count):
            pose = random_camera(rng)
            photo = np.asarray(draw(street, pose, True, 2000 + i))
            result = locating.locate(photo, bundle, FOCAL_PX)
            located += result.status == "located"
            whole = np.isfinite(project(pose, DRAIN)).all()  # else the marker is cut at the photo's edge
            errors += [marker_error(h.outline_px, pose) for h in result.hazards or [] if whole]
        print(f"{title}, flooded: {located} of {count} located", end="")
        print(f", marker error median {np.median(errors):.3f} m, worst {max(errors):.3f} m, {len(errors)} markers" if errors else "")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("out", type=Path)
    parser.add_argument("--check", type=Path, metavar="MAP", help="measure the photo check on this map instead")
    args = parser.parse_args()
    if args.check:
        return check(args.check)
    out = args.out
    for folder in ("map", "new"):
        (out / folder).mkdir(parents=True)
    street, other = Street(MAPPED, drain=True), Street(OTHER, drain=False)

    rng = np.random.default_rng(1)
    poses = {}
    for i in range(48):
        z, side = 0.4 + 9.5 * (i // 3) / 15, [1.1, 0, -1.1][i % 3]
        where = (side + rng.normal(0, 0.1), 1.5 + rng.normal(0, 0.06), z, [-14, 0, 14][i % 3] + rng.normal(0, 3), 9 + rng.normal(0, 2))
        name = f"dry-{i:03d}.jpg"
        poses[name] = camera(*where)
        save(draw(street, poses[name], False, i), out / "map" / name)

    def marks(point, most=4):
        seen = [(name, project(pose, np.array([point]))[0]) for name, pose in poses.items()]
        seen = [{"photo": name, "px": px.round(1).tolist()} for name, px in seen if np.isfinite(px).all()]
        return [seen[i] for i in np.linspace(0, len(seen) - 1, most).round().astype(int)]

    road = [(1.6, 0, 5.0), (-1.6, 0, 5.5), (1.5, 0, 8.0), (-1.5, 0, 9.0), (1.4, 0, 11.0), (-1.4, 0, 12.0)]
    scale = {"distance_m": 3.0, "a": marks((-1.2, 0, 5.0)), "b": marks((-1.2, 0, 8.0))}
    (out / "map" / "marks.json").write_text(json.dumps({"scale": scale, "road_points": [marks(p) for p in road]}))
    outlines = [
        {"photo": name, "px": px.round(1).tolist()}
        for name, pose in poses.items()
        if np.isfinite(px := project(pose, DRAIN)).all()
    ]
    drain = {"id": "drawn-01", "outlines": [outlines[i] for i in (0, len(outlines) // 2, -1)],
             "confirmed_by": "nobody, a drawn drain", "confirmed_at": "2026-12-26"}  # fmt: skip
    (out / "map" / "drains.json").write_text(json.dumps([drain]))

    for i, (name, which, flooded, where) in enumerate(NEW):
        pose = camera(*where)
        save(draw({"mapped": street, "other": other}[which], pose, flooded, 900 + i), out / "new" / f"{name}.jpg")
    print(f"48 dry photos and {len(NEW)} new ones in {out}")


if __name__ == "__main__":
    main()

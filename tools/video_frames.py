"""Turn one phone video into map photos: the sharpest picture of each part of the video.

uv run python -m tools.video_frames <video> <map photos folder>

One slow walk with the camera running replaces taking many photos. The folder then goes the same way
as a folder of photos. See "Map a street" in README.
"""

from __future__ import annotations

import argparse
import mmap
import struct
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import cv2
from PIL import Image

from mapping.capture import list_photos, sharpness

PER_SECOND = 2.0
JPEG_QUALITY = 95


def local_day(utc: datetime) -> date:
    return utc.astimezone().date()


def day_in(video: Path) -> str | None:
    """The day in the header of an MP4 or MOV file, or None. The header has it in UTC."""
    with open(video, "rb") as file, mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ) as data:
        at = data.rfind(b"mvhd")
        if at < 0 or at + 16 > len(data):
            return None
        wide = data[at + 4] == 1
        (seconds,) = struct.unpack(">Q" if wide else ">I", data[at + 8 : at + (16 if wide else 12)])
    try:
        filmed = datetime(1904, 1, 1, tzinfo=timezone.utc) + timedelta(seconds=seconds)
    except OverflowError:
        return None
    return local_day(filmed).isoformat() if filmed.year > 1990 else None


def _sharpest(video: Path, per_second: float):
    """Yields (seconds, RGB image) once for each part of 1/per_second seconds."""
    reader = cv2.VideoCapture(str(video))
    try:
        fps = reader.get(cv2.CAP_PROP_FPS)
        if not reader.isOpened() or not fps > 0:
            raise ValueError(f"{video} can't be read as a video")
        part, best = 0, None
        index = 0
        while True:
            ok, frame = reader.read()  # already turned the way the phone was held
            if not ok:
                break
            seconds = index / fps
            index += 1
            if int(seconds * per_second) != part and best:
                yield best[1:]
                best = None
            part = int(seconds * per_second)
            image = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            score = sharpness(image)
            if best is None or score > best[0]:
                best = (score, seconds, image)
        if best:
            yield best[1:]
    finally:
        reader.release()


def extract(
    video: Path, out_dir: Path, per_second: float = PER_SECOND, filmed_on: str | None = None
) -> list[Path]:
    video, out_dir = Path(video), Path(out_dir)
    if out_dir.exists() and list_photos(out_dir):
        raise FileExistsError(f"{out_dir} already has photos. Use a new folder for each video")
    day = date.fromisoformat(filmed_on).isoformat() if filmed_on else day_in(video)
    if not day:
        raise ValueError("the video does not say when it was filmed. Pass --filmed-on YYYY-MM-DD")
    exif = Image.Exif()
    exif.get_ifd(0x8769)[0x9003] = f"{day.replace('-', ':')} 00:00:00"  # the map shows its age
    written = []
    for seconds, image in _sharpest(video, per_second):
        out_dir.mkdir(parents=True, exist_ok=True)
        path = out_dir / f"video-{seconds:07.2f}s.jpg"
        Image.fromarray(image).save(path, quality=JPEG_QUALITY, exif=exif)
        written.append(path)
    if not written:
        raise ValueError(f"{video} can't be read as a video")
    return written


def main() -> None:
    parser = argparse.ArgumentParser(description="Turn one phone video into map photos")
    parser.add_argument("video", type=Path)
    parser.add_argument("photos_dir", type=Path, help="new folder for the pictures")
    parser.add_argument("--per-second", type=float, default=PER_SECOND)
    parser.add_argument("--filmed-on", help="YYYY-MM-DD, if the video does not say it")
    args = parser.parse_args()
    written = extract(args.video, args.photos_dir, args.per_second, args.filmed_on)
    print(f"wrote {len(written)} pictures to {args.photos_dir}")


if __name__ == "__main__":
    main()

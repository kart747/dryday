"""Pictures that a phone picked out of a video of a drain, added to its report.

The server never builds a map from them by itself: a person has to mark the scale, the road and the
drain. It only keeps them as a folder that `tools.review_drains` and `mapping.reconstruct` can use.
"""

from __future__ import annotations

import re
import shutil
import sqlite3
import uuid
from datetime import date, timedelta
from pathlib import Path

from PIL import Image
from pydantic import BaseModel

MIN_PICTURES, MAX_PICTURES = 10, 130  # 5 to 60 seconds, 2 each second
COST = 10  # one video counts as this many reports in the hourly limit

TABLE = """
CREATE TABLE IF NOT EXISTS videos (
    id TEXT PRIMARY KEY, drain_id TEXT NOT NULL REFERENCES drains(id), person TEXT NOT NULL,
    filmed_on TEXT NOT NULL, note TEXT
);
"""
_NAME = re.compile(r"video-\d{4}\.\d\ds\.jpg")  # the second it was taken, so names sort by time


class Video(BaseModel):
    id: str
    pictures: int
    filmed_on: str
    note: str | None  # a length that the person knows, for the scale


class Sent(BaseModel):
    pictures: int


def check(names: list[str | None], filmed_on: date) -> None:
    if not MIN_PICTURES <= len(names) <= MAX_PICTURES:
        raise ValueError(f"Send {MIN_PICTURES} to {MAX_PICTURES} pictures")
    if len(set(names)) != len(names) or not all(name and _NAME.fullmatch(name) for name in names):
        raise ValueError("Each picture needs its own name, such as video-0001.50s.jpg")
    if filmed_on > date.today() + timedelta(days=1):  # the phone can be in another time zone
        raise ValueError("The day it was filmed is in the future")


def write(root: Path, pictures: dict[str, bytes], filmed_on: date) -> str:
    """A new folder with all the pictures, or nothing. `pictures` are cleaned JPEGs."""
    exif = Image.Exif()
    exif.get_ifd(0x8769)[0x9003] = f"{filmed_on:%Y:%m:%d} 00:00:00"  # the map shows its age
    video_id = f"v-{uuid.uuid4().hex[:12]}"
    partial = root / f".{video_id}"
    partial.mkdir(parents=True)
    try:
        for name, data in pictures.items():
            (partial / name).write_bytes(_with_exif(data, exif.tobytes()))
        partial.rename(root / video_id)
    except BaseException:
        shutil.rmtree(partial, ignore_errors=True)
        raise
    return video_id


def _with_exif(jpeg: bytes, exif: bytes) -> bytes:
    """Puts the EXIF block after the start mark, so the picture is not compressed once more."""
    return jpeg[:2] + b"\xff\xe1" + (len(exif) + 2).to_bytes(2, "big") + exif + jpeg[2:]


def delete(root: Path, rows: list[sqlite3.Row]) -> None:
    for row in rows:
        shutil.rmtree(root / row["id"], ignore_errors=True)


def listed(root: Path, rows: list[sqlite3.Row]) -> dict[str, list[Video]]:
    """By drain."""
    found: dict[str, list[Video]] = {}
    for row in rows:
        count = len(list((root / row["id"]).glob("video-*.jpg")))
        video = Video(id=row["id"], pictures=count, filmed_on=row["filmed_on"], note=row["note"])
        found.setdefault(row["drain_id"], []).append(video)
    return found

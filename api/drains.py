"""Drains that people report, how far each one is trusted, and the review. One SQLite file.

A drain is "reported" until a reviewer confirms it or PEOPLE_NEEDED phones have reported it. Only
confirmed drains are spoken to riders. A person saying "it is covered now" never removes a warning,
because a wrong one could hurt somebody. Only a reviewer removes a drain.
"""

from __future__ import annotations

import hmac
import io
import os
import sqlite3
import uuid
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Form, Header, HTTPException, UploadFile
from fastapi.responses import FileResponse
from PIL import Image, ImageOps
from pydantic import BaseModel, Field

PEOPLE_NEEDED = 3
PHOTO_SIDE_PX = 1600
MAX_LISTED = 5000

Person = Annotated[str, Field(pattern=r"^[A-Za-z0-9-]{8,64}$")]  # random, made by the web app
Side = Literal["left", "right"]

_TABLES = """
CREATE TABLE IF NOT EXISTS drains (
    id TEXT PRIMARY KEY, lat REAL NOT NULL, lon REAL NOT NULL, side TEXT, heading REAL,
    review TEXT  -- NULL, 'people' (enough phones), 'confirmed' or 'removed' (by a reviewer)
);
CREATE TABLE IF NOT EXISTS sightings (
    drain_id TEXT NOT NULL REFERENCES drains(id), person TEXT NOT NULL,
    open INTEGER NOT NULL, at TEXT NOT NULL, photo TEXT,
    PRIMARY KEY (drain_id, person)  -- one voice per phone, the latest counts
);
"""
_LIST = """
SELECT d.id, d.lat, d.lon, d.side, d.heading, d.review,
       COALESCE(SUM(s.open), 0) AS people, COALESCE(SUM(1 - s.open), 0) AS covered,
       MAX(CASE WHEN s.open THEN s.at END) AS last_seen
FROM drains d LEFT JOIN sightings s ON s.drain_id = d.id
WHERE d.review IS NOT 'removed' {where} GROUP BY d.id ORDER BY MAX(s.at) DESC LIMIT ?
"""


class Drain(BaseModel):
    id: str
    lat: float
    lon: float
    side: Side | None  # for someone who travels in the direction `heading`
    heading: float | None
    trust: Literal["reported", "confirmed"]
    people: int  # phones that say it is open
    covered: int  # phones that say it is covered now
    last_seen: str | None


class ReviewItem(Drain):
    reviewed: bool
    photos: list[str]


class Seen(BaseModel):
    person: Person
    open: bool


class Decision(BaseModel):
    decision: Literal["confirmed", "removed"]


class UnreadableReportPhoto(ValueError):
    pass


def clean_photo(data: bytes) -> bytes:
    """A smaller JPEG without the original's EXIF, which can hold the place, time and phone."""
    try:
        with Image.open(io.BytesIO(data)) as opened:
            image = ImageOps.exif_transpose(opened).convert("RGB")
        image.thumbnail((PHOTO_SIDE_PX, PHOTO_SIDE_PX))
        # A new picture, so nothing but the pixels is carried over.
        plain = Image.new("RGB", image.size)
        plain.paste(image)
        out = io.BytesIO()
        plain.save(out, "JPEG", quality=85)
    except Exception as error:  # Pillow raises many types for damaged files
        raise UnreadableReportPhoto(str(error)) from error
    return out.getvalue()


class Store:
    def __init__(self, folder: Path):
        self.folder = Path(folder)
        self.file = self.folder / "drains.db"

    def _open(self) -> sqlite3.Connection:
        (self.folder / "photos").mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(self.file, timeout=10)
        db.row_factory = sqlite3.Row
        db.executescript(_TABLES)
        return db

    def _rows(self, where: str = "", values: tuple = ()) -> list[dict]:
        if not self.file.exists():
            return []  # nothing reported yet, so don't make a file just by looking
        with closing(self._open()) as db:
            rows = db.execute(_LIST.format(where=where), (*values, MAX_LISTED)).fetchall()
        return [
            {
                **dict(row),
                "trust": "confirmed"
                if row["review"] in ("people", "confirmed")
                else "reported",
            }
            for row in rows
        ]

    def all(self) -> list[Drain]:
        return [Drain(**row) for row in self._rows()]

    def get(self, drain_id: str) -> Drain | None:
        rows = self._rows("AND d.id = ?", (drain_id,))
        return Drain(**rows[0]) if rows else None

    def same_report(self, lat: float, lon: float, person: str) -> str | None:
        """The drain this phone already reported at exactly this place: a resend after a lost answer."""
        if not self.file.exists():
            return None
        with closing(self._open()) as db:
            row = db.execute(
                """SELECT d.id FROM drains d JOIN sightings s ON s.drain_id = d.id
                WHERE d.lat = ? AND d.lon = ? AND s.person = ? AND d.review IS NOT 'removed'""",
                (lat, lon, person),
            ).fetchone()
        return row and row["id"]

    def add(self, lat, lon, side, heading) -> str:
        drain_id = f"d-{uuid.uuid4().hex[:12]}"
        with closing(self._open()) as db, db:
            db.execute(
                "INSERT INTO drains (id, lat, lon, side, heading) VALUES (?, ?, ?, ?, ?)",
                (drain_id, lat, lon, side, heading),
            )
        return drain_id

    def see(self, drain_id: str, person: str, is_open: bool, photo: bytes | None = None) -> None:
        name = None
        if photo:
            name = f"{uuid.uuid4().hex}.jpg"
            (self.folder / "photos").mkdir(parents=True, exist_ok=True)
            (self.folder / "photos" / name).write_bytes(photo)
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with closing(self._open()) as db, db:
            db.execute(
                """INSERT INTO sightings (drain_id, person, open, at, photo) VALUES (?, ?, ?, ?, ?)
                ON CONFLICT (drain_id, person) DO UPDATE SET open = excluded.open, at = excluded.at,
                photo = COALESCE(excluded.photo, photo)""",
                (drain_id, person, int(is_open), now, name),
            )
            # Written down, so that one of them saying "covered" later does not silence the warning.
            db.execute(
                """UPDATE drains SET review = 'people' WHERE id = ? AND review IS NULL AND ? <=
                (SELECT COUNT(*) FROM sightings WHERE drain_id = ? AND open)""",
                (drain_id, PEOPLE_NEEDED, drain_id),
            )

    def review_list(self) -> list[ReviewItem]:
        """Drains nobody reviewed, then those that people say are covered now."""
        rows = [r for r in self._rows() if r["review"] != "confirmed" or r["covered"]]
        if not rows:
            return []
        with closing(self._open()) as db:
            found = db.execute("SELECT drain_id, photo FROM sightings WHERE photo NOT NULL").fetchall()
        photos: dict[str, list[str]] = {}
        for row in found:
            photos.setdefault(row["drain_id"], []).append(row["photo"])
        return [
            ReviewItem(**row, reviewed=row["review"] == "confirmed", photos=photos.get(row["id"], []))
            for row in rows
        ]

    def decide(self, drain_id: str, decision: str) -> None:
        with closing(self._open()) as db, db:
            db.execute("UPDATE drains SET review = ? WHERE id = ?", (decision, drain_id))
            if decision == "confirmed":  # the reviewer has seen the "covered" votes and disagrees
                db.execute("DELETE FROM sightings WHERE drain_id = ? AND open = 0", (drain_id,))

    def photo(self, name: str) -> Path | None:
        """Only names from the database, so a made-up name can't reach another file."""
        if not self.file.exists():
            return None
        with closing(self._open()) as db:
            known = db.execute("SELECT 1 FROM sightings WHERE photo = ?", (name,)).fetchone()
        path = self.folder / "photos" / name
        return path if known and path.is_file() else None


def reviewer(x_review_key: Annotated[str | None, Header()] = None) -> None:
    key = os.environ.get("DRYDAY_REVIEW_KEY") or ""
    if not key:
        raise HTTPException(403, "Reviewing is off. Set DRYDAY_REVIEW_KEY on the server.")
    if not hmac.compare_digest((x_review_key or "").encode(), key.encode()):
        raise HTTPException(403, "Wrong review key")


def make_router(store: Store) -> APIRouter:
    router = APIRouter()

    def existing(drain_id: str) -> Drain:
        drain = store.get(drain_id)
        if drain is None:
            raise HTTPException(404, "No such drain")
        return drain

    @router.get("/v1/drains")
    def list_drains() -> list[Drain]:
        return store.all()

    @router.post("/v1/drains")
    def report(
        lat: Annotated[float, Form(ge=-90, le=90, allow_inf_nan=False)],
        lon: Annotated[float, Form(ge=-180, le=180, allow_inf_nan=False)],
        person: Annotated[Person, Form()],
        side: Annotated[Side | None, Form()] = None,
        heading: Annotated[float | None, Form(ge=0, le=360, allow_inf_nan=False)] = None,
        same_as: Annotated[str | None, Form()] = None,
        photo: UploadFile | None = None,
    ) -> Drain:
        """A new drain, or one more person for the drain `same_as`."""
        try:
            picture = clean_photo(photo.file.read()) if photo else None
        except UnreadableReportPhoto:
            raise HTTPException(422, "The photo can't be read") from None
        if same_as:
            existing(same_as)
        if side is None or heading is None:  # a side means nothing without a direction
            side = heading = None
        drain_id = same_as or store.same_report(lat, lon, person) or store.add(lat, lon, side, heading)
        store.see(drain_id, person, True, picture)
        return existing(drain_id)

    @router.post("/v1/drains/{drain_id}/seen")
    def seen(drain_id: str, body: Seen) -> Drain:
        existing(drain_id)
        store.see(drain_id, body.person, body.open)
        return existing(drain_id)

    @router.get("/v1/review", dependencies=[Depends(reviewer)])
    def review_list() -> list[ReviewItem]:
        return store.review_list()

    @router.post("/v1/review/{drain_id}", dependencies=[Depends(reviewer)])
    def decide(drain_id: str, body: Decision) -> dict[str, bool]:
        existing(drain_id)
        store.decide(drain_id, body.decision)
        return {"ok": True}

    @router.get("/v1/review/photos/{name}", dependencies=[Depends(reviewer)])
    def photo(name: str) -> FileResponse:
        path = store.photo(name)
        if path is None:
            raise HTTPException(404, "No such photo")
        return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "no-store"})

    return router

"""Drains that people report, how far each one is trusted, and the review. One SQLite file.

A drain is "reported" until a reviewer confirms it or PEOPLE_NEEDED phones on as many networks have
reported it, so one person can't easily play three. Only confirmed drains are spoken to riders. A
person saying "it is covered now" never removes a warning, because a wrong one could hurt somebody.
Only a reviewer removes a drain.
"""

from __future__ import annotations

import hashlib
import hmac
import io
import ipaddress
import math
import os
import secrets
import sqlite3
import uuid
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Form, Header, HTTPException, Query, Request, UploadFile
from fastapi import Path as PathParam
from fastapi.responses import FileResponse
from PIL import Image, ImageOps
from pydantic import BaseModel, Field

from api import videos

PEOPLE_NEEDED = 3
POSTS_PER_HOUR = 40  # from one network. A mobile operator can put many phones on one address
SAME_DRAIN_M = 50  # the web app asks "is it the same one?" up to 25 m
PHOTO_SIDE_PX = 1600
WHOLE_LIST = 2000  # up to here a phone gets every drain at once, which also works offline
CELLS_PER_DEGREE = 100  # about 1.1 km each. The web app uses the same squares
MAX_CELLS = 200
REVIEW_PAGE = 100  # the next ones come when these are decided

Person = Annotated[str, Field(pattern=r"^[A-Za-z0-9-]{8,64}$")]  # random, made by the web app
Side = Literal["left", "right"]
# A drain is any open hole you can fall into, such as a manhole. An underpass is one that fills with water.
# A trench is a dug-up road, such as a pit left open by road works.
Kind = Literal["drain", "pothole", "underpass", "wire", "trench"]

_TABLES = """
CREATE TABLE IF NOT EXISTS drains (
    id TEXT PRIMARY KEY, lat REAL NOT NULL, lon REAL NOT NULL, side TEXT, heading REAL,
    review TEXT,  -- NULL, 'people' (enough phones), 'confirmed' or 'removed' (by a reviewer)
    kind TEXT NOT NULL DEFAULT 'drain'
);
CREATE TABLE IF NOT EXISTS sightings (
    drain_id TEXT NOT NULL REFERENCES drains(id), person TEXT NOT NULL,
    open INTEGER NOT NULL, at TEXT NOT NULL, photo TEXT,
    network TEXT,  -- see network_name, emptied when a reviewer decides
    PRIMARY KEY (drain_id, person)  -- one voice per phone, the latest counts
);
CREATE TABLE IF NOT EXISTS posts (network TEXT NOT NULL, at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS drains_place ON drains (lat, lon);
""" + videos.TABLE
_LIST = """
SELECT d.id, d.kind, d.lat, d.lon, d.side, d.heading, d.review,
       COALESCE(SUM(s.open), 0) AS people, COALESCE(SUM(1 - s.open), 0) AS covered,
       MAX(CASE WHEN s.open THEN s.at END) AS last_seen
FROM drains d LEFT JOIN sightings s ON s.drain_id = d.id
WHERE d.review IS NOT 'removed' {where} GROUP BY d.id ORDER BY MAX(s.at) DESC LIMIT ?
"""


class Drain(BaseModel):
    id: str
    kind: Kind
    lat: float
    lon: float
    side: Side | None  # for someone who travels in the direction `heading`
    heading: float | None
    trust: Literal["reported", "confirmed"]
    people: int  # phones that say it is open
    covered: int  # phones that say it is covered now
    last_seen: str | None


class Count(BaseModel):
    drains: int
    confirmed: int


class ReviewItem(Drain):
    reviewed: bool
    photos: list[str]
    videos: list[videos.Video]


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


def metres_between(lat, lon, drain: Drain) -> float:
    north, east = drain.lat - lat, (drain.lon - lon + 180) % 360 - 180
    return 111_195 * math.hypot(north, east * math.cos(math.radians(lat)))


def address_of(request: Request) -> str:
    """Where a request comes from. The tunnel runs on this computer and names the phone in a header,
    which nobody else is believed about."""
    host = request.client.host if request.client else ""
    return (request.headers.get("cf-connecting-ip") if host in ("127.0.0.1", "::1") else None) or host


class Store:
    def __init__(self, folder: Path):
        self.folder = Path(folder)
        self.file = self.folder / "drains.db"
        self.videos = self.folder / "videos"

    def network_name(self, address: str) -> str:
        """A code for a network that can't be turned back into its address without this server's key."""
        try:
            ip = ipaddress.ip_address(address)
            if ip.version == 6:  # one phone or home has a whole /64
                address = str(ipaddress.ip_network((ip, 64), strict=False))
        except ValueError:
            pass
        key = self.folder / "network.key"
        if not key.exists():
            self.folder.mkdir(parents=True, exist_ok=True)
            fresh = self.folder / f"{secrets.token_hex(8)}.tmp"
            fresh.write_bytes(secrets.token_bytes(32))
            try:
                fresh.rename(key) if os.name == "nt" else os.link(fresh, key)  # the first one wins
            except FileExistsError:
                pass
            fresh.unlink(missing_ok=True)
        return hmac.new(key.read_bytes(), address.encode(), hashlib.sha256).hexdigest()[:24]

    def allow(self, network: str, cost: int = 1) -> bool:
        """Counts one report or vote, or more for a video. False when this network sent too many in the last hour."""
        now = datetime.now(timezone.utc)
        with closing(self._open()) as db, db:
            db.execute("DELETE FROM posts WHERE at < ?", ((now - timedelta(hours=1)).isoformat(),))
            sent = db.execute("SELECT COUNT(*) FROM posts WHERE network = ?", (network,)).fetchone()[0]
            if sent + cost > POSTS_PER_HOUR:
                return False
            db.executemany("INSERT INTO posts VALUES (?, ?)", [(network, now.isoformat())] * cost)
        return True

    def _open(self) -> sqlite3.Connection:
        (self.folder / "photos").mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(self.file, timeout=10)
        db.row_factory = sqlite3.Row
        db.executescript(_TABLES)
        if "network" not in [column["name"] for column in db.execute("PRAGMA table_info(sightings)")]:
            db.execute("ALTER TABLE sightings ADD COLUMN network TEXT")  # a file from before 26 Dec
        if "kind" not in [column["name"] for column in db.execute("PRAGMA table_info(drains)")]:
            db.execute("ALTER TABLE drains ADD COLUMN kind TEXT NOT NULL DEFAULT 'drain'")
        return db

    def _rows(self, where: str = "", values: tuple = (), limit: int = -1) -> list[dict]:
        if not self.file.exists():
            return []  # nothing reported yet, so don't make a file just by looking
        with closing(self._open()) as db:
            rows = db.execute(_LIST.format(where=where), (*values, limit)).fetchall()
        return [
            {
                **dict(row),
                "trust": "confirmed"
                if row["review"] in ("people", "confirmed")
                else "reported",
            }
            for row in rows
        ]

    def all(self) -> list[Drain] | None:
        """Every drain, or None if there are too many. Never only some of them: a rider would not
        be warned about the missing ones."""
        rows = self._rows(limit=WHOLE_LIST + 1)
        return None if len(rows) > WHOLE_LIST else [Drain(**row) for row in rows]

    def in_cells(self, cells: list[tuple[int, int]]) -> list[Drain]:
        rows = []
        for lat, lon in cells:
            box = [edge / CELLS_PER_DEGREE for edge in (lat, lat + 1, lon, lon + 1)]
            rows += self._rows("AND d.lat >= ? AND d.lat < ? AND d.lon >= ? AND d.lon < ?", tuple(box))
        return [Drain(**row) for row in rows]

    def count(self) -> Count:
        if not self.file.exists():
            return Count(drains=0, confirmed=0)
        with closing(self._open()) as db:
            row = db.execute(
                """SELECT COUNT(*) AS drains, COALESCE(SUM(review IS NOT NULL), 0) AS confirmed
                FROM drains WHERE review IS NOT 'removed'"""
            ).fetchone()
        return Count(**row)

    def get(self, drain_id: str) -> Drain | None:
        rows = self._rows("AND d.id = ?", (drain_id,))
        return Drain(**rows[0]) if rows else None

    def same_report(self, lat: float, lon: float, person: str, kind: str) -> str | None:
        """The drain this phone already reported at exactly this place: a resend after a lost answer."""
        if not self.file.exists():
            return None
        with closing(self._open()) as db:
            row = db.execute(
                """SELECT d.id FROM drains d JOIN sightings s ON s.drain_id = d.id
                WHERE d.lat = ? AND d.lon = ? AND s.person = ? AND d.kind = ?
                AND d.review IS NOT 'removed'""",
                (lat, lon, person, kind),
            ).fetchone()
        return row and row["id"]

    def add(self, lat, lon, side, heading, kind) -> str:
        drain_id = f"d-{uuid.uuid4().hex[:12]}"
        with closing(self._open()) as db, db:
            db.execute(
                "INSERT INTO drains (id, lat, lon, side, heading, kind) VALUES (?, ?, ?, ?, ?, ?)",
                (drain_id, lat, lon, side, heading, kind),
            )
        return drain_id

    def see(
        self, drain_id: str, person: str, is_open: bool, network: str, photo: bytes | None = None
    ) -> None:
        name = None
        if photo:
            name = f"{uuid.uuid4().hex}.jpg"
            (self.folder / "photos").mkdir(parents=True, exist_ok=True)
            (self.folder / "photos" / name).write_bytes(photo)
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with closing(self._open()) as db, db:
            old = db.execute(
                "SELECT photo FROM sightings WHERE drain_id = ? AND person = ? AND photo NOT NULL",
                (drain_id, person),
            ).fetchall()
            db.execute(
                """INSERT INTO sightings (drain_id, person, open, at, photo, network)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT (drain_id, person) DO UPDATE SET open = excluded.open, at = excluded.at,
                photo = COALESCE(excluded.photo, photo), network = excluded.network""",
                (drain_id, person, int(is_open), now, name, network),
            )
            # Written down, so that one of them saying "covered" later does not silence the warning.
            db.execute(
                """UPDATE drains SET review = 'people' WHERE id = ? AND review IS NULL AND ? <=
                (SELECT COUNT(DISTINCT COALESCE(network, person)) FROM sightings
                WHERE drain_id = ? AND open)""",
                (drain_id, PEOPLE_NEEDED, drain_id),
            )
        if name:
            self._delete_photos(old)

    def _delete_photos(self, rows: list[sqlite3.Row]) -> None:
        """After the database let go of them, so it never names a photo that is gone."""
        for row in rows:
            (self.folder / "photos" / row["photo"]).unlink(missing_ok=True)

    def review_list(self) -> list[ReviewItem]:
        """Drains nobody reviewed, that people say are covered now, or with a video to build a map from."""
        rows = self._rows(
            """AND (d.review IS NOT 'confirmed' OR EXISTS
            (SELECT 1 FROM sightings c WHERE c.drain_id = d.id AND NOT c.open)
            OR EXISTS (SELECT 1 FROM videos v WHERE v.drain_id = d.id))""",
            limit=REVIEW_PAGE,
        )
        if not rows:
            return []
        with closing(self._open()) as db:
            found = db.execute("SELECT drain_id, photo FROM sightings WHERE photo NOT NULL").fetchall()
            films = videos.listed(self.videos, db.execute("SELECT * FROM videos").fetchall())
        photos: dict[str, list[str]] = {}
        for row in found:
            photos.setdefault(row["drain_id"], []).append(row["photo"])
        return [
            ReviewItem(
                **row,
                reviewed=row["review"] == "confirmed",
                photos=photos.get(row["id"], []),
                videos=films.get(row["id"], []),
            )
            for row in rows
        ]

    def decide(self, drain_id: str, decision: str) -> None:
        """Votes that a decision settles go, and their photos with them, because those are private."""
        settled = "drain_id = ?" + (" AND open = 0" if decision == "confirmed" else "")
        with closing(self._open()) as db, db:
            photos = db.execute(
                f"SELECT photo FROM sightings WHERE {settled} AND photo NOT NULL", (drain_id,)
            ).fetchall()
            db.execute("UPDATE drains SET review = ? WHERE id = ?", (decision, drain_id))
            db.execute(f"DELETE FROM sightings WHERE {settled}", (drain_id,))
            db.execute("UPDATE sightings SET network = NULL WHERE drain_id = ?", (drain_id,))
            films = []
            if decision == "removed":
                films = db.execute("SELECT id FROM videos WHERE drain_id = ?", (drain_id,)).fetchall()
                db.execute("DELETE FROM videos WHERE drain_id = ?", (drain_id,))
        self._delete_photos(photos)
        videos.delete(self.videos, films)

    def add_video(self, drain_id: str, person: str, pictures: dict[str, bytes], day: date, note: str | None) -> bool:
        """The newest one of each phone is kept. False when a reviewer removed the drain meanwhile."""
        video_id = videos.write(self.videos, pictures, day)
        unused = [{"id": video_id}]  # private, so it goes unless the database knows it
        try:
            with closing(self._open()) as db, db:
                db.execute("BEGIN IMMEDIATE")  # a reviewer can't remove the drain between these steps
                there = db.execute(
                    "SELECT 1 FROM drains WHERE id = ? AND review IS NOT 'removed'", (drain_id,)
                ).fetchone()
                if there:
                    old = db.execute(
                        "SELECT id FROM videos WHERE drain_id = ? AND person = ?", (drain_id, person)
                    ).fetchall()
                    db.execute("DELETE FROM videos WHERE drain_id = ? AND person = ?", (drain_id, person))
                    db.execute(
                        "INSERT INTO videos VALUES (?, ?, ?, ?, ?)",
                        (video_id, drain_id, person, day.isoformat(), note),
                    )
            if there:
                unused = old
        finally:
            videos.delete(self.videos, unused)
        return bool(there)

    def delete_video(self, video_id: str) -> bool:
        with closing(self._open()) as db, db:
            rows = db.execute("SELECT id FROM videos WHERE id = ?", (video_id,)).fetchall()
            db.execute("DELETE FROM videos WHERE id = ?", (video_id,))
        videos.delete(self.videos, rows)
        return bool(rows)

    def video_picture(self, video_id: str, number: int) -> Path | None:
        """Only from folders in the database, so a made-up id can't reach another file."""
        if not self.file.exists():
            return None
        with closing(self._open()) as db:
            known = db.execute("SELECT 1 FROM videos WHERE id = ?", (video_id,)).fetchone()
        pictures = sorted((self.videos / video_id).glob("video-*.jpg")) if known else []
        return pictures[number] if number < len(pictures) else None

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

    def sender(request: Request) -> str:
        network = store.network_name(address_of(request))
        if not store.allow(network):
            raise HTTPException(429, "Too many reports from this network in one hour")
        return network

    @router.get("/v1/drains")
    def list_drains(
        cells: Annotated[str | None, Query(pattern=r"^-?\d{1,5}_-?\d{1,5}(,-?\d{1,5}_-?\d{1,5})*$")] = None,
    ) -> list[Drain]:
        """Every drain, or those in some squares, such as `1293_7758` for 12.93 to 12.94 N, 77.58 to 77.59 E."""
        if cells is None:
            found = store.all()
            if found is None:
                raise HTTPException(413, "Too many drains for one list. Ask for cells.")
            return found
        wanted = {tuple(int(part) for part in cell.split("_")) for cell in cells.split(",")}
        if len(wanted) > MAX_CELLS:
            raise HTTPException(422, f"At most {MAX_CELLS} cells at once")
        return store.in_cells(sorted(wanted))

    @router.get("/v1/drains/count")
    def count() -> Count:
        return store.count()

    @router.get("/v1/drains/{drain_id}")
    def one(drain_id: str) -> Drain:
        return existing(drain_id)

    @router.post("/v1/drains")
    def report(
        lat: Annotated[float, Form(ge=-90, le=90, allow_inf_nan=False)],
        lon: Annotated[float, Form(ge=-180, le=180, allow_inf_nan=False)],
        person: Annotated[Person, Form()],
        side: Annotated[Side | None, Form()] = None,
        heading: Annotated[float | None, Form(ge=0, le=360, allow_inf_nan=False)] = None,
        same_as: Annotated[str | None, Form()] = None,
        kind: Annotated[Kind, Form()] = "drain",
        photo: UploadFile | None = None,
        network: str = Depends(sender),  # not Annotated, which can't see a function made in here
    ) -> Drain:
        """A new drain, or one more person for the drain `same_as`."""
        try:
            picture = clean_photo(photo.file.read()) if photo else None
        except UnreadableReportPhoto:
            raise HTTPException(422, "The photo can't be read") from None
        if same_as and metres_between(lat, lon, existing(same_as)) > SAME_DRAIN_M:
            raise HTTPException(422, "That drain is too far from this place to be the same one")
        if side is None or heading is None:  # a side means nothing without a direction
            side = heading = None
        drain_id = (
            same_as
            or store.same_report(lat, lon, person, kind)
            or store.add(lat, lon, side, heading, kind)
        )
        store.see(drain_id, person, True, network, picture)
        return existing(drain_id)

    @router.post("/v1/drains/{drain_id}/seen")
    def seen(drain_id: str, body: Seen, network: str = Depends(sender)) -> Drain:
        existing(drain_id)
        store.see(drain_id, body.person, body.open, network)
        return existing(drain_id)

    @router.post("/v1/drains/{drain_id}/video")
    def add_video(
        request: Request,
        drain_id: str,
        person: Annotated[Person, Form()],
        filmed_on: Annotated[date, Form()],
        pictures: list[UploadFile],
        note: Annotated[str | None, Form(max_length=200)] = None,
    ) -> videos.Sent:
        """Pictures that the phone picked out of a video. A person builds the map from them."""
        existing(drain_id)
        try:
            videos.check([picture.filename for picture in pictures], filmed_on)
        except ValueError as error:
            raise HTTPException(422, str(error)) from None
        if not store.allow(store.network_name(address_of(request)), videos.COST):
            raise HTTPException(429, "Too many reports from this network in one hour")
        try:
            cleaned = {picture.filename: clean_photo(picture.file.read()) for picture in pictures}
        except UnreadableReportPhoto:
            raise HTTPException(422, "A picture can't be read") from None
        if not store.add_video(drain_id, person, cleaned, filmed_on, note):
            raise HTTPException(404, "No such drain")
        return videos.Sent(pictures=len(cleaned))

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

    @router.post("/v1/review/videos/{video_id}/delete", dependencies=[Depends(reviewer)])
    def delete_video(video_id: str) -> dict[str, bool]:
        if not store.delete_video(video_id):
            raise HTTPException(404, "No such video")
        return {"ok": True}

    @router.get("/v1/review/videos/{video_id}/{number}", dependencies=[Depends(reviewer)])
    def video_picture(video_id: str, number: Annotated[int, PathParam(ge=0)]) -> FileResponse:
        path = store.video_picture(video_id, number)
        if path is None:
            raise HTTPException(404, "No such picture")
        return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "no-store"})

    return router

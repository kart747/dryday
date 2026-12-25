"""eval/splits.json: the test photos, where the drains really are, and which half each is in.

People supply every outline and every set name. Code only fills in `half`, and
`tools/paint_water.py` adds painted copies of tarp photos with the outlines a person drew.
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

OTHER_STREET = "other_street"
Half = Literal["tune", "test"]


class SplitsError(ValueError):
    """splits.json cannot give a fair test."""


class TestPhoto(BaseModel):
    """One test photo. `drains` holds the true outline of every mapped drain in it."""

    __test__ = False  # not a pytest class
    model_config = ConfigDict(extra="forbid")

    photo: str = Field(min_length=1)
    set: Literal["tarp", "painted_water", "dusk", "other_street"]
    scene: str = Field(min_length=1)
    # No default: an empty {} is a person saying that no mapped drain is in view.
    drains: dict[str, list[tuple[float, float]]]
    nearby_drains: list[str]  # within 5 m of the phone but outside the photo, also behind it
    marked_by: str = Field(min_length=1)
    half: Half | None = None

    @model_validator(mode="after")
    def _drains_make_sense(self):
        if self.set == OTHER_STREET and (self.drains or self.nearby_drains):
            raise ValueError(f"{self.photo} is not in the mapped lane, so it has no mapped drain")
        if self.drains.keys() & set(self.nearby_drains):
            raise ValueError(f"{self.photo}: a drain is both in the photo and outside it")
        if any(len(px) < 3 for px in self.drains.values()):
            raise ValueError(f"{self.photo}: an outline needs 3 or more corners")
        return self


class Splits(BaseModel):
    model_config = ConfigDict(extra="forbid")

    about: str = Field(min_length=1)  # printed on top of the report: real or sample, who, when
    map_id: str
    photos: list[TestPhoto] = Field(min_length=1)

    def half(self, name: Half) -> list[TestPhoto]:
        """The photos of one half. Refuses unless the split is complete and fair."""
        if any(photo.half is None for photo in self.photos):
            raise SplitsError("some photos have no half yet. Run the split command first")
        chosen = [photo for photo in self.photos if photo.half == name]
        if not chosen:
            raise SplitsError(f"no photos in the {name} half")
        return chosen


def read_splits(path: Path) -> Splits:
    splits = Splits.model_validate(json.loads(Path(path).read_text()))
    repeated = [n for n, count in Counter(p.photo for p in splits.photos).items() if count > 1]
    if repeated:
        raise SplitsError(f"listed twice: {repeated}")
    halves: dict[str, set] = {}
    for photo in splits.photos:
        if photo.half:
            halves.setdefault(photo.scene, set()).add(photo.half)
    torn = sorted(scene for scene, found in halves.items() if len(found) > 1)
    if torn:
        raise SplitsError(f"scenes in both halves, so the test half is not unseen: {torn}")
    return splits


def assign_halves(splits: Splits, tuning: bool = True) -> Splits:
    """Give every photo without a half one. Halves already given never change.

    Without tuning, every photo is tested. For a test set too small to tune on.

    A whole scene goes to one half: a tarp photo and its painted copy are nearly the same
    photo, and tuning on one would leak into the test on the other. Scenes are taken in
    hash order, so nobody picks which photos are tested.
    """
    halves = {p.scene: p.half for p in splits.photos if p.half}
    count = Counter((p.set, p.half) for p in splits.photos if p.half)
    scenes: dict[str, list[TestPhoto]] = {}
    for photo in splits.photos:
        scenes.setdefault(photo.scene, []).append(photo)
    for scene in sorted(scenes, key=lambda s: hashlib.sha256(s.encode()).hexdigest()):
        if scene in halves:
            continue
        sets = [photo.set for photo in scenes[scene]]
        tune, test = (sum(count[s, half] for s in sets) for half in ("tune", "test"))
        # The odd one out is tested.
        halves[scene] = "tune" if tuning and tune < test else "test"
        count.update((s, halves[scene]) for s in sets)
    photos = [p.model_copy(update={"half": halves[p.scene]}) for p in splits.photos]
    return splits.model_copy(update={"photos": photos})

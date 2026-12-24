"""Shapes only the API uses. Everything shared lives in core/types.py."""

from typing import Literal

from pydantic import BaseModel, Field


class Health(BaseModel):
    models_loaded: bool
    maps_loaded: int


class Feedback(BaseModel):
    # Letters, digits, _ and - only, because it is written to the log.
    result_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")
    kind: Literal["looks_wrong"]


class Ok(BaseModel):
    ok: bool = True

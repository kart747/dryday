"""Shapes only the API uses. Everything shared lives in core/types.py."""

from pydantic import BaseModel


class Health(BaseModel):
    models_loaded: bool
    maps_loaded: int

"""The DryDay API. Run: uv run uvicorn api.main:app --reload"""

from fastapi import FastAPI
from pydantic import BaseModel

app = FastAPI(title="DryDay")


class Health(BaseModel):
    models_loaded: bool
    maps_loaded: int


@app.get("/healthz")
def healthz() -> Health:
    # Nothing loads models or maps yet. Tasks 10 and 16 fill these in.
    return Health(models_loaded=False, maps_loaded=0)

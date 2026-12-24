"""The DryDay API. Run: uv run uvicorn api.main:app --reload"""

from __future__ import annotations

import os
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, Form, Query, UploadFile

from api import stub
from api.maps import load_maps, nearest
from api.schemas import Health
from core.types import MESSAGE_REFUSED, LocalizeResult, MapBundle, MapInfo, MapRef


def refuse(reason: str, info: MapInfo | None = None) -> LocalizeResult:
    return LocalizeResult(
        status="refused",
        result_id=f"r_{uuid.uuid4().hex[:12]}",
        reason=reason,
        map=info and MapRef(id=info.id, version=info.version, captured_on=info.captured_on),
        message=MESSAGE_REFUSED,
    )


def create_app() -> FastAPI:
    use_stub = os.environ.get("DRYDAY_STUB") == "1"
    maps_dir = Path(os.environ.get("DRYDAY_MAPS_DIR") or "./maps")
    bundles: dict[str, MapBundle] = {}
    maps: dict[str, MapInfo] = {}

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        if use_stub:
            maps[stub.MAP.id] = stub.MAP
        else:
            bundles.update(load_maps(maps_dir))
            maps.update({map_id: bundle.info for map_id, bundle in bundles.items()})
        yield

    app = FastAPI(title="DryDay", lifespan=lifespan)

    @app.get("/healthz")
    def healthz() -> Health:
        # Task 16 loads the models.
        return Health(models_loaded=False, maps_loaded=len(maps))

    @app.get("/v1/maps")
    def list_maps() -> list[MapInfo]:
        return list(maps.values())

    @app.get("/v1/maps/near")
    def near(
        lat: Annotated[float, Query(ge=-90, le=90)], lon: Annotated[float, Query(ge=-180, le=180)]
    ) -> MapInfo | None:
        return nearest(list(maps.values()), lat, lon)

    @app.post("/v1/localize", response_model_exclude_none=True)
    def localize(photo: UploadFile, map_id: Annotated[str, Form()]) -> LocalizeResult:
        if map_id not in maps:
            return refuse("unknown_map")
        if use_stub:
            return stub.RESULT
        # Task 16 calls locate.pipeline.localize here with bundles[map_id].
        return refuse("not_ready", maps[map_id])

    return app


app = create_app()

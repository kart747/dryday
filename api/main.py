"""The DryDay API. Run: uv run uvicorn api.main:app --reload"""

from __future__ import annotations

import logging
import os
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, Form, Query, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.formparsers import MultiPartParser

from api import drains, locating, stub
from api.maps import load_maps, nearest
from api.photo import UnreadablePhoto, read_photo
from api.schemas import Feedback, Health, Ok
from core.types import MESSAGE_REFUSED, LocalizeResult, MapBundle, MapInfo, MapRef

log = logging.getLogger("uvicorn.error")  # the logger uvicorn prints

# Photos stay in memory. Starlette writes uploads over 1 MB to a temporary file, so raise its
# limit to the largest upload we accept.
MAX_UPLOAD_BYTES = 30_000_000
MultiPartParser.spool_max_size = MAX_UPLOAD_BYTES


async def limit_upload(request: Request, call_next):
    if request.method == "POST":
        size = request.headers.get("content-length", "")
        if not size.isdecimal():
            return JSONResponse({"detail": "Content-Length is required"}, 411)
        if int(size) > MAX_UPLOAD_BYTES:
            return JSONResponse({"detail": "The photo is too big"}, 413)
    return await call_next(request)


async def invalid_request(_: Request, error: RequestValidationError):
    # The default reply repeats the input, which may be private or not valid JSON.
    detail = [{key: e[key] for key in ("type", "loc", "msg")} for e in error.errors()]
    return JSONResponse({"detail": detail}, 422)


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
    origins = os.environ.get("DRYDAY_CORS_ORIGINS") or "http://localhost:5173"
    maps_dir = Path(os.environ.get("DRYDAY_MAPS_DIR") or "./maps")
    bundles: dict[str, MapBundle] = {}
    maps: dict[str, MapInfo] = {}
    models_loaded = False

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        nonlocal models_loaded
        if use_stub:
            maps[stub.MAP.id] = stub.MAP
        else:
            bundles.update(load_maps(maps_dir))
            maps.update({map_id: bundle.info for map_id, bundle in bundles.items()})
        if bundles:
            try:
                locating.load_models()
                models_loaded = True
            except Exception:  # keep running, so people get a refusal and not a dead page
                log.exception("The models did not load, so every photo will be refused")
        yield

    app = FastAPI(title="DryDay", lifespan=lifespan)
    app.add_exception_handler(RequestValidationError, invalid_request)
    app.middleware("http")(limit_upload)
    # Added last so it runs first, and the web app can also read the errors above.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[o.strip().rstrip("/") for o in origins.split(",") if o.strip()],
        allow_methods=["GET", "POST"],
        allow_headers=["content-type", "x-review-key"],
    )

    @app.get("/healthz")
    def healthz() -> Health:
        return Health(models_loaded=models_loaded, maps_loaded=len(maps))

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
        if not models_loaded:
            return refuse("not_ready", maps[map_id])
        try:
            image, focal_px = read_photo(photo.file.read())
        except UnreadablePhoto as error:
            log.warning("Unreadable photo: %s", error)
            return refuse("unreadable_photo", maps[map_id])
        try:
            return locating.locate(image, bundles[map_id], focal_px)
        except Exception:  # never retry with less checking, such as without the mask
            log.exception("Locating failed")
            return refuse("not_ready", maps[map_id])

    @app.post("/v1/feedback")
    def feedback(body: Feedback) -> Ok:
        log.info("Feedback: result %s %s", body.result_id, body.kind)
        return Ok()

    app.include_router(
        drains.make_router(drains.Store(Path(os.environ.get("DRYDAY_REPORTS_DIR") or "./data/reports")))
    )
    return app


app = create_app()

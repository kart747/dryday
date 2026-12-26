# CONTRACT

The shared agreement between slices. Source: PLAN.md. Change only with a commit message starting `contract:`.

## Stack
- Backend: Python 3.11 (managed with `uv`), FastAPI, one service with separate modules. Tests: `pytest`. Run: `uvicorn api.main:app --reload`.
- Mapping and locating: ALIKED + LightGlue (the `cvg/LightGlue` package) and pycolmap, called directly. UperNet with ConvNeXt-Tiny (ADE20K, `openmmlab/upernet-convnext-tiny`, MIT) for masking, because the SegFormer weights are for research or evaluation only. PyTorch with CUDA. No hloc, no retrieval model.
- Must fit a 4 GB GPU: resize the long side to 1024 px for features (1600 px runs out of memory), 2048 keypoints, one model on the GPU at a time if needed.
- Frontend: React + Vite in `web/`. Run: `npm run dev`. Test: `npm test`.
- Map bundles: plain folders under `maps/`, read-only at runtime, no database.
- Rule: `core/` never imports a model. Gate and geometry stay pure code.
- Judging page: static build of `web/` with saved results, no server needed.

## Slices and folders
| slice | folders |
|-------|---------|
| p1 | `api/`, `web/`, `tools/`, `tests/api/`, `tests/tools/` |
| p2 | `core/`, `locate/`, `tests/core/`, `tests/locate/` |
| p3 | `mapping/`, `eval/`, `tests/mapping/`, `tests/eval/` |

## API routes / interfaces
| route or function | input | output | owner |
|-------------------|-------|--------|-------|
| `GET /v1/maps/near?lat=&lon=` | lat, lon | nearest `MapInfo`, or `null` | p1 |
| `GET /v1/maps` | none | list of `MapInfo` | p1 |
| `POST /v1/localize` | multipart: `photo`, `map_id` | `LocalizeResult` (always 200, refusal is `status: "refused"`) | p1 |
| `POST /v1/feedback` | `{result_id, kind: "looks_wrong"}` | `{ok: true}`. No photo stored. | p1 |
| `GET /v1/drains` | none, or `cells=1293_7758,1293_7759` | list of `Drain` (`api/drains.py`): `{id, kind, lat, lon, side, heading, trust, people, covered, last_seen}`. `kind` is `drain` (any open hole you can fall into, such as a manhole), `pothole` (a deep one), `trench` (a dug-up road or pit), `underpass` (one that floods) or `wire` (a live wire or open electric box). Paths and field names say drain for all of them. `trust` is `reported`, or `confirmed` once a reviewer says so or phones on 3 different networks reported it. Only confirmed ones are spoken to riders. Without `cells` it is every drain, or 413 when there are more than 2000: a list is never cut short silently. A cell is a square of 0.01 degrees, `floor(lat * 100)_floor(lon * 100)`, at most 200 in one request | p1 |
| `GET /v1/drains/count`, `GET /v1/drains/{id}` | none | `{drains, confirmed}`, one `Drain` or 404 | p1 |
| `POST /v1/drains` | multipart: `lat`, `lon`, `person` (random name of the phone), optional `photo`, `side` with `heading`, `same_as` (id of a drain that is already there), optional `kind` (`drain` if left out) | the `Drain`. The photo is stored, smaller and without EXIF. A newer photo from the same phone replaces it. 422 if `same_as` is more than 50 m from `lat`, `lon` | p1 |
| `POST /v1/drains/{id}/seen` | `{person, open}` | the `Drain`. `open: false` never removes a warning, only a reviewer does. This and `POST /v1/drains` answer 429 after 40 in one hour from one network, and nothing is stored then. The web app must say so and keep the report | p1 |
| `POST /v1/drains/{id}/video` | multipart: `pictures` (10 to 130 JPEGs, named by second, such as `video-0001.50s.jpg`), `person`, `filmed_on`, optional `note` with a known size | `{pictures}`. The web app picks them out of a video on the phone, so the video itself is never sent. Private, for the reviewer only. Nothing is mapped by itself: a person builds the map from the folder. Counts as 10 reports in the hourly limit | p1 |
| `GET /v1/review/videos/{id}/{number}`, `POST /v1/review/videos/{id}/delete` | header `X-Review-Key` | one of those pictures, `{ok: true}`. Removing the drain deletes them too | p1 |
| `GET /v1/review`, `POST /v1/review/{id}` with `{decision: "confirmed" or "removed"}`, `GET /v1/review/photos/{name}` | header `X-Review-Key` | reports to check, `{ok: true}`, a JPEG. 403 without the right key. `removed` also deletes the drain's photos | p1 |
| `GET /healthz` | none | `{models_loaded, maps_loaded}` | p1 |
| `locate.pipeline.localize(image, map_bundle, focal_px=None, use_mask=True) -> LocalizeResult` | decoded image, loaded `MapBundle` | `LocalizeResult` | p2 |
| `locate.features.extract(image, mask=None) -> Features` | RGB image, optional keep-mask | keypoints in original pixels, descriptors. Used by both p2 and p3 | p2 (first version in task 1) |
| `locate.features.match(a, b) -> (N, 2) int array` | two `Features` | matched keypoint indices | p2 (first version in task 1) |
| `core.gate.evaluate(quality: Quality) -> GateDecision` | quality numbers | pass, or refuse with reasons | p2 |
| `mapping.build_map(photos_dir, out_dir)` | photos plus `marks.json` in the same folder | map bundle folder | p3 |
| `mapping.bundle.load_bundle(path) -> MapBundle` | one `maps/<map_id>/v<n>/` folder | loaded `MapBundle`. Needs no GPU. Fails if `hazards.json` is missing, because then nobody has confirmed the drains | p3 |
| `mapping.anchor.write_hazards(drains_path, bundle_dir, replace=False)` | `drains.json` and one `maps/<map_id>/v<n>/` folder | writes `hazards.json`. If any drain is rejected it writes nothing and raises `AnchorError` listing every problem | p3 |

## Map bundle (written by p3, read by p1 and p2)
```text
maps/<map_id>/v<n>/
  manifest.json    map id, version, capture date, scale, model versions
  sfm/             3D points and camera positions (COLMAP format)
  features.h5      ALIKED features per map photo, same keypoint order as sfm/ points2D
  hazards.json     confirmed drains
```

## Data shapes
All map coordinates are metres, road plane at y = 0. **y points up** and the axes are right-handed, so a camera 1.5 m above the road has y = +1.5. COLMAP poses are map to camera (`x_cam = R @ x_map + t`), so the camera position is `-R.T @ t`, not `t`.

`manifest.json` holds at least these keys (values are examples). `lat` and `lon` are `null` when the photos have no GPS:
```json
{"id": "lane01", "version": 1, "captured_on": "2026-12-25", "lat": 12.97, "lon": 77.59, "scale_m_per_unit": 0.84, "models": {"features": "aliked-n16", "matcher": "lightglue-aliked", "pycolmap": "4.2.1"}}
```

`hazards.json` entry:
```json
{
  "id": "drain-03",
  "type": "open_drain", "landmark": "blue shutter",
  "outline_m": [[2.1, 0.0, 5.4], [2.7, 0.0, 5.4], [2.7, 0.0, 6.9], [2.1, 0.0, 6.9]],
  "anchor_spread_m": 0.06,
  "source_photos": ["IMG_0412.jpg", "IMG_0419.jpg"],
  "confirmed_by": "karthik",
  "confirmed_at": "2026-12-25"
}
```

`anchor_spread_m` is the largest gap between the outlines from different photos, measured on the road.

`drains.json`, written by `tools/review_drains.py` from what a person outlined and confirmed. It is a list, and one entry looks like this (values are examples):
```json
{
  "id": "drain-03", "type": "open_drain", "landmark": "blue shutter",
  "outlines": [
    {"photo": "IMG_0412.jpg", "px": [[1510, 2310], [1822, 2304], [1905, 2620], [1466, 2631]]},
    {"photo": "IMG_0419.jpg", "px": [[1320, 2105], [1575, 2098], [1640, 2341], [1284, 2350]]}
  ],
  "confirmed_by": "karthik", "confirmed_at": "2026-12-25"
}
```
- Outline the drain's edge at road level in 2 or more photos that are in the map and taken at least 0.5 m apart. Photos that disagree by more than 0.15 m reject the drain.
- Corners go in order around the drain, 3 or more. The start corner, direction and number of corners may differ between photos.
- `px` uses the same pixels as `marks.json`. `confirmed_by` and `confirmed_at` must come from the person, never from a default.

`marks.json`, made by a person and kept next to the mapping photos. It sets the scale and the road plane (values are examples):
```json
{
  "scale": {
    "distance_m": 3.42,
    "a": [{"photo": "IMG_0412.jpg", "px": [812, 1430]}, {"photo": "IMG_0419.jpg", "px": [655, 1388]}],
    "b": [{"photo": "IMG_0412.jpg", "px": [1920, 1444]}, {"photo": "IMG_0419.jpg", "px": [1731, 1402]}]
  },
  "road_points": [
    [{"photo": "IMG_0412.jpg", "px": [900, 2210]}, {"photo": "IMG_0419.jpg", "px": [742, 2155]}]
  ]
}
```
- `a` and `b` are the two ends of the tape-measured distance. Each end, and each road point, is the same physical spot marked in 2 or more photos.
- `road_points` needs at least 3 spots that are not in a line. Aim for 6 or more, spread along the lane.
- `px` is in original photo pixels after EXIF rotation, with (0, 0) at the top-left corner, same as `Features`.

`eval/splits.json`, the test photos and where the drains really are. People write it. Code fills in `half` (`uv run python -m eval.run_eval split`) and adds painted copies of the tarp photos (`uv run python -m tools.paint_water <photos_dir>`), which reuse the person's outlines, scene and half. Values are examples:
```json
{
  "about": "Real photos of lane01, taken by karthik on 26 Dec 2026", "map_id": "lane01",
  "photos": [
    {
      "photo": "TEST_0031.jpg", "set": "tarp", "scene": "spot-07",
      "drains": {"drain-03": [[1510.0, 2310.0], [1822.0, 2304.0], [1905.0, 2620.0], [1466.0, 2631.0]]},
      "nearby_drains": [], "marked_by": "karthik", "half": "tune"
    },
    {
      "photo": "STREET_0004.jpg", "set": "other_street", "scene": "other-street-4",
      "drains": {}, "nearby_drains": [], "marked_by": "karthik", "half": "test"
    }
  ]
}
```
- `set` is `tarp`, `painted_water`, `dusk` or `other_street` (a street that is not in the map, so `drains` is `{}`).
- `drains` has the true outline of every mapped drain in view, in original photo pixels after EXIF rotation. `{}` means a person checked and none is in view. Leave out photos where the frame cuts a drain.
- `nearby_drains` has the ids of mapped drains within 5 m of the phone that are not in the photo, also behind it. `[]` means a person checked and there are none.
- Photos from one phone position, and painted copies of a photo, share one `scene`. A scene is never split over both halves.
- A drain needs 4 corners with no 3 in a line, or its error in metres cannot be measured.

`LocalizeResult` (`status` is `located` or `refused`; values are examples):
```json
{
  "status": "located",
  "result_id": "r_8f2a",
  "map": {"id": "lane01", "version": 1, "captured_on": "2026-12-25"},
  "hazards": [{
    "id": "drain-03",
    "outline_px": [[610, 1180], [760, 1176], [802, 1310], [598, 1318]],
    "danger_zone_px": [[560, 1090], [815, 1085], [870, 1370], [540, 1380]],
    "direction": "About 3 m ahead, on your left, near the blue shutter"
  }],
  "nearby_hazards": [],
  "quality": {"inliers": 214, "inlier_ratio": 0.61, "cells": 9, "uncertainty_m": 0.12, "camera_height_m": 1.5},
  "message": "Open drain here. Don't step here.",
  "timing_ms": {"mask": 0, "match": 0, "pose": 0}
}
```
`nearby_hazards` is another `LocalizeResult` key, default `[]`. It warns about mapped drains the photo does not show (agreed on issue #6; values are examples):
```json
[{"id": "drain-03", "distance_m": 1.8, "direction": "behind you, on your left"}]
```
- It lists every mapped drain that is not fully visible in the photo, including behind the person, if its nearest edge is within 5 m plus `uncertainty_m` of the camera, measured along the road.
- It is only filled when the gate passed. If a drain is drawn and another is nearby, show both.

Refused: `{"status": "refused", "reason": "<code>", "message": "Can't locate this street. Don't walk through the water.", ...}` with the same `map` and `quality` keys where known.

Fixed messages (exact wording, never green):
| case | message |
|------|---------|
| located, drain in view | Open drain here. Don't step here. |
| located, no drain in view, but `nearby_hazards` is not empty | Open drain near you, outside this photo. Don't walk through the water. |
| located, no drain in view and none nearby | No mapped drain in this view. This does not mean it is safe. |
| refused | Can't locate this street. Don't walk through the water. |

Safety gate (all must pass, or refuse). Starting values, frozen before the final test:
| check | start value |
|-------|-------------|
| inliers | >= 30 |
| inlier ratio | >= 35% |
| grid cells covered (of 16) | >= 4 |
| position uncertainty | <= 0.5 m |
| camera height above road | 0.8 to 2.2 m |

Gate refusal reason codes:
| reason | meaning |
|--------|---------|
| `too_few_inliers` | fewer than 30 inlier matches |
| `too_few_inlier_ratio` | inlier ratio below 35% |
| `too_few_cells` | fewer than 4 of 16 grid cells covered |
| `too_much_uncertainty` | position uncertainty above 0.5 m |
| `camera_height_out_of_range` | camera height outside 0.8–2.2 m |

Refusal reason codes from the API itself:
| reason | meaning |
|--------|---------|
| `unknown_map` | `map_id` is not a loaded map |
| `not_ready` | the map is loaded, but the models are not, or the pipeline failed on this photo. The API log says why |
| `unreadable_photo` | the file is not a whole photo in a format the API can open. HEIC does not work yet |

`POST /v1/localize` answers 200 for every request that holds a photo and a `map_id`. A broken request gets 4xx without a `LocalizeResult`: 411 (no `Content-Length`), 413 (over 30 MB), 400 or 422 (malformed or a missing field). The web app must show the refused message for any non-200 answer or network error.

Rules: count each query keypoint once. The same keypoint matches in many map photos, so inliers, ratio and grid cells must use unique query keypoints, or the gate passes on far too little evidence. Danger zone covers the outline at road level and 0.5 m above it. Uncertainty comes from 50 re-solves on random match subsets. Photos are processed in memory and never stored.

## Env vars
Never commit real values. List only; use `.env.example`.
| name | what it is | default |
|------|------------|---------|
| `DRYDAY_MAPS_DIR` | folder holding map bundles | `./maps` |
| `DRYDAY_DEVICE` | `cuda` or `cpu` | `cuda` |
| `DRYDAY_STUB` | `1` makes the API return the example response, no models | `0` |
| `DRYDAY_REPORTS_DIR` | reported drains (SQLite) and their photos. Private, never in git | `./data/reports` |
| `DRYDAY_REVIEW_KEY` | password for reviewing reports. Reviewing is off while it is empty | empty |
| `DRYDAY_SAMPLES_DIR` | folder with `samples.json` and its photos, served by `tools.demo` at `/samples` | none, no sample button |
| `DRYDAY_CORS_ORIGINS` | allowed web origins, comma separated | `http://localhost:5173` |
| `VITE_API_URL` | API base URL used by the web app | `http://localhost:8000` |

# TASKS

Status: `todo` | `doing` | `done` | `blocked` (needs a person first, agents skip it). Owner is a person's name (same name they pass to `relay.sh`).
Claim a task by setting owner + `doing`, commit, push. If the push is rejected, pull and pick another.
A `doing` task with no commit for 90 minutes can be reset to `todo` by anyone.
Tasks run top to bottom inside a slice. Details: PLAN.md and CONTRACT.md.

| id | slice | task | owner | status |
|----|-------|------|-------|--------|
| 1 | p1 | Skeleton: all folders from PLAN.md, uv + pyproject, `core/types.py` with the CONTRACT shapes, first `locate/features.py` (extract, match), FastAPI `/healthz`, React hello page, README run steps, `.env.example`, `pytest` and `npm test` pass | kart | doing |
| 10 | p1 | `api/`: stub endpoints returning the CONTRACT example (`DRYDAY_STUB=1`); maps, feedback, healthz; tests | kart | todo |
| 11 | p1 | `web/`: Home, street check (GPS suggestion plus pick from list), camera guide, photo check (reject blurred or dark) | kart | todo |
| 12 | p1 | `web/`: result card with the three fixed messages, map date, "marker looks wrong" button, static saved-results page for judges | kart | todo |
| 3 | p1 | `tools/review_drains.py`: a person outlines each drain on 2+ map photos and confirms it. By hand, no model. Also writes `marks.json` (tape ends and road spots, format in CONTRACT.md), agreed on issue #1 | kart | todo |
| 5 | p1 | `tools/paint_water.py`: paint water with mirrored buildings on test photos, plus tests | kart | todo |
| 16 | p1 | `api/`: wire `/v1/localize` to `locate.pipeline`, tested with a fake pipeline. Needs task 9 | kart | todo |
| 6 | p2 | `core/geometry.py` and `gate.py`: projection maths, the five safety checks with refusal reasons. Unit tests, no models | yashwin | todo |
| 7 | p2 | [gpu] `locate/match.py`: match one photo against every map photo, return 2D-to-3D pairs, and count each query keypoint once | yashwin | todo |
| 8 | p2 | [gpu] `locate/pose.py`: PnP + RANSAC, 50-subset re-solve for uncertainty, camera height | yashwin | todo |
| 9 | p2 | [gpu] `locate/mask.py` (SegFormer: water, road, people, vehicles, sky), `project.py` (outline to pixels, danger zone at road level and +0.5 m, direction words) and `pipeline.localize` | yashwin | todo |
| 2 | p3 | [gpu] `mapping/capture.py` (drop blurred photos) and `reconstruct.py`: match with `locate.features`, pycolmap mapping, one-distance scale, road plane at y = 0, write the map bundle | pranam | todo |
| 4 | p3 | `mapping/anchor.py`: cast outlines onto the road plane from 2+ photos, reject if spread over 0.15 m, write `hazards.json`. Test on synthetic cameras | pranam | todo |
| 13 | p3 | `eval/run_eval.py`: four numbers (share located, median and worst error, confident wrong markers, seconds per photo), half-split tuning, three-version comparison. Code and synthetic tests only | pranam | todo |
| 14 | p3 | [gpu] Build `maps/lane01/v1` from the real lane. Needs from kart: 60 to 100 photos, `marks.json` (tape distance with both ends marked, 6+ road spots, each in 2+ photos), confirmed drain outlines | pranam | blocked |
| 15 | p3 | [gpu] Run the real evaluation, fill `splits.json` and `report.md`. Needs task 14 and the test photos with ground truth | pranam | blocked |

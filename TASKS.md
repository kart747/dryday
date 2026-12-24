# TASKS

Status: `todo` | `doing` | `done`. Owner is a person's name (same name they pass to `relay.sh`).
Claim a task by setting owner + `doing`, commit, push. If the push is rejected, pull and pick another.
A `doing` task with no commit for 90 minutes can be reset to `todo` by anyone.
Tasks run top to bottom inside a slice. Details: PLAN.md and CONTRACT.md.

| id | slice | task | owner | status |
|----|-------|------|-------|--------|
| 1 | p1 | Skeleton: all folders from PLAN.md, pyproject, `pytest` passes, FastAPI `/healthz`, React hello page, README run steps, `.env.example` | kart | todo |
| 2 | p1 | `mapping/`: capture clean-up (drop blurred, mask people/vehicles), then `reconstruct.py` with hloc + pycolmap, one-distance scale, road plane, writes the map bundle | - | todo |
| 3 | p1 | `mapping/propose.py` (Grounding DINO drain boxes) and `tools/review_drains.py` (a person fixes and confirms each outline) | - | todo |
| 4 | p1 | `mapping/anchor.py`: cast outlines onto the road plane from 2+ photos, reject if spread over 0.15 m, write `hazards.json`; build `maps/lane01/v1` | - | todo |
| 5 | p1 | `tools/paint_water.py`: paint fake water with mirrored buildings on test photos, plus tests | - | todo |
| 6 | p2 | `core/types.py`, `geometry.py`, `gate.py`: shared types, projection maths, the five safety checks with refusal reasons. Unit tests, no models | - | todo |
| 7 | p2 | `locate/retrieve.py` and `match.py`: CosPlace top-20 shortlist, ALIKED + LightGlue matching against the map bundle | - | todo |
| 8 | p2 | `locate/pose.py`: PnP + RANSAC, 50-subset re-solve for uncertainty, camera height | - | todo |
| 9 | p2 | `locate/mask.py` (SegFormer: water, road, people, vehicles, sky) and `project.py` (outline to pixels, danger zone at road level and +0.5 m, direction words), plus `pipeline.localize` | - | todo |
| 10 | p3 | `api/`: stub endpoints returning the CONTRACT example (`DRYDAY_STUB=1`), then wire `/v1/localize` to `locate.pipeline`; maps, feedback, healthz; tests | - | todo |
| 11 | p3 | `web/`: Home, street check (GPS suggestion plus pick from list), camera guide, photo check (reject blurred or dark) | - | todo |
| 12 | p3 | `web/`: result card with the three fixed messages, map date, "marker looks wrong" button, static saved-results page for judges | - | todo |
| 13 | p3 | `eval/run_eval.py`, `splits.json`: four numbers (share located, median and worst error, confident wrong markers, seconds per photo), half-split tuning, three-version comparison, `report.md` | - | todo |

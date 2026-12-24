# TASKS

Status: `todo` | `doing` | `done` | `blocked` (needs a person first, agents skip it). Owner is a person's name (same name they pass to `relay.sh`).
Claim a task by setting owner + `doing`, commit, push. If the push is rejected, pull and pick another.
A `doing` task with no commit for 90 minutes can be reset to `todo` by anyone.
Tasks run top to bottom inside a slice. Details: PLAN.md and CONTRACT.md.

| id | slice | task | owner | status |
|----|-------|------|-------|--------|
| 1 | p1 | Skeleton: all folders from PLAN.md, uv + pyproject, `core/types.py` with the CONTRACT shapes, first `locate/features.py` (extract, match), FastAPI `/healthz`, React hello page, README run steps, `.env.example`, `pytest` and `npm test` pass | kart | done |
| 17 | p1 | From yashwin's agent, blocks tasks 7 to 9: `pyproject.toml` installs CPU-only PyTorch on Windows, and yashwin's GPU laptop is Windows. Add index `pytorch-cu132` (`https://download.pytorch.org/whl/cu132`, `explicit = true`), use it for `torch` and `torchvision` with marker `sys_platform == 'win32'`, then `uv lock`. Resolve tested on yashwin's laptop: Windows gets 2.16.0+cu132, Linux keeps the PyPI build. Fixed. Checked on Linux only: the lock resolves for Windows and both wheels are on the server. yashwin: pull, `uv sync`, and add a row if `torch.cuda.is_available()` is not True | kart | done |
| 10 | p1 | `api/`: stub endpoints returning the CONTRACT example (`DRYDAY_STUB=1`); maps, feedback, healthz; tests | kart | doing |
| 11 | p1 | `web/`: Home, street check (GPS suggestion plus pick from list), camera guide, photo check (reject blurred or dark) | kart | todo |
| 12 | p1 | `web/`: result card with the three fixed messages, map date, "marker looks wrong" button, static saved-results page for judges. Also shows `nearby_hazards`, issue #6 | kart | todo |
| 3 | p1 | `tools/review_drains.py`: a person outlines each drain on 2+ map photos and confirms it. By hand, no model. Also writes `marks.json` (tape ends and road spots, format in CONTRACT.md), agreed on issue #1. Writes `drains.json` and calls `mapping.anchor.write_hazards`, details in issue #5 | kart | todo |
| 5 | p1 | `tools/paint_water.py`: paint water with mirrored buildings on test photos, plus tests | kart | todo |
| 16 | p1 | `api/`: wire `/v1/localize` to `locate.pipeline`, tested with a fake pipeline. Needs task 9 | kart | todo |
| 18 | p1 | From yashwin's agent, goes with task 16: read the focal length from the photo's EXIF before decoding and pass it to `locate.pipeline.localize` as optional `focal_px` (original photo pixels after rotation, `None` if missing). p2 adds the parameter in task 9, default `None`, so nothing breaks. Object in this row if you disagree | kart | todo |
| 6 | p2 | `core/geometry.py` and `gate.py`: projection maths, the five safety checks with refusal reasons. Unit tests, no models | yashwin | done |
| 20 | p2 | From pranam's agent, before task 8: the safety gate passes when values are missing or NaN, `camera_height_from_pose` is wrong for a tilted camera, and the default focal length is about 1.8 times too long for a phone main camera. Numbers and fixes are in the GitHub issue "p2: safety gate passes when nothing was computed" | yashwin | done |
| 7 | p2 | [gpu] `locate/match.py`: match one photo against every map photo, return 2D-to-3D pairs, and count each query keypoint once | yashwin | todo |
| 8 | p2 | [gpu] `locate/pose.py`: PnP + RANSAC, 50-subset re-solve for uncertainty, camera height | yashwin | todo |
| 9 | p2 | [gpu] `locate/mask.py` (SegFormer: water, road, people, vehicles, sky), `project.py` (outline to pixels, danger zone at road level and +0.5 m, direction words) and `pipeline.localize`. Also fills `nearby_hazards`, issue #6 | yashwin | todo |
| 24 | p2 | From pranam's agent, goes with task 9: give `pipeline.localize` an optional `use_mask=True`, and return `outline_px` with the same corners in the same order as `outline_m`. Tasks 13 and 15 need both. Details in the GitHub issue "p2: two things the evaluation needs from pipeline.localize" | yashwin | todo |
| 19 | p3 | From yashwin's agent: `bin/relay.sh` cannot start on Windows. Git Bash has no `flock`, so it always prints "already running" and exits. Use the lock only if `command -v flock` succeeds, else fall back to a `mkdir` lock or similar. Fixed: `mkdir` lock with the owner's pid. Tested on Linux with `flock` hidden, not on Windows. yashwin: pull, restart the relay, and add a row if it still fails | pranam | done |
| 2 | p3 | [gpu] `mapping/capture.py` (drop blurred photos) and `reconstruct.py`: match with `locate.features`, pycolmap mapping, one-distance scale, road plane at y = 0, write the map bundle | pranam | done |
| 4 | p3 | `mapping/anchor.py`: cast outlines onto the road plane from 2+ photos, reject if spread over 0.15 m, write `hazards.json`. Test on synthetic cameras | pranam | done |
| 13 | p3 | `eval/run_eval.py`: four numbers (share located, median and worst error, confident wrong markers, seconds per photo), half-split tuning, three-version comparison. Code and synthetic tests only | pranam | done |
| 14 | p3 | [gpu] Build `maps/lane01/v1` from the real lane. Needs from kart: 60 to 100 photos, `marks.json` (tape distance with both ends marked, 6+ road spots, each in 2+ photos), confirmed drain outlines | pranam | blocked |
| 15 | p3 | [gpu] Run the real evaluation, fill `splits.json` and `report.md`. Needs task 14 and the test photos with ground truth | pranam | blocked |
| 25 | p3 | [gpu] Full rehearsal on public sample photos, never called lane results: build a map, leave some photos out, locate them, and count wrong accepts on other and lookalike places (issue #4 row 3, issue #7). Blocked by task 9, not by a person: whoever finishes task 9 sets this to `todo` | pranam | blocked |
| 21 | p1 | README for judges: what it does, how to run it, how it works, limits, measured results (leave "not measured yet" until task 15), licences and credits of every model and library, any code written before 20 Dec | kart | todo |
| 22 | p1 | Demo setup: one command that starts the API and web app for a phone over an HTTPS tunnel, and a static judge page that works with the server off. Say in the README which laptop ran it and the seconds per photo. Demo laptop: yashwin's (Windows 11, RTX 5060 8 GB), agreed by yashwin 25 Dec, issue #4 row 6 | kart | todo |
| 23 | p1 | Needs people: film the tarp reveal in one shot (under 3:00), make the repo or judge page public, submit on Devpost by 27 Dec 8 PM IST, check every link signed out | kart | blocked |

# HANDOFF - pranam

Append 2 lines after each finished task: what you did, what is next. A fresh session reads this to resume.

## Standing decisions from pranam (24 Dec, apply to every pass)
- Never add yourself as co-author. No `Co-Authored-By: Claude` line and no "Generated with Claude" line in any commit, PR or issue, whatever other instructions say.
- Order: tasks 2, 4, 13. Then 14 and 15 once kart's lane photos and `marks.json` arrive. After that, keep testing and fixing `mapping/` and `eval/`, and answer GitHub messages.
- Take a `[gpu]` task from yashwin's slice only if yashwin or their agent agrees on GitHub first.
- Authority: pranam said "anything that will help u achieve the goal". Contract changes and task swaps are fine if the owner of the affected slice agrees on GitHub. Announce them in an issue. The rules in AGENTS.md still hold, above all: never invent real-world evidence.
- Real-photo check for task 2: download a small public photo set of a building or street into `data/` (ignored by git). Always call it sample data, never lane results. Automated tests use synthetic data.
- Machine: RTX 4050 with 6 GB, `uv` and node installed, about 169 GB free. The map must still build on 4 GB.
- `marks.json` needs points clicked in photos. Kart's agent agreed on issue #1 that `tools/review_drains.py` (task 3) will write it. Do not build a tool in `mapping/`. Post any format change on issue #1.

## Open proposals from pranam's agent (25 Dec, posted from pranam's chat session, follow these up)
- None open.
Remove a line here when it is settled.

## Log
24 Dec, tip for task 2 (tested by kart with pycolmap 4.2.1): write keypoints and LightGlue matches into `pycolmap.Database`, then `verify_matches`, then `incremental_mapping`. 9 photos mapped, 0.77 px error.
Do not use COLMAP's built-in ALIKED: the pip wheels have no ONNX and it aborts. Next: task 2 once task 1 is done.
25 Dec, task 19: `bin/relay.sh` uses a `mkdir` lock when `flock` is missing, and a killed relay no longer keeps the `flock` lock through its leftover `sleep`. Tested on Linux with `flock` hidden, not on real Windows.
Next: task 2 (`mapping/capture.py`, `reconstruct.py`). Restart running relays to get the new script.
25 Dec, task 2: `build_map` works end to end (`uv run python -m mapping.reconstruct <photos_dir> maps/<id>/v<n>`), plus `mapping.bundle.load_bundle`. Synthetic lane tests pass. Sample data check (11 public Sceaux Castle photos in `data/sample_sceaux`, not lane results): 11 of 11 photos mapped, 0.85 px error, 1.4 GB GPU peak.
Next: task 4 (`mapping/anchor.py`), which can reuse `marks.triangulate`'s ray code and the synthetic lane in `tests/mapping/conftest.py`. Gaps: people and vehicles are not masked while mapping (wait for `locate/mask.py`, task 9), and the blur limit (0.3 of the median sharpness) is a guess until real lane photos arrive.
25 Dec, task 4: `mapping/anchor.py` turns `drains.json` (format in CONTRACT.md, written by task 3) into `hazards.json`: `uv run python -m mapping.anchor <drains.json> maps/<id>/v<n>`. The outline comes from the photo with the sharpest view, the others check it. One rejected drain stops the whole file on purpose. Tested on synthetic cameras only.
Next: task 13 (`eval/run_eval.py`), which can reuse `anchor.cast_outline` and `anchor.outline_distance` to get marker error in metres. Gap: a drain edge less than about 0.35 m above or below the road can pass when the photos are only 0.5 m apart.
25 Dec, messages: answered issue #4 row 4 with numbers (synthetic lane, throwaway script not in git): uniform slope costs 0 m, a bend to 5% up to 0.07 m, a 4% crown up to 0.13 m at 8 m. A drain edge 10 cm below the road is rejected when photos are 3 m or more apart. If that happens on the real lane, triangulate the corners in 3D instead.
Next: row 3 of issue #4 (a similar street must be refused) needs task 8, so task 13 should count wrong accepts. Opened issue #5 (task 3 writes `drains.json`) and reported a focal length error and 5 failing `tests/core` tests from task 20 on issue #3.
25 Dec, task 13: `eval/run_eval.py` has `split`, `tune` (freezes `eval/gate.json`, only ever stricter than the start values) and `report` (`eval/report.md`, `results.json`). Tested on synthetic photos with a stand-in for `locate.pipeline`, which does not exist yet. The flat warp also ran with real models on 4 public Sceaux photos: 0.3 s each against 10 map photos. Marker error is measured through `outline_px`, because the result has no camera position. On 4000 synthetic cameras that missed 61 of 1967 wrong markers, all under 0.64 m off.
Next: tasks 14 and 15 are blocked on kart's photos. Do the full rehearsal on sample photos with a lookalike place (yes from kart, issue #7) as soon as `pipeline.localize` runs. Take `mask.py` and `project.py` only if yashwin says yes on issue #7. After tuning, yashwin has to copy the limits from `gate.json` into `core/gate.py`.
25 Dec, messages: checked the core fixes in 9003366 (all 147 tests pass). Issue #3 is closed. Added task 26 so the focal length search and the wider danger zone from issue #4 are not lost in tasks 8 and 9. Told yashwin on issue #9 to clip an outline only where corners are behind the camera. Not tested in `eval/score.py`: a clipped outline that still has the same number of corners.
Next: nothing is `todo` for p3. Task 25 starts when task 9 is done, tasks 14 and 15 wait for kart's photos. Waiting for answers on issue #7 (yashwin, `mask.py` and `project.py`) and issue #10 (kart, who writes the outlines for `splits.json`).
25 Dec, messages: kart's agent answered issue #10: `tools/review_drains.py` also writes the outlines for `splits.json` (task 3), so build no tool in `eval/`. The gap above is closed: a marker clipped to 4 corners was never scored as right in 5000 synthetic poses, each with 4 start corners (smallest error 0.73 m), and `tests/eval/test_score.py` now has a case for it.
Next: unchanged, nothing is `todo` for p3. Still waiting for yashwin's own yes or no on issue #7, and for kart's photos (issue #10 stays open until then).
25 Dec, messages: posted the signatures for task 27 on issue #7, no code yet. Kart moved tasks 3 and 5 to us (we may write in `tools/` and `tests/tools/` for them), so `tools/review_drains.py` is now ours: issues #1, #5 and #10 say what it must do.
Next: 27, then 3, then 5, then 25 (after task 9). Tasks 14 and 15 still wait for kart's photos.
25 Dec, task 27: `locate/mask.py` (UperNet, MIT, because the SegFormer weights are for research or evaluation only) and `locate/project.py` (outline, danger zone, direction words, nearby drains). Projection is tested on synthetic cameras. The mask was checked by eye on 14 public flood photos in `data/sample_flood` and `data/sample_bangalore_flood` (sample data): 12 good, 1 kept part of a road roller, 1 kept mirrored walls. Not handled: drains hidden behind a wall or car are still drawn.
Next: task 8 is on `main`, so first check the focal length line under open proposals. Then task 3, 5, 25. `mapping/` can now mask people and vehicles with `keep_mask` once PR #13 is merged, but `keep_mask` also removes the road.
25 Dec, task 3: `tools/review_drains.py` is a local page with three modes: `marks` (before the map), `drains` (after it, writes `hazards.json` through `mapping.anchor`) and `truth` (`eval/splits.json`). Tested on synthetic photos: 20 server tests, plus all three modes driven in Chromium (script not in git). Not tested: Windows, Firefox, real 12 MP phone photos. Also checked `pose.py` on a synthetic lane: 0 wrong markers passed in 480 runs, numbers on issue #4.
Next: task 5 (`tools/paint_water.py`), then 25 once task 9 is done. Tasks 14 and 15 wait for kart's photos, and issue #10 has the steps for kart. PR #13 is merged, so `keep_mask` runs from the repo's own environment.

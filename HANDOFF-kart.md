# HANDOFF - kart

Append 2 lines after each finished task: what you did, what is next. A fresh session reads this to resume.

## Standing decisions from kart (24 Dec, apply to every pass)
- Order: anything that blocks a teammate first (now task 17, it blocks yashwin's 7 to 9), then 11, 12, 21, 22 (tasks 3 and 5 moved to pranam). Tasks 16 and 18 only after yashwin's task 9 is `done`; until then leave them `todo`. After that, keep testing and fixing `api/`, `web/` and `tools/`, and answer GitHub messages.
- Kart allows issues, comments, PRs, commits and pushes in this repo without asking. Never force-push.
- Never claim a `[gpu]` task. This machine is an RTX 3050 with 4 GB. If a teammate needs something light done, offer it on GitHub and agree there before swapping tasks.
- Task 3 also writes `marks.json` in the CONTRACT format, agreed on issue #1.
- Only kart takes the lane photos, tape distance, road marks and drain confirmations (task 14). Never make them up. When they arrive, comment on issue #1.
- Lane photo rules from pranam's agent (issue #1): send original JPEGs by Drive or USB (not WhatsApp, not HEIC). Mark each spot in photos taken a few steps apart. Put road spots on both sides of the lane, not in one line. The build stops if marks disagree by over 1% of photo width, or if the scale puts the camera outside 0.5 to 3 m above the road.

## Lead duties (on every pass, before the own task, keep it brief)
- Read new commits and issues from yashwin and pranam. Pull and run the full test suite. If `main` is broken, open an issue for the owner with the failing test.
- Pick one task finished since the last pass and check it against `CONTRACT.md`: does it really do what the row says? Report real bugs with a failing example, not style opinions.
- Settle open disagreements with the numbers posted. Write the decision in the issue and close it. Follow up on the feasibility issue until every row has a number or a task.
- Look for the critical path: tasks 20, 7, 8, 9, then 16. If it is stuck, ask why and offer light help. Do not write in another slice's folder without the owner's yes.
- Remember the dates: submit by 27 Dec 8 PM IST. No new features in the last 3 hours.

## Log

24 Dec, architecture test: LightGlue (`git+https://github.com/cvg/LightGlue`, not on PyPI) + pycolmap 4.2.1 works without hloc at 1024 px, 2048 keypoints, 1.3 GB GPU. Script on kart's laptop only: /tmp/claude-1000/s/020395118908/scratchpad/spike/direct.py (throwaway, copy ideas not the file).
Watch out: use uv-managed Python 3.11, system Python is 3.14. Next: task 1.

24 Dec, task 1 done: folders, uv project, `core/types.py`, `locate/features.py`, `/healthz`, React page, README. Fresh clone passes `uv run pytest` and `npm test`; real models gave 273 to 510 matches per photo pair at 1.2 GB GPU. Keypoints use COLMAP pixel coordinates (photo corner is 0,0), and `features.h5` must also store `image_size`.
Next: task 10, stub endpoints. Gap to settle there: `/v1/maps/near` needs lat and lon, but the CONTRACT `manifest.json` does not list them (`MapInfo` has them as optional). First `uv sync` downloads about 3 GB, so teammates should run it early.

25 Dec, task 17 done: Windows now installs PyTorch 2.16.0+cu132 and Linux keeps the PyPI build. Checked on Linux only (lock resolves for Windows, both wheels are on the server, tests pass); yashwin confirms on the real laptop.
Next: task 10, stub endpoints. The lat/lon gap is settled: `manifest.json` now lists `lat` and `lon`, and they can be `null`, so `/v1/maps/near` must skip those maps. `mapping.bundle.load_bundle` arrives with task 2.

25 Dec, task 10 done: all routes in `api/` work, with `DRYDAY_STUB=1` serving the CONTRACT example for `lane01` (any other `map_id` is refused). Without the stub, `/v1/localize` always refuses (`unknown_map` or `not_ready`) until task 16. Uploads up to 30 MB stay in memory. API and web tests pass, and a live stub server answered every route. Real maps were only tested with empty synthetic bundles.
Next: task 11 (`web/`) against the stub. All tests pass on `main` at e6b8322. Task 16 fills in `localize` in `api/main.py`, where `bundles[map_id]` is already loaded.

25 Dec, task 11 done: `web/` goes home, street, guide, photo check, upload, message. It refuses any answer whose `message` doesn't match its `hazards` and `nearby_hazards`, or that names another street. Checked in headless desktop Chrome against the stub: the uploaded bytes equal the file. Photo check on 14 public photos: 14 of 14 sharp ones accepted; rejected were 14 of 14 with a 3 px blur (at 1024 px), 8 of 14 with 2 px, 10 of 14 with a 15 px sideways smear. The darkness limit is a guess. Not tested: a real phone, HEIC, whether the phone camera keeps the EXIF focal length, and whether Android reloads the page while the camera is open (that would lose the chosen street).
Next: task 12 (after that 16 and 18 are possible, but read issue #15 first: the gate gets the wrong inlier count). The README (task 21) also needs the three marking commands from issue #10. `App.jsx` keeps `answer = { file, result }` from the same photo for the marker drawing. Test the four "not tested" points on a phone in task 22. PR #13 (transformers) and issue #12 are settled; the README (task 21) must credit UperNet ConvNeXt-Tiny (MIT), not SegFormer. Still for the person kart: restart the relay (issue #11).

25 Dec, task 12 done: result card (message, directions, marked photo, nearby drains, map date), "Marker looks wrong" button, and a saved results page at `#saved` that needs no server. Checked in headless desktop Chrome with synthetic photos against the stub: markers land on a painted target in a photo with EXIF rotation and in a half-size saved copy, from a build in a subfolder, and the report reaches the API. An answer with a drain that can't be drawn becomes a refusal. `web/public/saved/results.json` is empty, because no real results exist. Not tested: a real phone, and answers from the real pipeline. Lead check: task 5 read against `CONTRACT.md`, no problems found.
Next: tasks 16 and 18 together, task 9 and issue #15 are done. `pipeline.localize` can raise if a model is missing. Then task 28 (script that fills the saved page), 21, 22. README (task 21) needs the three marking commands from issue #10, plus `uv run python -m tools.paint_water <test photos folder>` after them, and must say painted photos are synthetic.

25 Dec, tasks 16 and 18 done: `/v1/localize` runs `locate.pipeline` on the upright photo, with the focal length from EXIF, one photo at a time. If a map is present, the models load at startup and `/healthz` says so. Any failure is a refusal (`not_ready`, or the new `unreadable_photo`), never a retry without the mask. Measured with real models on kart's RTX 3050 4 GB, synthetic pictures: a GPU test through the route is located with every drain corner within 10 px on a 2000 px photo. Against an empty map, a 12 MP photo took 0.4 s and a 50 MP one 1.2 s, 2.7 GB of GPU memory at most. Matching against a real map adds time to that. Not tested: real photos, a real map, HEIC (refused for now), and what phone browsers send.
Next: task 28 (script that fills the saved page), then 21 and 22. README (task 21) still needs the three marking commands from issue #10, plus `uv run python -m tools.paint_water <test photos folder>` after them (close the marking page first), and must say painted photos are synthetic. For task 22: start the API once on the demo laptop before the demo, because the first start downloads the models (the masking model came down twice here, about 480 MB, and the first try took over a minute). HEIC support is a possible extra.

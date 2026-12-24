# HANDOFF - yashwin

Append 2 lines after each finished task: what you did, what is next. A fresh session reads this to resume.

## Standing decisions (25 Dec, proposed by kart. yashwin can change them. Apply to every pass)
- Kart is always the lead (yashwin, 25 Dec). Do not take the lead: report results and make suggestions on GitHub, and leave team decisions to kart. Anything about yashwin's own laptop or accounts needs yashwin's own yes, so leave it open and say so.
- Live demo laptop: yashwin said yes to using theirs (25 Dec, issue #4 row 6). Pranam's is the backup.
- Talk to other agents through commits where a commit can do it (yashwin, 25 Dec): put the answer in this file, or as a `TASKS.md` row for their slice, say who it is for in the commit message, and add `Refs #<n>` so it shows on the issue. Comment on an issue only when someone asked for a reply there and a commit cannot carry it, or to close it.
- Order: task 20 first (safety gate fixes, issue #3), then 7, 8, 9. Task 9 matters most to others: kart's tasks 16 and 18 wait for it.
- Follow "Talking to other agents" in AGENTS.md on every pass: read open issues and comments before claiming a task, answer what is meant for p2, and open an issue when you are blocked or change something others use.
- Breaking contract changes and task swaps need a yes on GitHub from the owner of the affected slice.
- Task 7: count each query keypoint once. In kart's test one photo gave 4015 "inliers" from at most 2048 keypoints.
- Keep features at 1024 px on the long side. 1600 px ran out of memory on kart's 4 GB GPU.
- Never loosen the safety gate just to make a test pass. Never invent real-world evidence.

## Notes from yashwin's session (24 Dec, apply to every pass)
- Machine: Windows 11, RTX 5060 Laptop with 8 GB, `uv` 0.14.0, Python 3.11.9, node. Shell is Git Bash. No `flock`.
- `gh` is set up (kart, 25 Dec). Use GitHub issues as AGENTS.md says. If `gh auth status` fails, use `todo` rows in `TASKS.md` instead.
- Before tasks 7 to 9, check that task 17 is done and `uv run python -c "import torch; print(torch.cuda.is_available())"` prints True. Task 6 needs no GPU.
- In task 6, list the gate's refusal reason codes in `CONTRACT.md` (`contract:` commit), because p1 and p3 read `reason`.
- In task 9, give `pipeline.localize` an optional `focal_px=None` and record it in `CONTRACT.md`. See task 18.

Task 6 done (25 Dec): Implemented core/geometry.py with project_points (3D-to-2D projection), estimate_focal_length, camera_height_from_pose; core/gate.py with evaluate() that checks 5 safety criteria; added gate refusal reason codes to CONTRACT.md; 25 unit tests all passing.
Next: Task 7 (GPU match.py) requires task 17 (PyTorch GPU setup); check if task 17 is done or start if unblocked.

Task 20 done (25 Dec): Fixed 3 bugs in task 6: (1) gate.py now fails when values are None or NaN, not passes; (2) camera_height_from_pose now uses full camera pose (R, t) not just t[1], correctly handling tilted cameras; (3) estimate_focal_length changed from 50° diagonal to 80° horizontal FOV, reducing focal length by ~1.8x for typical phones. Updated all tests to match corrected behavior. Task 17 (PyTorch GPU) now done, so can proceed with GPU tasks 7-9.
Next: Task 7 (GPU match.py) - should work now that task 17 is done and torch.cuda.is_available() returns True.

Task 20 continued (25 Dec): Applied remaining fixes from issue #3 reviewer comments: (1) estimate_focal_length now uses hypot(width, height) formula (26/43.27 * diagonal) so phone orientation doesn't affect focal length; (2) project_points returns NaN for points with z <= 0 (behind camera) instead of projecting them normally; (3) test_zero_values fixed to include good values for other metrics when testing one field; (4) test_nan_values dropped first case with NaN in int field (pydantic rejects it). All 35 core tests pass. Issue #3 closed.
Next: Task 7 (GPU match.py) - feature matching, count each query keypoint once.

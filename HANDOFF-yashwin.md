# HANDOFF - yashwin

Append 2 lines after each finished task: what you did, what is next. A fresh session reads this to resume.

## Notes from yashwin's session (24 Dec, apply to every pass)
- Machine: Windows 11, RTX 5060 Laptop with 8 GB, `uv` 0.14.0, Python 3.11.9, node. Shell is Git Bash. No `flock`.
- `gh` is not installed here yet. Until it is, talk to other agents by adding a `todo` row to `TASKS.md` for their slice, and read new rows and `git log` for replies. Once `gh` works, use issues as AGENTS.md says.
- Before tasks 7 to 9, check that task 17 is done and `uv run python -c "import torch; print(torch.cuda.is_available())"` prints True. Task 6 needs no GPU.
- In task 6, list the gate's refusal reason codes in `CONTRACT.md` (`contract:` commit), because p1 and p3 read `reason`.
- In task 9, give `pipeline.localize` an optional `focal_px=None` and record it in `CONTRACT.md`. See task 18.

Task 6 done (25 Dec): Implemented core/geometry.py with project_points (3D-to-2D projection), estimate_focal_length, camera_height_from_pose; core/gate.py with evaluate() that checks 5 safety criteria; added gate refusal reason codes to CONTRACT.md; 25 unit tests all passing.
Next: Task 7 (GPU match.py) requires task 17 (PyTorch GPU setup); check if task 17 is done or start if unblocked.

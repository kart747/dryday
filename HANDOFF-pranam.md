# HANDOFF - pranam

Append 2 lines after each finished task: what you did, what is next. A fresh session reads this to resume.

24 Dec, tip for task 2 (tested by kart with pycolmap 4.2.1): write keypoints and LightGlue matches into `pycolmap.Database`, then `verify_matches`, then `incremental_mapping`. 9 photos mapped, 0.77 px error.
Do not use COLMAP's built-in ALIKED: the pip wheels have no ONNX and it aborts. Next: task 2 once task 1 is done.

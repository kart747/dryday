# DryDay

DryDay maps a street on a dry day, then marks its hidden drains on a photo taken during a flood.
It only ever says "don't step here". It never says a path is safe.

When it is not sure where the photo was taken, it refuses, because a confident wrong marker is worse than no marker.

## Status on 25 December 2026

- The whole chain runs, from dry-day photos to a marker on a new photo. So far it was only tried on public sample photos and synthetic pictures.
- **No real street is mapped yet, and there are no results from a real street or a real flood.**
- Maps are not in git. A fresh clone can run the tests and the app with a made-up example.

[CONTRACT.md](CONTRACT.md) has the current routes, data shapes and safety limits.
[PLAN.md](PLAN.md) is the plan we started from. Where the two differ, CONTRACT.md is right.

## How it works

**On a dry day, once per street**

1. A person takes 60 to 100 overlapping photos and measures one distance with a tape.
2. ALIKED finds features, LightGlue matches them between photos, and COLMAP builds a 3D map. The tape distance sets the scale, and marked road spots set the road plane.
3. A person outlines each drain by hand in 2 or more photos and confirms it. The outlines are placed on the road plane. If the photos disagree by more than 0.15 m, the drain is rejected.

**During a flood, one photo at a time**

1. The person picks their street and takes one photo from dry ground.
2. A segmentation model (UperNet) masks out water, road, people, vehicles and sky. Water mirrors buildings, and those reflections could be matched by mistake.
3. The rest is matched against every photo in the map, which gives the camera position and focal length.
4. The safety gate checks that position. If one check fails, the app refuses.
5. The drain is drawn in red with a danger zone around it. The zone covers the drain at road level and seen through 0.5 m of water, plus the measured uncertainty.

**The safety gate** is plain code with no model in it ([core/gate.py](core/gate.py)). All five checks must pass:

| check | limit |
|---|---|
| matches that agree on one camera position | at least 30 |
| share of matches that agree | at least 45% (provisional, see [Measured so far](#measured-so-far)) |
| spread over the photo | at least 4 of 16 grid cells |
| position uncertainty, from 50 repeated solves | at most 0.5 m |
| camera height above the road | 0.8 to 2.2 m |

**The app has four answers.** None of them says a path is safe:

| case | message |
|---|---|
| drain in the photo | Open drain here. Don't step here. |
| drain within about 5 m, outside the photo | Open drain near you, outside this photo. Don't walk through the water. |
| no mapped drain in view or nearby | No mapped drain in this view. This does not mean it is safe. |
| refused | Can't locate this street. Don't walk through the water. |

Photos are processed in memory and never stored.

## Set up

You need [uv](https://docs.astral.sh/uv/) and Node 22.12 or newer. uv installs Python 3.11 itself.

```bash
cp .env.example .env
uv sync                      # several GB the first time, because of PyTorch
npm --prefix web ci
```

Check that PyTorch sees the GPU. If this prints `False`, set `DRYDAY_DEVICE=cpu` in `.env`:

```bash
uv run python -c "import torch; print(torch.cuda.is_available())"
```

## Run

```bash
uv run uvicorn api.main:app --reload --env-file .env    # http://localhost:8000/healthz
npm --prefix web run dev                                # http://localhost:5173
```

No GPU or map yet? Set `DRYDAY_STUB=1` in `.env` and the API returns a made-up example for map `lane01`.
Any other `map_id` is refused, so you can test both cards.

If there is a map, the API loads its models before it answers, and downloads them the first time (several hundred MB).
`/healthz` shows `models_loaded: true` when photos can be located. If it is `false`, every photo is refused and the log says why.

Only uvicorn reads `.env`. For other Python commands, use `uv run --env-file .env ...`.

## Fill the saved results page

The page at `#saved` works without a server. It shows the photos and answers in `web/public/saved/`.
With the API running with a real map (not the stub):

```bash
uv run python -m tools.save_results lane01 --photo tarp.jpg "Tarp over the drain" --photo other.jpg "A street that is not mapped"
```

Each run replaces the whole page. Saved photos are small and hold no EXIF or GPS, but they are public:
look at each one for faces and number plates before you commit it.

## Test

```bash
uv run pytest            # fast, no GPU and no model download
uv run pytest -m gpu     # real models, needs CUDA
npm --prefix web test
```

## Folders

| folder | what is in it |
|--------|---------------|
| `core/` | shared types, geometry, safety gate. No models. |
| `mapping/` | dry day: photos to map bundle |
| `locate/` | flood day: one photo to a camera position and markers |
| `api/` | FastAPI service |
| `web/` | React app |
| `tools/` | drain review, painted-water test photos, saved results page |
| `eval/` | accuracy numbers |
| `maps/` | map bundles, not in git |

## Working on it

See [AGENTS.md](AGENTS.md). Run `bin/relay.sh <your-name>` to start your agent.

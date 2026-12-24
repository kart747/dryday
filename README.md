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

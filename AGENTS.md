# AGENTS.md (read this first)

You are one of 3 agents building this project together. Each works for a different teammate.

## Rules
- Read `CONTRACT.md` before coding. Never change it without a commit message starting `contract:`.
- Only edit files in your slice's folder (see the table below). Need a change elsewhere? Add a `todo` row to `TASKS.md` for that slice instead.
- Claim tasks in `TASKS.md` before working. One task at a time.
- Commit small and often. Pull with rebase before every push. Never force-push.
- Run the tests before marking a task `done`.
- After each task, append 2 lines to `HANDOFF-<your-name>.md`: what you did, what is next.
- Never invent real-world evidence: lane photos, tape measurements, ground truth, accuracy numbers, or a person's confirmation of a drain. Only people supply these. Test with synthetic data, clearly named as synthetic.
- Tasks marked `blocked` need a person first. Agents skip them.
- No new features in the last 3 hours. Only fixes, README and demo.

## Slices
| slice | folder | owner |
|-------|--------|-------|
| p1 | `mapping/`, `tools/`, `tests/mapping/`, `tests/tools/` | kart |
| p2 | `core/`, `locate/`, `tests/core/`, `tests/locate/` | yashwin |
| p3 | `api/`, `web/`, `eval/`, `tests/api/`, `tests/eval/` | pranam |

Exception: task 1 (skeleton) belongs to p1 but may create every folder and the root files. Nobody else starts until it is `done`.

## Compute rules (who runs what)
- **yashwin** has the strongest GPU, **pranam** the second, **kart** the weakest. Heavy compute goes to them.
- GPU-heavy tasks (mapping, pose, training, big inference, batch jobs) belong ONLY to yashwin or pranam. Mark them `[gpu]` in `TASKS.md`. Heaviest first goes to yashwin, next to pranam.
- kart takes light tasks: API, glue code, UI, demo, README, pitch, merge reviews. kart never claims a `[gpu]` task.
- If a `[gpu]` task is `todo` and its owner is busy, the other GPU person may take it. kart may not.
- A task that needs a GPU must say so in its row. Never assume the machine running it has one.
- Big files (models, maps, datasets, outputs) never go in git. Put them on Drive or a GitHub release and add the link to `CONTRACT.md`.
- Check `nvidia-smi` before starting a `[gpu]` task. If it fails, stop and write why in your `HANDOFF-<name>.md`.

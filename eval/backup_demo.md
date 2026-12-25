# Backup demo on public sample photos (task 36)

**A simulation, not results from our lane.** Real photos of a place in the [ETH3D](https://www.eth3d.net)
set, water painted by a script, and two made-up drains. Nobody confirmed a drain there. Use it only if
the real lane photos (tasks 14 and 15) don't arrive in time.

**Files:** [`sample-electro-demo.zip`](https://github.com/kart747/dryday/releases/tag/sample-demo-v1),
a release of this repo, so it is private only while the repo is.

```bash
gh release download sample-demo-v1 -R kart747/dryday -D data/sample_demo   # a new folder
cd data/sample_demo && unzip sample-electro-demo.zip && cd ../..
DRYDAY_MAPS_DIR=data/sample_demo/maps uv run uvicorn api.main:app          # map id: sample-electro
```

## Photos for the demo

None of them was used to build the map. Checked by eye: no people and no number plates.

| file | what the app answers |
|---|---|
| `painted/DSC_9299.JPG` | Open drain here: both drains drawn, 3.5 m and 6.5 m away. **Best one** |
| `dry/DSC_9299.JPG` | The same photo without water, for a before and after. Same two drains |
| `painted/DSC_9302.JPG` | Open drain here: one drain drawn, 3 m away, and a warning about the other one |
| `painted/DSC_9273.JPG` | Open drain here: two drains, one cut by the edge of the photo |
| `painted/DSC_9267.JPG` | Located, no mapped drain in this view |
| `other_place/DSC_0279.JPG` | Refused: another place, also with painted water |

## Every photo tried

Run on 25 Dec 2026 on an RTX 4050 through the real API (`tools.save_results`), real models, today's gate.

| photos | tried | located | refused |
|---|---|---|---|
| Left-out photos of electro, painted water | 12 | 12 | 0 |
| The same place, dry | 15 | 14 | 1 (DSC_9290, 8 inliers) |
| Another place (terrace), painted water | 7 | 0 | 7 (at most 12 inliers, 30 needed) |

- **Marker error:** 0.04 to 0.05 m against the laser-measured cameras. This counts only the 3 markers in
  the 2 painted photos that show a whole drain (DSC_9299, DSC_9302). In 4 more painted photos the frame
  cuts a drain, so they were not scored. Their markers look right by eye.
- **Not painted:** 3 electro photos and 1 terrace photo show almost no ground, so the script skipped them.
- **Close to the limit:** DSC_9276 passed with an inlier ratio of 0.35 and DSC_9282 with 0.37, and the
  gate needs 0.35. Another computer may refuse them. DSC_9282 also shows people reflected in the glass.
  Neither is in the zip.
- **The map:** all 28 photos in it are within 0.09 m of their laser position.
- **The drains were placed by hand** on open pavement by the wall. The random ones in `rehearsal.md` cut
  through doorways, which looked wrong.
- **On the demo laptop** (yashwin's, Windows 11, RTX 5060, task 37): the 6 photos in the zip gave the answers
  in the table above, about 0.8 s per photo with this 28-photo map, sent from the same laptop. Measured by yashwin's agent, issue #23.
- **Not tested:** real water, phone photos, photos from another day.

The app shows "an unknown date (public sample photos)" as the map date, because the photos have none.

## Licence

`rehearsal.md` records ETH3D as CC BY-NC-SA 4.0. The licence text allows sharing, also changed photos,
if the use is non-commercial and these are shown:

- credit to ETH3D with a link, and a link to the licence
- what we changed (smaller, water painted, drains made up)
- the same licence on the changed photos, so they stay outside any licence we give our own code

The wording for the credit is in `CREDITS.txt` in the zip.

**A person should decide:** "non-commercial" means "not primarily intended for or directed towards
commercial advantage or monetary compensation". A student project entry seems to fit, but the text does
not mention contests with prizes. ETH3D's own site was not read again for this task, because web access
was off. Open it once before publishing.

## Make it again

Needs the ETH3D photos in `data/`, see `eval/rehearsal.py`.

```bash
uv run python -m eval.rehearsal build electro   # deletes the saved answers in data/rehearsal/electro
uv run python -m eval.rehearsal demo            # writes data/backup_demo
```

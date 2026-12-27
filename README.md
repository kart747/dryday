# DryDay

Flood water hides open drains. On a dry day, people report them. In the rain, DryDay warns riders by voice before they reach one.
It never says a road or a path is safe.

| feature | for whom | what it does |
|---|---|---|
| **Ride with warnings** | riders | Speaks before each confirmed drain: "Open drain in 80 metres, on your left. Slow down, and keep away from the left edge." |
| Report a danger, drain map | anyone who passes one on a dry day | A photo, a place and a side of the road. A reviewer confirms it |
| Repair list | the people who repair the road, such as a ward office | The reported places as a table, with a map link for each. Confirmed ones first |
| Map file | other map programs, such as a city's or a delivery company's | The same places as GeoJSON. Each one says if it is confirmed |
| Check a flood photo | someone on foot, on a street that was mapped in 3D | Marks the hidden drains on one photo, or refuses. This is the part with the AI models |

When the photo check is not sure where a photo was taken, it refuses, because a confident wrong marker is worse than no marker.

![Three phone screens. 1: a simulated ride, "90 m, open drain, on your left, slow down". 2: a flooded street drawn by a computer, with the hidden drain marked in red. 3: the same view without the water, and the drain is inside the marker.](docs/screens.png)

*Left: a simulated ride with made-up drains. Middle and right: a street drawn by a computer. The marker was computed from the flooded picture only, then the water was taken away.*

## Check it yourself

**No GPU, account or key needed.** Tried in a fresh clone on Linux, with Node 22.12 or newer and [uv](https://docs.astral.sh/uv/):

```bash
npm --prefix web ci

# 1. Test the warning rules and the safety gate, without installing PyTorch
npm --prefix web test
uv run --no-project --python 3.11 --with pytest --with numpy --with pydantic --with pillow python -m pytest tests/core

# 2. Try the app without our server
VITE_NO_SERVER=1 npm --prefix web run build
python3 -m http.server 8032 --bind 127.0.0.1 -d web/dist
```

- **Watch it in under 3 minutes:** <http://localhost:8032/#demo>, with the sound on. A simulation on a drawn street: a drain is reported, it rains, the phone warns by voice, and the photo check marks the drain.
- **Try it yourself:** <http://localhost:8032>. Report a made-up drain, confirm it as the reviewer, then hear it on the simulated ride.

**On 27 December 2026,** 383 Python tests and 341 web tests passed on a Linux laptop. The 4 tests that load the real models were not run that day. The full Python suite needs the [setup](#set-up) below.

| what to judge | what we did | where to check it |
|---|---|---|
| **Impact** | A rider hears about a hidden drain before reaching it. No sensors, only phones and a reviewer. No users yet | [the problem](SUBMISSION.md#the-problem), [what is not proven](SUBMISSION.md#impact-and-what-is-not-proven) |
| **AI and technical work** | Three pretrained models and a 3D map find the camera's position, with water masked out. Plain code then decides whether to trust it | [pipeline.py](locate/pipeline.py), [pose.py](locate/pose.py), [gate.py](core/gate.py), [the models](#credits-and-licences) |
| **Innovation** | It marks a drain nobody can see, and refuses when it is not sure. A lookalike street and wrong matches each have a test | [test_pipeline.py](tests/locate/test_pipeline.py), [similar work](SUBMISSION.md#similar-work) |
| **Completeness** | Report, review, ride and photo check work in one app. After one visit, warnings also work without a connection, from the last list | [guide.test.js](web/src/ride/guide.test.js), [test_drains.py](tests/api/test_drains.py) |
| **Honest results** | We publish the failures too: 12 of 152 photos of a similar building were wrongly accepted at first. We made the gate stricter, and 2 of all 14 lookalikes still get through | [Measured so far](#measured-so-far), [rehearsal.md](eval/rehearsal.md), [Limits](#limits) |

**Where we chose not to use AI:** a rider warning must be predictable, so it is plain rules with tests. A person confirms every drain in a 3D map.

## Status on 26 December 2026

- **Warnings for riders work in the app, tried on a computer only,** with made-up drains and simulated GPS. No real ride yet, and no real drain has been reported yet.
- **The photo check runs from dry-day photos to a marker on a new photo.** It was tried on public sample photos and, by eye, in one yard with a stand-in drain.
- **No real street is mapped yet, and there are no results from a real street or a real flood.**
- Maps and reports are not in git. A fresh clone can run the tests, the simulated ride, and the photo check with a made-up example.

[CONTRACT.md](CONTRACT.md) has the current routes, data shapes and safety limits.
[PLAN.md](PLAN.md) is the plan we started from, with a note on what changed. Where the two differ, CONTRACT.md is right.

## How it works

![Diagram of both features. Riders: report a drain, a reviewer or 3 networks confirm it, the phone warns by voice. Photo check: dry photos become a 3D map with outlined drains, then a flood photo is masked, matched, located, and either marked or refused by the safety gate.](docs/architecture.png)

### Warnings for riders

1. **Report, on a dry day.** One photo, the place on a map, and the side of the road.
2. **Confirm.** A reviewer looks at it, or phones on 3 different networks report the same drain. Until then it is shown on the map as "reported" and not spoken.
3. **Ride.** The phone follows its own GPS, with or without a route, and speaks about 12 seconds before a drain: 100 m at 30 km/h, never less than 50 m on a route if the drain is known by then. It names the side only when it is known.

- **Five kinds of danger that rain hides or makes:** an open drain or manhole, a deep pothole, an open trench where the road is dug up, an underpass that floods ("Turn back if there is water") and a live wire or open electric box ("Stay away from water and poles there"). All go through the same report, review and voice.
- **On foot** it speaks from about 25 m. GPS can be 10 m off or more, so it can't say exactly where to step. After a stop, or when someone turns back, it says the danger again, without a side.
- These are plain rules on the phone, with no AI ([web/src/ride/guide.js](web/src/ride/guide.js)).
- **Silence should not look like "no drains here":** lost GPS, a refused location, a missing drain list and a locked phone are all spoken.
- **The voice speaks English, Kannada or Hindi,** chosen on the ride screen. The screen stays in English. Without a working voice for the language, the app says so and speaks English.
- **"Hazard here"** saves a spot on the phone during a ride. The next ride warns about it, and it can be reported later.
- The rider's position stays on the phone, except to load the map and the drains around it, and to find a route.
- Reported drains and the drains in a 3D street map are two separate lists today.

### The flood photo check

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
| share of matches that agree | at least 35%, see [Measured so far](#measured-so-far) |
| spread over the photo | at least 4 of 16 grid cells |
| position uncertainty, from 50 repeated solves | at most 0.5 m |
| camera height above the road | 0.8 to 2.2 m |

**The photo check has four answers.** None of them says a path is safe:

| case | message |
|---|---|
| drain in the photo | Open drain here. Don't step here. |
| drain within about 5 m, outside the photo | Open drain near you, outside this photo. Don't walk through the water. |
| no mapped drain in view or nearby | No mapped drain in this view. This does not mean it is safe. |
| refused | Can't locate this street. Don't walk through the water. |

Flood photos are processed in memory and never stored. Photos sent with a drain report are kept for the reviewer, smaller and without their EXIF data. They are deleted when the same phone sends a newer one, or when the reviewer removes the drain. A video of a drain stays on the phone: the app sends about 2 pictures per second from it, without sound or location, and the same rules apply to them.

## Measured so far

**On a real ride: not measured yet.** Nobody has ridden with it.

**The photo check on our street: not measured yet.** The test needs a mapped street and photos with known drain positions.

**The photo check on public sample photos.** We ran the chain on 5 places from [ETH3D](https://www.eth3d.net). These photos are dry, taken with a good camera, and each place was photographed on one day. The drains and the water in them are synthetic. Full tables: [eval/rehearsal.md](eval/rehearsal.md).

| question | result |
|---|---|
| New photos of 2 places with a correct map | 22 of 23 located, none wrong, worst marker 0.10 m off |
| The same photos with painted water | 19 of 19 located, none wrong |
| **New photos of a third place with a correct map** | **41 of 57 located, 6 of them wrong:** 2 in the other wing of the building, 3 taken 19 to 23 m from the nearest map photo with markers 0.70 to 0.91 m off, 1 with a drain that has no corner in the photo |
| Photos of clearly different places | 0 of 279 accepted |
| **Photos of a similar building** | **12 of 152 accepted, all wrong** |
| **The other wing of the same building** | **2 photos placed 26 m and 29 m off** |
| **Maps built from repeated windows** | **2 of 5 maps came out folded.** Nothing reported it then, the build now warns on both |

These runs used a gate that accepted 25% agreeing matches. The limit is now 35%. Applied to the same photos, it stops 12 of the 14 lookalike photos above and refuses 4 of 114 right answers. **2 lookalike photos still get through:**

| lowest share of agreeing matches | right answers kept | wrong places accepted |
|---|---|---|
| 25% (used for the results above) | 114 of 114 | 14 |
| **35% (now in the app)** | 110 of 114 | 2 |
| 45% | 98 of 114 | 1 |
| 55% | 87 of 114 | 0 |

The limit was chosen on the same photos that showed the problem, so the table does not prove how the gate treats lookalike streets elsewhere. We will check it again with photos of our own street and a similar one.

**On a drawn street, where the true drain position is known exactly.** 40 new flooded pictures from random spots, on an RTX 3050 laptop. Run it with `tools.drawn_street data/drawn --check maps/drawn-street/v1`.

| question | result |
|---|---|
| Flooded pictures of the mapped street | 20 of 20 located, markers at most 1 cm off (19 with the whole drain in view) |
| Flooded pictures of another drawn street | 0 of 20 accepted |

**This is much easier than real life:** a perfect camera with a known focal length, no people or cars, and the same light in every dry picture. It shows that the steps fit together and that muddy, mirroring water alone does not break them. It says nothing about how exact a marker is on a real street.

**Speed of the photo check.** On an RTX 5060 laptop, matching one photo against 100 map photos took 1.44 s. This was measured on synthetic pictures and leaves out the mask and the other steps. The whole answer took about 0.8 s per photo (median 0.77 s, 51 requests) on the same laptop with a small sample map of 28 photos. The photos were sent from the laptop itself, so a phone and the tunnel come on top ([issue #23](https://github.com/kart747/dryday/issues/23)). Seconds per photo on a map of our own street: not measured yet.

**Many drains, for a whole city.** Measured on 26 December with made-up drains spread over Bengaluru, on an RTX 4050 laptop (the graphics card is not used for this). Sizes are after compression, which a web server or Cloudflare does.

| made-up drains | before: one list | now: the squares around a rider |
|---|---|---|
| 1,000 | all, 33 KB, 6 ms | all in one list, the same |
| 10,000 | **only 5,000 of them, without a warning** | 6 KB, 4 ms |
| 100,000 | **only 5,000 of them, without a warning** | 53 KB, 20 ms |

- **How it works:** up to 2,000 drains, a phone loads all of them, which also works when the connection drops. Above that, the server refuses to send one list, and the phone asks for squares of about 1 km: those around the rider and along the route. The next squares load at least 1 km ahead. If a square is missing, the app says so and does not call it empty.
- **On the phone:** one GPS step takes about 0.6 ms with 5,000 drains, and finding the drains on a 33 km route 46 ms (it was 242 ms). Measured on the laptop, a phone is slower.
- **Tried** in a phone-sized browser with 100,000 made-up drains and a simulated GPS. Not tried: many people at once, and a real phone.

## Fake reports

Nobody needs an account to report a drain, so one person could try to act as many.

- **One network counts as one voice.** Without a reviewer, a drain is only spoken to riders after phones on 3 different networks reported it. A family on one Wi-Fi counts once.
- **At most 40 reports and answers an hour from one network.** After that the app says "not sent" and keeps the report on the screen, so it can be sent later.
- **"It is the same drain" only counts within 50 m** of that drain.
- **"Covered now" never silences a warning.** Only a reviewer removes a drain.
- **No IP address is stored,** only a code made from it with a secret key on the server. The code is deleted when a reviewer decides, and the one for the hourly limit is dropped once it is over an hour old and somebody sends the next report.

**What this does not stop:** one person with 3 networks (home, mobile data, a VPN), a phone that lies about its place, and "Still open" on the drain map, which does not ask where the phone is. The other way round, a mobile operator can put many phones on one address, so real neighbours may count as one, or reach the limit together. A reviewer can always confirm or remove a drain. All of this was tested with made-up reports only.

## Limits

**Warnings for riders**

- **Not tested:** a real ride, the voice through a helmet, rain or traffic, and different phones.
- **Kannada and Hindi are not checked:** nobody who speaks them has confirmed the words yet, and the app says so. English is the default. They were tried with a recorded list of what would be spoken, not heard on a phone. A phone that lists a voice but stays silent without an error is not noticed, so tap the language and listen to the example first.
- **Only what is reported:** no warning does not mean there is no drain. The app says so.
- **The screen must stay on with DryDay open.** A web app gets no GPS when the phone is locked or another app is in front. The voice says that warnings have stopped, and says they are on again only after a new GPS position. Tried in headless Chromium with a second tab in front, not on a real phone, which may cut the sentence off.
- **Without a connection,** warnings come from the last drain list on the phone, and only if the app was opened there before. The app shows the age of that list but does not say it out loud. Not tested on a real phone.
- **GPS can be many metres off,** so a warning can come early or late. A drain on a road right beside yours can be spoken too.
- **Turning round right after a drain:** if you turn back less than about 40 m past it, it is not spoken again. Nearer than that, the app can't tell a turn from GPS noise while you stand still.
- **Round a corner without a route:** a drain just past a corner is only spoken once you have turned, so it can be much closer than 50 m. With a route it is spoken before the turn.
- **Standing still:** a phone that gives no speed can repeat a warning now and then.
- **On foot, turning back about 30 m past a danger:** in 600 made-up walks for each kind of phone and GPS noise, the way back was silent in 2 to 7%, and spoken less than 8 m before it in up to 7%. Not tested on a real walk.

**The flood photo check**

- **Not tested:** real floods, a real drain, a large sheet over the ground, and photos from a different day than the map. Phone photos were only tried in one yard, checked by eye.
- **Similar streets:** the gate can accept a street that looks like the mapped one. This is the most dangerous failure we know of.
- **Folded maps:** walls that look the same can fold a map. `mapping.reconstruct` warns when photos point another way than their own matches say. On sample data it warned on 14 of 15 folded maps and on none of 15 good ones, but these maps share photos, and most were used to choose the limits. It cannot see a map that slipped along a straight street. So a person must always compare the printed size of the area the photos cover with the real street, also when there is no warning.
- **Only what is mapped in 3D:** a drain that is new, or was missed on the dry day, is not shown. Every result shows the date of the map.
- **Flat road:** the road is treated as one flat plane. A drain edge 10 cm below the road can already be rejected.
- **Far drains:** markers get less exact with distance. In the sample photos, drains 25 to 29 m away were marked 0.70 to 0.91 m off.
- **Hidden drains:** a drain behind a wall or a car is still drawn, as if you could see through it.
- **Mask:** it misses part of calm, mirror-like water. In the sample photos this did not change which photos were located.
- **HEIC photos** are refused, and the app asks for a JPEG. Photos taken with the app's button on an iPhone should arrive as JPEG, according to Safari's source code (`WKFileUploadPanel.mm`). Not tested on a real iPhone.
- **iPhone photos probably have no focal length.** By the same source code, Safari makes a new JPEG, and that step should drop the photo's details. DryDay then estimates the focal length from a usual phone main camera. On our sample photos this changed neither how many were located nor how many were wrong ([`eval/rehearsal.md`](eval/rehearsal.md), rows "focal unknown"). Zoomed photos are mostly refused: in a synthetic test without a focal length, 0 of 15 at 0.5x, 4 of 15 at 2x and 0 of 15 at 3x were located, none with a marker over 0.5 m wrong. A real phone was not tested.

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

## Map a street for the photo check

These commands need a GPU. Without one, set `DRYDAY_DEVICE=cpu` in `.env` and write `uv run --env-file .env python ...` (slow).
Use JPEG or PNG photos that still have their EXIF data. Keep the photos outside git.

1. **Mark the scale and the road.** Also measure the distance between the two photo spots that are furthest apart, to check the map in step 2. Open http://localhost:8020 after starting this. Mark both ends of the tape distance and 6 or more road spots, each in 2 or more photos. Writes `marks.json`.
   ```bash
   uv run python -m tools.review_drains marks <map photos folder>
   ```
2. **Build the map.** Always compare the size it prints with the real street, also when it prints no warning. If they differ, or it warns that the map may be folded, do not use the map.
   ```bash
   uv run python -m mapping.reconstruct <map photos folder> maps/lane01/v1
   ```
3. **Outline and confirm each drain,** with 4 corners, in 2 or more photos taken within about 6 m of it. Writes `hazards.json`. The app ignores a map without it.
   ```bash
   uv run python -m tools.review_drains drains <map photos folder> maps/lane01/v1
   ```
4. **Restart the API.** It reads maps only when it starts.

### From one video, instead of many photos

1. **Film for 20 to 60 seconds** on a dry day. Walk slowly around the drain, turn slowly, and keep the drain and the walls behind it in the picture. Put something of a known length on the ground, the longer the better.
2. **Turn the video into pictures:** the sharpest of each half second.
   ```bash
   uv run python -m tools.video_frames <video> <map photos folder>
   ```
3. **Go on with step 1 of "Map a street".** In step 2 there, add `--neighbours 6`, so each picture is only matched with the ones up to 3 seconds before and after it:
   ```bash
   uv run python -m mapping.reconstruct <map photos folder> maps/lane01/v1 --neighbours 6
   ```
   A fast turn splits the video into two maps. The one with your marks is kept, so mark the scale and the road in the part that shows the drain.

**Tried on one real yard video** (27 seconds, 55 pictures, no flood, a board as stand-in drain):

| Matching | Result |
|---|---|
| Within 3 s, 2 pictures a second | 2 parts, split at a turn. All 55 pictures used, no fold warning, under 1 px error |
| Within 10 s, or all with all | 1 map with all 55 pictures, but with a fold warning. An earlier all-with-all map of this video was folded |
| Within 3 s, 1 picture a second | 2 parts, no warning. Within 5 s: fold warning |

**With `--neighbours`, "no fold warning" is weaker proof.** Pictures far apart in time are never matched, so they can't speak against the map. We checked the two parts above against all pairs afterwards. The house side held up (113 strong pairs more than 3 s apart, none against it). The garden side has one picture that disagrees, at 5.05 s, which the build did not report. So always compare the printed size with the real one. One video is also no proof for other streets.

## Measure the accuracy of the photo check

Test photos must not be in the map. Keep them all in one folder.

1. **Outline the real drains in the test photos.** Writes `eval/splits.json`.
   ```bash
   uv run python -m tools.review_drains truth <test photos folder> maps/lane01/v1
   ```
   If a sheet hides the corners, take two photos without moving the phone: one uncovered, one covered. Put both in the folder.
   - **Uncovered photo:** name the phone position, choose "In this photo", click the 4 corners, and leave it unfinished. It is not a test photo, so the page says it is NOT saved. That is right.
   - **Covered photo:** choose "Tarp or sheet over the drain", copy the corners from the uncovered photo, check them, and finish it.
   - Do all of these before step 2. The page forgets the unfinished photos once another command changes `eval/splits.json`.
2. **Close the marking page, then paint water on the tarp photos.** Painted photos are synthetic, and the report lists them as their own set. Look at each one before you use it. If you correct an outline later, correct it on the painted copy too.
   ```bash
   uv run python -m tools.paint_water <test photos folder>
   ```
3. **Split the photos, tune the gate on one half, and report on the other half.** Run `report` once, after everything is final. It compares a flat photo warp, DryDay without the mask, full DryDay, and full DryDay with the focal length unknown (as on iPhone photos taken in the app).
   ```bash
   uv run python -m eval.run_eval split
   uv run python -m eval.run_eval tune <test photos folder> maps/lane01/v1
   uv run python -m eval.run_eval report <test photos folder> maps/lane01/v1
   ```
   **Only a few photos, such as 5 covered pairs?** Half of them is too few to tune on, so test all of them with the start limits from `CONTRACT.md`. Decide this before you see any result, and use these commands instead. Skip `tune`, and copy nothing into `core/gate.py`:
   ```bash
   uv run python -m eval.run_eval split --no-tuning
   uv run python -m eval.run_eval report <test photos folder> maps/lane01/v1
   ```
   Don't run plain `split` first, because `--no-tuning` then refuses. Keep `eval/gate.json`: it stores this choice.

When you quote the result, give the number of real covered photos, from the `tarp` row in `eval/report.md`. The total also counts painted copies and photos of other streets.

If you did tune: `tune` writes its limits to `eval/gate.json`. The app does not read that file, so copy them into `core/gate.py` by hand.

## Demo on a phone

Install [cloudflared](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/) once (on Windows: `winget install Cloudflare.cloudflared`). No account is needed. Then one command builds the app, starts the API and opens an HTTPS tunnel:

```bash
uv run --env-file .env python -m tools.demo
```

It prints the link to open on the phone, and says if the answers are real, made-up (stub) or all refused.
The link is new each time. Anyone who has it can use the app until you press Ctrl+C. Photos pass through Cloudflare on their way to the laptop.
The first start downloads the models, so start it once before the demo.

**Put it on the home screen (optional).** The link works without this. Installed, DryDay has its own icon and opens full screen:

- **Android, Chrome:** menu, then "Add to Home screen" or "Install app".
- **iPhone, Safari:** Share, then "Add to Home Screen".

The icon only works with the link it was installed from. After you restart the demo, delete the icon and install again from the new link.

**Without a connection.** After one visit with a connection the app itself stays on the phone (about 0.6 MB), installed or not, and so does the last drain list. Tried in headless Chromium with a made-up drain:

| | before | now |
|---|---|---|
| Server gone, open the ride screen | does not open | opens, and the made-up drain is spoken |
| Network takes the request and never answers | not open after 30 s | opens after 4 s, and the made-up drain is spoken |

- **The app says how old the list is** whenever it is not the newest one.
- **Needs a connection:** the street map picture, routes, sending a report, the drain map and the photo check. Each says so or shows that nothing loaded.
- **Never kept:** answers to flood photos and saved results, so an old result can't look like a new one.
- **Updates** arrive the next time the app opens with a connection.

- **Demo laptop:** an RTX 5060 8 GB laptop with Windows 11. The app and API ran there in a desktop browser at phone size, with the made-up example and a synthetic photo. The demo command and its tunnel also work there, and Yashwin says the app works on their phone, with made-up answers only ([issue #17](https://github.com/kart747/dryday/issues/17)). Not tested on a phone yet: real answers from a map.
- **Seconds per photo:** about 0.8 s with the 28-photo sample map, without a phone or the tunnel (see [Measured so far](#measured-so-far)). On our own street: not measured yet.
- **Small screens and accessibility:** every screen was checked in headless Chrome only, at 320 and 375 px wide with normal and doubled text: text contrast, button size, cut-off words, and where the focus lands. A real screen reader is not tested.
- **Home screen app:** headless Chrome found no problem that would stop an install, at the root of a site and in a subfolder. Installing it on a real phone is not tested.
- **Tunnel speed, without any locating:** on Linux, a synthetic 4 MB photo took 3 to 6 s to go through the tunnel and back. On the Windows demo laptop, a synthetic 2.5 MB photo took 2.5 s. Both were sent from a computer, not a phone.

## Page for judges

A copy of the app that needs no DryDay server, only a static host, so it works while our laptops are off.

| works in the copy | needs our server, and the screen says so |
|---|---|
| **Report a made-up drain, confirm it as the reviewer, then hear it on the simulated ride.** The drain map. Saved answers of the photo check, where the water can be taken away under the marker | Checking a new flood photo |

What a judge adds stays in that browser tab. A ride with real GPS in the copy never uses the made-up drains.

The maps and the route search still come from the public OpenStreetMap services.

1. **Build it.** `uv run python -m tools.demo --build` writes it to `web/dist`.
2. **Saved results:** the copy already has answers for a drawn street. To show others, see the next section, and work in a copy of `web/dist`, because every build empties it.
3. **Try it from a plain folder.** `uv run python -m http.server 8032 --bind 127.0.0.1 -d <the copy>`, then open <http://localhost:8032>. Opening `index.html` as a file does not work.
4. **Upload the contents of the copy.** On Cloudflare: *Workers & Pages*, create a Pages project, upload the folder. With the command line: `npx wrangler pages deploy <the copy> --project-name dryday`, after `npx wrangler login`. Any other static host works too, also in a subfolder. (Not tried by us yet.)
5. **Check it on a phone,** with mobile data and signed out: play `#demo` and the simulated ride with sound, then open `#saved`.

## Fill the saved results page

**What is there now: a street drawn by a computer** ([tools/drawn_street.py](tools/drawn_street.py)), so no photo of anyone's home and no licence question. The street, the water and the drain are made up, and the page says so under each picture. The answers are real ones from the app. To make them again:

```bash
uv run python -m tools.drawn_street data/drawn
uv run python -m mapping.reconstruct data/drawn/map maps/drawn-street/v1 --neighbours 9
uv run python -m mapping.anchor data/drawn/map/drains.json maps/drawn-street/v1
```

Then start the API and use `tools.save_results` as below, with `--dry <flooded> <dry>` for the same view without water.

**With our own photos:**

The page at `#saved` works without a server. It shows the photos and answers in `web/public/saved/`.
With the API running with a real map (not the stub):

```bash
uv run python -m tools.save_results lane01 --photo tarp.jpg "Tarp over the drain" --photo other.jpg "A street that is not mapped"
```

Each run replaces the whole page. Saved photos are small and hold no EXIF or GPS, but they are public:
look at each one for faces and number plates before you commit it.

For photos made by someone else, add `--credit "Who made it, and what we changed"` and `--credit-link NAME URL` for the source and the licence. The page shows them under every photo.

### Sample flood photos in the photo check

Most people who try the app have no flooded street in front of them. If `DRYDAY_SAMPLES_DIR` points to a folder with photos and a `samples.json`, the photo check shows "Try a sample flood photo". The photo goes through the same check as any other, and the app calls it a simulation before and after. `map_id` must be a map that this server has loaded:

```json
[{"photo": "one.jpg", "map_id": "sample-electro", "title": "Painted water, two made-up drains.",
  "credit": {"text": "Photo: who made it, and what was changed.", "links": [{"text": "Source", "url": "https://example.org"}]}}]
```

Keep the photos out of git, for the reason below.

### Backup: the page with sample results

There is also a filled page made from public sample photos. **It is a simulation:** the water is painted by a script and the drains are made up. The page says so above every photo. The answers are real ones from the app ([eval/backup_demo.md](eval/backup_demo.md)).

The photos are not in git, because a person must first decide whether their licence (CC BY-NC-SA 4.0, non-commercial) fits a contest. Until then, don't put this page online. To see it, fill a copy of the build. Don't unzip into `web/dist`: a running phone demo shares that folder through its public link, and every build empties it.

```bash
uv run python -m tools.demo --build
gh release download sample-demo-v1 -p sample-saved-results.zip -D data/saved_page
cp -r web/dist data/saved_page/site
unzip -o data/saved_page/sample-saved-results.zip -d data/saved_page/site/saved
uv run python -m http.server 8032 --bind 127.0.0.1 -d data/saved_page/site    # http://localhost:8032/#saved
```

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
| `mapping/` | photo check, dry day: photos to map bundle |
| `locate/` | photo check, flood day: one photo to a camera position and markers |
| `api/` | FastAPI service, with the reported drains in `drains.py` |
| `web/` | React app. `src/ride/` has the warnings for riders, `src/people/` the reports, the drain map and the review |
| `tools/` | drain review, painted-water test photos, saved results page, phone demo |
| `eval/` | accuracy numbers |
| `maps/` | map bundles, not in git |

## Credits and licences

**Models.** We trained none of them. They are downloaded when first used and are not in this repo.

| model | used for | licence |
|---|---|---|
| [ALIKED](https://github.com/Shiaoming/ALIKED) (`aliked-n16`) | finding features | BSD-3-Clause |
| [LightGlue](https://github.com/cvg/LightGlue) (Lindenberger, Sarlin and Pollefeys, ICCV 2023) | matching features | Apache-2.0, code and weights |
| [UperNet with ConvNeXt-Tiny](https://huggingface.co/openmmlab/upernet-convnext-tiny), trained on ADE20K | masking water, road, people, vehicles and sky | MIT |

**Python libraries**

| licence | libraries |
|---|---|
| BSD | [COLMAP and pycolmap](https://github.com/colmap/colmap) (3D maps and camera position), PyTorch (its package also includes parts under other open licences), torchvision, NumPy, h5py, httpx, uvicorn |
| MIT | FastAPI, Pydantic, pytest |
| MIT-CMU | Pillow |
| Apache-2.0 | Transformers, python-multipart |

**Web libraries,** all MIT: React, React DOM, Vite, its React plugin, Vitest, happy-dom, Testing Library.

These are the libraries we use directly. The full lists, with versions, are in `uv.lock` and `web/package-lock.json`.

**Web app:** maps with [Leaflet](https://leafletjs.com) (BSD-2-Clause), lettering in [Geist](https://github.com/vercel/geist-font) (OFL 1.1). Map pictures, place search and routes come from [OpenStreetMap](https://www.openstreetmap.org/copyright) data (ODbL), through the public OSM tile, Nominatim and OSRM servers. Those allow light use only, so a real launch needs its own.

**Sample photos:** [ETH3D](https://www.eth3d.net), CC BY-NC-SA 4.0. Used for the numbers above and for the backup demo. The photos are not in git. Six changed ones (smaller, some with painted water) and a map made from others are in this repo's release `sample-demo-v1`, under the same licence as the originals.

## When the code was written

The first commit in this repo is from 24 December 2026, and the git history shows everything after it.

## Working on it

See [AGENTS.md](AGENTS.md). Run `bin/relay.sh <your-name>` to start your agent.

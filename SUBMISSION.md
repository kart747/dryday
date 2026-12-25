# Submission draft (tasks 33 and 23)

A draft for people to finish, not the final text. Anything marked **to add** or **not measured yet** needs a person.

## What ForgeHacks asks for

Source: the Overview, Rules and Updates tabs, read in kart's browser on 25 Dec. The summary is on [issue #20](https://github.com/kart747/dryday/issues/20).

| required | where it is | state |
|---|---|---|
| Title and short description | Name and tagline below | draft |
| One track | Track below | proposed, a person confirms |
| Problem and target users | "The problem", "Who it is for" | draft |
| Technical approach and how we used AI | "How it works", "How we used AI" | draft |
| Real-world impact | "Impact" | draft |
| What we added to older work | "What we built on" | draft, a person confirms |
| Demo video, 3 minutes or less, public, on YouTube, Vimeo or similar | Shot list below | to add |
| GitHub repo with a clear README | [README](README.md) | the repo is private: make it public, or share it with the organisers (address on the Overview page) |
| All team members listed | Devpost | to add |
| Recommended: screenshots, architecture diagram, link for testing | [diagram](docs/architecture.png) | screenshots and link to add |

- **Without a video or code, the entry is not judged.** One entry per team.
- **Deadline:** Sunday 27 Dec, 10:30 PM IST. We aim for 8 PM.
- **Who:** current students, 13 or older, teams of 1 to 4. Under 18 needs a parent's or guardian's permission.
- **When:** the project must be mainly built from 20 Dec on.
- **Not asked for on these pages:** a licence for the repo, or disclosure of AI coding tools. We disclose the tools anyway.

**Judging, five parts of equal weight:**

| part | what we show |
|---|---|
| Real-world impact and fit with the track | "The problem", "Impact" |
| Technical implementation and AI use | "How it works", "How we used AI" |
| Innovation | "Similar work", the refusal |
| Execution and completeness, a working demo | the video, the page for judges, "What we tested" |
| Presentation: video, README, description | all three |

## Devpost text

**Name:** DryDay

**Tagline:** Maps a street on a dry day, then marks its hidden drains on a photo taken in a flood.

**Track:** AI for Social Good. DryDay is a warning tool for people on foot in a flood. (Proposed, a person confirms.)

### The problem

When a street floods, brown water hides open drains. Someone at the edge of the water can't see where the road ends and the drain begins. The street looked different on a dry day: the drain was in plain sight.

### Who it is for

- **Someone on foot,** stopped at the edge of a flooded street that has open drains. They need one clear warning, with nothing to install and no account.
- **The person who maps the street** on a dry day, such as a resident, a volunteer or someone from the local council.

We chose these users ourselves. We have not interviewed or tested with any of them yet.

### What it does

On a dry day, a person photographs the street and outlines its open drains. During a flood, someone standing on dry ground takes one photo. DryDay works out where the photo was taken, then draws the hidden drain on it in red with a danger zone around it.

It only ever says "don't step here". It never says a path is safe. When it can't tell where the photo was taken, it refuses and says "Can't locate this street. Don't walk through the water."

### How it works

![DryDay architecture](docs/architecture.png)

1. **Map the dry street.** 60 to 100 photos become a 3D map (ALIKED, LightGlue and COLMAP). One tape-measured distance sets the scale.
2. **Confirm the drains.** A person outlines each drain by hand in at least 2 photos. If the photos disagree by more than 0.15 m, the drain is rejected.
3. **Ignore the water.** Water mirrors buildings. A segmentation model (UperNet) masks water, road, people, vehicles and sky before anything is matched.
4. **Find the camera.** The rest of the photo is matched against the map, which gives the camera's position in 3D.
5. **Check, or refuse.** Five checks in plain code, with no model in them, must all pass: enough agreeing matches, a high enough share of them, spread over the photo, low uncertainty, and a believable camera height.
6. **Draw the danger zone.** It covers the drain at road level and seen through 0.5 m of water, plus the measured uncertainty.

The phone app is React, the server is FastAPI. Flood photos are processed in memory and never stored. Photos sent with a drain report are kept for the reviewer, smaller and without their EXIF data.

### How we used AI

**In DryDay,** three pretrained models do the seeing. We trained none of them.

| model | job |
|---|---|
| ALIKED | finds points in a photo that can be recognised again |
| LightGlue | matches those points between photos |
| UperNet with ConvNeXt-Tiny | finds water, road, people, vehicles and sky, so they are ignored |

**Where we chose not to use AI:** a person outlines and confirms every drain, and the safety gate is plain code. An AI model never decides that a marker is good enough to show.

On our sample photos the mask did not change which photos were located, dry or with painted water. We keep it because real water mirrors buildings, but we have not shown yet that it helps.

**While building:** AI coding agents wrote code, tests and documents in this repo. Their rules are in [AGENTS.md](https://github.com/kart747/dryday/blob/main/AGENTS.md).

### Impact

- **What changes for a person:** a warning at the spot where the drain is, before they step into the water. If DryDay can't tell, it says so and tells them to stay out.
- **What a street needs:** 60 to 100 photos, one tape measurement, and a person who confirms the drains. No sensors in the street. It is meant for a normal phone. So far the app was tried on one phone with made-up answers, not with a real map.
- **What is not proven:** that it works in a real flood, or that people act on the warning. We have no users yet.

### What we built on

DryDay uses existing open models and libraries, listed under "Built with". Our own work is the mapping and drain-marking steps, the safety gate, the danger zone and the app. The first commit is from 24 Dec 2026.

### What we tested

**First try in a real yard, 25 Dec 2026, checked by eye.** One phone video of about 27 seconds, a flat board on the ground as a **stand-in drain**, and a newspaper over it. No flood and no real drain. 5 new covered photos: 4 located, 1 refused, no marker in the wrong place. All were taken in the same hour as the map, and the error was not measured. These 5 are not part of the results below.

**On the final map of that yard: not measured yet.** To add from `eval/report.md` once task 15 is done:

| on photos the gate was not tuned on | result |
|---|---|
| Share of photos located | not measured yet |
| Median and worst marker error | not measured yet |
| Confident wrong markers | not measured yet |
| Seconds per photo | not measured yet |

**On public sample photos** from [ETH3D](https://www.eth3d.net): dry photos of 5 places, taken with a good camera. The drains and the water in them are synthetic. This is not our street and not a flood.

- 2 places with a correct map: 22 of 23 new photos located, none wrong, worst marker 0.10 m off. With painted water: 19 of 19 located, none wrong.
- A third place with a correct map: 41 of 57 located, 6 of them wrong. 2 were in another wing of the building (see below). 3 were taken 19 to 23 m from the nearest map photo, and their markers were 0.70 to 0.91 m off. 1 marked a drain that has no corner inside the photo. This was with the gate's old limit.
- Clearly different places: 0 of 279 photos accepted.
- **A similar building fooled it:** 12 of 152 photos were accepted, all wrong. We raised one limit of the gate, which leaves 2 of 152. The old limit also placed 2 photos of another wing of the same building 26 m and 29 m off. Today's limit refuses both. We counted this from the saved answers of the same photos, so it does not prove how it does elsewhere.
- **Repeated windows folded the map:** 2 of 5 maps came out wrong. The build now warns when photos look turned the wrong way. On 30 photo sets from the same 5 places it warned on 14 of 15 folded maps and on none of the 15 good ones. The sets share photos, and most were used to choose the warning's limits, so this is not an accuracy number. It can't see a map that slipped along a straight street, so a person must still compare the map's size with the real street.

### Limits

- Not tested in a real flood.
- Not tested yet: a real drain, a large sheet over the ground, and photos from another day than the map. Phone photos were only tried in one yard, with a stand-in drain. (Update after tasks 14 and 15.)
- A street that looks like the mapped one can still pass the gate. This is the most dangerous failure we know of.
- It only knows drains that a person mapped. Every result shows the date of the map.
- It treats the road as one flat plane, and markers get less exact with distance.

### Similar work

- [SnapFlood](https://play.google.com/store/apps/details?id=com.snapflood) (IIT Hyderabad) and [RiskMap](https://solve.mit.edu/solutions/5247) (MIT) collect flood reports from residents. They show where it floods. We focus on what is hidden under the water in one street.
- [Google's Geospatial API](https://developers.google.com/ar/develop/geospatial) also finds a camera's position from street imagery, to about 5 m in typical conditions. That is too coarse for one drain.
- [A 2025 study](https://arxiv.org/html/2512.11811v2) measured how flooding hurts place recognition: one method (SALAD) found the right place first for 88.7% of San Francisco photos, and for 64.1% of the same set with synthetic flooding. It blames water patterns, reflections and hidden objects. That is why we mask the water and refuse when unsure.

### Built with

Python, FastAPI, PyTorch, ALIKED, LightGlue, COLMAP (pycolmap), UperNet with ConvNeXt-Tiny, Transformers, React, Vite.

We trained no models. Licences and credits are in the [README](https://github.com/kart747/dryday#credits-and-licences).

### Links

| link | status |
|---|---|
| Video | to add |
| Page for judges (ends in `#saved`) | to add, needs a static host. A page with sample results is ready ([README](README.md#backup-the-page-with-sample-results)), but the photo licence must be decided first |
| Code | https://github.com/kart747/dryday, **private on 25 Dec** |

## Video shot list

The limit is 3:00. Target 2:30. Shots 2 to 5 need the final map (task 14) and a real phone.

| # | time | shot | say or show |
|---|---|---|---|
| 1 | 0:00 to 0:15 | The yard with the board in view | "In a flood you can't see an open drain. This board stands in for one." |
| 2 | 0:15 to 0:35 | Walking slowly round the board with the phone, then the outline on the marking page | "One person films the place once on a dry day, and confirms every drain by hand." |
| 3 | 0:35 to 1:25 | **Reveal, one take, no cuts** | See below |
| 4 | 1:25 to 1:45 | **Refusal** | "This is another place. DryDay refuses, because a wrong marker is worse than none." |
| 5 | 1:45 to 2:10 | The results table | Only numbers from `eval/report.md`: not measured yet |
| 6 | 2:10 to 2:30 | Limits and the app's start screen | "Not tested in a real flood. It never says a path is safe." |

**On screen in every shot of the yard:** "Stand-in drain: a board. The sheet stands in for flood water."

**The reveal, in this order without stopping the camera.** It needs two phones, or one person filming and one using the app:

1. Show the sheet lying flat over the board and the ground around it.
2. Step back 3 to 4 steps. Take the photo with the app, with the house in the frame. Don't point the phone straight down.
3. Keep filming while it says "Finding your position". Don't cut the wait. On kart's laptop the API took about 2 seconds per photo, without the time to send it from the phone.
4. Show the marker on the phone, with the sheet behind it.
5. Pull the sheet away without moving the board. The board should be where the marker is.

If the marker is wrong, keep that take and count it. Don't film until it looks right and hide the misses. The sheet lies flat, so it does not show how deep water shifts the view.

**Private things:** the yard is someone's home. Before filming, move the car or cover its number plate, keep people out of the frame or ask them, and ask the family if the house may be shown in a public video.

**Before filming the refusal:** the app shows the same message when the server is down or has no models. Make sure the safety gate is what refuses:

- [ ] `DRYDAY_STUB` is `0`, and the demo command prints "Ready", not "STUB"
- [ ] `/healthz` shows `models_loaded: true` and at least one map
- [ ] The mapped place was located just before, in the same session
- [ ] In the app, pick the mapped place, then photograph a different one
- [ ] The answer's `reason` is one of the gate codes in [CONTRACT.md](CONTRACT.md), not `not_ready` or `unknown_map`. The app does not show it. Send the same photo to the API: `curl -F photo=@other.jpg -F map_id=lane01 http://localhost:8000/v1/localize`

If you use a stub answer or an ETH3D photo anywhere, say so on screen. ETH3D photos are CC BY-NC-SA 4.0: credit them, and check that the licence fits first.

## Backup video: a simulation on public sample photos

Only if there are no lane photos in time. It is a screen recording, so nobody has to go outside. The limit is 3:00. Target 2:15.

**On screen the whole time, in every shot with a sample photo:**

> Simulation: public sample photos, painted water, made-up drains. Photos: ETH3D (eth3d.net), CC BY-NC-SA 4.0, changed by us.

**Set up:** follow "Files" in [eval/backup_demo.md](eval/backup_demo.md) for the sample map, with `DRYDAY_STUB=0`. When `/healthz` shows `models_loaded: true`, start the app with `npm --prefix web run dev`, open http://localhost:5173 in a phone-sized browser window and pick the street `sample-electro`. No tunnel is needed.

| # | time | shot | say or show |
|---|---|---|---|
| 1 | 0:00 to 0:20 | The start screen of the app | "In a flood you can't see an open drain. DryDay maps the street on a dry day and marks it later. **What you see here is a simulation.** We have not tested it on a real street or in a real flood." |
| 2 | 0:20 to 0:40 | The architecture diagram | "Photos from a dry day become a 3D map. A person outlines each drain by hand. Here we made up two drains." |
| 3 | 0:40 to 1:15 | In the app, choose `dry/DSC_9299.JPG`, then `painted/DSC_9299.JPG`. **Don't cut the wait** | "The same photo, dry and then with painted water. This photo is not in the map. Both times it finds the same two drains, about 3.5 and 6.5 metres away." |
| 4 | 1:15 to 1:35 | `other_place/DSC_0279.JPG` with the same street chosen | "This is another place. DryDay refuses, because a wrong marker is worse than none." |
| 5 | 1:35 to 2:00 | The sample numbers, as text | "On sample photos of this place with painted water, it located 12 of 12, and it refused 7 of 7 from another place. But a similar building can still fool it: 2 of 152 photos got through." |
| 6 | 2:00 to 2:15 | The limits | "Not tested in a real flood. It never says a path is safe." |

- **Say what the red area is:** the drain at road level and seen through 0.5 m of water. That is why it reaches up the door.
- **Numbers:** shot 5 uses [eval/backup_demo.md](eval/backup_demo.md) and [eval/rehearsal.md](eval/rehearsal.md). The 2 of 152 comes from applying today's limit to saved answers. Never call any of them lane results.
- **Before filming:** the refusal must come from the safety gate. This must print `too_few_inliers`: `curl -F photo=@data/sample_demo/other_place/DSC_0279.JPG -F map_id=sample-electro http://localhost:8000/v1/localize`
- **Tried on 25 Dec** on an RTX 3050 4 GB laptop: all 6 photos went through the web app in headless Chrome and gave the answers in the table of `eval/backup_demo.md`, in 1.4 to 1.6 s each. No phone, no tunnel.

## What people still have to do

- [ ] **Before the repo, the page for judges or a video with sample photos goes public:** decide whether a contest with prizes counts as non-commercial under CC BY-NC-SA 4.0, and open eth3d.net once to check the licence. If the answer is no, delete the release `sample-demo-v1` first, because it becomes public together with the repo, and don't use the backup video.
- [ ] Check that all three of us are registered and on one Devpost team, and that each of us may take part (student, age)
- [ ] Confirm the track: AI for Social Good
- [ ] Lane photos, test photos and drain outlines (issue #10, tasks 14 and 15)
- [ ] Put the lane results in the table above
- [ ] Film and upload the video
- [ ] Make the repo public or share the judge page, then open every link signed out
- [ ] Upload `docs/architecture.png` and screenshots to Devpost. Image and file links from this draft do not work there.
- [ ] Confirm that nobody wrote code for this before 20 Dec. The first commit is from 24 Dec.
- [ ] Check "How we used AI", and add which coding tools you used
- [ ] Optional: one figure about people hurt by hidden drains, with its source. None was checked for this draft.
- [ ] Optional: choose a licence. The rules don't ask for one, and the repo has no LICENSE file.
- [ ] Team names

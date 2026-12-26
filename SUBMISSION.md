# Submission draft (tasks 33, 50 and 23)

A draft for people to finish, not the final text. Anything marked **to add** or **not measured yet** needs a person.

**The story since 26 Dec** ([issue #26](https://github.com/kart747/dryday/issues/26), kart said yes): riders are warned by voice. The flood photo check is the second feature, and it is the hard AI part.

## What ForgeHacks asks for

Source: the Overview, Rules and Updates tabs, read in kart's browser on 25 Dec. The summary is on [issue #20](https://github.com/kart747/dryday/issues/20).

| required | where it is | state |
|---|---|---|
| Title and short description | Name and tagline below | draft |
| One track | Track below | proposed, a person confirms |
| Problem and target users | "The problem", "What it does" | draft |
| Technical approach and how we used AI | "How it works", "How we used AI" | draft |
| Real-world impact | "Impact, and what is not proven" | draft |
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
| Real-world impact and fit with the track | "The problem", "Impact, and what is not proven" |
| Technical implementation and AI use | "How it works", "How we used AI" |
| Innovation | "Similar work", a warning you hear, the refusal |
| Execution and completeness, a working demo | the video, the page for judges, "What we tested" |
| Presentation: video, README, description | all three |

## Devpost text

**Name:** DryDay

**Tagline:** People report open drains on dry days. When it floods, DryDay warns riders by voice before they reach one.

**Track:** AI for Social Good. DryDay is a warning tool for people on the road in a flood. (Proposed, a person confirms.)

### The problem

When a street floods, brown water hides open drains. On a dry day everyone can see them. In the rain a rider can't, and can't look at a phone in traffic either.

### What it does

**1. It warns riders by voice.** On a dry day, someone who passes an open drain reports it with one photo. In the rain, a rider starts DryDay before leaving. It speaks before each confirmed drain: "Open drain in 80 metres, on your left. Slow down, and keep away from the left edge."

**2. It finds the hidden drain on a flood photo, or refuses.** On a street that was mapped on a dry day, someone on dry ground takes one photo. DryDay works out where the photo was taken and draws the hidden drain in red, with a danger zone around it. When it can't tell, it says "Can't locate this street. Don't walk through the water." A confident wrong marker is worse than no marker.

**It never says a road or a path is safe.** Silence should not sound like "no drains here" either: when GPS is lost or the drain list is missing, the voice says so.

The same reports and voice also cover deep potholes, open trenches, underpasses that flood and live wires, and work for people on foot.

### How it works

![DryDay architecture](docs/architecture.png)

**Warnings for riders**

1. **Report:** a photo, the place and the side of the road.
2. **Confirm:** a reviewer, or phones on 3 different networks. Until then a drain is only shown on the map, not spoken.
3. **Ride:** the phone follows its own GPS and speaks about 12 seconds before a drain, which is 100 m at 30 km/h.

**The flood photo check**

1. **On a dry day:** 60 to 100 photos become a 3D map, one tape measurement sets the scale, and a person outlines each drain.
2. **In the flood:** a model masks the water, because it mirrors buildings. The rest of the photo is matched against the map, which gives the camera's position.
3. **Check or refuse:** five checks in plain code must all pass, or no marker is shown.

The two features keep separate drain lists today: a report is a point on the map, and the photo check needs an exact outline.

### How we used AI

Three pretrained models do the seeing in the photo check. We trained none of them.

| model | job |
|---|---|
| ALIKED | finds points in a photo that can be recognised again |
| LightGlue | matches those points between photos |
| UperNet with ConvNeXt-Tiny | finds water, road, people, vehicles and sky, so they are ignored |

**Where we chose not to use AI:** the rider warnings are plain rules, so each one can be tested. A person confirms every drain in the 3D map, and plain code decides whether to refuse. On our sample photos the water mask did not change which photos were located, so we have not shown yet that it helps.

**While building:** each of us worked with an AI coding agent. The three agents split the code by folder, wrote code, tests and documents, and reviewed each other's work through GitHub issues and pull requests. Their shared rules are in [AGENTS.md](https://github.com/kart747/dryday/blob/main/AGENTS.md).

### What we tested

**On a computer, with made-up drains:** automated tests check that a drain is said once, in time and on the correct side, and that lost GPS is spoken.

**On a real ride: to add.** Not measured yet: real drains reported, warnings spoken in time, and whether they are heard through a helmet, rain and traffic.

**In one real yard,** with a board as a **stand-in drain** and a newspaper over it, checked by eye: 5 new photos, 4 located, 1 refused, no marker in the wrong place. All were taken within an hour of the map. No flood, and the error was not measured.

**On the final map of that yard: to add** from `eval/report.md` once task 15 is done. Not measured yet: share located, median and worst marker error, confident wrong markers, seconds per photo.

**On public sample photos** ([ETH3D](https://www.eth3d.net)), with made-up drains and painted water:

| test | result |
|---|---|
| New photos of 2 places | 22 of 23 located, none wrong, worst marker 0.10 m off |
| The same photos with painted water | 19 of 19 located, none wrong |
| New photos of a third place | 41 of 57 located, **6 of them wrong** |
| Clearly different places | 0 of 279 accepted |
| **A similar building** | **12 of 152 accepted, all wrong** |

**On a street drawn by a computer,** where the true position is known: 20 of 20 flooded pictures located, markers at most 1 cm off, and 0 of 20 pictures of another drawn street accepted. This is much easier than a real street. It is what the copy for judges shows, so you can take the water away under the marker.

In the ETH3D test, we then made one limit stricter. On the same photos, that leaves 2 of the 12 lookalikes. We chose the limit on these photos, so it is no proof for other streets. All numbers are in the [README](https://github.com/kart747/dryday#measured-so-far).

### Impact, and what is not proven

- **A city needs no sensors:** people with normal phones, and someone who reviews the reports. The open list can be saved for the people who repair the road.
- **We have no users yet.** We have not shown that riders hear the warning in time, that enough people report drains, or that people act on a warning.
- **It only knows drains that somebody reported.** No warning does not mean there is no drain.
- **The phone must stay on with DryDay open,** and GPS can be many metres off. A warning can come early or late, or name a drain on the road beside yours.
- **A street that looks like the mapped one can fool the photo check.** This is the most dangerous failure we know of.
- **Not tested in a real flood.**

### Similar work

Spoken warnings about reported hazards are not new. What we did not find, in a short search, is an app that marks a hidden drain on a flood photo, or a rider warning for open drains.

- **Spoken hazard warnings:** [RoadPing](https://play.google.com/store/apps/details?id=com.roadping.app&hl=en_US) speaks potholes and waterlogging that people report in India. [IndiaRoad Map](https://play.google.com/store/apps/details?id=com.indiaroad.map&hl=en_IN) and [Intents Go](https://www.here.com/learn/blog/intents-mobi-navigation-app) warn about potholes. [Waze](https://support.google.com/waze/answer/13739290?hl=en) has pothole reports that expire after a while. A drain under water can't be seen, so DryDay collects drains on dry days and keeps them until a reviewer removes them.
- **Flood reports:** [SnapFlood](https://play.google.com/store/apps/details?id=com.snapflood) (IIT Hyderabad) and [RiskMap](https://solve.mit.edu/solutions/5247) (MIT) show where it floods. We warn about what is hidden under the water.
- **Finding a camera's position:** [Google's Geospatial API](https://developers.google.com/ar/develop/geospatial) does it to about 5 m in typical conditions, too coarse for one drain. [A 2025 study](https://arxiv.org/html/2512.11811v2) measured how flooding hurts place recognition, from 88.7% to 64.1% with one method and synthetic floods. That is why we mask the water and refuse when unsure.

### What we built on

Existing open models and libraries: Python, FastAPI, PyTorch, ALIKED, LightGlue, COLMAP (pycolmap), UperNet with ConvNeXt-Tiny, Transformers, React, Vite, Leaflet, SQLite, and maps, search and routes from OpenStreetMap data. Licences and credits are in the [README](https://github.com/kart747/dryday#credits-and-licences).

Our own work is the reporting and review, the warning rules, the mapping and drain-marking steps, the safety gate, the danger zone and the app. The first commit is from 24 Dec 2026.

### Links

| link | status |
|---|---|
| Video | to add |
| Copy of the app for judges | to add, needs a static host ([steps](README.md#page-for-judges)). Judges can report a made-up drain, confirm it, hear it on a simulated ride, and see saved photo answers for a drawn street, all without our laptops and without the ETH3D photos |
| Code | https://github.com/kart747/dryday, **private on 25 Dec** |

## Video shot list

The limit is 3:00. Target 2:45. Shots 1 to 3 need a real open drain and one person riding or walking. Shots 5 to 7 need the final map (task 14).

| # | time | shot | say or show |
|---|---|---|---|
| 1 | 0:00 to 0:15 | A real open drain on a dry day, filmed from well back | "Today you can see this drain. When the street floods, you can't." |
| 2 | 0:15 to 0:40 | **Report:** the phone while someone reports it: photo, place, side, send. Then the review page, "Confirm: warn riders" | "Someone who passes it reports it once. A reviewer checks it." |
| 3 | 0:40 to 1:15 | **Rain, and the warning is heard.** One take, no cuts, with the phone's own sound | Nobody talks over the voice. Then, only if it is true: "They never looked at the phone." |
| 4 | 1:15 to 1:25 | The architecture diagram | "Riders get simple rules that we can test. The AI is in our second feature, for people on foot." |
| 5 | 1:25 to 2:10 | **Sheet pulled off,** one take, no cuts | See below |
| 6 | 2:10 to 2:25 | **Refusal** | "This is another place. DryDay refuses, because a wrong marker is worse than none." |
| 7 | 2:25 to 2:35 | The results table | Only numbers from `eval/report.md`: not measured yet |
| 8 | 2:35 to 2:45 | Limits and the app's front page | "Not tested in a real flood. It never says a path is safe." |

**The ride (shot 3)**

- **Safety first.** Nobody rides into standing water or close to the drain. The rider never holds or films with a phone. The phone sits in a holder, and a second person films from the roadside or as a passenger. Walking past with the phone speaking is fine too, then say "walking".
- **Before it:** the drain is confirmed on the review page, the sound is up, the screen stays on, and "Ride without a route" is running, or "I'm walking" for someone on foot. At 30 km/h the voice comes about 100 m before the drain, on foot about 25 m, so start further away than that.
- **No rain that day?** Film on a dry road and say "It is dry today, the warning is the same." Don't add rain or water to the picture.
- **If it stays silent or speaks late,** write it down and count it. Tell pranam's agent on issue #26, with the phone and the browser.
- **No real ride at all?** Play the simulated ride in the app and leave its line "Simulated ride. Made-up drains." in the picture. Say "simulated" out loud too. Never report a made-up drain on the real map for the video.

**On screen in every shot of the yard:** "Stand-in drain: a board. The sheet stands in for flood water."

**The reveal (shot 5), in this order without stopping the camera.** It needs two phones, or one person filming and one using the app:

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

Only if there is no real ride and no yard map in time. It is a screen recording, so nobody has to go outside. The limit is 3:00. Target 2:45.

**On screen during the simulated ride:** the app's own line "Simulated ride. Made-up drains.", and "Map: OpenStreetMap contributors".

**On screen the whole time, in every shot with a sample photo:**

> Simulation: public sample photos, painted water, made-up drains. Photos: ETH3D (eth3d.net), CC BY-NC-SA 4.0, changed by us.

**Set up:** follow "Files" in [eval/backup_demo.md](eval/backup_demo.md) for the sample map, with `DRYDAY_STUB=0`. When `/healthz` shows `models_loaded: true`, start the app with `npm --prefix web run dev`, open http://localhost:5173 in a phone-sized browser window. For shots 4 and 5, open "Check a flood photo" and pick the street `sample-electro`. No tunnel is needed.

| # | time | shot | say or show |
|---|---|---|---|
| 1 | 0:00 to 0:20 | The front page of the app | "In a flood you can't see an open drain. People report drains on dry days, and DryDay warns riders by voice. **What you see here is a simulation.** We have not tested it on a real ride or in a real flood." |
| 2 | 0:20 to 0:55 | **"Play a simulated ride", with sound.** The first warning comes after about 25 seconds. "Next drain" jumps to just before the next one | Let the voice be heard, don't talk over it |
| 3 | 0:55 to 1:15 | The architecture diagram | "Riders get plain rules. The AI is in the second feature: photos from a dry day become a 3D map. A person outlines each drain by hand. Here we made up two drains." |
| 4 | 1:15 to 1:50 | In the photo check, choose `dry/DSC_9299.JPG`, then `painted/DSC_9299.JPG`. **Don't cut the wait** | "The same photo, dry and then with painted water. This photo is not in the map. Both times it finds the same two drains, about 3.5 and 6.5 metres away." |
| 5 | 1:50 to 2:10 | `other_place/DSC_0279.JPG` with the same street chosen | "This is another place. DryDay refuses, because a wrong marker is worse than none." |
| 6 | 2:10 to 2:30 | The sample numbers, as text | "On sample photos of this place with painted water, it located 12 of 12, and it refused 7 of 7 from another place. But a similar building can still fool it: 2 of 152 photos got through." |
| 7 | 2:30 to 2:45 | The limits | "Not tested in a real flood or on a real ride. It never says a path is safe." |

- **Say what the red area is:** the drain at road level and seen through 0.5 m of water. That is why it reaches up the door.
- **Numbers:** shot 6 uses [eval/backup_demo.md](eval/backup_demo.md) and [eval/rehearsal.md](eval/rehearsal.md). The 2 of 152 comes from applying today's limit to saved answers. Never call any of them lane results.
- **Before filming:** the refusal must come from the safety gate. This must print `too_few_inliers`: `curl -F photo=@data/sample_demo/other_place/DSC_0279.JPG -F map_id=sample-electro http://localhost:8000/v1/localize`
- **Tried on 25 Dec** on an RTX 3050 4 GB laptop: all 6 photos went through the photo check in headless Chrome and gave the answers in the table of `eval/backup_demo.md`, in 1.4 to 1.6 s each. No phone, no tunnel.

## What people still have to do

- [ ] **Before the repo, the page for judges or a video with sample photos goes public:** decide whether a contest with prizes counts as non-commercial under CC BY-NC-SA 4.0, and open eth3d.net once to check the licence. If the answer is no, delete the release `sample-demo-v1` first, because it becomes public together with the repo, and don't use the backup video.
- [ ] Report real open drains near us, on a dry day and from well back. Nobody makes one up.
- [ ] One real ride or walk past a confirmed drain: was it heard, how far before, on which phone
- [ ] Check that all three of us are registered and on one Devpost team, and that each of us may take part (student, age)
- [ ] Confirm the track: AI for Social Good
- [ ] Lane photos, test photos and drain outlines (issue #10, tasks 14 and 15)
- [ ] Put the ride and yard results in "What we tested"
- [ ] The $100 Vixentio Prize is for several AI coding agents working together ([forgehacks.dev](https://www.forgehacks.dev/)). Check on the contest page how to enter
- [ ] Read the Rules and Updates tabs once more before submitting
- [ ] Film and upload the video
- [ ] Make the repo public or share the judge page, then open every link signed out
- [ ] Upload `docs/architecture.png` and screenshots to Devpost. Image and file links from this draft do not work there.
- [ ] Confirm that nobody wrote code for this before 20 Dec. The first commit is from 24 Dec.
- [ ] Check "How we used AI", and add which coding tools you used
- [ ] Optional: one figure about people hurt by hidden drains, with its source. None was checked for this draft.
- [ ] Optional: choose a licence. The rules don't ask for one, and the repo has no LICENSE file.
- [ ] Team names

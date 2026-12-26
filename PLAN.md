# DryDay architecture and build plan

Dec 24, 2026 · @S

DryDay maps a street on a dry day, then marks its hidden drains on a photo taken during a flood. It only ever says “don’t step here”. It never says a path is safe.

> **Changed on 26 Dec, proposed on [issue #26](https://github.com/kart747/dryday/issues/26).** This is the plan from 24 Dec. Everything below is about the flood photo check, which is now the second feature.
>
> | Then | Now | Why |
> | --- | --- | --- |
> | Main user: a commuter on foot | Riders, warned by voice before they reach a drain. Someone on foot can still check a photo | A rider can't stop in traffic to take a photo and wait |
> | Drains come from the 3D map of one street | People report drains anywhere, with a photo and a place. A reviewer, or phones on 3 networks, confirm them. The photo check keeps its own exact outlines | A 3D map needs 60 to 100 photos per street, a report needs one |
> | Resident reports: later. Route guidance: out of scope | Both built. The route only helps to find the drains ahead, and it is never called safe | The warnings need them |
> | No database | Reports are in one SQLite file. 3D maps are still plain folders | Reports come in while the server runs |
> | Must work: one mapped lane, tarp reveal, refusal, measured accuracy | The same, plus: report a drain, confirm it, and hear it on a real ride | |
>
> Unchanged: never say a path is safe, refuse when unsure, people confirm drains, still no user accounts and no native app. Current routes and rules are in [CONTRACT.md](CONTRACT.md).

## Key decisions

| Decision | Choice | Why |
| --- | --- | --- |
| How a drain is placed | A 3D street map plus camera position | The visible walls and the road are different planes. A flat photo-to-photo warp fitted on walls puts the drain in the wrong spot. |
| What gets matched | Only what is above the ground | Water reflects buildings, and those reflections create false matches. |
| When it is unsure | It refuses | A confident wrong marker is worse than no marker. |
| How drains enter the map | AI proposes, a person confirms | One missed or misplaced drain in the map stays wrong for every user. |
| Service shape | One Python service with separate modules | Three people and three days. Microservices would add failures and nothing a judge can see. |
| What judges open | A static page with saved results | Judging runs 28 Dec to 2 Jan, when the laptop server will be off. |

**Must work:** one mapped lane, the tarp reveal, refusal on unmapped streets, and measured accuracy.

**Only if time allows:** one Bengaluru street built from Mapillary photos.

**Out of scope:** live video overlay, native app, user accounts, route guidance.

## System architecture

*Diagram: The dry-day map feeds a flood-day locator that can refuse (DryDay system architecture · offline mapping, map bundle, online locating)*

+ Dry day, offline, once per street
  + 1\. Capture · 60 to 100 photos of the lane · One tape-measured distance
  + 2\. Reconstruct · LightGlue and pycolmap · 3D points and road plane
  + 3\. Anchor drains · Grounding DINO proposes · A person confirms
+ Map bundle, versioned and read-only · 3D points, camera positions, features, confirmed drains, capture date
+ Flood day, online, one photo at a time · Blue marks the one step allowed to stop an answer from reaching the user.
  + 4\. Phone web app · React, takes one photo · Sends it to FastAPI
  + 5\. Mask · SegFormer removes water, road, people and vehicles
  + 6\. Match · ALIKED with LightGlue, against every map photo
  + 7\. Solve camera position · PnP and RANSAC · Repeated for uncertainty
  + 8\. Safety gate (highlighted) · All checks pass, or refuse · Plain code, no model
  + 9\. Result on the phone · Red danger zone, or a refusal that says stay out
+ 1\. Capture → 2. Reconstruct
+ 2\. Reconstruct → 3. Anchor drains
+ 3\. Anchor drains → Map bundle, versioned and read-only
+ Map bundle, versioned and read-only → 6. Match
+ 4\. Phone web app → 5. Mask
+ 5\. Mask → 6. Match
+ 6\. Match → 7. Solve camera position
+ 7\. Solve camera position → 8. Safety gate
+ 8\. Safety gate → 9. Result on the phone

The two halves share only the map bundle, so mapping and locating can be built and tested by different people at the same time.

## User experience

The person in a flood takes one photo from dry ground and gets one clear answer. The proposed main user is a commuter on foot, stopped at the edge of their flooded lane.

1. **Open the link.** No install and no login. The screen says “Stay on dry ground and take the photo from here”.
2. **Check the street.** GPS suggests the nearest mapped street, and the user can change it. An unmapped street stops here with “Don’t walk through the water”.
3. **Take one photo.** A guide on the camera says “Include buildings and signs”.
4. **Wait.** The screen says “Finding your position”.
5. **Read the result.** One of the three messages listed under Safety gate, with the date the street was mapped.
6. **Check another view, or turn back.** Each photo covers only what is in it.

### Who uploads what

| Person | Uploads | When |
| --- | --- | --- |
| Mapper | 60 to 100 photos and one measured distance | Dry day |
| Reviewer | Confirmation of each drain outline | Before the map goes live |
| Person in a flood | One photo, with GPS added by the phone | During the flood |
| Resident | Photo of a new or missing drain, held for review | Later version |

### Components to build now

| Component | What it does | Seen in |
| --- | --- | --- |
| Home | One button, no account | [RiskMap](https://solve.mit.edu/solutions/5247): flood reports by chatbot, nothing to install |
| Street check | Suggests the street from GPS and lets the user correct it | [FixMyStreet](https://www.mysociety.org/2026/01/22/faster-reporting-on-fixmystreet-start-your-report-with-a-photo/): reads location from the photo, and the pin can be moved |
| Camera guide | Points the user at walls and signs, not water | [Google Maps Lens](https://support.google.com/maps/answer/9332056): aim at buildings and signs, avoid trees and people |
| Photo check | Rejects blurred or dark photos before upload. The shutter stays manual. | Our own addition |
| Result card | Marked photo, direction in words, map date | [Swachhata](https://apps.apple.com/app/id1124033628): GPS plus a typed landmark |
| “Marker looks wrong” | One tap, and it never asks the user to go closer | [Waze](https://support.google.com/waze/partners/answer/14210329?hl=en): user reactions score each alert. [SnapFlood](https://play.google.com/store/apps/details?id=com.snapflood): one-tap flood confirmation |

The wording for “no drain found” follows [Foragr](https://apps.apple.com/app/id6760263140), a mushroom app that says a “no alert” result does not mean safe to eat.

**Later:** resident reports, a messaging bot, offline use, and automatic capture for mappers like [Mapillary](https://help.mapillary.com/hc/en-us/articles/115001636009).

## Dry-day mapping

Mapping runs once per street, offline, from the command line.

1. **Capture.** Take 60 to 100 overlapping photos of the lane, one per step, from both sides. Hold the phone level and sideways, in good light and without rain. Use photo mode, not video: video crops and stabilises the frame, which changes the camera geometry.
2. **Clean.** Drop blurred frames and mask people and vehicles.
3. **Reconstruct.** Build the 3D map with LightGlue matches and pycolmap.
4. **Set scale and road.** Enter one tape-measured distance, then fit the road plane from points labelled as road.
5. **Find drains.** Grounding DINO proposes boxes. A person corrects each outline and confirms it.
6. **Anchor.** Cast each outline onto the road plane from at least two photos. Reject the drain if those photos disagree by more than 0.15 m.

## Flood-day locating

1. **Normalise.** Fix rotation, convert HEIC, resize the long side to 1024 px (1600 px does not fit a 4 GB GPU), and read the focal length from the photo if present.
2. **Mask.** Remove water, road, people, vehicles and sky.
3. **Match.** Match ALIKED features with LightGlue against every map photo. The user already picked the street, and 100 photos take about 4 s.
4. **Solve.** Compute the camera position from 2D-to-3D matches with PnP and RANSAC.
5. **Gate.** Run the safety checks below.
6. **Project.** Draw the drain and its danger zone.

## Safety gate

Every check must pass, or the app refuses. The numbers are starting guesses, to be tuned on the development photos and then frozen before the final test.

| Check | Start value | Catches |
| --- | --- | --- |
| Agreeing matches (inliers) | at least 30 | Too little evidence |
| Share of matches that agree | at least 25% | Lookalike streets |
| Spread across the photo | at least 4 of 16 grid cells | All evidence on one signboard |
| Position uncertainty | at most 0.5 m | Unstable camera position |
| Camera height above the road | 0.8 to 2.2 m | Impossible solutions |

Position uncertainty comes from re-solving the camera 50 times on random subsets of the matches. The spread of the results also sets the size of the danger zone.

**Water depth shifts the marker.** The drain sits at road level, but the user sees the water surface. With a phone 1.5 m up, a drain 3 m away and water 0.3 m deep, the marker appears about 0.6 m too close on the surface. The danger zone must therefore cover the drain outline at road level and at 0.5 m above it. The tarp demo lies flat, so it will not reveal this error.

| Result | What the user sees |
| --- | --- |
| Located, drain in view | Red danger zone: “Open drain here. Don’t step here.” |
| Located, no drain in view | “No mapped drain in this view. This does not mean it is safe.” |
| Refused | “Can’t locate this street. Don’t walk through the water.” |

## Models

| Job | Choice | Note |
| --- | --- | --- |
| Features | ALIKED | BSD licence, [listed by LightGlue](https://github.com/cvg/LightGlue) |
| Matching | LightGlue | Apache-2.0, about 150 frames/s at 1024 points on an RTX 3080. Avoid SuperPoint: its licence is restrictive. |
| Mapping and pose | [pycolmap](https://colmap.github.io/pycolmap/index.html), called directly | Tested 24 Dec without hloc on an RTX 3050 4 GB: 9 photos mapped, a held-out photo located in 0.5 s, 1.3 GB peak. The pip wheels have no ONNX, so COLMAP's own ALIKED does not run. |
| Shortlisting | None for one lane | Add a retrieval model (SALAD, MegaLoc) only for city scale |
| Masking | SegFormer trained on ADE20K | Has road, water, person and car classes. Check the weight licence before publishing. |
| Drain proposals | Grounding DINO, no training | Fine-tune only if it misses drains in your own photos |

Floods do hurt place recognition. In [a 2025 study](https://arxiv.org/html/2512.11811v2), SALAD’s top-1 accuracy fell from 88.7% on clean photos to 64.1% on the same photos with synthetic flooding. The authors blame water patterns, reflections and occlusion, which is why DryDay masks first and refuses when unsure.

## Map bundle

Each mapped street is a versioned folder, so no database is needed. The server loads it at start-up and never edits it.

```text
maps/lane01/v1/
  manifest.json    map id, version, capture date, scale, model versions
  sfm/             3D points and camera positions
  features.h5      ALIKED features
  hazards.json     confirmed drains
```

```json
{
  "id": "drain-03",
  "type": "open_drain", "landmark": "blue shutter",
  "outline_m": [[2.1, 0.0, 5.4], [2.7, 0.0, 5.4], [2.7, 0.0, 6.9], [2.1, 0.0, 6.9]],
  "anchor_spread_m": 0.06,
  "source_photos": ["IMG_0412", "IMG_0419"],
  "confirmed_by": "karthik",
  "confirmed_at": "2026-12-25"
}
```

## API

| Endpoint | Purpose |
| --- | --- |
| `GET /v1/maps/near?lat=&lon=` | Nearest mapped street, or none |
| `GET /v1/maps` | All mapped streets, with capture dates |
| `POST /v1/localize` | Photo and `map_id` in, result out |
| `POST /v1/feedback` | Result id and “looks wrong”. No photo is stored. |
| `GET /healthz` | Models and maps loaded |

```json
{
  "status": "located",
  "map": {"id": "lane01", "version": 1, "captured_on": "2026-12-25"},
  "hazards": [{
    "id": "drain-03",
    "outline_px": [[610, 1180], [760, 1176], [802, 1310], [598, 1318]],
    "danger_zone_px": [[560, 1090], [815, 1085], [870, 1370], [540, 1380]], "direction": "About 3 m ahead, on your left, near the blue shutter"
  }],
  "quality": {"inliers": 214, "inlier_ratio": 0.61, "cells": 9, "uncertainty_m": 0.12},
  "message": "Open drain here. Don't step here.",
  "timing_ms": {"mask": 0, "match": 0, "pose": 0}
}
```

The values above are examples. A refusal is a normal `200` response with `"status": "refused"` and a reason, not an error. Uploaded photos are processed in memory and not stored.

## Repository

```text
dryday/
  core/        types.py, geometry.py, gate.py     no models, fully unit-tested
  mapping/     capture.py, reconstruct.py, propose.py, anchor.py
  locate/      features.py, mask.py, match.py, pose.py, project.py
  api/         main.py, schemas.py
  web/         React app: capture, result, saved results
  tools/       review_drains.py, paint_water.py
  eval/        run_eval.py, splits.json, report.md
  tests/
  README.md
```

`core` never imports a model. The gate and the geometry can then be tested in milliseconds, and any model can be swapped without touching the safety rules.

## Evaluation

The number that matters most is confident wrong markers, and the target is zero.

**Ground truth.** Rest the phone on something fixed. Photograph the drain uncovered, then cover it and photograph again without moving the phone. The first photo gives the true outline for the second. Test photos never go into the map.

| Test set | Photos | Must show |
| --- | --- | --- |
| Tarp over the drain | 20 | Correct marker |
| Painted water with mirrored buildings | 20 | Correct marker despite reflections |
| Dusk or different day | 10 | Correct marker or refusal |
| Streets not in the map | 20 | Refusal every time |

**Report four numbers:** share located, median and worst marker error in metres, confident wrong markers, and seconds per photo.

**Compare three versions** on the same photos: flat warp, 3D without masking, and full DryDay. This shows judges what each AI step adds.

Split the photos in half. Tune the gate on one half and report only the other half.

## Build schedule

Submissions close Sunday 27 Dec at 10:30 PM IST ([ForgeHacks page](https://forgehacks-december-2026.devpost.com/)). Aim to submit by 8 PM. The owner split is a proposal, so swap names freely.

| When | Pranam: locating | Karthik: mapping | Third member: app and video | Done when |
| --- | --- | --- | --- | --- |
| Fri morning | Matching and pose running on sample photos | Photograph the lane, covered and uncovered | Repo, API stub with the example response | 100 photos shared |
| Fri night | PnP and first projection | 3D map, scale, road plane | Home, street check, camera guide and result card on the stub | **Go/no-go:** 8 of 10 covered photos located |
| Sat afternoon | Masking and safety gate | Drain proposals, review tool, anchoring | App connected to the real API over HTTPS, photo check, “looks wrong” button | Tarp reveal works end to end |
| Sat night | Tune the gate, then freeze it | Test photos and ground truth | Film the tarp reveal in one shot | Numbers from the held-out half |
| Sun afternoon | Three-version comparison | README, licences, credits | Edit video, publish saved results | Everything public |
| Sun 8 PM | Submit | Check every link signed out | Check the video is under 3:00 | Submitted |

**If Friday’s go/no-go fails,** change the lane before changing the code. Pick one with shopfronts, signs and textured walls.

**Cut in this order when late:** Mapillary street, “looks wrong” button, GPS suggestion (pick from a list), drain proposals (outline by hand), dusk tests. Never cut the gate, the unmapped-street test or the video.

## Deployment

- **Filming and live use:** FastAPI on the GPU laptop, reached from the phone through an HTTPS tunnel.
- **Judging:** a static page showing the saved photos, results and refusals. It needs no server.
- **Heavy jobs:** map building on Colab or Kaggle if the laptop runs out of memory.

## Risks

| Risk | Response |
| --- | --- |
| Plain walls give too few matches | Choose a textured lane. Show one refusal in the video. |
| Map is out of date | Show the capture date with every result |
| Browser strips focal length from photos | Let the solver estimate it, or enter it once per phone |
| Someone reads “no drain” as “safe” | Fixed wording in the results table, never shown in green |
| Judges know similar work | Say it openly: AR for buried pipes and visual localization both exist. The new part is hidden street drains with a refusal rule. |
| Judges ask why you did not use Google camera positioning | Google expects about 5 m position accuracy in typical conditions, too coarse for one drain. DryDay aims for under 0.5 m, which the tests must prove. |

## Before you write code

- [ ] Confirm all three of you are registered and on one Devpost team. The page lists registration and team formation as ending 19 Dec.
- [ ] Check the laptop GPU memory and that PyTorch sees CUDA
- [ ] Choose the lane and get permission to put a tarp down
- [ ] Note any code written before 20 Dec, since prior work must be disclosed

## Sources

All pages were opened on 23 and 24 Dec 2026, some as recent stored copies.

**User experience**

- [Google Maps Help, Lens in Maps](https://support.google.com/maps/answer/9332056): what to aim at, and the need for Street View coverage
- [mySociety, photo-first reporting on FixMyStreet](https://www.mysociety.org/2026/01/22/faster-reporting-on-fixmystreet-start-your-report-with-a-photo/): location from the photo, movable pin
- [App Store, Swachhata-MoHUA](https://apps.apple.com/app/id1124033628): photo, automatic location, typed landmark
- [MIT Solve, RiskMap](https://solve.mit.edu/solutions/5247): chatbot flood reports, piloted in Chennai. Last updated in 2018.
- [Waze Partners Help, alert scores](https://support.google.com/waze/partners/answer/14210329?hl=en): confidence and reliability scores
- [Google Play, SnapFlood](https://play.google.com/store/apps/details?id=com.snapflood): flood photos and one-tap confirmation
- [Mapillary Help, iOS app guide](https://help.mapillary.com/hc/en-us/articles/115001636009): automatic capture, phone level and horizontal, avoid rain and low light
- [App Store, Foragr AI](https://apps.apple.com/app/id6760263140): wording for a “no alert” result

**Technical**

- [Google ARCore, Geospatial API](https://developers.google.com/ar/develop/java/geospatial/enable?hl=en): about 5 m and 5 degrees accuracy in typical conditions
- [LightGlue repository](https://github.com/cvg/LightGlue): speed and licences
- [pycolmap documentation](https://colmap.github.io/pycolmap/index.html): installation and pose functions
- [Flood photo localization study](https://arxiv.org/html/2512.11811v2): accuracy drop under flooding
- [Mapillary API documentation](https://www.mapillary.com/developer/api-documentation): image fields and limits, for the Bengaluru stretch goal

**Hackathon**

- [ForgeHacks December 2026](https://forgehacks-december-2026.devpost.com/): deadline, rules and judging dates

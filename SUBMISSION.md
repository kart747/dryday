# Submission draft (tasks 33 and 23)

A draft for people to finish, not the final text. Anything marked **to add** or **not measured yet** needs a person.

## What ForgeHacks asks for

**The rules page was not read for this draft.** Devpost blocks automated reading (error 403 on 25 Dec), so a person must open [the ForgeHacks page](https://forgehacks-december-2026.devpost.com/) and its rules tab.

What [PLAN.md](PLAN.md) says about it, from 23 and 24 Dec, not checked again:

- Submissions close Sunday 27 Dec at 10:30 PM IST. We aim for 8 PM.
- Judging runs from 28 Dec to 2 Jan.
- Work from before 20 Dec must be disclosed.
- Registration and team formation are listed as ending 19 Dec.
- The video should be under 3:00. PLAN.md does not say if this is a rule or our own target.

To check on the page:

- [ ] Required fields, and whether there are tracks or prizes to pick
- [ ] Judging criteria
- [ ] Video: longest length, and where it must be hosted
- [ ] Does the repo have to be public, and does it need a licence?
- [ ] Must AI tools be disclosed, and how?
- [ ] Are all three of us registered and on one Devpost team?

## Devpost text

**Name:** DryDay

**Tagline:** Maps a street on a dry day, then marks its hidden drains on a photo taken in a flood.

### The problem

When a street floods, brown water hides open drains. Someone at the edge of the water can't see where the road ends and the drain begins. The street looked different on a dry day: the drain was in plain sight.

(To add if wanted: one figure about people hurt this way, with its source. None was checked for this draft.)

### What it does

On a dry day, a person photographs the street and outlines its open drains. During a flood, someone standing on dry ground takes one photo. DryDay works out where the photo was taken, then draws the hidden drain on it in red with a danger zone around it.

It only ever says "don't step here". It never says a path is safe. When it can't tell where the photo was taken, it refuses and says "Can't locate this street. Don't walk through the water."

### How it works

1. **Map the dry street.** 60 to 100 photos become a 3D map (ALIKED, LightGlue and COLMAP). One tape-measured distance sets the scale.
2. **Confirm the drains.** A person outlines each drain by hand in at least 2 photos. If the photos disagree by more than 0.15 m, the drain is rejected.
3. **Ignore the water.** Water mirrors buildings. A segmentation model (UperNet) masks water, road, people, vehicles and sky before anything is matched.
4. **Find the camera.** The rest of the photo is matched against the map, which gives the camera's position in 3D.
5. **Check, or refuse.** Five checks in plain code, with no model in them, must all pass: enough agreeing matches, a high enough share of them, spread over the photo, low uncertainty, and a believable camera height.
6. **Draw the danger zone.** It covers the drain at road level and seen through 0.5 m of water, plus the measured uncertainty.

The phone app is React, the server is FastAPI. Photos are processed in memory and never stored.

### What we tested

**On our own street: not measured yet.** To add from `eval/report.md` once task 15 is done:

| on photos the gate was not tuned on | result |
|---|---|
| Share of photos located | not measured yet |
| Median and worst marker error | not measured yet |
| Confident wrong markers | not measured yet |
| Seconds per photo | not measured yet |

**On public sample photos** from [ETH3D](https://www.eth3d.net): dry photos of 5 places, taken with a good camera. The drains and the water in them are synthetic. This is not our street and not a flood.

- 2 places with a correct map: 22 of 23 new photos located, none wrong, worst marker 0.10 m off. With painted water: 19 of 19 located, none wrong.
- Clearly different places: 0 of 279 photos accepted.
- **A similar building fooled it:** 12 of 152 photos were accepted, all wrong. We raised one limit of the gate, which leaves 2 of 152. We counted that from the saved answers of the same photos, so it does not prove how it does elsewhere.
- **Repeated windows folded the map:** 2 of 5 maps came out wrong, with no error message. A person must compare the map's size with the real street.

### Limits

- Not tested in a real flood.
- Not tested yet: a tarp over a real drain, phone photos, and photos from another day than the map. (Update after tasks 14 and 15.)
- A street that looks like the mapped one can still pass the gate. This is the most dangerous failure we know of.
- It only knows drains that a person mapped. Every result shows the date of the map.
- It treats the road as one flat plane, and markers get less exact with distance.

### Similar work

- [SnapFlood](https://play.google.com/store/apps/details?id=com.snapflood) (IIT Hyderabad) and [RiskMap](https://solve.mit.edu/solutions/5247) (MIT) collect flood reports from residents. They show where it floods. We focus on what is hidden under the water in one street.
- [Google's Geospatial API](https://developers.google.com/ar/develop/geospatial) also finds a camera's position from street imagery, to about 5 m in typical conditions. That is too coarse for one drain.
- [A 2025 study](https://arxiv.org/html/2512.11811v2) measured how flooding hurts place recognition: one method (SALAD) found the right place first for 88.7% of San Francisco photos, and for 64.1% of the same set with synthetic flooding. It blames water patterns, reflections and hidden objects. That is why we mask the water and refuse when unsure.

### Built with

Python, FastAPI, PyTorch, ALIKED, LightGlue, COLMAP (pycolmap), UperNet with ConvNeXt-Tiny, Transformers, React, Vite.

We trained no models. Licences and credits are in the [README](README.md#credits-and-licences).

### Links

| link | status |
|---|---|
| Video | to add |
| Page for judges (ends in `#saved`) | to add, needs real saved results and a static host |
| Code | https://github.com/kart747/dryday, **private on 25 Dec** |

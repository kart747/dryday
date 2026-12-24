# Rehearsal on public sample photos

**Sample data, not results from our lane.** The photos are from [ETH3D](https://www.eth3d.net)
(CC BY-NC-SA 4.0). They are dry, taken with a good camera, and all photos of a place were taken on
the same day. ETH3D measured the camera positions with a laser scanner, and errors are measured
against those. The marks, drains and water are synthetic, because nobody marked a real drain there.
Run on 25 Dec 2026 on an RTX 4050 with `eval/rehearsal.py`, with the start values of the gate.

## Result

| question | answer |
|---|---|
| Does the chain run from photos to marker? | Yes, on 5 maps |
| Left-out photos of electro and terrace, whose maps are right | 22 of 23 located, none wrong, worst marker 0.10 m off |
| The same photos with painted water | 19 of 19 located, none wrong |
| Photos of clearly different places | 0 of 279 accepted |
| **Photos of a similar building** | **6 of 152 accepted, all wrong** |
| **The other wing of the same building** | **1 photo placed 29 m off** |
| **Maps with repeated windows** | **2 of 5 maps were folded, and nothing reported it** |

## What went wrong

1. **Folded maps.** In courtyard, two walls that look the same were merged, so 12 of 25 photos are
   turned by 90 degrees. The build still reported 25 of 25 photos and 0.72 px error. In facade it
   happened to 5 of 51 photos. Stricter pair matching, matching only neighbouring photos and
   COLMAP's global mapper did not fix it. In courtyard 136 of 286 matched pairs were turned the wrong
   way, with up to 888 inliers.
   What does show it is the size of the walk, which `build_map` now prints:

   | map | size in the map | real size |
   |---|---|---|
   | electro | 7.4 x 4.8 m | 7.3 x 4.7 m |
   | terrace | 5.9 x 4.0 m | 5.9 x 4.0 m |
   | facade_left | 9.2 x 4.5 m | 9.1 x 4.4 m |
   | facade (folded) | 36.0 x 12.5 m | 31.3 x 11.8 m |
   | courtyard (folded) | 8.0 x 8.2 m | 12.8 x 9.1 m |

2. **Lookalike buildings pass the gate.** The 6 accepted photos and the one placed 29 m off had 169
   to 403 inliers and an inlier ratio of 0.25 to 0.42. The number of inliers does not help, the ratio
   does (dry and painted photos, without courtyard's own):

   | lowest allowed ratio | right answers kept | these 7 wrong ones left |
   |---|---|---|
   | 0.25 (now) | 112 of 112 | 7 |
   | 0.30 | 110 of 112 | 2 |
   | 0.45 | 94 of 112 | 0 |

3. **Far from the map, markers drift.** 3 photos taken 19 to 23 m from the nearest map photo passed
   with a marker 0.77 to 0.87 m off, for a drain 25 to 29 m away.

The other "wrong" rows below: 2 facade photos lie in the folded part of that map, and one facade_left
photo marks a drain although none of its corners is inside the frame. The courtyard rows for its own
photos are all wrong because of the fold, although their markers fit the photos.

The mask made no difference to what was located, dry or with painted water.

## All runs

| map | photos | located | wrong | median camera error | worst camera error | median marker error | worst marker error | most inliers when refused |
|---|---|---|---|---|---|---|---|---|
| courtyard: dry | 13 | 11 | 11 | 1.39 m | 7.78 m | 0.08 m | 0.24 m | 295 |
| courtyard: dry, no mask | 13 | 11 | 11 | 1.38 m | 7.78 m | 0.07 m | 0.23 m | 309 |
| courtyard: dry, focal unknown | 13 | 10 | 10 | 1.32 m | 7.80 m | 0.07 m | 0.25 m | 285 |
| courtyard: painted water | 10 | 9 | 9 | 1.43 m | 7.78 m | 0.08 m | 0.24 m | 196 |
| courtyard: painted water, no mask | 10 | 9 | 9 | 1.43 m | 7.78 m | 0.08 m | 0.24 m | 197 |
| courtyard: lookalike place | 76 | 4 | 4 | - | - | - | - | 225 |
| courtyard: other place | 53 | 0 | 0 | - | - | - | - | 33 |
| facade: dry | 25 | 23 | 2 | 0.04 m | 4.45 m | 0.10 m | 0.35 m | 74 |
| facade: dry, no mask | 25 | 23 | 2 | 0.04 m | 4.45 m | 0.10 m | 0.36 m | 77 |
| facade: dry, focal unknown | 25 | 23 | 2 | 0.05 m | 4.44 m | 0.15 m | 0.30 m | 72 |
| facade: painted water | 21 | 19 | 2 | 0.04 m | 4.45 m | 0.10 m | 0.35 m | 75 |
| facade: painted water, no mask | 21 | 19 | 2 | 0.04 m | 4.45 m | 0.10 m | 0.35 m | 75 |
| facade: lookalike place | 38 | 0 | 0 | - | - | - | - | 196 |
| facade: other place | 53 | 0 | 0 | - | - | - | - | 12 |
| electro: dry | 15 | 14 | 0 | 0.04 m | 0.10 m | 0.05 m | 0.08 m | 8 |
| electro: dry, no mask | 15 | 14 | 0 | 0.04 m | 0.09 m | 0.06 m | 0.08 m | 7 |
| electro: dry, focal unknown | 15 | 14 | 0 | 0.04 m | 0.35 m | 0.06 m | 0.08 m | 7 |
| electro: painted water | 12 | 12 | 0 | 0.03 m | 0.10 m | 0.04 m | 0.08 m | - |
| electro: painted water, no mask | 12 | 12 | 0 | 0.03 m | 0.10 m | 0.05 m | 0.08 m | - |
| electro: other place | 64 | 0 | 0 | - | - | - | - | 13 |
| terrace: dry | 8 | 8 | 0 | 0.01 m | 0.07 m | 0.05 m | 0.10 m | - |
| terrace: dry, no mask | 8 | 8 | 0 | 0.01 m | 0.06 m | 0.05 m | 0.10 m | - |
| terrace: dry, focal unknown | 8 | 8 | 0 | 0.04 m | 0.10 m | 0.06 m | 0.14 m | - |
| terrace: painted water | 7 | 7 | 0 | 0.01 m | 0.06 m | 0.05 m | 0.10 m | - |
| terrace: painted water, no mask | 7 | 7 | 0 | 0.01 m | 0.06 m | 0.05 m | 0.10 m | - |
| terrace: other place | 56 | 0 | 0 | - | - | - | - | 29 |
| facade_left: dry | 57 | 38 | 5 | 0.14 m | 29.14 m | 0.77 m | 0.87 m | 222 |
| facade_left: lookalike place | 38 | 2 | 2 | - | - | - | - | 175 |
| facade_left: other place | 53 | 0 | 0 | - | - | - | - | 9 |

Not tested: real floods, tarps, phone photos, and photos from another day.

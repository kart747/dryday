# Rehearsal on public sample photos

**Sample data, not results from our lane.** The photos are from [ETH3D](https://www.eth3d.net)
(CC BY-NC-SA 4.0). They are dry, taken with a good camera, and all photos of a place were taken on
the same day. ETH3D measured the camera positions with a laser scanner, and errors are measured
against those. The marks, drains and water are synthetic, because nobody marked a real drain there.
Run on 25 Dec 2026 on an RTX 4050 with `eval/rehearsal.py`, a gate that accepted an
inlier ratio of 0.25 or more, and the match error limit in `locate/pose.py` from 11d60ce (4 px at 1024 px).

## Result

| question | answer |
|---|---|
| Does the chain run from photos to marker? | Yes, on 5 maps |
| Left-out photos of electro and terrace, whose maps are right | 22 of 23 located, none wrong, worst marker 0.10 m off |
| The same photos with painted water | 19 of 19 located, none wrong |
| Photos of clearly different places | 0 of 279 accepted |
| **Photos of a similar building** | **12 of 152 accepted, all wrong** |
| **The other wing of the same building** | **2 photos placed 26 and 29 m off** |
| **Maps with repeated windows** | **2 of 5 maps were folded, and nothing reported it then. `build_map` now warns on both** |

**With today's gate (0.35, decided after these runs):** counted again from the same saved answers, not
a new run. The first four rows stay the same. Photos of a similar building drop to **2 of 152
accepted** (both on the folded courtyard map), and the other wing to 0 photos. The limit was chosen
on these photos, so this does not prove that lookalike streets are refused.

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

   **Can the build notice a fold itself? Mostly (task 34, 25 Dec).** `build_map` now warns when a photo
   points another way in the map than its own matches say: at least 15% of the matches in its strong
   pairs (100 or more matches that fit) disagree with the map by more than 20 degrees. Tried on the 5
   maps above and 25 more from other subsets of the same photos, still sample data:

   | signal | 15 folded maps | 15 good maps |
   |---|---|---|
   | **Photos turned against their own matches (used)** | **14 warned, share 0.21 to 1.00** | **0 warned, share at most 0.05** |

   Two simpler signals were tried on the first 5 maps and dropped, because they do not separate them:

   | signal | courtyard, facade (folded) | facade_left, electro, terrace (good) |
   |---|---|---|
   | Photos at least 5 apart in order, but within one step in the map | 4.8%, 1.4% | 5.7%, 6.5%, 7.3% |
   | Photos the map puts side by side, but with under a fifth of the matches expected | 0%, 0.5% | 0%, 0%, 0% |

   Read this with care. "Folded" means at least one photo is more than 0.5 m off, and in 4 of the 15
   it is a single photo. It is 5 places only, the subsets share photos, and the limits were
   chosen on most of these maps. Three maps of all photos of a place, not looked at before the limits
   were set, came out right (2 folded, 1 good). The missed map has 3 photos off with no strong pair
   against them. The warning names photos that disagree, not always the ones that are wrong. It is
   **blind to a map that slipped along a straight lane without turning**, which repeated shutters
   could cause, and no sample map tests that. So comparing the walk size with the real lane stays
   the main check, also when there is no warning.

2. **Lookalike buildings pass the gate.** The 12 accepted photos and the 2 of the other wing had 154
   to 500 inliers. The number of inliers does not help, the inlier ratio does. Below, "right answers"
   are the dry and painted photos with the mask, without courtyard's own. The old match error limit
   was 6 px, which is 3 px at 1024 px for these photos:

   | lowest allowed ratio | right answers kept | wrong places accepted | with the old limit: right, wrong |
   |---|---|---|---|
   | 0.25 (used for all other tables here) | 114 of 114 | 14 | 112 of 112, 7 |
   | 0.30 | 111 of 114 | 9 | 110 of 112, 2 |
   | **0.35** | **110 of 114** | **2** | 104 of 112, 1 |
   | 0.40 | 103 of 114 | 1 | 98 of 112, 1 |
   | 0.45 | 98 of 114 | 1 | 94 of 112, 0 |
   | 0.55 | 87 of 114 | 0 | 77 of 112, 0 |

3. **Far from the map, markers drift.** 3 photos taken 19 to 23 m from the nearest map photo passed
   with a marker 0.70 to 0.91 m off, for a drain 25 to 29 m away.

The other "wrong" rows below: 2 facade photos lie in the folded part of that map, and one facade_left
photo marks a drain although none of its corners is inside the frame. The courtyard rows for its own
photos are nearly all wrong because of the fold, although their markers fit the photos.

The mask made no difference to what was located, dry or with painted water.

## All runs

| map | photos | located | wrong | median camera error | worst camera error | median marker error | worst marker error | most inliers when refused |
|---|---|---|---|---|---|---|---|---|
| courtyard: dry | 13 | 11 | 11 | 1.39 m | 7.78 m | 0.08 m | 0.24 m | 313 |
| courtyard: dry, no mask | 13 | 11 | 10 | 1.39 m | 7.78 m | 0.07 m | 0.24 m | 326 |
| courtyard: dry, focal unknown | 13 | 11 | 11 | 1.38 m | 7.79 m | 0.08 m | 0.24 m | 311 |
| courtyard: painted water | 10 | 9 | 9 | 1.43 m | 7.78 m | 0.08 m | 0.24 m | 209 |
| courtyard: painted water, no mask | 10 | 9 | 9 | 1.43 m | 7.78 m | 0.08 m | 0.24 m | 210 |
| courtyard: lookalike place | 76 | 8 | 8 | - | - | - | - | 278 |
| courtyard: other place | 53 | 0 | 0 | - | - | - | - | 38 |
| facade: dry | 25 | 23 | 2 | 0.04 m | 4.45 m | 0.09 m | 0.34 m | 77 |
| facade: dry, no mask | 25 | 23 | 2 | 0.04 m | 4.45 m | 0.09 m | 0.35 m | 79 |
| facade: dry, focal unknown | 25 | 23 | 2 | 0.04 m | 4.45 m | 0.12 m | 0.29 m | 76 |
| facade: painted water | 21 | 19 | 2 | 0.04 m | 4.45 m | 0.10 m | 0.34 m | 79 |
| facade: painted water, no mask | 21 | 19 | 2 | 0.04 m | 4.45 m | 0.10 m | 0.34 m | 80 |
| facade: lookalike place | 38 | 0 | 0 | - | - | - | - | 258 |
| facade: other place | 53 | 0 | 0 | - | - | - | - | 16 |
| electro: dry | 15 | 14 | 0 | 0.04 m | 0.10 m | 0.06 m | 0.08 m | 8 |
| electro: dry, no mask | 15 | 14 | 0 | 0.04 m | 0.10 m | 0.06 m | 0.08 m | 8 |
| electro: dry, focal unknown | 15 | 14 | 0 | 0.04 m | 0.10 m | 0.06 m | 0.08 m | 8 |
| electro: painted water | 12 | 12 | 0 | 0.03 m | 0.10 m | 0.05 m | 0.08 m | - |
| electro: painted water, no mask | 12 | 12 | 0 | 0.03 m | 0.09 m | 0.05 m | 0.08 m | - |
| electro: other place | 64 | 0 | 0 | - | - | - | - | 19 |
| terrace: dry | 8 | 8 | 0 | 0.01 m | 0.07 m | 0.05 m | 0.10 m | - |
| terrace: dry, no mask | 8 | 8 | 0 | 0.01 m | 0.06 m | 0.05 m | 0.10 m | - |
| terrace: dry, focal unknown | 8 | 8 | 0 | 0.03 m | 0.09 m | 0.06 m | 0.13 m | - |
| terrace: painted water | 7 | 7 | 0 | 0.01 m | 0.06 m | 0.05 m | 0.10 m | - |
| terrace: painted water, no mask | 7 | 7 | 0 | 0.01 m | 0.06 m | 0.05 m | 0.10 m | - |
| terrace: other place | 56 | 0 | 0 | - | - | - | - | 35 |
| facade_left: dry | 57 | 41 | 6 | 0.14 m | 29.18 m | 0.70 m | 0.91 m | 175 |
| facade_left: lookalike place | 38 | 4 | 4 | - | - | - | - | 207 |
| facade_left: other place | 53 | 0 | 0 | - | - | - | - | 10 |

Not tested: real floods, tarps, phone photos, and photos from another day.

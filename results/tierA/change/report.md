# Explain-away review: change_-03.4564_309.1055 (Ahuna box, change stream, Tier A)

**Verdict: probably explained: a viewing-direction effect at a small shadowed crater, not a change on the surface.** The "after" state (the place about 18% darker) shows up only in the four frames taken from the north-east (spacecraft azimuth 51–65°, emission 19–25°). Every frame taken from another direction, before or after those dates, shows the "before" state. Those four frames also darken the same spot (the south-west end of the shadow) at hundreds of other small craters. The step test was passed only because both "after" dates (2016-07-07 and 2016-07-30) were imaged from the same direction.
What would confirm it: a clear frame at 30–40 m/px taken after 2016-07-30 from the south or east under a similar Sun (none exists). The exact optical cause (parallax inside a crater the DTM does not resolve, or the walls reflecting differently towards the viewer) is not pinned down.

All paths below are relative to `~/et-study/tierA/change/` unless they start with `results/`, `data/` or `src/`, which are in `~/et-study/ceres-search`. Scripts: `analysis.py` and `raw_cutouts.py`, both run from the repo root with `.venv/bin/python`. Logs: `analysis.log`, `raw_cutouts.log`. Everything was read-only on the repo.

## 0. The item and what the table columns mean

- Row in `results/main/candidates/ahuna/tiers_change.csv` (line 626): tier A, score 9.67 against the Haulani bar 7.64.
- **`n_frames 1`, `frames 624` are not frame counts or frame IDs.** For the change stream, `src/candidates.py:945` sets `frame = df.index.astype(str)`, meaning "one row per place". `tier_groups` (`src/candidates.py:1548-1551`) then counts unique `frame` values. So `n_frames = 1` means one table row (one place), and `624` is the place's 0-based row number in `results/main/stack_change_ahuna.csv`, which is line 626 of that file. That row is `spot` 876, which is also its key in `data/stackcache/ahuna/change_series.csv`. The real frames are in the `early` and `late` columns.
- Place: grid line 116.8, sample 282 (32 m grid), lat −3.4564, lon 309.1055. It is a darkening (peak z −7.0), 6 px, found in 1 pair, with 2 frames "like before" and 2 "like after" (1 unclear). Series of 18 frames, relief ρ 0.53, not on a slope break.
- The frozen copy named in the brief does not exist: there is no tag `candidate-change_-03.4564_309.1055` and no `results/main/candidates/tierA_freeze.md` (`git tag` shows only `prereg-freeze-v1`). I worked from the files at HEAD `2665279`.
- Context: 8 places passed tests (1)–(3) against a background expectation of 7.27, with Poisson P(≥8) = 0.44 (`results/main/candidates/ahuna/cutflow_change.csv`). This item is the one of the 8 above the bar.

## 1. The frames on each side

Sources: `frames_geometry.csv` (label metadata, plus Sun and spacecraft directions computed at the place) and `series_f1.csv` (the stack.py series, recomputed: all 17 values match `change_series.csv` to 3 decimals).

| role | product | date | camera / volume | exp. | m/px | Sun az / el at place | spacecraft az / emission at place | value (log ratio to early) |
|---|---|---|---|---|---|---|---|---|
| early | FC21B0070026_16165081900F1C | 2016-06-13 | FC2 LAMO | 75 ms | 35.2 | 84.8 / 37.4 | 123 / 19.0 | 0 (reference) |
| after | FC21B0074523_16189221217F1E | 2016-07-07 | FC2 XMO1 | 75 ms | 35.2 | 85.4 / 35.4 | **51 / 25.2** | −0.202 |
| after | FC21B0074524_16189221437F1E | 2016-07-07 | FC2 XMO1 | 75 ms | 35.2 | 85.3 / 37.0 | **57 / 19.4** | −0.197 |
| after | FC21B0078823_16212053955F1I | 2016-07-30 | FC2 XMO1 | 75 ms | 35.3 | 85.9 / 34.6 | **57 / 24.1** | −0.196 |
| late | FC21B0078824_16212054215F1I | 2016-07-30 | FC2 XMO1 | 75 ms | 35.4 | 85.7 / 36.1 | **65 / 18.6** | −0.188 |
| before, same Sun | FC21B0074264 / 0074265 | 2016-07-05 | FC2 XMO1 | 75 ms | 36.5 | 85.2 / 37.1, 85.0 / 38.6 | 125 / 19.0, 143 / 20.3 | −0.025, +0.013 |
| before, same Sun | FC21B0069780, FC21B0070027 | 2016-06-12/13 | FC2 LAMO | 75 ms | 35.2 | 85.0 / 35.9, 84.7 / 38.7 | 129 / 24.3, 140 / 20.0 | +0.039, +0.018 |

All are clear filter (F1), FC2, SPIHT compression at ratio 2.5, 75 ms exposure. Earlier LAMO frames (Dec 2015 to May 2016) had the Sun 6–15° higher and give −0.08 to +0.04.

The two sides do not differ in camera (all FC2, so FC1 residual charge does not apply), exposure, compression, resolution, Sun azimuth (within 1.1°) or Sun elevation (34.6–37.0 after, 35.9–38.7 before). **The only thing that separates the four "after" frames from every "before" frame is the direction the spacecraft viewed from**: north-east after, south-east (or south-west, or nadir) before. The camera is also rotated about 30° differently in the "after" frames (label NORTH_AZIMUTH 258–263° against 277–295°; `raw_cutouts.csv`).

**Raw frames** (`raw_cutouts.png`, `raw_cutouts.csv`; place located with the repo's `stack.raw_positions` after undoing the registration shift): the place sits on the south-west end of a small elongated shadowed crater, about 13 shadow pixels, about 0.2 km across. In the four "after" frames the shadow reaches further towards the place: the 3×3 mean over the crop median is 0.54–0.58, against 0.63–0.66 in the eight other raw frames. Nothing new and nothing point-like appears. The four "after" frames have the place at four different detector positions ((838,5), (213,234), (718,148), (94,401)), so it cannot be a hot pixel, a cosmic ray or a single-frame compression artefact. In FC21B0074523 the place is 5 px from the frame edge. No mosaic is involved: all values come from single projected frames, so a seam is ruled out.

## 2. The decisive test: viewing direction

Figure: **`decisive_viewing_direction.png`**. Numbers: `crater_population.csv`. Method in `analysis.py` (`shadow_craters`, `crater_measures`).

- I found the other small shadowed craters in the early frame (shadow pixels < 0.6 × the 25 px local median, shadows of 6–30 px; 223 craters) and computed the same log ratio (stack.py's `change_residual`, the same polynomial in angles) for each later frame against the early frame.
- **The four NE-viewed frames, averaged over the other craters, show a dark lobe at the SW end of the shadow (where the place is) and a bright lobe at the NW side.** The candidate crater has the same pattern, only stronger. In the four SE-viewed frames at the same Sun, the average over the same craters is flat. At the place's offset from the shadow centre, the population mean is −0.04 to −0.07 in the NE frames and −0.006 to +0.012 in the SE frames.
- The most negative 2×2 value within 5 px of each shadow:
  - In the NE frames, 16–69 other craters per frame reach ≤ −0.15.
  - In the SE frames at the same Sun, 0–3 do. The exception is FC21B0069780 (26); its Sun is 1.5° lower.
  - The candidate crater's value (−0.22 to −0.26) is in the most negative 0.9–9% of other craters in the same frame. It is a strong case of a common effect, not a unique one.
- **Frames taken 2 minutes apart, same Sun, with no time for anything to change** (`series_f1.csv`):
  - 2016-01-25: viewed from the NE (FC21B0053310, az 25°, e 3°) −0.069, against FC21B0053311 (az 218°) −0.052.
  - 2016-02-14: FC21B0056735 (az 57°, e 4.5°) −0.082, against FC21B0056736 (az 177°) −0.029.
  - Even at 3–5° emission, the frame viewed from the NE is the darker one at the place.
- **Before the claimed step, at HAMO scale** (`rank_factor4.csv`: the place against about 240 other crater tips, everything block-averaged to 4 × 32 m):
  - In 2015, the place minus the median of the other craters is +0.12 to +0.15 when viewed from the NNE (az 1–39°) and +0.17 to +0.23 when viewed from S/SW (az 133–241°).
  - At the same Sun elevation, about 47.7°: NNE frames 0043440 and 0043484 give +0.154 and +0.136; S/SE frames 0042397 and 0042426 give +0.225 and +0.205.
  - So the NE-view darkening was already there in 2015. It is about half as strong at this coarser native resolution.

### Why the rule let it through

- The stack.py relief test (step 3) checks the series against local incidence, local emission (magnitude only) and Sun azimuth. It does not check the azimuth the spacecraft viewed from. ρ was 0.53 < 0.6.
- The step test (step 2) needs ≥ 2 dates on each side. Both "after" dates, 2016-07-07 and 2016-07-30, were imaged from the NE, so a viewing effect looks like a lasting step.
- The same thing happens across the box. **7 of the 8 places that pass (1)–(3) pair an early frame from 2016-06-11/13 (viewed from az 115–147°) with a late frame from 2016-07-29/30 (viewed from az 45–65°, emission 17–25°).** Only spot 2097 differs (`passing_items.csv`).
- Those July pairs are not noisier overall: median 9.5 blobs per pair against 8 for other pairs (`pairs_blobs.csv`). They are simply the only pairs whose geometry makes a viewing effect pass the step test.

## 3. Every other frame covering the place (step 3 of the plan)

Full list: `covering_all.csv`. It has all 597 frames of `data/dossiers/.../covering_frames.csv`, with Sun and view direction at the place and a reading for each. Nothing was downloaded; every file needed was already on disk.

| reading | n | which |
|---|---|---|
| after-like (dark) | 4 | the four NE-viewed XMO1 frames above (place 0.0–0.5 percentile among other craters at 4 × 32 m) |
| before-like (not dark) | 34 | 18 HAMO 2015 (including the NNE-viewed ones, which are darker than the S-viewed ones but still above the crater median at this scale), 12 LAMO Dec 2015 to Jun 2016, 2 XMO1 (2016-07-05, the last date before the step), **2 XMO2 from 2016-10-24/25 (FC21B0086860, viewed from SE; FC21B0087053, from NW): place +0.09 and +0.11 above the crater median, percentile 88**. A lasting darkening like July's would be about −0.13 to −0.15 on this measure. |
| reference | 1 | the early frame |
| not covered | 1 | FC21B0087045 (XMO2, 2016-10-25, the one later frame viewed from the NE, az 38°): campt puts the place at line 1036 of 1024, just outside the frame |
| not measured | 13 | projected frames with no data at the place (the index footprint box is larger than the real frame), or not projected |
| not comparable | 142 | 113 Survey (~420 m/px) and 17 XMO3 (~730 m/px) are far coarser than the ~0.2 km crater; 3 XMO7 (333 m/px, night); 9 XMO6 FC2/FC1 from 2018-05-16 (72 m/px) have the Sun at 67–78° elevation, so the crater's shadow, which carries the signal, is almost gone |
| not used | 402 | colour filters F2–F8 (HAMO, Survey, XMO2, XMO3, XMO6); no colour frames at LAMO resolution cover the place |

So the "after" state appears in exactly the four frames viewed from the NE, and in no frame from another direction, before or after. The XMO2 frames from three months later show the "before" state. They are weaker evidence (140 m/px native, Sun 9° lower in FC21B0086860), but they point the same way.

## 4. The other leads

- **Different incidence/phase, moving shadows:** ruled out as the main cause. The Sun direction is matched within 1.1° in azimuth and about 3° in elevation. The 2016-07-05 and 2016-06-12/13 frames at the same Sun show no darkening (`series_f1.csv`, `crater_population.csv`).
- **Registration error / edge fringes:** the pair's offset after alignment is 0.00 px (`data/stackcache/ahuna/change_pairs.csv`), and there is no dipole along all edges (`crops_series_f1.png`). The one-sided lobe pattern at craters is tied to the view direction, not to a shift of the whole frame.
- **Cosmic ray, hot pixel, compression, FC1 residual charge:** ruled out (four FC2 frames, two dates, four detector positions, the same compression as the "before" frames).
- **Mosaic or projection seam:** no mosaic is involved. A projection effect of the view geometry is in effect the explanation given above.
- **Real natural change** (fresh impact, slumping between 2016-07-05 and 07-07): not supported. A real change would stay visible in later frames from any direction. The XMO2 frames from October 2016 show the before state; the 2-minute pairs and the 2015 HAMO frames show the same darkening before any date of change.

## 5. What I could not check

- No frame at ≤ 40 m/px exists after 2016-07-30 that is viewed from the S or E under a similar Sun. That frame would settle it; the XMO2 check is at 140 m/px. The only later NE-viewed frame (FC21B0087045) misses the place by 12 lines.
- The optical mechanism is not proven. Candidates: parallax/occlusion inside a crater about 0.2 km wide that the 32 m DLR DTM does not resolve, the crater walls reflecting differently towards the viewer, or resampling tied to the about 30° different camera rotation of those orbits. The 2-minute pairs from Jan/Feb 2016, which have the same camera rotation as the other frames, point to the view direction rather than the rotation. **[INFERENCE]**
- The shadow-crater selection (threshold 0.6 × local median, 6–30 px) and the offset (+3 lines, −2 samples from the shadow centroid) were taken from this crater. They are descriptive, not preregistered.
- I did not rerun the Haulani practice set to see whether its passing items have the same viewing-direction pattern.
- The dossier's `verdict.txt` was left untouched, as the brief asks. A suggested entry would be `artifact_verdict: artifact: viewing-direction (parallax/photometric) effect at a small shadowed crater; dark state only in the four NE-viewed XMO1 frames`, or `lookalike_verdict: Parallax / projection on relief` from `docs/lookalikes.md`.

## Files

`analysis.py`, `raw_cutouts.py` (scripts); `decisive_viewing_direction.png` (deciding figure); `crops_series_f1.png` (projected crops and z-maps of all 19 LAMO/XMO1 frames); `raw_cutouts.png` / `.csv`; `frames_geometry.csv`; `series_f1.csv`; `crater_population.csv`; `rank_factor4.csv`; `covering_all.csv`; `passing_items.csv`; `pairs_blobs.csv`. Disk use of `~/et-study/tierA` is about 7 MB. `err.txt` / `out.txt` were already in the folder and are not mine.

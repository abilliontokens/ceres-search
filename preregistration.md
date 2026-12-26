# Pre-registration: Ceres search (Plan 26, main target Ahuna Mons)

**Draft 0.9, written 2026-12-26, not yet frozen.** The freeze is the commit tagged `prereg-freeze-v1` (plan Phase 4). Until then this file may change; after it, every change is a dated amendment in section 15.

This draft states the parameters as the code has them at commit `e2f505c` (plus the C1 validation result reported by the Claims agent), not as the plan wrote them. Where the two differ and an agent report or the lab notebook explains why, the difference is listed in section 12. Where no report explains it, it is listed under "Open before freeze" directly below. Decisions taken on 2026-12-26 after the first draft are written into the text; where the code does not follow them yet, the text says "code pending" and part A of the open list names the place. Plan: `D:/ET Plans/Plan-26-Ceres.md`. History: `docs/lab_notebook.md`, `docs/facts.md`.

## Open before freeze

File and line refer to commit `e2f505c` (plus `a3c3693` for `src/dryrun.py`). Owners are changing the code for part A; check each item against their commits before the tag.

### A. Decided 2026-12-26, code pending

1. **Frame stacks on Occator:** change and glint run on the Occator target; colour does not (`src/stack.py:739` already accepts the area).
2. **Review sets and limits: done in code** (commits `b728e5f`, `5298924`, `23681b2`; `src/sheets.py`, `REVIEW_SETS`, `LADDER`, `region_rows`). Counts confirmed by `sheets.py plan` (metadata only): Ahuna box 784 tiles + 160 fakes (10 per each of the 16 type-and-size combinations, ±30% split 5/5), 118 sheets; Occator crater box 400 + 64 (4 per combination, 2/2), 58 sheets; Ahuna region 3,262 non-overlapping tiles + 160 (10 per combination), 214 sheets. Section 10 gives the ladder. **Limits:** one-sided 95% Clopper-Pearson lower bound, computed only in `src/limits.py` (`size_limits`, tested): each type and size limited by its own fakes; "this size or larger" takes the lowest bound among that size and all larger ones (section 9). The merge writes them to `results/review/<set>_limits.csv` (`23681b2`). The two-sided intervals of `recall_table` (`src/sheets.py`) are descriptive only. Lights, heat and gamma: see B5.
3. **Tier wording: done in code** (`src/candidates.py`; section 10 follows its final wording). **Lights Tier A decided** (`b1fb47c`, AuditPower): the same DTM ground point in ≥ 2 frames both ≤ 60 m/px, or in ≥ 3 frames all ≤ 150 m/px with every pair matched; match radius k = 4 × the coarser frame's pixel; expected chance Tier A over the main frames 0.10. `MATCH["lights"]` now has `radius_px=4.0` (plus `height_km=2.0`, which applies only to sources without a DTM point, and those cannot reach Tier A). The heat match radius (2 VIR px of the coarser cube) may still be replaced by AuditPower.
4. **Reviewers: done in code** (`23681b2`). A = css/claude-opus-5-5, B = muse-code/muse-ember-1.1; a batch (one folder) with an invented or repeated ID is void and named by the merge, the reviewer's other batches stand; the void batch is redone by anthropic/claude-sonnet-5-6; adjudicator = anthropic/claude-sonnet-5-6, run as a different agent from any replacement reviewer.
5. **C1 verdict DTM: done in code** (commit `8199f31`). `c1` runs both DTMs; the DLR DTM decides, a HAMO disagreement makes C1 "inconclusive"; `--dtm` is gone.
6. **C2 controls keep the 40 km exclusion: closed.** Ahuna stayed closed during practice, and control windows that near would contain the mountain; it removes 1 crater, 393 controls remain (`src/claims.py`, commit `8199f31`).
7. **C2 D2 percentiles: done in code** (commit `8199f31`): `c2` reports the D2 percentiles of Ahuna's and Crater B's tiles against the 6,170 practice tiles.
8. **Radio image-route planet gate: closed** (commits `420c5f9`, `2f5f606`). The gate and the 20 placebo snapshots are coded; section 6.11 describes them. The gate is untested on images until the CASDA login exists.
9. **Dry run:** `src/dryrun.py` (Haulani, Ahuna-box route) passes if at least 10 of 20 planted 12 px blocks reach Tier B or better. Result (`results/practice/dryrun.json`) still to come.
10. **Practice data in main runs: done in code** (commit `456b7f3`). Lights and heat main runs process every frame and cube, keep practice items labelled and leave them out of the main numbers; hot pixels and heat thresholds still come from the practice run only.
11. **Occator closed area: closed.** The crater box lat 15 to 25, lon 235 to 245 is now the closed area for tiles (`src/tiles.py:35`), night-frame practice selection (`src/frames.py`, `select_night`), the light and heat practice masks (`src/lights.py`, `blind_mask` and `OCCATOR_CRATER`) and the C3 projection and chance control (`src/claims.py`, `cmd_c3`). `frames.occator_box()` (1° around the square) only picks the C3 frames. The practice night-frame set is unchanged by this: still 175 of 2,063 (checked on the server).
12. **Two more radio methods, never merged with the ASKAP image limits: done in code** (RadioExtra; `src/radio_public.py`, `docs/radio_access.md`; section 6.11; flux-scale correction commit `728bf99`): VLASS Quick Look through CADC (4 Ceres snapshots, gate passed on controls) and the RACS-mid1 per-observation catalogue for snapshot 2 only.

### B. Still open

1. **Haulani co-registration gate: passed, under the old rule.** 818 of 868 selected Haulani frames registered (94%), 818 of the 819 with enough overlap (`results/practice/stack_register_haulani.json`, written by `src/stack.py`), with the shift limit of 12 grid px and no correlation test. The rule has since changed (6.1, section 12 item 30); the Haulani count under the new rule is to be recorded with the final numbers.
2. **Frame-stack parameters not in the plan and not yet reported** (the Stack agent has not delivered its report). Each needs either a report or a decision:
   - frames are reduced by block means before change, glint and colour work: HAMO and XMO2 by 4, XMO6 by 2, LAMO, XMO1 and XMO7 by 1 (`src/stack.py:41-42`); every "px" in the change and glint rules is a reduced pixel;
   - change pairs: at most 3 later frames per earlier frame, the closest in geometry (`src/stack.py:48`, `:287`), and only pairs with the same reduction factor (`:288`);
   - change normalisation uses a robust 2nd-order polynomial in the pair's mean local incidence, local emission and phase, plus the linear differences of those three angles (`src/stack.py:219-244`); the plan says incidence, emission and phase of the later frame;
   - only the 50 strongest blobs of a pair get the third-frame check (`src/stack.py:276-278`); confirmation is a mean z ≥ 3 with the same sign over the 5 × 5 reduced px at the blob in a third frame of the same factor, ≥ 30 days after the earlier frame and within the geometry limits (`:51`, `:247-263`);
   - glints: one β per 256 × 256 reduced-px block, chosen from 0 to 0.04 per degree in 17 steps (`src/stack.py:55-56`, `:327-330`); a block needs ≥ 5 frames (`:310`, `:432`); the per-pixel noise has a floor at the block's median relative noise (`:331-337`, commit `56615a7`); blobs larger than 16 px are dropped (`:53`, `:343`); at most the 100 strongest excesses per frame get the raw-frame check (`:442-443`);
   - colour thresholds for the Ahuna box come from `results/practice/stack_colour_thresholds.json`, which does not exist yet (`src/stack.py:669-675`), so Haulani colour must run first.
3. **Two-panel sheets use clear-filter frames ≤ 40 m/px only** (`src/sheets.py`, `MAX_FRAME_M_PX`); the plan does not restrict the filter. Occator second panels (`23681b2`): a greedy cover by the index footprint model picks 20 clear frames ≤ 40 m/px (LAMO 14, XMO7 4, XMO1 2) that cover all 400 crater-box tiles; they come from the projected frames in `data/proj/occator` and `data/proj/occatorbox`, and tiles still without a projected frame get a black second panel and are counted. Practice trial of the format (`sheets.py trial --area haulani`): 24 Haulani tiles + 16 fakes (one per type and size), 5 sheets, second panels from clear LAMO frames of about 34 to 37 m/px (`data/review_keys/haulani_2panel.csv`); their Sun azimuths were 82 to 107° against 80 to 100° in the mosaic, the same one-direction lighting as at Ahuna (section 10). The dry run tests the format with reviewers.
4. **Lamp radiance area: closed** (commit `456b7f3`, AuditPower). The code uses (distance × IFOV)², the pixel's face-on area, which equals the plan's ground area × cos(emission).
5. **Lights, heat and gamma limits are not final.** The practice numbers were rerun after the audit fixes (`6d06f43`; section 7). But every recall measured so far is for a single detection: no fake has to pass the Tier A repeat rule, and the main run will hold thousands of single detections, so "zero Tier A" does not give these numbers. The limits must be for objects that would reach Tier A: steady lamps planted at one ground point in every frame that sees it (and the matching designs for heat and gamma). AuditPower is building this; until it exists the single-detection recall is description only and no lights, heat or gamma limit is quoted. A final pass of code against text follows.

## 1. Questions

- **Q1.** Is there an artificial-looking structure near Ahuna Mons? After the detector gate failed (section 12, item 1) the automated search is dropped; the Ahuna region (300 km) is reviewed by eye instead, every non-overlapping global tile in it. There is no global search.
- **Q2.** The same at full resolution in the Ahuna box (lat −17 to −3, lon 308 to 322 E), where every DLR tile is reviewed, and in the Occator crater box.
- **Q3.** Did anything appear, disappear or glint in the Ahuna box between 2015 and 2018?
- **Q4.** Three claims: is Ahuna Mons a pyramid (C1); is it an inverted copy of Crater B (C2); is the Occator "square" a geometric outlier (C3)?
- **Q5.** Is there a light on the night side, a hot spot in daylight or a gamma-ray point source?
- **Q6.** Was Ceres transmitting during a RACS or VAST snapshot?

## 2. What was seen before the freeze

- **Ahuna summit frame and DTM, read in Phase 0.** The Ahuna DLR DTM was read to find the summit (−10.332, 316.055, 1.7 km from the gazetteer centre). One LAMO frame containing the summit, FC21B0052858, was projected and co-registered to the DLR mosaic for the Phase 0 gate (shift 0.9 px, correlation 0.93). Frame counts and change-pair counts for the box come from the geometry index only. The Ahuna frames were projected and registered before the freeze (`cs-isisa`; only their registration numbers were read, next item); no change, glint, colour, detector or review output exists for the box.
- **Registration metadata of Ahuna and Occator frames.** The registration shifts and correlations of the projected Ahuna and Occator frames were read (numbers only, no images or pixel values) to set the registration rule (6.1, section 12 item 30): 40 XMO6 FC2 frames of Ahuna and 24 XMO7 frames of Occator share a steady pointing offset of about 0.5 km and match the mosaic at r = 0.75 to 0.92; true failures correlate under 0.1. Final count for Ahuna under the new rule: 693 of 791 projected frames accepted, 693 of the 696 with enough overlap.
- **Gamma fit quality on LAMO and XMO1.** The background model was checked on the main phases LAMO (CSL) and XMO1 (CXL) by χ²/dof alone (plain model 4.3 and 45, final model 1.38 and 1.35). No positions, maps or source output were produced for them.
- **The Occator square was looked at.** The owner asked for the blurred parts of PIA21925 to be repaired. Seen: the square in PIA21925, in the 32 m DLR mosaic, and in three close-up frames, among them FC21B0095309 (2018-07-06, 5.4 m/px) and FC21B0096166 (2018-07-13, 7.7 m/px). The four-sided bright patch is present in both of those frames; the bright strip along its lower side in the published figure lies on a 35 m fill strip and is absent from both. The two frames have nearly the same Sun angle. Its position and size (20.0788 N, 242.0421 E, about 470 m, `docs/occator_square.csv`) were measured from this. The C3 rules were already in the plan and were not changed because of it, except where section 12 says so. No C3 number has been computed. Because the square's appearance is known, C3 is not a blind test; its verdict rests on fixed numerical rules and a chance control.
- **Global tiles, image level only.** The table of all 139,074 global tiles (positions, missing fraction) was built and the polar mosaics were correlated with the equatorial one (r = 0.94 and 0.93). Scores exist only for practice tiles.
- **Radio, metadata only.** The 11 RACS/VAST and 4 VLASS Ceres snapshots (times, positions, distances) were found with ObsCore, CADC TAP and Horizons. Every measurement so far was at control bodies; **Ceres' position was not measured** in any route. SB51199's completeness was measured from other sources in that field, not at Ceres.
- **Practice false alarms** (311 light sources, 109 heat pixels) were counted, not examined as candidates.

## 3. Study areas and exclusions

Coordinates are planetocentric, east-positive, 0 to 360°, Ceres sphere 470 km (`src/pds.py:21`).

| Area | Definition in code | Status |
|---|---|---|
| Ahuna box | lat −17.0 to −3.0, lon 308.0 to 322.0 E (`src/frames.py:18`) | main target; 784 DLR tiles of 128 px at 32 m/px |
| Ahuna region | ≤ 300 km great-circle distance from the gazetteer centre −10.4778, 316.1996, outside the box (`src/frames.py:22-24`, `src/tiles.py:50-57`) | main; 3,262 non-overlapping global tiles (256 px, 35 m/px: every other row and every other centre of the 128 px grid, tiles over half missing dropped) reviewed by eye |
| Global | all tiles not in the areas above or below | not searched for structures; practice tiles used to rank C2 and C3 tiles by D2 |
| Occator target, tiles | crater box lat 15 to 25, lon 235 to 245 (`src/tiles.py:35`); 400 DLR tiles | main; all 400 reviewed, two panels |
| Occator target, frames | 1° box around the square (`src/frames.py:71-77`), ≤ 200 m/px, at most 1,000 frames, finest first | C3 frame test; change and glint |
| Crater B | database crater nearest −8.47, 315.30 (D = 19 km) | C2 |
| Practice | section 5 | open |

Closed to practice (masked or skipped): the Ahuna box, the Ahuna region and the Occator crater box (lat 15 to 25, lon 235 to 245) in every module (Open A11, closed). VIR practice skips every cube that touches the Ahuna box.

## 4. Data used

- Global LAMO clear mosaics (equatorial 35 m/px, two polar), HAMO global DTM (137 m/px), DLR LAMO DTMs and mosaics for Ahuna, Haulani, Ikapati and Occator (32 m/px), crater database (Zeilnhofer & Barlow 2020), gazetteer.
- Framing Camera L1B frames ≤ 200 m/px: **792 in the Ahuna box** (HAMO, LAMO, XMO1, XMO2, XMO6 FC2 and FC1) and 868 in the Haulani box (HAMO, LAMO, XMO1), after removing index duplicates and repairing frames that straddle longitude 0 (`src/frames.py:38-50`). Occator: frames overlapping the 1° box, all Ceres phases.
- Night frames: section 6.8, 2,063 frames.
- VIR IR L1B cubes from DWNCHVIR_I1B, DWNCLVIR_I1B, DWNC6VIR_I1B, DWNC7VIR_I1B (`src/vir_heat.py:38`), about 1,538 cubes in the main run.
- GRaND L1B BGO spectra and EPG geometry; the thermal + epithermal neutron count map.
- RACS and VAST images and catalogues through CASDA; JPL Horizons.

## 5. Practice split

| Stream | Practice set | Count |
|---|---|---|
| Global tiles | `int(sha256("ceres-search-2026-12-26:" + tile_id), 16) % 20 == 0`, global area only (`src/frames.py:13`, `:34-35`, `src/tiles.py:60-61`) | 6,170 of 139,074 |
| Regional tiles | DLR Haulani (lat −3 to 17, lon 0 to 20) and Ikapati (lat 22 to 44, lon 32 to 54) | Haulani 1,600 |
| Frames | the Haulani box | 868 |
| Night frames | `hash_mod(product, 10) == 0`, not overlapping the Ahuna box or the Occator crater box (`src/frames.py`, `select_night`); Ahuna-region and Occator-crater pixels masked (`src/lights.py`, `blind_mask`) | 175 of 2,063 |
| VIR cubes | cubes over the Haulani or Ikapati box, none touching the Ahuna box; closed pixels masked | 111 |
| Gamma | the HAMO phase (CSH) | 11,126 rows |
| C1 | synthetic shapes with noise from the Haulani DLR DTM | section 7 |
| C2 | the 393 control craters (Ahuna and Crater B never opened) | 393 |
| C3 | Haulani frames, a pseudo-square at 5.0 N, 11.5 E | 215 frames |
| Reviewers | two rounds of 240 practice items each | section 7 |
| Radio | ASKAP: Saturn, Mars, Vesta, Pallas, Hygiea snapshots; VLASS: 4 Saturn, 4 Mars, 4 Uranus, 3 Neptune, 3 Vesta, 1 Hygiea; RACS-mid1 catalogue: 1 Saturn, 2 Mars, 2 Pallas, 2 Hygiea | ASKAP 18, 12, 17, 14, 10; VLASS 19; RACS-mid1 7 |

Every main path refuses to run without `--open-main`. Practice items that a main run also processes are labelled as practice and left out of main counts, limits and thresholds (commit `456b7f3`).

## 6. Parameters as coded

### 6.1 Frame mapping and registration (`src/isis_map.py`, `src/geometry.py`)

- dawnfc2isis → spiceinit (web SPICE, the area's DLR DTM as shape; the HAMO global DTM when cam2map fails because the frame centre is off the regional DEM) → cam2map onto the DLR grid of the area, window = footprint box plus 0.25°.
- Stored: radiance rounded to 12 significant bits (`save`, `:172-180`), line0, samp0, shift, residual, correlation. Angles are not stored.
- Registration (`register`; acceptance in `verdict`, `src/isis_map.py`, also used by `src/claims.py`): frames coarser than the grid are block-meaned by f = min(int(scale), 4); the reference is blurred by 0.5 × scale when scale > 1.2; both high-passed with σ = 8 × max(1, scale); `phase_cross_correlation` upsample 10, up to 3 iterations until the remaining shift is under 0.15 px. A frame is accepted if its correlation with the DLR mosaic is ≥ 0.4 (`MIN_CORR`), the shift is ≤ 25 grid px, 800 m (`MAX_SHIFT`), and the residual is ≤ 1 grid px (commit `cab3358`; before: shift ≤ 12 px, no correlation test).
- Angles (phase, emission, incidence, local emission, local incidence) are computed per map pixel from the DLR DTM normals, the index's sub-solar point (Sun at infinity) and the index's sub-spacecraft point and distance (`src/geometry.py`). Checked against ISIS phocube (lab notebook): LAMO FC21B0052858 rms 0.73° (local incidence), 0.79° (local emission), 0.22% of pixels on the other side of the 80° mask; HAMO FC21B0042810 rms 1.58° and 1.68°.

### 6.2 Tiles (`src/tiles.py`)

- Global: 256 px at 35 m/px true scale, centres every 128 px; |lat| ≤ 60 from the equirectangular mosaic resampled by 1/cos(lat), |lat| > 60 from the stereographic mosaics, rotated north up. Tile ID `f"{lat:+07.3f}_{lon:07.3f}"`.
- Regional: non-overlapping 128 px windows of the DLR mosaics (Ahuna box 28 × 28 = 784).
- Sun azimuth per tile: best correlation of the high-passed tile (64 × 64, high-pass σ 8) with Lambert hillshades of the DTM, azimuth 0 to 350 in 10° steps. Sun elevation: 90 − median LAMO clear-frame incidence at the tile's latitude, clipped to 10 to 45° (`mosaic_sun_el`, `:260-264`). Correlation < 0.2: circular median azimuth and median elevation of the 8 nearest good tiles.

### 6.3 Detectors (`src/detect.py`, `src/run_structures.py`)

The detectors failed their gate (section 7) and pick nothing for review. D2 is kept only to rank the Occator square's tile (C3) and Ahuna's and Crater B's tiles (C2, description only) against the 6,170 practice tiles. As coded:
- **D1:** DINOv2-small (`facebook/dinov2-small`), tile resized to 224, 1 to 99% stretch, ImageNet normalisation; 256 patch tokens → PCA to 64 dimensions fitted on 512 tiles spread over the bank sample; FAISS IVFFlat, nlist = min(4096, patches/40), nprobe 16, k = 32; patch score = mean distance to the 5 nearest bank patches more than 20 km away among the 32, or the 32nd distance if none is; tile score = max patch score. Main global bank: patches from 20,000 random global tiles, kept with probability 2,000,000 / total; regional bank: the same tiles cut into four 128 px subtiles. Random state 26.
- **D2:** Canny σ 1.5, quantile thresholds 0.80 / 0.95; probabilistic Hough threshold 10, line_length 6, line_gap 1, rng 0; only the 300 longest segments; seam filter for segments ≥ 60 px (side means differ by > 5% with along-line std < 1%); right-angle pairs: ends ≤ 2 px apart, 90 ± 4°; parallel pairs: ≤ 3°, gap 2 to 12 px, overlap ≥ 50%, both ≥ 8 px; pairs with one segment within ±10° of the Sun azimuth and the other within ±10° of perpendicular are skipped. Score = (n_right + n_parallel) / sqrt(1 + n_segments).
- **D3:** scale-normalised LoG at σ 1, 1.5, 2, 3 px; z = (response − median) / (1.4826 × MAD) over valid, non-flat pixels (5 × 5 max ≠ min); score = max |z|; 0 if fewer than 100 valid pixels.
- **z-scores:** per 10° latitude band, median and 1.4826 × MAD of the area's own real tiles (all tiles if the band has < 20). Review cut: the z of the Nth-ranked real tile.

### 6.4 Fakes (`src/fakes.py`)

Random position in the central half, random rotation, both from sha256(tile_id | combination). Shape pixels set to local median (48 px box) × (1 + contrast); glints × factor. Shadow: footprint swept away from the Sun by h / tan(max(elevation, 10°)), ground × 0.25. Blur: Gaussian σ 0.6 px. Missing pixels stay missing.

| Type | Sizes (px) | Contrast | Height |
|---|---|---|---|
| Block, aspect 1:1 and 2:1 | 2, 3, 4, 6, 8, 12, 16 | ±15, ±30, ±50% | 0.5 × long side × pixel size |
| Pad | diameter 3, 5, 8, 12 | ±30, ±50% | none |
| Road | width 1, 2; length 20, 60, 150 | ±15, ±30% | none |
| Grid | 3 × 3 and 5 × 5 blocks of 2 px, spacing 4 | ±30, ±50% | 35 m |
| L-shape | arms 6, 12, width 2 | ±30% | 35 m |
| Glint | 1 | 3×, 10× | none |

Injection draws fresh base tiles (missing fraction < 10%) for each combination; per combination 20 practice, 10 Haulani or Ikapati, 20 Ahuna, 20 Occator tiles (`src/run_structures.py:49-50`).

### 6.5 Review (`src/sheets.py`, `docs/review_rubric.md` version 2.1)

- Sheets: single-panel sets (Ahuna region) hold 16 tiles as 4 × 4 panels of 256 px. Two-panel sets (Ahuna box, Occator crater box) hold 8 tiles, each as the DLR mosaic beside the single clear-filter frame ≤ 40 m/px covering ≥ 90% of the tile whose Sun azimuth differs most from the mosaic's (black where none exists; `MAX_FRAME_M_PX`, `frame_crops`). 1 to 99% stretch, north up, 1 km bar, random 6-character ID from an alphabet without 0, O, 1, I, no scores. Each sheet also as four enlarged quarters. Shuffled with `secrets`. A fake is drawn on a copy of a tile that is also shown untouched; the two are at least 2 sheets apart (`TWIN_GAP`). In two-panel sets fakes go on tiles that have a qualifying frame, drawn in both panels at the same ground point with each panel's own Sun. The key (ID → tile or fake, both panels' Sun, the frame used, the fake's place) goes to `data/review_keys/`, never next to the sheets.
- Rubric version 2.1 (version 2 plus a section on sheets with two pictures per tile; the classes are unchanged): one sheet at a time; `artificial-looking` needs a describable shape ≥ 3 original pixels across of one of four kinds (straight sides meeting at corners; a regular pattern; an even-shaded disk or patch with a clean edge that ignores the light; a straight line of constant width across different ground). Classes and confidence 1 to 3 as in the rubric.
- Merge: each reviewer may work in several batches (`--reviews A=folder+folder,B=...`). A batch (one folder) with an invented or repeated ID is void and named; the reviewer's other batches stand (`23681b2`). The merge writes fake recall per type and size, per reviewer and for both together, with two-sided 95% Clopper-Pearson intervals for description, and the limits from `limits.size_limits` to `results/review/<set>_limits.csv` (section 9). Tiles flagged by one reviewer only are listed.
- Main review: reviewer A = css/claude-opus-5-5, reviewer B = muse-code/muse-ember-1.1, each seeing only the sheets and the rubric. These are AI models, not people; two different models reduce shared errors but cannot rule them out. A void batch is redone by anthropic/claude-sonnet-5-6. The adjudicator is anthropic/claude-sonnet-5-6, run as a different agent from any replacement reviewer.
- **Candidate rule: both reviewers label the tile `artificial-looking`.** Tiles flagged (`artificial-looking` or `unclear`) by one reviewer only, or `unclear` by both, are listed in the cut-flow as "one reviewer only" and are never candidates.

### 6.6 Frame stacks (`src/stack.py`)

As coded; Open B2 lists what still needs a report. Areas: Ahuna box (change, glint, colour) and Occator target (change and glint, not colour).
- **Change:** clear filter; registration residual ≤ 0.5 grid px; pairs ≥ 30 days apart, |Δ incidence|, |Δ emission|, |Δ phase| ≤ 10°, resolution ratio ≤ 1.3; local incidence > 80° masked; log ratio normalised by the robust polynomial of Open B2 (4 rounds of 3σ clipping); blobs with |z| ≥ 6 covering ≥ 4 reduced px; third-frame confirmation as in Open B2. Status per blob: confirmed, refuted, no third frame, not checked.
- **Glints:** clear filter; per pixel amplitude × Lommel-Seeliger (μ0 / (μ + μ0)) × exp(−β × phase), amplitude by median; local incidence ≤ 80°, μ > 0.1, ≥ 5 valid frames; excess z ≥ 8; then the point-source rule of 6.8 at the brightest raw-frame pixel within 2 px of the ground point (located with campt on the regional DTM, the registration shift undone).
- **Colour:** sets XMO1, XMO6, HAMO; per-filter median images of F2, F4 to F8 divided by F3; log ratios; Mahalanobis distance from the median with covariance from values clipped at 0.5 / 99.5%; threshold per set = the Haulani 99.99th percentile; clusters ≥ 4 reduced px.
- **Height from shadow:** h = L × s × tan(e); a 3-D object needs every height within 30% of the median of ≥ 2 heights.
- **Sensitivity:** planted squares of 2, 3, 4, 6, 8, 12 px at −30, −15, +15, +30, +50% into up to 8 pairs per factor; glints of 1.5, 2, 3, 10 × local level (σ 0.6 px) into stacks and raw frames.

### 6.7 Claims

Section 11 gives C1 to C3 in full.

### 6.8 Night lights (`src/lights.py`)

- **Frames** (`src/frames.py:98-113`): sphere-model incidence > 100° at the centre or any footprint corner, centre emission < 80°, ≤ 1,000 m/px. 2,063 frames; 175 practice; the main run uses the other 1,888. The hot-pixel map is the only thing the main run takes from practice frames.
- **Geometry:** dawnfc2isis, spiceinit (web, ellipsoid), phocube per pixel (emission, incidence, latitude, longitude, pixel resolution).
- **Night mask:** incidence > 100°, emission < 80°, ≥ 20 px from the limb; a frame needs ≥ 200 night pixels.
- **Noise:** σ = 1.4826 × MAD over the mask of (image − 9 × 9 median).
- **Source, smear under 2 px:** 3 × 3 local maximum ≥ 5σ above the 9 × 9 median; circular Gaussian fit on 7 × 7 with FWHM 0.8 to 3.0 px; centre ≤ 70% of the 3 × 3 sum; flux = 3 × 3 sum / (the share of a centred source in the 3 × 3 for the filter's PSF). On dark frames σ comes out at exactly 1.48 DN because the data are whole DN (read noise 1.14 DN), so the 5σ cut is really about 6.5σ: conservative.
- **Smear:** computed when exposure × 0.35 km/s / pixel size ≥ 2 px: the motion of a fixed ground point from exposure start to exposure end (commit `456b7f3`). The old code took mid-exposure to mid-exposure plus 5 s; on FC21B0072928 the star trails and the corrected vector run at 26.3 to 26.6°, the old one at 0.4°; trail lengths on FC21B0072927 (about 17 px), FC21B0084885 and FC21B0084894 (about 14 px) agree with SPICE. If ≥ 2 px: matched filter with the PSF drawn along the track, z ≥ 5 and a 5 × 5 local maximum, and light along the whole track (mean > 0; each of 4 parts, or 2 if shorter than 4 px, > 0.3 × mean; mean without the 2 brightest samples > 0.4 × mean; lines 3 px to either side < 0.5 × mean). One smear vector per frame.
- **Ground points:** every source is located on the HAMO DTM by ray trace (`lat_dtm`, `lon_dtm`); it agrees with ISIS phocube run on the same DTM to 6 m median and 24 m at p95. ISIS on the 482 × 482 × 446 km ellipsoid put night sources 1.7 km (median) and 6.6 km (p95) from the terrain point. Repeats are matched on the DTM points.
- **Night side (decided):** a source counts only if a shadow ray from its DTM ground point to the sub-solar point over the HAMO DTM is blocked **and** the local incidence on the HAMO DTM at that point, box-smoothed over the frame's pixel, is > 100° (plan 3.8). The 10° margin beyond the terminator is kept because nearby slopes can still be sunlit and light the ground indirectly. Planted lamps and the night area counted for limits go through the same cuts. No practice source was on sunlit terrain. (`cut_lights`, `src/candidates.py`.)
- **Hot pixels:** detector positions ≥ 5σ in ≥ 3 practice frames, per camera (FC1 1, FC2 71); sources within 1 px are dropped. The main run uses the practice hot-pixel map. A hot pixel seen in only 2 frames is caught at matching: two sources of the same camera within 3 detector px are not a repeat (two practice XMO7 frames 19 s apart both showed one at detector (1000, 978), 1.57 km apart on the ground).
- **Power:** P = flux / L(1 W), with L = P / (2π) / (distance × IFOV)² / filter width in nm. ISIS pixel resolution is slant distance × IFOV (50.39 m on FC21B0071946, not the oblique 129.8 m), so this equals the plan's P / (2π) / (ground area × cos(emission)); a test checks it from first principles. Widths F1 371, F2 43, F3 44, F4 45, F5 86, F6 36, F7 42, F8 40 nm. PSF per filter: pixel-integrated Gaussian with σ = (80% encircled-energy diameter) / (2 × 1.794), diameters F1 to F8 1.4, 0.9, 1.2, 1.0, 1.2, 0.9, 1.1, 2.2 px (Schröder et al. 2017). The same paper reports point-source flux varying up to 2× with sub-pixel position; this is not modelled, so lamp powers carry up to a 2× uncertainty (on top of the spectral 2× of section 12, item 5).
- **Fakes:** 1, 3, 10, 30, 100, 300, 1,000, 3,000, 10,000 W into 2π sr, drawn with the frame filter's PSF (not the structure fakes' 0.6 px blur); 10 per power per practice frame, 1 per power per main frame, at random night pixels at least 4 px inside the mask; found if a source is detected within 3 px in a crop of half-width 15 px plus half the smear. Recall is reported by filter, resolution class (< 50, 50 to 150, 150 to 400, > 400 m/px), exposure and smear. These are single-detection recalls (Open B5). If the published PSF diameters already include the pixel, recall is lower still: in a noise-only test, high-S/N acceptance drops to at most 46%.
- **Repeats (Tier A):** two sources match when their DTM ground points are within 4 × the coarser frame's pixel and, for one camera, their detector positions are ≥ 3 px apart. Position errors of two frames differ by 1.52 px at the median, 3.53 px at p99, 4.29 px at p99.9 and 5.6 px at most (334,153 pairs of Haulani frames). Tier A needs the point in ≥ 2 frames both ≤ 60 m/px or ≥ 3 frames all ≤ 150 m/px (section 10).

### 6.9 Heat (`src/vir_heat.py`)

- Geometry: dawnvir2isis, spiceinit with local Dawn kernels fetched as needed and the HAMO DTM as shape, phocube (emission, local incidence, latitude, longitude, pixel resolution).
- Radiance: median of the bands 4.90 to 5.00 µm (more than half valid); brightness temperature for emissivity 0.9 by inverting the band-averaged Planck function.
- Usable pixels: radiance > 0, local incidence ≤ 70°; a cube needs ≥ 200. Pixels saturated at 5 µm (label code −32767), which the old code dropped silently so a very hot spot was invisible, are now listed separately as candidates' evidence; practice shows none, but the practice cubes were not re-read after this fix.
- Per cube: T_b = a + b × cos(local incidence)^(1/4), 5 rounds of 3σ clipping; ΔT = residual.
- Thresholds fixed from practice: **17.08 K** (99.99th percentile) and **20.56 K** (99.999th). Flag: ≥ 2 touching pixels (8-connected) above 17.08 K, or one above 20.56 K.
- Fakes: added radiance = f × 0.9 × (B(T_hot) − B(T_b)) for T_hot 300, 400, 600, 1,000 K and f = 10⁻⁶ to 10⁻¹ in half-decade steps, placed in every usable pixel in turn; found by the same flag rule against the neighbours. Hot area = f × median pixel area (resolution² / cos(emission)). All of a fake's light lands in one VIR pixel; VIR's spatial response is not known, so area limits may be optimistic by about 2 to 4× for spots on pixel corners.
- Reflected sunlight near 5 µm is estimated from 1.9 to 2.1 µm (practice median 10%, worst cube 16%) and not subtracted.
- Ahuna box: median ΔT per 1/16° cell.
- The 111 practice cubes are processed in the main run but labelled as practice and left out of the main flags, limits and counts; the thresholds stay those of practice (commit `456b7f3`).

### 6.10 Gamma (`src/gamma.py`)

- Counts in L1B channels 56 to 303 (0.5 to 2.7 MeV at 8.9 keV per channel) per BGOC row, joined to EPG on SCLK.
- Row cuts: live time missing or < 0.75 × the phase median; triples rate ≤ 0; instrument not configured; triples more than 6 robust σ from the 1-day running median.
- Model: counts ~ Poisson(live × (exp(Xβ) + a × m_s(t))). X: constant; solid angle of Ceres from DIST; triples rate / median − 1 (inside the exponential); spherical harmonics of degree 1 to 4 of the sub-spacecraft point; a quadratic in the direction to Ceres in the instrument frame (u, v, w − 1, u², v², uv, uw, vw); a linear time term with hinges every 2 days; a level for each non-majority instrument setting.
- Template: m_s = (385 km / range to point s)² while s is above the spacecraft's horizon, else 0; a in counts/s at 385 km overhead, a ≥ 0.
- Scan: 2° cell-centred grid, score statistic TS = U² / I (background profiled), U > 0. Threshold: 99th percentile of the maximum TS over 200 shuffles that roll counts and instrument terms against the geometry by ≥ 1 day (seed 20261226). Main: LAMO (CSL) and XMO1 (CXL) together, threshold recomputed on them. Candidates: peaks above threshold at least 20° apart, refitted exactly, with σ per phase.
- Fixed test at Ahuna (gazetteer centre): exact TS ≥ 9. Neutron map at Ahuna: residual against a degree-4 fit (description only).
- Fakes: 200 Poisson point sources at each of 1, 2, 3, 4, 5, 7, 10 × the typical σ of a, at uniformly random places; a fake counts as recovered only if the scan's peak is above threshold and within 20° of it (commit `456b7f3`).
- No effective area exists (`docs/facts.md` (b)), so limits are in counts/s at 385 km.

### 6.11 Radio (`src/radio.py`, `src/radio_public.py`)

- **Snapshots:** RACS and VAST restored Taylor-0 images (not iqr, cres, weights) whose centre is within 3.0° of the body's geocentric Horizons position at mid-observation; times from the beam00 visibilities, for RACS-low1 from the DR1 catalogue's start time plus 15 min; bandwidth from the visibilities. 11 Ceres snapshots (`results/radio_snapshots.csv`, the plan's table; SB10469 observed 04:07 to 04:22 UTC). Re-run at execution for newer VAST epochs.
- **Image route (needs CASDA login):** full snapshot image; peak within one beam (BMAJ) of Ceres' straight-line track over the scan; rms = 1.4826 × MAD in the 2 to 6 arcmin annulus; dropped if sqrt(weight at Ceres / weight at the field centre) < 0.5. S_lim = 5 × rms; transmitter flux = S_lim − thermal, thermal = 2kT_bΩ/λ² with T_b = 180 K and Ω = π(470 km / distance)²; EIRP_lim = 4π d² × flux × B, B from the image header, else the visibility bandwidth (288 MHz low, high and VAST; 144 MHz mid). Reference epochs: every other image centred within 2.0°, 0.25° cutouts at Ceres' position. Random positions: 200 at Ceres' distance from the field centre (fraction ≥ 5σ).
- **Image-route planet gate** (`measure`, `src/radio.py:517-580`): Saturn and Mars snapshots are ranked by predicted disk S/N (T_b 200 K, used only for ranking) against the typical survey rms, 0.25 mJy for the low band and VAST, 0.2 mJy for mid and high (`TYPICAL_RMS_MJY`, `:50`). The two highest-ranked usable snapshots of each planet are measured; a snapshot dropped by the sensitivity rule is replaced by the next in rank. The gate passes if at least 3 of these 4 are ≥ 10σ within one beam. **If the gate fails, Ceres is not measured at all** and no image limit is written.
- **Placebo asteroids:** 20 snapshots chosen by the salted hash rule (4 Vesta and 2 Pallas first, then 14 more from Vesta, Pallas and Hygiea in hash order), listed in `results/radio_placebos.csv`: 10 Vesta, 5 Pallas, 5 Hygiea. They are measured after the planets, whether or not the gate passes.
- **Catalogue route (separate and weaker; outputs named `catalogue_*`, never merged with image limits):** only single-observation component tables (anonymous VAST DR1); RACS mosaic catalogues and HiPS maps are not used. Gate: every Saturn or Mars snapshot in these tables with predicted S/N ≥ 10 detected at ≥ 10σ within one beam, at least three such snapshots. Completeness per SBID from isolated point sources (1 arcmin, total/peak < 1.3) seen in at least half of the field's other epochs, within 0.35° of Ceres' distance from the field centre; limit = k90 × local rms, k90 the lowest flux/rms bin edge from which every bin with ≥ 10 sources is ≥ 90% complete; thermal flux subtracted. A component ≥ 5 × rms within one beam of the track is reported as a detection, not a limit. Only SB51199 qualifies (k90 = 6).
- **VLASS route (third method, separate; `src/radio_public.py`, outputs `radio_vlass_*`, never merged with the ASKAP image or catalogue limits).** VLASS Quick Look images (3.0 GHz, 2.07 GHz band, about 2.5″ beam) read anonymously from CADC (TAP `ws.cadc-ccda.hia-iha.nrc-cnrc.gc.ca/argus`, SODA cutouts). Snapshot: an image whose polygon contains Ceres' geocentric position at the middle of the image's time window (CADC time bounds, or DATE-OBS to DATE-END from the header where CADC has none); one image per group of overlapping images of one epoch, since they share visibilities. 4 Ceres snapshots (`results/radio_vlass_snapshots.csv`):

  | # | Epoch | Mid (UTC) | Distance (AU) | Window | Thermal model, 180 K |
  |---|---|---|---|---|---|
  | V1 | 2.1 | 2020-10-25 01:59 | 2.405 | 30.7 min | 0.27 mJy |
  | V2 | 2.2 | 2021-11-12 11:16 | 1.803 | 32.2 min | 0.48 mJy |
  | V3 | 4.1 | 2025-10-09 08:16 | 1.966 | 36.6 min | 0.40 mJy |
  | V4 | 4.1 | 2025-12-14 03:40 | 2.538 | 28.9 min (header times) | 0.24 mJy |

  The search is re-run at execution (`vlass-search`) for new epochs; epoch 4.2 is not yet at CADC. Measurement follows the plan 3.11 rules on cutouts of radius 0.11°: peak within one beam (BMAJ) of Ceres' track over the window, with positions **seen from the VLA site** (Horizons `CENTER='-5@399'`; Ceres' parallax is 2.5 to 3.4″, about one beam; snapshot finding stays geocentric); rms = 1.4826 × MAD in the 2 to 6′ annulus; dropped if the noise-map median at the image centre over that at Ceres is below 0.5 (VLASS is observed on the fly, so sensitivity does not fall towards image edges); reference epochs = every other VLASS image of the position that does not share the snapshot's data, measured at the fixed mid position; chance rate = the fraction of 200 copies of the track shifted 1.5 to 5′ whose peak reaches 5 × rms. **Flux scale:** epoch 1 Quick Look images read peak brightness about 15% low and integrated flux about 10% low, with about 8% scatter, from more than 50 VLA calibrators (Lacy et al. 2019, as quoted in Gordon et al. 2021, arXiv:2102.11753, section 3.2; Gordon's own fit gives S_VLASS = 0.87 S_3GHz). No figure was found for epochs 2.1 to 4.1, so the same factor is assumed there; VLASS Memo 13 could not be opened. S_lim = 5 × rms / 0.85 (`s_lim_raw_mjy` = 5 × rms, `s_lim_mjy` corrected); transmitter flux = S_lim − thermal (180 K); EIRP_lim = 4π d² × flux × B with B = 2.07 GHz from the header, from the corrected S_lim (`eirp_lim_w`). Ceres limits are written only if the planet gate below passes (commit `728bf99`). Gordon et al. call Quick Look fluxes below 3 mJy/beam often unreliable, and these limits are about 0.9 mJy, so the VLASS limit is stated with that caveat and is never merged with other radio limits.
  - **Gate** (plan 3.11, on VLASS): the two Saturn and two Mars snapshots with the highest expected S/N at ≥ 10σ within one beam, at least 3 of 4. **Passed 4 of 4** before the freeze; all 15 planet snapshots (Saturn 4, Mars 4, Uranus 4, Neptune 3) were found at 20 to 77σ, 0.6 to 1.8 times a 200 K disk estimate. Placebos: 0 of 4 (Vesta 3, Hygiea 1) at ≥ 5σ, highest 3.4σ. Reference epochs: 52 measurements, highest 3.2σ, so the rule "< 3σ in every reference epoch" failed by chance once in 52. Chance rate at shifted positions: at most 3% (median 0); control rms median 0.152 mJy/beam (0.121 to 0.225).
  - **Expected chance detections:** with 4 snapshots and a chance rate of at most 3% per snapshot, at most 0.12 chance peaks ≥ 5σ at Ceres are expected, before the reference-epoch condition.
  - **Ceres' thermal glow** (0.24 to 0.48 mJy at 180 K, 1.6 to 3.1σ at the control rms) is reported as a descriptive number only. It is not a positive control: the plan's 0.6 mJy at 1.6 AU does not occur (closest snapshot 1.80 AU).
  - Projection from the control rms, not measured at Ceres: S_lim about 0.9 mJy (5 × 0.152 / 0.85); EIRP limits about 5 × 10³ to 2 × 10⁴ W over 2 to 4 GHz before the 0.85 correction, about 18% higher after it.
- **RACS-mid1 per-observation catalogue (fourth method, separate and weaker; `radio_public.py racsmid`).** The CSIRO time-domain component table (collection 60982, 1.82 GB, components from tile images without mosaicking, one row per observation) covers Ceres snapshot 2 only (SB21383, 1367.5 MHz, 3.47 AU, 0.94° from the field centre). Found = a component within one PSF major axis of the track; noise = median component noise within 15′. Controls: Saturn and 2 Mars snapshots found at 25 to 89σ; 0 of 4 Pallas and Hygiea placebos had a component on their track. A completeness limit needs sources seen in other observations near Ceres' offset; at 0.94° there may be too few, so this check **may give a detection but no limit**. A detection here is at most Tier B.
- **LoTSS DR3 dropped:** field P144+22 (2017-12-14) held Ceres 2.3° from its centre at 1.91 AU, where the sensitivity is about 0.40 of peak (simple beam model, not from LOFAR documents), below the half-sensitivity rule. No other public, anonymous, single-epoch survey checked contained Ceres (`docs/radio_access.md`).
- **Detection rule in every radio method:** ≥ 5σ at Ceres and < 3σ in every reference epoch (at least one), reported next to the number of chance detections expected.

## 7. Phase 3 gate results (practice or synthetic data)

| Gate (plan) | Result | Pass |
|---|---|---|
| ≥ 90% of Haulani frames co-register within 1 px | 818 of 868 selected frames (94%), 818 of 819 with enough overlap; under the old rule (shift ≤ 12 px, no correlation test) | yes |
| Detector recall ≥ 50% for 12 px blocks at ±30% | 3.7% global practice, 2.5% Haulani (top 0.22% per detector) | **failed** |
| Reviewers ≥ 80% of fakes ≥ 8 px, ≤ 2% of random tiles | round 1: 72.5% / 1.25% and 83.8% / 2.5%; round 2: 63.8% / 2.5% and 72.5% / 1.9% | **failed twice**; fallback applies |
| C1 ≥ 90% of pyramids, ≤ 10% of domes | validation 97/100 and 0/100 (after tuning, section 12) | yes |
| C2 S = 1.0 for a crater against its inverted copy | 1.00; white noise < 0.2 | yes |
| Lights ≥ 50% recall at some power | 63% at 1 kW over all frames | yes |
| Heat ≥ 50% recall at some area | e.g. 400 K, 90 m² in LAMO cubes | yes |
| Gamma χ²/dof ≤ 1.5 on HAMO | 1.31 | yes |
| Radio planets ≥ 10σ in ≥ 3 of 4 image snapshots | ASKAP image route: coded, not run (no CASDA login). VLASS: 4 of 4 (all 15 planet snapshots at 20 to 77σ). ASKAP catalogue route: 5 of 5 bright Saturn snapshots at 53 to 93σ. RACS-mid1 catalogue: 3 of 3 at 25 to 89σ | VLASS yes; ASKAP images open |
| End-to-end dry run | box route in `src/dryrun.py`; pass if ≥ 10 of 20 planted 12 px blocks reach Tier B or better; no result yet | open |

Practice reviewer rounds (all reviewers AI agents; R2 discarded for inventing 144 rows):

| Round | Reviewer | Fakes ≥ 8 px found | Random real tiles flagged |
|---|---|---|---|
| 1 | R1 | 58/80 (72.5%) | 1/80 (1.25%) |
| 1 | R3 | 67/80 (83.8%) | 2/80 (2.5%) |
| 2 (rubric v2, new tiles) | R4 | 51/80 (63.8%) | 4/160 (2.5%) |
| 2 (rubric v2, new tiles) | R5 | 58/80 (72.5%) | 3/160 (1.9%) |

Both agreeing: 55/80 fakes and 0/80 real (round 1); 49/80 (61%) and 2/160 (1.3%) (round 2). Round 2 by type, both agreeing: blocks 15/16, grids 14/16, L-shapes 9/16, roads 8/16, pads 3/16. The two real tiles flagged in round 2 were a mosaic seam across a crater (−47.787, 276.298) and a cluster of small craters (−4.096, 277.808).

Other practice numbers that set expectations:
- Lights, single detections, after the audit fixes (`6d06f43`): recall at 1 to 10,000 W 0.009, 0.12, 0.22, 0.29, 0.35, 0.44, 0.57, 0.71, 0.79 (1,170 fakes per power; at 10 kW it was 0.96 with the 0.6 px blur). Finer than 50 m/px: 0.88 at 30 W, 1.00 at 300 W; 50 to 150 m/px: 0.84 at 300 W; 150 to 400 m/px: 0.89 at 1 kW; coarser than 400 m/px: 0.48 at 3 kW, 0.62 at 10 kW; clear filter 0.58 at 100 W; colour filters 0.03 at 100 W, 0.46 at 3 kW, 0.59 at 10 kW. 312 false sources in 120 searched frames (mean 2.6, median 0), mostly cosmic-ray hits that pass the shape rule; 104 of them in one XMO3 F2 frame at its left edge (likely stray light); two XMO7 5 s frames hold 33 and 42. With each frame as one trial (fakes in one frame share its noise, exposure, smear and fit): fewer than 6.2 lamps of 1 kW over all practice frames (117 frames), fewer than 4.3 of 30 W in frames finer than 50 m/px. Description only (Open B5).
- Lights repeats: under the Tier A rule of section 10 the practice frames give 2 matched pairs, against about 5 expected by chance for 175 frames.
- Heat, smallest area found ≥ 50% of the time (m²), unchanged by the fixes: LAMO 900 / 90 / 9 / 0.9 and HAMO 16,900 / 1,690 / 169 / 17 at 300 / 400 / 600 / 1,000 K; XMO6 none at 300 K, 530 / 53 / 5.3. Residual scatter 2.45 K. With each cube as one trial: LAMO fewer than 3.1 spots of 90 m² at 400 K. Description only (Open B5).
- Gamma: threshold TS 43.2 (null median 20.7); typical σ_a 0.59 counts/s; recovered 0%, 4.5%, 22%, 72%, 100% at 1.8, 2.4, 2.9, 4.1, 5.9 counts/s at 385 km (unchanged by the 20° position rule); fewer than 17.4 sources at 2.9 counts/s and fewer than 3.0 at 5.9 counts/s (binomial over 200 fakes, fair here because each fake is a separate injection and refit). Description only (Open B5).
- C3 trial on Haulani (pseudo-square, 215 frames): a frame shows two set directions by chance 8.7% of the time; p = 0.66, not persistent.

## 8. Phase 5 main runs

- **5A Global:** no structure review (section 12, item 1). The global tile table is used only for the D2 tiles of C2 and C3 and for the region set.
- **5B Ahuna:** projection and registration of the frames (791 projected, 693 accepted under the rule of 6.1); change, glint, colour over the box; all 784 box tiles into 118 two-panel sheets with 160 fakes; the 3,262 non-overlapping global tiles of the Ahuna region into 214 sheets with 160 fakes; C1 on both DTMs; C2; the 10 reference domes.
- **5C Occator:** C3; change and glint over the Occator frames; all 400 crater-box tiles into 58 two-panel sheets with 64 fakes.
- **5D Lights:** every night frame in batches of 500, raw files deleted after use; the 1,888 non-practice frames give the main numbers, the 175 practice frames are reported separately.
- **5E Heat:** all IR cubes of the four volumes; Ahuna ΔT map.
- **5F Gamma:** CSL + CXL scan, fixed test at Ahuna, neutron residual.
- **5G Radio:** the 11 ASKAP snapshots plus controls (image route only if the CASDA login exists, catalogue route for SB51199); the VLASS snapshots (search re-run first) with their controls; the RACS-mid1 catalogue check of snapshot 2. Each method reported separately.

Jobs run through `src/jobs.sh` with `nice -n 15`, at most 4 workers, OMP_NUM_THREADS=1 unless stated, waiting while MemAvailable < 8 GB. Every item is processed or listed as missing with a reason.

## 9. Phase 6 sensitivity in the real data

- Structures: no detector step, so overall recall = both-reviewer recall, measured on the fakes inside each area's own sheets on the fixed size ladder of section 10: 10 fakes per type and size in the box and the region (160 each), 4 in Occator (64). **Each type and size is limited by its own fakes only** (`size_limits`, `src/limits.py`). The limit for "this size or larger" uses the lowest recall_low among that size and all larger sizes of the type, so large, easy fakes cannot carry a claim about small objects. With 10 fakes, 10 found of 10 gives recall_low 0.74; in Occator 4 of 4 gives 0.47. A figure pooled over sizes may appear only when labelled **"ladder average"**, and it holds only for objects spread over sizes as the fakes are. A table gives the found/planted counts and the limit for each type and size.
- Lights: 1 fake per frame per power in the main run (about 1,888 per power), single detections, description only.
- Heat: every usable pixel per temperature and filled fraction, single detections, description only.
- Gamma: 200 per amplitude, 7 amplitudes, single detections, description only.
- **Lights, heat and gamma limits** (not final, Open B5): quoted only for objects that would reach Tier A, i.e. steady sources planted at one ground point in every frame or cube that sees it (gamma: in both the LAMO and the XMO1 data) and run through the same repeat rule. For lights and heat each frame or cube counts as one trial, because fakes in one frame or cube share its noise and fit; for gamma each fake is one trial.
- Change and glint: `stack.py sensitivity --area ahuna` (and `--area occator`).

**Rule for every upper limit (structures, lights, heat, gamma).** With zero Tier A finds, the quoted limit on the number of such objects in the searched area is N_max = 3.0 / recall_low, where recall_low is the one-sided 95% Clopper-Pearson lower bound of the measured recall (k found of n planted). Both are computed only in `src/limits.py`. The point value 3.0 / recall is given beside it as the less careful number, because it treats a recall measured on a few dozen fakes as exact. Where recall_low < 0.1 no limit is given; the entry reads "not limited". Each limit holds for the searched area (and, for lights, heat and gamma, the frames, cubes or time covered) and assumes that real objects resemble the fakes.

## 10. Phase 7 review budgets, candidates and tiers

| Area | Tiles into sheets |
|---|---|
| Global | none |
| Ahuna region | 3,262 non-overlapping global tiles + 160 fakes, 214 single-panel sheets |
| Ahuna box | all 784 + 160 fakes, 118 two-panel sheets (DLR mosaic and a single frame) |
| Occator target | all 400 crater-box DLR tiles + 64 fakes, 58 two-panel sheets |

Counts from `P src/sheets.py plan --area <area>` (`23681b2`). Fakes (`LADDER`, `ladder_combos`): 10 per type and size in the box and the region, 4 in Occator, all at ±30% contrast with the two signs split evenly (5/5, 2/2), cycling through the other variants within each size (block aspect, road width 1 and 2):

| Type | Sizes (px) |
|---|---|
| Block | long side 4, 6, 8, 12, 16 |
| Pad | diameter 3, 5, 8, 12 |
| Road | length 20, 60, 150 (width 1 or 2) |
| Grid | 3 × 3, 5 × 5 |
| L-shape | arms 6, 12 |

**Lighting limit (known before the freeze).** Over the Ahuna box, nearly all clear frames of ≤ 40 m/px have the Sun at azimuth 67 to 83° (LAMO median 75°, XMO1 80°; the box selection holds 279 clear LAMO and XMO1 frames, 273 of them at ≤ 40 m/px, with a few exceptions to that azimuth range). Different lighting exists only at 73 m/px (XMO6, 12 clear frames, median 57°) and 144 m/px (HAMO, 71 clear frames, 10 to 352°). Tier A for structures needs frames whose Sun azimuths differ by ≥ 20° (`MIN_AZ_DIFF`, `src/candidates.py`), so it is out of reach for features smaller than about 4 px in those coarser frames, roughly 300 to 600 m. Such finds can at best be **"B, lighting-limited"**. The rule was not loosened.

**Structure candidates and checks** (`src/candidates.py structures`). A tile is a candidate only when both reviewers label it `artificial-looking` (section 6.5). The adjudicator is a third agent on a third model. Every candidate gets a dossier (`data/dossiers/<set>/<area>/structures/<id>/`): all covering frames from the index with the Sun azimuth at the point; cutouts (`stack.py cutout`); shadow heights; DTM relief; colour and VIR where present; the look-alike table (`docs/lookalikes.md`); a seam and artifact check in single frames; `verdict.txt`, filled in by a reviewer and never overwritten by the script.

- **Usable frame:** a projected clear frame registered within 1 px, in which the feature is at least 4 camera pixels long (size in mosaic px × 32 m / frame m per px), with local incidence below 75° at the spot and at least 90% valid pixels in a 17 × 17 grid-pixel window around it. Only usable frames count, for and against; an `artificial-looking` label in any other frame is listed as "seen, not counted".
- **Shadow height:** h = L × s × tan(e) per usable frame (L shadow length in px, measured automatically or typed in by the dossier reviewer; s pixel size; e solar elevation). Consistent: every height within 30% of their median.
- **Seam check:** the high-passed mosaic and a frame lit within 30° of the mosaic's Sun correlate at r ≥ 0.5 around the feature.
- **Absence test** (a frame where the feature is marked not visible): copies of the feature (measured size, height and contrast; that frame's Sun; drawn as `fakes.py` draws fakes) are planted at 20 nearby spots, 10 to 35 camera px away, in the same frame at camera resolution. A matched filter (template = the feature on a flat background, both high-passed with σ 4 px; z against the crop's own response median and 1.4826 × MAD; peak within 1 px) must find ≥ 90% of the copies at z ≥ 5; the spot must meet the usable-frame incidence and valid-pixel conditions; and the real spot must stay below z 5. Then the absence "passes". Otherwise the frame is recorded "absent but not testable", changes no tier and cannot support Tier A. The threshold z = 5 was fixed on Haulani practice frames (110 frames, 1,793 random spots, 8 templates of 4 and 6 px, contrast −0.3 and +0.3, height 0 or half the side): false alarms in 0.42% of spots overall and 0.67% for the worst template. At z = 5 planted copies were recovered 35 to 56% of the time for flat blocks and 91 to 100% for blocks with shadows in LAMO and XMO1 frames, 88 to 100% in HAMO frames.

**Lights candidates.** Positions are `lights.py`'s HAMO-DTM ground points. Cuts in order: detector hot pixel (5σ at the same detector spot in ≥ 3 practice frames); Sun not blocked on the shadow ray (sunlit sources removed); DTM local incidence ≤ 100° (6.8). Two sources match when they are in different frames, at most 4 × the coarser frame's pixel apart, and, for the same camera, at least 3 detector px apart. Sources without a DTM point never count for Tier A.

**Other streams.** Heat: touching flagged pixels of one cube are one spot; spots of two cubes match within 2 VIR px of the coarser cube (AuditPower may replace this radius). Glints: matches within 2 reduced px. Colour: no Tier A rule. Radio: detections by the catalogue route are at most Tier B.

**Chance repeats and practice items.** Every repeat count is reported next to the number expected by chance: each frame's items are shifted by its own random offset of 3 to 30 times the median match limit, 200 trials, and matched again. In main runs, items from practice-labelled frames or cubes are reported separately and cannot reach Tier A.

| Tier | Rule |
|---|---|
| A | **Structures:** `artificial-looking` in ≥ 2 usable frames whose Sun azimuths differ by ≥ 20°; shadow heights from those frames consistent (within 30% of their median); the seam check agrees, or the dossier records no artifact; size ≥ 3 px; adjudicator label `artificial-looking`. Below about 300 to 600 m this is out of reach over the Ahuna box (lighting limit above). **Lights:** the same ground point in ≥ 2 frames both ≤ 60 m/px, or in ≥ 3 frames all ≤ 150 m/px with every pair matched; expected chance Tier A over the main frames 0.10. **Heat:** flagged in cubes from ≥ 2 different dates at the same point. **Glints:** a raw-frame point source in ≥ 2 frames at the same point. **Change:** `stack.py` status "confirmed" (seen in a third frame). **Gamma:** above the global threshold and ≥ 2σ in both the LAMO and the XMO1 halves. **Radio:** ≥ 5σ at Ceres and < 3σ in every reference epoch, with at least one reference epoch. |
| B | **Structures:** one usable frame only; smaller than 3 px; heights not measurable or not consistent; adjudicator `unclear` or missing; or a check not possible. **"B, lighting-limited":** seen in sharp (≤ 40 m/px) usable frames of ≥ 2 dates under one Sun, and no usable frame under a Sun ≥ 20° different. **Lights:** every other repeat. **Colour:** every cluster not explained. Other streams: the evidence seen once, or a catalogue-route radio detection. |
| C | Explained: a look-alike from `docs/lookalikes.md`, or a mosaic seam or image artifact in single frames, with the reason recorded; for structures also an adjudicator natural class, or absence: the feature is marked not visible in a usable frame **and** the absence test passes there. |

Every stream gets a cut-flow table with the number of items after each step and the reason, including tiles flagged by one reviewer only.

## 11. Phase 8 verdict rules (`src/claims.py`)

### C1, is Ahuna a pyramid

- Window ±23 km around the summit, the DTM maximum within 8 km of the gazetteer centre. Base: robust plane (3σ MAD clipping) through the 13 to 20 km annulus, leaving out pixels within 12 km of Crater B. DTM block-medianed to 0.25 km (DLR 32 m: 8 px; HAMO: 2 px). Footprint: the connected area > 200 m above the base nearest the summit; fits use it widened by 2 km.
- M1: elliptical dome z = h0 (1 − r^p)^q (free centre, semi-axis, axis ratio, angle, p, q). M2: polyhedral cone with 3 to 6 faces and an optional flat top. h0 solved in closed form. 20 random starts each; short fits from all starts, long fits from the best two. Seed 1 (domes: seed 2).
- Score: 8 azimuthal sectors, each predicted by a refit started at the full-data optimum without it; pooled RMS. Best M2 = the fewest faces whose cross-validated RMS is within 1% of the lowest.
- Pyramid criteria: cross-validated RMS gain 1 − CV(M2)/CV(M1) ≥ 0.20, and edge ratio ≥ 3.0, where the edge ratio is the mean |Laplacian| of the DTM smoothed with σ = 2 grid px (0.5 km) on the fitted face edges, over that on the other pixels of the fitted flank band (cone height 0.12 to 0.88, below the flat top), excluding 2 px around the edges.
- **Matched-pyramid test, run inside `c1` and `domes`:** target roughness = the larger of the rms about the base in the annulus and about the better model on its flank band, both high-passed with a 2 km Gaussian inside the mask; the Haulani noise patches, measured the same way, are scaled to it. 50 synthetic 4- or 5-face pyramids with the fitted cone's base area, elongation, apex height and flat top are run with sharp edges, then 30 each with edge blur σ 0.125, 0.25, 0.375, 0.5, 0.75, 1.0 km until fewer than 50% are flagged (seed 731000000). Edge widths where the rate falls below 90% and 50% are reported. Checked on synthetic targets: the noise scale came out 0.995 and 1.014 against a true 1, with the right verdict.
- **Verdict:** "pyramid-like" if both criteria pass; "dome-like" if they do not and ≥ 90% of the sharp matched pyramids are flagged; otherwise "inconclusive". A very large footprint cannot give "dome-like": a Haulani feature of 844 km² gave 0/50 matched pyramids and "inconclusive".
- **Which DTM decides:** the DLR DTM. `c1` runs the same analysis on the HAMO DTM as a check; if its verdict differs from the DLR verdict, C1 is "inconclusive" (commit `8199f31`).
- Reference domes: Lughnasa Tholus, Dalien Tholus, Wangala Tholus, Liberalia Mons, Cosecha Tholus, Kwanzaa Tholus, Aymuray Tholi, Hosil Tholus, Mikeli Tholus, Yamor Mons, on the HAMO DTM, each rescaled horizontally by its gazetteer diameter / 20 km.

### C2, is Ahuna an inverted Crater B

- HAMO DTM. Ahuna field: 64 × 64 over ±14 km around the summit, height above the C1 base plane. Crater field: −(height − robust plane through 0.6 D to 0.9 D) over ±14 km × D / 19 km, 64 × 64; valid only if the DTM is complete out to 0.95 D and over the whole field box.
- S = largest Pearson r over rotations 0 to 355° in 5° steps, mirror on or off, scales 0.8, 0.9, 1.0, 1.1, 1.25, with ≥ 500 overlapping pixels.
- Controls: database craters with 14 ≤ D ≤ 24 km, |lat| ≤ 60, more than 40 km from Ahuna and more than 5 km from Crater B; 393 of 401 valid. The 40 km exclusion kept Ahuna closed during practice, and control windows that near would contain the mountain; it removes 1 crater (Claims, commit `8199f31`).
- With N controls the smallest possible p is 1 / (1 + N), so "unusual" (p ≤ 0.05) needs N ≥ 19; 393 exist.
- p = (1 + controls with S ≥ S_B) / (1 + 393). **"Unusual" if p ≤ 0.05**, otherwise "not unusual".
- Also reported, no verdict attached: S_B on the DLR DTM; the volume ratio of Ahuna to Crater B's cavity and Ahuna's percentile among the control cavities; S of Ahuna against 200 smoothed-noise fields (σ 3 px), since smoothed noise alone reaches S ≈ 0.3; the D2 percentiles of the global tiles nearest Ahuna and Crater B among the 6,170 practice tiles, computed as for C3.

### C3, is the Occator square a geometric outlier

- **D2 percentile:** D2 of the global-scale tile (256 px, 35 m/px) centred nearest the square, as a z-score in its 10° band of the practice tiles, ranked among the **6,170 practice tiles** (a hashed 5% sample of Ceres). Resolution 1/6,170 (0.016 percentage points).
- **Frame test:** the two strongest edge directions in the DLR mosaic within ±0.47 km of the square (half-width = the square's size, 470 m), from the gradient-weighted direction histogram. Frames: the Occator frames of section 3 (1° box around the square, ≤ 200 m/px; 375 on disk), projected over the crater box (lat 15 to 25, lon 235 to 245) and registered by the rule of 6.1 (correlation ≥ 0.4, shift ≤ 25 px, residual ≤ 1 px); this projection matches the stored one at r = 0.9995. A frame shows the square if it covers ≥ 80% of the box and both directions are among its strong directions within 3°. Strength = the number of showing frames whose Sun azimuths differ by ≥ 20° (greedy count).
- **Chance control:** the identical test at 200 random spots in the Occator crater box, more than 2 km from the square and from each other, preferring spots covered by many of the same frames. Each spot is compared with the square on the frames that cover both. p_chance = (1 + spots at least as strong) / (1 + spots); resolution 1/201. On Haulani a frame shows two set directions by chance 8.7% of the time, and a random stand-in spot was rejected (p = 0.66).
- "Persists": strength ≥ 3 **and** p_chance ≤ 0.05.
- **Verdict:** "geometric outlier" if the D2 percentile ≥ 99.9 and the edges persist; otherwise "not an outlier". DTM relief along the two directions (5th to 95th percentile after a plane fit) is reported without a verdict.

## 12. Changes from the plan

Each item gives the change, the reason and where the evidence is.

1. **The automated structure search is dropped; no global structure limit will be claimed.** The detector gate failed: 3.7% recall on 6,170 global practice tiles and 2.5% on Haulani for 12 px (420 m) blocks at 30% contrast, against the required 50%. At 5% of tiles per detector the figure would be 54%, but the 0.22% cut was fixed in the plan and is not loosened. The fakes are visible; the cratered mosaic hides them from the detectors (a 12 px block raises D1 by about 2 standard deviations against a cut near 4; real tiles hold about 150 line segments, which swamp D2). The plan's wording applies to the global search: Dawn's mosaic, searched this way, does not support a measured structure limit. The detectors pick nothing for review. D2 only ranks the Occator square's tile (and, as description, Ahuna's and Crater B's) against the 6,170 practice tiles. (Lab notebook; Structures report; `results/practice/structures_diagnostics.json`.)
2. **Both reviewers must agree; the two main reviewers run on different AI models.** The reviewer gate failed twice (section 7); the rubric revision did not help. As the plan says, a tile becomes a candidate only when both reviewers label it artificial-looking. Each practice round's two reviewers ran on the same model, so their errors are not independent and agreement is weaker evidence than it looks; the main review therefore uses two different models. A first practice reviewer invented 144 rows; the merge now rejects reviewers whose IDs do not match the sheets, IDs avoid 0, O, 1 and I, and the rubric asks for one sheet at a time. (Lab notebook.)
3. **792 Ahuna frames, not 1,930.** The XMO1 and HAMO geometry indexes list every image twice (FITS and IMG), and frames straddling longitude 0 are listed as 0 to 360°. After removing both, the Ahuna box has 792 frames and Haulani 868. Night frames past the terminator at Ahuna in XMO1: 15, not 30. (Lab notebook.)
4. **Night frames coarser than 1 km/px are left out.** The plan had no resolution cut. Removed: 1,964 approach frames (median 1,270 m) and 58 XMO4 frames (median 4,206 m) of 4,085. The smallest visible lamp grows with pixel area: approach frames are about 3 times worse than the coarsest kept (XMO3, 719 m), 9 times worse than Survey (423 m) and 1,200 times worse than LAMO (37 m). Kept: 2,063, 175 of them practice. (Lab notebook.)
5. **Clear-filter radiance is per nm.** The F1 label says W m⁻² sr⁻¹, but the values make sense only per nm (I/F 0.037 against 0.0001 if band-integrated; F2, F3 and F8 give 0.041, 0.038, 0.034). Band power = value × 371 nm; a lamp whose spectrum differs from sunlight can be off by about 2×. (Lab notebook; `docs/facts.md` (e); LightsHeat report.)
6. **Angles of projected frames are computed from the DTM**, not stored from ISIS phocube (40 s per frame, and the stored angle bands made HAMO frames about 88 MB each). Agreement with phocube is in 6.1. Radiance is rounded to 12 significant bits (under 0.025% error against about 1% pixel noise). Frames whose centre lies off the regional DEM use the HAMO global DTM as shape. (Lab notebook; Stack history; `src/isis_map.py` docstring.)
7. **Smear rule for night frames.** Long night exposures are smeared by the spacecraft's motion, up to about 58 px in 5 s LAMO frames; the plan's round-source rule would miss every real lamp in them. The smear-track rule of 6.8 replaces it from 2 px. The smear window was later corrected from mid-to-mid + 5 s to exposure start to end, checked on star trails (6.8; AuditPower, `456b7f3`). (LightsHeat report.)
8. **Night sources located on the HAMO DTM.** Night geometry for the frame mask stays on the ellipsoid, but every source's ground point is ray-traced to the HAMO DTM, because ellipsoid points were 1.7 km off at the median and 6.6 km at p95, larger than the match radius. A source then also needs DTM local incidence > 100° (smoothed to the frame's pixel) and a blocked shadow ray to the Sun; the plan's 100° is kept as a margin, since sunlit slopes nearby can light the ground indirectly (decided 2026-12-26). Night noise from the image minus its 9 × 9 median (stray-light gradients do not inflate it); ≥ 200 night pixels per frame; hot-pixel map from practice frames. (LightsHeat report; AuditPower, `456b7f3`; Main.)
9. **VIR: band median and local kernels.** The 5 µm radiance is the median of the 4.90 to 5.00 µm bands, not the mean, because sample 108 reads about 20 times high at 4.965 µm and made false hot spots. Web SPICE fails for VIR, so spiceinit uses local Dawn kernels fetched as needed, with the HAMO DTM as shape. (LightsHeat report.)
10. **Gamma background terms.** The plan's model gave χ²/dof 2.24 on HAMO (LAMO 4.3, XMO1 45). Added: a quadratic in the direction to Ceres in the instrument frame, a piecewise-linear time term with knots every 2 days, a level per extra high-voltage setting; the triples term is exp(βx) instead of 1 + βx; row cuts as in 6.10; channels 56 to 303 from the 8.9 keV/channel L1B scale. Final χ²/dof: HAMO 1.31, LAMO 1.38, XMO1 1.35 (the last two checked on fit quality only, section 2). The score statistic replaces a full refit in the scan (33.8 against 34.0 at a null peak). Gamma limits are in counts/s at 385 km because no effective area was found. (GammaRadio report; `docs/facts.md` (b).)
11. **Radio image limits stay empty without a CASDA login; the catalogue method is separate.** Image downloads need an account (anonymous requests get HTTP 401). The catalogue route uses only single-observation tables; only snapshot 7 (SB51199) has one, its completeness limit is 6 × rms (5 to 6 × rms is 77% complete), and its outputs are never merged with image limits. The image-route planet gate is coded but untested; if it fails, Ceres is not measured. The plan's "up to 20" placebo snapshots are a fixed hash-chosen list of 20. Reference epochs are images centred within 2.0°; the sensitivity rule is sqrt(weight ratio) ≥ 0.5. (Lab notebook; GammaRadio report; commits `420c5f9`, `2f5f606`.) **Added later:** VLASS Quick Look (4 Ceres snapshots at 3 GHz, the plan's contingency, now reachable through CADC rather than NRAO, which returns 404) and the RACS-mid1 per-observation catalogue for snapshot 2, both separate methods (6.11). VLASS positions are seen from the VLA site, not Earth's centre. The plan's Ceres thermal glow as a positive control does not apply (1.6 to 3.1σ). LoTSS was dropped by the half-sensitivity rule. Horizons returns time lists in time order, not request order; `radio_public.py` corrects this, and the 82 rows of `results/radio_snapshots.csv` agree with fresh positions within 5″, so the ASKAP snapshots are unaffected. (RadioExtra; `docs/radio_access.md`.)
12. **C1 history and validation.** The first gate run scored 32/50 pyramids and 0/50 domes with noise from 44 km Haulani windows (130 to 210 m, not flat ground). Then, after seeing that result: noise became a Hann-weighted mosaic of the flattest 5% of 11 km Haulani windows (about 75 m); the edge measure moved to edge pixels on the 0.25 km fitting grid, compared with the fitted flank band; M2 takes the fewest faces within 1% of the best CV RMS (a spare sixth face added a false edge). That scored 47/50 pyramids and 0/50 domes, a tuning result. The code was then frozen and run once with a never-used seed (914000000) and noise windows sharing no pixel with the tuning ones (rougher: 87 to 93 m against about 75 m): **97/100 pyramids and 0/100 domes**, the gate result (`results/practice/claims_validation.json`, commit `8199f31`). The 3 misses failed the 20% RMS criterion, not the edge one. Neither threshold (20% gain, edge ratio 3) was ever changed, and nothing was changed after the validation run. Tuned code: 12/12 pyramids flagged with edges blurred by σ 0.25 km, 1/12 at 0.5 km, 0/12 at 1 and 2 km; 2/10 on very rough ground (430 to 700 m relief). So "dome-like" alone would only mean no face edges sharper than about 0.5 km; the matched-pyramid test and the third outcome "inconclusive" were added for that reason. (Claims report, commit `8199f31`; Main's instructions to Claims.)
13. **C1 and C2 implementation choices:** 0.25 km fitting grid; footprint plus 2 km; warm-started CV refits; reference domes rescaled by diameter / 20 km; C2 controls exclude craters within 5 km of Crater B and need a complete DTM to 0.95 D; the verdict uses the HAMO DTM and the DLR DTM repeats S for Crater B only; a smoothed-noise line shows that S ≈ 0.3 is ordinary. (Claims report.)
14. **C3 uses the practice tiles and a chance control.** With the global search stopped there is no table of all global tiles, so the square's D2 percentile is taken against the 6,170 practice tiles. A frame matches two set directions by chance at a few percent (8.7% on Haulani), so with hundreds of Occator frames three matches can happen by chance; persistence therefore also needs p_chance ≤ 0.05 against 200 random spots. The square's position comes from `docs/occator_square.csv`. (Claims report; Main's instructions to Claims.)
15. **The Occator square was seen before the freeze** (section 2). Its position and size set the C3 box.
16. **Structure-tool details:** Sun elevation from the latitude's median LAMO incidence (the hillshade match cannot fix it; 46% of tiles picked 10°); polar tiles rotated north up; D1 PCA on 512 tiles (about 131,000 patches, not 500,000), practice bank 1.55 million patches, 32nd distance when no far patch is among the 32 nearest; D2 pairs only the 300 longest segments; D3 ignores locally flat pixels (polar shadow floor gave z near 1,000,000); regional areas are normalised against their own tiles; the Occator target is the 400 DLR tiles in the crater box; injection draws fresh base tiles per combination. (Structures report.)
17. **Practice blinding:** pixels in the Ahuna region, the Ahuna box and the Occator box are removed from practice lights and heat, and cubes touching the Ahuna box are skipped. Phase 6 uses 1 light fake per frame per power and places heat fakes in every usable pixel. (LightsHeat report.)
18. **Review by eye replaces the detector route** (decided 2026-12-26). Instead of detector picks, every tile is reviewed in three areas: the Ahuna box (784 + 160 fakes, plan: 75 fakes), the Ahuna region (all non-overlapping global tiles + 160 fakes, plan: top 150 per detector + 100 random + 60 fakes) and the Occator crater box (400 + 64 fakes, plan: top 100 per detector + 50 random + 30 fakes + the square). There is no global review (plan: 300 per detector + 300 random + 150 fakes). Reason: the detectors failed, and a full review gives a measured limit in these areas without them. Fakes are on a fixed size ladder because the plan's rule (smallest size with ≥ 90% detector recall) has no meaning without detectors. Limits are per type and size from each size's own fakes; "this size or larger" takes the weakest bound among those sizes (the plan assumed reviewer recall no worse at larger sizes; that is no longer assumed). Pooled figures are labelled "ladder average".
19. **Named reviewer models** (decided 2026-12-26): A css/claude-opus-5-5, B muse-code/muse-ember-1.1, replacement and adjudicator anthropic/claude-sonnet-5-6 (different agents). A batch with an invented ID is void and redone, following the practice reviewer who invented 144 rows (item 2).
20. **C1 decided by the DLR DTM**, HAMO disagreement = "inconclusive" (decided 2026-12-26). The plan ran both DTMs without saying which decides.
21. **C2 controls exclude craters within 40 km of Ahuna**, and **C2's D2 percentiles** are taken against the practice tiles (decided 2026-12-26; reasons in section 11).
22. **Occator closed area is the crater box everywhere**, and **practice items processed by a main run are labelled and left out of main counts and thresholds** (decided 2026-12-26). Before this, night-frame and VIR practice masked only a 1° box around the square, so practice lights and heat could include parts of Occator crater outside it; only false-alarm counts were looked at there.
23. **Dry run on the box route** (decided 2026-12-26): the plan's dry run goes through the detectors, which find 2.5% of 12 px blocks on Haulani. `src/dryrun.py` plants 20 blocks of 12 px at ±30% into Haulani mosaic tiles and every covering frame, then runs two-panel sheets, both reviewers and the candidate checks; it passes if ≥ 10 of 20 reach Tier B or better.
24. **Change and glint run on the Occator target, colour does not** (decided 2026-12-26). Plan 3.7 named all three tools for Occator; plan 5C named none.
25. **C3 persistence is stricter than the plan.** The plan asked for straight edges in ≥ 3 frames. The code needs ≥ 3 showing frames whose Sun azimuths are at least 20° apart, **and** p_chance ≤ 0.05 against the same test at 200 random spots in the crater box. Reason: one frame matches two set directions by chance about 8.7% of the time (Haulani trial), so among the 375 Occator frames three chance matches are expected. (Claims report; Main's instructions to Claims.)
26. **Lights Tier A is stricter than the plan.** The plan's "PSF-like in ≥ 2 frames at the same ground point" would expect about 370 to 580 chance pairs in the main run (369 at a match radius of 4 px, 577 at 5 px, 543 of them from XMO3 at 711 m/px): the 1,888 main frames should hold about 5,540 false sources at practice densities per mission phase. The rule now needs ≥ 2 frames both ≤ 60 m/px or ≥ 3 frames all ≤ 150 m/px, at k = 4: expected chance Tier A 0.10 (both ≤ 150 m/px, 2 frames: 0.47; all ≤ 450 m/px, 3 frames: 0.20). Every other repeat is Tier B. The XMO3 density is dominated by one stray-light frame, so the coarse-frame estimate is uncertain by a large factor. (AuditPower; `b1fb47c`.)
27. **Lamp fakes use each filter's PSF.** They had the structure fakes' 0.6 px blur, which is blurrier than this camera draws a point, so a sharp real lamp would fail the unchanged 70% centre rule more often than the fakes did. Recall at 10 kW fell from 0.96 to 0.79; colour frames at 3 kW from 0.78 to 0.46; clear-filter recall hardly moved. The detection rule itself was not changed. (AuditPower, `456b7f3`.)
28. **Limits from frames or cubes as trials, and only for objects that would reach Tier A.** The plan's 3.0 / recall treats fakes as independent; fakes in one frame or cube share its noise and fit, so for lights and heat each frame or cube is one trial. Recall from single detections does not bound objects that must repeat to reach Tier A, so lights, heat and gamma limits will come from fakes planted in every covering frame (Open B5). (AuditPower; Main.)
29. **Saturated VIR pixels are listed** instead of silently dropped (6.9), and a gamma fake counts only if the scan peaks within 20° of it (6.10). (AuditPower, `456b7f3`.)
30. **Registration acceptance: correlation ≥ 0.4, shift ≤ 25 grid px (800 m), residual ≤ 1 px** (commit `cab3358`; before: shift ≤ 12 px, residual ≤ 1 px, no correlation test; the plan named only the 1 px residual). Reason, from registration metadata only (section 2): 40 XMO6 FC2 frames of Ahuna and 24 XMO7 frames of Occator share a steady pointing offset of about 0.5 km and match the mosaic at r = 0.75 to 0.92, so the 12 px limit rejected good frames; true failures correlate under 0.1, and the correlation test now rejects them whatever their shift. The Haulani gate (818 of 868) was measured under the old rule. (Main; `src/isis_map.py`.)

## 13. What a null result can and cannot say

**Can say, with the stated recall and conditions:**
- **Structures in the Ahuna box, the Ahuna region and the Occator crater box:** no shape of the five tested kinds, at the tested sizes and contrasts, that both reviewers (two different AI models) call artificial-looking and that survives the frame checks. Per type and size, the number of such structures of that size or larger in that area is below N_max = 3.0 / recall_low at 95% confidence, with recall_low the lowest bound among that size and all larger ones (section 9), and 3.0 / recall beside it; where recall_low < 0.1 the entry is "not limited". Any figure pooled over sizes is labelled "ladder average" and holds only for objects spread over sizes like the fakes. For scale (practice, pooled over sizes): both reviewers agreed on 61% of fakes ≥ 8 px (256 m at 32 m/px), and pads were found 3 times in 16 (recall_low about 0.05: not limited). The region is reviewed on the 35 m/px global mosaic in 256 px tiles, without a second frame panel, so its recall is measured separately.
- **Lights:** a lamp limit per power and frame class, for steady lamps that would reach Tier A (planted in every frame that sees the point), in the night pixels of the frames searched, at the moments they were taken; N_max = 3.0 / recall_low with frames as trials. Not final (Open B5); practice single-detection values (description only): about 1 kW for 57% recall over all frames, 30 W for 88% in frames finer than 50 m/px. Powers carry up to 2× from the lamp spectrum and up to 2× from sub-pixel position.
- **Heat:** no daytime hot spot above the measured area at each temperature that would be flagged in ≥ 2 cubes of different dates, in the pixels VIR saw at incidence ≤ 70°, at those times; cubes as trials. Not final (Open B5). Areas may be optimistic by about 2 to 4× because all of a spot's light is put in one VIR pixel.
- **Gamma:** no steady point source above a level still to be fixed for sources that reach Tier A (practice single-detection: about 4 to 6 counts/s at 385 km, 0.5 to 2.7 MeV) during LAMO and XMO1; not a flux, since no effective area is known. Not final (Open B5).
- **Radio, per method, never merged:** ASKAP images (if the CASDA login exists): no in-band emission above S_lim at Ceres in those 11 snapshots, converted to EIRP for an isotropic transmitter filling the band. ASKAP catalogue: the SB51199 limit. VLASS: the same for the 4 snapshots at 3 GHz over 2.07 GHz, with S_lim divided by 0.85 for the published Quick Look flux-scale deficit (a weaker limit). RACS-mid1 catalogue: a detection or nothing for snapshot 2, possibly no limit. Each limit holds only at the moments of those snapshots.
- **C1, C2, C3:** a verdict under the fixed rules: "dome-like" only if matched pyramids on Ahuna's own roughness would have been flagged ≥ 90% of the time; "not unusual" against 393 craters by S; "not an outlier" against 6,170 practice tiles and 200 random spots.

**Cannot say:**
- **That a structure seen only in the sharp frames is three-dimensional or real.** Over the Ahuna box the sharp clear frames (≤ 40 m/px) were nearly all taken with the Sun at azimuth 67 to 83°; other lighting exists only at 73 and 144 m/px. A structure smaller than about 300 to 600 m can therefore not reach Tier A, however it looks; the best it can be is "B, lighting-limited".
- **That the VLASS limits are exact.** The 0.85 flux-scale factor is published for epoch 1 only and assumed for epochs 2.1 to 4.1 (no figure found; VLASS Memo 13 could not be opened), with about 8% scatter. Gordon et al. (2021) call Quick Look fluxes below 3 mJy/beam often unreliable; the VLASS limits here are about 0.9 mJy, well below that.
- Anything about the rest of Ceres: no global structure limit exists, because the detectors failed and no global review is made.
- Anything about objects smaller than about 3 pixels (about 100 m in the box), buried, roofed, painted to match the ground, shaped like natural features, or in permanent shadow; lights that were off, shielded, pointed away, or outside the band and the moments imaged; heat sources at night or under VIR's noise; gamma sources that are shielded or not steady; transmitters that are narrow-beamed away from Earth, outside the RACS/VAST bands, removed by interference flagging, or silent during the snapshots.
- That Ceres has no base. The study tests what a base would leave behind in these data, not the testimony itself.
- Natural causes stay the default: a Tier A finding would be "an unexplained feature", not evidence of technology.
- The reviewers are AI models (css/claude-opus-5-5 and muse-code/muse-ember-1.1), not people. Two different models reduce shared errors but do not remove them: both may miss, or both may see, the same kind of shape.
- C3 is not blind: the square was seen before the freeze. C2 answers one similarity measure, not every notion of resemblance.
- Any limit outside the searched areas, or for objects unlike the fakes.
- The Lean proofs (`lean/README.md`) show that each formula follows from its stated hypotheses (h = L s tan e, EIRP = 4π d² S B, the thermal flux, the zero-detection limit, lamp radiance, the p value). They do not check the data, the code, the measured inputs such as recall, or whether the physical assumptions hold.

## 14. Planned outputs and commands

Server, repo root `~/et-study/ceres-search`. `J` = `src/jobs.sh run <name> <mem> -- nice -n 15 env OMP_NUM_THREADS=1`, `P` = `.venv/bin/python`. Every command below except the tests, the snapshot searches and the radio control runs touches the main sample and is run only after the tag.

| Output | Command | Writes |
|---|---|---|
| Tests | `P -m pytest -q` | console |
| Ahuna frames projected | `src/jobs.sh start isis` (= `P src/isis_map.py --area ahuna --workers 4`, 6G; running as `cs-isisa` before the freeze) | `data/proj/ahuna/` |
| Occator frames projected | `J isiso 6G -- P src/isis_map.py --area occator --workers 4` | `data/proj/occator/` |
| Haulani colour thresholds (practice, before the tag) | `J sthaul 6G -- P src/stack.py colour --area haulani` | `results/practice/stack_colour_thresholds.json` |
| Ahuna stack cache | `J stcache 6G -- P src/stack.py cache --area ahuna --open-main` | `data/stackcache/ahuna/` |
| Ahuna change | `J stchange 6G -- P src/stack.py change --area ahuna --open-main` | `results/main/stack_change_ahuna.csv` |
| Ahuna glints | `J stglint 6G -- P src/stack.py glint --area ahuna --open-main` | `results/main/stack_glint_ahuna.csv` |
| Ahuna colour | `J stcolour 6G -- P src/stack.py colour --area ahuna --open-main` | `results/main/stack_colour_ahuna.csv` |
| Ahuna change and glint sensitivity | `J stsens 6G -- P src/stack.py sensitivity --area ahuna --open-main` | `results/main/stack_sensitivity_ahuna.csv` |
| Review set counts (no images) | `P src/sheets.py plan --area ahuna`, `--area occator`, `--area region` | console |
| Box, region and Occator review sheets | `P src/sheets.py review --area ahuna --open-main`, the same with `--area region` and `--area occator` | `review/sheets/<area>/`, `data/review_keys/<area>.csv` |
| Reviews merged, structure limits | `P src/sheets.py merge --key data/review_keys/<area>.csv --reviews A=review/<a1>+review/<a2>,B=review/<b1>` | `data/review_keys/<area>_merged.csv`, `results/review/<area>_limits.csv` |
| Occator stack cache, change and glint | `J stcacheo 6G -- P src/stack.py cache --area occator --open-main`, then `change` and `glint` with `--area occator --open-main` | `results/main/stack_change_occator.csv`, `results/main/stack_glint_occator.csv` |
| Dry run (practice, before the tag) | `P src/dryrun.py prepare`, `shadow`, reviews, `sheets.py merge`, `asreal`, `candidates.py structures --area haulani`, `dryrun.py report` (sequence in the `src/dryrun.py` docstring) | `results/practice/dryrun.json` |
| C1 (DLR DTM decides, HAMO check in the same run; 10 to 20 min) | `J c1 8G -- P src/claims.py c1 --open-main` | `results/claims/c1.json` |
| C2 (about 5 min) | `J c2 8G -- P src/claims.py c2 --open-main` | `results/claims/c2.json` |
| Reference domes (1 to 2 h) | `J domes 8G -- P src/claims.py domes --open-main` | `results/claims/domes.json` |
| C3 (about 30 min; D2 reference `data/scores/practice.csv`) | `J c3 8G -- P src/claims.py c3 --open-main` | `results/claims/c3.json` |
| Lights | `J lights-main 8G -- P src/lights.py run --open-main` | `results/main/lights.json`, `data/lights/candidates_main.csv` |
| Heat | `J heat-main 8G -- P src/vir_heat.py run --open-main` | `results/main/heat.json`, `results/main/heat_ahuna_dT.csv`, `data/vir/candidates_main.csv` |
| Gamma | `src/jobs.sh start gamma` (= `P src/gamma.py main --open-main`, 4G; the code sets no thread count, the author used OMP_NUM_THREADS=4) | `results/gamma/main.json` |
| Radio snapshot list (re-run at execution) | `P src/radio.py search` | `results/radio_snapshots.csv` |
| Radio catalogue route | `P src/radio.py catalogue --open-main` | `results/radio_ceres_catalogue.csv`, `results/radio_controls_catalogue.csv`, `results/radio_catalogue_completeness.json` |
| Radio image route (needs CASDA login) | `P src/radio.py measure`, then `src/jobs.sh start radio` (= `measure --open-main`) | `results/radio_images.csv` |
| VLASS snapshot list (re-run at execution) | `P src/radio_public.py vlass-search` | `results/radio_vlass_snapshots.csv` |
| VLASS controls | `P src/radio_public.py vlass-measure` | `results/radio_vlass_measured.csv` |
| VLASS at Ceres | `P src/radio_public.py vlass-measure --open-main` | `results/radio_vlass_measured.csv` (Ceres rows added) |
| RACS-mid1 catalogue table | `curl -L -o /tmp/racs_mid_td.fits https://data.csiro.au/dap/ws/v2/collections/60982/data/67386675` (1.82 GB) | `/tmp/racs_mid_td.fits` |
| RACS-mid1 controls | `P src/radio_public.py racsmid --table /tmp/racs_mid_td.fits` | `results/radio_racsmid_controls.csv` |
| RACS-mid1 at Ceres (snapshot 2) | `P src/radio_public.py racsmid --table /tmp/racs_mid_td.fits --open-main` | `results/radio_racsmid_all.csv` |
| Candidates, tiers, cut-flows | `P src/candidates.py <stream> --area <area> --open-main` (structures also `--reviews data/review_keys/<area>_merged.csv`; usage in the `src/candidates.py` docstring) | `results/main/candidates/<area>/`, `data/dossiers/main/<area>/` |
| Independent check (Phase 9) | a separate agent re-implements C2, S_lim and EIRP, and D2 on the Ahuna box from this file | its own report |

## 15. Amendments

None yet. Each later change gets a dated entry here stating what changed, why, and whether any main-sample output had been seen.

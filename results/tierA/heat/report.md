# Tier A heat items: explain-away review

Reviewer scope: 23 Tier A heat items (`results/main/candidates/global/tiers_heat.csv`, tier `A`). Everything
here was computed from the repo's frozen files with `src/` imported read-only (`.venv/bin/python`). No repo file
was changed and no cube was downloaded. Folder: `~/et-study/tierA/heat/` (9.7 MB).

Scripts, in run order: `scan_cubes.py`, `items.py`, `chance_pairs.py`, `geom_rates.py`, `revisit.py`,
`refl_model.py`, `summary.py`, `dipole.py`. Shared helpers: `common.py`.

## Item table

Shared cause for all 23 is **S1** (below): sunlit ground that is brighter and warmer than the HAMO-DTM local
incidence predicts, at high DTM incidence (55-70°) in the forenoon. The flag repeats because both cubes of every
pair have the same geometry.

Key number: the frozen dT and the dT once the illumination is taken from the pixel's own reflected light
(`refl_model.csv`), with the 17.08 K threshold in mind. Where another cube sees the spot at DTM incidence < 55°,
its dT is given (`coverage.csv`). Full columns are in `items_verdict.csv` and `items_cubes_full.csv`.

| id | zone | cubes (VIR_IR_1B_1_…_1) | cause | verdict | key number |
|---|---|---|---|---|---|
| heat_-09.5155_010.9885 | global | 494666307 (HAMO), 512211954 (LAMO) | S1 variant: DTM incidence 64.9° and 70.0° (at the cut) on a 26.8° slope; 36-42° on the ellipsoid | probably explained; would confirm: a usable cube at lower incidence (the only other one, 497378151, has 71.5°) | dT 19.4/19.5 K → 8.7/7.2 K; in 512211954 the spot is **not warmer than its ring** (per-band dT_b −1.3 to −0.9 K) |
| heat_+28.2211_010.4227 | global | 503749066, 511068087 (LAMO) | S1 | explained | 17.8-20.5 → 2.9-3.6 K; 3 HAMO cubes at 37-55°: dT 6.2-9.9 K, not flagged |
| heat_-11.6510_248.9496 | global | 504184854, 508236346 (LAMO) | S1 (crater rim, D 14 km, r/R 1.08) | probably explained; would confirm: a cube at incidence < 50° | 18.5-19.6 → 5.1-5.8 K; no other cube covers it |
| heat_-20.3907_245.0671 | global | 504185206, 508236698 (LAMO) | S1 | explained | 18.3-18.8 → 4.1-6.1 K; 3 HAMO cubes at 37-43°: dT 1.7-10.7 K |
| heat_-53.0373_170.1745 | global | 505956266, 512981908 (LAMO) | S1 | probably explained; would confirm: a cube at incidence < 50° | 17.9-18.1 → 3.0-5.8 K; XMO6 at 55.7°: dT 5.5 K, not flagged |
| heat_-21.6371_248.7435 | global | 508138328 (LAMO), 587503042 (XMO7) | S1 | explained | 18.2-21.4 → 2.3-3.0 K; 2 HAMO cubes at 35-42°: dT 0.6-6.0 K |
| heat_-06.6126_323.1799 | Ahuna region | 508295135, 513489918 (LAMO) | S1 (steep: slope 20.2°) | explained | 20.4-21.3 → 3.2-3.8 K; HAMO at 48-53°: dT 10.7-13.9 K, not flagged |
| heat_+51.5517_101.9320 | global | 509295431, 512661493 (LAMO) | S1 | probably explained; would confirm: a cube at incidence < 50° | 17.5-18.1 → 1.1-5.5 K; HAMO at 56.8°: dT 1.8 K |
| heat_+15.5561_242.8945 | Occator | 510556795, 512190490 (LAMO) | S1, on the **Occator rim** (D 92 km, r/R 0.97), not the faculae | probably explained; would confirm: a cube at incidence < 50° | 21.8-25.9 → −0.5 to 2.5 K; HAMO at 57-68°: dT 10.7-12.0 K, not flagged |
| heat_+27.2724_347.7900 | global | 513389802, 517049731 (LAMO) | S1 | explained | 21.6-22.4 → 4.8-5.9 K; 2 HAMO cubes at 36-47°: dT −0.6 to 3.9 K |
| heat_-45.2725_255.0828 | global | 582016289, 582114358 (XMO7) | S1 | explained | 24.0-24.1 → 8.4-9.9 K; XMO6 at 54°: dT 10.2 K, not flagged |
| heat_-46.1578_254.0361 | global | 582114358, 582212664 (XMO7) | S1 | probably explained; would confirm: a cube at incidence < 50° | 19.1-22.6 → 5.0-6.5 K; no other cube covers it |
| heat_-44.9237_253.0002 | global | 582310479, 582996919 (XMO7) | S1 | probably explained; would confirm: a cube at incidence < 50° | 17.5-19.3 → 8.9-10.2 K; XMO6 at 57°: dT 9.3 K; XMO7 584563971 at 66°: dT 14.3 K, not flagged |
| heat_+33.0116_238.5260 | global | 586231009, 586524949 (XMO7) | S1 | explained | 21.1-21.7 → 5.5-5.7 K; HAMO at 40°: dT 3.6 K |
| heat_+31.6636_239.9454 | global | 586328810, 586524949 (XMO7) | S1 (on a 36 km crater rim, r/R 0.98) | probably explained; would confirm: a cube at incidence < 50° | 18.4-18.5 → 3.5-4.8 K; HAMO at 55°: dT 0.6 K |
| heat_-01.5745_210.8426 | global | 588682040, 588780159 (XMO7) | S1 | explained | 19.5-20.8 → 2.9-5.0 K; HAMO at 19°: dT 1.0 K |
| heat_-13.9343_215.2443 | global | 588877479, 589074708 (XMO7) | S1 | explained | 19.5-20.4 → 1.9-3.2 K; 2 HAMO cubes at 27-37°: dT 2.5-3.0 K |
| heat_-07.6731_204.8698 | global | 589172734, 589270800 (XMO7) | S1 | probably explained; would confirm: a cube at incidence < 50° | 21.0-21.1 → 6.5-7.0 K; no other cube covers it |
| heat_-03.9203_202.4798 | global | 589173531, 589270800 (XMO7) | S1 | probably explained; would confirm: a cube at incidence < 50° | 17.2-18.1 → 3.0-4.0 K; no usable other cube |
| heat_-00.5879_199.8971 | global | 589173531, 589271597 (XMO7) | S1 | explained | 21.0-21.1 → 3.3-4.4 K; HAMO at 36°: dT 6.5 K |
| heat_+00.1730_198.5645 | global | 589173531, 589271597 (XMO7) | S1 | probably explained; would confirm: a cube at incidence < 50° | 19.8-20.2 → 4.2-4.5 K; no other cube covers it |
| heat_-03.6270_199.6157 | global | 589271597, 589369707 (XMO7) | S1 | explained | 19.1-19.3 → 2.7-3.7 K; HAMO at 40°: dT 2.4 K |
| heat_-01.3624_197.4470 | global | 589271597, 589369707 (XMO7) | S1 | probably explained; would confirm: a cube at incidence < 50° | 20.8-22.7 → 3.5-5.2 K; no other cube covers it |

Totals: 11 explained, 12 probably explained, 0 not explained. The split depends only on whether a cube at
lower incidence happens to cover the spot. The physical evidence (S1 a-e) is the same for all 23.

Look-alike rows (`docs/lookalikes.md`):
- "Thermal-inertia / albedo terrain (VIR heat look-alike)": the closest row. Here the separating evidence is
  illumination, not albedo.
- "Parallax / projection on relief" and "Registration / projection error": these apply where the DTM incidence
  at the pixel disagrees with the light the pixel actually reflects.

## Shared cause S1: well-lit terrain mis-modelled by the DTM incidence, under repeated geometry

**(a) The spots are the brightest pixels in reflected light at their DTM incidence.**
- Apparent I/F (1.2-2.4 µm) of the 48 spot pixels sits at the 81.5-99.9th percentile of pixels with the same
  DTM incidence (±2.5°) in the same cube. Spot pixels above the 95th percentile: 46 of 48 (`refl_model.csv`).
- Spot/ring radiance ratio at 1.2-2.4 µm is above 1 in 46 of 48 (1.03-1.98; `items_cubes.csv`, column
  `ratio_1.2-2.4`). The two exceptions are both heat_-09.5155.
- A brighter pixel that is also warmer is getting more sunlight. Higher albedo alone would make it cooler.

**(b) Taking the illumination from the reflected light removes every flag.**
- Model: T_b = a + b (I/F)^¼ per cube, the same robust fit as `vir_heat.fit_residual`.
- All 48 spot pixels fall below 17.08 K: dT −0.5 to 10.2 K (`refl_model.csv`, `fig/frozen_vs_refl.png`).
- Per-cube flagged pixels:
  - LAMO and HAMO cubes: from 2-26 per cube to 0 in all 19.
  - XMO7 cubes: 0-41 per cube remain (`refl_model_cubes.csv`), but none at a Tier A spot.
- Cube-wide residual scatter falls from 2.4-6.6 K to 1.6-2.6 K. T_b correlates with (I/F)^¼ at r = 0.65-0.94,
  against r = 0.21-0.82 with cos(i_DTM)^¼.
- Per-cube scatter plots (`fig/refl_<product>.png`, e.g. `fig/refl_VIR_IR_1B_1_589271597_1.png`):
  - Against the reflected light, the spots sit at the top end of the ordinary trend.
  - Against cos(i_DTM)^¼, they sit far left (DTM incidence 55.6-70.0°), as outliers.
- Caveat: this alternative model was chosen after seeing the data. It is a diagnostic, not a frozen rule.

**(c) Flags gather where the DTM tilts the pixel away from the Sun** (`geom_rates.csv`, `fig/geom_rates.png`;
all main cubes). The flag rate rises with (DTM incidence − ellipsoid incidence):

| Phase | rate at −5 to +5° (per 10⁴ px) | rate at +25 to +35° (per 10⁴ px) |
|---|---|---|
| XMO7 | 8-13 | 552-1,450 |
| LAMO | 4.5-7.4 | 39 |
| HAMO | 0.02-0.03 | 2.1-8.7 |

It also rises with DTM incidence: XMO7 goes from 0.3-3 per 10⁴ at 25-45° to 56 per 10⁴ at 65-70°. Every one
of the 48 spot pixels has DTM incidence 55.6-70.0° and local solar time 7.2-10.3 h (`items_cubes.csv`).

**(d) The flag repeats only when the geometry repeats** (`revisit.csv`, `revisit_summary.json`,
`fig/revisit.png`). Over all 1,602 main spots, a cube of another date sees the spot in 1,906 cases. The flag
repeats in:
- 34 of 160 cases (21%) with similar geometry (|Δ DTM incidence| ≤ 5° and |Δ local time| ≤ 1 h);
- 2 of 1,746 (0.1%) with different geometry;
- 0 of 1,464 when the other cube's DTM incidence is < 50°. In those cases the median dT is 1.95 K.

A steady heat source adds radiance whatever the Sun does. These flags vanish when the incidence drops.

**(e) The two cubes of each pair share their geometry** (`pair_geometry.csv`).
- Pairs come from repeated orbits: XMO7 pairs 1-7 days apart, LAMO pairs 18-84 days apart, plus one
  HAMO/LAMO pair (203 days) and one LAMO/XMO7 pair (918 days).
- Local time differs by ≤ 0.78 h in 22 of 23 pairs (median 0.13 h) and DTM incidence by ≤ 6.6° in 22 of 23.
- The exception is heat_-21.6371 (LAMO/XMO7): Δ local time 1.0 h, Δ incidence 9.4°, Δ phase angle 33°.
  Both cubes are still forenoon at 60-70°.
- Other covering cubes at lower incidence show the spot unflagged: 12 items, dT −0.6 to 13.9 K (`coverage.csv`).

**(f) Spectrum shape is ordinary heat plus light** (`items_cubes.csv`, `fig/spec_<id>.png`).
- The spot/ring ratio rises from the 1.2-2.4 µm level toward 5 µm.
- All 10 bands from 4.90 to 5.00 µm agree within 1.6 K (`dTb_band_min`/`max`). All 10 exceed 10 K in 38 of
  48 spot pixels, and the rest are uniformly lower. So this is not a single band or a single element.
- The two-component fit (spectra.Model) gives T spot − ring of −1 to +23 K and reflectance factor 0.85-2.52.
  The temperature rises together with the reflected light.

## Instrument leads (lead 5): checked, none produces these items

- **Sample position.** In each pair the spot sits at different detector samples (e.g. 158 and 41; 204 and 84),
  so it is fixed to the ground, not the detector.
  - Mean dT per detector sample is flat within about ±0.7 K except sample 0 (−8 to −11 K)
    (`scan_samples.npz`, from `scan_cubes.py`).
  - The XMO7 flag rate is even across the detector (22-30 per 10⁴ in every 16-sample block).
  - LAMO flags pile up at samples 192-255 (24 vs about 2 per 10⁴). That comes mostly from 2 non-Tier-A cubes,
    511482962 (2,971 px, 1 spot) and 505463966 (1,959 px, 4 spots), all in samples ≥ 192 (`scan_cubes.csv`).
    It is a real artifact worth a separate look, but it is not in any Tier A item.
- **Single line.** Every flagged group lies in a single line (`extent_lines` = 1; one group spans 2). The
  across-line step at the spots is 589-1,701 m against a 59-234 m pixel (`items_cubes_full.csv`,
  `line_step_m`). Anything under about 1 km across can only show in one line. Within the line, the hot run
  extends 2-11 samples, and samples ±2-4 along it are also warm (`dT_same_line_samples_pm2to4` 6.5-20 K).
- **Cold-neighbour dipole (registration).** Tested and not supported. A neighbour ≤ −10 K within ±2 lines
  occurs at 17 of 48 spots. The median spot sits at the 48th percentile of random pixels for this statistic
  (`dipole.csv`). The cold strip next to heat_-00.5879 (`fig/cut_heat_-00.5879_199.8971.png`) is not general.
- **Spectral smile and stray light near the limb.** Not separately modelled. The spot emission angles are
  0.2-27.7° (`items_cubes.csv`), so no spot is near the limb.

## Lead 2: the 228,965 "saturated" pixels

Source: `saturated_daytime_pixels` in `results/main/heat.json`, i.e. rows of `data/vir/saturated_main.csv`.
- `vir_heat.saturated` marks a pixel when any band from 4.90 to 5.00 µm holds −32767.
- **In these calibrated cubes (VIR Calibration 2.0) the label sets all four saturation codes, low and high, to
  −32767.** The code marks bad or invalid elements, not only saturation (labels in
  `data/vir/qub/<product>/<product>.LBL`, lines 173-177).
- The count is dominated by fixed detector elements present in every line:
  - sample 249 at 4.927 µm: 83,096 (36%);
  - sample 108 at 4.965 µm: 8,550 (3.7%);
  - left-edge samples 8-13 in some HAMO cubes (`saturation.json`; per-band check in this review's console
    output for 494666307, 512211954, 589173531, 582114358).
- Such a pixel still gets a 5 µm radiance from the other 9 bands, because the median needs only 6.
- **Practice shows 0 only because none of the 111 practice geometry files has a `sat` array.** They were
  written before the fix, and `residuals()` substitutes zeros (`scan_cubes.csv`, `has_sat_array`;
  preregistration 6.9 says the practice cubes were not re-read).
- Effect on flags:
  - 334 of 12,286 main flagged pixels (2.7%) touch a −32767 pixel, against 1.3% of usable pixels.
  - No Tier A spot pixel has one in its 3×3; 2 of 48 have one in their 5×5 (`saturation.json`).
- Saturation and the band-median rule do not produce these items.

## Chance test (lead 1)

Rerun from the same files (`chance_pairs.py`, `chance_pairs.json`, `chance_pairs_trials.csv`):
- Same 1,602 spots, same 200 trials, same seed, offsets 0.2-1.95 km.
- The frozen expectation reproduces at 0.845 groups (p95 3, maximum 4).

| Unit | Observed | Expected by chance | p95 | Trials ≥ observed |
|---|---|---|---|---|
| repeat groups (frozen) | 23 | 0.845 | 3 | 0/200 |
| distinct cube pairs | 21 | 0.785 | 2 | 0/200 |
| distinct date pairs | 18 | 0.775 | 2 | 0/200 |
| clusters of groups sharing a cube | 16 | 0.78 | 2 | 0/200 |

Clustering by cube pair is mild:
- Observed: 1.095 groups per cube pair. The only shared cubes are 582114358, 586524949, 589173531, 589270800
  and 589271597.
- Chance trials with a repeat: 1.076 groups per cube pair.

Counting cube pairs or clusters lowers both sides about equally, so the ratio stays about 20-27. **The 0.84 holds
as a coincidence estimate, and the repeats are not chance coincidences.** They are tied to the ground.

What the test cannot do: it models random alignment of unrelated detections. It does not model ground-fixed
ordinary terrain that is flagged whenever the same geometry recurs, and S1 (d) shows that is what happens (21%
repeat at similar geometry, 0.1% otherwise). The low chance number therefore says the spots are real places, not
that they are unusual.

## Context that bears on all items

- Thresholds 17.08/20.56 K come from 111 practice cubes (HAMO, LAMO, XMO6; no XMO7; `scan_cubes.csv`). Median
  per-cube residual σ: HAMO 1.6 K, LAMO 3.4 K, XMO6 2.3 K, XMO7 4.3 K.
- Main flag rate per 10⁴ usable pixels: HAMO 0.09, LAMO 6.9, XMO6 1.2, XMO7 23 (practice HAMO 0.02, LAMO
  1.1). 11 of the 23 items are XMO7-only.
- 5 µm reflected sunlight is not subtracted (preregistration 6.9; cube share 0.08-0.20). That alone adds only
  about 1-3 K for a pixel twice as bright, so it does not explain the excess. Most of the excess is real extra
  heat from extra sunlight (S1 f).

## What I could not check, and why

- **Cubes outside the four volumes.** The repo's VIR index covers HAMO, LAMO, XMO6 and XMO7 only, and all
  1,537 processed cubes were searched (`coverage.csv`). Survey, approach and other volumes were not fetched:
  their pixels are about 1 km or coarser, they would need new ISIS geometry runs, and the revisit result
  (S1 d) already answers the geometry question. 0 GB fetched; `du` of `~/et-study/tierA` is 9.7 MB.
- **12 "probably explained" items.** No processed cube sees them at DTM incidence < 50°. The confirming test is
  a lower-incidence cube, or a re-projection of the pair with a shifted or finer DTM.
- **Which part of S1 applies per spot.** I did not separate "slope the HAMO DTM does not resolve" from
  "DTM/pointing mismatch". That needs the LAMO-resolution DTM or FC frames registered to the VIR pixels. Both
  give the same signature (reflected light and 5 µm rise together while the DTM says the pixel faces away).
- **Thermal inertia, roughness and morning lag.** Not modelled, because no thermophysical model was run. The
  frozen cos(i)^¼ model has none of these, and all items are forenoon (7.2-10.3 h).
- **XMO7 spectral flags.** XMO7 has no spectral-flag thresholds (preregistration 6.12), so dossier spectral
  flags for XMO7 are descriptive only.

# Independent check (plan Phase 9)

Code in this folder re-implements C2, the radio flux and power limits, and detector D2 from the
text of `preregistration.md` only. It never imports or reads `src/claims.py`, `src/radio.py`,
`src/radio_public.py` or `src/detect.py`. It uses the PDS readers (`src/pds.py`), tile cutting
(`src/tiles.py`, upstream of D2), raw data files and committed result files.

| File | What it checks |
|---|---|
| `c2.py` | C2 fields, validity, volumes, similarity S, p; practice controls against the Haulani stand-in; field-by-field comparison with `data/claims/c2_control_fields.npz` |
| `radio_limits.py` | thermal model, S_lim, EIRP; the plan's test values; committed snapshot rows; VLASS control rms and peaks re-measured from CADC cutouts |
| `d2.py` | D2 on all 6,170 practice tiles against `data/scores/practice.csv`; Ahuna box after the freeze |

Run on the server from the repo root (`nice -n 15`, one thread):

```
.venv/bin/python independent/c2.py selftest
.venv/bin/python independent/c2.py controls          # then: compare-fields
.venv/bin/python independent/radio_limits.py check    # and: vlass-rms
.venv/bin/python independent/d2.py practice
```

After the tag `prereg-freeze-v1`: `c2.py run --open-main`, `d2.py region --open-main`,
`radio_limits.py vlass-rms --open-main` (re-measures the 4 Ceres VLASS rows from CADC) and
`radio_limits.py limits --rms-csv results/radio_vlass_measured.csv --open-main
--remeasured independent/results/radio_vlass_rms_ceres.csv`. Each refuses to run before the tag exists.
`limits` reads the main run's `radio_vlass_measured.csv` as it is (Ceres rows: `rms_mjy`, `delta_au`,
`band_mhz`); no derived rms file is needed.

## Results before the freeze (practice and control data only)

| Check | Independent | Committed | Phase 9 limit | Result |
|---|---|---|---|---|
| C2 crater against its own inverted copy | S = 1.000 | plan test 1.00 ± 0.01 | | pass |
| C2 crater against white noise | S = 0.022 | plan test abs(S) < 0.2 | | pass |
| C2 valid controls | 401 of 401 | 401 of 401 (after the A3 fix, 2542f85 / d402d89) | | identical set |
| C2 control fields (401) | median field correlation 0.9999995, min 0.9996; median rms difference 0.14% of the field's spread | `c2_control_fields.npz` | | match |
| C2 S of the 401 controls against the Haulani stand-in, 50th / 95th / 100th percentile | −0.218 / 0.373 / 0.794 | −0.219 / 0.373 / 0.795 | | |
| C2 p, largest difference over every threshold in the top 20% of S, same 401 fields | 0.005 | | 0.02 | pass |
| Radio thermal model, 1.96 AU, 1655.5 MHz, 180 K | 0.1223 mJy | plan 0.122 | 10% | +0.3% |
| Radio EIRP, 3.55 AU, 1.25 mJy, 288 MHz | 1.276 × 10⁴ W | plan 1.28 × 10⁴ | 10% | −0.3% |
| ASKAP thermal flux, 11 snapshots | 0.0107 to 0.1228 mJy | plan 0.01 to 0.12 | | match |
| VLASS Ceres thermal flux, 4 snapshots | | `radio_vlass_snapshots.csv` | 10% | max 0.19% |
| VLASS projected EIRP, V1 to V4, raw and /0.85 | | preregistration 6.11 | 10% | max 0.35% |
| VLASS control rms, 19 snapshots (S_lim = 5 rms / 0.85) | re-measured from CADC cutouts | `radio_vlass_measured.csv` | 10% | max 0.40% |
| VLASS control peaks, 19 snapshots | | `radio_vlass_measured.csv` | | 18 within 0.1%; Vesta 3.1 −4.6% (A7) |
| D2 segment counts, 6,170 practice tiles | | `data/scores/practice.csv` | | 100% identical |
| D2 score, each tile's own sun fit (A8 as pinned) | | | | 99.2% identical (A4) |
| D2 score, if the stored 8-neighbour-filled `sun_az` were used instead | | | | 97.7% identical |
| D2 top-50 overlap (band z) | 46 of 50 | | ≥ 40 | pass |

ASKAP S_lim itself cannot be checked before a CASDA login exists: no ASKAP image rms was ever
measured. The ASKAP formulas, distances, bandwidths and thermal terms are checked above.

The Haulani stand-in's volume comes out 0 here (its summit, 7.9 km from 5.8°, 10.8°, is not
200 m above the fitted plane). The preregistration gives no committed value, so it is not compared.

## Ambiguities (sent to PreregDraft for pinning before the freeze)

**A1, D2 erosion at the tile edge.** Text: "Valid pixels are the finite pixels eroded by 4 px".
Eroding with pixels outside the tile counted as missing (scipy default) removes a 4 px frame and
reproduces 0 of 40 tiles' committed segment counts; counting outside pixels as valid reproduces
6,170 of 6,170. Pin: "Valid pixels are the finite pixels eroded by 4 px, with pixels outside
the tile counted as valid (`scipy.ndimage.binary_erosion(finite, iterations=4,
border_value=1)`), so only missing data, not the tile edge, removes pixels."

**A2, C2 sample grid.** Text: "64 × 64 at centres spanning ±14 km (0.44 km spacing)". Reading it
as 64 cells tiling ±14 km (centres at ±13.78 km, spacing 0.4375 km) moves samples by up to
0.2 km, changes control fields by 5% rms (28 m) and moves the neighbour mask by 8 px; S differs
by up to 0.039 and p by up to 0.013. First and last centres at exactly ±14 km reproduces the
committed fields. Pin: "64 × 64 samples whose first and last centres lie at −14 km and +14 km
(spacing 28/63 = 0.444 km); for a crater, at ±14 × D / 19 km."

**A3, C2 longitude seam (fixed in `src/claims.py` at 2542f85; the text was clear).** The earlier committed run
marks 8 controls invalid that the text makes valid: 0004136, 0007-311, 0009511, 0012-495,
0021434, 0029547 (lon 0.4° to 3.0°) and 3587067, 3591366 (lon 358.7°, 359.1°). Every one lies
within 3° of the 0°/360° edge of the HAMO global DTM. The DTM is finite on both sides of that
edge (adjacent columns differ by 1 to 38 m, an ordinary neighbouring-pixel step), so "every
native DTM pixel within radius 0.95 D and every one of the 64 × 64 field samples is finite" holds
for all 8. All 401 candidates are valid here, against 393 committed before the fix. On the
practice stand-in the 8 craters moved p by at most 0.003; against Ahuna they could have moved it
by up to 8 / 402 = 0.020, the Phase 9 limit. After the fix both sides have the same 401 valid
controls. Pin: "The HAMO global DTM wraps in longitude (column 0 follows the last column); the base
annulus, cavity, field samples and the 0.95 D completeness check all read across the 0°/360°
edge." Also change "393 of 401 valid" to "401 of 401 valid".

**A4, D2 parallel-pair counting (pinned in cf2db90 from `src/detect.py`, now coded here).**
Segments sorted longest first with a stable sort; for i before j, gap = distance of j's midpoint
from the line through i's midpoint along i's direction; overlap of both segments' endpoint
projections onto i's direction ≥ 0.5 × the shorter length; all limits inclusive. Before this pin,
none of 60 readings of the text reproduced the committed counts. With it and the tile's own sun
fit (A8), 50 of 6,170 tiles (0.8%) still differ, each by one parallel pair, on tiles with a strong
sun fit; the cause is not found.

**A5, neighbour offset rounding.** Text: "7.28 km east and 16.47 km south". The committed value is
7.2788 km (Δlon × R × cos of the mean of the two latitudes). The 1 m difference changes nothing
here. Pin: "7.279 km east (Δlon × R cos(mean latitude)), 16.47 km south."

**A6, VLASS image product.** Some VLASS observations at CADC also carry a Single Epoch image
(`.se.`) with the same `tt0.subim.fits` ending (for example VLASS1.2.T15t05.J033143+193000).
Pin: "the Quick Look artifact, URI containing `.ql.` and ending `.tt0.subim.fits`".

**A7, VLASS peak at Vesta, epoch 3.1** (VLASS3.1.T11t02.J011401+023000): peak 0.280 mJy here
against 0.293 committed; rms agrees to 0.2%. The other 18 peaks agree within 0.1%. The peak is
taken within one BMAJ of the straight track from `ra_start, dec_start` to `ra_end, dec_end`
in `radio_vlass_snapshots.csv`. The cause is not found; it does not affect S_lim. If the
committed code samples the track or the beam radius differently, pin which.

**A8, which sun azimuth D2 uses on weak tiles (pinned in 1a78334 as coded).** The draft said a
tile whose best hillshade correlation is below 0.2 takes the median of its 8 neighbours, and the
`sun_az` column of `data/scores/practice.csv` holds that filled value. D2 computed with it
reproduced 97.7% of tiles; with each tile's own fit, before the fill, 99.2%, and two thirds of
the differences under the filled reading were on weak tiles (19% of all tiles). Pinned: D2's
shadow-pair skip uses the tile's own raw hillshade azimuth even when its correlation is below
0.2 (NaN → 0°); the fill applies only to the stored `sun_az` and the sheets. `d2.py` now
computes the raw fit itself for every tile.

## After the freeze

Run `c2.py run --open-main` (S_B, p, 50 random controls, DLR check), `d2.py region --open-main`
(784 Ahuna-box tiles) and, once rms at Ceres exists, `radio_limits.py limits`. Compare with the
committed main outputs: C2 p within ±0.02 and the same verdict, S_lim within 10%, D2 top-50
overlap ≥ 80%.

## Results after the freeze

Inputs as found in the server checkout on 2026-12-27, written by the Phase 5 radio steps before they
were committed. The committed `results/radio_vlass_measured.csv`, last changed in `69a20ae`, holds
control rows only; the Phase 5 file adds the Ceres rows. `results/radio_ceres_catalogue.csv` and
`results/radio_racsmid_all.csv` were not yet committed. If any of them changes before it is
committed, rerun `limits`.
Outputs (in `independent/results/`): `radio_limits_main.json` / `.csv`, `radio_vlass_rms_ceres.json`
/ `.csv`, `d2_ahuna.json` / `.csv`.

### Radio, VLASS, 4 Ceres snapshots

Formulas from 6.11 only: thermal = 2kT_bΩ/λ² (180 K, 470 km, 3000 MHz); S_lim = 5 × rms / 0.85;
EIRP_lim = 4π d² × max(S_lim − thermal, 0) × B, with d and B (2072 MHz) from the committed row. The
committed values are rounded (S_lim to 0.001 mJy, EIRP to 3 figures), so differences below 0.3% are
rounding. "Indep. rms" uses the rms re-measured here from the CADC Quick Look cutout (0.11°,
1.4826 × MAD, 2 to 6′ from the track), the same way `vlass-rms` does for the controls.

| Snapshot | rms committed / re-measured (mJy) | S_lim indep. (committed rms / indep. rms) | S_lim committed | EIRP indep. (committed rms / indep. rms) | EIRP committed | Largest difference | 10% |
|---|---|---|---|---|---|---|---|
| V1 VLASS2.1.T04t34.J222404-243000 | 0.149 / 0.1490 | 0.8765 / 0.8767 mJy | 0.876 | 2.055 / 2.056 × 10⁴ W | 2.06 × 10⁴ | −0.22% | pass |
| V2 VLASS2.2.T15t06.J042818+163000 | 0.126 / 0.1256 | 0.7412 / 0.7385 mJy | 0.741 | 5,047 / 4,998 W | 5,050 | −1.04% (EIRP, indep. rms) | pass |
| V3 VLASS4.1.T08t02.J005009-103000 | 0.153 / 0.1531 | 0.9000 / 0.9005 mJy | 0.900 | 1.127 / 1.128 × 10⁴ W | 1.13 × 10⁴ | −0.26% | pass |
| V4 VLASS4.1.T09t01.J003013-073000 | 0.169 / 0.1691 | 0.9941 / 0.9946 mJy | 0.994 | 2.833 / 2.835 × 10⁴ W | 2.83 × 10⁴ | +0.18% | pass |

- Thermal flux: within 0.2% of the committed `thermal_mjy` in all 4 (0.240 to 0.475 mJy).
- Re-measured rms: within 0.35% of the committed rms (largest V2, −0.35%); peaks within 0.13%;
  all 4 below 3σ (2.3 to 2.4σ), as committed. The cutout headers give a FREQ step of 2071.6 to
  2072.0 MHz, matching the committed B of 2072 MHz.
- `delta_au` in the measured file equals that in `radio_vlass_snapshots.csv` (both come from
  the same Horizons query; distances were not re-queried here).

### Radio, other routes

- **ASKAP image route: not checked.** It has no rms at Ceres, because no CASDA login exists and no
  ASKAP image was ever measured, so there is no S_lim or EIRP to recompute or compare.
- **Catalogue route** (VAST DR1, SB51199, the only `used` row; the other 10 snapshots have no
  anonymous single-observation catalogue): k90 recomputed from the committed completeness bins in
  `results/radio_catalogue_completeness.json` by the 6.11 rule = 6 (committed 6); S90 = 6 × 0.234
  = 1.404 mJy (committed 1.404); thermal 0.0202 mJy at 887.5 MHz (committed 0.02); EIRP over
  288 MHz 7,506 W (committed 7,510, −0.05%). Pass. The completeness bins themselves (from the
  CASDA component tables) were not re-derived.
- **RACS-mid1** (SB21383): 6.11 defines no limit for this route ("may give a detection but no
  limit"). The committed row has no component on the track (no detection); noise 0.162 mJy. There
  is no number to recompute.

### D2, Ahuna box (784 tiles, `d2.py region --open-main`)

- **No committed comparison exists.** The detectors were dropped (12, item 1) and the main run
  scored no Ahuna-box tiles with D2 (`data/scores/` has only practice and Haulani), so the
  planned top-50 overlap (≥ 80%) cannot be computed.
- Independent result: 521 of 784 tiles have D2 = 0 (no right-angle or parallel pair); max 1.315
  (`-09.750_316.254`), then 0.714, 0.674, 0.557. Top 50 by raw D2 in `results/d2_ahuna.json`.
- **A9, z-score undefined on the box.** Both latitude bands (−2 and −1, 392 tiles each) have
  median 0 and MAD 0, so the 6.3 z = (D2 − median) / (1.4826 × MAD) divides by zero; the code
  here sets z = 0 for every tile. Any ranking of box tiles by z needs a pinned rule (for example
  rank by raw D2, or z against the practice bands).
- **D2 numbers the main run did commit** (global tiles in `results/claims/c2.json`, `c3.json`),
  scored here, z against this folder's own practice scores:

| Tile | D2 indep. / committed | z indep. / committed | percentile indep. / committed |
|---|---|---|---|
| C2 Ahuna `-10.104_316.179` | 0.2956 / 0.2956 | 1.527 / 1.527 | 89.30 / 89.01 |
| C2 Crater B `-08.465_315.276` | 0.1521 / 0.1521 | 0.002 / 0.002 | 50.65 / 50.39 |
| C3 Occator square `+19.934_242.129` | 0.2526 / 0.2526 | 1.318 / 1.328 | 86.42 / 86.44 |

  D2 is identical for all three; the percentile differences (≤ 0.3 points) are probably from the
  50 practice tiles that differ by one pair (A4), which shift the practice z distribution (not
  traced tile by tile). No verdict changes (C3 needs ≥ 99.9).

### Not checked

- ASKAP image S_lim and EIRP (no rms; no CASDA login).
- Catalogue completeness bins and RACS-mid component noise (need the CASDA / CSIRO tables; taken
  as committed).
- Ceres distances (taken from the committed Horizons columns).
- D2 top-50 overlap on the Ahuna box (no committed D2 for the box).

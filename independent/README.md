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
`radio_limits.py limits --rms-csv FILE --open-main`. Each refuses to run before the tag exists.

## Results before the freeze (practice and control data only)

| Check | Independent | Committed | Phase 9 limit | Result |
|---|---|---|---|---|
| C2 crater against its own inverted copy | S = 1.000 | plan test 1.00 ± 0.01 | | pass |
| C2 crater against white noise | S = 0.022 | plan test abs(S) < 0.2 | | pass |
| C2 control fields (393 shared) | median field correlation 0.9999995, min 0.9996; median rms difference 0.14% of the field's spread | `c2_control_fields.npz` | | match |
| C2 S of the 393 controls against the Haulani stand-in, 50th / 95th / 100th percentile | −0.218 / 0.373 / 0.794 (401 controls) | −0.220 / 0.379 / 0.795 (393) | | |
| C2 p, largest difference over every threshold in the top 20% of S, same 393 fields | 0.005 | | 0.02 | pass |
| C2 p, effect of the 8 seam craters (401 against 393) on the stand-in | 0.003 | | 0.02 | see A3 |
| Radio thermal model, 1.96 AU, 1655.5 MHz, 180 K | 0.1223 mJy | plan 0.122 | 10% | +0.3% |
| Radio EIRP, 3.55 AU, 1.25 mJy, 288 MHz | 1.276 × 10⁴ W | plan 1.28 × 10⁴ | 10% | −0.3% |
| ASKAP thermal flux, 11 snapshots | 0.0107 to 0.1228 mJy | plan 0.01 to 0.12 | | match |
| VLASS Ceres thermal flux, 4 snapshots | | `radio_vlass_snapshots.csv` | 10% | max 0.19% |
| VLASS projected EIRP, V1 to V4, raw and /0.85 | | preregistration 6.11 | 10% | max 0.35% |
| VLASS control rms, 19 snapshots (S_lim = 5 rms / 0.85) | re-measured from CADC cutouts | `radio_vlass_measured.csv` | 10% | max 0.40% |
| VLASS control peaks, 19 snapshots | | `radio_vlass_measured.csv` | | 18 within 0.1%; Vesta 3.1 −4.6% (A7) |
| D2 segment counts, 6,170 practice tiles | | `data/scores/practice.csv` | | 100% identical |
| D2 score, sun azimuth from the `sun_az` column (the text: weak tiles take the 8-neighbour fill) | | | | 97.7% identical (A8) |
| D2 score, each tile's own sun fit (`--sun raw`) | | | | 99.2% identical (A4, A8) |
| D2 top-50 overlap (band z), either sun reading | 46 of 50 | | ≥ 40 | pass |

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

**A3, C2 longitude seam (the committed code is wrong; the text is clear).** The committed run
marks 8 controls invalid that the text makes valid: 0004136, 0007-311, 0009511, 0012-495,
0021434, 0029547 (lon 0.4° to 3.0°) and 3587067, 3591366 (lon 358.7°, 359.1°). Every one lies
within 3° of the 0°/360° edge of the HAMO global DTM. The DTM is finite on both sides of that
edge (adjacent columns differ by 1 to 38 m, an ordinary neighbouring-pixel step), so "every
native DTM pixel within radius 0.95 D and every one of the 64 × 64 field samples is finite" holds
for all 8. All 401 candidates are valid here, against 393 committed. `src/claims.py` needs to
read across the seam before the main run. On the practice stand-in the 8 craters move p by at
most 0.003. Against Ahuna they could move p by up to 8 / 402 = 0.020, which is the Phase 9
limit. Pin: "The HAMO global DTM wraps in longitude (column 0 follows the last column); the base
annulus, cavity, field samples and the 0.95 D completeness check all read across the 0°/360°
edge." Also change "393 of 401 valid" to the count after the fix.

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

**A8, which sun azimuth D2 uses on weak tiles.** The text says a tile whose best hillshade
correlation is below 0.2 takes the median of its 8 neighbours, and the `sun_az` column of
`data/scores/practice.csv` holds that filled value. D2 computed with it reproduces 97.7% of
tiles; with each tile's own fit, before the fill, 99.2%. Two thirds of the remaining
differences under the filled reading are on weak tiles (19% of all tiles are weak). So the
committed D2 seems to use the unfilled fit, and the fill seems to happen after scoring
[inference: `src/run_structures.py` calls `fill_weak_sun` on the scored table; not read further].
Pin one: "D2's shadow-pair skip uses the tile's own hillshade azimuth even when its correlation is
below 0.2; the 8-neighbour fill is applied afterwards, for the sheets and the stored `sun_az`",
or change the code to the text. `d2.py region` writes both readings.

## After the freeze

Run `c2.py run --open-main` (S_B, p, 50 random controls, DLR check), `d2.py region --open-main`
(784 Ahuna-box tiles) and, once rms at Ceres exists, `radio_limits.py limits`. Compare with the
committed main outputs: C2 p within ±0.02 and the same verdict, S_lim within 10%, D2 top-50
overlap ≥ 80%. If A3 is not fixed in `src/claims.py`, compare p over the same 393 controls and
report both.

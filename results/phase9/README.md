# Phase 9: independent check

Each file here comes from the independent code in `independent/` (written from `preregistration.md`
only), run on the main data after the tag `prereg-freeze-v1` and compared with the committed main
result. `independent/README.md` describes the code and how to run it.

## C2: Ahuna against Crater B (`c2_main.json`)

Run on 2026-12-26 with `independent/c2.py run --open-main` at commit a97950b (independent code at
ad41b46). It ran in a throwaway clone on the server through `src/jobs.sh run indep9c2 4G` with
`nice -n 15` and one thread; the clone was then deleted. Both sides use the HAMO global DTM. Crater B is
database crater 3153-084.

| | Independent, 401 controls | Independent, 50 random controls (seed 0) | Committed `results/claims/c2.json` |
|---|---|---|---|
| S_B (HAMO) | 0.9090 | 0.9090 | 0.9096 |
| Best warp | rotation 75°, no mirror, scale 1.1 | same | rotation 285°, no mirror, scale 1.1 |
| S_B (DLR Ahuna DTM check) | 0.9034 | | 0.9007 |
| Valid controls | 401 (same IDs as committed) | 50 | 401 |
| Controls with S ≥ S_B | 233 | 26 | 233 (from p) |
| p | 0.5821 | 0.5294 | 0.5821 |
| Verdict (unusual if p ≤ 0.05) | not unusual | not unusual | not unusual |
| Control S, 50th / 95th / 100th percentile | 0.9178 / 0.9618 / 0.9727 | | 0.9182 / 0.9622 / 0.9733 |
| Ahuna volume / Crater B cavity (m km²) | 1,148,767 / 253,016 (ratio 4.54) | | 1,148,429 / 253,258 (ratio 4.53) |
| Ahuna volume percentile among control cavities | 100 | | 100 |

**Agreement: PASS.** With all 401 controls, p is identical (|Δp| = 0, limit 0.02) and so is the verdict.

**Same 50 controls on both sides (`c2_like_for_like.json`):** the independent p is 0.5294 (26 of 50
controls with S ≥ S_B). The committed side scored 0.5294 too (26 of 50), so |Δp| = 0. The committed run
does not save each control's S against Ahuna (`results/claims/c2.json` holds only percentiles), so the
committed side here is a stand-in: the committed control fields in `data/claims/c2_control_fields.npz`,
scored by the independent similarity against the Ahuna field built at the committed summit, and
thresholded at the committed S_B (0.909615). Thresholding at the independent S_B at that summit
(0.909587) gives the same answer.

**The 233 controls with S ≥ S_B are the same IDs on both sides,** not just the same count. That holds at
either threshold.

Both 50-control values sit 0.053 from the 401-control p (0.582). That gap comes from the random draw, not
the code: a 50-control p moves in steps of 1/51 = 0.0196 and has a sampling standard deviation of about
0.07. The seed-0 draw is `numpy.random.default_rng(0).choice(401, 50, replace=False)` over the valid
controls in database order, and the 50 IDs are listed in `c2_main.json`.

**Small differences and their causes:**
- **S_B differs by 0.0006 because of how the summit is chosen.** The independent code takes the highest
  bilinear sample on a 0.1 km grid, at (−10.3559°, 316.0508°). The committed code takes the centre of
  the highest HAMO pixel, (−10.35°, 316.05°), which is line 6020, sample 18962. When the independent code
  is given the committed summit, it gets S_B 0.909587 against the committed 0.909615. With either summit,
  233 controls have S ≥ S_B.
- **The rotation angles differ only in sign convention.** 285° is −75°.
- **The DLR check differs by 0.003.** This is presumably the same summit effect on the DLR DTM; the
  DLR check was not re-run with the pixel summit.
- **The 5 controls nearest S_B match the committed fields.** These are 1243372, 0558432, 1283-292,
  0346246 and 1547384. For each one, the independent field and the committed field in
  `data/claims/c2_control_fields.npz` correlate at 0.99998 or better. The rms difference is 0.2–3.5 m,
  against a spread of 360–650 m, and no pixel is missing on one side only. S computed from the committed
  field differs from the independent S by at most 0.0005, and each control stays on the same side of S_B.
- **Crater B's field could not be compared field by field.** The committed side does not save it. Its
  cavity volume agrees to 0.10%.

**Post-freeze note A9 (summit definition):** the frozen text says only "the DTM maximum within 8 km of
the gazetteer centre". The committed code takes the centre of the highest native HAMO pixel, and the
committed code is the frozen definition. The independent resampled maximum moves S_B by 0.0006 and leaves
p, the verdict and the set of controls above S_B unchanged.

## D2 percentiles of Ahuna's and Crater B's tiles (`d2_c2_tiles.json`)

No main run computes D2 on the 784 Ahuna-box tiles. The detectors failed their gate, so 5A was dropped
(preregistration at `prereg-freeze-v1`, section 12 item 1). The runbook (`docs/runbook_phase5.md`, 5A)
uses the global tile table only for C2, C3 and the region review set. The preregistration's Phase 9 row
still says the independent check covers "D2 on the Ahuna box", but there is no committed box D2 to compare
with. The Phase 9 D2 check is therefore the C2 D2 percentiles: D2 of the 256 px global tile centred
nearest each point, as a z-score in its 10° band of the 6,170 practice tiles, ranked among the practice
tiles. I recomputed them with `independent/d2.py`, which uses its own hillshade azimuth for each tile
(A8).

| Tile | Tile ID | D2 (independent / committed) | z (independent / committed) | Percentile against the independent practice z | Percentile against the committed practice z | Committed percentile |
|---|---|---|---|---|---|---|
| Ahuna (nearest the pixel summit) | −10.104_316.179 | 0.29560 / 0.29560 | 1.5274 / 1.5274 | 89.30 | 89.01 | 89.01 |
| Crater B | −08.465_315.276 | 0.15206 / 0.15206 | 0.0020 / 0.0020 | 50.68 | 50.41 counting ties as "at or below" | 50.39 |

**The D2 scores and z-scores agree** to every printed digit, and so does the tile choice.

**The percentiles differ by 0.29 points** when they are ranked against the independent practice
z-scores. The cause is the known 0.8% of practice tiles whose D2 differs by one parallel pair (A4).
Ranked against the committed practice z-scores, Ahuna matches exactly. Crater B is one tile (0.016
points) higher, presumably because a practice tile with the same z is counted here but not by the
committed code.

**Which point counts as Ahuna changes the tile.** The tile nearest Ahuna's gazetteer centre is a
different one, −10.650_316.111, with D2 0.374, z 2.32 and percentile 95.6 against the independent
practice z. The committed code used the tile nearest the summit. This value is descriptive only, with
no verdict attached.

## Still to do in Phase 9

- **S_lim and EIRP for the radio snapshots.** This waits until Phase 5 radio has measured the rms at
  Ceres. Then run `independent/radio_limits.py limits --rms-csv FILE --open-main` and compare: S_lim
  must agree within 10%.
- **D2 on the 784 Ahuna-box tiles: no committed counterpart.** The frozen plan has no main D2 run on
  the box, so this check is replaced by the percentiles above. `independent/d2.py region --open-main`
  can still score the box, but there is nothing committed to compare it with.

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

With 50 random controls, p = 0.529, which is 0.053 from the committed p. That is outside 0.02, but the
verdict is the same. This is not a like-for-like comparison: a 50-control p moves in steps of
1/51 = 0.0196, and its sampling standard deviation is about 0.07. The 401-control p is the
preregistered statistic. The seed-0 draw is `numpy.random.default_rng(0).choice(401, 50, replace=False)`
over the valid controls in database order, and the 50 IDs are listed in the JSON.

**Small differences and their causes:**
- **S_B differs by 0.0006 because of how the summit is chosen.** The independent code takes the highest
  bilinear sample on a 0.1 km grid, at (−10.3559°, 316.0508°). The committed code takes the native pixel
  centre, (−10.35°, 316.05°), which is HAMO line 6020, sample 18962. When the independent code is given
  the committed summit, it gets S_B 0.909587 against the committed 0.909615. With either summit, 233
  controls have S ≥ S_B. This is new ambiguity A9: the preregistration should say whether the summit is
  a native pixel or a resampled maximum.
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

## Still to do in Phase 9

- **S_lim and EIRP for the radio snapshots.** This waits until Phase 5 radio has measured the rms at
  Ceres. Then run `independent/radio_limits.py limits --rms-csv FILE --open-main` and compare: S_lim
  must agree within 10%.
- **D2 on the 784 Ahuna-box tiles.** Run `independent/d2.py region --open-main` once the committed
  Ahuna-box D2 scores exist, and compare: the two top-50 lists must overlap by at least 80%.

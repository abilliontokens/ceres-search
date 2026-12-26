# Phase 6: sensitivity re-measured on the main data

Phase 6 measures, on the main data, how often each search would have found a fake under the frozen
rules (pre-registration section 9). Four commands in `src/phase6.py`, one per stream. Every one
refuses `--open-main` until the tag `prereg-freeze-v1` exists in the repository and is an ancestor of
HEAD, so a checkout on pre-freeze code cannot open the main set even if it has fetched the tag. On the
server, fetch the tag first: `git fetch --tags`, then `git pull --ff-only`.

Order and inputs. The four items are independent and can run in any order, each after its own Phase 5
stream run. Nothing here looks at the candidates: lights and heat read planted-fake records, geometry
and frame indexes; gamma reads counts and the frozen threshold; structures read the merged review
tables (which hold the fake key, so the structures item, like the merge, unblinds the sheets it is given
— run it after the reviews are complete, not during them).

All commands run on the server from the repo root, through `src/jobs.sh`, with `J` and `P` as in
pre-registration section 14 (`J` = `src/jobs.sh run <name> <mem> -- nice -n 15 env OMP_NUM_THREADS=1`,
`P` = `.venv/bin/python`). Practice runs write `results/practice/phase6_selftest_<item>.json`; main
runs write `results/main/phase6_<item>.json`.

## Lights (frozen Tier A rule)

    J p6lights 6G -- P src/phase6.py lights --open-main

Needs `lights.py run --open-main` done first: that run plants the steady lamps (400 ground points per
area, at every tested power, in every frame that sees the point) and this command only re-reads their
detections. It reports, per area and power (1 W to 10 kW in band), how many lamps the frozen rule
found (the same ground point in 2 frames at 60 m per pixel or finer, or 3 at 150 m or finer, every pair
matched), with the limit from the lower bound of recall. Coverage — which planted points enough frames
see at night for that geometry — is computed from the frame index and the terrain night rule only, no
frame pixels, and recall is quoted over the covered points (the stream's own table quotes it over all
planted points; the command prints both and cross-checks the all-points reading, found points and trial counts, against
the stream's: the frozen rule on the main set, the relaxed rule on practice).
On practice it can only run the relaxed rule: no practice point is covered (committed
`results/lights_coverage.json`, practice share 0.0 in every area), and the self-test says so instead of
reporting a frozen-rule recall of zero as a measurement.

Trials: over all points, points detected in the same set of frames count as one trial, as in
`lights.tier_a`; over the covered points, points with the same covering frames do. **Changed after the
freeze, 2026-12-26, before any main lights result was read here:** the all-points limits had wrongly
used the covering frames at 150 m per pixel or finer. On practice that left 2 trials instead of 98, and
a lower bound of recall at 1 kW of 0.025 instead of 0.413. Found points and the covered-points code did
not change (`results/practice/phase6_selftest_lights.json`).

Expected runtime: the practice self-test took 17 s (175 frame records). The main run reads about ten
times as many frame records and plants nothing new: allow about 3–5 minutes (estimate).

## Heat (main grouping rule)

    J p6heat 6G -- P src/phase6.py heat --open-main

Needs `vir_heat.py run --open-main` done first (the per-cube geometry files in `data/vir/geo`). Plants
steady hot spots at 4,000 ground points per area, four temperatures (300, 400, 600, 1,000 K) and eleven
filled fractions, then reads them back the way real candidates are read: flagged pixels of one cube
become one spot at the hottest pixel, spots of different cubes are one place within 2 VIR pixels of
the coarser cube, and Tier A needs that place on two or more dates. The practice measurement instead
counted the planted pixel itself, with no grouping; this command reports both rules side by side, from
the same points, so the difference is a number. Thresholds are the frozen practice ones (17.08 K and
20.56 K, pre-registration section 6.9).

Expected runtime: the practice self-test took 167 s for 111 cubes and two areas. The VIR selection holds
1,538 cubes, 1,427 of them main (`vir_heat.select`), so allow about 40–60 minutes (estimate, linear in
cubes).

## Structures (both-reviewer recall)

    P src/phase6.py structures --open-main

Needs `sheets.py merge` done for the Ahuna box, the Occator crater box and the Ahuna region
(`data/review_keys/<area>_merged.csv`). Reads those three merged tables, checks that every tile was
labelled by both reviewers and that the fake counts match the review-set ladder (10 of each of the 16
type-and-size mixes in the box and the region, 4 in Occator, all at 30% contrast), and writes one table
of both-reviewer limits per type and long side (`results/main/phase6_structures.csv`, with the same
numbers in the JSON). Each size is limited by its own fakes; "this size or larger" and the ladder
average follow `src/limits.py`. Practice runs on the two committed practice rounds and, when present,
the dry-run merged table. Expected runtime: about 1 s (practice self-test: 1 s for 640 tiles).

## Gamma (global scan and fixed position)

    J p6gamma 4G -- P src/phase6.py gamma --open-main

Needs `gamma.py main --open-main` done first: its `results/gamma/main.json` threshold is the frozen one
and is not recomputed here. For each of seven amplitudes, 2 to 8 sigma in steps of 1 sigma, it plants
200 point sources, each in a fresh realisation of the counts (LAMO and XMO1 in the main set):

- **Counts.** Per GRaND row, the background is drawn around the fitted background model with variance
  chi²/dof × mu (a gamma-Poisson draw, so the fakes carry the scatter the measured counts show around the
  model; Poisson when chi²/dof ≤ 1), plus Poisson counts of the source from the frozen template. The
  background is then refitted on each fake, as in `gamma.inject`.
- **Seeds.** Fake i at amplitude f uses `numpy.random.default_rng([master_seed, kind, f, i])`, kind 0 for
  the scan and 1 for the fixed test; the master seed (20261227) is written into the JSON.
- **Global scan.** Fakes at random places, uniform on the sphere (the 2° scan grid covers it all).
  Found when the scan's highest peak is above the threshold and within 20° of the fake; Tier A when it
  is also at least 2 sigma in both phases there. Amplitudes are in units of the typical (grid median)
  sigma of the amplitude.
- **Fixed test.** Fakes at the Ahuna gazetteer centre, found when the score TS there reaches 9.
  Amplitudes are in units of the sigma of the amplitude at that point.

Every recall comes with the one-sided 95% Clopper-Pearson lower bound and the limit from `src/limits.py`.
The practice stand-in is the Haulani centre on the two halves of the HAMO data, as in the candidate
tables. `--fakes N` changes the number per amplitude for a quick self-test only; the frozen value is
200.

Practice self-test (HAMO, chi²/dof 1.30 and 1.28 in the two halves, threshold TS 43.22): scan recovery
0.00, 0.005, 0.01, 0.14, 0.415, 0.765, 0.92 at 2–8 sigma (lower bounds 0.00, 0.0003, 0.0018, 0.10, 0.36,
0.71, 0.88), the same for Tier A; fixed test at Haulani 0.19, 0.465, 0.785, 0.935, 1, 1, 1 (lower bounds
0.15, 0.41, 0.73, 0.90, 0.985, 0.985, 0.985), all from `results/practice/phase6_selftest_gamma.json`.

Expected runtime: the practice self-test took 91 s on the HAMO rows (11,126 used). The main run uses
the same grid and fake count on LAMO plus XMO1, so allow a few times that, about 5–15 minutes
(estimate, linear in rows).

## Practice self-tests

    P src/phase6.py lights
    P src/phase6.py heat
    P src/phase6.py structures
    P src/phase6.py gamma

Each writes `results/practice/phase6_selftest_<item>.json`. Measured on the server before the freeze
(one worker, `OMP_NUM_THREADS=1`, 2026-12-26): lights 17 s, heat 167 s, structures 1 s, gamma 91 s.
These practice runs prove the code paths; the lights frozen
rule and all main numbers exist only after the freeze. `P src/phase6.py <item> --open-main` before the
tag exits with code 2 and a refusal message, and `tests/test_phase6.py` tests that refusal, the frozen
light rule, the heat grouping rule, the structure tables and the gamma fakes on synthetic data.

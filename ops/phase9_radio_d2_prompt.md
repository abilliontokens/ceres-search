You are doing Phase 9 (independent check) of a preregistered Ceres technosignature study. You are on the server in the repo root `~/et-study/ceres-search`. Use Python `.venv/bin/python`, always as `nice -n 15 env OMP_NUM_THREADS=1 .venv/bin/python ...`.

Hard rules:
- NEVER edit anything under `src/`. Never run `git pull`, `git checkout`, `git commit`, `git reset` or `git stash`. Phase 5 is still finishing in this checkout.
- The independent code must not import or read `src/radio.py`, `src/radio_public.py`, `src/claims.py` or `src/detect.py` (see `independent/README.md`). You may edit only files under `independent/`.

Task:
1. Read `independent/README.md`, `independent/radio_limits.py`, `independent/d2.py`, and in `preregistration.md` section 6.11 (radio) and section 9.
2. Radio: the main radio runs are done. Committed outputs are `results/radio_vlass_measured.csv` (Ceres rows with rms_mjy, thermal_mjy, s_lim_mjy, eirp_lim_w, delta_au, band_mhz), `results/radio_vlass_snapshots.csv`, `results/radio_snapshots.csv`, `results/radio_ceres_catalogue.csv` and `results/radio_racsmid_all.csv`. `independent/radio_limits.py limits --rms-csv FILE --open-main` crashes because it expects a `route` column that the committed CSV does not have. Make `limits` read the committed VLASS measured file as it is, or a small rms CSV you derive from its rms column (document which). For every Ceres VLASS snapshot, recompute the thermal flux, S_lim (VLASS: 5 × rms / 0.85) and EIRP_lim from the preregistration formulas only, and compare each with the committed s_lim_mjy and eirp_lim_w. The Phase 9 tolerance is 10%. Where possible, also re-measure the Ceres VLASS rms from CADC cutouts, the same way `vlass-rms` does for the controls. The ASKAP image route has no rms (there is no CASDA login): say so. Check the catalogue and RACS-mid rows only as far as the preregistration defines a number for them.
3. D2: run `independent/d2.py region --open-main` (Ahuna box after the freeze) and record its result as the README describes.
4. Write outputs to `independent/results/` (JSON). Add a section `## Results after the freeze` to `independent/README.md` with:
   - radio per snapshot: independent vs committed S_lim and EIRP, the difference, and pass or fail at 10%;
   - the D2 Ahuna box result.
   Say plainly what could not be checked and why.

Final reply: a short table of the radio comparisons (per snapshot, the largest difference), the D2 result, anything that failed the 10% limit, and the list of files you changed.

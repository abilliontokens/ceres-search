You are the explain-away reviewer for 23 heat items that reached Tier A in a preregistered search for signs of artificial activity on Ceres (Dawn VIR infrared data). Your job is to find the most likely ordinary explanation for each item, natural or instrumental, and test it with the data. Natural and instrument causes are the default. Do not argue for anything artificial; report what the data show.

# Where things are
- Repo: `~/et-study/ceres-search` (the current directory). Read-only for you: do not edit `src/`, `results/`, `preregistration.md`, `data/` or `logs/`, and do not run git commands that change anything.
- Write everything you produce under `~/et-study/tierA/heat/` (create it): your scripts, figures, tables and `report.md`.
- Use the repo's Python environment (look at how `logs/*.console` runs were started, or `ops/` and `docs/runbook_phase5.md`, to find the interpreter and the way `src/` modules are imported). Reuse `src/` functions by importing them; do not copy-edit them.
- Items: `results/main/candidates/global/tiers_heat.csv` rows with tier `A` (23). Each has a dossier `data/dossiers/main/global/heat/<id>/` (dossier.json, items.csv, vir_cubes.csv, spectra.json, cutouts.png, context.png). Frozen copy: tag `candidate-<id>`, `results/main/candidates/tierA_freeze.md`.
- Rules: `preregistration.md` sections 6 (heat stream, VIR), 8, 10 (tiers, dossiers, look-alikes), 12 item 9 (VIR band median, sample 108). Look-alike table: `docs/lookalikes.md`. Phase 6 heat: `results/main/phase6_heat.json`. Practice heat: `results/practice/heat.json`. Cut-flow: `results/main/candidates/global/cutflow_heat.csv`; `summary.json` has the repeat-group chance test (0.84 expected, offsets 0.2-1.95 km).

# Leads already seen (check them, do not assume them)
1. Many items share cubes and sit next to each other: e.g. 6 items from 2018-09-02/03 around lat −4 to 0, lon 197-205 share cubes 589173531, 589270800, 589271597, 589369707; three near lat −45, lon 253-255 share 582114358. A pair of cubes with a calibration or pointing problem would make several "repeats" at once, which the chance test (random offsets of real detections) does not model.
2. The main cubes hold 228,965 saturated daytime pixels against 0 in practice. Find where that number comes from and whether saturation, its neighbours, or the band-median rule near saturation produces the flags.
3. Daytime warm ground: sunlit slopes facing the Sun, low albedo, high thermal inertia or roughness give real 5 µm excess that a smooth model misses; check local incidence from the HAMO DTM and the thermal model used.
4. Geometry: the two dates of a repeat may have similar Sun and viewing geometry, so a slope effect repeats. Compare incidence, emission, phase and local time for both cubes.
5. Instrument: odd/even sample stripes, bad samples (sample 108 at 4.965 µm), detector edges, spectral smile, stray light near the limb, frame-to-frame registration of the two cubes.

# What to do
1. For each item: where it falls in each cube (sample, line), local geometry, the 5 µm excess and its spectrum shape (thermal excess grows toward 5 µm; a single band or a single sample does not), whether neighbouring pixels are saturated, and whether the same spot is flagged in other cubes.
2. Step 3 of the plan: list every other VIR IR cube that covers each spot (use the VIR index the repo already has; see `src/` and `data/` for the index and the fetch code; `src/fetch.py` downloads from PDS). Fetch the missing ones only if needed, at most 10 GB in total; the project cap is 80 GB: `du -sh ~/et-study/ceres-search ~/et-study/tierA` together must stay under 75 GB (now about 63 GB), and `df -h /` must keep at least 50 GB free; put fetched files under ~/et-study/tierA/heat/data/. For each covering cube, at the same spot: flagged or not, and the excess.
3. Group items that share a cause. Give each item one of: "explained: <cause>", "probably explained: <cause>, what would confirm it", or "not explained". Use the look-alike table rows where they fit.
4. Check the chance estimate: does 0.84 hold if detections cluster by cube pair? Rerun the chance test with whole cube pairs as the unit if you can, from the same files, and say how the expectation changes.

# Report (`~/et-study/tierA/heat/report.md`)
- A table of the 23 items: id, zone, cubes, cause, verdict, the key number.
- The shared causes, each with the evidence that shows it (file and figure paths).
- What you could not check and why.
- Plain words, no speculation beyond the data. Every number with the file it comes from.

Your final reply: the table and the three most important findings, in under 400 words.

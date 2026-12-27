You are the explain-away reviewer for one change item that reached Tier A in a preregistered search for signs of artificial activity on Ceres (Dawn Framing Camera data). Your job is to find the most likely ordinary explanation, natural or instrumental, and test it with the data. Natural and instrument causes are the default. Do not argue for anything artificial; report what the data show.

# Where things are
- Repo: `~/et-study/ceres-search` (the current directory). Read-only for you: do not edit `src/`, `results/`, `preregistration.md`, `data/` or `logs/`, and do not run git commands that change anything.
- Write everything you produce under `~/et-study/tierA/change/` (create it): scripts, figures, tables and `report.md`.
- Use the repo's Python environment (see how `logs/*.console` runs were started, `ops/`, `docs/runbook_phase5.md`). Reuse `src/` functions by importing them.
- Item: `change_-03.4564_309.1055` in the Ahuna box, `results/main/candidates/ahuna/tiers_change.csv` (tier A, "tests (1)-(3) pass, score 9.67 > Haulani bar 7.64"; columns n_frames 1, frames 624 are unclear: find out what they mean). Dossier: `data/dossiers/main/ahuna/change/change_-03.4564_309.1055/` (dossier.json, items.csv, covering_frames.csv, cutouts.png, context.png, spectra.json, vir_cubes.csv). Frozen copy: tag `candidate-change_-03.4564_309.1055`, `results/main/candidates/tierA_freeze.md`.
- Rules: `preregistration.md` sections 6 (frame stacks: change test steps, per-pair rule, the Haulani bar), 8, 10 (tiers, dossiers, absence test). Look-alikes: `docs/lookalikes.md`. Cut-flow: `results/main/candidates/ahuna/cutflow_change.csv`, `results/main/stack_change_ahuna.csv`, `stack_change_ahuna_cutflow.json`. Practice: `results/practice/stack_change_haulani*`.

# Leads (check, do not assume)
- Photometric change from different incidence/phase between the two epochs; shadows moving; registration error making edge fringes; a cosmic ray, hot pixel, residual charge (FC1) or compression artefact in one frame; a mosaic or projection seam; a real natural change (fresh small impact, landslide, mass wasting) also counts as an ordinary explanation.

# What to do
1. Identify the frames on each side of the change, their dates, cameras (FC1/FC2), filters, exposure, resolution and Sun/viewing geometry. Look at the raw frames (cutouts at camera resolution, not only the projected ones).
2. Step 3 of the plan: list every other frame that covers the spot (any resolution, any epoch, both cameras), from the frame index the repo already has. Fetch missing ones only if needed (at most 5 GB; the project cap is 80 GB: `du -sh ~/et-study/ceres-search ~/et-study/tierA` together must stay under 75 GB (now about 63 GB), and `df -h /` must keep at least 50 GB free; put fetched files under ~/et-study/tierA/change/data/). For each, say whether the "before" or "after" state shows.
3. Decide: "explained: <cause>", "probably explained: <cause>, what would confirm it", or "not explained". Show the figure that decides it.

# Report (`~/et-study/tierA/change/report.md`)
The frames, the test, the evidence and the verdict, with file paths for every number and figure. Say what you could not check. Plain words.

Your final reply: the verdict and the evidence, in under 300 words.

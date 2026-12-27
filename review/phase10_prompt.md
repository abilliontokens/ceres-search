You are writing up Phase 10 of a finished, preregistered search for signs of artificial objects and activity on the dwarf planet Ceres (Dawn data). Work in the git clone you are started in (branch `phase10-paper`). Commit there and push the branch: `git push -u origin phase10-paper`. Do not push to `main`.

# Inputs (read first)
- `.plan26.md`: the plan. Phase 10 and "If anything reaches Tier A" sections define the deliverables.
- `preregistration.md`: the frozen rules (tag `prereg-freeze-v1`), sections 8-11 (main runs, sensitivity, review, claim verdicts), 12 (changes from the plan) and 15 (amendments A1-A4 after the freeze).
- `STATUS.md`: stale (written before the freeze); you rewrite it.
- Results, all committed: `results/claims/c1.json`, `c2.json`, `c3.json`; `results/main/*` (Phase 5 streams, `phase6_*.json/csv` sensitivity and limits, `candidates/`); `results/review/*` (review recall, limits, models, merge notes, `structure_candidates_note.md`); `results/gamma/`; radio CSVs under `results/`; Phase 9 independent-check outputs (find them with `git log --stat -5` and `grep -rl "Phase 9" docs results`); `logs/phase5.log` (Phase 5 ended INCOMPLETE on the domes item only; it is being rerun under amendment A2).
- `docs/lab_notebook.md`, `docs/facts.md`, `docs/phase6.md`, `docs/review_ops.md`, `docs/prior_work.md`.
- `.styleguide/SKILL.md` and `.styleguide/references/style-profile.md`: the writing style to use. Follow it for the paper and the summary.

# Deliverables
1. `paper/main.typ`: fill "Main results" (structures, change/glints/colour, lights/heat/gamma, radio, the claims, candidates and independent check), "Limits of the method", "Conclusions", the abstract, "Use of AI" (reviewers A = css/claude-opus-5-5, B = muse-code/muse-ember-1.1; replacements and the adjudicator anthropic/claude-sonnet-5-6; Opus reviewer batches that failed were redone on Sonnet 5.6, amendment A3; the reviewers are AI models, so "both reviewers agree" means two models agree, not two people). Also update any earlier text that the main results now contradict (e.g. status wording such as "pending", "will be"). Include: per-stream limits with the recall they rest on; candidate tables (the region tile T43WRA, Tier C, adjudicator said crater; the Occator tile CT8ZTK, Tier B, adjudicator said artificial-looking, Tier A impossible because all four occatorbox frames have Sun azimuth 101-106 degrees; Ahuna none); cut-flow tables per stream (from the `*_cutflow.json` files and the review merge notes); the three claim verdicts with their numbers; data citations (keep `refs.bib` entries; add ones you need, real sources only).
   - Claim C1 has one open input: the reference-dome fits (results/claims/domes.json, running now under amendment A2). Write the C1 section with the Ahuna result, and put the domes result in one clearly marked paragraph starting with the Typst comment `// DOMES-PENDING` whose text says the domes result is pending. The operator fills it afterwards. No other placeholders.
   - The Occator candidate CT8ZTK has no human look yet; say it stays Tier B and what a person would need to check (see `.plan26.md`, "If anything reaches Tier A", and preregistration section 10).
   - Report only numbers you read from the files; cite the file next to each number in the source as a Typst comment where the number is not obvious. Never round a p value or limit so that it changes meaning.
2. `paper/summary.md`: one-page plain-language summary (rewrite the existing one to the final results).
3. `STATUS.md`: rewrite the phase table to the real state: phases 0-9 done with their gate outcomes (detector gate failed, reviewer gate failed twice, review by eye used instead, Phase 5 incomplete only on domes then rerun under A2, Phase 9 agreement numbers), Phase 10 in progress. Keep it short; point to files.
4. `lean/`: check that the four formulas of the plan (h = L s tan e; EIRP = 4 pi d^2 S B; S = 2kT Omega / lambda^2; the Poisson 95% limit 3.0/recall for zero detections) are each proved in `lean/CeresSearch/*.lean`. Do not build (no Lean toolchain here). Report which theorem proves each; do not edit Lean unless one is missing.
5. Compile: `~/omp-ceres/bin/typst compile paper/main.typ paper/main.pdf` must succeed with no errors. Fix warnings you caused.

# Rules
- Do not edit `src/`, `results/`, `preregistration.md`, `data/`, `logs/`.
- No video, preprint, Zenodo upload or emails.
- Plain words. Say what each test could and could not detect (coverage and recall), not only that nothing was found. "No artificial object found" must always come with the measured limit and the area it covers.
- Commit in small steps with clear messages; push the branch at the end.

# Final reply
List: files changed, commit hashes, the compile result, the Lean theorem names per formula, and every place you were unsure of a number.

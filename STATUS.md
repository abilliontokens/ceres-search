# Status

Updated 2026-12-27. Numbers and verdicts are in `paper/main.typ`, section "Main results", with the file each comes from.

| Phase | State | Gate |
|---|---|---|
| 0 Setup | done 2026-12-26 | passed: summit 1.7 km from the gazetteer centre (limit 8 km); LAMO frame shift 0.9 px, correlation 0.93 (`docs/lab_notebook.md`) |
| 1 Prior work and claims | done 2026-12-26 | passed: no published Ceres-wide artifact search with measured recall, no test of the three claims (`docs/prior_work.md`) |
| 2 Data | done 2026-12-26 | passed: `src/fetch.py check` exit 0, 0 bad files (`docs/lab_notebook.md`) |
| 3 Build and practise | done 2026-12-26 | **detector gate failed** (12 px blocks at ±30%: 0.038 global practice, 0 of 40 Haulani, need 0.50): no global structure search. **Reviewer gate failed twice** (`preregistration.md` §7): review by eye of every tile in the Ahuna box, the Ahuna region and the Occator crater box instead, a candidate only when both reviewers agree. All other gates passed; dry run 20 of 20 at Tier B |
| 4 Freeze | done 2026-12-26 20:27 UTC | tag `prereg-freeze-v1` on `bd6b1fd`, release published; amendments A1–A4 after it (`preregistration.md` §15) |
| 5 Main runs | done | ended INCOMPLETE on the `domes` item only (crash at Wangala Tholus, longitude 0/360 window; `logs/phase5.log` on the server); rerun under amendment A2 finished 2026-12-27 (`results/claims/domes.json`) |
| 6 Sensitivity | done | `results/main/phase6_{structures,lights,heat,gamma}.*`; lights after amendment A1 |
| 7 Blind review and candidates | done, one check open | 390 sheets merged (`results/review/*_merge_note.md`, `*_models.csv`; amendment A3). Structure candidates: Ahuna box 0, region 1 (T43WRA, Tier C, crater), Occator 1 (CT8ZTK, Tier B, the author looked and could not tell; Tier A impossible, all four covering frames have Sun azimuth 101–106°, amendment A4). Tier A by frozen rule: 23 heat places (0.84 expected by chance) and 1 change place in the Ahuna box; the plan's Tier A steps are done (frozen labels unchanged; see Open) |
| 8 Claim verdicts | done | C1 inconclusive (DLR and HAMO agree; 0 of 50 matched pyramids flagged; all ten reference domes also inconclusive, none pyramid-like); C2 not unusual, p = 0.582; C3 not an outlier, D2 percentile 86.44, p_chance = 1.0 (`results/claims/`) |
| 9 Independent check | done | C2 p 0.5821 on both sides (need ±0.02): pass. VLASS S_lim and EIRP within 1.04% (need 10%): pass; catalogue limit within 0.05%: pass. ASKAP image limits: not checkable (no CASDA login). D2 top-50 on the Ahuna box: not checkable, no committed box D2 (`results/phase9/README.md`, `independent/README.md`) |
| 10 Write-up | done 2026-12-27 | `paper/main.typ` (compiles), `paper/summary.md`; Lean proofs of the four formulas in `lean/CeresSearch/` (not rebuilt: no Lean toolchain on the PC or server this session); one-line result added under idea 26 in `ET-Study-Plans.md` |

## Open

- **Tier A items** (`results/main/candidates/global/tiers_heat.csv`, `results/main/candidates/ahuna/tiers_change.csv`): the plan's steps are done. Freeze: `candidate-<id>` tags on `aa8a9bf`, release `candidate-tierA-2026-12-27` (`results/main/candidates/tierA_freeze.md`). Explain-away reviews by two `css/claude-opus-5-5` agents with all other coverage: `results/tierA/heat/report.md` (11 explained, 12 probably explained, 0 not: sunlit ground the HAMO DTM tilts away from the Sun, flagged twice under repeated geometry) and `results/tierA/change/report.md` (probably explained: viewing-direction effect at a small shadowed crater). The checks found ordinary explanations; they are a post-hoc AI reading, not a person's review, and the frozen tiers and heat limits are unchanged. Confirming the "probably" cases needs a VIR cube at incidence < 50° (heat) or a 30–40 m/px frame after 2016-07-30 viewed from the S or E (change); neither exists.
- **CT8ZTK:** the author looked on 2026-12-27 and could not tell; `verdict.txt` stays empty, Tier B. Settling it needs the full dossier work of preregistration §10 (feature position, per-frame labels, size, shadow heights, seam and absence checks, look-alike).

## Blocked on the user

- CASDA login (optional): the only route to the 11 ASKAP image limits. Without it the radio result is the 4 VLASS snapshots and the SB51199 catalogue limit (`docs/radio_access.md`).

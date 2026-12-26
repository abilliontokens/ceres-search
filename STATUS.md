# Status

| Phase | State | Gate |
|---|---|---|
| 0 Setup | done 2026-12-26 | summit 1.7 km from the gazetteer centre (limit 8 km); LAMO frame shift 0.9 px, correlation 0.93 (limits 10 px, 0.8) (`docs/lab_notebook.md`, Phase 0 gate); disk guard on the server: 46.23 GB used of the 80 GB cap (57.8%) (`docs/lab_notebook.md`, 2026-12-26 server checks); PC side not recorded |
| 1 Prior work and claims | done 2026-12-26 | no published Ceres-wide artifact search with measured recall, and no test of the three claims (passed) (`docs/prior_work.md`, Gate verdict) |
| 2 Data | done 2026-12-26 | frame counts after index fixes: 792 in the Ahuna box, 868 in Haulani; 2,063 night frames at 1 km/px or finer, 175 practice (`docs/lab_notebook.md`); server `src/fetch.py check` 2026-12-26, exit 0: frames 2,050 files, 8.63 GB, 0 bad; index 26 files, 0.14 GB, 0 bad; static 18 files, 12.05 GB, 0 bad (30 files have no published MD5) (`docs/lab_notebook.md`, 2026-12-26 server checks) |
| 3 Build and practise | nearly done | see the Phase 3 gate list below; the dry run is still open |
| 4 Freeze | pending, not tagged | tag `prereg-freeze-v1`; blockers listed below |
| 5 Main runs | pending | every item processed or listed as missing (`preregistration.md` §8) |
| 6 Sensitivity | pending | recall measured for every stream, limits from its lower bound (`preregistration.md` §9) |
| 7 Blind review | pending | every candidate tiered (`preregistration.md` §10) |
| 8 Claim verdicts | pending | C1, C2, C3 (`preregistration.md` §11) |
| 9 Independent check | pending | agreement numbers met |
| 10 Write-up | pending | paper, summary, Lean |

## Phase 3 gates (practice or synthetic data only)

| Gate | Result (practice) | Pass |
|---|---|---|
| ≥ 90% of Haulani frames co-register within 1 px | 819 of 868 accepted (94.4%), 819 of 819 with enough overlap, under the final rule (`preregistration.md` §7, Open B1) | yes |
| Detector recall ≥ 50% for 12 px blocks at ±30% contrast | global practice 3.8% (0.038), Haulani 0 of 40 after the AuditShape fixes (`preregistration.md` §7) | **failed** |
| Reviewers find ≥ 80% of fakes of 8 px or more, flag ≤ 2% of real tiles | failed twice: round 1, 72.5%/1.25% and 83.8%/2.5%; round 2, 63.8%/2.5% and 72.5%/1.9% (`preregistration.md` §7) | **failed twice** |
| C1 flags ≥ 90% of synthetic pyramids, ≤ 10% of domes | 97 of 100 pyramids, 0 of 100 domes on unseen shapes (`results/practice/claims_validation.json`) | yes |
| C2 gives S = 1.0 for a crater against its own inverted copy | 1.00; under 0.2 against white noise (`preregistration.md` §7); 401 of 401 practice control craters valid after the 0/360 longitude wrap fix (was 393; code `2542f85`, results `d402d89`); control S against the Haulani mountain, 50th / 95th / 100th percentile: −0.2193 / 0.3735 / 0.7949 (`results/practice/claims_c2_controls.json`) | yes |
| Lights recover ≥ 50% of fakes at some power | single-detection recall 0.565 at 1 kW over all practice frames (`results/practice/lights.json`); Tier A practice (relaxed matcher, practice coverage 0): 0.50 at 1 kW, 0.78 at 3 kW, 0.93 at 10 kW (`results/practice/lights.json`, `preregistration.md` §7) | yes (practice) |
| Heat recovers ≥ 50% of fakes at some area | Tier A practice, Haulani: 400 K at 1,370 m² recall 0.943 (150 of 159); 600 K at 137 m² recall 0.950 (`results/practice/heat.json`) | yes (practice) |
| Gamma background χ²/dof ≤ 1.5 on HAMO | 1.31 (`results/practice/gamma.json`, CSH phase); Tier A practice fraction 0.76 at 7σ (4.128 counts/s at 385 km) and 0.995 at 10σ, threshold TS 43.22 | yes (practice) |
| Radio planets ≥ 10σ in ≥ 3 of 4 control snapshots | VLASS: 4 of 4 in the gate pair, all 15 planet snapshots at 20 to 77σ (`results/radio_vlass_measured.csv`, `docs/radio_access.md`); ASKAP catalogue: 5 of 5 Saturn at 53 to 93σ (`preregistration.md` §7); ASKAP image route coded but not run | VLASS yes; ASKAP images open |
| End-to-end dry run | `src/dryrun.py` coded (commit `a3c3693`); passes if ≥ 10 of 20 planted 12 px blocks reach Tier B or better; no result yet, no `results/practice/dryrun.json` (`preregistration.md` Open A9, §7) | open |

Practice extras that set the thresholds: the Haulani change and glint cut-flows are run (6 change places and 4 glint spots pass steps 1 to 3 over the searched areas; bars 5.98 and 21.65) (`preregistration.md` §7); the C3 practice trial on a Haulani pseudo-square gives p = 0.66, not persistent (`results/practice/claims_c3_trial.json`). The 312 practice light sources and 109 flagged heat pixels are false-alarm counts, not candidates (`results/practice/lights.json`, `results/practice/heat.json`).

## Phase 4 blockers (not yet frozen)

- Stack: the change and glint bars need a rerun under the final per-pair rule (commit `25db6a9`), the cross-pair check of XMO6 FC1 against FC2 is still pending, and the Ahuna-box colour thresholds do not exist yet (`results/practice/stack_colour_thresholds.json` is missing; Haulani colour must run first) (`preregistration.md` Open B1, B2).
- Claims: the C2 and C3 practice numbers are not final (C2 self-test and controls are in; no C3 number on the real square has been computed, `docs/lab_notebook.md`).
- DryRun: the end-to-end dry run has no result yet (Open A9 above).
- A final pass over `preregistration.md` (draft 0.9, not frozen) once the Open A and B lists are cleared, then the tag.

## Key decisions

- No global automated structure search: the detector gate failed, so there is no global structure limit; the Ahuna region, the Ahuna box and the Occator crater box are reviewed by eye instead, with fakes on a fixed size ladder (`docs/lab_notebook.md`; `preregistration.md` §1, §12 item 1).
- A tile is a candidate only when both reviewers label it artificial-looking, because the reviewer gate failed twice (`preregistration.md` §7).
- The two reviewers and the adjudicator run on three different AI models, since same-model reviewers' errors are not independent (`docs/lab_notebook.md`; `preregistration.md` Open A4).
- Limits use the one-sided 95% lower bound of measured recall, per type and size, and for lights, heat and gamma only for objects that would reach Tier A (`src/limits.py`; `preregistration.md` §9).
- The lights Tier A rule is 2 frames at 60 m/px or finer, or 3 frames at 150 m/px or finer, after an audit showed the plan's rule would give hundreds of chance pairs (commit `b1fb47c`; `preregistration.md` §12 item 28).
- The DLR DTM decides C1; if the HAMO DTM disagrees, C1 is inconclusive (commit `8199f31`).
- Radio keeps three separate routes — ASKAP images, ASKAP catalogue, VLASS — never merged; VLASS limits are divided by the 0.85 Quick Look flux scale (commit `728bf99`).
- Practice masks the Ahuna box, the Ahuna region and the Occator crater box in every stream (`preregistration.md` §3, Open A11).

## Blocked on the user

- CASDA login (optional): needed only for the ASKAP image route and its planet gate. Without it, Phase 5G reports the ASKAP catalogue and VLASS routes only (`preregistration.md` Open A8, A12; `docs/radio_access.md`).

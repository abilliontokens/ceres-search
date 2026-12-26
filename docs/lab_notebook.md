# Lab notebook

## 2026-12-26

- **Frame counts.** The XMO1 and HAMO geometry indexes list every image twice (FITS and IMG), and frames that straddle longitude 0 are listed as 0 to 360 degrees. After removing both effects the Ahuna box has 792 frames, not the 1,930 in the plan, and Haulani 868. Night frames past the terminator at Ahuna number 15 in XMO1, not 30.
- **Phase 0 gate.** DTM summit at -10.332, 316.055, 1.7 km from the gazetteer centre. LAMO frame FC21B0052858 needs a shift of 0.9 px and correlates at 0.93 with the DLR mosaic.
- **Angles.** Computed from the DTM and the index instead of ISIS phocube (40 s per frame). Against phocube on one frame the local incidence differs by -0.03 degree in the median and 1.2 degrees at the 95th percentile.
- **Occator square located** at 20.079 N, 242.042 E, about 470 m across, by matching PIA21925 to the DLR mosaic (r = 0.82).
- **The Occator square was looked at before the freeze.** The owner asked for the blurred parts of PIA21925 to be repaired. Seen: the square in PIA21925, in the 32 m mosaic and in three close-up frames. The C3 rules were already written in the plan and are not changed because of it. No C3 number was computed.
- **PIA21925 blur.** The smooth patches are 35 m per pixel fill between close-up frames, not motion blur. `src/vinalia.py` replaces them with other close-up frames aligned to the mosaic. In the published figure of the square, the bright strip along its lower side (the parts labelled 1 and 5) lies on such a fill strip. The strip is absent in single frames FC21B0095309 (2018-07-06, 5.4 m per pixel) and FC21B0096166 (2018-07-13, 7.7 m per pixel); the four-sided bright patch itself is present in both. Both have nearly the same sun angle, so they are not independent tests of the shape.
- **Angle check, second round** (`geometry.py` minus ISIS phocube, nearest-neighbour projection, degrees):

| Frame | Local incidence rms / 95% / max | Local emission rms / 95% / max | Pixels on the other side of the 80 degree incidence mask |
|---|---|---|---|
| LAMO FC21B0052858, 35 m per pixel, incidence 47 | 0.73 / 1.5 / 10.5 | 0.79 / 1.6 / 12.1 | 0.22% (mask covers 1.5%) |
| HAMO FC21B0042810, 149 m per pixel, incidence 16 | 1.58 / 3.2 / 43.3 | 1.68 / 3.4 / 49.5 | 0.003% (mask covers under 0.01%) |

  Medians are within 0.06 degree. The large single-pixel differences were not traced; one likely part is that ISIS samples the angles once per camera pixel and `geometry.py` once per 32 m map pixel. The HAMO frame has high Sun, so it hardly tests the mask.
- **Night frames, resolution cut.** The plan has no cut. Frames coarser than 1 km per pixel are left out: 1,964 approach frames (median 1,270 m) and 58 XMO4 frames (median 4,206 m), out of 4,085. The smallest lamp a frame can show grows with pixel area, so approach frames are about 3 times worse than the coarsest frames kept (XMO3, 719 m), 9 times worse than Survey (423 m) and 1,200 times worse than LAMO (37 m), before noise differences. 2,063 frames are kept, 175 of them for practice. The rule and these counts go into the pre-registration.
- **Radio.** Image limits stay empty without a CASDA login. The catalogue route is a separate, weaker method with its own gate; only snapshot 7 (SB51199) has a usable single-observation catalogue.
- **Clear-filter radiance unit corrected.** The archive label says W m⁻² sr⁻¹, but the values only make sense per nm (I/F 0.037 against 0.0001). `facts.md` said band-integrated until now; `lights.py` already uses per nm with a 371 nm width.
- **Lights and heat practised.** Lights: 50% recall is reached at 1 kW over all frames; 30 W is found every time in frames finer than 50 m per pixel. Heat: a 400 K spot of 90 m² is found at least half the time in LAMO cubes. Both pass their gate. The 311 practice light sources and 109 flagged heat pixels are false-alarm counts, not examined as candidates.
- **Structures gate FAILED.** On 6,170 global practice tiles the detectors find 3.7% of 12 px (420 m) blocks at 30% contrast, and 2.5% on Haulani; the gate is 50%. At a cut of 5% of tiles per detector the figure would be 54%, but the 0.22% cut was fixed in the plan and is not loosened. Following the plan, the global automated structure search stops and the result is reported as "Dawn's mosaic, searched this way, does not support a structure limit". The Ahuna box does not depend on the detectors because every one of its 784 tiles is reviewed; it goes ahead if the reviewers pass their own gate.
- **A blind reviewer invented labels.** The first run of practice reviewer 2 returned 240 rows, but nine sheets (006 to 014) held none of the printed IDs: 144 rows were made up after it loaded all sheets at once. The whole set is discarded and a new reviewer repeats it. The merge step now refuses any reviewer whose IDs do not match the sheets, new sheets avoid the characters 0, O, 1 and I, and the rubric asks for one sheet at a time.
- **Reviewer gate FAILED twice; the fallback applies.** Gate: at least 80% of fakes of 8 px or more, at most 2% of random real tiles, for each reviewer. All reviewers are AI agents.

| Round | Reviewer | Fakes found | Random real tiles flagged |
|---|---|---|---|
| 1 | R1 | 58/80 (72.5%) | 1/80 (1.25%) |
| 1 | R3 (replaces the discarded R2) | 67/80 (83.8%) | 2/80 (2.5%) |
| 2, revised rubric, new tiles | R4 | 51/80 (63.8%) | 4/160 (2.5%) |
| 2, revised rubric, new tiles | R5 | 58/80 (72.5%) | 3/160 (1.9%) |

  Both reviewers of a round agreeing: 55/80 fakes and 0/80 real in round 1, 49/80 (61%) and 2/160 (1.3%) in round 2. The rubric revision did not help. As the plan says, a tile is now a candidate only when both reviewers label it artificial-looking. Round 2 by type, both agreeing: blocks 15/16, grids 14/16, L-shapes 9/16, roads 8/16, disks 3/16.
- **The two real tiles both reviewers flagged in round 2** were checked in the mosaic: -47.787, 276.298 is a mosaic seam that cuts a crater; at -4.096, 277.808 there is a cluster of small craters and no grid that I can see. The reviewers of each round ran on the same AI model, so their errors are not independent and agreement is weaker evidence than it looks. For the main review the two reviewers must run on different models.
- **C1 validated on unseen shapes.** With a never-used seed and noise windows not used in tuning, 97 of 100 pyramids and 0 of 100 domes are flagged. History: 32/50 with the first noise model, 47/50 after the changes, 97/100 on new shapes. C1 is closed for tuning.
- **Design decisions before the freeze** (no main data seen for them): the Ahuna box review does not depend on detectors (784 tiles + 150 fakes on a fixed size ladder); all 400 Occator crater-box tiles and all non-overlapping tiles within 300 km of Ahuna are reviewed by eye, which replaces the failed detector route there; the two reviewers and the adjudicator run on three different AI models; the DLR DTM decides C1 and a different answer from the HAMO DTM makes it inconclusive.
- **Rubric 2.1.** A section on two-picture sheets was added because version 2 did not say how to label them. Classes and the artificial-looking rule are unchanged, so this is not a second revision of the gate. The dry run is its first test.
- **Citation errors corrected** in `facts.md` and `prior_work.md` (checked against Crossref and arXiv): the DOI given for De la Torre 2020 belonged to a review of airships (correct: 10.1016/j.actaastro.2019.11.013); the COSMIC VLASS paper is by Tremblay et al.; Lazio's title is "Solar System Technosignatures".
- **Limits use the lower bound of recall.** 3.0 / recall assumes that recall is known exactly. With a few dozen fakes it is not, so limits are quoted with the one-sided 95% lower bound of the measured recall.
- **Audit of lights, heat and gamma (AuditPower, before the freeze).** Main results:
  - The plan's Tier A rule for lights (PSF-like in 2 frames at the same ground point) would give about 370 to 580 chance pairs in the main run, because practice frames hold 2.6 false sources each. New rule: 2 frames both at 60 m per pixel or finer, or 3 frames all at 150 m per pixel or finer; positions on the HAMO DTM within 4 px of the coarser frame; detector positions at least 3 px apart; the point in shadow by a ray trace. Expected chance Tier A: 0.10.
  - Fake lamps had been blurred more than the camera blurs a point. With each filter's own PSF, recall at 10 kW falls from 0.957 to 0.789. Sub-pixel position can change a point's flux by up to 2x and is not modelled.
  - Night positions were 1.7 km off at the median (ellipsoid instead of terrain); now traced to the DTM.
  - The motion smear had been measured over the wrong interval; the corrected direction agrees with star trails in real frames.
  - The lamp radiance formula and the gamma geometry are right.
  - Single-detection recall cannot carry a limit, since the main run will hold thousands of single detections. Limits will be for steady sources that would have passed the full repeat rule.
- **Audit of the structure checks.** Sharp clear frames of Ahuna show the Sun from nearly one direction (spread at one point at most 12.2 degrees), so Tier A is out of reach for structures under roughly 300 to 600 m. The rule was not loosened. Absence in a frame counts against a candidate only if planted copies would have been seen there, and only frames that could count against a candidate can count for it.
- **Limits per size.** An early version pooled fake sizes, which let large fakes carry claims about small ones. Each size now stands on its own fakes.
- **Lean.** 30 theorems build; the axiom audit lists only propext, Classical.choice and Quot.sound.
- **A second radio route.** VLASS images are down at NRAO but served without a login by CADC. Four single-epoch snapshots hold Ceres (3 GHz, 2020 to 2025). All 15 planet controls are detected at 20 to 77 sigma. Ceres' position was not measured. Details in `docs/radio_access.md`.
- **Phase 2 data check (server, 2026-12-26).** `nice -n 15 .venv/bin/python src/fetch.py --workers 1 check` on ubuntu-shared, exit 0, verbatim: `frames: 2050 files, 8.63 GB, 0 bad, 0 without a published MD5 []`; `index: 26 files, 0.14 GB, 0 bad, 26 without a published MD5 []`; `static: 18 files, 12.05 GB, 0 bad, 4 without a published MD5 []`.
- **Disk guard (server, 2026-12-26).** `python src/diskguard.py --report` on ubuntu-shared, exit 0: `/home/abilliontokens/et-study/ceres-search: 46.23 GB used of 80 GB cap (57.8%)`. PC side: not recorded.

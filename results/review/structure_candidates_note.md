# Structure candidates after the blind review (2026-12-27)

A real tile counts as a candidate only when both review slots marked it `artificial-looking`. There were 0 such tiles in the Ahuna box (of 784), 1 in the Ahuna region (of 3,262) and 1 in the Occator box (of 400). Both candidates were labelled by css Opus (slot A) and Muse Ember (slot B). The adjudicator was anthropic/claude-sonnet-5-6, run as a separate agent with only the rubric and the one tile cut from its sheet (`ops/adjudicate.sh`, `data/review_ops/<set>/adjudication.csv`).

| Set | Tile (blind ID) | Reviewers | Adjudicator | Tier (candidates.py) |
|---|---|---|---|---|
| region | +02.458_320.121 (T43WRA) | A: dark L/chevron band, "likely shadowed polygonal crater rim"; B: dark angular bent bar | crater, confidence 3 | C (adjudicator natural class) |
| occator | +16.750_235.754 (CT8ZTK) | A: bright box with straight sides and corners; B: even-shade diamond patch with straight edges | artificial-looking, confidence 2 | B, size not measured |

## Occator box candidate CT8ZTK: what the frozen checks could and could not do

- The automatic feature pick (`checks.json` feature_px 119,73, lat 16.535) is not the feature the reviewers described. The feature is the bright polygon in the top left of the tile, near regional_occator line 4884, sample 3232 (lat 16.922, lon 235.631), about 1 km across. Under the preregistration, a person sets the feature position.
- `candidates.structure_checks` looks only in the `occator` projection set, and none of its frames covers this tile. The review sheets drew their second panel from the `occator` and `occatorbox` sets (`sheets.PROJ_DIRS`). Four `occatorbox` frames do cover the feature: FC21B0065225 (2016-05-11, 36 m/px), FC21B0082598 (2016-08-17, 35 m/px), FC21B0099469 (2018-08-12, 31 m/px) and FC21B0099924 (2018-08-15, 40 m/px, no data at the spot). This is a code defect found after the freeze. It is not patched, and is recorded here and for the amendment.
- In all four frames the Sun is at azimuth 101–106° (elevation 32–48°). Tier A needs two usable frames whose Sun azimuths differ by at least 20°. No such frame exists, so the candidate cannot reach Tier A even with the missed frames counted. The most the frames allow is "B, lighting-limited": the feature is seen in sharp (≤ 40 m/px) frames from three dates under one Sun.
- The operator's look at the mosaic and those frames (`data/review_ops/occator/adjudication/box_frames.png`): the same bright polygon with straight sides and a central low area appears on all three dates. That fits a small polygonal crater or a mesa. This is not a verdict. `verdict.txt` (look-alike, artifact, size, feature position) is left for the person who fills in the verdicts.

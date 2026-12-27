# Is there anything built on Ceres? What NASA's Dawn data can and cannot show

*Plain-language summary of `paper/main.pdf`, 27 December 2026.*

<!--
Sources of every number below (same as paper/main.typ):
  6 June 2015, "pyramid-shaped" ........ NASA Photojournal PIA19574
  4 km high, 21 x 13 km ................ docs/prior_work.md (Ruesch et al. 2016)
  115 by 113 km, 300 km ................ plan, Study areas
  784 / 3,262 / 400 tiles .............. results/main/candidates/{ahuna,region,occator}/cutflow_structures.csv
  32 / 35 m per pixel .................. preregistration.md section 3
  4.05 (512 m), 6.08 (256 m), pads ..... results/review/ahuna_limits.csv (n_max)
  T43WRA crater, CT8ZTK, 101-106 deg ... results/review/structure_candidates_note.md
  C1 0 of 50, inconclusive ............. results/claims/c1.json
  C2 233 of 401, p 0.582 ............... results/claims/c2.json, results/phase9/README.md
  C3 2 frames, 198 spots, p 1.0 ........ results/claims/c3.json
  lamps 17.0%, 4.93, 30 W .............. results/lights_coverage.json, results/main/phase6_lights.json
  heat half (50.35%), 3.55, 1,360 m2 ... results/main/phase6_heat.json
  23 heat places, 0.84 by chance ....... results/main/candidates/global/summary.json
  change 8 vs 7.27, 1 Tier A ........... results/main/candidates/ahuna/summary.json
  Tier A checks: 11/12/0, 21% vs 0.1% .. results/tierA/heat/items_verdict.csv, revisit_summary.json
  change place, NE view, 7 of 8 ........ results/tierA/change/report.md, passing_items.csv
  gamma no limit; 188 of 200 ........... results/main/phase6_gamma.json
  radio 5,050-28,300 W, 7,510 W ........ results/radio_vlass_measured.csv, results/radio_ceres_catalogue.csv
-->

## The question

In June 2015 NASA described a mountain on the dwarf planet Ceres as "pyramid-shaped". The mountain, Ahuna Mons, is about 4 km high and 21 by 13 km across, and planetary scientists explain it as an ice volcano. Two papers have since compared features on Ceres with artificial shapes. Nobody had measured how big or bright something built on Ceres would have to be before NASA's Dawn spacecraft could have seen it. That is what this study measured.

## How it worked

Nothing artificial is known to be on Ceres, so there is nothing real to test a search on. Instead we planted fake objects into the real data and counted how many the search found again: blocks, pads, roads, grids and L-shapes in the camera images; lamps on the night side; hot spots in infrared data; radioactive point sources in gamma-ray counts. Every rule was written down and frozen before the main data were opened.

Practice changed the plan. The computer search found only 3.8% of planted buildings among Ceres' craters, so instead two AI reviewers, running on two different AI models, looked at every image tile in three areas: a box of about 115 by 113 km around Ahuna Mons, the ground within 300 km of it, and Occator crater. A tile counted only if both models called it artificial-looking. These reviewers are AI models, not people.

## What we found

- **Around Ahuna Mons, in the sharpest images.** In 784 tiles at 32 m per pixel, the two reviewers never both flagged a tile. Judging by the fakes they did find, the 95% upper limit is 4.05 block-shaped objects 512 m long or larger, and 6.08 of 256 m or larger, if real ones look like the fakes. Blocks of 128 m and flat pads under 256 m across were missed too often to say anything.
- **Within 300 km of Ahuna.** The limits are much weaker there. One tile was flagged by both reviewers; a third AI model called it a crater.
- **Occator crater.** One tile was flagged by both reviewers: a bright patch about 1 km across with straight sides. The third model called it artificial-looking. It stays a "maybe" (Tier B). All four sharp images of it have sunlight from the same direction, so the check that rules out a trick of light cannot be done. A first look suggests a small crater with straight walls or a flat-topped hill; the author looked too and could not tell.
- **Is Ahuna Mons a pyramid? Inconclusive.** It fits a smooth dome better than any pyramid of 3 to 6 faces. But the ground around it is so rough that the test missed all 50 made-up sharp pyramids of its size, so it cannot rule a pyramid out either. Ten other domes on Ceres, scaled to Ahuna's size, score the same way: none looks like a pyramid, and every one comes out inconclusive.
- **Is the crater next to it an upside-down copy? No.** 233 of 401 other craters match Ahuna at least as well.
- **Is the Occator "square" unusual? No.** Its edges show in only 2 images, both lit the same way, and all 198 random comparison spots did as well.
- **Lights.** No light was seen twice in the same place. Night images sharp enough for that check cover little ground: in the 17% of the area around Ahuna that they do cover, the 95% upper limit is 4.93 steady lamps of 30 W or more. For the box around Ahuna itself and for Occator there is no lamp limit.
- **Heat.** In the half of the Ahuna box seen on two dates, the 95% upper limit is 3.55 hot spots of 1,360 m² at 400 K (about 130 °C). Elsewhere on Ceres, 23 places looked warm on two dates, where chance alone would give 0.84. An AI reviewer told to explain them away found an ordinary cause for all of them: they are sunlit slopes that the terrain map wrongly shows as facing away from the Sun, so they look warmer than expected. They were flagged twice because the spacecraft saw them twice under the same lighting; when it saw such places at a lower Sun angle, the flag never came back. 11 are explained and 12 probably explained, because no image shows them under a lower Sun. Under the frozen rules they still count, so outside the Ahuna box there is no heat limit.
- **Change.** One place in the Ahuna box passed every test for something that appeared or disappeared. A second AI reviewer found it is probably a trick of viewing angle: a small shadowed crater that looks darker only in the four images taken from the north-east, as do hundreds of other small craters in those images. A sharp later image taken from the south or east would settle it, and none exists.
- **Radioactivity.** The search over all of Ceres could not find any of the planted sources, even the strongest, so it sets no limit. A test aimed only at the centre of Ahuna Mons would have caught a source of 0.236 counts per second, as measured from 385 km, in 188 of 200 tries, and found nothing.
- **Radio.** Ceres was not detected in 4 snapshots by the VLA sky survey (2020 to 2025) or in 1 by the Australian ASKAP telescope (2023). That rules out a transmitter of more than 5.05 to 28.3 kW sending in all directions across the observed band at those moments (7.51 kW in the ASKAP snapshot). Ten more ASKAP snapshots need an archive account and give nothing.

## What this cannot tell you

- Something small, buried, roofed, the same colour as the ground, or switched off when Dawn looked would not be seen.
- Away from these three areas the search puts no size limit on buildings at all.
- Two AI models agreeing is not two people agreeing; both can miss the same thing.
- The 24 places that passed a strongest-level test (23 warm, 1 changed) were checked by AI reviewers, not people, and the checks were made after the fact. They found ordinary explanations, certain for 11 and probable for 13. The tests also taught us something: a second sighting only counts if it comes under different lighting and viewing angles.

So "no artificial object found" holds only with these limits attached: for the areas, sizes, powers and moments listed above, and nowhere else.

*Full paper: `paper/main.pdf`. Code, rules and lab notebook: github.com/abilliontokens/ceres-search. Review sheets and candidate dossiers: doi:10.5281/zenodo.25676753.*

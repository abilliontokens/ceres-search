# Is there anything built on Ceres? What NASA's Dawn data can and cannot show

*Plain-language summary. Draft of 26 December 2026, written before the main data were opened. Places marked **[open: ...]** are filled only after the main search has run; nothing in them may be guessed.*

<!--
Sources of every number below (same as paper/main.typ):
  6 June 2015, "pyramid-shaped" ........ NASA Photojournal PIA19574
  4 km high, 21 x 13 km ................ docs/prior_work.md (Ruesch et al. 2016)
  115 by 113 km ........................ plan, Study areas
  19 km crater ......................... plan, Study areas (Zeilnhofer and Barlow database)
  35 m per pixel ....................... plan, Phase 2
  11 radio snapshots, 2019 to 2026, about 15 minutes  results/radio_snapshots.csv
  1 W to 10 kW ......................... src/lights.py POWERS
  300 to 1000 K ........................ src/vir_heat.py HOT_K
  393 other craters .................... results/practice/claims_c2_controls.json n_valid
  792 frames ........................... results/paper_numbers.json, docs/lab_notebook.md
  420 m, 3.7%, 50% ..................... results/practice/structures_diagnostics.json
  64% to 84%, 80% ...................... results/paper_numbers.json reviewers; docs/lab_notebook.md
  15/16 blocks, 3/16 disks ............. results/paper_numbers.json reviewers.round2_both
  144 invented rows .................... docs/lab_notebook.md
  30 W, 50 m, 99.6% .................... results/practice/lights.json
  400 K, 90 m2 ......................... results/practice/heat.json
-->

## The question

In June 2015 NASA described a mountain on the dwarf planet Ceres as "pyramid-shaped". The mountain, Ahuna Mons, is about 4 km high and about 21 by 13 km across, and planetary scientists explain it as an ice volcano. Two papers have since compared features on Ceres with artificial shapes: a "square" in the bright spots of Occator crater, and the claim that a 19 km crater next to Ahuna Mons looks like an upside-down copy of the mountain.

Nobody had measured how big or bright something built on Ceres would have to be before NASA's Dawn spacecraft could have seen it. That is what this study measures.

## How it works

Nothing artificial is known to be on Ceres' surface, so there is nothing real to test the search on. Instead we plant fake objects into the real data and count how many the search finds again:

- **Buildings and roads.** Blocks, flat disks, roads, grids and L-shapes are drawn into Dawn's camera images, which show Ceres at 35 m per pixel. A computer picks out unusual-looking image tiles, and two AI reviewers look at the tiles without knowing which ones hold a fake.
- **Lights at night.** Fake lamps of 1 W to 10 kW are added to pictures of Ceres' night side.
- **Heat.** Fake hot spots at 300 to 1000 K (about 30 to 730 °C) are added to infrared measurements.
- **Radioactivity.** Fake point sources are added to Dawn's gamma-ray counts.
- **Radio.** Eleven short snapshots by an Australian radio telescope happened to include Ceres between 2019 and 2026. They can show whether Ceres was transmitting at those moments.

All the rules were written down before the data were opened, then practised on parts of Ceres far from the targets. The main target, a box of about 115 by 113 km around Ahuna Mons, stays unopened until the rules are frozen. It is covered by 792 close-up camera frames.

## What practice already showed

Practice changed the study, and the failures are part of the result.

- **The computer search does not work on Ceres' craters.** It found only 3.7% of planted 420 m blocks; the plan required 50%. Ceres is so covered in craters that one more square shape barely stands out. As the plan says, the automated search of the whole of Ceres stops here. Around Ahuna Mons every image tile is looked at, so that part goes ahead.
- **The AI reviewers miss some shapes.** In two rounds they marked between 64% and 84% of the fakes as artificial-looking; the plan required 80%. They catch blocks and grids well (both reviewers agreed on 15 of 16 blocks) but often miss flat disks (3 of 16). From now on, a tile counts as a candidate only if two reviewers agree. One reviewer made up 144 answers for pages it had not looked at; its work was thrown away and the checks were tightened.
- **Lights and heat are easier.** In the sharpest night pictures (finer than 50 m per pixel) a lamp giving out 30 W of light was found 99.6% of the time. In the closest infrared data a hot patch of 90 m² at 400 K (about 130 °C) was always found.
- **One target was seen early.** The Occator "square" was looked at while locating it, before the rules were frozen. Its test had been written down earlier and was not changed.

## What we found

**[open: main result in one or two sentences; written after the main search.]**

- **Around Ahuna Mons:** **[open: whether any tile was marked artificial-looking by both reviewers, and the smallest building size the search would have caught.]**
- **Is Ahuna Mons a pyramid?** **[open: verdict of test C1: pyramid-like, dome-like or inconclusive.]**
- **Is the crater next to it an upside-down copy?** **[open: verdict of test C2 and how unusual the match is among 393 other craters.]**
- **Is the Occator square unusual?** **[open: verdict of test C3.]**
- **Lights, heat and radioactivity:** **[open: smallest lamp, hot spot and gamma-ray source the search would have caught at Ahuna Mons.]**
- **Radio:** **[open: transmitter power limits for the 11 snapshots, or "not measured" if image access is not available.]**

## What this cannot tell you

- Something small, buried, shielded, the same colour as the ground, or switched off when Dawn looked would not be seen.
- Away from Ahuna Mons the search cannot put a size limit on buildings, because the computer search failed its test.
- The radio snapshots last about 15 minutes each. A transmitter that was off, or not pointed at Earth, at those moments would not show.
- A null result means "nothing above these limits", not "nothing there".

**[open: one closing sentence on what the limits mean, written after the main search.]**

*Full paper: `paper/main.pdf`. Code, rules and lab notebook: github.com/abilliontokens/ceres-search.*

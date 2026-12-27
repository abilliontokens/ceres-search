// ============================================================================
//  Ceres search: a pre-registered search of Dawn data for technology on Ceres
//  Typst source.  Build (server):  ~/.local/bin/typst compile paper/main.typ paper/main.pdf
//  Figures:  .venv/bin/python src/figures.py   (practice results and metadata only)
// ============================================================================
//
//  STATE (2026-12-27): practice sections written before the freeze; main results, limits,
//  conclusions and abstract filled after it from the committed result files, each number
//  with its source file in a comment. The C1 reference-dome fits (results/claims/domes.json,
//  amendment A2) were added by the operator after the run ended.
//
// ----------------------------------------------------------------------------
//  WHERE EVERY NUMBER IN THE TEXT COMES FROM
//  plan = D:/ET Plans/Plan-26-Ceres.md; nb = docs/lab_notebook.md; pw = docs/prior_work.md;
//  facts = docs/facts.md; pn = results/paper_numbers.json (written by src/figures.py from
//  the geometry indexes, the tile tables and the committed review files); P = results/practice/.
//
//  Abstract and introduction
//    PIA19574 caption "pyramid-shaped", 6 June 2015 ........... NASA Photojournal page (refs.bib pia19574)
//    Ahuna about 21 x 13 km, about 4 km high, angle of repose .. pw (Ruesch et al. 2016 row)
//    163 volunteers; SURF 87, SIFT 56, ORB 52, Canny 17, <= 3 .. pw (De la Torre rows)
//    Crater B 19 km, 18 km north-west, -8.47, 315.30 .......... plan "Study areas"
//    Lazio table "about 0.5 km" ............................... pw (Lazio row)
//    11 radio snapshots ....................................... results/radio_snapshots.csv
//    abstract 3.8%, 50%, 64-84%, 80%, 300 W 100% / 30 W 88% (<50 m), 400 K 1,370 m2 0.943,
//      4.13 counts/s 0.765 (Phase 6 self-test, 7 sigma), 5.1% .. same sources as the practice results below
//  Data
//    LAMO mosaic 35 m/px, 84,376 x 42,187 px .................. plan Phase 2 table
//    HAMO DTM 137 m/px; DLR 32 m/px, heights about 1.5 m ....... plan Phase 2 table
//    VIR about 94 m/px in LAMO; IFOV ........................... facts (f)
//    RACS/VAST beams 8 to 25 arcsec ........................... facts (d)
//    VLASS 2.5 arcsec, 3.0 GHz, 2.07 GHz; CADC; NRAO 404 ....... docs/radio_access.md; prereg 6.11 (commit 69a20ae, 728bf99)
//    RACS-mid1 collection 60982, 1.82 GB ...................... prereg 6.11 and 14
//    Ahuna box, region 300 km, gazetteer centre, practice boxes  plan "Study areas"; src/frames.py AREAS
//    Occator crater box 15-25 / 235-245, 1 deg square box ...... prereg 3 (src/frames.py:25, :72)
//    plan's 1,930 frames and the two causes .................... nb "Frame counts"
//    792 / 868 / 375 frames; 204, 192, 241, 59, 48, 48 ......... pn frames.day_le_200m_by_area(_volume)
//    1,964 + 58 of 4,085; 2,063 kept, 175 practice ............. nb "Night frames, resolution cut"; pn frames
//    84 night frames touch the Ahuna box ...................... pn frames.night_touching_ahuna_box
//    15 XMO1 night frames at Ahuna ............................ nb "Frame counts"
//    139,074 tiles; 125,130 / 12,962 / 655 / 327; 6,170 ........ pn tiles
//    784 / 1,600 / 1,936 regional tiles ........................ pn tiles
//    3,262 region tiles; 400 Occator tiles ..................... prereg 3, 10 (sheets.py plan, commit 23681b2)
//    44,594 craters ........................................... pw (Zeilnhofer and Barlow row)
//    reflectance 0.037 against 0.0001; 371 nm; F2-F8 widths ..... facts (e); prereg 6.8; nb "Clear-filter radiance unit corrected"
//    8.9 keV per channel; channels 56 to 303 ................... facts (b); src/gamma.py CHANNELS and docstring
//    radio table (SBID, MHz, mid time, AU, offset) ............. results/radio_snapshots.csv (bd8edfe)
//    15 and 12 minute scans ................................... results/radio_snapshots.csv column minutes
//    VLASS table V1-V4 (epoch, time, AU, window, thermal) ...... results/radio_vlass_snapshots.csv (69a20ae); prereg 6.11
//  Methods (all from preregistration.md draft 0.9 at 305963c, section given; plan where it agrees)
//    blinding, what was seen before the freeze ................ prereg 2, 3, 5
//    registration 0.4 / 25 px / 1 px; 12 bits; 0.15 px ......... prereg 6.1, 12 item 30 (cab3358), item 35
//    tiles, polar k, Sun elevation 10-45, 0.2 fallback ......... prereg 6.2, 12 item 33
//    D1 512 tiles PCA, 2 M bank, 1.55 M practice; D2 300 longest prereg 6.3, 12 item 16
//    review cut 300 tiles = 0.22% .............................. plan 3.4 and Phase 7
//    fake table; 0.6 px; 48 px median; 0.25; 35 m ............... prereg 6.4; src/fakes.py
//    review sets 784/160/118, 400/64/58, 3,262/160/214; ladder .. prereg 10 (sheets.py plan, 23681b2)
//    rubric 2.1, 3 px, four kinds; batches of 5 ................ prereg 6.5 (e895d07); docs/review_rubric.md (c8c4afe)
//    reviewer models A/B/adjudicator; void batches ............. prereg 6.5, 12 item 19 (23681b2)
//    usable frame 4 px, 75 deg, 90% in 17 x 17; absence test z 5, 0.42%  prereg 10
//    limits per size, this size or larger, ladder average ...... prereg 9 (src/limits.py, 0c42e16)
//    stack factors 4/2/1; change rule; 4 steps; bar 7.64 ....... prereg 6.6, 10 (stack_bars.json, 083f493)
//    glints beta grid 17 steps, 5 frames, 16 px, 100 raw; bar 21.65  prereg 6.6, 10 (083f493)
//    background by area and exposure; null p ................... prereg 10 (candidates f2edfe9)
//    colour thresholds 11.55 / 20.47; XMO6 skipped ............. results/practice/stack_colour_thresholds.json (083f493); 4a09cf1
//    stack sensitivity sizes and contrasts ..................... prereg 6.6
//    lights mask, 1.48 DN / 1.14 DN, smear, PSF diameters ....... prereg 6.8; facts PSF and noise rows
//    DTM ray trace 1.7 / 6.6 km, night rule, hot pixels ........ prereg 6.8, 12 item 8 (456b7f3)
//    repeat k = 4; 1.52 / 3.53 / 4.29 px on 334,153 pairs; 0.10  prereg 6.8, 12 item 26 (b1fb47c)
//    heat median, sample 108, -32767, 17.08 / 20.56 K, 2 VIR px  prereg 6.9, 12 items 9, 29
//    spectra windows, 11,900 spots, 0.42%, 0.01, 1.0 km, 40 .... prereg 6.12 (3effb5d, ddd61e3)
//    gamma row cuts, model terms, U^2/I, 33.8 vs 34.0, 20 deg ... prereg 6.10, 12 item 10
//    radio four methods; k90; placebos 10/5/5; VLASS 0.85; LoTSS; EIRP from S_lim - thermal, 0 W if <= 0  prereg 6.11, 12 item 11 (420c5f9, 2f5f606, 728bf99, 305963c)
//    C1 window, 0.25 km, matched pyramids, DLR decides ......... prereg 11 (8199f31)
//    C2 Crater B 3153-084, HAMO summit, 0.2 km base grid, crater warped onto Ahuna; phantom 7.28 / 16.47 km, 40 km, 500 px  prereg 11 (8199f31, 305963c)
//    C3 0.47 km, 80%, edge density +-20%, p_chance ............. prereg 11, 12 items 14, 25
//    Tier rules ............................................... prereg 10
//    N_max = 3.0 / recall_low; 0.74 / 0.47 ...................... prereg 9; src/limits.py
//  Practice results
//    summit -10.332, 316.055, 1.7 km; FC21B0052858 0.9 px, 0.93  nb "Phase 0 gate"
//    angle table, 40 s per frame, 0.22% / 1.5% ................. nb "Angles", "Angle check, second round"
//    registration 819/868, 37 + 12; 818 old; 693/792; 214/375 .. P/stack_register_haulani.json (083f493); prereg Open B1
//    pair offsets 0.15/0.27/0.45, 0.14/0.25/0.41; pair counts .. prereg Open B2
//    FC1/FC2 0.14 / 0.22 / 0.50 on 80 pairs .................... P/stack_xmo6_fc1_fc2_offsets_ahuna.csv (083f493)
//    detector gate 3.8% (0.0375) / 0 of 40 ..................... pn detector_gate_recall_12px_block_30pct (regenerated from b63b545)
//    1%, 5%, 10% cuts: 12.5/32.5, 53.7/67.5, 73.8/77.5% ......... P/structures_diagnostics.json (32ed28a, before the b63b545 rerun)
//    D1 cut 3.98 ............................................... P/structures_diagnostics.json cut.d1_z; prereg 7
//    by type 0 to 7.5% / 8.8%; 12 px +50% 25% / 20%; glints 80% / 100%  P/structures_recall_{practice,haulani}.csv (b63b545)
//    999 polar tiles; r 0.51-0.83 -> 0.82-0.94; 43% ............ prereg 12 item 33
//    reviewer table and by-type counts ......................... pn reviewers; nb "Reviewer gate FAILED twice"
//    144 invented rows of 240, nine sheets ..................... nb "A blind reviewer invented labels"
//    three IDs repaired ........................................ pn reviewers.R3.ids_corrected
//    two real tiles flagged in round 2 and what they are ....... nb; prereg 7
//    16% to 36% missed ......................................... pn reviewers (R3 83.8%, R4 63.8%)
//    Sun azimuths 69-83, 7.8 / 12.2 deg, XMO6 57, HAMO 10-352 ... prereg 10 "Lighting limit"
//    two-panel trial 24 + 16; Occator 20 frames 14/4/2 ......... prereg Open B3
//    dry run 20/20, 0/140, 447 frames, 1,290 copies, per model  P/dryrun.json (d3173aa); prereg 7
//    feature pick 5.8-11.0 px; heights 93-156 vs 192 m ......... prereg 7 (d3173aa)
//    change cut-flow 385, 5,601, 3,814, status counts, 343/86/6/0  P/stack_change_haulani_cutflow.json (083f493); prereg 7
//    change recall 2-25%, 24.5%, 17/16%, detection 97-100% ..... P/stack_sensitivity_full_haulani.csv, stack_sensitivity_haulani.csv (083f493)
//    crater-wall shadows 18-25 deg ............................. prereg 7 (Stack report)
//    glint cut-flow 3,168, 111, 9/4/4/0, 395 in 8 frames ....... P/stack_glint_haulani_cutflow.json (083f493)
//    glint recall 0/18/39/64/70% ............................... prereg 7 (stack_sensitivity_full_haulani.csv)
//    background self-test 2/4, 4.0/2.0, p 0.57/0.59, null, 1.0  P/background_selftest.json (5ca75cf)
//    spectra Haulani signs; 0.42/0.34/0.36%; 0.43/0.23 ......... prereg 6.12; P/spectra.json (91b2b04)
//    lights 175/120/55; 1,170; single recall by power .......... P/lights.json recall (5dab2bd)
//    lights by pixel class 88% / 100% / 95% / 48%; 28/20/65 frames  P/lights.json recall_by_class.m_px
//    lights clear 58% and colour 3% at 100 W ................... P/lights.json recall_by_class.filter
//    lights PSF 0.96 -> 0.79; 0.78 -> 0.46; 46% ................ prereg 6.8, 12 item 27 (456b7f3)
//    lights 312 sources, 2.6 mean, 0 median, 50 frames; 1 and 71; 8; 0 sunlit  P/lights.json
//    lights Tier A relaxed 0.041/0.500/0.776/0.929, 7.3/4.3/3.4; 400 pts, 98  P/lights.json tier_a
//    coverage 5.1 / 3.5 / 17.0 / 0%, 20,000 and 4,000 points ... results/lights_coverage.json (5dab2bd)
//    heat 111 cubes, 1,730,399 px, 2.45 K, 17.08 / 20.56 K ...... P/heat.json (5dab2bd)
//    heat 109 px in 19 cubes; 10.4% / 15.6% reflected; 0 saturated  P/heat.json
//    heat table (pixel areas and 50% areas) .................... P/heat.json by_phase
//    heat Tier A Haulani/Ikapati recalls, clusters, areas ...... P/heat.json tier_a; prereg 7
//    heat chance 0.0, 200 trials, 0.57-5.68 km ................. P/heat.json chance_tier_a
//    gamma 11,134 / 11,126 / 8; 68 parameters; 1.31 ............. P/gamma.json phases.CSH (5dab2bd)
//    gamma 2.24, 4.3, 45, 1.38, 1.35 ........................... prereg 2, 12 item 10
//    gamma 200 shuffles, median 20.7, threshold 43.2; 0.59 ..... P/gamma.json
//    gamma practice fakes (description only, never a limit) .... P/gamma.json fakes
//    gamma Phase 6 self-test 0.765 / 0.92 at 7 / 8 sigma; fixed 0.935 at 5 sigma  P/phase6_selftest_gamma.json (10766bb); prereg 9, 13 (1898a0d)
//    gamma Haulani stand-in TS 0.10 ............................ prereg 6.10
//    radio 18 Saturn, 12 Mars, 17 Vesta, 14 Pallas, 10 Hygiea .. results/radio_snapshots.csv
//    radio placebos 10 / 5 / 5 ................................. results/radio_placebos.csv
//    radio 5 Saturn at 53.0-93.0 sigma within 1.0 arcsec ...... results/radio_controls_catalogue.csv
//    radio Mars expected 5.6 and 0.8 sigma .................... results/radio_controls_catalogue.csv
//    radio k90 = 6, 624 sources, 10 epochs, 77% ................ results/radio_catalogue_completeness.json; prereg 12 item 11
//    RACS-mid1 25-89 sigma, 0 of 4 placebos .................... results/radio_racsmid_controls.csv; prereg 6.11
//    VLASS 4/4, 15 at 20-77 sigma, 0.6-1.8, placebos 3.4, 52 refs 3.2, 3%, 0.12, rms 0.152  results/radio_vlass_measured.csv (69a20ae); prereg 6.11
//    C1 32/50 -> 47/50 -> 97/100, 0/100, seed 914000000, 87-93 m, slopes 25-45  P/claims_validation.json (8199f31); prereg 12 item 12
//    C1 blur 12, 1, 0, 0 of 12; rough 2/10 ..................... P/claims.json (c082138)
//    C1 out of family pit 0/7, lobe 0/7, eroded pyramid 0/6 ..... P/claims_oof.json (2828119)
//    C1 844 km2 inconclusive; noise scale 0.995 / 1.014 ......... prereg 11
//    C2 S = 1.00 own copy; under 0.2 against noise; 0.3 ........ tests/test_claims.py; prereg 11
//    C2 401 of 401 after the lon wrap fix (393 before), 1 removed; stand-in -0.219 / 0.373 / 0.795  P/claims_c2_controls.json (d402d89); prereg 11
//    C3 20.079 N 242.042 E, 470 m, r 0.82 ..................... nb; docs/occator_square.csv
//    C3 FC21B0095309 5.4 m, FC21B0096166 7.7 m, 35 m fill ...... nb "PIA21925 blur"
//    C3 trial 11/49, 154/199, 0.775, 13.4% ..................... P/claims_c3_trial.json (2828119)
//  Limits
//    16 px = 560 m; 15% to 50% contrast ........................ plan 3.5 (35 m pixels)
//    0.74 / 0.47 for 10/10 and 4/4 ............................. prereg 9
// ----------------------------------------------------------------------------

// ----------------------------------------------------------------------------
//  helpers
// ----------------------------------------------------------------------------
#let rule = table.hline(stroke: 0.6pt)
#let thin = table.hline(stroke: 0.3pt)

// ----------------------------------------------------------------------------
//  page and text setup (as in palomar-now)
// ----------------------------------------------------------------------------
#set page(
  paper: "a4", margin: (x: 2.3cm, y: 2.4cm), numbering: "1",
  header: context {
    if counter(page).get().first() > 1 [
      #set text(size: 8pt, fill: luma(110))
      Ceres search: Dawn data around Ahuna Mons #h(1fr) pre-registered study, not peer reviewed
    ]
  },
)
#set text(font: "Libertinus Serif", size: 10.5pt, lang: "en")
#set par(justify: true, leading: 0.62em, spacing: 0.9em)
#set heading(numbering: "1.1")
#show heading.where(level: 1): set text(size: 13pt)
#show heading.where(level: 1): set block(above: 1.6em, below: 0.8em)
#show heading.where(level: 2): set text(size: 11pt)
#show heading.where(level: 2): set block(above: 1.3em, below: 0.6em)
#set math.equation(numbering: "(1)")
#show figure.caption: set text(size: 9pt)
#show figure.caption: set align(left)
#set figure(gap: 0.8em)
#set table(stroke: none, inset: (x: 5pt, y: 3pt))
#show table: set text(size: 9pt)
#show table: set par(justify: false)
#show raw: set text(size: 0.9em)
#show link: set text(fill: rgb("#0b4f8a"))
#show cite: set text(fill: rgb("#0b4f8a"))
#show ref: set text(fill: rgb("#0b4f8a"))

// ----------------------------------------------------------------------------
//  title block
// ----------------------------------------------------------------------------
#set document(title: "A pre-registered search of NASA Dawn data for technology on Ceres, centred on Ahuna Mons", author: "Jimmy Munson")
#align(center)[
  #text(size: 17pt, weight: "bold")[A pre-registered search of NASA Dawn data for technology on Ceres, centred on Ahuna Mons]
  #v(0.6em)
  #text(size: 11pt)[Jimmy Munson]
  #v(0.1em)
  #text(size: 9pt)[Independent Researcher \ #link("mailto:james@909s.click")[james\@909s.click]]
  #v(0.1em)
  #text(size: 9pt)[#link("https://github.com/abilliontokens/ceres-search") \ Data archive: #link("https://doi.org/10.5281/zenodo.25676753")[doi:10.5281/zenodo.25676753]]
  #v(0.3em)
  #text(size: 9pt, fill: luma(90))[#datetime(year: 2026, month: 12, day: 27).display("[day padding:none] [month repr:long] [year]"). Pre-registered study, frozen at the tag prereg-freeze-v1. Not peer reviewed.]
]

#v(1.2em)
#block(width: 100%)[
  #set par(justify: true)
  #align(center)[*Abstract*]
  NASA once captioned an image of Ahuna Mons, a 4 km high mountain on the dwarf planet Ceres, as "pyramid-shaped", and two papers have compared Ceres features with artificial shapes. Nobody has measured how large or bright an artificial object on Ceres would need to be for the Dawn data to show it. We describe a pre-registered search that measures this with planted fakes: blocks, disks, roads, grids and L-shapes in the camera mosaics, lamps in night-side frames, hot spots in infrared spectra, gamma-ray point sources in the GRaND counts, and transmitters in 15 radio survey snapshots that contain Ceres. It also tests three claims: that Ahuna Mons is a pyramid, that the 19 km crater beside it is an inverted copy of it, and that a "square" in Occator crater is a geometric outlier.

  Practice on data away from the targets changed the study before the main data were opened. The automated detectors found 3.8% of 420 m blocks at 30% contrast, where the plan required 50%, so there is no global structure search. Instead every tile of the Ahuna box, of the ground within 300 km of Ahuna and of the Occator crater box was read by two AI reviewers running on two different models, and a tile became a candidate only when both called it artificial-looking, because in two practice rounds no reviewer met both of the plan's targets for recall and false alarms.

  In the 784 tiles of the Ahuna box, at 32 m per pixel, no tile was called artificial-looking by both reviewers. From the planted fakes, the 95% upper limit there is 4.05 blocks 512 m or longer, 6.08 blocks 256 m or longer and 4.05 grids, at 30% contrast; blocks of 128 m and disks under 256 m were found too rarely to give a limit, and the limits around Ahuna and in Occator are weaker. One Occator tile is Tier B and awaits a check by a person. Ahuna Mons fits a smooth dome better than any cone of 3 to 6 faces on both terrain models, but on ground as rough as its surroundings the test flagged none of 50 sharp synthetic pyramids, so the pre-registered verdict is "inconclusive". Crater B is not an unusual match ($p$ = 0.582 against 401 craters), and the Occator square is not a geometric outlier. Steady lamps can be limited only where night frames overlap: in the 17.0% of the Ahuna region they cover, fewer than 4.93 lamps of 30 W or more in band; the Ahuna box has no lamp limit. In the half of the Ahuna box that VIR saw on two dates, fewer than 3.55 hot spots of 1,360 m² at 400 K. The global gamma-ray scan gives no limit. In 4 VLASS snapshots Ceres was not detected, which limits an isotropic transmitter to 5,050 to 28,300 W over 2.07 GHz; one VAST snapshot gives 7,510 W over 288 MHz, and the other 10 ASKAP snapshots give nothing. Under the frozen rules 23 heat places, against 0.84 expected by chance, and one change place reach Tier A. Two AI reviewers, told to explain them away, found ordinary causes for all 24: the heat places are sunlit slopes that the terrain model tilts away from the Sun, seen twice under the same geometry, and the change place is a small shadowed crater that looks darker only when viewed from the north-east. 11 heat places are explained and 12 heat places and the change place probably explained; none is left unexplained.
]

#v(0.4em)

// ============================================================================
= Introduction <sec:intro>

On 6 June 2015, early in its survey of Ceres, the Dawn spacecraft photographed what NASA's caption called "an intriguing pyramid-shaped mountain protruding from a relatively smooth area" @pia19574. The mountain is Ahuna Mons. Later images and topography showed a dome about 21 by 13 km across and about 4 km high, with flanks at the angle of repose, which Ruesch et al. interpret as a young cryovolcano @ruesch2016. Its flanks are rich in carbonates @zambon2017, older domes of this kind seem to have relaxed and faded @sori2017, and its survival points to a slurry-bearing mantle below @ruesch2019. The natural explanation is well developed.

Two papers by De la Torre asked the other question. In the first, 163 volunteers without astronomy training and a neural network trained on square and triangle shapes both found a "square inside a triangle" in the Vinalia Faculae of Occator crater; the author concludes that it is most probably a play of light and shadow, and the paper is mainly about perception @delatorre2020. The second compared Ahuna Mons with a 19 km crater 18 km to its north-west, here called Crater B, using SIFT, SURF, ORB and Canny feature matching. It reports 87 SURF, 56 SIFT, 52 ORB and 17 Canny matches between the two, against at most 3 for one control crater @delatorre2022. With one control there is no way to say how unusual that is.

What is missing is a measured limit. Lazio's review of solar-system technosignatures lists Ceres at about 0.5 km in its table of searched resolution, which is a typical image resolution, not a tested detection limit @lazio2026. Henrique, Sheikh and Fields write that "no quantifications of this sort have yet been made" for surface artifacts anywhere in the solar system @henrique2026. The closest method is a variational autoencoder run on lunar images, which recovered Apollo and Surveyor hardware but was not turned into a size limit and was not applied to Ceres @lesnikowski2024. The seti-tools ledger of technosignature searches had no Ceres row when we checked on 26 December 2026 @norton_ledger. In radio, technosignature searches of the large continuum surveys have targeted stars @tremblay2025 @croft2026, and we found no search at the position of an asteroid.

No spacecraft has landed on Ceres, so there is no known artificial object to calibrate against. Every limit in this study therefore comes from fakes planted into the real data and recovered by the same pipeline that searches it. The rules, thresholds and review budgets were written in a plan before any data were downloaded, practised on areas away from the targets, and were frozen in `preregistration.md` before the main data were opened. @tab:questions lists the questions.

#figure(
  table(
    columns: (auto, 1fr, 1fr),
    align: (left, left, left),
    rule,
    table.header([*Q*], [*Question*], [*Output*]),
    thin,
    [Q1], [Is there an artificial-looking structure near Ahuna Mons (within 300 km), reviewed tile by tile after the detectors failed?], [Candidate table; size limit per fake type over the searched area],
    [Q2], [The same at full resolution inside the Ahuna box and the Occator crater box], [The same for those areas],
    [Q3], [Did anything appear, disappear or glint at Ahuna between 2015 and 2018?], [Change and glint lists with sensitivity],
    [Q4], [Is Ahuna Mons a pyramid? Is Crater B an inverted copy of it? Is the Occator square a geometric outlier?], [Three verdicts with controls],
    [Q5], [Is there a light on the night side, a hot spot in daylight, or a gamma-ray point source?], [Candidates; limits in watts, in square metres at a temperature, and in counts/s],
    [Q6], [Was Ceres transmitting during any of 11 ASKAP and 4 VLASS radio snapshots?], [Flux and transmitter-power limits, per method, never merged],
    rule,
  ),
  caption: [The pre-registered questions.],
) <tab:questions>

The practice phase reported two failed gates, one of them failed again after a revision, and the plan's response to each; those sections were written before the freeze and are kept as they were, apart from tense. The main results (@sec:results) were written after it from the committed result files.

// ============================================================================
= Data <sec:data>

All Dawn data come from the Small Bodies Node of NASA's Planetary Data System @pds_dawn. Coordinates are planetocentric, east-positive and 0 to 360°, with the prime meridian through crater Kait; distances use the 470 km reference sphere. @tab:data lists the products.

#figure(
  table(
    columns: (1.4fr, auto, 1fr),
    align: (left, left, left),
    rule,
    table.header([*Product*], [*Resolution*], [*Use*]),
    thin,
    [LAMO global clear mosaic (equatorial, 84,376 × 42,187 px) and two polar mosaics @roatsch2017], [35 m/px], [Ahuna region tiles; D2 ranking tiles for C2 and C3],
    [HAMO global DTM and polar DTMs @roatsch2016], [137 m/px], [Sun direction per tile; C1 reference domes and check; C2; night ground points; VIR shape],
    [DLR LAMO regional DTMs and mosaics: Ahuna Mons, Haulani, Ikapati, Occator], [32 m/px; heights to about 1.5 m], [Ahuna box and Occator tiles; C1; C3; practice],
    [Framing Camera L1B frames @sierks2011 @schroeder2013 over the Ahuna box, Haulani box and Occator target], [200 m/px or finer], [Change, glints, colour, second view of each Ahuna box and Occator tile],
    [Framing Camera night frames], [1 km/px or finer], [Lights],
    [VIR infrared L1B cubes @desanctis2011 (HAMO, LAMO, XMO6, XMO7)], [about 94 m/px in LAMO], [Heat; spot spectra in dossiers],
    [GRaND L1B gamma-ray spectra and geometry @prettyman2011], [about 1.5 × altitude], [Gamma-ray point sources],
    [GRaND thermal + epithermal neutron count map], [], [Residual at Ahuna (description)],
    [Crater database of Zeilnhofer and Barlow @zeilnhofer2021], [44,594 craters], [C2 control craters],
    [Gazetteer of Planetary Nomenclature @gazetteer], [], [Feature positions],
    [RACS @mcconnell2020 @duchesne2023 and VAST @murphy2021 @deruiter2026 images and component tables from CASDA], [8 to 25″ beams], [Radio: ASKAP image and catalogue methods],
    [VLASS Quick Look images @lacy2020 @gordon2021 from CADC], [about 2.5″ beam, centred at 3.0 GHz, 2.07 GHz wide], [Radio: VLASS method],
    [RACS-mid1 per-observation component table (CSIRO collection 60982)], [], [Radio: snapshot 2 only],
    [JPL Horizons positions], [], [Radio positions],
    rule,
  ),
  caption: [Data used. The volumes and file URLs are listed in `src/fetch.py`, which records sizes and checksums in its download manifests.],
) <tab:data>

*Study areas.* The Ahuna box is latitude −17° to −3°, longitude 308° to 322° E, the exact extent of the DLR Ahuna DTM. The Ahuna region is everything within 300 km of the gazetteer centre of Ahuna Mons (−10.4778°, 316.1996°) outside the box. Crater B is the database crater nearest −8.47°, 315.30°, 19 km across. The Occator target has two parts: the crater box (15° to 25°, 235° to 245° E), whose DLR tiles are reviewed, and a 1° box around the square, whose frames feed the C3 frame test and the frame-stack streams. Practice used the Haulani box (−3° to 17°, 0° to 20° E), the Ikapati box (22° to 44°, 32° to 54° E) and a hashed 1 in 20 of the global tiles outside the Ahuna region, the Ahuna box and the Occator crater box. @fig:map shows the areas.

*Frames.* Frames are chosen from each volume's geometry index by footprint and by a resolution of 200 m per pixel or finer. The plan expected 1,930 frames in the Ahuna box. The XMO1 and HAMO indexes list every image twice, once for each file format, and frames that cross longitude 0 are listed as spanning 0° to 360°. With both corrected, the Ahuna box has 792 frames (204 HAMO, 192 LAMO, 241 XMO1, 59 XMO2, and 48 XMO6 from each of the two cameras), the Haulani box 868 and the Occator target 375.

*Night frames.* A frame is a night frame when a corner or its centre lies more than 100° from the subsolar point on the sphere and the emission angle is under 80°. The plan set no resolution cut. We left out frames coarser than 1 km per pixel (1,964 approach frames and 58 XMO4 frames out of 4,085), because the smallest lamp a frame can show grows with pixel area. That keeps 2,063 night frames, 175 of them for practice. 84 of the kept frames touch the Ahuna box, and Ahuna Mons itself lies past the terminator in 15 XMO1 frames.

*Tiles.* The global tile table has 139,074 tiles: 125,130 in the global area, 12,962 in the Ahuna region, 655 in the Ahuna box and 327 in the Occator crater box. 6,170 of the global tiles are practice tiles. The DLR regional mosaics give 784 tiles in the Ahuna box, 1,600 in Haulani and 1,936 in Ikapati. The Ahuna region is reviewed on 3,262 non-overlapping global tiles (every other row and every other centre of the global grid, tiles over half missing dropped). The 400 Occator tiles reviewed fill the crater box at 32 m per pixel.

*Units.* Framing Camera clear-filter radiance is used per nanometre, although the archive label gives W m⁻² sr⁻¹. Read per nanometre, Haulani frames give a reflectance of 0.037, in line with the colour filters; read as band-integrated they would give 0.0001. Lamp powers therefore use the nominal 371 nm width of the clear filter (the widths used for F2 to F8 are 43, 44, 45, 86, 36, 42 and 40 nm). VIR radiance is per micrometre. GRaND L1B spectra are on a scale of 8.9 keV per channel, so 0.5 to 2.7 MeV is channels 56 to 303.

*Radio snapshots.* A snapshot is a survey image that contains the body's position at the time of observation. Eleven RACS or VAST snapshots contain Ceres (@tab:radio), and four VLASS ones (@tab:vlass). The ASKAP images themselves need a CASDA account (@sec:radio and @sec:radio-practice); VLASS Quick Look images are served without one by CADC, while the NRAO address returned 404.

#figure(
  table(
    columns: (auto, auto, auto, auto, auto, auto),
    align: (right, left, right, left, right, right),
    rule,
    table.header([*\#*], [*Survey, scheduling block*], [*MHz*], [*Date (UTC)*], [*Distance (AU)*], [*Off centre*]),
    thin,
    [1], [RACS-low, SB10469], [887.5], [2019-11-08 04:14], [3.55], [1.78°],
    [2], [RACS-mid, SB21383], [1367.5], [2021-01-16 08:11], [3.47], [0.94°],
    [3], [RACS-high, SB35404], [1655.5], [2022-01-06 13:49], [1.96], [2.94°],
    [4], [RACS-high, SB35463], [1655.5], [2022-01-07 13:19], [1.97], [2.48°],
    [5], [RACS-low, SB38875], [887.5], [2022-04-04 08:51], [3.00], [2.13°],
    [6], [RACS-low, SB40280], [887.5], [2022-05-06 06:33], [3.31], [2.68°],
    [7], [VAST, SB51199], [887.5], [2023-07-05 11:09], [2.59], [2.67°],
    [8], [RACS-mid, SB67309], [1367.5], [2024-10-30 09:36], [3.14], [1.69°],
    [9], [RACS-mid, SB68363], [1367.5], [2024-11-22 08:31], [3.43], [0.72°],
    [10], [VAST, SB74563], [887.5], [2025-06-26 22:21], [2.90], [1.33°],
    [11], [VAST, SB81743], [887.5], [2026-02-04 09:36], [3.21], [1.85°],
    rule,
  ),
  caption: [The 11 ASKAP snapshots that contain Ceres (`results/radio_snapshots.csv`). Times are mid-scan; scans last about 15 minutes (12 for VAST). Snapshots 3 and 4 are one day apart, so a steady transmitter would appear in both.],
) <tab:radio>

#figure(
  table(
    columns: (auto, auto, auto, auto, auto, auto),
    align: (right, left, left, right, right, right),
    rule,
    table.header([*\#*], [*Epoch*], [*Date (UTC)*], [*Distance (AU)*], [*Window*], [*Ceres' own glow, 180 K model*]),
    thin,
    [V1], [2.1], [2020-10-25 01:59], [2.405], [30.7 min], [0.27 mJy],
    [V2], [2.2], [2021-11-12 11:16], [1.803], [32.2 min], [0.48 mJy],
    [V3], [4.1], [2025-10-09 08:16], [1.966], [36.6 min], [0.40 mJy],
    [V4], [4.1], [2025-12-14 03:40], [2.538], [28.9 min], [0.24 mJy],
    rule,
  ),
  caption: [The four VLASS snapshots that contain Ceres (`results/radio_vlass_snapshots.csv`). Times are the middle of the image's time window.],
) <tab:vlass>

#figure(
  image("figures/map_coverage.pdf", width: 100%),
  caption: [(a) Study areas on Ceres, over the number of night frames finer than 1 km per pixel whose footprint box covers each 2° cell. (b, c) Number of day frames of 200 m per pixel or finer whose footprint box covers each 0.1° cell, around the Ahuna box and the Haulani practice box. The plus marks the gazetteer centre of Ahuna Mons and the cross Crater B. Footprints are the bounding boxes in the geometry index, so coverage is overstated near their edges. No image of the Ahuna box is shown.],
) <fig:map>

// ============================================================================
= Methods <sec:methods>

The full list of parameters is in `preregistration.md`, frozen by the git tag `prereg-freeze-v1`; the section numbers cited below are its. This section gives what is needed to read the results, as the code has it. Where the code differs from the plan, the pre-registration's §12 lists the change and the reason; the changes that affect what a null result can say are repeated here.

== Blinding and practice

Until the freeze nobody looked at candidate-level output or images from the Ahuna box, from within 300 km of the summit, or from the Occator crater box. Every main-sample command refuses to run without an `--open-main` flag, and pixels inside those areas are masked out of the practice lights and heat streams. Practice items that a main run also processes are labelled as practice and left out of the main counts, limits and thresholds; they cannot reach Tier A. Practice uses the Haulani and Ikapati boxes, practice tiles, frames and night frames chosen by a hash of a fixed salt and the item name, and synthetic data.

What was seen before the freeze (§2): the Ahuna DLR DTM, read to find the summit; one LAMO frame containing the summit (FC21B0052858), projected and co-registered for the setup gate; the registration shifts and correlations of the projected Ahuna and Occator frames (numbers, not images), read to set the registration rule; the gamma fit quality on the LAMO and XMO1 phases, read as χ²/dof only; the global tile table of positions and missing fractions; radio snapshot metadata, with every measurement at a control body and Ceres' position never measured; and the practice false-alarm counts. One target was looked at: the Occator square, while it was being located and a blurred published image of it repaired (@sec:practice-claims). Before the freeze no change, glint, colour, detector, review or claim output existed for any main area.

== Frame mapping and registration

Each frame is converted with ISIS (`dawnfc2isis`, then `spiceinit` with web SPICE and the area's DLR DTM as the shape; frames whose centre falls off the regional DTM use the HAMO global DTM) and mapped with `cam2map` onto the area's DLR grid (simple cylindrical, 256 px per degree, 32 m per pixel). The stored radiance is rounded to 12 significant bits, a loss under 0.025%. The angles (incidence, emission, phase, and their local versions against the DTM slope) are not stored: they are recomputed per map pixel from the DTM normals, the geometry index's sub-solar point and its sub-spacecraft point and distance. Projected frames are co-registered to the DLR mosaic by phase correlation of high-passed images, up to three rounds until the shift left over is under 0.15 px. A frame is accepted when its correlation with the mosaic is at least 0.4, the shift is at most 25 grid pixels (800 m) and the residual is at most 1 grid pixel (§6.1).

== Structures

*Tiles.* Global tiles are 256 px at true scale, with centres every 128 px; beyond 60° latitude they come from the polar mosaics, rotated north up and sampled with the stereographic correction, because those mosaics are true scale only at the pole. Regional tiles are 128 px windows of the DLR mosaics, without overlap. The Sun azimuth of each mosaic tile comes from matching the tile with hillshades of the HAMO DTM. The Sun elevation comes from the median incidence of LAMO clear frames at the tile's latitude, clipped to 10 to 45°, because the hillshade match does not constrain it. A tile whose best hillshade match correlates below 0.2 takes the circular median azimuth and median elevation of its eight nearest good tiles.

*Detectors.* Each detector gives a tile score, normalised within 10° latitude bands by the median and 1.4826 times the median absolute deviation.
- D1, unusual-looking: DINOv2 ViT-S/14 patch embeddings @oquab2023 reduced to 64 dimensions by a PCA fitted on 512 tiles, scored by the mean distance to the 5 nearest patches of a bank that lie more than 20 km away, found with FAISS @johnson2021 among the 32 nearest. The tile score is the largest patch score. The main bank holds 2 million patches drawn from 20,000 random global tiles; the practice bank held 1.55 million.
- D2, rectilinear: Canny edges (σ 1.5 px) and probabilistic Hough segments from scikit-image @vanderwalt2014, of which only the 300 longest are paired. Right-angle pairs (ends at most 2 px apart, 90 ± 4°) and parallel pairs (within 3°, gap 2 to 12 px, overlap at least 50%) are counted; pairs explained by the Sun direction are skipped, and long brightness steps are removed as mosaic seams. The score is the number of pairs over the square root of one plus the number of segments.
- D3, compact spot: a scale-normalised Laplacian of Gaussian at 1, 1.5, 2 and 3 px over pixels that are not locally flat; the score is the largest abs(z).

A detector passes a tile when its score is at least that of the 300th-ranked real tile of the global search (0.22% of tiles). Practice used the same fraction. The detectors failed their gate (@sec:detector-gate), so in the end they pick nothing for review: D2 is kept only to rank the Occator square's tile, and, as description, Ahuna's and Crater B's tiles, against the 6,170 practice tiles.

*Fakes.* Fakes are drawn into real tiles at a random spot in the central half and a random rotation, with the tile's Sun direction and a Gaussian blur of 0.6 px (@tab:fakes). Footprints are area-weighted; shape pixels are set to the local median, in a 48 px box, times one plus the contrast, and a shadow darkens the ground along the Sun direction to 0.25 of its level. A block's height is half its long side times the pixel size; grids and L-shapes are 35 m high. Detector recall is the fraction of fakes whose tile passes at least one detector.

#figure(
  table(
    columns: (auto, auto, auto),
    align: (left, left, left),
    rule,
    table.header([*Type*], [*Sizes (px)*], [*Contrast*]),
    thin,
    [Block, aspect 1:1 and 2:1], [long side 2, 3, 4, 6, 8, 12, 16], [±15%, ±30%, ±50%],
    [Disk (pad)], [diameter 3, 5, 8, 12], [±30%, ±50%],
    [Road], [width 1 and 2; length 20, 60, 150], [±15%, ±30%],
    [Grid], [3 × 3 and 5 × 5 blocks of 2 px, spacing 4 px], [±30%, ±50%],
    [L-shape], [arms 6 and 12, width 2], [±30%],
    [Glint], [1], [3 and 10 times the local level],
    rule,
  ),
  caption: [Planted structures. One global pixel is 35 m, one DLR pixel 32 m.],
) <tab:fakes>

*Review.* All tiles of three areas are reviewed (@tab:review). Each set carries planted fakes on a fixed size ladder: blocks with long side 4, 6, 8, 12 and 16 px; disks of 3, 5, 8 and 12 px; roads of length 20, 60 and 150 px (width 1 or 2 px); 3 × 3 and 5 × 5 grids; and L-shapes with arms of 6 and 12 px. All are at ±30% contrast, the two signs split evenly: 10 per type and size in the Ahuna box and the Ahuna region (160 each), 4 per type and size in Occator (64). Each fake is drawn on a copy of a real tile that is also shown untouched. Two-panel sheets hold 8 tiles, each as the DLR mosaic beside the single clear-filter frame of 40 m per pixel or finer that covers at least 90% of the tile and differs most in Sun azimuth from the mosaic; where no such frame exists the second panel is black and the tile is counted. Single-panel sheets hold 16 tiles. Every tile gets a random 6-character ID (the alphabet leaves out 0, O, 1 and I), a 1 km scale bar, north up and no scores.

#figure(
  table(
    columns: (auto, auto, auto, auto),
    align: (left, right, right, right),
    rule,
    table.header([*Area*], [*Real tiles*], [*Planted fakes*], [*Sheets*]),
    thin,
    [Ahuna box (32 m/px, two panels)], [784], [160], [118],
    [Occator crater box (32 m/px, two panels)], [400], [64], [58],
    [Ahuna region (35 m/px, one panel)], [3,262], [160], [214],
    [Global], [none], [], [],
    rule,
  ),
  caption: [The review sets. Counts from `src/sheets.py plan`, which reads positions only.],
) <tab:review>

The rubric (`docs/review_rubric.md`, version 2.1) has 12 natural and image classes and one class, artificial-looking, for a describable shape at least 3 px across of one of four kinds: straight sides meeting at corners, a regular pattern, an even-shaded disk or patch with a clean edge that ignores the light, or a straight line of constant width across different ground. Two reviewers label every tile independently, one sheet at a time, in batches of at most 5 sheets each. All reviewers are AI agents that see only the sheets and the rubric: reviewer A is the model `css/claude-opus-5-5`, reviewer B is `muse-code/muse-ember-1.1`, and the adjudicator, who labels each candidate tile on its own, is `anthropic/claude-sonnet-5-6`, run as a different agent. Two different models reduce mistakes they would both make; they cannot rule them out. Before a batch is merged, the model that actually ran it is read from that agent's session file. A batch whose IDs do not match the sheets is void and is redone by the adjudicator's model; in the main review every failed slot-A batch was redone on that model too (amendment A3, @sec:ai). A tile is a candidate only when *both* reviewers label it artificial-looking (§6.5), because the reviewer gate failed twice (@sec:reviewer-gate); tiles flagged by one reviewer only are listed in the cut-flow and are never candidates.

Every structure candidate gets a dossier: all covering frames with the Sun azimuth at the point, cutouts, shadow heights, DTM relief, colour clusters where present, a VIR spot spectrum (@sec:spectra), the look-alike table (`docs/lookalikes.md`) and a seam and artifact check in single frames. Only *usable* frames count, for or against: a projected clear frame registered to within 1 px, in which the feature is at least 4 camera pixels long, with local incidence below 75° and at least 90% valid pixels in a 17 × 17 grid-pixel window. The automatic guess at the feature's position and the automatic shadow heights are advisory only; a Tier A verdict needs a position and a size set by hand and an artificial-looking label given per frame. Absence in a frame counts against a candidate only when a test passes: copies of the feature, planted at 20 nearby spots in that frame, must be found 90% of the time at z ≥ 5 by a matched filter while the real spot stays below z = 5. That threshold was set on Haulani frames (false alarms at 0.42% of random spots). The height of an object from a shadow of length $L$ pixels at pixel size $s$ and solar elevation $e$ is
$ h = L s tan e. $ <eq:height>
Heights are consistent when every one lies within 30% of their median.

A limit on structures is built per type and per size from that size's own fakes; the heading "this size or larger" takes the weakest bound among that size and all larger ones, so large, easy fakes cannot carry a claim about small objects. A pooled figure over that size and all larger ones is also printed, labelled "ladder average", and holds only for objects spread over sizes as the fakes are.

== Frame stacks

Over the Ahuna box and the Occator target, frames are projected onto the DLR grid and reduced by block means before the work: HAMO and XMO2 by 4, XMO6 by 2, the rest not at all. A pixel below is such a reduced pixel unless it says grid pixel. Colour runs on the Ahuna box only.

*Change.* Pairs are clear-filter frames at least 30 days apart, at the same reduction factor, with incidence, emission and phase at the frame centres within 10°, resolution ratio at most 1.3, Sun directions within 3°, and at least 32 × 32 shared pixels. Each pair is aligned on its own overlap by phase correlation, and is searched only when the offset after alignment is at most 0.5 grid pixels. Blobs with abs(z) ≥ 6 and at least 4 px are flagged, where z is the log ratio of the two frames after a robust second-order polynomial in local incidence, local emission and phase, divided by the noise measured in 32 px squares; pixels with local incidence above 80° are masked. Blobs of the same sign within 3 px, in any pair, form one place. There is no cap on the number of places checked.

Each place then passes through the four-step rule (§10):
1. *Confirmed by further frames.* Up to 4 frames before, 4 between and 4 after the pair, each within the pair geometry limits of either frame, are compared with the early and with the late frame. A frame counts as looking like the late one when it differs from the early one by at least 3σ and from the late one by less, and the reverse for the early one. A frame that cannot be measured (alignment worse than 0.5 px, or no data) is unclear, never a refutation or a confirmation. Confirmed means frames that look like the early one all come before frames that look like the late one, with at least one of each.
2. *Step over all usable frames:* at least 2 dates before and 2 after the step, and the values before and after do not overlap. Too few dates is "not testable".
3. *Not relief:* the largest abs(Spearman) correlation of the series with local incidence, local emission and Sun azimuth is at most 0.6, and the place is not within 2 grid pixels of a strong DTM slope break (the largest 5% of the Laplacian of Gaussian at σ 2 px).
4. *Above the Haulani bar:* the score (median after minus median before, in median σ) is above 7.64, the score of the strongest Haulani practice place passing steps 1 to 3.

*Glints.* Per pixel, a Lommel-Seeliger factor times $exp(-beta times "phase")$ is fitted by median over all clear frames that see it, with one $beta$ per 256 × 256 block, chosen from 0 to 0.04 per degree in 17 steps; a block needs at least 5 frames. An excess of z ≥ 8 in one frame, at most 16 px across, is then checked in the raw frame with the point-source rule of @sec:lights. At most the 100 strongest compact blobs per frame get that check; the ones over the cap are listed in the cut-flow as not checked. A spot passes through the glint form of the four-step rule: (1) point-like in the raw frame in at least 2 frames at one ground point, matched within 2 reduced pixels; (2) not a permanent bright spot, meaning the median of the spot in the other usable frames is within 2σ of its surroundings; (3) the detector positions are at least 3 px apart; (4) the score is above the glint bar 21.65, the strongest Haulani spot passing steps 1 to 3.

For both streams the expected background passing steps 1 to 3 is computed two ways, by scaling the Haulani count with the searched ground area and with the exposure (for change, the sum over used pairs of searched km², for glints over used frames), and the larger of the two is used for the Poisson probability of at least the observed number. If the practice count is zero the probability is printed as not defined, never as 0. Only change places passing steps 1 and 2, plus the step-untestable ones, get a dossier; the rest stay table rows, and the cut-flow prints "candidates without a dossier" with their count.

*Colour.* Per-filter median images of F2, F4 to F8 divided by F3, log ratios, and a robust Mahalanobis distance per pixel give clusters of at least 4 reduced pixels above thresholds set on Haulani (the 99.99th percentile: HAMO 11.55, XMO1 20.47). Haulani has no XMO6 frames, so the XMO6 colour set has no threshold and is skipped, with a log entry. Flagged clusters are checked with VIR spectra. Colour has no Tier A rule (§10).

*Planted sensitivity.* Squares of 2, 3, 4, 6, 8 and 12 px at −50, −30, −15, +15, +30 and +50% are planted into up to 8 pairs per reduction factor, about 50 per combination, and glints of 1.5, 2, 3 and 10 times the local level into stacks and raw frames; the full rule is run on each.

== Lights <sec:lights>

A night frame (§3) is mapped with ISIS on the reference ellipsoid, giving incidence, emission, position and pixel resolution per pixel. The night mask is incidence above 100°, emission below 80° and at least 20 px from the limb; a frame needs at least 200 night pixels. On dark frames the data are whole DN, so 1.4826 times the MAD of (image minus its 9 × 9 median) falls on exactly 1.48 DN against a read noise of 1.14 DN @schroeder2013; a 5σ cut is thus about 6.5σ, conservatively.

When the spacecraft's motion over an exposure is under 2 px, a source is a 3 × 3 local maximum at least 5σ above its 9 × 9 median, with a circular Gaussian width of 0.8 to 3.0 px fitted on 7 × 7 and no more than 70% of the 3 × 3 sum in its central pixel; sharper spots count as cosmic rays. When the motion is 2 px or more (computed from the start to the end of the exposure, one vector per frame), the PSF is drawn along the motion track and used as a matched filter, with z ≥ 5, a 5 × 5 local maximum and light along the whole track; lines 3 px to either side must hold less than half as much light. Long LAMO exposures are smeared by up to about 58 px, and the round-source rule would miss every real lamp in them (§12 item 7). Flux is the 3 × 3 sum divided by the share of a centred point source inside the 3 × 3 for that filter's PSF, the PSF being a pixel-integrated Gaussian built from the 80% encircled-energy diameters of Schröder et al. @schroeder2013 (1.4, 0.9, 1.2, 1.0, 1.2, 0.9, 1.1 and 2.2 px for F1 to F8).

Each source is then placed on the ground by ray tracing to the HAMO DTM. On the ellipsoid the points lay 1.7 km from the terrain at the median (6.6 km at the 95th percentile), larger than the match radius, so this step is necessary for repeats. A source counts only if the ground there is dark: a ray from the point to the Sun must be blocked by the terrain, and the local incidence at the point, smoothed to the frame's pixel, must be above 100°. The extra 10° past the terminator keeps out ground lit indirectly by sunlit slopes nearby. Detector positions that are bright in at least 3 practice frames are hot pixels and sources within 1 px of them are dropped; two sources of one camera within 3 detector pixels of each other cannot be a repeat. Cuts in order: hot pixel; Sun not blocked; local incidence 100° or less.

A fake lamp of in-band power $P$, radiating into 2π sr, adds a radiance
$ Delta L = P / (2 pi A cos(e) Delta lambda), $ <eq:lamp>
with $A$ the pixel area, $e$ the emission angle and $Delta lambda$ the filter width, drawn with the frame filter's PSF. Powers run from 1 W to 10 kW in steps of about 3. Planted lamps that fail the night cuts are dropped like real sources, so the recall refers to lamps a search could see.

*Repeats.* Two sources match when their ground points are within 4 times the coarser frame's pixel (position errors of two frames differ by a median of 1.52 px, 3.53 px at the 99th percentile and 4.29 px at the 99.9th, measured on 334,153 pairs of Haulani frames) and the detector rule above holds. A light reaches Tier A when the same ground point is matched in 2 frames both of 60 m per pixel or finer, or in 3 frames all of 150 m per pixel or finer, every pair matched. This rule replaces the plan's "in 2 frames at the same ground point", which would have expected hundreds of chance pairs in the main run (§12 item 26): under the frozen rule the expected number of chance Tier A lights over the main frames is 0.10. Every repeat count is reported beside the number expected by chance, from 200 trials in which each frame's items are shifted by its own random offset and matched again. Lamp limits are for steady lamps that would reach Tier A, planted at one ground point in every frame that sees it, with frames (clusters) as the trials, and they apply only to the covered part of each area (@sec:practice-lights-heat).

== Heat

VIR cubes get per-pixel geometry from ISIS with local Dawn SPICE kernels and the HAMO DTM. Per pixel, the median radiance over 4.90 to 5.00 µm (more than half the bands valid) gives a brightness temperature for an emissivity of 0.9; pixels with local incidence above 70° are skipped, and a cube needs at least 200 usable pixels. The median replaces the planned mean because one detector sample reads about 20 times high at 4.965 µm. Pixels saturated at 5 µm (label code −32767), which an earlier version of the code dropped silently, are now listed separately: a very hot spot would have been invisible otherwise. A robust fit per cube of $T_b = a + b cos(i)^(1 slash 4)$, with $i$ the local incidence, gives a residual $Delta T$. The thresholds are fixed from practice: 17.08 K (99.99th percentile) and 20.56 K (99.999th). A flag is at least 2 touching pixels above the first, or one pixel above the second. Reflected sunlight near 5 µm is estimated from 1.9 to 2.1 µm and not subtracted. VIR took almost no night-side data, so heat is searched in daylight only. Touching flagged pixels of one cube are one spot, and spots of two cubes match within 2 VIR pixels of the coarser cube; a heat spot reaches Tier A when it is flagged in cubes from at least 2 different dates at the same point.

A fake hot spot fills a fraction of a pixel with ground at 300, 400, 600 or 1000 K: added radiance $f times 0.9 times (B(T_"hot") - B(T_b))$, with $f$ from $10^(-6)$ to $10^(-1)$ in half-decade steps, placed in every usable pixel in turn and judged by the same flag rule. All of a fake's light lands in one VIR pixel, and the instrument's spatial response is not published, so the area limits may be optimistic by about a factor of 2 to 4 for spots sitting on pixel corners. Area limits are for steady spots that would reach Tier A, planted in every cube that sees the point, with cubes as the trials. Practice Tier A spots were planted at exact ground points, while the main rule groups flagged pixels within 2 VIR pixels, so the Tier A recall under the main rule is measured in the main data (§6.9).

== VIR spot spectra <sec:spectra>

For a spot and a radius, every VIR cube covering the point (emission at most 60°) is read. Bad detector elements and single-value spikes are masked; a thermal term is removed by fitting radiance $= R e(lambda) + 0.9 B(lambda, T)$ over 4.40 to 5.05 µm, with $e$ the VIR team's solar spectrum; the result is an I/F corrected by the Lommel-Seeliger factor with the local incidence from the HAMO DTM. The output is the ratio spectrum spot to ring and band depths at 2.7, 3.1, 3.4 and 3.95 µm. The default ring starts at max(2r, r plus one line step) and is at least three line steps wide and must hold at least 20 pixels. Errors come from 200 pseudo-spots inside the ring. Three numbers describe a spot: the level (median ratio over 1.2 to 2.4 µm), the shape (RMS over bands of the z-score of the level-normalised ratio against the pseudo-spots), and the masked fraction. A cube flags a spot when one of them exceeds the 99.9th percentile of about 11,900 random Haulani spots per phase, in the same class of spot pixel count (1, 2 to 3, 4 to 7, …, ≥ 64), with radius up to about 3 km; outside that range the limits are marked as extrapolated. Each class's limit rests on its top one to four spots. XMO7 has no thresholds, so its spectra are descriptive only. The smallest spot is one pixel (94 m in LAMO to 374 m in HAMO), while lines are about 1 km apart, so a narrower spot can fall between lines. A candidate whose radius is over about 1 km has its spectrum averaged with the ground around it.

Spectra appear in candidate dossiers at a fixed radius of 1.0 km, for at most 40 candidates per run, Tier A first; the others record the command to run by hand, and a missing spectrum reads "not run". A spot is spectrally unusual when the binomial probability of at least the observed number of flagged cubes out of the cubes measured, at 0.42% per cube, is below 0.01. Spectra are descriptive evidence only and never raise a tier. They may support a natural explanation only together with a look-alike from the table, and never by the 3.95 µm band, or anything beyond 3.2 µm, alone, because those bands depend on the thermal model and the 3.95 µm band did not agree with the published sign on Haulani (@sec:practice-spectra). A spot whose masked fraction exceeds 20% is checked by hand.

== Gamma rays

Counts in 0.5 to 2.7 MeV per spectrum are modelled as Poisson. Rows with live time missing or below 0.75 of the phase median, a non-positive or outlying triples rate (more than 6 robust σ from the 1-day running median), or an unconfigured instrument are dropped. The background depends on the solid angle of Ceres, the triples rate as a proxy for cosmic rays (inside the exponential), spherical harmonics to degree 4 of the sub-spacecraft point, a quadratic in the direction to Ceres in the instrument frame, a piecewise-linear time term with hinges every 2 days and a level for each extra instrument setting; the last three terms are additions to the plan's model, which needed them to reach the gate on practice data. A point source at surface point $s$ adds an amplitude $a >= 0$ times a template that is zero while $s$ is below the spacecraft's horizon and otherwise falls as $(385 "km" slash "range")^2$, so $a$ is in counts/s at 385 km straight overhead. The scan statistic is the score statistic $"TS" = U^2 slash I$ with the background profiled, on a 2° grid; at a null peak it matched a full refit to within 0.2. The global threshold is the 99th percentile of the largest TS over 200 shuffles in which the counts and instrument terms are rolled against the geometry by at least one day. Peaks above the threshold at least 20° apart are refitted exactly, with a significance in each phase. The main run scans LAMO and XMO1 together and recomputes the threshold on them; the neutron-map residual at Ahuna against a degree-4 fit is reported as description. The fixed test at Ahuna's gazetteer centre (exact TS ≥ 9) is reported separately as a targeted excess, at most Tier B, and never Tier A. The stream's own practice fakes (200 Poisson point sources at each of 1, 2, 3, 4, 5, 7 and 10 times the typical σ of the amplitude, at uniformly random places, recovered when the scan's peak is above the threshold and within 20° of it) describe the pipeline and are never a limit. Gamma limits come only from the Phase 6 fakes of `src/phase6.py gamma` on the main data (§9, §13): 200 fakes at each of 2 to 8 times the grid-median σ of the amplitude, each in a fresh realisation of the LAMO and XMO1 counts (background drawn around the fitted model with variance χ²/dof times the mean, plus Poisson source counts, and the background refitted on each fake); a scan fake is found when the highest peak is above the frozen threshold and within 20°, and reaches Tier A when it is also at least 2σ in both halves. For the fixed test, fakes sit at Ahuna's gazetteer centre and are found when the TS there reaches 9, in units of σ at that point.

== Radio <sec:radio>

Four methods are used and their results are never merged. In all of them a detection needs at least 5σ at Ceres and under 3σ in every reference epoch, with at least one reference epoch, and is reported beside the number of chance detections expected; without a reference epoch a snapshot gives a limit only. Ceres' own thermal emission, $S_"th" = 2 k T_b Omega slash lambda^2$ with $Omega = pi (470 "km" slash d)^2$, is subtracted with $T_b = 180$ K, measured at 1.1 mm @li2020 and an upper bound at decimetre wavelengths; among the 11 ASKAP snapshots it is 0.01 to 0.12 mJy. The limit on the equivalent isotropic radiated power uses the flux limit less that thermal flux,
$ "EIRP" = 4 pi d^2 (S_"lim" - S_"th") B, $ <eq:eirp>
with $d$ the geocentric distance and $B$ the bandwidth. When $S_"lim" <= S_"th"$ the power limit is 0 W, reported as such and never as a detection.

*ASKAP images (needs a CASDA login).* The full snapshot image is used: the peak within one beam of Ceres' straight-line track over the scan, the rms as 1.4826 times the MAD in an annulus of 2 to 6 arcmin, and the snapshot dropped when the sensitivity at Ceres is under half that at the field centre. $S_"lim" = 5 times "rms"$, and $B$ comes from the image header or the visibilities (288 MHz for the low and high bands and VAST, 144 MHz for the mid band). Reference epochs are every other image centred within 2.0°, read as 0.25° cutouts at Ceres' position. The chance rate comes from 200 random positions at Ceres' distance from the field centre. This route is gated on the planets: the two Saturn and two Mars snapshots with the highest expected signal-to-noise are measured first, and if fewer than 3 of the 4 are found at 10σ or more within one beam, Ceres is not measured at all and no image limit is written. Placebo snapshots (20, chosen by the salted hash: 10 Vesta, 5 Pallas, 5 Hygiea) are measured after the planets, gate or not. The route is coded but has not been run: anonymous requests for CASDA images return HTTP 401, so without a login the 11 snapshots are reported without image limits.

*ASKAP catalogue.* Only single-observation component tables, which can be read without an account; mosaic catalogues and HiPS maps are not used. Its own gate is that every Saturn or Mars snapshot in these tables with expected signal-to-noise of 10 or more is detected at 10σ or more within one beam, at least three such snapshots. The limit is $k_90 times "rms"$, where $k_90$ is the lowest flux-to-rms bin edge from which every bin with at least 10 sources is at least 90% complete, measured on isolated point sources seen in at least half of the field's other epochs near Ceres' distance from the centre. A component of 5 times the rms or more within one beam of the track is a detection (at most Tier B), not a limit. Only snapshot 7 (VAST, SB51199) has such a table.

*RACS-mid1 catalogue.* The CSIRO time-domain component table (collection 60982, 1.82 GB, one row per observation, no mosaicking) covers snapshot 2 only. Found means a component within one beam of the track; the noise is the median component noise within 15 arcmin. A completeness limit needs sources seen in other observations near Ceres' offset, and at 0.94° from the centre there may be too few, so this method may give a detection but no limit.

*VLASS.* Quick Look images @lacy2020 read without a login from CADC (TAP and SODA cutouts). A snapshot is an image whose footprint contains Ceres' geocentric position at the middle of its time window; overlapping images of one epoch share visibilities, so one image per group is kept, and the search is re-run before the main run for new epochs (epoch 4.2 was not yet at CADC). The measurement follows the same rules on cutouts of radius 0.11°: the peak within one beam of Ceres' track over the window, with positions as seen from the VLA site rather than Earth's centre, because Ceres' parallax, 2.5 to 3.4″, is about one beam; rms from the 2 to 6 arcmin annulus; the snapshot dropped when the noise-map median at the image centre over that at Ceres is below 0.5; reference epochs every other VLASS image of the position that does not share the snapshot's data; and the chance rate the fraction of 200 copies of the track, shifted by 1.5 to 5 arcmin, whose peak reaches 5 times the rms. Quick Look epoch 1 images read peak brightness about 15% low and integrated flux about 10% low, with about 8% scatter @gordon2021 (their own fit gives $S_"VLASS" = 0.87 S_{3 "GHz"}$); no figure was found for epochs 2.1 to 4.1 (VLASS Memo 13 could not be opened), so the same factor is assumed there and $S_"lim" = 5 times "rms" slash 0.85$, with both the raw and the corrected value recorded. Because Ceres' thermal flux is subtracted after the division, the 18% rise in flux limit becomes a 26 to 47% rise in power limit. Ceres limits are written only if the planet gate passes (the two best Saturn and two best Mars snapshots at 10σ or more within one beam, at least 3 of 4). Gordon et al. @gordon2021 call Quick Look fluxes below 3 mJy per beam often unreliable, and these limits are about 0.9 mJy, so the VLASS limits are stated with that caveat. Ceres' thermal glow, 0.24 to 0.48 mJy at 180 K or 1.6 to 3.1σ at the control rms, is a descriptive number only, not a positive control. One other public survey was checked: LoTSS DR3 field P144+22 held Ceres 2.3° from its centre, where a simple beam model puts the sensitivity at about 0.40 of peak, below the half-sensitivity rule, so it was dropped.

== The three claims

*C1, pyramid.* The window is ±23 km around the summit, the DTM maximum within 8 km of the gazetteer centre. The base is a robust plane through the ground 13 to 20 km from the summit, leaving out pixels within 12 km of Crater B; the DTM is block-medianed to 0.25 km. The footprint is the connected area standing more than 200 m above the base nearest the summit, widened by 2 km for fitting. Heights above the base are fitted with a smooth elliptical dome and with polyhedral cones of 3 to 6 faces and an optional flat top, each from 20 random starts; the cone kept is the one with the fewest faces whose cross-validated RMS is within 1% of the lowest. The target is pyramid-like when the best cone lowers the 8-sector cross-validated RMS by at least 20% against the dome and the measured curvature along its fitted face edges (mean abs(Laplacian) of the DTM smoothed with σ = 2 grid pixels, 0.5 km) is at least 3 times that on the rest of the fitted flank band. Otherwise the matched-pyramid test runs: 50 synthetic 4- or 5-face pyramids with the fitted cone's base area, elongation, apex height and flat top, on noise taken from flat Haulani ground scaled to the target's own roughness (the larger of the rms about the base in the annulus and about the better model on its flanks, high-passed at 2 km). The verdict is "dome-like" when at least 90% of them are flagged and "inconclusive" when they are not. The same test is then run with the pyramid's edges blurred by σ = 0.125 to 1.0 km, 30 per width, until fewer than half are flagged, and the widths at which the rate falls below 90% and 50% are reported. The DLR DTM decides; the HAMO DTM is run as a check, and a different HAMO verdict makes C1 "inconclusive". The same fit runs on 10 named domes at least 15 km across (Lughnasa Tholus, Dalien Tholus, Wangala Tholus, Liberalia Mons, Cosecha Tholus, Kwanzaa Tholus, Aymuray Tholi, Hosil Tholus, Mikeli Tholus, Yamor Mons) on the HAMO DTM as natural references, each rescaled by its diameter over 20 km.

*C2, Crater B.* Crater B is database crater 3153-084. The height field of Ahuna, centred on the summit found in the HAMO DTM and measured above a robust plane refitted on a 0.2 km grid, and the inverted depth field of each crater are sampled on 64 × 64 grids over ±14 km (the crater field scaled by its diameter over 19 km), from the HAMO DTM. Both neighbours are masked out of each other's fields: Ahuna's field sets pixels within 0.9 times Crater B's diameter of its centre missing, and Crater B's field excludes pixels within 12 km of Ahuna's centre from its base annulus, its cavity volume and its field. So that controls are scored on the same kinds of pixels, every control crater gets the same masks around a phantom neighbour 7.28 km east and 16.47 km south of it, Ahuna's offset from Crater B. $S$ is the largest Pearson correlation over warps of the crater field onto Ahuna's (rotations in 5° steps, mirroring, and scales 0.8, 0.9, 1.0, 1.1 and 1.25), using only pixels valid in both fields, at least 500 of them. Controls are database craters 14 to 24 km across, within 60° of the equator, fully covered by the HAMO DTM out to 0.95 of their diameter, more than 5 km from Crater B and more than 40 km from Ahuna; the 40 km exclusion kept Ahuna closed during practice and removes 1 crater. The verdict is "unusual" if $p = (1 + n_(S >= S_B)) slash (1 + N) <= 0.05$, where $N$ is the number of controls and $n_(S >= S_B)$ those at least as similar as Crater B; a verdict of "unusual" needs $N >= 19$. Crater B was chosen because it looks similar to Ahuna, so $p$ is conditional on that selection: a low $p$ is weaker evidence than it seems, a high one is unaffected. Also reported without a verdict: $S_B$ on the DLR DTM with the same masking, the ratio of Ahuna's volume to Crater B's cavity and its percentile among the control cavities, $S$ against 200 smoothed-noise fields (smoothed noise alone reaches $S approx 0.3$), and the D2 percentiles of the tiles nearest Ahuna and Crater B among the practice tiles.

*C3, Occator square.* Two numbers, both needed. First the D2 percentile of the global tile (256 px, 35 m per pixel) centred nearest the square, ranked among the 6,170 practice tiles, a hashed 5% sample of Ceres; the resolution is 1/6,170 (0.016 percentage points). Second, the frame test: the two strongest edge directions in the DLR mosaic within ±0.47 km of the square, from the gradient-weighted direction histogram, and the frames of the 1° box that are registered under @sec:methods. A frame shows the square when it covers at least 80% of the window and both directions are among its strong directions within 3°. The strength is the greedy count of showing frames whose Sun azimuths differ by at least 20°. The identical test at 200 spots in the crater box, more than 2 km from the square and each other and matched to the square's own Canny edge density within ±20% (±30% if fewer than 200 qualify, reported), gives $p_"chance" = (1 + "spots at least as strong") slash (1 + "spots")$, each spot compared with the square on the frames covering both. The edges persist when the strength is at least 3 and $p_"chance" <= 0.05$. The square is a "geometric outlier" when its D2 percentile is at least 99.9 and the edges persist; otherwise "not an outlier". Relief along the two directions (5th to 95th percentile after a plane fit) is reported without a verdict. This is stricter than the plan's three frames, because one frame matches two set directions by chance roughly one time in ten (§12 item 25).

== Candidate tiers

Every flagged item is checked against the look-alike table. *Tier A* means the evidence came twice, independently:
- *structures:* artificial-looking, labelled per frame, in at least 2 usable frames whose Sun azimuths differ by at least 20°; the feature position and size set by hand; shadow heights from those frames consistent (within 30% of their median); the seam check agreeing or no artifact recorded in the dossier; measured size at least 3 px; the adjudicator's label artificial-looking;
- *lights:* the same ground point in 2 frames both of 60 m per pixel or finer, or 3 frames all of 150 m per pixel or finer with every pair matched;
- *heat:* flagged in cubes from at least 2 different dates at the same point;
- *change and glints:* steps 1 to 3 of the four-step rule pass and the score is above the Haulani bar;
- *gamma:* above the global threshold and at least 2σ in both the LAMO and the XMO1 halves;
- *radio:* at least 5σ at Ceres and under 3σ in every reference epoch, with at least one reference epoch.

*Tier B* is anything less: for structures, one usable frame only, smaller than 3 px, heights not measurable or not consistent, the adjudicator unclear or missing, or a check that cannot be done. One case is named: *"B, lighting-limited"*, seen in sharp (40 m per pixel or finer) usable frames of at least 2 dates under one Sun, with no usable frame under a Sun at least 20° different. For lights, every repeat weaker than the Tier A rule. For change and glints, "B, as strong as the practice background" for steps 1 to 3 with a score below the bar, "B, not testable", and the failures above; the gamma targeted excess and a catalogue-route radio detection are also at most Tier B. Colour has no Tier A rule: every unexplained cluster is Tier B. Items from practice-labelled frames or cubes cannot reach Tier A. *Tier C* is explained: a look-alike from the table or a mosaic seam or image artifact, with the reason recorded; for structures also an adjudicator natural class, or absence in a usable frame where the absence test passes; for change, following the relief (step 3); for glints, a natural bright spot (step 2). Every stream gets a cut-flow table with the number of items after each step and the reason, including tiles flagged by one reviewer only.

== Upper limits

With zero Tier A finds, the limit on the number of such objects in the searched area is
$ N_"max" = 3.0 slash "recall"_"low", $ <eq:limit>
where $"recall"_"low"$ is the one-sided 95% Clopper-Pearson lower bound of the measured recall, $k$ found of $n$ planted. The point value $3.0 slash "recall"$ is printed beside it; it treats a recall measured on a few dozen fakes as exact, so it is the less careful number. Where $"recall"_"low" < 0.1$ no limit is given and the entry reads "not limited". For scale: 10 found of 10 planted gives $"recall"_"low" = 0.74$, 4 of 4 gives 0.47. For lights and heat each frame or cube is one trial, because fakes in one frame or cube share its noise and its fit; for gamma each fake is one trial. Both limits are computed only by `src/limits.py`. Each limit holds for the searched area, and for lights, heat and gamma for the frames, cubes or time covered, and assumes real objects resemble the fakes.

== Sensitivity in the real data

Recall is measured again inside the main data before any limit is quoted (§9): the structure fakes ride inside the review sheets themselves; one lamp per frame per power in the main night frames gives the single-detection description, and steady lamps planted at covered ground points in every frame that sees them give the Tier A recall, which has no practice measurement at all; heat fakes go into every usable pixel, and steady spots into every covering cube for the Tier A recall; gamma uses the Phase 6 fakes of `src/phase6.py gamma` described above, 200 at each of 2 to 8σ for the scan and for the fixed test at Ahuna, which give the only gamma limits. Change and glint sensitivity is measured on the Ahuna box and the Occator target, with detection-alone recall printed beside the complete-rule recall; for change the result is a description of recall, not a limit (@sec:practice-stacks).

// ============================================================================
= Practice results <sec:practice>

@tab:gates lists the gates of the practice phase. Two failed, one of them twice, and the radio gate is met by VLASS but still open for the ASKAP images. The plan says what happens in each case, and we followed it.

#figure(
  table(
    columns: (1.3fr, 1fr, 1.1fr, auto),
    align: (left, left, left, left),
    rule,
    table.header([*Gate*], [*Required*], [*Measured*], [*Result*]),
    thin,
    [DTM summit near the gazetteer centre], [within 8 km], [1.7 km], [pass],
    [One LAMO frame onto the DLR mosaic], [shift under 10 px, r above 0.8], [0.9 px, r = 0.93], [pass],
    [Haulani frames co-registered], [≥ 90% within 1 px], [94.4% (819 of 868), all 819 that overlap enough], [pass],
    [Detector recall, 12 px blocks at ±30%], [≥ 50%], [3.8% global practice, 0 of 40 Haulani], [*fail*],
    [Reviewers: fakes of 8 px or more], [≥ 80% for each reviewer], [72.5% and 83.8%; then 63.8% and 72.5%], [*fail twice*],
    [Reviewers: random real tiles], [≤ 2% for each reviewer], [1.25% and 2.5%; then 2.5% and 1.9%], [*fail twice*],
    [C1: synthetic pyramids flagged], [≥ 90%], [97 of 100, unseen seed and noise], [pass],
    [C1: synthetic domes flagged], [≤ 10%], [0 of 100], [pass],
    [C2: crater against its own inverted copy], [S = 1.0], [S = 1.00], [pass],
    [Lights: some power recovered ≥ 50%], [yes], [0.57 at 1 kW, single detection; 0.50 Tier A, relaxed matcher], [pass],
    [Heat: some area recovered ≥ 50%], [yes], [0.943 at 400 K and 1,370 m², Tier A], [pass],
    [Gamma-ray background model], [χ²/dof ≤ 1.5], [1.31], [pass],
    [Radio: Saturn and Mars], [≥ 10σ in 3 of 4], [VLASS 4 of 4; ASKAP catalogue 5 of 5; ASKAP images not run], [VLASS pass; ASKAP open],
    [End-to-end dry run, 20 blocks of 12 px], [≥ 10 reach Tier B], [20 of 20], [pass],
    rule,
  ),
  caption: [Practice gates. The reviewer rows give the two reviewers of round 1, then the two of round 2.],
) <tab:gates>

== Setup checks and registration

The highest point of the DLR Ahuna DTM lies at −10.332°, 316.055°, 1.7 km from the gazetteer centre. A LAMO clear frame containing the summit (FC21B0052858) maps onto the DLR mosaic with a shift of 0.9 px and a correlation of 0.93.

Per-pixel angles come from the DTM and the frame geometry rather than from ISIS `phocube`, which took 40 s per frame. Against `phocube` on two frames the rms differences are under 1° for the LAMO frame (@tab:angles). A few single pixels differ by up to 49.5°, and the cause was not traced; one likely part is that ISIS samples the angles once per camera pixel and our code once per 32 m map pixel. The pixels that move across the 80° incidence mask are 0.22% of the LAMO frame, where the mask covers 1.5%. The HAMO frame has a high Sun and hardly tests the mask.

#figure(
  table(
    columns: (auto, auto, auto, auto),
    align: (left, left, left, left),
    rule,
    table.header([*Frame*], [*Local incidence, rms / 95% / max*], [*Local emission, rms / 95% / max*], [*Pixels across the 80° mask*]),
    thin,
    [LAMO FC21B0052858, 35 m/px], [0.73 / 1.5 / 10.5°], [0.79 / 1.6 / 12.1°], [0.22% (mask 1.5%)],
    [HAMO FC21B0042810, 149 m/px], [1.58 / 3.2 / 43.3°], [1.68 / 3.4 / 49.5°], [0.003% (mask under 0.01%)],
    rule,
  ),
  caption: [Angles from `src/geometry.py` minus ISIS `phocube`.],
) <tab:angles>

Under the final registration rule (correlation at least 0.4, shift at most 25 grid pixels, residual at most 1 grid pixel), 819 of the 868 Haulani frames are accepted (94.4%), and those are all 819 with enough overlap (37 fall outside the grid window, 12 overlap the mosaic on fewer than 4,096 px). Under the earlier rule (shift at most 12 px, no correlation test) 818 were accepted. The correlation test was added because registration metadata, read before the freeze, showed that 40 XMO6 FC2 frames of Ahuna and 24 XMO7 frames of Occator share a steady pointing offset of about 0.5 km and match the mosaic at r = 0.75 to 0.92, so the 12 px limit rejected good frames, while true failures correlate below 0.1. The same rule accepts 693 of the 792 Ahuna frames (693 of the 696 with enough overlap) and 214 of the 375 Occator square frames (135 outside the grid window, 26 with too little overlap). These are counts only; the frames were projected and registered before the freeze and no pixel-level output was read.

Before the per-pair alignment of @sec:methods, the offset between two Haulani frames' own registrations is small: 332 LAMO pairs at a median of 0.15 grid pixels, 90th percentile 0.27, maximum 0.45; 51 XMO1 pairs at 0.14, 0.25 and 0.41. Only 2 HAMO pairs survive the 3° Sun limit (median 0.62). As a cross-camera check, each of the 80 same-filter XMO6 frames taken by the backup camera FC1 was re-registered against the corresponding FC2 frame: the offset has median 0.14, 90th percentile 0.22 and maximum 0.50 grid pixels, so the two cameras' frames can be paired. Pair counts, from frame metadata only: with the plan's geometry limits there are 15,174 candidate pairs in Haulani and 7,924 in the Ahuna box; adding the 3° Sun limit leaves 2,534 and 1,831; adding shared ground, 498 and 604.

== The detector gate failed <sec:detector-gate>

On 6,170 global practice tiles the detectors find 3.8% of 12 px (420 m) blocks at 30% contrast, and none of the 40 on the 1,600 Haulani tiles. The gate is 50%. The fakes are visible: the reviewers found 15 or 16 of the 16 blocks they were shown (@sec:reviewer-gate). The problem is the ground. At this scale Ceres is so densely cratered that a planted block rarely makes its tile stand out from other cratered tiles: a 12 px block raises D1 by about 2 robust standard deviations against a cut at 3.98, and real tiles hold about 150 line segments, which swamp D2. Only bright glints do well: 80% of 10-times glints on global practice tiles and all of them on Haulani. Averaged over sizes and contrasts the other types are found 0% (L-shapes) to 7.5% (grids) of the time on global practice tiles and up to 8.8% on Haulani; the best single combination, a 12 px block at +50%, reaches 25% (20% on Haulani). @fig:recall a shows recall against size. These numbers are from the rerun after two fixes that matter elsewhere: polar tiles are now sampled at true scale (999 of the 6,170 practice tiles are polar; their correlation with the equatorial mosaic over the same ground rose from 0.51–0.83 to 0.82–0.94) and fake footprints are area-weighted (a rotated 1 px road had lost up to 43% of its darkening to pixel-centre sampling). Neither fix changes a practice conclusion.

A looser cut would pass more fakes, but also more real tiles. If 1% of tiles passed each detector, recall for the gate fake would be 12.5% (Haulani 32.5%); at 5%, 53.7% (67.5%); at 10%, 73.8% (77.5%). The plan fixed the cut at 0.22%, the share the review budget can cover, and we did not loosen it.

As the plan requires, the global automated structure search stops here, and the paper reports that Dawn's mosaic, searched this way, does not support a measured structure limit. What replaces it is review by eye of every tile in three areas (@tab:review), with planted fakes on a fixed size ladder instead of the plan's rule (the smallest size with 90% detector recall), which has no meaning without detectors. The Ahuna box never depended on the detectors, because all 784 of its tiles are reviewed. There is no global review and no global structure limit; review recall no longer needs the plan's assumption that reviewers do at least as well at larger sizes, because each size is measured separately.

#figure(
  image("figures/recall_by_type.pdf", width: 100%),
  caption: [(a) Detector recall at the review cut against fake size, at ±30% contrast, on global practice tiles (solid; 20 fakes per combination) and Haulani tiles (dashed; 10 per combination). The triangle marks the gate. (b) The 80 fakes of 8 px or more, 16 of each type, as shown to the reviewers in each round: the share labelled artificial-looking by each reviewer and by both reviewers of a round, and the detector recall for the same mix of sizes and contrasts on global practice tiles. The dotted line is the reviewer gate.],
) <fig:recall>

== The reviewer gate failed twice <sec:reviewer-gate>

Each round showed 240 practice tiles on 15 sheets, a mix of top-scoring, random real and fake tiles. Each reviewer had to label at least 80% of the fakes of 8 px or more as artificial-looking, and at most 2% of the random real tiles. No reviewer met both conditions in either round (@tab:reviewers).

#figure(
  table(
    columns: (auto, auto, auto, auto),
    align: (left, left, right, right),
    rule,
    table.header([*Round*], [*Reviewer*], [*Fakes labelled artificial*], [*Random real tiles labelled artificial*]),
    thin,
    [1], [R1], [58/80 (72.5%)], [1/80 (1.25%)],
    [1], [R3, replacing the discarded R2], [67/80 (83.8%)], [2/80 (2.5%)],
    [1], [R1 and R3 agree], [55/80], [0/80],
    thin,
    [2, revised rubric, new tiles], [R4], [51/80 (63.8%)], [4/160 (2.5%)],
    [2, revised rubric, new tiles], [R5], [58/80 (72.5%)], [3/160 (1.9%)],
    [2], [R4 and R5 agree], [49/80 (61%)], [2/160 (1.3%)],
    rule,
  ),
  caption: [Practice review. All reviewers are AI agents.],
) <tab:reviewers>

The first run of reviewer R2 was discarded. It returned 240 rows, but for nine of its sheets none of the IDs matched those printed on the sheet: 144 rows were invented after it loaded all the sheets at once. The merge step now refuses any reviewer whose IDs do not match the sheets, new sheets avoid the characters 0, O, 1 and I, and the rubric asks for one sheet at a time. Three IDs of R3 were single misread characters and were repaired by a fixed rule that accepts only one unambiguous match.

The rubric was then revised once, as the plan allows, and a second round used new tiles. It did not help. By type (@fig:recall b), the two reviewers of round 2 agreed on 15 of 16 blocks and 14 of 16 grids, but on only 9 of 16 L-shapes, 8 of 16 roads and 3 of 16 disks (pads).

The fallback in the plan therefore applies: a tile becomes a candidate only when both reviewers label it artificial-looking. Agreement is weaker evidence than it looks, because the two reviewers of each practice round ran on the same AI model and their errors are not independent. The two real tiles that both reviewers flagged in round 2 are a mosaic seam that cuts a crater (−47.787°, 276.298°) and a cluster of small craters (−4.096°, 277.808°). For the main review the two reviewers run on different models (`css/claude-opus-5-5` and `muse-code/muse-ember-1.1`), the adjudicator on a third (`anthropic/claude-sonnet-5-6`), and the model behind every finished batch is checked in its session file before merging, because in the dry run below one reviewer's provider truncated images and fell back to another model without saying so.

== Two-panel review and the dry run

The Ahuna box and Occator sheets carry a second picture of each tile from a single frame. Its value is mostly a second date and a panel without mosaic seams, not a different lighting direction: the 273 clear frames of the Ahuna box at 40 m per pixel or finer have the Sun at azimuth 69 to 83° from the box centre (LAMO median 75°, XMO1 80°), and per ground point the spread of Sun azimuth over the sharp frames covering it is a median of 7.8° and a maximum of 12.2°. No point of the box reaches 20° (computed from frame metadata only). Lit differently only at 73 m per pixel (XMO6, 12 clear frames, median 57°) and 144 m per pixel (HAMO, 71 clear frames, 10 to 352°). Since Tier A needs frames at least 20° apart in Sun azimuth, it is out of reach for structures smaller than about 4 px in those coarser frames, roughly 300 to 600 m. The rule was not loosened; such finds can at best be "Tier B, lighting-limited". The two-panel format was tried out on Haulani: 24 tiles and 16 fakes, one per type and size, on 5 sheets, with second panels from clear LAMO frames of about 34 to 37 m per pixel. For Occator, a greedy cover by the index footprint model picks 20 clear frames of 40 m per pixel or finer (14 LAMO, 4 XMO7, 2 XMO1) that cover all 400 tiles; all 20 register successfully.

The end-to-end dry run used the box route, not the detectors, which find 0 of 40 such blocks on Haulani: 20 blocks of 12 px at ±30% were planted into copies of Haulani mosaic tiles and into every covering frame (447 frames carrying 1,290 planted copies), shown on 20 two-panel sheets of 8 tiles with 140 untouched tiles, reviewed by both reviewer models and run through the candidate checks. All 20 planted blocks reached Tier B (the pass mark is 10) and 0 of the 140 untouched tiles became candidates. Two caveats are part of the result. Tier B is automatic once both reviewers agree, so the pass measures reviewer agreement plus the wiring, not the candidate checks; and blocks were tested only at 12 px and ±30% on well-covered tiles. All 20 carried the single reason "size not measured". By model, on planted blocks: `css/claude-opus-5-5` 5 of 5, with 2 of 51 untouched tiles called artificial-looking; `anthropic/claude-sonnet-5-6` 16 of 16, 0 of 112 (2 unclear); `muse-code/muse-ember-1.1` 19 of 19, 0 of 117 (2 unclear). Reviewer A could not be held on its named model, so batches were redone until no sheet had the same model in both slots; batches now hold at most 5 sheets per agent run, each in its own folder. Two measurements in the dry run are the reason automatic positions and heights are advisory only: the automatic feature pick landed 5.8 to 11.0 px from the block centre (on its edge or its shadow), and automatic shadow heights in sharp frames came out at per-block medians of 93 to 156 m against a true 192 m, 30 to 50% low.

== Frame stacks on Haulani <sec:practice-stacks>

*Change.* Of 429 pairs sharing ground, 385 were searched (44 with too little overlap, none failing the 0.5 px offset after alignment), over 21,917.8 km² of ground with an exposure of 93,749.3 km². They gave 5,601 blobs in 3,814 places: 1,444 visible on one side only, 1,089 unclear in further frames, 886 refuted, 343 confirmed and 52 with no further frame. Through the four steps: 343 confirmed (4 of them step-untestable), 86 passing step 2, 6 passing step 3, and 0 above the bar, by construction, because the bar of 7.64 is the score of the strongest of those 6. Before the further-frame rule was relaxed (an unmeasurable comparison counts as unclear, not as a refutation) the bar was 5.98. The ten confirmed changes we inspected were all shadows on crater-wall slopes of 18 to 25° that move with small changes of the Sun; that is the relief that step 3 removes.

Planted changes show why this stream gives candidates only, never a limit. Detection alone finds 97 to 100% of 12 px squares at ±30%. The complete rule, above the bar, keeps 2 to 25% of planted squares of 2 to 12 px at ±15% to ±50%: the best is 24.5% (12 px, +30%), every other combination 21% or less, and 12 px at −50% and +50% only 17% and 16%. There is no useful change limit to quote; in the main runs the change stream produces candidates and a description of recall.

*Glints.* 3,168 excess blobs, in 111 spots with a point source in the raw frame, over 26,548.1 km² with an exposure of 676,219.7 km². Through the steps: 9 point-like in 2 frames, 4 quiet in the other frames (5 go to Tier C as natural bright spots), 4 with detector positions apart, and 0 above the bar of 21.65, again by construction. In 8 frames the raw-frame check ran into its cap of 100 per frame and 395 excess blobs were never checked; they stay in the cut-flow. The background rate passing steps 1 to 3 is 6 change places per 21,917.8 km² (2.7 per 10,000 km²) and 4 glint spots per 26,548.1 km² (1.5 per 10,000 km²). Planted 1 px glints pass the complete rule above the bar in 0% of cases at 1.25 times the local level, 18% at 1.5, 39% at 2, 64% at 3 and 70% at 10.

*Background scaling self-test.* Splitting Haulani at longitude 6.67° into a west third and an east two thirds, and using each part in turn as the background for the other through the same code as the main run: for change, 2 places pass steps 1 to 3 in the west and 4 in the east, with expected 4.0 against 4 observed (Poisson $p = 0.57$) and expected 2.0 against 2 observed ($p = 0.59$). For glints all 4 passing spots lie between longitude 11.1 and 11.5°, so the west half as background gives an expectation of 0 against 4 observed and $p$ is not defined ("no practice cases"); east as background gives 2.0 against 0 ($p = 1.0$). That zero-background direction is degenerate at these counts and says nothing about the full-Haulani scaling; it does show that the glint background is clustered rather than spread evenly, so the scaling is an approximation. The searched area and exposure were split in the same thirds, so the two expectations are equal here by construction; unequal ratios are covered by a unit test.

*Colour.* The thresholds from Haulani are 11.55 (HAMO) and 20.47 (XMO1); the XMO6 set has none. Colour has no Tier A rule.

== VIR spot spectra on Haulani <sec:practice-spectra>

Haulani's crater floor against terrain farther out, in 4 cubes, checks the spectra tool against published signs: the brightness ratio is above 1 in all four cases (1.04 to 1.15), the 1.2 to 2.2 µm slope negative in all four, the 2.7 µm band-depth change negative in all four, and the fitted temperature lower in all four (−0.8 to −8.3 K). The 3.1 µm depth is mixed (−0.032 to +0.007) and 3.4 µm small and of varying sign. The 3.95 µm band goes against the published sign in 3 of the 4 cases, and heat is 23 to 43% of the signal in that band in the same two phases (median thermal share at 3.95 µm: HAMO 0.43, LAMO 0.23), so that band depends on the thermal model rather than on the ground. Two choices were made after looking at Haulani spectra — the band windows were moved after two cubes, and the glitch mask was added after the first practice run; it changed the HAMO 3.95 µm result at 10 km from +0.012, as published, to −0.014, and was kept because its main culprit reads negative radiance. Haulani's own band agreement is therefore not an independent test, which is why spectra are descriptive only. The false-flag rate of the three tests together is 0.42%, 0.34% and 0.36% of random spots per cube (HAMO, LAMO, XMO6, from 11,980, 11,920 and 11,898 spots).

== Lights and heat <sec:practice-lights-heat>

*Lights.* Of the 175 practice night frames, 120 were searched; 55 had fewer than 200 night pixels. 1,170 fake lamps were planted per power. A single detection, which is description only, is recovered 0.9%, 12%, 22%, 29%, 35%, 44%, 57%, 71% and 79% of the time at 1, 3, 10, 30, 100, 300, 1,000, 3,000 and 10,000 W (@fig:power a). It depends mostly on pixel size: in 28 frames finer than 50 m per pixel a 30 W lamp is recovered in 88% of placements and a 300 W lamp in all of them; in 20 frames at 50 to 150 m a 1 kW lamp in 95%; in 65 frames coarser than 400 m a 3 kW lamp in 48%. Clear-filter frames do far better than colour-filter frames at low power, 58% against 3% at 100 W. The lamps of an earlier version were drawn with the structure fakes' 0.6 px blur, wider than this camera draws a point, which flattered the recall; with each filter's own PSF it falls from 0.96 to 0.79 at 10 kW and from 0.78 to 0.46 for colour frames at 3 kW, while clear-filter recall hardly moves. If the published PSF diameters already include the pixel, acceptance at high signal falls to at most 46% in a noise-only test, so these recalls may still be optimistic. The search found 312 sources in 50 of the practice frames, 2.6 per frame on average and 0 at the median; they are a false-alarm count and were not examined as candidates. A map of hot detector pixels (1 position on the FC1 camera, 71 on FC2) removed 8 more. No practice source lay on sunlit terrain.

What a lamp limit can cover is set by geometry, not by brightness. In practice no point at all is covered by 2 frames of 150 m per pixel or finer: the practice Tier A coverage is 0. Steady lamps planted at 400 points seen by 98 frames and judged by a relaxed matcher ("matched in any 2 frames") give clustered recall 0.041 at 300 W, 0.500 at 1 kW (with the lower bound, fewer than 7.3 lamps), 0.776 at 3 kW (fewer than 4.3) and 0.929 at 10 kW (fewer than 3.4), and nothing below 300 W. These numbers are labelled relaxed wherever they are used; the frozen-rule recall can only be measured on main frames, and was measured in Phase 6 by planting lamps at covered points (@sec:results-power). The main-set geometry, from frame footprints and resolutions only, covers 5.1% of Ceres at the required resolution and multiplicity, 3.5% of the Ahuna box, 17.0% of the Ahuna region and 0% of the Occator crater box (of 20,000 random points on Ceres and 4,000 in each area). A lamp limit therefore applies to that covered share only.

*Heat.* All 111 practice cubes over Haulani and Ikapati were processed, 1,730,399 pixels. The residual scatter is 2.45 K, and the flag thresholds are 17.08 K and 20.56 K. 109 pixels in 19 cubes were flagged; like the light sources, they are a false-alarm count. No practice pixel was saturated at 5 µm. Reflected sunlight is a median of 10.4% of the 5 µm radiance, 15.6% in the worst cube; it is estimated, not subtracted. @tab:heat gives the smallest tested hot area recovered at least half the time, single detection; the tested areas are a factor of about 3 apart (@fig:power b).

#figure(
  table(
    columns: (auto, auto, auto, auto, auto, auto),
    align: (left, right, right, right, right, right),
    rule,
    table.header([*Phase (cubes)*], [*Pixel area*], [*300 K*], [*400 K*], [*600 K*], [*1000 K*]),
    thin,
    [LAMO (66)], [9,004 m²], [900 m²], [90 m²], [9 m²], [0.9 m²],
    [HAMO (39)], [168,953 m²], [16,900 m²], [1,690 m²], [169 m²], [17 m²],
    [XMO6 (6)], [17,703 m²], [not reached], [531 m²], [53 m²], [5.3 m²],
    rule,
  ),
  caption: [Smallest tested hot area recovered in at least half of the placements, on practice cubes (`results/practice/heat.json`).],
) <tab:heat>

Tier A practice plants a steady spot in every cube that sees a ground point and asks for flags on at least 2 dates. Over Haulani (159 trial clusters; 1,250 of 4,000 uniform points covered, 31.3%; median pixel area 136,890 m²): at 300 K, filling a tenth of a pixel (13,700 m²) is recovered 0.730 of the time; at 400 K, 1,370 m² gives 0.943 and 4,100 m² all; at 600 K, 137 m² gives 0.950 and 411 m² all; at 1,000 K, 13.7 m² gives 0.686 and 41 m² all. Over Ikapati (147 clusters; 35.7% covered; 174,471 m²) the same fractions of a pixel give 0.878, 0.959, 0.966 and 0.844. Shifting every flagged pixel of a cube by its own random offset of 0.57 to 5.68 km and matching again (200 trials) expects 0.0 chance Tier A spots. The practice spots were planted at exact ground points, whereas the main rule groups flagged pixels within 2 VIR pixels of the coarser cube, so the Tier A recall under the main rule was measured in Phase 6 (@sec:results-power).

#figure(
  image("figures/power_recall.pdf", width: 100%),
  caption: [(a) Single-detection recovery of fake lamps against in-band power in the 120 searched practice night frames, overall and by pixel size (number of frames in brackets). (b) Recovery of fake hot spots against hot area in the practice VIR cubes, for four temperatures and three mission phases.],
) <fig:power>

== Gamma rays

The HAMO-phase file has 11,134 spectra, of which 11,126 are used (8 dropped for missing or short live time). With 68 parameters the background model reaches χ²/dof = 1.31, inside the gate of 1.5; the plan's model without the added terms gave 2.24 here, and 4.3 and 45 on LAMO and XMO1, where the final model gives 1.38 and 1.35 (fit quality read before the freeze, no source output). Over 200 shuffles the largest TS has a median of 20.7, and its 99th percentile, 43.2, is the global threshold. The typical uncertainty of a point-source amplitude is 0.59 counts/s at 385 km. The stream's own practice fakes describe the pipeline and are not a limit: of 200 at each amplitude, none is recovered at 0.59 or 1.18 counts/s, 0.5% (1 of 200) at 1.77, 4.5% (9) at 2.36, 13.5% (27) at 2.95, 76% (152) at 4.13 and 99.5% (199) at 5.90 (@fig:gamma), and the Tier A fraction, above the threshold and at least 2σ in both HAMO halves, equals the recovered fraction at every amplitude. The Phase 6 procedure that gives the main limits was self-tested on the two HAMO halves with the same threshold (`results/practice/phase6_selftest_gamma.json`): in the global scan, Tier A is reached by 0.765 of fakes at 7σ (4.13 counts/s) and 0.92 at 8σ (4.72 counts/s), with σ the grid-median amplitude uncertainty; in the fixed test at a Haulani stand-in point, 0.935 of fakes at 5σ of that point's uncertainty (2.50 counts/s) reach TS 9. These too are practice numbers; the gamma limits are taken only from the same fakes on the LAMO and XMO1 data. The fixed test on the real counts at the Haulani stand-in gives TS 0.10, against the targeted-excess level of 9. We found no effective area of the detector against energy in the instrument paper @prettyman2011 or the archive documents, so gamma-ray limits stay in counts/s at 385 km and cannot be turned into an amount of radioactive material.

#figure(
  image("figures/gamma_recall.pdf", width: 55%),
  caption: [Practice description, not a limit: recovery of the gamma stream's own fake point sources above the global threshold, HAMO practice data, 200 fakes per amplitude. The main gamma limits come from the Phase 6 fakes of `src/phase6.py gamma` on the LAMO and XMO1 data.],
) <fig:gamma>

== Radio <sec:radio-practice>

The snapshot search found the 11 Ceres snapshots of @tab:radio, and the same query found 18 Saturn, 12 Mars, 17 Vesta, 14 Pallas and 10 Hygiea snapshots. The image route, which the plan's radio gate tests, needs a CASDA account and was never run, so all 11 image limits stay empty and the 20 placebo snapshots (10 Vesta, 5 Pallas, 5 Hygiea) are listed but unmeasured.

A weaker catalogue route uses only the component tables of single observations, which can be read without an account. Only snapshot 7 (VAST, SB51199) has one. Its controls behave: all 5 Saturn snapshots with such a table are detected at 53 to 93σ, within 1″ of the predicted position. The two Mars snapshots with a table were expected at only 5.6σ and 0.8σ, and neither is detected. In SB51199, of 624 known sources seen in 10 other epochs, at least 90% are catalogued from 6 times the local rms upward (5 to 6 times the rms is 77% complete), so the catalogue limit is 6 × rms rather than the 5 × rms of the image route. A separate table, the RACS-mid1 per-observation catalogue for snapshot 2, finds Saturn and 2 Mars snapshots at 25 to 89σ and places nothing on the tracks of 4 Pallas and Hygiea placebos.

The VLASS route passed its planet gate 4 of 4. All 15 planet snapshots (4 Saturn, 4 Mars, 4 Uranus, 3 Neptune) were found at 20 to 77σ, at 0.6 to 1.8 times a 200 K disk estimate. The 4 placebos (3 Vesta, 1 Hygiea) are all below 5σ, the highest at 3.4σ; 52 reference-epoch measurements peak at 3.2σ, so the condition "under 3σ in every reference epoch" failed by chance once in 52. The chance rate at shifted tracks is at most 3% per snapshot (median 0), so with 4 snapshots at most 0.12 chance peaks of 5σ or more are expected at Ceres before the reference-epoch condition. The control rms has a median of 0.152 mJy per beam (0.121 to 0.225), which projects, but does not measure, $S_"lim" approx 5 times 0.152 slash 0.85 = 0.9$ mJy at Ceres. Ceres' position was not measured in any radio method before the freeze.

== The claims <sec:practice-claims>

*C1.* The pyramid test was tuned on synthetic data and then validated once, unchanged. The first run scored 32 of 50 pyramids and 0 of 50 domes, with noise from 44 km Haulani windows that held real relief (130 to 210 m, not flat ground). After seeing that, we took the noise from the flattest 5% of 11 km Haulani windows (about 75 m), moved the edge measure onto the fitted face edges of the 0.25 km grid against the flank band, and kept the fewest cone faces within 1% of the best cross-validated RMS (a spare sixth face had added a false edge). That scored 47 of 50 pyramids and 0 of 50 domes: a tuning result. The code was then frozen and run once with a never-used seed (914000000) and noise windows sharing no pixel with the tuning ones, and rougher (87 to 93 m): 97 of 100 pyramids flagged and 0 of 100 domes, with flank slopes between 25° and 45° (5th to 95th percentile). That is the gate result. The three missed pyramids failed the 20% RMS criterion, not the edge one, and neither threshold (20%, edge ratio 3) was ever changed.

What "dome-like" can rule out is bounded by edge sharpness. With the tuned code, pyramids whose edges are blurred by σ = 0.25 km are all flagged (12 of 12), at 0.5 km only 1 of 12, and at 1 and 2 km none; on very rough ground (430 to 700 m of relief) 2 of 10 are flagged. Shapes outside the two model families (20 more, on holdout noise) confirm the limit: 7 domes with a summit pit and 7 with a lobe were never flagged, as expected, and neither were any of 6 pyramids eroded by a 3 px (0.75 km) Gaussian. A "dome-like" verdict therefore rules out a sharp-edged pyramid of Ahuna's size, not every worn-down faceted shape; the matched-pyramid test and the third outcome "inconclusive" exist for that reason. A very large footprint cannot give "dome-like" either: a Haulani feature of 844 km² gave 0 of 50 matched pyramids flagged and so "inconclusive". On synthetic targets the noise scale the test estimates came out at 0.995 and 1.014 against a true 1, with the right verdict.

*C2.* A crater against its own inverted copy gives $S = 1.00$, with the full masking in place, and against white noise abs($S$) stays under 0.2. Against smoothed noise $S$ reaches about 0.3, so the verdict rests on the $p$-value against the controls, not on the size of $S$. All 401 control craters have a complete DTM once the global DTM is read across longitude 0°/360°; before that fix, which the independent check prompted, 8 craters near that edge were marked incomplete. One more crater is removed by the 40 km exclusion around Ahuna. Against a practice stand-in mountain (a Haulani feature) the 401 masked controls give median $S = -0.219$, 95th percentile 0.373 and maximum 0.795.

*C3.* The square was located at 20.079° N, 242.042° E, about 470 m across, by matching the published mosaic PIA21925 @pia21925 to the DLR Occator mosaic (correlation 0.82). In doing so it was seen before the freeze, in PIA21925, in the 32 m mosaic and in three close-up frames, when the blurred parts of that published image were repaired at the author's request. The C3 rules had been written in the plan earlier and were not changed on its account except where §12 says so, and no C3 number was computed. In PIA21925 the bright strip along the lower side of the square lies on a strip of 35 m fill between close-up frames. It is absent in single frames FC21B0095309 (5.4 m per pixel) and FC21B0096166 (7.7 m per pixel), while the four-sided bright patch is present in both. These two frames have nearly the same Sun direction, so they do not test the shape independently. The frame test itself was tried on Haulani, at a stand-in spot (5.0° N, 11.5° E) with set directions 60.5° and 78.5°: 11 of 49 usable frames showed both, but under a single Sun azimuth, and 154 of 199 edge-matched control spots were at least as strong, giving $p_"chance" = 0.775$ — correctly not persistent. A random spot shows two set directions in 13.4% of the frames that cover it, which is why the persistence rule needs the chance control as well as three frames.


// ============================================================================
= Main results <sec:results>

// Freeze: docs/lab_notebook.md "Freeze (2026-12-26 20:27 UTC)"; amendments: preregistration.md §15.
The pre-registration was frozen with the git tag `prereg-freeze-v1` on commit `bd6b1fd` at 20:27 UTC on 26 December 2026, and the main runs started a minute later. Four dated amendments followed, all in its §15. A1 corrected how the Phase 6 lights limits count trials, before any main lights result had been read. A2 made the reference-dome windows of claim C1 read across longitude 0°/360° after that step crashed; Ahuna's own C1 result is unchanged by it. A3 records who redid failed review batches and where the reviewers ran. A4 records a defect in the structure checks of the Occator box, left unpatched. Every number below is read from a committed file, and the Typst source names the file beside each number that is not obvious.

// results/main/candidates/global/summary.json (heat tiers, chance_expected); results/main/candidates/ahuna/summary.json (change tiers)
Two streams produced Tier A items under their frozen rules: 23 heat places, where 0.84 were expected by chance, and 1 change place in the Ahuna box. No structure, light, glint, gamma-ray or radio candidate reached Tier A. Under the plan, a Tier A item is "an unexplained feature" until it has been checked, and natural causes stay the default (@sec:tier-a).

== Structures <sec:results-structures>

Every tile of the three review sets was labelled by both reviewer slots (@tab:review-outcome). The planted fakes, shuffled among the real tiles, measure what the review could see; they are counted separately and are never candidates. In the Ahuna box no real tile was labelled artificial-looking by both reviewers. In the Ahuna region and in the Occator crater box one tile each was (@tab:struct-cands).

#figure(
  table(
    columns: (1.8fr, auto, auto, auto),
    align: (left, right, right, right),
    rule,
    table.header([*Step*], [*Ahuna box*], [*Ahuna region*], [*Occator crater box*]),
    thin,
    [Tiles labelled by both slots], [944], [3,422], [464],
    [Planted fakes set aside], [160], [160], [64],
    [Real tiles], [784], [3,262], [400],
    [Sheets], [118], [214], [58],
    [Flagged by one reviewer only, or unclear by both (never candidates)], [12], [17], [13],
    [Artificial-looking by both reviewers: candidates], [0], [1], [1],
    [Tier A / B / C], [0 / 0 / 0], [0 / 0 / 1], [0 / 1 / 0],
    rule,
  ),
  caption: [Cut-flow of the structure review (`results/main/candidates/<area>/cutflow_structures.csv`, with `ahuna`, `region` and `occator` as the area). The tiles flagged by one reviewer only are listed in `one_reviewer_structures.csv` beside each cut-flow.],
) <tab:review-outcome>

@tab:struct-limits gives the limits. Each row rests on its own fakes: 10 per type and size in the box and the region, 4 in Occator, all at ±30% contrast. With no Tier A structure in any of the three areas, $N_"max" = 3.0 slash "recall"_"low"$ is the 95% upper limit on the number of objects of that kind and size in the area, if they look like the fakes. The column "≥ size" takes the weakest bound among that size and all larger sizes of the type, so that a large, easy fake does not speak for a small one.

// results/review/ahuna_limits.csv
The Ahuna box is the best-measured area. Both reviewers found 10 of 10 blocks 16 px long (512 m), 9 of 10 at 12 px (384 m) and 8 of 10 at 8 px (256 m), which give $N_"max"$ = 4.05, 4.95 and 6.08. Blocks of 4 px (128 m) were found once in 10, which gives no limit. Grids were found every time (4.05). Disks are the weak point: 0 of 10 at 3 and 5 px, 5 of 10 at 8 px (13.49) and 9 of 10 at 12 px (4.95). Roads of 60 and 150 px were found 9 times in 10 (4.95), and L-shapes with 12 px arms 6 times (9.88).

// results/review/region_limits.csv, region_recall.csv (road 60: A 8/10, B 1/10, both 1/10)
The region is much weaker. It was reviewed on the 35 m global mosaic, one panel per tile and 16 tiles per sheet, and the two reviewers agreed far less often. Only blocks of 12 px (420 m) or longer (7.63 for that size or larger), 5 × 5 grids (4.05) and 12 px disks (9.88) are limited there. The both-reviewer rule costs most of the recall for thin shapes: reviewer A found 8 of 10 roads of 60 px and reviewer B 1 of 10, so the pair found 1.

// results/review/occator_limits.csv
In Occator, 4 fakes per size give a lower bound of at most 0.4729 even when all 4 are found, so the best limit there is 6.34, reached for blocks of 12 px and more, both grids, L-shapes with 12 px arms and 12 px disks. Roads give no limit for any length taken with all longer ones.

There is no structure limit anywhere else on Ceres: the detectors failed their gate and no global review was made (@sec:detector-gate).

#figure(
  table(
    columns: (auto, auto, auto, auto, auto, auto, auto, auto, auto, auto, auto),
    align: (left, right, right, right, right, right, right, right, right, right, right),
    rule,
    table.header(
      [], [],
      table.cell(colspan: 3, align: center)[*Ahuna box, 32 m/px*],
      table.cell(colspan: 3, align: center)[*Ahuna region, 35 m/px*],
      table.cell(colspan: 3, align: center)[*Occator crater box, 32 m/px*],
      [*Type*], [*px*], [*found*], [$N_"max"$], [*≥ size*], [*found*], [$N_"max"$], [*≥ size*], [*found*], [$N_"max"$], [*≥ size*],
    ),
    thin,
    [Block], [4], [1/10], [n.l.], [n.l.], [0/10], [n.l.], [n.l.], [0/4], [n.l.], [n.l.],
    [Block], [6], [6/10], [9.88], [9.88], [0/10], [n.l.], [n.l.], [1/4], [n.l.], [n.l.],
    [Block], [8], [8/10], [6.08], [6.08], [2/10], [n.l.], [n.l.], [3/4], [12.07], [12.07],
    [Block], [12], [9/10], [4.95], [4.95], [9/10], [4.95], [7.63], [4/4], [6.34], [6.34],
    [Block], [16], [10/10], [4.05], [4.05], [7/10], [7.63], [7.63], [4/4], [6.34], [6.34],
    [Grid], [10], [10/10], [4.05], [4.05], [3/10], [n.l.], [n.l.], [4/4], [6.34], [6.34],
    [Grid], [18], [10/10], [4.05], [4.05], [10/10], [4.05], [4.05], [4/4], [6.34], [6.34],
    [L-shape], [6], [2/10], [n.l.], [n.l.], [0/10], [n.l.], [n.l.], [1/4], [n.l.], [n.l.],
    [L-shape], [12], [6/10], [9.88], [9.88], [2/10], [n.l.], [n.l.], [4/4], [6.34], [6.34],
    [Disk (pad)], [3], [0/10], [n.l.], [n.l.], [0/10], [n.l.], [n.l.], [0/4], [n.l.], [n.l.],
    [Disk (pad)], [5], [0/10], [n.l.], [n.l.], [0/10], [n.l.], [n.l.], [0/4], [n.l.], [n.l.],
    [Disk (pad)], [8], [5/10], [13.49], [13.49], [1/10], [n.l.], [n.l.], [2/4], [n.l.], [n.l.],
    [Disk (pad)], [12], [9/10], [4.95], [4.95], [6/10], [9.88], [9.88], [4/4], [6.34], [6.34],
    [Road], [20], [7/10], [7.63], [7.63], [2/10], [n.l.], [n.l.], [1/4], [n.l.], [n.l.],
    [Road], [60], [9/10], [4.95], [4.95], [1/10], [n.l.], [n.l.], [3/4], [12.07], [n.l.],
    [Road], [150], [9/10], [4.95], [4.95], [3/10], [n.l.], [n.l.], [2/4], [n.l.], [n.l.],
    rule,
  ),
  caption: [Structure limits from both-reviewer recall on planted fakes at ±30% contrast (`results/review/<area>_limits.csv`, also `results/main/phase6_structures.csv`). Size is the long side for blocks, the diameter for disks, the length for roads (width 1 or 2 px), the arm for L-shapes and the overall span for grids (10 px for 3 × 3, 18 px for 5 × 5). $N_"max" = 3.0 slash "recall"_"low"$ with the one-sided 95% Clopper-Pearson lower bound; "n.l." is not limited ($"recall"_"low" < 0.1$). The values are the unrounded `n_max` column; the text column of the same files rounds to one decimal (4.05 prints as "fewer than 4.0"). The point values $3.0 slash "recall"$ and the ladder averages are in the same files.],
) <tab:struct-limits>

#figure(
  table(
    columns: (1fr, 0.8fr, 1.4fr, 1.2fr, 1fr, 1fr),
    align: (left, left, left, left, left, left),
    rule,
    table.header([*Set, blind ID*], [*Tile centre*], [*Reviewer A (css Opus)*], [*Reviewer B (Muse Ember)*], [*Adjudicator (Sonnet 5.6)*], [*Tier*]),
    thin,
    [Ahuna region, T43WRA], [2.458°, 320.121°], [dark L or chevron band, "likely shadowed polygonal crater rim"], [dark angular bent bar], [crater, confidence 3], [C: adjudicator natural class],
    [Occator box, CT8ZTK], [16.750°, 235.754°], [bright box with straight sides and corners], [even-shade diamond patch with straight edges], [artificial-looking, confidence 2], [B: size not measured],
    rule,
  ),
  caption: [The two structure candidates (`results/review/structure_candidates_note.md`; tiers from `results/main/candidates/region/tiers_structures.csv` and `occator/tiers_structures.csv`). The Ahuna box has none. Reviewer descriptions are shortened from their notes.],
) <tab:struct-cands>

*The Occator candidate CT8ZTK stays at Tier B.* The feature the reviewers describe is a bright polygon about 1 km across in the top left of the tile, near 16.922°, 235.631°; the automatic feature pick landed elsewhere in the tile and does not count. The frozen structure checks looked for projected frames only in the `occator` projection set, which has none over this tile, so the tier reads "size not measured". The review sheets had also drawn second panels from the `occatorbox` set, and four of its frames cover the feature: FC21B0065225 (11 May 2016, 36 m/px), FC21B0082598 (17 August 2016, 35 m/px), FC21B0099469 (12 August 2018, 31 m/px) and FC21B0099924 (15 August 2018, 40 m/px, no data at the spot). This defect was found after the freeze; it is recorded as amendment A4 and not patched. It cannot change the outcome much. In all four frames the Sun stands at azimuth 101° to 106°, and Tier A needs two usable frames whose Sun azimuths differ by at least 20°, so Tier A is impossible with these frames and the most they allow is "B, lighting-limited".

The candidate note records a first look at the mosaic and these frames: the same bright polygon, with straight sides and a lower centre, appears on all three dates. That would fit a small polygonal crater or a mesa, and the note says plainly that it is not a verdict. On 27 December the author looked at the mosaic and the three frames and could not tell what it is, so `verdict.txt` stays empty and the candidate stays Tier B. To settle its tier, a person fills in its `verdict.txt` (§10): set the feature position by hand; label each usable frame artificial-looking or not; measure its size; measure the shadow height in each usable frame and check that the heights agree within 30%; run the seam check and, in any frame where the feature is not visible, the absence test; and compare it with the look-alike table, where a polygonal crater or a mesa would make it Tier C. The plan's steps for a strong candidate would add a search of every other frame that covers the spot, at any resolution, for a Sun direction at least 20° away, and a reviewer told to explain it away. Until then it is at most "an unexplained feature".

== Change, glints and colour <sec:results-stacks>

// results/main/stack_change_ahuna_cutflow.json, stack_change_occator_cutflow.json, candidates/<area>/cutflow_change.csv, summary.json
*Change.* @tab:change-cutflow follows the change places through the four-step rule. In the Ahuna box, 453 frame pairs were searched over 12,373.4 km² and gave 3,887 places. Of these, 623 were confirmed by further frames, 156 also passed the step test over all usable frames, 8 also passed the relief test and 1 scored above the Haulani bar. Haulani predicts 7.27 places passing steps 1 to 3 when scaled by exposure (3.39 by area), and 8 were seen; the chance of at least 8 at that expectation is 0.442. So the number of places that pass the tests is what practice ground produces. The one place above the bar, at −3.4564°, 309.1055° with a score of 9.67 against the bar of 7.64, is Tier A by the frozen rule (@sec:tier-a). The review found it is probably a viewing-direction effect at a small shadowed crater, and that 7 of the 8 places passing steps 1 to 3 compare the same June and July 2016 frames (@sec:tier-a-check). Over Occator only 62 pairs qualified, and they covered 63.2 km², 0.1% of the grid; none of its 54 places passed step 2.

#figure(
  table(
    columns: (1.8fr, auto, auto),
    align: (left, right, right),
    rule,
    table.header([*Step*], [*Ahuna box*], [*Occator target*]),
    thin,
    [Clear frames], [327], [106],
    [Pairs sharing ground / with too little overlap], [551 / 98], [62 / 0],
    [Pairs searched (none over 0.5 px after alignment)], [453], [62],
    [Ground searched / exposure (km²)], [12,373.4 / 113,649.9], [63.2 / 2,024.5],
    [Blobs, merged into places], [9,042 → 3,887], [465 → 73],
    [Status: one side only / unclear / refuted / confirmed], [1,278 / 1,001 / 985 / 623], [32 / 4 / 19 / 18],
    [Places in the table (refuted left out, same point merged)], [2,901], [54],
    [(1) confirmed in further frames (of these, step not testable)], [623 (9)], [18 (0)],
    [(2) and step over all usable frames], [156], [0],
    [(3) and not relief], [8], [0],
    [(4) and score above the bar 7.64], [1], [0],
    [Expected background places passing (1)–(3), by exposure (by area)], [7.27 (3.39)], [0.13 (0.02)],
    [Poisson P(at least the places observed)], [0.442 (8 places)], [1 (0 places)],
    [Tier A / B / C], [1 / 2,752 / 148], [0 / 54 / 0],
    [Places without a dossier], [2,736], [54],
    rule,
  ),
  caption: [Cut-flow of the change stream (`results/main/stack_change_<area>_cutflow.json` and `results/main/candidates/<area>/cutflow_change.csv`). Tier C means explained by relief (step 3). Of the Tier B places in the box, 9 are "not testable" and 7 are "as strong as the practice background".],
) <tab:change-cutflow>

// results/main/stack_sensitivity_full_ahuna.csv (above_bar, found), stack_sensitivity_full_occator.csv
Planted changes confirm that this stream gives candidates, not a limit. In the Ahuna box the complete rule keeps between 0% and 40.8% of planted squares of 2 to 12 px at ±15% to ±50% above the bar (the best, 40.8%, for 4 px at +50%), with 41 to 55 plants per combination; detection alone finds every 12 px square at ±30%, and the complete rule keeps 21.6% of them at −30% and 31.7% at +30%. Over Occator the figures range from 0% to 75.0% (4 px at −50%), on the small area searched there.

// results/main/stack_glint_ahuna_cutflow.json, stack_glint_occator_cutflow.json, candidates/<area>/cutflow_glints.csv
*Glints.* In the box, 775 excesses over the stack fit were found and every one got its raw-frame check: no frame reached the cap of 100 checks. 748 were cosmic rays or extended in the raw frame, 2 were larger than 16 px, and 25 point sources made 24 ground spots (@tab:glint-cutflow). None was point-like in two frames, so none passed step 1, and all 24 are Tier B. Occator gave 11 excesses and 2 single-frame spots, both Tier B. Planted 1 px glints pass the complete rule above the bar in the box in 0%, 0%, 10.7%, 38.2% and 85.7% of cases at 1.25, 1.5, 2, 3 and 10 times the local level, and over Occator in 0%, 0%, 2.2%, 32.6% and 83.7%.

#figure(
  table(
    columns: (1.8fr, auto, auto),
    align: (left, right, right),
    rule,
    table.header([*Step*], [*Ahuna box*], [*Occator target*]),
    thin,
    [Clear frames], [327], [106],
    [Ground searched / exposure (km²)], [12,950.0 / 462,045.3], [64.1 / 4,105.8],
    [Excesses over the stack fit (z ≥ 8, at most 16 px)], [775], [11],
    [Removed in the raw frame: cosmic ray or extended / over 16 px], [748 / 2], [9 / 0],
    [Point sources, grouped into ground spots], [25 → 24], [2 → 2],
    [Frames over the cap of 100 raw checks], [0], [0],
    [(1) point-like in at least 2 frames], [0], [0],
    [(2), (3), (4)], [0], [0],
    [Expected background places passing (1)–(3), by exposure (by area)], [1.37 (0.98)], [0.01 (0.00)],
    [Tier A / B / C], [0 / 24 / 0], [0 / 2 / 0],
    rule,
  ),
  caption: [Cut-flow of the glint stream (`results/main/stack_glint_<area>_cutflow.json` and `results/main/candidates/<area>/cutflow_glints.csv`).],
) <tab:glint-cutflow>

// results/main/stack_colour_ahuna.csv (set column: 29 HAMO, 92 XMO1); candidates/ahuna/cutflow_colour.csv
*Colour.* Over the Ahuna box, 121 colour clusters of at least 4 px lie above the Haulani 99.99th percentile, 29 in the HAMO set and 92 in the XMO1 set. Colour has no Tier A rule, so all 121 are Tier B (`results/main/candidates/ahuna/tiers_colour.csv`). This paper does not report their dossiers or VIR spectra.

== Lights, heat and gamma rays <sec:results-power>

// results/main/lights.json (frames, status, sources, frames_with_a_source, sources_dropped_hot); candidates/global/cutflow_lights.csv
*Lights.* Of the 1,888 main night frames, 1,316 were searched and 572 had fewer than 200 night pixels. They held 2,594 sources in 594 frames (1.97 per frame on average, 0 at the median). @tab:lights-cutflow follows them, together with the practice frames, which the cut-flow counts and then sets aside. 661 sources failed the night rule on the terrain model, and none sat on terrain the Sun could reach. Not one repeat at a ground point met the Tier A rule, where 0.03 were expected by chance, so all 1,968 grouped sources are Tier B: single detections, or repeats too coarse for Tier A.

#figure(
  table(
    columns: (1.8fr, auto, auto),
    align: (left, right, right),
    rule,
    table.header([*Step*], [*Removed*], [*Left*]),
    thin,
    [Sources found (5σ, FWHM 0.8–3 px, centre at most 70% of the 3 × 3 sum), main and practice frames], [], [2,940],
    [Detector hot pixel], [28], [2,912],
    [Sunlit terrain (shadow ray to the Sun not blocked)], [0], [2,912],
    [Night rule: local incidence on the HAMO DTM at most 100°], [661], [2,251],
    [Practice frames, reported separately], [249], [2,002],
    [Same ground point in different frames, grouped], [34], [1,968],
    [Tier A repeats (expected by chance 0.03, 95th percentile 0)], [], [0],
    [Tier A / B / C], [], [0 / 1,968 / 0],
    rule,
  ),
  caption: [Cut-flow of the lights stream (`results/main/candidates/global/cutflow_lights.csv`). The chance expectation comes from 200 trials shifting each frame's sources by 3.95 to 39.55 km.],
) <tab:lights-cutflow>

// results/main/lights.json single_detection_limits, recall_by_class.m_px
A single detection, which is description only, recovers 1.9% of planted lamps at 1 W, 30.6% at 100 W, 51.0% at 1 kW and 78.1% at 10 kW over all main frames. In the 311 frames finer than 50 m per pixel the figures are 93.5% at 30 W and 98.4% at 100 W, and in the 811 frames coarser than 400 m they are 22.1% at 1 kW and 65.6% at 10 kW.

The limits rest on the frozen Tier A rule (@tab:lights-limits), measured in Phase 6 with steady lamps planted at one ground point in every frame that sees it. The rule needs 2 frames of 60 m per pixel or finer, or 3 of 150 m or finer, and few places on Ceres have them: 5.1% of Ceres, 3.5% of the Ahuna box, 17.0% of the Ahuna region and none of the Occator crater box. Inside that covered ground, recall jumps between 1 W and 3 W and then barely rises with power: about half of the covered Ceres points never reach Tier A at any power. We have not traced why. In the Ahuna box the covered points fall into only 3 trial clusters, of which 1 is recovered, so the box has no lamp limit at any power. The useful limit is for the Ahuna region: in the 17.0% it covers, fewer than 4.93 steady lamps of 30 W or more in the clear-filter band at 95% confidence (81 of 118 trial clusters found, lower bound 0.6089). For the covered 5.1% of Ceres the figure is 7.59 lamps of 300 W or more. These powers carry up to a factor of 2 from the lamp spectrum and up to 2 from the sub-pixel position (§6.8), and they hold only at the moments the frames were taken.

#figure(
  table(
    columns: (1.3fr, auto, auto, auto, auto, auto, auto),
    align: (left, right, right, right, right, right, right),
    rule,
    table.header([*Area*], [*Covered share*], [*Trials*], [*1 W*], [*3 W*], [*30 W*], [*300 W to 10 kW*]),
    thin,
    [Ceres], [5.1%], [50], [0/50, n.l.], [23/50, 8.86], [25/50, 7.97], [26/50, 7.59],
    [Ahuna box], [3.5%], [3], [0/3, n.l.], [1/3, n.l.], [1/3, n.l.], [1/3, n.l.],
    [Ahuna region], [17.0%], [118], [2/118, n.l.], [72/118, 5.65], [81/118, 4.93], [81/118, 4.93],
    [Occator crater box], [0%], [0], [no Tier A geometry], [], [], [],
    rule,
  ),
  caption: [Lamp limits under the frozen Tier A rule, at points covered at Tier A geometry: trial clusters found of those planted, then $N_"max"$ (`results/main/phase6_lights.json`, `frozen_rule_at_covered_points`; covered shares of 20,000 points on Ceres and 4,000 per area from `results/lights_coverage.json`). Over all planted points, the reading the lights stream itself prints, the figures are Ceres 147/280 and 6.33 from 300 W, Ahuna box 3/6 and 19.59 from 3 W, Ahuna region 108/161 and 4.96 from 30 W. Powers are in band, radiated into 2π sr.],
) <tab:lights-limits>

// results/main/heat.json (cubes_used, pixels, residual_sigma_K, flagged_pixels, cubes_with_flags, saturated_daytime_pixels, reflected_sunlight_share_at_5um)
*Heat.* 1,426 of the 1,427 main VIR cubes were usable, 21,317,555 pixels. The residual scatter is 2.52 K (3.06 K per cube at the median), slightly above practice (2.45 K). 12,286 pixels in 343 cubes passed the practice flag thresholds, 8.6 per cube on average against 0.98 in practice, and 228,965 daytime pixels were saturated at 5 µm, where practice had none. The heat review traced these to bad-element codes rather than saturation (@sec:tier-a-check). Reflected sunlight is a median of 10.5% of the 5 µm radiance and 19.6% in the worst cube; it is not subtracted.

@tab:heat-cutflow follows the flags. Touching flagged pixels of one cube become 1,634 spots, 32 of them in practice cubes, and spots of different cubes within 2 VIR pixels become 1,577 places. 23 places were flagged on 2 dates and are Tier A by the frozen rule, where 0.84 were expected by chance (95th percentile 3.0). They are listed in @tab:heat-tier-a. The review found all 23 explained or probably explained by sunlit ground that the terrain model tilts away from the Sun, flagged twice because both cubes share one geometry (@sec:tier-a-check).

#figure(
  table(
    columns: (1.8fr, auto, auto),
    align: (left, right, right),
    rule,
    table.header([*Step*], [*Removed or merged*], [*Left*]),
    thin,
    [Flagged pixels (2 touching above 17.08 K, or 1 above 20.56 K), main and practice cubes], [], [12,395],
    [Touching pixels of one cube to spots], [10,761], [1,634],
    [Practice cubes, reported separately], [32], [1,602],
    [Same ground point in different cubes, grouped], [25], [1,577],
    [Tier A: flagged on 2 dates (expected by chance 0.84, 95th percentile 3.0)], [], [23],
    [Tier A / B / C], [], [23 / 1,554 / 0],
    rule,
  ),
  caption: [Cut-flow of the heat stream (`results/main/candidates/global/cutflow_heat.csv`). The chance expectation comes from 200 trials shifting each cube's spots by 0.2 to 1.95 km.],
) <tab:heat-cutflow>

// results/main/phase6_heat.json, main_rule, smallest tested area with a limit per temperature
@tab:heat-limits gives the Tier A recall of steady hot spots under the main grouping rule, planted at 4,000 points per area in every cube that sees them. At each temperature recall jumps from almost nothing to most fakes across one step of the tested areas, which are a factor of about 3 apart, so the table gives the smallest tested area with a limit. The exact-points reading of practice gives the same counts in every cell listed. A zero-detection limit holds only where nothing reached Tier A. That is true of the Ahuna box, where the 50.35% of points seen by cubes of 2 dates give, for example, fewer than 3.55 spots of 1,360 m² at 400 K and fewer than 3.53 of 136 m² at 600 K. The Ahuna region and the Occator crater box hold one Tier A heat place each, and the rest of Ceres 21, so their rows are recall, not limits. The pre-registered formula needs zero Tier A, and the frozen tiers stay as they are. The review found ordinary causes for all these places (@sec:tier-a-check), which makes them ordinary ground, but a reading made after the fact does not turn them into zero Tier A under the frozen rule. A reader who accepts the review can take these rows as the limits they would be; the paper does not. All of a fake's light lands in one VIR pixel, so the areas may be optimistic by a factor of about 2 to 4.

#figure(
  table(
    columns: (1.2fr, auto, auto, 1fr, 1fr, 1fr, 1fr),
    align: (left, right, right, right, right, right, right),
    rule,
    table.header([*Area*], [*Covered*], [*Trials*], [*300 K*], [*400 K*], [*600 K*], [*1000 K*]),
    thin,
    [Ahuna box (no Tier A)], [50.35%], [250], [13,600 m²: 192/250, 4.17], [1,360 m²: 221/250, 3.55], [136 m²: 222/250, 3.53], [13.6 m²: 183/250, 4.40],
    [Ahuna region (1 Tier A)], [32.32%], [469], [15,500 m²: 326/469, 4.56], [1,550 m²: 424/469, 3.41], [155 m²: 434/469, 3.32], [15.5 m²: 313/469, 4.76],
    [Occator crater box (1 Tier A)], [77.98%], [712], [16,000 m²: 498/712, 4.48], [1,600 m²: 699/712, 3.09], [160 m²: 710/712, 3.03], [16 m²: 470/712, 4.76],
    [Ceres (23 Tier A)], [14.72%], [70], [17,300 m²: 56/70, 4.25], [1,730 m²: 65/70, 3.51], [173 m²: 69/70, 3.21], [17.3 m²: 54/70, 4.45],
    rule,
  ),
  caption: [Tier A recall of steady hot spots under the main grouping rule: the smallest tested hot area with a limit, trial clusters found of those planted, and $N_"max"$ (`results/main/phase6_heat.json`). The next smaller tested area gives no limit in every cell. "Covered" is the share of 4,000 points seen by cubes of at least 2 dates. Only the Ahuna box row is a zero-detection limit under the frozen rule; the other rows hold Tier A places that the review explains (@sec:tier-a-check) but the frozen rule still counts.],
) <tab:heat-limits>

// results/gamma/main.json; results/main/phase6_gamma.json; results/main/candidates/global/cutflow_gamma.csv
*Gamma rays.* @tab:gamma lists the rows used. The background model reaches χ²/dof 1.375 on LAMO and 1.345 on XMO1. On these data the largest TS over 200 time shifts has a median of 81.34, against 20.7 on the HAMO practice data, and its 99th percentile, the global threshold, is TS 384.95, against 43.2 in practice. No peak exceeded it, so the scan has no candidate. The Phase 6 scan fakes show what that threshold costs: 0 of 200 fakes were recovered at every amplitude from 2σ to 8σ, that is up to 0.366 counts/s at 385 km, with the grid-median σ of the amplitude at 0.0458 counts/s. *The global gamma-ray scan therefore gives no limit.* The stream's own fakes, which are description only, were not recovered up to 10σ (0.458 counts/s) either.

The fixed test at Ahuna's gazetteer centre does better: it tests one position, so its threshold is TS 9 rather than the largest peak over the whole sphere. Fakes there reach TS 9 in 47 of 200 at 2σ of that point's uncertainty (0.094 counts/s), 163 at 4σ (0.189 counts/s; $N_"max"$ 3.93), 188 at 5σ (0.236 counts/s; 3.32) and 200 of 200 from 7σ (0.330 counts/s; 3.05). On the real counts the exact fit at Ahuna returned an amplitude of 0 and TS −130.7, far below 9. A constrained refit should not fall below the null, so a negative TS points to a refit that did not reach the null optimum; we have not traced it, and it does not change the outcome. Because no effective area of the detector is known, these are count rates at 385 km, not amounts of radioactive material. The thermal plus epithermal neutron map at Ahuna lies −0.0262 counts/s from its degree-4 fit, −1.31 times its error, against a map rms of 0.0256 counts/s.

#figure(
  table(
    columns: (1.6fr, auto, auto),
    align: (left, right, right),
    rule,
    table.header([*Step*], [*LAMO (CSL)*], [*XMO1 (CXL)*]),
    thin,
    [GRaND rows], [115,056], [44,396],
    [Missing or short live time], [84], [13],
    [Instrument not configured], [3], [2],
    [Triples-rate outlier], [3], [0],
    [Rows used], [114,966], [44,381],
    [Background parameters, χ²/dof], [129, 1.375], [73, 1.345],
    [Peaks above the global threshold TS 384.95 (both phases together)], table.cell(colspan: 2, align: center)[0],
    [Targeted test at Ahuna, TS ≥ 9 (at most Tier B)], table.cell(colspan: 2, align: center)[no; TS −130.7],
    rule,
  ),
  caption: [Cut-flow of the gamma-ray stream (`results/gamma/main.json` and `results/main/candidates/global/cutflow_gamma.csv`).],
) <tab:gamma>

== Radio <sec:results-radio>

// results/radio_vlass_measured.csv (Ceres rows); results/radio_ceres_catalogue.csv; results/radio_racsmid_all.csv; candidates/global/cutflow_radio.csv
Ceres was measured in 6 of the 16 radio rows (@tab:radio-results): the 4 VLASS snapshots, the VAST catalogue of snapshot 7 and the RACS-mid1 catalogue of snapshot 2. The other 10 ASKAP snapshots have neither an image measurement, since no CASDA account was available, nor an anonymous single-observation catalogue, so they give no limit. Nothing reached 5σ at Ceres. In VLASS the peaks within one beam of the track are 2.3σ to 2.4σ, and every reference epoch stays under 3σ (highest 2.3σ). The flux limits, after the Quick Look correction, are 0.741 to 0.994 mJy, and after Ceres' thermal flux is subtracted they give transmitter limits of 5,050 to 28,300 W EIRP over the 2.07 GHz band. The catalogue limit of snapshot 7 is 6 times its 0.234 mJy rms, 1.404 mJy, or 7,510 W over 288 MHz. The RACS-mid1 catalogue has no component on Ceres' track in snapshot 2 (noise 0.162 mJy), and, as expected, gives no limit. The VLASS limits are below the 3 mJy per beam under which Gordon et al. @gordon2021 call Quick Look fluxes often unreliable, and the 0.85 flux-scale factor is assumed for epochs it was not measured on.

#figure(
  table(
    columns: (2fr, 1.3fr, auto, auto, auto, auto, auto, auto),
    align: (left, left, right, right, right, right, right, right),
    rule,
    table.header([*Method, snapshot*], [*Mid time (UTC)*], [*d (AU)*], [*rms (mJy)*], [*Peak*], [*$S_"lim"$ (mJy)*], [*$S_"th"$ (mJy)*], [*EIRP limit (W)*]),
    thin,
    [VLASS V1, epoch 2.1], [2020-10-25 01:59], [2.4053], [0.149], [2.4σ], [0.876], [0.267], [20,600],
    [VLASS V2, epoch 2.2], [2021-11-12 11:16], [1.80307], [0.126], [2.4σ], [0.741], [0.475], [5,050],
    [VLASS V3, epoch 4.1], [2025-10-09 08:16], [1.96572], [0.153], [2.4σ], [0.900], [0.399], [11,300],
    [VLASS V4, epoch 4.1], [2025-12-14 03:40], [2.53839], [0.169], [2.3σ], [0.994], [0.24], [28,300],
    [VAST catalogue, snapshot 7 (SB51199)], [2023-07-05 11:09], [2.58787], [0.234], [none on track], [1.404], [0.02], [7,510],
    [RACS-mid1 catalogue, snapshot 2 (SB21383)], [2021-01-16 08:11], [3.47028], [0.162], [none on track], [no limit], [], [],
    [ASKAP images, 11 snapshots], table.cell(colspan: 7)[not measured: no CASDA account],
    rule,
  ),
  caption: [Radio results at Ceres, one method per row group, never merged. VLASS: $S_"lim" = 5 times "rms" slash 0.85$ (raw values 0.745, 0.63, 0.765 and 0.845 mJy), EIRP over 2,072 MHz, 2 or 3 reference epochs each, chance rate at shifted tracks 0 to 0.01. VAST catalogue: $S_"lim" = k_90 times "rms"$ with $k_90 = 6$, EIRP over 288 MHz, chance rate 0.005. Radio cut-flow: 16 rows, 10 without a measurement, 6 measured, 0 at 5σ (`results/main/candidates/global/cutflow_radio.csv`).],
) <tab:radio-results>

== The claims <sec:results-claims>

// results/claims/c1.json
*C1, is Ahuna a pyramid: inconclusive.* On the DLR DTM the footprint covers 910.0 km² and the summit stands 4,828 m above the base plane. The smooth dome fits with a cross-validated RMS of 539.7 m. The best cone, with 6 faces, does worse, at 590.2 m: the gain is −0.0935, where a pyramid needs +0.20. The edge ratio is 1.043, where a pyramid needs 3. Neither criterion is met, so Ahuna is not pyramid-like. The rule then asks whether the test could have seen a pyramid on ground this rough. The rms about the base plane in the surrounding annulus is 188.2 m, 2.99 times the Haulani noise, and at that roughness none of 50 sharp synthetic pyramids matched to Ahuna's size, elongation and height was flagged. With the matched rate below 90%, the frozen verdict is "inconclusive", not "dome-like". The HAMO DTM gives the same picture (gain −0.127, edge ratio 1.028, roughness 173.8 m, 0 of 50 matched pyramids flagged), so the two DTMs agree. In plain words: Ahuna's shape fits a smooth dome better than any cone of 3 to 6 faces on both terrain models, but the test is blind to sharp pyramids on ground as rough as Ahuna's surroundings, so it cannot rule one out. Recomputed with the correct north-south cell size (amendment A2), the edge ratio becomes 1.034 on the DLR DTM and 1.037 on the HAMO DTM; no flag changes.

// results/claims/domes.json (amendment A2 run, HAMO DTM, seed 2)
*Reference domes: all ten inconclusive, like Ahuna.* The same test on the ten named domes, on the HAMO DTM and rescaled to Ahuna's size, puts Ahuna squarely among them (@tab:domes). No dome meets either pyramid criterion. The cross-validated gain ranges from −0.13 to +0.17 (Ahuna on the DLR DTM: −0.094) and the edge ratio from 0.74 to 1.19 (Ahuna: 1.04). For Lughnasa Tholus and Yamor Mons the edge ratio came out undefined, which cannot flag a pyramid either. As at Ahuna, none of the 50 matched sharp pyramids was flagged at any dome, so the frozen rule cannot return "dome-like" for any of them. The footprints after rescaling are 627 to 1,135 km², the size at which the practice run on a Haulani feature also gave "inconclusive". Ahuna's shape scores like that of a natural Ceres dome, but this test cannot rule out a sharp pyramid at this size and roughness.

#figure(
  table(
    columns: 6,
    align: (left, right, right, right, right, left),
    table.header[Dome][Footprint (km²)][CV gain][Edge ratio][Matched pyramids flagged][Verdict],
    [Lughnasa Tholus], [989], [0.070], [—], [0/50], [inconclusive],
    [Dalien Tholus], [959], [0.129], [0.96], [0/50], [inconclusive],
    [Wangala Tholus], [1,135], [0.112], [1.19], [0/50], [inconclusive],
    [Liberalia Mons], [898], [0.168], [0.98], [0/50], [inconclusive],
    [Cosecha Tholus], [926], [0.009], [0.81], [0/50], [inconclusive],
    [Kwanzaa Tholus], [909], [−0.120], [0.94], [0/50], [inconclusive],
    [Aymuray Tholi], [627], [0.152], [0.74], [0/50], [inconclusive],
    [Hosil Tholus], [1,065], [−0.026], [0.98], [0/50], [inconclusive],
    [Mikeli Tholus], [990], [−0.130], [0.97], [0/50], [inconclusive],
    [Yamor Mons], [762], [−0.017], [—], [0/50], [inconclusive],
    [Ahuna (DLR)], [910], [−0.094], [1.04], [0/50], [inconclusive],
  ),
  caption: [C1 on the ten reference domes (HAMO DTM, rescaled by diameter / 20 km) and on Ahuna. A pyramid needs a gain ≥ 0.20 and an edge ratio ≥ 3. "—": ratio undefined (NaN in the result file).],
) <tab:domes>

// results/claims/c2.json; results/phase9/README.md (233 controls with S >= S_B)
*C2, is Crater B an inverted copy of Ahuna: not unusual.* On the HAMO DTM, Crater B's inverted field correlates with Ahuna's at $S_B$ = 0.9096 under the best warp (rotation 285°, no mirror, scale 1.1). That sounds high, but most craters do as well: 233 of the 401 control craters reach $S >= S_B$, so $p$ = 0.582, and the control $S$ has a median of 0.918, a 95th percentile of 0.962 and a maximum of 0.973. Smoothed noise alone reaches 0.332 at the median and 0.687 at most. On the DLR DTM, $S_B$ = 0.9007. Ahuna's volume above its base is 4.53 times Crater B's cavity and larger than every control cavity (percentile 100); the D2 percentile of the tile nearest Ahuna's summit is 89.01 and that of Crater B's tile 50.39, among the 6,170 practice tiles. Crater B was chosen for looking like Ahuna, which would weaken a low $p$; a high $p$ is unaffected.

// results/claims/c3.json
*C3, is the Occator square a geometric outlier: no.* The global tile nearest the square has a D2 percentile of 86.44 among the 6,170 practice tiles, where the rule needs 99.9. Its two strongest edge directions in the DLR mosaic are 80.5° and 170.5°. Of the 375 frames of the 1° box, 325 were projected and registered (26 do not overlap the grid, 23 correlate under 0.4, 1 needs a shift over 25 px), and 139 are usable at the square. Two show both directions within 3°, under one Sun azimuth, so the strength is 1 where 3 are needed. The chance control used 198 edge-matched spots from 3,234 windows within ±20% of the square's edge density: all 198 were at least as strong, a random spot showed both directions in 14.4% of its frames, and $p_"chance"$ = 1.0. The edges do not persist, and the verdict is "not an outlier". Relief along the two directions is 11.8 m and 9.3 m (5th to 95th percentile after a plane fit). The square was seen before the freeze, so this test is not blind; its numbers are not close to either threshold.

== Candidates <sec:tier-a>

@tab:tiers counts every tiered item. Tier C means explained, with the reason recorded; Tier B means seen once or not testable, and most Tier B items are ordinary single detections that the rules keep listed rather than discard.

#figure(
  table(
    columns: (1.6fr, auto, auto, auto, auto, 1.3fr),
    align: (left, right, right, right, right, left),
    rule,
    table.header([*Stream, area*], [*Items*], [*Tier A*], [*Tier B*], [*Tier C*], [*Expected by chance*]),
    thin,
    [Structures, Ahuna box], [0], [0], [0], [0], [],
    [Structures, Ahuna region], [1], [0], [0], [1], [],
    [Structures, Occator crater box], [1], [0], [1], [0], [],
    [Change, Ahuna box], [2,901], [1], [2,752], [148], [7.27 places passing (1)–(3); 8 seen],
    [Change, Occator target], [54], [0], [54], [0], [0.13],
    [Glints, Ahuna box], [24], [0], [24], [0], [1.37],
    [Glints, Occator target], [2], [0], [2], [0], [0.01],
    [Colour, Ahuna box], [121], [0], [121], [0], [no Tier A rule],
    [Lights, Ceres], [1,968], [0], [1,968], [0], [0.03 Tier A],
    [Heat, Ceres], [1,577], [23], [1,554], [0], [0.84 Tier A (95th percentile 3.0)],
    [Gamma rays, Ceres], [0], [0], [0], [0], [],
    [Radio, Ceres], [0], [0], [0], [0], [],
    rule,
  ),
  caption: [Tiers per stream (`results/main/candidates/<area>/summary.json`). Practice items run through the main pipeline are reported separately and cannot reach Tier A: 248 light items and 32 heat spots.],
) <tab:tiers>

// results/main/candidates/tierA_freeze.md; results/tierA/heat/report.md, items_verdict.csv; results/tierA/change/report.md
*Tier A items.* 24 items meet a frozen Tier A rule (@tab:heat-tier-a and the change place at −3.4564°, 309.1055°). The plan sets the steps for any Tier A item: tag the repository `candidate-<id>`, freezing code, data list and logs; give the raw frames or cubes to a reviewer agent whose task is to explain the item away; pull every other frame, cube or epoch that covers the point; and call it only "an unexplained feature", with natural causes the default. These steps have now been taken (@sec:tier-a-check). The reviewers found ordinary causes for all 24 items, and none is left unexplained. The tiers in @tab:tiers are the frozen labels and stay as they are: the rules were not rerun or changed.

For the change place, the number of places passing steps 1 to 3, 8, is what the Haulani background predicts (7.27); the one Tier A place is the one whose score happened to exceed Haulani's strongest. The two Tier A heat places inside the study areas, at −6.6126°, 323.1799° in the Ahuna region and at 15.5561°, 242.8945° in the Occator crater box, are the ones that keep those areas' frozen heat limits from standing (@tab:heat-limits). The review calls the first explained and the second, on the Occator rim rather than the faculae, probably explained.

#figure(
  table(
    columns: (auto, auto, auto, auto, auto),
    align: (right, right, left, left, left),
    rule,
    table.header([*Lat (°)*], [*Lon (°E)*], [*Zone*], [*First cube's date*], [*VIR cubes (`VIR_IR_1B_1_…_1`)*]),
    thin,
    [-9.5155], [10.9885], [rest of Ceres], [2015-09-04], [494666307 / 512211954],
    [28.2211], [10.4227], [rest of Ceres], [2015-12-18], [503749066 / 511068087],
    [-11.6510], [248.9496], [rest of Ceres], [2015-12-23], [504184854 / 508236346],
    [-20.3907], [245.0671], [rest of Ceres], [2015-12-23], [504185206 / 508236698],
    [-53.0373], [170.1745], [rest of Ceres], [2016-01-13], [505956266 / 512981908],
    [-21.6371], [248.7435], [rest of Ceres], [2016-02-07], [508138328 / 587503042],
    [-6.6126], [323.1799], [Ahuna region], [2016-02-09], [508295135 / 513489918],
    [51.5517], [101.9320], [rest of Ceres], [2016-02-21], [509295431 / 512661493],
    [15.5561], [242.8945], [Occator crater box], [2016-03-06], [510556795 / 512190490],
    [27.2724], [347.7900], [rest of Ceres], [2016-04-08], [513389802 / 517049731],
    [-45.2725], [255.0828], [rest of Ceres], [2018-06-11], [582016289 / 582114358],
    [-46.1578], [254.0361], [rest of Ceres], [2018-06-12], [582114358 / 582212664],
    [-44.9237], [253.0002], [rest of Ceres], [2018-06-15], [582310479 / 582996919],
    [33.0116], [238.5260], [rest of Ceres], [2018-07-30], [586231009 / 586524949],
    [31.6636], [239.9454], [rest of Ceres], [2018-07-31], [586328810 / 586524949],
    [-1.5745], [210.8425], [rest of Ceres], [2018-08-27], [588682040 / 588780159],
    [-13.9343], [215.2443], [rest of Ceres], [2018-08-30], [588877479 / 589074708],
    [-7.6731], [204.8698], [rest of Ceres], [2018-09-02], [589172734 / 589270800],
    [-3.9203], [202.4798], [rest of Ceres], [2018-09-02], [589173531 / 589270800],
    [-0.5879], [199.8971], [rest of Ceres], [2018-09-02], [589173531 / 589271597],
    [0.1730], [198.5645], [rest of Ceres], [2018-09-02], [589173531 / 589271597],
    [-3.6270], [199.6157], [rest of Ceres], [2018-09-03], [589271597 / 589369707],
    [-1.3624], [197.4470], [rest of Ceres], [2018-09-03], [589271597 / 589369707],
    rule,
  ),
  caption: [The 23 Tier A heat places, each flagged on 2 dates (`results/main/candidates/global/tiers_heat.csv`; dossiers in the release `candidate-tierA-2026-12-27`). None lies in the Ahuna box. The review explains 11 and probably explains 12 (`results/tierA/heat/items_verdict.csv`, @sec:tier-a-check).],
) <tab:heat-tier-a>

=== Checking the Tier A items <sec:tier-a-check>

// results/main/candidates/tierA_freeze.md
*Freeze.* Before anyone looked harder at the 24 items, each got a tag `candidate-<id>` on commit `aa8a9bf`. The server logs and the 24 dossiers went into the release `candidate-tierA-2026-12-27` (`results/main/candidates/tierA_freeze.md`).

*Two reviews.* Two reviewer agents, both `css/claude-opus-5-5` in separate sessions, were given the raw cubes and frames, told to explain the items away, and asked to list every other cube or frame covering each point. One took the 23 heat places (`results/tierA/heat/report.md`), the other the change place (`results/tierA/change/report.md`). Each used the frozen code read-only and wrote its own scripts, tables and figures beside its report. Their verdicts are a reading after the fact by an AI reviewer, not a frozen rule, and no person has checked them.

// results/tierA/heat/items_verdict.csv (verdict counts); refl_model.csv (inc_local 55.6-70.0, dT_frozen 17.19-25.93, dT_refl -0.52 to 10.2, flag_refl none); items_cubes.csv (local_time_h 7.16-10.25)
*Heat: 11 explained, 12 probably explained, 0 not explained.* All 23 have one cause. The spots are well-lit ground that the HAMO terrain model says faces away from the Sun: every one of the 48 spot pixels has a local incidence of 55.6° to 70.0° on the model, and all were seen in the morning, at 7.2 to 10.3 h local time. Yet in reflected light at 1.2 to 2.4 µm 46 of the 48 are brighter than 95% of the pixels at the same model incidence in their cube. A pixel that is brighter and also warmer is getting more sunlight than the model says; brighter ground alone would be cooler. When each pixel's illumination is taken from its own reflected light instead of the model, every spot pixel falls below the 17.08 K threshold, to between −0.5 and 10.2 K (@fig:tierA-heat). The reviewer chose this model after seeing the data, so it is a diagnostic, not a new rule.

// results/tierA/heat/revisit_summary.json (160 pairs / 34; 1,746 / 2; 1,464 / 0, median dT 1.95 K)
The flag repeats only when the geometry repeats. Over all 1,602 main spots, a cube of another date sees the spot 1,906 times. The flag comes back in 34 of 160 cases (21%) where the local incidence is within 5° and the local time within 1 h, in 2 of 1,746 (0.1%) otherwise, and never in 1,464 cases where the other cube sees the spot at an incidence below 50°; the median $Delta T$ there is 1.95 K. A steady heat source would add radiance whatever the Sun does. The two cubes of each Tier A pair come from repeated orbits, with local times within 0.78 h of each other in 22 of the 23 pairs (`results/tierA/heat/pair_geometry.csv`).

// results/tierA/heat/chance_pairs.json (groups 23 vs 0.845; cube_pairs 21 vs 0.785, p95 2)
This also says what the chance test measured. Rerun with the same seed it gives 0.845 expected repeats, and counting distinct cube pairs, 21 observed against 0.785 expected. So the repeats are real places on the ground and not coincidences. But the test shifts unrelated flags at random; it cannot tell ordinary terrain that is flagged whenever the same geometry recurs from anything unusual.

// results/tierA/heat/saturation.json (228,965; sample 249: 83,096, sample 108: 8,550; 0 Tier A spot pixels with sat in 3x3)
The 228,965 "saturated" pixels are not saturation. In these calibrated cubes the label gives all four saturation codes the value −32767, which marks bad detector elements too. Most come from fixed elements, sample 249 at 4.927 µm (83,096) and sample 108 at 4.965 µm (8,550), and no Tier A spot pixel has one in its 3 × 3 neighbourhood. The reviewer also ruled out a detector position, since each spot falls on different samples in its two cubes, and a registration shift.

"Probably" means that no processed cube sees the spot at an incidence below 50°, so the one test that clears an item outright, a lower-Sun-angle view with no flag, cannot be made. The physical evidence is the same for all 23. A cube at incidence below 50° over each of those 12 places, or a re-projection on a finer terrain model, would confirm them.

#figure(
  image("figures/tierA_heat_refl.png", width: 50%),
  caption: [The 48 spot pixels of the 23 Tier A heat places: $Delta T$ under the frozen model, with illumination from the terrain model's incidence, against $Delta T$ with illumination taken from each pixel's reflected light. Dashed lines: the 17.08 K threshold. All pixels fall below it on the vertical axis (`results/tierA/heat/fig/frozen_vs_refl.png`, `refl_model.csv`).],
) <fig:tierA-heat>

// results/tierA/change/report.md; frames_geometry.csv; crater_population.csv; series_f1.csv; covering_all.csv; passing_items.csv
*Change: probably explained.* The place is a darkening of about 18% at the south-west end of a small shadowed crater, about 0.2 km across. The four "after" frames, from 7 and 30 July 2016, were all viewed from the north-east (spacecraft azimuth 51° to 65°), and every frame from another direction, before or after, shows the "before" state. Camera, exposure, compression, resolution and Sun direction match on both sides within about 3°; only the viewing direction differs. In those four frames the same dark patch appears at the south-west end of the other small shadowed craters too: averaged over 223 of them it is there in the north-east views and absent in the south-east views under the same Sun (@fig:tierA-change). Frames taken 2 minutes apart in January and February 2016, too close in time for anything to change, already differ the same way by viewing direction, and so do the 2015 HAMO frames. The two October 2016 XMO2 frames, viewed from the south-east and north-west, show the "before" state again. The step test passed only because both "after" dates happened to be viewed from the north-east, and 7 of the 8 Ahuna box places passing steps 1 to 3 pair the same June frames with frames of 29 and 30 July.

Confirming it would need a clear frame of 30 to 40 m per pixel, taken after 30 July 2016 from the south or east under a similar Sun. None exists; the only later north-east view misses the place by 12 lines. The optical cause, parallax inside a crater the terrain model does not resolve or walls reflecting differently towards the viewer, is not pinned down.

#figure(
  image("figures/tierA_change_view.png", width: 100%),
  caption: [The Tier A change place. Top: the place's crater in the early frame, its log ratio in the north-east-viewed "after" frames and in four south-east-viewed frames under the same Sun, and the most negative value near each of the other small craters' shadows. Bottom: the mean over 223 other small shadowed craters for the same frames, and the place's series coloured by viewing direction (`results/tierA/change/decisive_viewing_direction.png`).],
) <fig:tierA-change>

== Independent check <sec:phase9>

A separate agent re-implemented C2, the radio limits and D2 from `preregistration.md` alone, without importing `src/claims.py`, `src/radio.py` or `src/detect.py` (`independent/`), and compared its results with the committed ones after the freeze (@tab:phase9). The C2 and radio checks pass. The planned D2 check on the Ahuna box could not be made, because with the detectors dropped no main run scored the box with D2, so there is nothing committed to compare; the independent code scored the box anyway and found that its latitude bands have a median and MAD of 0, so a z-score is undefined there (note A9 in `independent/README.md`).

#figure(
  table(
    columns: (1.2fr, 1fr, 1.6fr, auto),
    align: (left, left, left, left),
    rule,
    table.header([*Check*], [*Required*], [*Result*], [*Outcome*]),
    thin,
    [C2, all 401 controls], [p within ±0.02, same verdict], [p 0.5821 on both sides; the same 233 controls at or above $S_B$; $S_B$ 0.9090 against 0.9096, from how the summit pixel is chosen], [pass],
    [C2, 50 random controls (seed 0)], [], [p 0.5294 on both sides], [pass],
    [VLASS $S_"lim"$ and EIRP, 4 snapshots], [within 10%], [largest difference −1.04% (V2 EIRP with the re-measured rms); rms within 0.35%], [pass],
    [VAST catalogue limit, snapshot 7], [within 10%], [EIRP 7,506 W against 7,510 W (−0.05%)], [pass],
    [ASKAP image limits], [within 10%], [no rms exists at Ceres (no CASDA account)], [not checkable],
    [D2 top 50 on the Ahuna box], [≥ 80% overlap], [no committed box D2; instead the D2 of the C2 and C3 tiles: identical scores, percentiles within 0.3 points; before the freeze, 46 of the top 50 practice tiles agreed], [not checkable as planned],
    rule,
  ),
  caption: [Phase 9 agreement (`results/phase9/README.md`, `results/phase9/c2_main.json`, `independent/README.md`, `independent/results/radio_limits_main.json`).],
) <tab:phase9>

// ============================================================================
= Limits of the method <sec:limits>

*Structure limits exist only where every tile was read.* The detectors find a few percent of planted structures up to 16 px (560 m), so there is no global structure limit. The usable limits are for the Ahuna box, at 32 m per pixel with a second frame beside each tile: blocks from 6 px (192 m), disks from 8 px (256 m), both grid sizes, roads of every tested length and L-shapes with 12 px (384 m) arms, though some of these limits are weak (up to 13.49). The region, read on the 35 m mosaic with one panel, is limited only for large blocks, 5 × 5 grids and 420 m disks, and Occator's 4 fakes per size cap its best limit at 6.34.

*The reviewers are AI models, and they miss some shapes.* "Both reviewers agree" means two different AI models agreed, not two people. Requiring agreement lowers false alarms and also recall, sharply so in the region, where reviewer B found far fewer fakes than reviewer A. Two models reduce shared errors but cannot remove them. Each size is limited by its own 10 fakes (4 in Occator), so even a perfect score gives a lower recall bound of only 0.7411 (0.4729 in Occator).

*The fakes are simple.* Blocks, disks, roads, grids and L-shapes at ±30% contrast are a narrow guess at what technology would look like. An object with the colour and texture of the ground, a buried or shielded one, or one smaller than a few pixels is outside every limit given here.

*Sharp frames of Ahuna share one Sun.* The 273 clear frames of 40 m per pixel or finer over the box have the Sun within 69° to 83° of azimuth, so a structure under about 300 to 600 m cannot reach Tier A there however it looks. The Occator candidate meets the same wall: its four covering frames have the Sun at 101° to 106°.

*Lights cover little ground, and only at those moments.* The Tier A lamp rule needs repeated sharp night frames, which exist over 5.1% of Ceres, 3.5% of the Ahuna box, 17.0% of the region and none of Occator. The box has no lamp limit at all. Powers assume the 371 nm clear-filter width and a point source, and each can be off by about a factor of 2.

*Heat is a daytime search, and its Tier A rule assumes the Sun is modelled well.* VIR took almost no night-side data, so heat is searched against solar heating, with reflected sunlight a tenth of the 5 µm signal at the median. The 23 Tier A heat places mean that outside the Ahuna box no heat limit stands under the frozen rule, even though the review explains them. Hot areas may be optimistic by 2 to 4 times, because all of a fake's light lands in one VIR pixel.

*Neither repeat test models the viewing geometry.* The heat Tier A rule and its chance test treat two flags at one place as independent, but cubes from repeated orbits share the Sun angle and local time, so a terrain-model error is flagged twice. The change test checks the Sun direction and the size of the emission angle, but not the direction the spacecraft looked from. Both let ordinary ground through here (@sec:tier-a-check). A future version should require the second detection under a different geometry, or model it in the chance test, and add viewing azimuth to the change relief test.

*The gamma-ray scan gives no limit.* On the main data its threshold, TS 384.95, sits far above what any fake up to 8σ reached. Only the fixed test at Ahuna gives a recall, in counts/s at 385 km, because no effective area of GRaND is known.

*Radio limits cover 5 snapshots of 12 to 37 minutes.* They cover only emission inside the survey bands that interference flagging did not remove, beamed towards Earth at those moments. The 11 ASKAP images were never measured. The VLASS limits lean on an assumed flux scale and lie below the level where Quick Look fluxes are called reliable.

*C1 cannot see pyramids on rough ground.* At Ahuna's measured roughness the matched test flagged none of 50 sharp pyramids, so the test cannot rule a pyramid in or out there, and a smoothed or buried faceted shape was outside its reach even on smooth ground.

*Angles and footprints are approximate.* Local angles from the DTM differ from ISIS by several degrees in a few pixels, and frame footprints are index bounding boxes.

*One target was seen before the freeze.* The Occator square was looked at while it was being located. Its test was written before that, and its result is far from both thresholds, but the reader should know it.

// ============================================================================
= Conclusions <sec:conclusions>

*Q1, near Ahuna Mons.* In the 3,262 tiles within 300 km of Ahuna, read on the 35 m mosaic, no structure survived: the one tile both reviewers flagged is a crater by the adjudicator's label. The measured limits are weak: for example fewer than 7.63 blocks of 420 m or longer, and fewer than 4.05 5 × 5 grids, at ±30% contrast.

*Q2, at full resolution.* In the 784 tiles of the Ahuna box, nothing was called artificial-looking by both reviewers. At 95% confidence there are fewer than 4.05 blocks of 512 m or more, fewer than 6.08 of 256 m or more, fewer than 4.05 grids and fewer than 4.95 roads of 60 px (1.9 km) or more, if they look like the fakes; smaller disks and blocks are not limited. In the 400 tiles of the Occator crater box one tile, CT8ZTK, is Tier B and awaits a person's check; it cannot reach Tier A with the frames available.

*Q3, change and glints at Ahuna.* Eight change places pass the tests where Haulani predicts 7.27, and one of them scores above the practice bar, which makes it Tier A. The review found it is probably a viewing-direction effect at a small shadowed crater. No glint repeated. Recall of planted changes is at most 40.8%, so this stream gives candidates, not a limit.

*Q4, the claims.* C1: inconclusive. Ahuna fits a smooth dome better than any 3- to 6-faced cone, but the frozen test could not have seen a sharp pyramid on ground as rough as Ahuna's surroundings. C2: Crater B is not unusual; 233 of 401 craters resemble Ahuna at least as well ($p$ = 0.582). C3: the Occator square is not a geometric outlier (D2 percentile 86.44, edges in 2 frames under one Sun, $p_"chance"$ = 1.0).

*Q5, light, heat and gamma rays.* No light repeated at Tier A. In the 17.0% of the Ahuna region that night frames cover twice, fewer than 4.93 steady lamps of 30 W or more in band; the Ahuna box and Occator have no lamp limit. In the half of the Ahuna box seen on two dates, fewer than 3.55 hot spots of 1,360 m² at 400 K and fewer than 4.40 of 13.6 m² at 1,000 K. Elsewhere 23 heat places reached Tier A, where 0.84 were expected by chance. The review explains them as sunlit slopes that the terrain model tilts away from the Sun, seen twice under the same geometry, but under the frozen rule they still stop a heat limit outside the box. The global gamma-ray scan gives no limit; at Ahuna's centre a steady source of 0.236 counts/s at 385 km would have been seen in 188 of 200 trials, and none was.

*Q6, radio.* Ceres was not detected in any of the 6 measured radio rows. In 4 VLASS snapshots between 2020 and 2025 the limits on an isotropic transmitter filling the 2.07 GHz band are 5,050 to 28,300 W, and in one VAST snapshot of 2023 7,510 W over 288 MHz. The other 10 ASKAP snapshots give nothing.

No artificial object was found in any searched area, but that sentence means only what the limits above say, for the areas, frames and moments they cover. 24 items met a Tier A rule, and the plan's checks found ordinary causes for all of them, 12 heat places and the change place only probably.

// ============================================================================
= Data and code availability

- *Code, plan and pre-registration:* `github.com/abilliontokens/ceres-search`. The pre-registration is `preregistration.md`, frozen by the tag `prereg-freeze-v1` on commit `bd6b1fd`, with the dated amendments A1 to A4 in its §15. The lab notebook (`docs/lab_notebook.md`) records each decision, correction and failed gate; `docs/facts.md` holds the instrument facts with their sources, and `docs/prior_work.md` the literature check. Figures are made by `src/figures.py`, which also writes the counts it uses to `results/paper_numbers.json`. The code may be reused under the Apache License 2.0 (`LICENSE`).
- *Results:* the `results/` tables quoted here are in the repository, under CC BY 4.0, together with the review merge notes and the per-sheet reviewer models (`results/review/`) and the independent check (`independent/`, `results/phase9/`).
- *Archive on Zenodo* (doi:10.5281/zenodo.25676753, CC BY 4.0): this paper; every review sheet of the Ahuna box, the Ahuna region, the Occator crater box, practice and the dry run, with the blind keys that map sheet IDs to tiles and fakes and the reviewers' batch replies and adjudications; and the main-run candidate dossiers (frames, cutouts, spectra, checks and `verdict.txt` for every candidate, including the 24 Tier A items). Other intermediate products (`data/`) stay on the analysis server and can be regenerated with the commands in `preregistration.md` §14.
- *Dawn data:* NASA PDS Small Bodies Node @pds_dawn: the Framing Camera, VIR and GRaND volumes named in `src/fetch.py`, including the DLR regional DTMs and mosaics @roatsch2016 @roatsch2017; the crater database of Zeilnhofer and Barlow from USGS Astrogeology @zeilnhofer2021; feature names from the Gazetteer of Planetary Nomenclature @gazetteer.
- *Radio:* RACS and VAST component tables from CSIRO's ASKAP Science Data Archive @casda; the RACS-mid1 per-observation component table from the CSIRO Data Access Portal, collection 60982 @racsmid_td; VLASS Quick Look images from the Canadian Astronomy Data Centre @cadc; positions from JPL Horizons @horizons. The snapshot lists are `results/radio_snapshots.csv` and `results/radio_vlass_snapshots.csv`.
- *Reproduction:* every step runs through `src/jobs.sh` on one Linux server; the command for each stream is in `preregistration.md` §14 and its module's docstring.

= Use of AI <sec:ai>

AI coding agents wrote the analysis code and drafted the text of this paper; this final write-up was drafted by `css/claude-opus-5-5`. The author set the questions, directed the work and is responsible for the paper.

AI models also did the work that a study like this would usually give to people. The blind review used two reviewer slots on two different models: slot A `css/claude-opus-5-5`, slot B `muse-code/muse-ember-1.1`. "Both reviewers agree" in this paper therefore means that two AI models agreed, not two people. A batch with an invented or repeated ID was void and redone on `anthropic/claude-sonnet-5-6`. In practice the Opus slot-A launches failed often, through silent fallback to another model, rule breaches or sessions that never ended, and by the operator's order every failed slot-A batch was redone on Sonnet 5.6, whatever the failure (amendment A3). Slot A finished as Opus and Sonnet on 93 and 25 sheets of the Ahuna box, 120 and 94 of the region, and 15 and 43 of Occator. Slot B ran on Muse Ember for every sheet of the box and of Occator; in the region it ran on Muse Ember for 194 sheets, on Sonnet 5.6 for 15 and on css Opus for 5, where Muse failed repeatedly and the operator forced a model different from slot A's on those sheets. No sheet had the same model in both slots, and the model behind every accepted batch was read from its session file before merging (`results/review/<area>_models.csv`, `<area>_merge_note.md`). From late on 26 December the rest of the region set and all of Occator ran on the analysis server, with the harness's advisor, memory and autolearn switched off after the first server runs had let other models' comments into reviewer sessions; every batch from those runs was redone.

The adjudicator of the two structure candidates was `anthropic/claude-sonnet-5-6`, run as an agent separate from any replacement reviewer and shown only the rubric and the one tile. The independent re-implementation of Phase 9 was also written and run by AI agents, the post-freeze part by an Opus agent. The 24 Tier A items were checked by two `css/claude-opus-5-5` agents in separate sessions (@sec:tier-a-check). No person has yet reviewed a candidate: the Tier B Occator tile and the reviews of the 24 Tier A items all await that.

#heading(numbering: none)[Acknowledgements]

This work uses data from NASA's Dawn mission archived by the Small Bodies Node of the Planetary Data System, including the calibrated products of the Framing Camera, VIR and GRaND teams and the DLR regional maps. It uses the crater database of M. F. Zeilnhofer and N. G. Barlow, the Gazetteer of Planetary Nomenclature of the IAU and USGS Astrogeology, data of the Australian SKA Pathfinder obtained through CSIRO's ASKAP Science Data Archive, and JPL Horizons. We thank the people who keep these archives public.

#bibliography("refs.bib", style: "chicago-author-date", title: [References])

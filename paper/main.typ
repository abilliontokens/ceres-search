// ============================================================================
//  Ceres search: a pre-registered search of Dawn data for technology on Ceres
//  Typst source.  Build (server):  ~/.local/bin/typst compile paper/main.typ paper/main.pdf
//  Figures:  .venv/bin/python src/figures.py   (practice results and metadata only)
// ============================================================================
//
//  STATE OF THIS DRAFT (2026-12-26): written at the end of Phase 3 (practice), before the
//  freeze. Everything that needs the main sample or a later decision is an open slot,
//  written #todo[...]. Do not fill a slot from memory: each one names what must be read.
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
//    C2 393 of 401, 1 removed; stand-in -0.22 / 0.38 / 0.79 ..... P/claims_c2_controls.json (2828119); prereg 11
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
// An open slot. Everything inside is an instruction to whoever fills it, never a value.
#let todo(body) = box(
  fill: rgb("#fff2a8"), outset: (y: 2pt), inset: (x: 2pt), radius: 2pt,
  text(size: 0.85em, fill: rgb("#7a4b00"))[*open:* #body],
)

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
      Ceres search: Dawn data around Ahuna Mons #h(1fr) draft before the freeze, not peer reviewed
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
  #text(size: 9pt)[#link("https://github.com/abilliontokens/ceres-search")]
  #v(0.3em)
  #text(size: 9pt, fill: luma(90))[#datetime(year: 2026, month: 12, day: 26).display("[day padding:none] [month repr:long] [year]"). Pre-registered study. Draft written after practice and before the freeze; main results are open slots.]
]

#v(1.2em)
#block(width: 100%)[
  #set par(justify: true)
  #align(center)[*Abstract*]
  NASA once captioned an image of Ahuna Mons, a 4 km high mountain on the dwarf planet Ceres, as "pyramid-shaped", and two papers have compared Ceres features with artificial shapes. Nobody has measured how large or bright an artificial object on Ceres would need to be for the Dawn data to show it. We describe a pre-registered search that measures this with planted fakes: blocks, disks, roads, grids and L-shapes in the camera mosaics, lamps in night-side frames, hot spots in infrared spectra, gamma-ray point sources in the GRaND counts, and transmitters in 11 radio survey snapshots that contain Ceres. It also tests three claims: that Ahuna Mons is a pyramid, that the 19 km crater beside it is an inverted copy of it, and that a "square" in Occator crater is a geometric outlier.

  Practice on data away from the targets changed the study before the main data were opened. The automated detectors find 3.8% of 420 m blocks at 30% contrast, where the plan required 50%, so the global automated structure search stops, as the plan says it must; instead every tile within 300 km of Ahuna, every tile of the Ahuna box and of the Occator crater box is read by eye. AI reviewers labelled 64% to 84% of planted fakes as artificial-looking in two rounds, against a required 80%, so a tile becomes a candidate only when two reviewers, on two different models, agree. On practice data a single 300 W lamp is recovered in every placement in night frames finer than 50 m per pixel (a 30 W lamp in 88%), a 400 K hot spot of 1,370 m² would reach Tier A in 94% of placements on Haulani, and in a self-test of the Phase 6 procedure a gamma-ray point source of 4.13 counts/s at 385 km reaches Tier A in 77% of fakes; these are practice descriptions, and every limit comes from fakes in the main data. A lamp limit covers only the 5.1% of Ceres that the night frames see twice at the required resolution.

  #todo[main results: Ahuna box review outcome and size limit per fake type; light, heat, gamma and radio limits; C1, C2 and C3 verdicts; number of Tier A and Tier B candidates. From results/main/ after the freeze.]
]

#v(0.4em)

// ============================================================================
= Introduction <sec:intro>

On 6 June 2015, early in its survey of Ceres, the Dawn spacecraft photographed what NASA's caption called "an intriguing pyramid-shaped mountain protruding from a relatively smooth area" @pia19574. The mountain is Ahuna Mons. Later images and topography showed a dome about 21 by 13 km across and about 4 km high, with flanks at the angle of repose, which Ruesch et al. interpret as a young cryovolcano @ruesch2016. Its flanks are rich in carbonates @zambon2017, older domes of this kind seem to have relaxed and faded @sori2017, and its survival points to a slurry-bearing mantle below @ruesch2019. The natural explanation is well developed.

Two papers by De la Torre asked the other question. In the first, 163 volunteers without astronomy training and a neural network trained on square and triangle shapes both found a "square inside a triangle" in the Vinalia Faculae of Occator crater; the author concludes that it is most probably a play of light and shadow, and the paper is mainly about perception @delatorre2020. The second compared Ahuna Mons with a 19 km crater 18 km to its north-west, here called Crater B, using SIFT, SURF, ORB and Canny feature matching. It reports 87 SURF, 56 SIFT, 52 ORB and 17 Canny matches between the two, against at most 3 for one control crater @delatorre2022. With one control there is no way to say how unusual that is.

What is missing is a measured limit. Lazio's review of solar-system technosignatures lists Ceres at about 0.5 km in its table of searched resolution, which is a typical image resolution, not a tested detection limit @lazio2026. Henrique, Sheikh and Fields write that "no quantifications of this sort have yet been made" for surface artifacts anywhere in the solar system @henrique2026. The closest method is a variational autoencoder run on lunar images, which recovered Apollo and Surveyor hardware but was not turned into a size limit and was not applied to Ceres @lesnikowski2024. The seti-tools ledger of technosignature searches had no Ceres row when we checked on 26 December 2026 @norton_ledger. In radio, technosignature searches of the large continuum surveys have targeted stars @tremblay2025 @croft2026, and we found no search at the position of an asteroid.

No spacecraft has landed on Ceres, so there is no known artificial object to calibrate against. Every limit in this study therefore comes from fakes planted into the real data and recovered by the same pipeline that searches it. The rules, thresholds and review budgets were written in a plan before any data were downloaded, practised on areas away from the targets, and are frozen in `preregistration.md` before the main data are opened. @tab:questions lists the questions.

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

This draft was written at the end of the practice phase. It reports two failed gates, one of them failed again after a revision, and what the plan does in each case. Results that need the main data are marked as open slots.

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

Until the freeze nobody looks at candidate-level output or images from the Ahuna box, from within 300 km of the summit, or from the Occator crater box. Every main-sample command refuses to run without an `--open-main` flag, and pixels inside those areas are masked out of the practice lights and heat streams. Practice items that a main run also processes are labelled as practice and left out of the main counts, limits and thresholds; they cannot reach Tier A. Practice uses the Haulani and Ikapati boxes, practice tiles, frames and night frames chosen by a hash of a fixed salt and the item name, and synthetic data.

What was seen before the freeze (§2): the Ahuna DLR DTM, read to find the summit; one LAMO frame containing the summit (FC21B0052858), projected and co-registered for the setup gate; the registration shifts and correlations of the projected Ahuna and Occator frames (numbers, not images), read to set the registration rule; the gamma fit quality on the LAMO and XMO1 phases, read as χ²/dof only; the global tile table of positions and missing fractions; radio snapshot metadata, with every measurement at a control body and Ceres' position never measured; and the practice false-alarm counts. One target was looked at: the Occator square, while it was being located and a blurred published image of it repaired (@sec:practice-claims). No change, glint, colour, detector, review or claim output exists for any main area.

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

The rubric (`docs/review_rubric.md`, version 2.1) has 12 natural and image classes and one class, artificial-looking, for a describable shape at least 3 px across of one of four kinds: straight sides meeting at corners, a regular pattern, an even-shaded disk or patch with a clean edge that ignores the light, or a straight line of constant width across different ground. Two reviewers label every tile independently, one sheet at a time, in batches of at most 5 sheets each. All reviewers are AI agents that see only the sheets and the rubric: reviewer A is the model `css/claude-opus-5-5`, reviewer B is `muse-code/muse-ember-1.1`, and the adjudicator of disagreements is `anthropic/claude-sonnet-5-6`, run as a different agent. Two different models reduce mistakes they would both make; they cannot rule them out. Before a batch is merged, the model that actually ran it is read from that agent's session file. A batch whose IDs do not match the sheets is void and is redone by the adjudicator's model. A tile is a candidate only when *both* reviewers label it artificial-looking (§6.5), because the reviewer gate failed twice (@sec:reviewer-gate); tiles flagged by one reviewer only are listed in the cut-flow and are never candidates.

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

What a lamp limit can cover is set by geometry, not by brightness. In practice no point at all is covered by 2 frames of 150 m per pixel or finer: the practice Tier A coverage is 0. Steady lamps planted at 400 points seen by 98 frames and judged by a relaxed matcher ("matched in any 2 frames") give clustered recall 0.041 at 300 W, 0.500 at 1 kW (with the lower bound, fewer than 7.3 lamps), 0.776 at 3 kW (fewer than 4.3) and 0.929 at 10 kW (fewer than 3.4), and nothing below 300 W. These numbers are labelled relaxed wherever they are used; the frozen-rule recall can only be measured on main frames, and is measured in Phase 6 by planting lamps at covered points. The main-set geometry, from frame footprints and resolutions only, covers 5.1% of Ceres at the required resolution and multiplicity, 3.5% of the Ahuna box, 17.0% of the Ahuna region and 0% of the Occator crater box (of 20,000 random points on Ceres and 4,000 in each area). A lamp limit therefore applies to that covered share only.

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

Tier A practice plants a steady spot in every cube that sees a ground point and asks for flags on at least 2 dates. Over Haulani (159 trial clusters; 1,250 of 4,000 uniform points covered, 31.3%; median pixel area 136,890 m²): at 300 K, filling a tenth of a pixel (13,700 m²) is recovered 0.730 of the time; at 400 K, 1,370 m² gives 0.943 and 4,100 m² all; at 600 K, 137 m² gives 0.950 and 411 m² all; at 1,000 K, 13.7 m² gives 0.686 and 41 m² all. Over Ikapati (147 clusters; 35.7% covered; 174,471 m²) the same fractions of a pixel give 0.878, 0.959, 0.966 and 0.844. Shifting every flagged pixel of a cube by its own random offset of 0.57 to 5.68 km and matching again (200 trials) expects 0.0 chance Tier A spots. The practice spots were planted at exact ground points, whereas the main rule groups flagged pixels within 2 VIR pixels of the coarser cube, so the Tier A recall under the main rule is measured in Phase 6.

#figure(
  image("figures/power_recall.pdf", width: 100%),
  caption: [(a) Single-detection recovery of fake lamps against in-band power in the 120 searched practice night frames, overall and by pixel size (number of frames in brackets). (b) Recovery of fake hot spots against hot area in the practice VIR cubes, for four temperatures and three mission phases.],
) <fig:power>

== Gamma rays

The HAMO-phase file has 11,134 spectra, of which 11,126 are used (8 dropped for missing or short live time). With 68 parameters the background model reaches χ²/dof = 1.31, inside the gate of 1.5; the plan's model without the added terms gave 2.24 here, and 4.3 and 45 on LAMO and XMO1, where the final model gives 1.38 and 1.35 (fit quality read before the freeze, no source output). Over 200 shuffles the largest TS has a median of 20.7, and its 99th percentile, 43.2, is the global threshold. The typical uncertainty of a point-source amplitude is 0.59 counts/s at 385 km. The stream's own practice fakes describe the pipeline and are not a limit: of 200 at each amplitude, none is recovered at 0.59 or 1.18 counts/s, 0.5% (1 of 200) at 1.77, 4.5% (9) at 2.36, 13.5% (27) at 2.95, 76% (152) at 4.13 and 99.5% (199) at 5.90 (@fig:gamma), and the Tier A fraction, above the threshold and at least 2σ in both HAMO halves, equals the recovered fraction at every amplitude. The Phase 6 procedure that will give the main limits was self-tested on the two HAMO halves with the same threshold (`results/practice/phase6_selftest_gamma.json`): in the global scan, Tier A is reached by 0.765 of fakes at 7σ (4.13 counts/s) and 0.92 at 8σ (4.72 counts/s), with σ the grid-median amplitude uncertainty; in the fixed test at a Haulani stand-in point, 0.935 of fakes at 5σ of that point's uncertainty (2.50 counts/s) reach TS 9. These too are practice numbers; the gamma limits are taken only from the same fakes on the LAMO and XMO1 data. The fixed test on the real counts at the Haulani stand-in gives TS 0.10, against the targeted-excess level of 9. We found no effective area of the detector against energy in the instrument paper @prettyman2011 or the archive documents, so gamma-ray limits stay in counts/s at 385 km and cannot be turned into an amount of radioactive material.

#figure(
  image("figures/gamma_recall.pdf", width: 55%),
  caption: [Practice description, not a limit: recovery of the gamma stream's own fake point sources above the global threshold, HAMO practice data, 200 fakes per amplitude. The main gamma limits come from the Phase 6 fakes of `src/phase6.py gamma` on the LAMO and XMO1 data.],
) <fig:gamma>

== Radio <sec:radio-practice>

The snapshot search found the 11 Ceres snapshots of @tab:radio, and the same query found 18 Saturn, 12 Mars, 17 Vesta, 14 Pallas and 10 Hygiea snapshots. The image route, which the plan's radio gate tests, needs a CASDA account and has not been run, so all 11 image limits are still empty and the 20 placebo snapshots (10 Vesta, 5 Pallas, 5 Hygiea) are listed but unmeasured.

A weaker catalogue route uses only the component tables of single observations, which can be read without an account. Only snapshot 7 (VAST, SB51199) has one. Its controls behave: all 5 Saturn snapshots with such a table are detected at 53 to 93σ, within 1″ of the predicted position. The two Mars snapshots with a table were expected at only 5.6σ and 0.8σ, and neither is detected. In SB51199, of 624 known sources seen in 10 other epochs, at least 90% are catalogued from 6 times the local rms upward (5 to 6 times the rms is 77% complete), so the catalogue limit is 6 × rms rather than the 5 × rms of the image route. A separate table, the RACS-mid1 per-observation catalogue for snapshot 2, finds Saturn and 2 Mars snapshots at 25 to 89σ and places nothing on the tracks of 4 Pallas and Hygiea placebos.

The VLASS route passed its planet gate 4 of 4. All 15 planet snapshots (4 Saturn, 4 Mars, 4 Uranus, 3 Neptune) were found at 20 to 77σ, at 0.6 to 1.8 times a 200 K disk estimate. The 4 placebos (3 Vesta, 1 Hygiea) are all below 5σ, the highest at 3.4σ; 52 reference-epoch measurements peak at 3.2σ, so the condition "under 3σ in every reference epoch" failed by chance once in 52. The chance rate at shifted tracks is at most 3% per snapshot (median 0), so with 4 snapshots at most 0.12 chance peaks of 5σ or more are expected at Ceres before the reference-epoch condition. The control rms has a median of 0.152 mJy per beam (0.121 to 0.225), which projects, but does not measure, $S_"lim" approx 5 times 0.152 slash 0.85 = 0.9$ mJy at Ceres. Ceres' position has not been measured in any radio method.

== The claims <sec:practice-claims>

*C1.* The pyramid test was tuned on synthetic data and then validated once, unchanged. The first run scored 32 of 50 pyramids and 0 of 50 domes, with noise from 44 km Haulani windows that held real relief (130 to 210 m, not flat ground). After seeing that, we took the noise from the flattest 5% of 11 km Haulani windows (about 75 m), moved the edge measure onto the fitted face edges of the 0.25 km grid against the flank band, and kept the fewest cone faces within 1% of the best cross-validated RMS (a spare sixth face had added a false edge). That scored 47 of 50 pyramids and 0 of 50 domes: a tuning result. The code was then frozen and run once with a never-used seed (914000000) and noise windows sharing no pixel with the tuning ones, and rougher (87 to 93 m): 97 of 100 pyramids flagged and 0 of 100 domes, with flank slopes between 25° and 45° (5th to 95th percentile). That is the gate result. The three missed pyramids failed the 20% RMS criterion, not the edge one, and neither threshold (20%, edge ratio 3) was ever changed.

What "dome-like" can rule out is bounded by edge sharpness. With the tuned code, pyramids whose edges are blurred by σ = 0.25 km are all flagged (12 of 12), at 0.5 km only 1 of 12, and at 1 and 2 km none; on very rough ground (430 to 700 m of relief) 2 of 10 are flagged. Shapes outside the two model families (20 more, on holdout noise) confirm the limit: 7 domes with a summit pit and 7 with a lobe were never flagged, as expected, and neither were any of 6 pyramids eroded by a 3 px (0.75 km) Gaussian. A "dome-like" verdict therefore rules out a sharp-edged pyramid of Ahuna's size, not every worn-down faceted shape; the matched-pyramid test and the third outcome "inconclusive" exist for that reason. A very large footprint cannot give "dome-like" either: a Haulani feature of 844 km² gave 0 of 50 matched pyramids flagged and so "inconclusive". On synthetic targets the noise scale the test estimates came out at 0.995 and 1.014 against a true 1, with the right verdict.

*C2.* A crater against its own inverted copy gives $S = 1.00$, with the full masking in place, and against white noise abs($S$) stays under 0.2. Against smoothed noise $S$ reaches about 0.3, so the verdict rests on the $p$-value against the controls, not on the size of $S$. 393 of 401 candidate control craters have a complete DTM; 1 of them is removed by the 40 km exclusion around Ahuna. With a practice stand-in mountain (a Haulani feature) the masked controls give median $S = -0.22$, 95th percentile 0.38 and maximum 0.79, which is the distribution a $S_B$ must beat.

*C3.* The square was located at 20.079° N, 242.042° E, about 470 m across, by matching the published mosaic PIA21925 @pia21925 to the DLR Occator mosaic (correlation 0.82). In doing so it was seen before the freeze, in PIA21925, in the 32 m mosaic and in three close-up frames, when the blurred parts of that published image were repaired at the author's request. The C3 rules had been written in the plan earlier and were not changed on its account except where §12 says so, and no C3 number was computed. In PIA21925 the bright strip along the lower side of the square lies on a strip of 35 m fill between close-up frames. It is absent in single frames FC21B0095309 (5.4 m per pixel) and FC21B0096166 (7.7 m per pixel), while the four-sided bright patch is present in both. These two frames have nearly the same Sun direction, so they do not test the shape independently. The frame test itself was tried on Haulani, at a stand-in spot (5.0° N, 11.5° E) with set directions 60.5° and 78.5°: 11 of 49 usable frames showed both, but under a single Sun azimuth, and 154 of 199 edge-matched control spots were at least as strong, giving $p_"chance" = 0.775$ — correctly not persistent. A random spot shows two set directions in 13.4% of the frames that cover it, which is why the persistence rule needs the chance control as well as three frames.


// ============================================================================
= Main results <sec:results>

#todo[Every subsection below is filled after the freeze from results/main/, each with its cut-flow table. Nothing here may be written before then.]

== Structures

#todo[Ahuna box: 784 tiles and 160 fakes reviewed in 118 two-panel sheets; Occator crater box: 400 tiles and 64 fakes; Ahuna region: 3,262 tiles and 160 fakes. Both-reviewer recall per type and size; tiles both reviewers labelled artificial-looking and their tiers; limits per type and size from `results/review/AREA_limits.csv` (src/limits.py). Global: say that no structure limit is given.]

== Change, glints and colour at Ahuna

#todo[pairs tested, flags, confirmations in a third frame, recall of planted changes; glint and colour flags and their checks.]

== Lights, heat and gamma rays

#todo[night frames searched; lamp power at 50% and 90% recovery for the Ahuna box and over Ceres; heat area per temperature for the Ahuna box; gamma-ray global scan maximum TS and the fixed test at Ahuna (threshold TS ≥ 9); neutron-map residual at Ahuna.]

== Radio

#todo[with a CASDA account: flux and EIRP limits for the 11 snapshots, controls, placebos and reference epochs. Without one: the catalogue limit for SB51199 only, and the 11 snapshots listed without limits.]

== The claims

#todo[C1 verdict for Ahuna on the DLR and HAMO DTMs and for the 10 reference domes; C2 S for Crater B, p against the 393 controls and the volume-ratio percentile; C3 D2 percentile, frames showing the edges, chance control.]

== Candidates and independent check

#todo[tier table with every candidate; cut-flow table for each stream; independent re-implementation agreement (C2 p within 0.02, flux limits within 10%, 80% overlap of the D2 top 50).]

// ============================================================================
= Limits of the method <sec:limits>

*The mosaic hides small structures from the detectors.* At the planned review cut the detectors find a few percent of planted structures up to 16 px (560 m). The structure limits that remain come from review of a fixed number of tiles, so they cover only the areas reviewed in full, mainly the Ahuna box. Elsewhere, the absence of candidates says little about objects smaller than several hundred metres.

*The reviewers are AI agents, and they miss some shapes.* In practice each reviewer missed between 16% and 36% of the planted fakes, and three of the four missed more than half of the flat disks. Requiring two reviewers to agree lowers false alarms and also recall. The practice pairs ran on one model and made correlated mistakes; the main pair runs on two models, which reduces but does not remove shared errors. Each size is limited by its own fakes, 10 per type and size (4 in Occator), so even a perfect score gives a lower recall bound of only 0.74 (0.47 in Occator).

*The fakes are simple.* Blocks, disks, roads, grids and L-shapes at 15% to 50% contrast are a narrow guess at what technology would look like. An object with the colour and texture of the ground, a buried or shielded one, or one smaller than a few pixels is outside every limit given here.

*Lights and heat cover only what was emitting when Dawn looked.* Night frames are few, and the coarse ones need kilowatts. VIR took almost no night-side data, so heat is a daylight search against solar heating, with reflected sunlight about a tenth of the signal at 5 µm. A lamp's in-band power assumes the 371 nm clear-filter width, which can be off by a factor of about 2.

*Gamma-ray limits are in counts, not in source strength.* Without an effective area of GRaND against energy, a limit in counts/s at 385 km cannot be turned into an amount of radioactive material. The source must also be steady over a mission phase.

*Radio limits cover 11 snapshots of about 15 minutes.* They cover only emission inside the survey bands that interference flagging did not remove, beamed towards Earth at those moments. The thermal model of Ceres uses 180 K, measured at a millimetre wavelength; at decimetre wavelengths it is probably lower, which makes the subtraction conservative.

*C1 sees only sharp edges.* Synthetic pyramids lose their edge signal once blurred by about 0.5 km, so "dome-like" does not exclude a weathered or buried polyhedral shape.

*Angles and footprints are approximate.* Local angles from the DTM differ from ISIS by several degrees in a few pixels, and frame footprints are index bounding boxes.

*One target was seen before the freeze.* The Occator square was looked at while it was being located. Its test was written before that, but the reader should know it.

// ============================================================================
= Conclusions <sec:conclusions>

#todo[one paragraph per question Q1 to Q6 with the measured limit and its conditions, then the three claim verdicts. Written after the main results.]

// ============================================================================
= Data and code availability

- *Code, plan and pre-registration:* `github.com/abilliontokens/ceres-search`. The pre-registration is `preregistration.md` #todo[freeze commit and tag]. The lab notebook (`docs/lab_notebook.md`) records each decision, correction and failed gate; `docs/facts.md` holds the instrument facts with their sources, and `docs/prior_work.md` the literature check. Figures are made by `src/figures.py`, which also writes the counts it uses to `results/paper_numbers.json`. The code may be reused under the Apache License 2.0 (`LICENSE`).
- *Results:* the `results/` tables quoted here are in the repository, under CC BY 4.0. #todo[archive location and DOI of larger files, if any are released.]
- *Dawn data:* NASA PDS Small Bodies Node @pds_dawn: the Framing Camera, VIR and GRaND volumes named in `src/fetch.py`, including the DLR regional DTMs and mosaics; the crater database of Zeilnhofer and Barlow from USGS Astrogeology @zeilnhofer2021; feature names from the Gazetteer of Planetary Nomenclature @gazetteer.
- *Radio:* RACS and VAST images and catalogues from CSIRO's ASKAP Science Data Archive (CASDA), with positions from JPL Horizons. The snapshot list is `results/radio_snapshots.csv`.
- *Reproduction:* every step runs through `src/jobs.sh` on one Linux server; the command for each stream is in its module's docstring.

= Use of AI <sec:ai>

AI coding agents wrote the analysis code and the text of this paper. AI agents also did the blind review of the practice tiles (@sec:reviewer-gate) and will do the main review and the independent re-implementation. The author set the questions, directed the work and is responsible for the paper.

#heading(numbering: none)[Acknowledgements]

This work uses data from NASA's Dawn mission archived by the Small Bodies Node of the Planetary Data System, including the calibrated products of the Framing Camera, VIR and GRaND teams and the DLR regional maps. It uses the crater database of M. F. Zeilnhofer and N. G. Barlow, the Gazetteer of Planetary Nomenclature of the IAU and USGS Astrogeology, data of the Australian SKA Pathfinder obtained through CSIRO's ASKAP Science Data Archive, and JPL Horizons. We thank the people who keep these archives public.

#bibliography("refs.bib", style: "chicago-author-date", title: [References])

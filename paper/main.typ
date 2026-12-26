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
//    abstract 3.7%, 50%, 64-84%, 80%, 30 W 99.6%, 400 K 90 m2,
//      4.1 counts/s 72% ....................................... same sources as the practice results below
//  Data
//    LAMO mosaic 35 m/px, 84,376 x 42,187 px .................. plan Phase 2 table
//    HAMO DTM 137 m/px; DLR 32 m/px, heights about 1.5 m ....... plan Phase 2 table
//    VIR about 94 m/px in LAMO; IFOV ........................... facts (f)
//    RACS/VAST beams 8 to 25 arcsec ........................... facts (d)
//    Ahuna box, region 300 km, gazetteer centre, practice boxes  plan "Study areas"; src/frames.py AREAS
//    plan's 1,930 frames and the two causes .................... nb "Frame counts"
//    792 / 868 / 375 frames; 204, 192, 241, 59, 48, 48 ......... pn frames.day_le_200m_by_area(_volume)
//    1,964 + 58 of 4,085; 2,063 kept, 175 practice ............. nb "Night frames, resolution cut"; pn frames
//    84 night frames touch the Ahuna box ...................... pn frames.night_touching_ahuna_box
//    15 XMO1 night frames at Ahuna ............................ nb "Frame counts"
//    139,074 tiles; 125,130 / 12,962 / 655 / 327; 6,170 ........ pn tiles
//    784 / 1,600 / 1,936 regional tiles ........................ pn tiles
//    44,594 craters ........................................... pw (Zeilnhofer and Barlow row)
//    reflectance 0.037 against 0.0001; 371 nm; factor 2 ........ facts (e); nb "Clear-filter radiance unit corrected"
//    8.9 keV per channel; channels 56 to 303 ................... facts (b); src/gamma.py CHANNELS and docstring
//    radio table (SBID, MHz, mid time, AU, offset) ............. results/radio_snapshots.csv
//    15 and 12 minute scans ................................... results/radio_snapshots.csv column minutes
//  Methods (parameters, all from the plan unless a file is named)
//    tiles 256 / 128 px, 60 deg, 1 in 20 ........................ plan 3.2; src/tiles.py
//    D1 64 dims, 5 nearest, 20 km; D3 1 to 3 px; 10 deg bands ... plan 3.4; src/detect.py
//    review cut 300 tiles = 0.22% .............................. plan 3.4 and Phase 7
//    fake table; blur 0.6 px; shadow 0.25; 35 m ................ plan 3.5; src/fakes.py
//    review sets 300/300/150, 150/100/60, 784/75, 100/50/30 ..... plan Phase 7
//    12 natural and image classes .............................. docs/review_rubric.md
//    3.0 / recall .............................................. plan Phase 6
//    change 30 days, 10 deg, 4 px, z 6; glint z 8; colour 99.99 . plan 3.7; src/stack.py
//    lights 100 / 80 deg, 20 px, 5 sigma, 9 x 9, 0.8-3.0 px, 70%  plan 3.8
//    smear 2 px; 200 night pixels; 1 W to 10 kW ................ src/lights.py SMEAR_MIN_PX, MIN_NIGHT_PX, POWERS
//    heat 4.90-5.00 um, 0.9, 70 deg, 99.99 / 99.999, 300-1000 K . plan 3.9; src/vir_heat.py
//    gamma 0.5-2.7 MeV, degree 4, 2 days, 385 km, 2 deg, 200, 99th, 1 day
//                                                               plan 3.10; src/gamma.py
//    radio 3 deg, 5 x rms, 2-6 arcmin, 180 K, 1.1 mm, 0.01-0.12 mJy, 200 positions
//                                                               plan 3.11 and 5G; facts (c)
//    C1 13-20 km, 3-6 faces, 20 starts, 8 sectors, 20%, 3x, 90%, 10 domes, 15 km
//                                                               plan 3.12 and Phase 8; src/claims.py
//    C2 64 x 64, 5 deg, five scales, 14-24 km, 60 deg, 0.05 .... plan 3.12 and Phase 8
//    C3 99.9th percentile, 3 deg, 3 frames, 20 deg, 200 spots ... plan Phase 8; src/claims.py docstring, distinct_azimuth_count
//    Tier rules (2 frames, 3 px, 2 sigma, 5 / 3 sigma) .......... plan Phase 7
//  Practice results
//    summit -10.332, 316.055, 1.7 km; FC21B0052858 0.9 px, 0.93  nb "Phase 0 gate"
//    angle table, 40 s per frame, 0.06 deg, 0.22% / 1.5% ....... nb "Angles", "Angle check, second round"
//    detector gate 3.7% / 2.5% ................................. P/structures_diagnostics.json frac_0.0022; pn
//    1%, 5%, 10% cuts: 12.5/32.5, 53.7/67.5, 73.8/77.5% ......... P/structures_diagnostics.json
//    D1 cut 4.0 robust sd ...................................... P/structures_diagnostics.json cut.d1_z (3.98)
//    glints at 10 times: 80% / 100%; 5 x 5 grid 15% / 20% ....... P/structures_diagnostics.json best_combos
//    other types 0 to 6% (Haulani up to 8%) .................... P/structures_diagnostics.json recall_by_type
//    reviewer table and by-type counts ......................... pn reviewers; nb "Reviewer gate FAILED twice"
//    144 invented rows of 240, nine sheets ..................... nb "A blind reviewer invented labels"
//    three IDs repaired ........................................ pn reviewers.R3.ids_corrected
//    two real tiles flagged in round 2 and what they are ....... nb
//    16% to 36% missed ......................................... pn reviewers (R3 83.8%, R4 63.8%)
//    lights: 175 / 120 / 55; 1,170 per power; recall values .... P/lights.json
//    lights: clear 56% and colour 2% at 100 W .................. P/lights.json recall_by_class.filter
//    lights: 311 sources, 2.6 per frame, 50 frames; 1 and 71; 8  P/lights.json
//    heat: 111 cubes, 1,730,399 px, 2.45 K, 17.1 / 20.6 K ....... P/heat.json
//    heat: 109 px in 19 cubes; 10% / 16% reflected ............. P/heat.json
//    heat table (pixel areas and 50% areas) .................... P/heat.json by_phase
//    gamma: 11,134 / 11,126; 68 parameters; 1.31 ............... P/gamma.json phases.CSH
//    gamma: 200 shuffles, median 20.7, threshold 43.2; 0.59 .... P/gamma.json
//    gamma: 0 / 4.5 / 22 / 72 / 100% at 1.8 / 2.4 / 2.9 / 4.1 / 5.9 counts/s  P/gamma.json fakes
//    radio: 18 Saturn, 12 Mars, 17 Vesta, 14 Pallas, 10 Hygiea .. results/radio_snapshots.csv
//    radio: 5 Saturn at 53.0-93.0 sigma within 1.0 arcsec ...... results/radio_controls_catalogue.csv
//    radio: Mars expected 5.6 and 0.8 sigma .................... results/radio_controls_catalogue.csv
//    radio: k90 = 6, 624 sources, 10 epochs .................... results/radio_catalogue_completeness.json
//    C1: 47/50, 0/50, five dome kinds, slopes 25-45 deg ......... P/claims.json
//    C1: blur 0.25 / 0.5 / 1 / 2 km: 12, 1, 0, 0 of 12; rough 2/10  P/claims.json
//    C1: 11 km windows, 71 to 78 m ............................. P/claims.json noise
//    C2: S = 1.00 own copy; under 0.2 against noise ............. tests/test_claims.py
//    C2: 393 of 401 controls valid ............................. P/claims_c2_controls.json
//    C3: 20.079 N 242.042 E, 470 m, r 0.82 ..................... nb; docs/occator_square.csv
//    C3: FC21B0095309 5.4 m, FC21B0096166 7.7 m, 35 m fill ...... nb "PIA21925 blur"
//  Limits
//    16 px = 560 m; 15% to 50% contrast ........................ plan 3.5 (35 m pixels)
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

  Practice on data away from the targets changed the study before the main data were opened. The automated detectors find 3.7% of 420 m blocks at 30% contrast, where the plan required 50%, so the global automated structure search stops, as the plan says it must. AI reviewers labelled 64% to 84% of planted fakes as artificial-looking in two rounds, against a required 80%, so a tile now becomes a candidate only when two reviewers agree. On practice data, a 30 W lamp is recovered in 99.6% of placements in night frames finer than 50 m per pixel, a 400 K hot spot of 90 m² in every placement in low-orbit infrared cubes, and a gamma-ray point source of 4.1 counts/s at 385 km in 72% of placements.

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
    [Q1], [Is there an artificial-looking structure anywhere on Ceres?], [Candidate table; size limit per fake type over the searched area],
    [Q2], [The same within 300 km of Ahuna Mons, and at full resolution inside the Ahuna box], [The same for those areas],
    [Q3], [Did anything appear, disappear or glint at Ahuna between 2015 and 2018?], [Change and glint lists with sensitivity],
    [Q4], [Is Ahuna Mons a pyramid? Is Crater B an inverted copy of it? Is the Occator square a geometric outlier?], [Three verdicts with controls],
    [Q5], [Is there a light on the night side, a hot spot in daylight, or a gamma-ray point source?], [Candidates; limits in watts, in square metres at a temperature, and in counts/s],
    [Q6], [Was Ceres transmitting during any of 11 radio snapshots?], [Flux and transmitter-power limits],
    rule,
  ),
  caption: [The pre-registered questions.],
) <tab:questions>

This draft was written at the end of the practice phase. It reports two failed gates, one of them failed again after a revision, and what the plan does in each case. Results that need the main data are marked as open slots.

// ============================================================================
= Data <sec:data>

All Dawn data come from the Small Bodies Node of NASA's Planetary Data System @pds_dawn. Coordinates are planetocentric, east-positive and 0 to 360°, with the prime meridian through crater Kait. @tab:data lists the products.

#figure(
  table(
    columns: (1.4fr, auto, 1fr),
    align: (left, left, left),
    rule,
    table.header([*Product*], [*Resolution*], [*Use*]),
    thin,
    [LAMO global clear mosaic (equatorial, 84,376 × 42,187 px) and two polar mosaics @roatsch2017], [35 m/px], [Global and region tiles],
    [HAMO global DTM and polar DTMs @roatsch2016], [137 m/px], [Sun direction per tile; C1 reference domes; C2],
    [DLR LAMO regional DTMs and mosaics: Ahuna Mons, Haulani, Ikapati, Occator], [32 m/px; heights to about 1.5 m], [Ahuna box tiles; C1; C3; practice],
    [Framing Camera L1B frames @sierks2011 @schroeder2013 over the Ahuna box, Haulani box and Occator target], [200 m/px or finer], [Change, glints, colour, second view of each Ahuna tile],
    [Framing Camera night frames], [1 km/px or finer], [Lights],
    [VIR infrared L1B cubes @desanctis2011 (HAMO, LAMO, XMO6, XMO7)], [about 94 m/px in LAMO], [Heat],
    [GRaND L1B gamma-ray spectra and geometry @prettyman2011], [about 1.5 × altitude], [Gamma-ray point sources],
    [Crater database of Zeilnhofer and Barlow @zeilnhofer2021], [44,594 craters], [C2 control craters],
    [Gazetteer of Planetary Nomenclature @gazetteer], [], [Feature positions],
    [RACS @mcconnell2020 @duchesne2023 and VAST @murphy2021 @deruiter2026 images from CASDA], [8 to 25″ beams], [Radio limits],
    rule,
  ),
  caption: [Data used. The volumes and file URLs are listed in `src/fetch.py`, which records sizes and checksums in its download manifests.],
) <tab:data>

*Study areas.* The Ahuna box is latitude −17° to −3°, longitude 308° to 322° E, the exact extent of the DLR Ahuna DTM. The Ahuna region is everything within 300 km of the gazetteer centre of Ahuna Mons (−10.4778°, 316.1996°) on the 470 km reference sphere, outside the box. The Occator target is the square and the faculae of Occator crater. Practice used the Haulani box (−3° to 17°, 0° to 20° E), the Ikapati box (22° to 44°, 32° to 54° E) and a hashed 1 in 20 of the global tiles outside the Ahuna region, the Ahuna box and the Occator crater box. @fig:map shows the areas.

*Frames.* Frames are chosen from each volume's geometry index by footprint and by a resolution of 200 m per pixel or finer. The plan expected 1,930 frames in the Ahuna box. The XMO1 and HAMO indexes list every image twice, once for each file format, and frames that cross longitude 0 are listed as spanning 0° to 360°. With both corrected, the Ahuna box has 792 frames (204 HAMO, 192 LAMO, 241 XMO1, 59 XMO2, and 48 XMO6 from each of the two cameras), the Haulani box 868 and the Occator target 375.

*Night frames.* A frame is a night frame when a corner or its centre lies more than 100° from the subsolar point on the sphere and the emission angle is under 80°. The plan set no resolution cut. We left out frames coarser than 1 km per pixel (1,964 approach frames and 58 XMO4 frames out of 4,085), because the smallest lamp a frame can show grows with pixel area. That keeps 2,063 night frames, 175 of them for practice. 84 of the kept frames touch the Ahuna box, and Ahuna Mons itself lies past the terminator in 15 XMO1 frames.

*Tiles.* The global tile table has 139,074 tiles: 125,130 in the global area, 12,962 in the Ahuna region, 655 in the Ahuna box and 327 in the Occator crater box. 6,170 of the global tiles are practice tiles. The DLR regional mosaics give 784 tiles in the Ahuna box, 1,600 in Haulani and 1,936 in Ikapati.

*Units.* Framing Camera clear-filter radiance is used per nanometre, although the archive label gives W m⁻² sr⁻¹. Read per nanometre, Haulani frames give a reflectance of 0.037, in line with the colour filters; read as band-integrated they would give 0.0001. Lamp powers therefore use the nominal 371 nm width of the clear filter, which can be off by about a factor of 2 for a lamp whose spectrum differs from sunlight. VIR radiance is per micrometre. GRaND L1B spectra are on a scale of 8.9 keV per channel, so 0.5 to 2.7 MeV is channels 56 to 303.

*Radio snapshots.* A snapshot is a RACS or VAST image whose centre lies within 3° of Ceres' geocentric position at the time of observation. Eleven were found (@tab:radio). The images need a CASDA account; without one only the catalogue route of @sec:radio-practice is possible.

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
  caption: [The 11 radio snapshots that contain Ceres (`results/radio_snapshots.csv`). Times are mid-scan; scans last about 15 minutes (12 for VAST). Snapshots 3 and 4 are one day apart, so a steady transmitter would appear in both.],
) <tab:radio>

#figure(
  image("figures/map_coverage.pdf", width: 100%),
  caption: [(a) Study areas on Ceres, over the number of night frames finer than 1 km per pixel whose footprint box covers each 2° cell. (b, c) Number of day frames of 200 m per pixel or finer whose footprint box covers each 0.1° cell, around the Ahuna box and the Haulani practice box. The plus marks the gazetteer centre of Ahuna Mons and the cross Crater B. Footprints are the bounding boxes in the geometry index, so coverage is overstated near their edges. No image of the Ahuna box is shown.],
) <fig:map>

// ============================================================================
= Methods <sec:methods>

The full list of parameters is in `preregistration.md` #todo[commit hash and tag `prereg-freeze-v1` of the frozen pre-registration]. This section gives what is needed to read the results.

== Blinding and practice

Until the freeze nobody looks at candidate-level output or images from the Ahuna box, from within 300 km of the summit, or from the Occator target. Every main-sample command refuses to run without an `--open-main` flag. Practice uses the Haulani and Ikapati boxes, practice tiles and frames chosen by a hash of a fixed salt and the item name, and synthetic data. One exception is recorded: the Occator square was looked at before the freeze, while it was being located (@sec:practice-claims).

== Structures

*Tiles.* Global tiles are 256 px at true scale, with centres every 128 px; beyond 60° latitude they come from the polar mosaics, rotated north up. Regional tiles are 128 px windows of the DLR mosaics, without overlap. The Sun azimuth of each mosaic tile comes from matching the tile with hillshades of the HAMO DTM. The Sun elevation comes from the median incidence of LAMO clear frames at the tile's latitude, because the hillshade match does not constrain it.

*Detectors.* Each detector gives a tile score, normalised within 10° latitude bands by the median and 1.4826 times the median absolute deviation.
- D1, unusual-looking: DINOv2 ViT-S/14 patch embeddings @oquab2023 reduced to 64 dimensions, scored by the mean distance to the 5 nearest patches of a bank that lie more than 20 km away, found with FAISS @johnson2021. The tile score is the largest patch score.
- D2, rectilinear: Canny edges and probabilistic Hough segments from scikit-image @vanderwalt2014. Right-angle and parallel pairs are counted; pairs explained by the Sun direction are skipped, and long brightness steps are removed as mosaic seams.
- D3, compact spot: a scale-normalised Laplacian of Gaussian at 1 to 3 px.

A detector passes a tile when its score is at least that of the 300th-ranked real tile of the global search (0.22% of tiles). Practice used the same fraction.

*Fakes.* Fakes are drawn into real tiles with the tile's Sun direction and a Gaussian blur of 0.6 px (@tab:fakes). A block's height is half its long side and its shadow darkens the ground to 0.25 of its level; grids and L-shapes are 35 m high. Detector recall is the fraction of fakes whose tile passes at least one detector.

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
  caption: [Planted structures. One global pixel is 35 m.],
) <tab:fakes>

*Review.* Tiles are shown on contact sheets of 16, each with a random 6-character ID, a 1 km scale bar and no scores. The rubric (`docs/review_rubric.md`) has 12 natural and image classes and one class, artificial-looking, for straight sides meeting at corners, a regular pattern, a disk of even shade that ignores the light, or a straight line of constant width. Two reviewers label every tile independently and a third adjudicates disagreements. All reviewers are AI agents that see only the sheets and the rubric. The review sets are:
- global area: the top 300 tiles of each detector, 300 random tiles and 150 fakes;
- Ahuna region: the top 150 of each detector, 100 random tiles and 60 fakes;
- Ahuna box: all 784 tiles and 75 fakes, each tile beside the single frame of 40 m per pixel or finer with the most different Sun azimuth;
- Occator target: the top 100 of each detector, 50 random tiles, 30 fakes and the square's tile.

Overall recall is detector recall times reviewer recall. With no Tier A find, the 95% upper limit on the number of such structures in the searched area is $3.0 slash "recall"$.

== Frame stacks

Over the Ahuna box, the Occator target and Haulani, frames are projected onto the DLR grid and co-registered to the DLR mosaic. *Change:* pairs at least 30 days apart with incidence, emission and phase within 10°; the later frame is normalised to the earlier, and blobs of at least 4 px with abs(z) ≥ 6 are flagged, to be confirmed in a third frame. *Glints:* a single-frame excess of z ≥ 8 over a per-pixel photometric fit that passes the cosmic-ray rule of the lights search. *Colour:* filters F2 to F8 divided by F3, flagged when a cluster of at least 4 px lies above the 99.99th percentile of Haulani. *Height* from a shadow of length $L$ pixels at pixel size $s$ and solar elevation $e$:
$ h = L s tan e. $ <eq:height>

== Lights

The night mask is local incidence above 100°, emission below 80° and at least 20 px from the limb. A source is a pixel at least 5σ above its 9 × 9 median, with a Gaussian width of 0.8 to 3.0 px and no more than 70% of the 3 × 3 sum in its central pixel; sharper spots count as cosmic rays. Frames smeared by spacecraft motion by 2 px or more use a matched filter along the measured smear instead. A frame needs at least 200 night pixels. A fake lamp of in-band power $P$, radiating into 2π sr, adds a radiance
$ Delta L = P / (2 pi A cos(e) Delta lambda), $ <eq:lamp>
with $A$ the pixel area, $e$ the emission angle and $Delta lambda$ the filter width, spread by the camera's point-spread function. Powers run from 1 W to 10 kW in steps of about 3.

== Heat

VIR cubes get per-pixel geometry from ISIS with local Dawn SPICE kernels and the HAMO DTM. Per pixel, the median radiance over 4.90 to 5.00 µm gives a brightness temperature for an emissivity of 0.9; pixels with local incidence above 70° are skipped. A robust fit per cube of $T_b = a + b cos(i)^(1 slash 4)$, with $i$ the local incidence, gives a residual $Delta T$. A pixel is flagged when it and a neighbour exceed the 99.99th percentile of the practice residuals, or when it alone exceeds the 99.999th. A fake hot spot fills a fraction of a pixel with ground at 300, 400, 600 or 1000 K. VIR took almost no night-side data, so heat is searched in daylight only.

== Gamma rays

Counts in 0.5 to 2.7 MeV per spectrum are modelled as Poisson, with a background that depends on the solid angle of Ceres, the triples rate (a proxy for cosmic rays), spherical harmonics to degree 4 of the sub-spacecraft point, the direction to Ceres in the instrument frame, and a time term with knots every 2 days. The last two terms are additions to the plan's model, which needed them to reach the gate on practice data. A point source at surface point $s$ adds an amplitude times a template that is zero while $s$ is below the spacecraft's horizon and otherwise falls as the inverse square of the distance, normalised to 1 at 385 km straight overhead. The test statistic is $"TS" = 2 Delta ln L$ on a 2° grid. The global threshold is the 99th percentile of the largest TS over 200 shuffles in which the counts are shifted in time against the geometry by at least one day.

== Radio

For each snapshot the peak within one beam of Ceres' predicted position is compared with the rms in an annulus of 2 to 6 arcmin. The flux limit is 5 times the local rms. Ceres' own thermal emission, $S = 2 k T_b Omega slash lambda^2$ with $Omega = pi (470 "km" slash d)^2$, is subtracted with $T_b = 180$ K, measured at 1.1 mm @li2020 and an upper bound at decimetre wavelengths; it is 0.01 to 0.12 mJy across the 11 snapshots. The limit on the equivalent isotropic radiated power is
$ "EIRP" = 4 pi d^2 S_"lim" B, $ <eq:eirp>
with $d$ the distance and $B$ the bandwidth. Reference epochs, the same sky position in every other RACS or VAST image, separate a transmitter from a background galaxy, and 200 random positions per image at Ceres' offset from the field centre give the chance rate. Saturn and Mars are positive controls; 4 Vesta, 2 Pallas and 10 Hygiea are placebos.

== The three claims

*C1, pyramid.* Heights above a plane through the ground 13 to 20 km from the summit are fitted with a smooth elliptical dome and with polyhedral cones of 3 to 6 faces and an optional flat top, each from 20 random starts. The result is "pyramid-like" when the best cone lowers the 8-sector cross-validated RMS by at least 20% against the dome and the curvature along its fitted face edges is at least 3 times that on the rest of the flanks. Otherwise, synthetic pyramids of the target's fitted size and slope, with noise at the target's own roughness, go through the same test: the verdict is "dome-like" if at least 90% of them are flagged, and "inconclusive" if not. The same fit runs on 10 named domes at least 15 km across as natural references.

*C2, Crater B.* The height field of Ahuna and the inverted depth field of each crater are sampled on 64 × 64 grids. $S$ is the largest Pearson correlation over rotations in 5° steps, mirroring and five scales. Controls are database craters 14 to 24 km across, within 60° of the equator and fully covered by the HAMO DTM. The verdict is "unusual" if $p = (1 + n_(S >= S_B)) slash (1 + N) <= 0.05$, where $N$ is the number of controls and $n_(S >= S_B)$ those at least as similar as Crater B.

*C3, Occator square.* The square is a "geometric outlier" if its tile's D2 score is at or above the 99.9th percentile of the global tiles and its two edge directions persist, within 3°, in at least 3 frames whose Sun azimuths differ by 20° or more. The same frame test at 200 random spots in the Occator crater box gives the chance of passing it.

== Candidate tiers

Every flagged item gets the checks of the look-alike table (`docs/lookalikes.md`): all covering frames, shadows against the Sun direction and heights from @eq:height, DTM relief, colour and VIR spectra, and a check in single frames for mosaic seams. *Tier A* needs the evidence twice, independently. For structures that means artificial-looking in two frames with different Sun azimuths, consistent heights, no natural class found by both reviewers and the adjudicator, and no image artifact; for lights, a point source in two frames at the same ground point; for heat, two cubes from different dates; for gamma rays, the global threshold and at least 2σ in both the LAMO and the XMO1 halves; for radio, at least 5σ at Ceres and under 3σ in every reference epoch; for change, a third frame. *Tier B* is the same evidence seen once, smaller than 3 px, or with the reviewers still disagreeing. *Tier C* is explained, with the reason recorded.

// ============================================================================
= Practice results <sec:practice>

@tab:gates lists the gates of the practice phase. Two failed. The plan says what happens in each case, and we followed it.

#figure(
  table(
    columns: (1.3fr, 1fr, 1.1fr, auto),
    align: (left, left, left, left),
    rule,
    table.header([*Gate*], [*Required*], [*Measured*], [*Result*]),
    thin,
    [DTM summit near the gazetteer centre], [within 8 km], [1.7 km], [pass],
    [One LAMO frame onto the DLR mosaic], [shift under 10 px, r above 0.8], [0.9 px, r = 0.93], [pass],
    [Haulani frames co-registered], [≥ 90% within 1 px], [#todo[from the frame-stack registration summary]], [#todo[result]],
    [Detector recall, 12 px blocks at ±30%], [≥ 50%], [3.7% global practice, 2.5% Haulani], [*fail*],
    [Reviewers: fakes of 8 px or more], [≥ 80% for each reviewer], [72.5% and 83.8%; then 63.8% and 72.5%], [*fail twice*],
    [Reviewers: random real tiles], [≤ 2% for each reviewer], [1.25% and 2.5%; then 2.5% and 1.9%], [*fail twice*],
    [C1: synthetic pyramids flagged], [≥ 90% of 50], [47 of 50 (94%)], [pass],
    [C1: synthetic domes flagged], [≤ 10% of 50], [0 of 50], [pass],
    [C2: crater against its own inverted copy], [S = 1.0], [S = 1.00], [pass],
    [Lights: some power recovered ≥ 50%], [yes], [63% at 1 kW over all frames], [pass],
    [Heat: some area recovered ≥ 50%], [yes], [every tested temperature in LAMO], [pass],
    [Gamma-ray background model], [χ²/dof ≤ 1.5], [1.31], [pass],
    [Radio: Saturn and Mars in the images], [≥ 10σ in 3 of 4], [not run: no CASDA account], [open],
    [End-to-end dry run, 20 blocks of 12 px], [≥ 10 reach Tier B], [#todo[dry-run result]], [#todo[result]],
    rule,
  ),
  caption: [Practice gates. The reviewer rows give the two reviewers of round 1, then the two of round 2.],
) <tab:gates>

== Setup checks

The highest point of the DLR Ahuna DTM lies at −10.332°, 316.055°, 1.7 km from the gazetteer centre. A LAMO clear frame containing the summit (FC21B0052858) maps onto the DLR mosaic with a shift of 0.9 px and a correlation of 0.93.

Per-pixel angles come from the DTM and the frame geometry rather than from ISIS `phocube`, which took 40 s per frame. Against `phocube` on two frames the median differences are within 0.06° (@tab:angles). A few single pixels differ by up to 49.5°, and the cause was not traced; one likely part is that ISIS samples the angles once per camera pixel and our code once per 32 m map pixel. The pixels that move across the 80° incidence mask are 0.22% of the LAMO frame, where the mask covers 1.5%. The HAMO frame has a high Sun and hardly tests the mask.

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

== The detector gate failed <sec:detector-gate>

On 6,170 global practice tiles the detectors find 3.7% of 12 px (420 m) blocks at 30% contrast, and 2.5% on the 1,600 Haulani tiles. The gate is 50%. The fakes are visible: the reviewers found 15 or 16 of the 16 blocks they were shown (@sec:reviewer-gate). The problem is the ground. At this scale Ceres is so densely cratered that a planted block rarely makes its tile stand out from other cratered tiles, and the cut for D1 is 4.0 robust standard deviations. Only bright glints do well: 80% of 10-times glints on global practice tiles and all of them on Haulani. Averaged over sizes and contrasts the other types are found 0% to 6% of the time on global practice tiles and up to 8% on Haulani; the best single combination, a 5 × 5 grid, reaches 15% (20% on Haulani). @fig:recall a shows recall against size.

A looser cut would pass more fakes, but also more real tiles. If 1% of tiles passed each detector, recall for the gate fake would be 12.5% (Haulani 32.5%); at 5%, 53.7% (67.5%); at 10%, 73.8% (77.5%). The plan fixed the cut at 0.22%, the share the review budget can cover, and we did not loosen it.

As the plan requires, the global automated structure search stops here, and the paper reports that Dawn's mosaic, searched this way, does not support a measured structure limit. The Ahuna box does not depend on the detectors, because all 784 of its tiles are reviewed. #todo[decision recorded in the pre-registration for the Ahuna region and Occator review sets, which are built from detector picks.]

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

The rubric was then revised once, as the plan allows, and a second round used new tiles. It did not help. By type (@fig:recall b), the two reviewers of round 2 agreed on 15 of 16 blocks and 14 of 16 grids, but on only 9 of 16 L-shapes, 8 of 16 roads and 3 of 16 disks.

The fallback in the plan therefore applies: a tile becomes a candidate only when both reviewers label it artificial-looking. Agreement is weaker evidence than it looks, because the two reviewers of each round ran on the same AI model and their errors are not independent. The two real tiles that both reviewers flagged in round 2 are a mosaic seam that cuts a crater (−47.787°, 276.298°) and a cluster of small craters (−4.096°, 277.808°). For the main review the two reviewers run on different models #todo[models used for the two main reviewers and the adjudicator].

== Lights and heat

*Lights.* Of the 175 practice night frames, 120 were searched; 55 had fewer than 200 night pixels. 1,170 fake lamps were planted per power. Over all searched frames, recovery passes 50% between 300 W (46%) and 1 kW (63%) and reaches 96% at 10 kW (@fig:power a). It depends mostly on pixel size: in frames finer than 50 m per pixel a 30 W lamp is recovered in 99.6% of placements, at 50 to 150 m per pixel 300 W is recovered in 99.5%, and above 400 m per pixel 3 kW is recovered in 74%. Clear-filter frames do far better than colour-filter frames at low power, 56% against 2% at 100 W. The search found 311 sources in 50 of the practice frames, 2.6 per frame on average; they are a false-alarm count and were not examined as candidates. A map of hot detector pixels (1 position on the FC1 camera, 71 on FC2) removed 8 more.

*Heat.* All 111 practice cubes over Haulani and Ikapati were processed, 1,730,399 pixels. The residual scatter is 2.45 K, and the flag thresholds are 17.1 K (99.99th percentile) and 20.6 K (99.999th). 109 pixels in 19 cubes were flagged; like the light sources, they are a false-alarm count. Reflected sunlight is about 10% of the 5 µm radiance, 16% in the worst cube; it is estimated, not subtracted. @tab:heat gives the smallest tested hot area recovered at least half the time; the tested areas are a factor of about 3 apart (@fig:power b).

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

#figure(
  image("figures/power_recall.pdf", width: 100%),
  caption: [(a) Recovery of fake lamps against in-band power in the 120 searched practice night frames, overall and by pixel size (number of frames in brackets). (b) Recovery of fake hot spots against hot area in the practice VIR cubes, for four temperatures and three mission phases.],
) <fig:power>

== Gamma rays

The HAMO-phase file has 11,134 spectra, of which 11,126 are used. With 68 parameters the background model reaches χ²/dof = 1.31, inside the gate of 1.5. Over 200 shuffles the largest TS has a median of 20.7, and its 99th percentile, 43.2, is the global threshold. The typical uncertainty of a point-source amplitude is 0.59 counts/s at 385 km. Of 200 fakes at each amplitude, none is recovered at 1.8 counts/s or below, 4.5% at 2.4, 22% at 2.9, 72% at 4.1 and all at 5.9 (@fig:gamma). We found no effective area of the detector against energy in the instrument paper @prettyman2011 or the archive documents, so gamma-ray limits stay in counts/s at 385 km.

#figure(
  image("figures/gamma_recall.pdf", width: 55%),
  caption: [Recovery of fake gamma-ray point sources above the global threshold, HAMO practice data, 200 fakes per amplitude.],
) <fig:gamma>

== Radio <sec:radio-practice>

The snapshot search found the 11 Ceres snapshots of @tab:radio, and the same query found 18 Saturn, 12 Mars, 17 Vesta, 14 Pallas and 10 Hygiea snapshots. The image route, which the plan's radio gate tests, needs a CASDA account and has not been run, so all 11 image limits are still empty.

A weaker catalogue route uses only the component tables of single observations, which can be read without an account. Only snapshot 7 (VAST, SB51199) has one. Its controls behave: all 5 Saturn snapshots with such a table are detected at 53 to 93σ, within 1″ of the predicted position. The two Mars snapshots with a table were expected at only 5.6σ and 0.8σ, and neither is detected. In SB51199, of 624 known sources seen in 10 other epochs, at least 90% are catalogued from 6 times the local rms upward, so the catalogue limit is 6 × rms rather than the 5 × rms of the image route.

== The claims <sec:practice-claims>

*C1.* On synthetic data the pyramid test flags 47 of 50 pyramids with 4 or 5 faces and flank slopes mostly between 25° and 45°, and none of 50 domes of five kinds. It depends on sharp edges: pyramids blurred with a Gaussian of 0.25 km are all flagged, but only 1 of 12 at 0.5 km and none at 1 or 2 km, and on very rough ground 2 of 10 pyramids are flagged. A "dome-like" verdict therefore means that no face edges sharper than about 0.5 km stand out from ground as rough as the target's. The synthetic noise comes from the flattest 11 km windows of the Haulani DTM, 71 to 78 m. This choice and the rule that keeps the fewest cone faces within 1% of the best cross-validated RMS were made after the first synthetic run and before any real target was fitted; both are listed in the pre-registration.

*C2.* A crater against its own inverted copy gives $S = 1.00$, and against white noise abs($S$) stays under 0.2. The verdict rests on the $p$-value against the controls, not on the size of $S$. 393 of 401 candidate control craters have a complete DTM.

*C3.* The square was located at 20.079° N, 242.042° E, about 470 m across, by matching the published mosaic PIA21925 @pia21925 to the DLR Occator mosaic (correlation 0.82). In doing so it was seen before the freeze, in PIA21925, in the 32 m mosaic and in three close-up frames. The C3 rules had been written in the plan earlier and were not changed, and no C3 number was computed. In PIA21925 the bright strip along the lower side of the square lies on a strip of 35 m fill between close-up frames. It is absent in single frames FC21B0095309 (5.4 m per pixel) and FC21B0096166 (7.7 m per pixel), while the four-sided bright patch is present in both. These two frames have nearly the same Sun direction, so they do not test the shape independently.

// ============================================================================
= Main results <sec:results>

#todo[Every subsection below is filled after the freeze from results/main/, each with its cut-flow table. Nothing here may be written before then.]

== Structures

#todo[Ahuna box: 784 tiles and 75 fakes reviewed; reviewer recall per type; tiles both reviewers labelled artificial-looking; size limit per fake type as 3.0 / recall. Region and Occator: as decided in the pre-registration. Global: say that no automated limit is given.]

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

*The reviewers are AI agents, and they miss some shapes.* In practice each reviewer missed between 16% and 36% of the planted fakes, and three of the four missed more than half of the flat disks. Requiring two reviewers to agree lowers false alarms and also recall, and two copies of one model make correlated mistakes. Reviewer recall is measured at one size per type and assumed to be no worse at larger sizes.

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

# Prior work on Ceres technosignatures and the claims tested here

Compiled 2026-12-26. Sources were opened at the URL given (arXiv HTML,
publisher page, PDF or PDS document) except where the row says access was blocked. Statements marked
"not confirmed" were not verified in the opened source. The plan this
feeds is `Plan-26-Ceres.md` (Phase 1).

## Searches run for this review

Varied queries were run on 2026-12-26 (web search): "Ceres
technosignature artifact search Dawn anomaly detection", "Ceres radio
transmitter / brightness temperature GHz RACS VAST", "Ahuna Mons
pyramid De la Torre", "Lazio 2026 technosignatures solar system",
"Henrique Sheikh Fields surface technosignatures", "Lesnikowski VAE
LRO NAC Apollo", "RACS solar-system gallery planets", "COSMIC VLASS
technosignature", "Zeilnhofer Barlow Ceres crater database", plus the
instrument searches recorded in `docs/facts.md`. No search returned a
Ceres-wide artifact search with measured recall, a pyramid-versus-dome
fit to Ahuna Mons, a many-control Ahuna-vs-Crater-B similarity test, or
a geometric-outlier test of the Occator square. The GitHub seti-tools
ledger (below) was rechecked directly.

## Source table

| Work | What it did | What it leaves open |
|---|---|---|
| T. J. W. Lazio, "Solar System Technosignatures", arXiv:2606.13797v1 (11 Jun 2026), Proc. IAU Symp. 404. https://arxiv.org/abs/2606.13797 | Review matrix (passive/active probe, passive/active surface artifact). Table 2 lists best searched spatial resolution per body; Main Belt Asteroids row: "≈0.5 km, Ceres: Dawn [Roatsch et al. 2016]". Concludes only extremely crude upper limits exist; a 1 km structure is <1 px for most Saturn-moon coverage and km-scale probes could have escaped. Cites Lesnikowski et al. 2024 as an initial ML surface-artifact effort. | No Ceres-specific search, no recall measurement, no per-body limits below the table resolution. The 0.5 km figure is a representative mosaic resolution, **not** a measured detection limit: Dawn LAMO mosaics are 35 m/px (facts.md e), so the gap between pixel scale and any quantified structure limit is exactly what this study measures with planted fakes. |
| A. Henrique, S. Sheikh & B. Fields, "Solar System Surface Technosignatures", arXiv:2610.28687v1 (20 Oct 2026). https://arxiv.org/abs/2610.28687 | Argues for supervised (trained on Earth structures) and unsupervised anomaly searches on planetary imagery, plus spectroscopy/LiDAR/GPR follow-up. States verbatim: "Despite the clear path for setting upper limits on surface technosignatures using these datasets and algorithms, **no quantifications of this sort have yet been made**". | No dataset searched, no limits quantified, no Ceres data used. Confirms the premise of measured recall limits; does not supply them. |
| A. Lesnikowski, V. T. Bickel & D. Angerhausen, IEEE JSTARS 17 (2024), 6589; arXiv:2403.07424. https://arxiv.org/abs/2403.07424 | Convolutional VAE trained on ~52M unlabeled 64×64 LRO NAC patches; anomaly score = reconstruction error + latent-distribution term. Quantified on labelled Moon test sets: Apollo 12/16 descent stages and Surveyor 3 recovered with average-precision gains of 2.2–6.8× over random (327× for fresh craters, 239× for volcanic pits). ~10 s per full NAC image on one GPU. | Moon only, 0.5–2 m/px, features at the 64×64-window scale (32–128 m). No Ceres/Dawn data, no planted-fake recall at fixed size/contrast, no structure-size limit. Shows a VAE *can* retrieve known hardware; does not give a Ceres detection limit. |
| G. G. De la Torre, "Does artificial intelligence dream of non-terrestrial techno-signatures?", Acta Astronautica 167:280–285 (2020). https://doi.org/10.1016/j.actaastro.2019.11.013 (publisher page blocked on access 2026-12-26; abstract and method via the University of Cádiz / SINC release and the citing 2022 paper) | 163 volunteers with no astronomy training and a CNN trained on thousands of square/triangle images both flagged a "square inside a triangle" in the Vinalia Faculae, Occator crater, in Dawn imagery (PIA21925 mosaic, 2018-07-16; see facts.md a). Author's own conclusion: most probably "just a play of light and shadow". The paper is a perception/bias experiment, not a geology analysis. | No coordinates, size, or uncertainty for the square; no DTM relief; no check in other frames or sun azimuths; no comparison against the global distribution of straight edges. This is claim C3 here, untested as geometry. |
| G. G. De la Torre, Vision 6(3):54 (2022), doi:10.3390/vision6030054. https://pmc.ncbi.nlm.nih.gov/articles/PMC9502714 | SIFT/SURF/ORB/BRIEF/Canny feature matching (OpenCV, KNN + Lowe ratio + RANSAC) between Ahuna Mons and the neighbouring crater he calls Crater B (working size ≈17–19 km), with **one** control crater near the equator (PIA20677). Best-filtered matches: SURF 87, SIFT 56, ORB 52, Canny 17 for Crater B vs ≤3 for the control. Qualitative 2D overlay ("squared formation" in both, rotated 90°) and Blender 3D renders of inverted Ahuna fitting inside Crater B. Images at 130–140 m/px. | One control crater only: no distribution over many craters, so no p-value for "unusual". Feature-match counts on perspective/illumination-matched images are not a shape-similarity statistic: any two large crater/dome rims share edges. No scale/mirror/rotation sweep, no DTM-height fields compared quantitatively, no error bars. This is claim C2 here; the many-control version is not published. Also not a pyramid test: no dome-vs-polyhedron fit (claim C1). |
| O. Ruesch et al., Science 351:aaf4286 (2016), "Cryovolcanism on Ceres" (publisher page blocked on access; abstract and figures via NASA/GSFC release and citing papers) | Ahuna Mons as a young cryovolcanic dome: ~21×13 km (17–20 km in other cuts), ~4 km high, concave-down summit, flanks at angle of repose, troughs/ridges/hummocks at summit, downslope lineations; FC global coverage >99% at 35 m/px. Age <~200 Ma upper limit (few craters). | Natural baseline, not a technosignature test. No quantitative dome-vs-pyramid model comparison, no edge-straightness statistics. |
| F. Zambon et al., GRL 44 (2017), doi:10.1002/2016GL071303. https://agupubs.onlinelibrary.wiley.com/doi/full/10.1002/2016GL071303 | VIR spectra of Ahuna Mons: carbonates enriched on the flanks vs surroundings, coarser grains on flanks, thermal variations; consistent with cryomagma extrusion and spreading (Ruesch et al. 2016). | Composition supports a natural dome; does not test shape (pyramid) or similarity claims, and is not a global search. |
| M. M. Sori et al., GRL 44 (2017), doi:10.1002/2016GL072319 ("The vanishing cryovolcanoes of Ceres"); and Ruesch et al., Nature Geoscience 12:83–89 (2019) on slurry extrusion from a convective mud-bearing mantle (https://www.nature.com/articles/s41561-019-0378-7) | Older domes relax viscously and fade; Ahuna's survival implies a slurry-bearing mantle below and recent activity. Gives the natural reference population of domes (relaxed older domes) used for C1 controls in this study. | No shape-classifier test of Ahuna against the dome population. |
| C. Zeilnhofer & N. Barlow, Icarus 368:114428 (2021) (database release 2020), USGS Astropedia. https://astrogeology.usgs.gov/search/map/ceres_dawn_zeilnhofer_crater_database_2020 | Near-global database of 44,594 craters ≥1.0 km from Dawn FC2, with diameters/depths used here to select C2 controls (14–24 km, \|lat\|≤60°) and to locate Crater B (−8.47°, 315.30°, ~19 km; plan Phase 0, recheck on ingest). | A crater catalogue, not a similarity or artifact test. |
| seti-tools ledger, CharlesCNorton/seti-tools, LEDGER.md (rechecked 2026-12-26 via GitHub API; 645 lines). https://github.com/CharlesCNorton/seti-tools/blob/main/LEDGER.md | One row per technosignature approach run against public archives (Breakthrough Listen, Gaia, SDSS, TESS, VLASS/RACS cross-matches of *stars*, occultation profiles, asteroid spins/radar albedos, NEOWISE hot-body fits, etc.). | **No Ceres, Phobos or Deimos rows** (word search: no hits; the only near match is an occultation-limb row for numbered asteroids generally, which does not name Ceres). Recheck confirms the plan's 2026-12-25 statement. |
| RACS solar-system gallery, CSIRO. https://research.csiro.au/racs/home/gallery/solar-system-objects ; RACS-mid/high planet papers (Duchesne et al., PASA 2023/2025) | RACS images contain planets (all seven extra-terrestrial planets seen in RACS-mid SBIDs; RACS-high planet detections published 2025) and the gallery invites transient/variable searches on moving solar-system objects. | Planets and stars only in what was opened; **no asteroid transmitter search found**. No Ceres-specific RACS/VAST limit published in the opened sources. |
| COSMIC on VLASS: Tremblay et al., AJ 169:122 (2025), doi:10.3847/1538-3881/ad9ea5 (survey description and first results); Croft et al., arXiv:2611.31943 (2026), wideband search of 210,191 Gaia stars in VLASS 2–4 GHz | Narrowband commensal search during VLASS (511-star test); wideband excess-flux search at stellar positions. Both are *stellar* searches. | No small-body / Ceres-position search in the opened sources. VLASS archive availability itself was "not confirmed" in the plan (quicklook 404 on 2026-12-26); not rechecked here. |

## Corrections to plan claims found during this review

1. **Lazio Table 2 value confirmed, interpretation corrected.** The
   "≈0.5 km" Ceres entry is real, but it is a representative survey
   resolution, not a searched-for-artifact completeness limit. The
   plan's framing ("listed at about 0.5 km") is accurate; do not cite
   it as a detection limit.
2. **Henrique et al. confirmed verbatim.** "No quantifications of this
   sort have yet been made" is in the HTML full text. The plan's
   paraphrase ("no surface-artifact limits have been quantified
   anywhere") is supported.
3. **De la Torre 2022 control count confirmed:** exactly one control
   crater ("Equator Crater", PIA20677). Crater B size quoted as
   ≌17 km in the paper's text vs 19 km in the Zeilnhofer & Barlow
   database (plan); the difference is a diameter-definition
   difference, not an error to resolve by assertion — C2 uses the
   database value and states it.
4. **De la Torre 2020 is a perception experiment**, published in
   Acta Astronautica 167:280–285 (Feb 2020), not an analysis claiming
   an artificial structure; the author explicitly favours light and
   shadow. Any "square" test here (C3) is new work, not a replication
   of a geological claim.
5. **seti-tools ledger recheck:** still no Ceres/Phobos/Deimos rows
   on 2026-12-26 (see table). The earlier false grep hit was the word
   "occultation" containing no Ceres reference; a word-boundary search
   gives zero hits.

## Gate verdict (Phase 1 gate)

**No.** As of 2026-12-26, nobody has published:

- a Ceres-wide artifact/structure search with measured recall
  (planted-fake recovery at stated sizes/contrasts over the searched
  area);
- C1: a quantitative pyramid-vs-dome (polyhedral vs smooth) fit to
  Ahuna Mons' DTM with synthetic-data validation;
- C2: an Ahuna-vs-Crater-B similarity statistic evaluated against
  many control craters (De la Torre 2022 used one control and
  feature-match counts, not a shape statistic with a null
  distribution);
- C3: a geometric-outlier test of the Occator "square" (straight-edge
  percentile against all Ceres tiles, persistence across frames/sun
  azimuths, DTM relief).

The closest prior work is the lunar VAE anomaly detector
(Lesnikowski et al. 2024), the two single-feature De la Torre papers
(2020, 2022), and the framing reviews (Lazio 2026; Henrique et al.
2026). The duplicated work the plan's contingency worried about does
not exist, so no part of the study is dropped on prior-work grounds.

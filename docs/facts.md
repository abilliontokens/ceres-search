# Measured facts extracted for the Ceres study

Compiled 2026-12-26. Each number carries its unit and source URL/DOI.
"Not confirmed" means the opened sources did not establish it; do not
use those values as inputs.

## (a) The Occator "square" and Vinalia Faculae

| Item | Value | Source |
|---|---|---|
| Paper | G. G. De la Torre, "Does artificial intelligence dream of non-terrestrial techno-signatures?", Acta Astronautica 167:280–285, Feb 2020, doi:10.1016/j.actaastro.2019.11.021 | https://www.sciencedirect.com/science/article/abs/pii/S009457651931392X (page blocked on access 2026-12-26; bibliographic details and method via SINC release below and De la Torre 2022, https://pmc.ncbi.nlm.nih.gov/articles/PMC9502714) |
| Description | A "square structure within a triangular one" reported in the Vinalia Faculae region of Occator crater; detected by 163 untrained volunteers and by a CNN trained on thousands of square/triangle images. Author: most probably "just a play of light and shadow". | https://www.agenciasinc.es/en/News/AI-could-deceive-us-as-much-as-the-human-eye-does-in-the-search-for-extraterrestrials |
| Figure/image id | **PIA21925**, "Mosaic of the Vinalia Faculae in Occator Crater", NASA/JPL-Caltech/UCLA/MPS/DLR/IDA/PSI, added 2018-07-16; close-up obtained by Dawn in extended mission (XMO6/XMO7 era). The 2022 paper reproduces a section of PIA21925 as its Fig. 1 right panel, credit as above. | https://photojournal.jpl.nasa.gov/catalog/PIA21925 ; https://pmc.ncbi.nlm.nih.gov/articles/PMC9502714 (Fig. 1 caption) |
| Square centre lat/lon | **Not confirmed.** Neither the 2020 paper (as available) nor the press release gives coordinates, a size in km, or an uncertainty for the square. No number may be used until it is located by matching PIA21925 / De la Torre 2020 Fig. 1 against the DLR Occator mosaic (plan Phase 1 step 2). | — |
| Square size | **Not confirmed** (no km or pixel size published in opened sources). | — |
| Vinalia Faculae centre (gazetteer) | Centre latitude **20.20° N**, centre longitude **242.00° E** (= 118.00° W), diameter **19.00 km**, northmost latitude 21.20°, southmost 19.20°, eastmost longitude 243.20° E; planetocentric, east-positive (Kait meridian system as used by the Gazetteer). Feature ID 15531. | https://planetarynames.wr.usgs.gov/Feature/15531 (read 2026-12-26; centre values from the Feature page geometry table) |
| Cross-check | A Nature Communications figure centre for a Vinalia overview view is "20° 11′ N and 117° 34′ W" (= 242.43° E) — a view centre, not the gazetteer centre; consistent within ~0.5°. | https://www.nature.com/articles/s41467-020-15973-8 |
| Occator crater (context) | Diameter 92 km, depth ~4 km; east crater-floor faculae are the Vinalia Faculae. | https://pmc.ncbi.nlm.nih.gov/articles/PMC9502714 (Introduction) |

Derivation note for the square location (to be executed in Phase 1/3,
not done here): register the PIA21925 mosaic footprint onto the DLR
Occator DTM/mosaic grid, then locate the straight-edged patch the
2020 paper's Fig. 1 marks; report centre and extent with the
registration residual as the uncertainty.

## (b) GRaND BGO energy calibration and effective area

| Item | Value | Source |
|---|---|---|
| Gain-corrected (L1B) channel energy | **E = 8.9 keV × channel number, zero offset** (corrected channels 0–1023 ⇒ 0–9.10 MeV). Each time-series spectrum is gain-corrected onto this scale before accumulation. | Yamashita & Prettyman, GRaND BGO Data Processing v4.1 (2015-03-24), §3: https://sbnarchive.psi.edu/pds3/dawn/grand/DWNCGRD_1B_v3/DOCUMENT/BGO_DATA_PROCESSING/GRD_L1B_BGO_DATA_PROCESSING_V4_1.HTM |
| Calibration peaks used | 0.478, 0.511, 2.211, 4.438, 6.129 MeV (centroids tracked per spectrum; regression of centroid channel vs energy). Residuals within −0.2% (4.4 MeV) to +0.5% (6.1 MeV) at Vesta LAMO after correction; peak widths reduced 31% at 4.4 MeV, 18% at 6.1 MeV. | Same BGO processing document, §§2–3 and Results |
| Gain drift | GRaND BGO gain fell ~10% between launch and Vesta Transfer to Ceres (un-corrected spectra). | Same document, Results/Fig. 10 |
| BGO sensor | Bismuth germanate crystal 7.6 × 7.6 × 5.08 cm (~300 cm³); sensitive to ~10 MeV (Table 5: 0–10 MeV, 10-bit ADC of 12-bit); pulse-height resolution ~10% FWHM at 662 keV at room temperature (10.5% in SIS Table 5). CAT9 = single BGO pulse, 1024-channel histogram. | GRaND SIS R2.6 Table 5 and §3: https://sbnarchive.psi.edu/pds3/dawn/grand/DWNCGRD_1B_v3/DOCUMENT/SIS/DAWN_GRAND_SIS_R2_6.HTM ; instrument catalog: https://sbnarchive.psi.edu/pds3/dawn/grand/DWNCGRD_1B_v3/CATALOG/grand_instrument.cat |
| Effective area / efficiency vs energy | **Not confirmed as a published curve.** No effective-area-vs-energy table was found in Prettyman et al. 2011 (Space Sci. Rev. 163:59–99, doi:10.1007/s11214-011-9862-0, abstract page opened), the PDS BGO processing document, the SIS, or the instrument catalog. The instrument is characterised by a Monte-Carlo response function (counts per unit fluence vs energy/direction) used inside the team's spectral fitting, not a single "effective area" number. Therefore gamma limits in this study are given in **counts/s at 385 km** unless a response function is obtained. | https://link.springer.com/article/10.1007/s11214-011-9862-0 ; BGO/SIS URLs above |
| Prettyman et al. 2017 supplement (Science 356:eaah6765) | The Science paper was opened at abstract level (https://pubmed.ncbi.nlm.nih.gov/27980087); its supplementary calibration text was **not** opened in this session, so no supplement number is quoted. The 8.9 keV/channel L1B scale above is from the PDS processing document and applies to the archived Ceres L1B product used here. | — |
| Spatial resolution scale | ~1.5 × orbital altitude (e.g. ~300 km at Vesta 210 km altitude) — point-source localisation is statistical only (plan §3.10 template fit). | grand_instrument.cat (above) |

Caution: the un-corrected (L1A) channel scale is **not** 8.9 keV/ch;
flux must use the gain-corrected L1B spectra. The last channel
(1023) of raw histograms is overflow and is replaced in processing.

## (c) Ceres radio brightness temperature, 0.8–3 GHz and nearest measured wavelengths

No direct measurement at 0.887–1.656 GHz of Ceres' disk brightness
temperature was found in the opened sources. Nearest measured values:

| Wavelength / frequency | Disk-averaged T_b | Source |
|---|---|---|
| ~1.1 mm / 265 GHz (ALMA, 2017 epochs, reliable Cycles 4–5) | **170–180 K** (per-epoch 163–181 K; light-curve amplitude ~4%) | Li et al. 2020, AJ 159:215, doi:10.3847/1538-3881/ab8305: https://iopscience.iop.org/article/10.3847/1538-3881/ab8305 |
| 235 GHz (SMA, 2009) | **186.1 ± 6 K** (whole dataset mean; flux 3.30 ± 0.02 Jy at 235.15 GHz) | Moullet et al. 2010, A&A 517:A26: https://www.aanda.org/articles/aa/full_html/2010/08/aa14792-10/aa14792-10.html |
| 3.33 mm / 90 GHz | **137 ± 25 K** | Ulich et al. 1976, Icarus 27:183 (abstract): https://ui.adsabs.harvard.edu/abs/1976Icar...27..183U |
| 3.3 mm–20 cm spectrum | T_b decreases from mm to dm wavelengths (dielectric effect); the 1988 measurements span 3.3 mm to 20 cm (20 cm = 1.5 GHz, inside the RACS-mid/VAST range) but the per-wavelength values were **not** opened here — OSTI record only. **Not confirmed numerically.** | Webster et al. 1988, AJ 95:1263, doi:10.1086/114722: https://www.osti.gov/biblio/7222392 ; trend summarised in Li et al. 2020 §1 |
| 6 cm and 2 cm (context, Pallas/Vesta/Hygiea) | Brightness temperatures "much lower" than blackbody at 2 and 6 cm for the large asteroids (methodological analogue only; not Ceres values). | https://inis.iaea.org/records/4zts-7st46 |

Usable modelling value carried forward: T_b ≈ 180 K at ~1 mm is
measured; at 0.9–1.7 GHz (18–34 cm) the true disk T_b is expected to
be lower (order 100 K class, dielectric fall-off) but is **not
confirmed** by an opened measurement. The radio thermal subtraction
(plan Phase 5G) must state the adopted T_b and frequency trend
explicitly; 180 K is an upper-bound thermal model, not a measurement
at centimetre wavelengths.

## (d) RACS and VAST band parameters

| Survey | Centre freq. | Bandwidth | Band edges (centre ± BW/2) | Typical rms | Beam (FWHM) |
|---|---|---|---|---|---|
| RACS-low (low1/low2; low3 shifted) | 887.5 MHz (low3: 943.5 MHz) | 288 MHz | 743.5–1031.5 MHz | ~0.25 mJy/beam (median field rms, first release) | ~15 arcsec (range 15–25 across declination) |
| RACS-mid | 1367.5 MHz | 144 MHz | 1295.5–1439.5 MHz | ~0.2 mJy/beam | ~10 arcsec |
| RACS-high | 1655.5 MHz | ~200 MHz (plan uses 288 MHz fallback only if header lacks B; header value governs) | ~1555.5–1755.5 MHz at 200 MHz | ~0.2 mJy/beam | ~8 arcsec |
| VAST (full survey from Dec 2022; Phase I pilot Aug 2019–Aug 2020) | 888 MHz | 288 MHz (same ASKAP low band) | 744–1032 MHz | typical rms 0.24 mJy/beam (Data Release 1, 2945 images, Jun 2023–May 2025) | ~15 arcsec class (low-band ASKAP); per-image header governs |

Sources: RACS survey parameters table, https://research.csiro.au/racs/home/survey ;
VAST survey page, https://vast-survey.org/Survey ; VAST DR1,
https://www.cambridge.org/core/journals/publications-of-the-astronomical-society-of-australia/article/askap-variables-and-slow-transients-vast-extragalactic-survey-data-release-1/ADD22F4548783DE344ED8F5C19642418 .
Integration per RACS tile: 15 min. Per-snapshot rms and beam must be
measured on the cutout (plan §3.11), not taken from these medians.

## (e) Dawn FC2 clear filter (F1) and L1B radiance

| Item | Value | Source |
|---|---|---|
| F1 passband | Broadband clear, sensitive 400–1100 nm, peaking ~700 nm (instrument catalog). Calibration table: λ_cen = **735 nm**, FWHM = **371 nm**, λ_eff = **732 nm** (the FWHM is nominal only — the profile is not rectangular; see below). | FC2 instrument catalog: https://sbnarchive.psi.edu/pds3/dawn/fc/DWNVFC2_2/CATALOG/FC2_INSTRUMENT.CAT ; calibration pipeline Table (DA-FC-MPAE-RP-272): https://sbnarchive.psi.edu/pds3/dawn/fc/DWNCLFC2_1B/DOCUMENT/CALIB_PIPELINE/DA-FC-MPAE-RP-272_2_B.HTM |
| L1B radiance unit, colour filters F2–F8 | **W m⁻² nm⁻¹ sr⁻¹** | FC2 instrument catalog, "Measured Parameters"; Schröder et al. 2014 (arXiv:1701.09027) Eq. for L_i |
| L1B radiance unit, clear filter F1 (special case) | **Use as W m⁻² nm⁻¹ sr⁻¹ (band average), although the label and catalog say W m⁻² sr⁻¹.** Checked 2026-12-26 on Haulani HAMO frames with incidence under 40° (6 frames per filter, frame medians): F1 0.00176, F2 0.00280, F3 0.00177, F8 0.00244. Read per nm, F1 gives I/F 0.037, in line with 0.041, 0.038 and 0.034 for F2, F3 and F8. Read as band-integrated it gives 0.0001, which is impossible for Ceres. Band power = value × 371 nm; a lamp whose spectrum differs from sunlight can be off by about 2×. | Label `UNIT` of the F1 IMG files; FC2 catalog; Schröder et al. 2017 §4.6.1: https://arxiv.org/html/1701.09014v1 ; own check with approximate solar irradiances 1.30, 1.86, 1.27, 1.98 W m⁻² nm⁻¹ at 1 AU |
| Responsivity factor R (extended source) | F1: 5.12×10⁴ DN s⁻¹ per (W m⁻² sr⁻¹); F2: 1.84×10⁶; F3: 3.76×10⁶ (per W m⁻² nm⁻¹ sr⁻¹). In-flight correction factors c¹=1.11, c²⁻⁷=1.10 (lab calibration ~10% low). | DA-FC-MPAE-RP-272 Table; Schröder et al. 2017 §4.6.2 |
| Pixel IFOV | **93.3 µrad/pixel** (catalog optics table; measured 93.242×93.184 µrad in calibration table); Ω_px = 8.69×10⁻⁹ sr/pixel. FOV 5.46°×5.46°, 1024×1024 active pixels, 14 µm pixels, 150 mm focal length, f/8. | FC2 catalog; Schröder et al. 2017 §4.6 |
| PSF size | FWHM **1.0–1.6 pixels** depending on filter (calibration text); 80%-encircled-energy diameter at image centre: F1 **1.4 px**, F2 0.9, F3 1.2, F4 1.0, F5 1.2, F6 0.9, F7 1.1, F8 2.2 px. (80% EE diameter ≠ FWHM; do not conflate.) | Schröder et al. 2017, Introduction and §4.6.2: https://arxiv.org/html/1701.09014v1 |
| Noise per pixel | Read noise **1.14 ± 0.05 DN** (includes 0.5 DN digitisation); gain 17.7 ± 0.3 e⁻/DN at 220 K ⇒ photon noise σ_s = √(s̄/17.7) DN for mean signal s̄ DN. Dark floor 0.05–0.06 DN/s at operating temperature (negligible for ms–100 ms surface exposures). | Schröder et al. 2017, Introduction and §§4.2–4.3 |
| Other calibration facts used by lookalikes | Electronic-shutter (readout) smear over the 1.32 ms frame transfer must be removed (matters for short F1 exposures); in-field stray light is considerable in narrow-band filters but negligible in F1 (I¹=0 assumed); FC1 (not FC2) has residual charge; lossy compression at ratio ~1.8 ≈ ≤1 DN artefacts, higher ratios smooth photon noise. | Schröder et al. 2017 §§4.4–4.6, 6; FC2 catalog, Data Compression |

## (f) Dawn VIR infrared L1B

| Item | Value | Source |
|---|---|---|
| Channels | VIS 0.25–1.0 µm (SIS) / 0.25–1.05 µm (instrument paper counts); IR 0.95–5.0 µm (SIS) / 1.0–5.1 µm (other papers). Use SIS ranges for PDS products; label keywords govern per file. | VIR SIS v1.13 §2: https://sbnarchive.psi.edu/pds3/dawn/vir/DWNC7VIR_V1B/DOCUMENT/SIS/DAWN_VIR_SIS_V1_13.PDF ; VIR instrument catalog: https://sbnarchive.psi.edu/pds3/dawn/vir/DWNC7VIR_V1B/CATALOG/VIR_INST.CAT |
| Spectral sampling | VIS **1.8 nm/band**, IR **9.8 nm/band** (nominal, unbinned). Binned modes multiply by 3 (low spectral resolution ⇒ 144 bands). | De Sanctis et al. 2011 via Scarica thesis Ch. 2: https://arxiv.org/pdf/2107.05452 (also PMC review: https://pmc.ncbi.nlm.nih.gov/articles/PMC7823631 "VIS ~2 nm, IR ~10 nm") |
| IFOV / FOV | **250 µrad/pixel** IFOV; FOV 64×64 mrad (256 samples × 250 µrad). At LAMO (~375 km altitude) one IR pixel ≈ 94 m on the ground along-track (geometry-dependent). | Same thesis Ch. 2 (De Sanctis et al. 2011 instrument description) |
| Cube layout | Each focal plane: **432 spectral bands × 256 slit samples** full frame (432×256). Modes: full-slit (12/3/4/1 sub-frames by spatial ×4 and spectral ×3 binning), quarter-slit, summing ×4, averaging ×4. PDS "qube" = (samples × lines × bands) with detached ISIS-style label; IR and VIS are separate data sets/files. | VIR SIS §§2.4, 3.1, 6.1 |
| L1B (RDR) unit | **Spectral radiance, W m⁻² µm⁻¹ sr⁻¹** (per micron, **not** per nm). Pipeline: defective-pixel ID → saturation check → dark subtraction → spectral calibration → flat-field → radiometric calibration (ITF). | VIR SIS §2.5 (radiometric calibration) and §3.3.2; VIR_INST.CAT |
| Thermal emission removed? | **No.** The L1B pipeline ends at radiometric calibration to radiance; no step separates reflected sunlight from thermal emission. At λ ≳ 3 µm on Ceres' dayside the measured radiance is reflected + thermal (thermal dominates near 5 µm at noon); separating them is the analyst's job (e.g. brightness-temperature modelling in plan §3.9). Known issue: ITF v1 nulled 2.534–3.272 µm; ITF v2 restored it; Vesta HAMO-1 (VSH) 3 µm region still omitted (cold-trap contamination). | VIR SIS §3.3.2, note after pipeline steps |
| Noise near 5 µm | **Not confirmed numerically.** No NEΔL/SNR-vs-wavelength value near 5 µm was found in the opened SIS/catalog text. The plan's heat pipeline must measure per-cube noise from the data (MAD of residuals) rather than cite a handbook number. Summing/averaging ×4 modes exist precisely to improve SNR in poor conditions. | VIR SIS §2.4 (modes); absence noted here |

## Not found (explicit)

1. Occator square coordinates/size (a) — derive from PIA21925 registration.
2. GRaND BGO effective-area-vs-energy curve (b) — use counts/s at 385 km.
3. Ceres T_b at 0.9–1.7 GHz as a direct measurement (c) — nearest are mm-wave values; cm-wave trend is qualitative in opened sources.
4. VIR noise near 5 µm (f) — measure from cubes.
5. Prettyman et al. 2017 Science supplement numbers (b) — supplement not opened.

# Radio data at Ceres without an account

Checked 2026-12-26 from `ubuntu-shared` (and the PC for VizieR). The question: without a CASDA login, 10 of the 11 RACS/VAST snapshots in plan 5G have no limit (only SB51199 has the anonymous VAST DR1 catalogue route in `src/radio.py`). Are there other public, anonymous, single-epoch radio images or catalogues taken while Ceres was in the field?

Rules used: no accounts; no mosaics that combine observations from different dates; snapshot = an image (or per-epoch catalogue) whose sky area contained Ceres at the observation time, from JPL Horizons (`COMMAND='1;'`, geocentre `500@399`). Blindness: for Ceres only the snapshot list is made. No flux, image pixel or catalogue entry at Ceres' position was read. Measurements at Ceres are behind `--open-main` in `src/radio_public.py`.

## Sources tried

| Source | Request | Response | Usable |
|---|---|---|---|
| NRAO VLASS Quick Look, `https://vlass-dl.nrao.edu/vlass/quicklook/` (also `/vlass/`, `archive-new.nrao.edu/vlass/quicklook/`) | GET | HTTP 404 (19-byte body) on every path | no |
| CADC VLASS mirror, old host `ws.cadc-ccda.hia-iha.nrc.ca` | GET `/argus/availability` | host does not resolve (DNS) | no |
| CADC VLASS mirror, current host `ws.cadc-ccda.hia-iha.nrc-cnrc.gc.ca` (found in `https://www.canfar.net/reg/resource-caps`) | TAP `argus/sync`, ADQL on `ivoa.ObsCore` and `caom2.*` | 200. 122,703 Quick Look images (calibration level 2), epochs 1.1 to 4.1, from 2017-09-07; CADC time bounds end 2025-11-23, header dates of the untimed epoch 4.1 images reach at least 2025-12-16. 7,727 images have no time bounds (7,323 of them in epoch 4.1). Also 33,496 level-3 single-epoch images (epochs 1.2 to 3.2, made from the same observations, so no extra dates; not used) | **yes** |
| CADC SODA cutouts | GET `https://cadc-west-01.canfar.net/raven/files/nrao:VLASS/<file>?CIRCLE=ra dec r` | 200, redirect to `ws-cadc.canfar.net/minoc`, FITS cutout, no login. Same for the `rms` noise images. Headers carry DATE-OBS, DATE-END, BMAJ, the 2.07 GHz band | **yes** |
| CIRADA cutout service, `http://cutouts.cirada.ca/` | GET root and `get_cutout` | no connection within 25 s (tried 3 times) | no |
| CASDA (RACS, VAST images) | (plan: anonymous download gives HTTP 401; not retested) | VAST DR1 per-observation component tables are anonymous through CASDA TAP and are already used by `radio.py catalogue` | catalogue only, SB51199 |
| AWS open data `s3://askap-odp/racs-low1/` (registry page `/askap/`) | anonymous S3 list and range reads | 200. `image-cubes/RACS-DR1_<field>A.fits` (about 760 MB each) are SWarp weighted mosaics of neighbouring tiles (header `SOFTNAME='SWarp'`, `COMBINET='WEIGHTED'`, 25" beam); `catalogues/` are the RACS-low DR1 catalogues made from those mosaics | no (mixes dates) |
| AWS open data, other radio sets | registry page | `lofar-elais-n1` (one deep field, visibilities) and `meerkat-eso137-006` (one galaxy) | no (Ceres never there) |
| CSIRO Data Access Portal, collection 60982 "time-domain catalogue at 1367.5 MHz for RACS-mid" | `https://data.csiro.au/dap/ws/v2/collections/60982/data` then the file link | 200 (presigned S3 GET; HEAD gives 403). `RACS-mid_time_domain_components.fits`, 1.82 GB, 5,535,496 PyBDSF components from tile images "without additional mosaicking or convolution", one row per epoch, SBIDs 20147 to 41554 (1,581 observations) | **yes, catalogue route**: covers Ceres snapshot 2 (SB21383, 3,933 components) |
| CSIRO DAP collections 60981 (RACS-mid DR2) and 78906 (RACS-low3 and mid1 unscaled catalogues) | same API | 60981: mosaics, no files listed in DAP; 78906: all-sky catalogues and noise maps (whether per epoch was not checked; no Ceres snapshot at 943.5 MHz) | no |
| Data Central, `https://datacentral.org.au/` | GET home and `/services/` | 200; the home page lists RACS low1 and low3 DR1 (schema pages not opened; RACS-low DR1 catalogues come from mosaics) | no |
| VizieR | CDS TAP `tapvizier.cds.unistra.fr` timed out from the server and the PC; CfA mirror `vizier.cfa.harvard.edu` answered | RACS-low DR1 (`J/other/PASA/38.58`), RACS-mid (`J/other/PASA/41.3`), RACS-low3 (`J/other/PASA/43.89`): source tables from mosaics, each source tagged with the SBID and start time of its nearest tile. No VAST per-epoch tables found | no (fluxes from mosaics) |
| LOFAR LoTSS DR2, `https://lofar-surveys.org/dr2_release.html` | GET | 200; only per-field mosaics (`public/DR2/mosaics/P*/mosaic-blanked.fits`), which combine neighbouring pointings | no |
| LOFAR LoTSS DR3 individual fields, `https://lofar-surveys.org/dr3_fields.html` | GET, then HTTP range reads of `public/DR3/fields/<field>/image_full_ampphase_di_m.NS.app.restored.fits` (1.58 GB each) | 200 and 206; 2,550 single-pointing images at 144 MHz, 6" beam; header `DATE-OBS` gives the date only (no time; tracks are about 8 h) | access yes; one Ceres snapshot, dropped (below) |
| ASTRON VO TAP `https://vo.astron.nl/tap/sync` (Apertif) | ADQL | 200; `apertif_dr2.continuum_images` holds 36 images at dec +52 to +54, 75 degrees or more from Ceres in 2019-06 to 2022-02. Ceres was at dec -27 to -19 during the Apertif imaging survey (2019-07 to 2020-02), south of its fields | no (Ceres never there) |
| MeerKAT MGCLS DR1, `https://archive-gw-1.kat.ac.za/public/repository/10.48479/7epd-w356/index.html` | GET | 200, but the file browser needs JavaScript; S3 list requests gave 404. Pointings from VizieR `J/A+A/657/A56/table1` (115 fields). Closest approach of Ceres to any pointing in 2018-06-01 to 2019-07-31 (assumed observing span, not checked): 22.8 degrees | no (Ceres never there) |
| Other MeerKAT products (SARAO archive, SMGPS, MIGHTEE) | not requested | archive needs an account; SMGPS and MIGHTEE releases are mosaics | no |
| TGSS ADR1, `https://tgssadr.strw.leidenuniv.nl/doku.php` | GET | 200; image archive is 5,336 mosaics of 5 x 5 degrees and cutouts of them | no (mixes dates) |
| NVSS | `https://www.cv.nrao.edu/nvss/postage.shtml` | 404 (SkyView still serves NVSS, 200, but NVSS images are mosaics of snapshots from different dates) | no |
| FIRST | `https://sundog.stsci.edu/` | 503; FIRST images are co-adds of many pointings | no |

## Ceres snapshots

### VLASS Quick Look (2–4 GHz, about 2.5" beam)

`radio_public.py vlass-search`: every Quick Look image whose polygon contains Ceres' geocentric position at the middle of the image's time window, then one image per group of overlapping images of one epoch (they share the same visibilities). Window = CADC time bounds (26 to 46 min here), or DATE-OBS to DATE-END from the header for images CADC gives no times. Searched 2017-09-01 to 2026-01-01. File: `results/radio_vlass_snapshots.csv`.

| # | Epoch | Image | Mid (UTC) | Window | Distance (AU) | From image centre | From image edge | Motion in window | VLA parallax | Thermal model at 180 K |
|---|---|---|---|---|---|---|---|---|---|---|
| V1 | 2.1 | VLASS2.1.T04t34.J222404-243000 | 2020-10-25 01:59 | 30.7 min | 2.405 | 0.50° | 4.6′ | 5.7″ | 3.2″ | 0.27 mJy |
| V2 | 2.2 | VLASS2.2.T15t06.J042818+163000 | 2021-11-12 11:16 | 32.2 min | 1.803 | 0.12° | 23.9′ | 17.1″ | 3.4″ | 0.48 mJy |
| V3 | 4.1 | VLASS4.1.T08t02.J005009-103000 | 2025-10-09 08:16 | 36.6 min | 1.966 | 0.51° | 2.2′ | 20.3″ | 3.4″ | 0.40 mJy |
| V4 | 4.1 | VLASS4.1.T09t01.J003013-073000 | 2025-12-14 03:40 | 28.9 min (header times) | 2.538 | 0.43° | 7.3′ | 10.6″ | 2.5″ | 0.24 mJy |

Frequency 3.0 GHz, band 2.07 GHz in the image header. The edge distance is to the edge of the 1 x 1 degree image, not of the survey: VLASS is observed on the fly, so sensitivity does not fall towards image edges (control sensitivities below). Pallas never fell in a VLASS image in time.

### LoTSS DR3 (144 MHz, 6" beam)

182 DR3 fields came within 2.5 degrees of Ceres on some day between 2014-05 and 2025-06; their header dates were read. One was observed on a day Ceres was in it: **P144+22 on 2017-12-14, Ceres 2.25 to 2.33 degrees from the pointing centre over that day, 1.91 AU**. At that offset the primary beam gain is about 0.40 (Gaussian with FWHM 3.96 degrees at 144 MHz, an assumption, not read from LOFAR documents), below the plan's half-sensitivity cut, so it is dropped. It would also need the observing hours (header gives the date only), and Ceres moved 0.10 degree per day, about 2′ (20 beams) in an 8 h track. No measurement route was built for LoTSS.

### RACS-mid1 per-epoch catalogue

Covers Ceres snapshot 2 of plan 5G (SB21383, RACS_2327-14, 2021-01-16 08:11, 1367.5 MHz, 3.47 AU, 0.94 degree from the field centre). Snapshots 8 and 9 (RACS-mid2, 2024) are not in it.

## Controls measured

### VLASS (`radio_public.py vlass-measure`, `results/radio_vlass_measured.csv`)

Plan 3.11 rules on SODA cutouts of radius 0.11 degree: peak within one beam (BMAJ) of the VLA topocentric track over the window, rms = 1.4826 × MAD in a 2–6′ annulus, sensitivity = noise-map median at the image centre over that at the position (drop below 0.5), reference epochs = every other image of the position that does not share the snapshot's data, measured at the fixed mid position. Chance rate = fraction of 200 copies of the track shifted 1.5–5′ whose peak reaches 5 × rms. Expected peak = disk at 200 K reduced for a disk larger than the beam (only to rank controls).

| Body | Epoch | Mid (UTC) | Distance (AU) | Sensitivity | Peak (mJy) | rms (mJy) | SNR | Offset (″) | Beam (″) | Expected SNR | Reference epochs, max SNR | Chance ≥ 5σ |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Saturn | 1.2 | 2019-07-02 06:54 | 9.04 | 0.74 | 7.23 | 0.175 | 41.4 | 2.4 | 2.42 | 33.5 | 2, 2.7 | 0.000 |
| Saturn | 4.1 | 2025-09-09 07:40 | 8.57 | 0.77 | 8.54 | 0.187 | 45.7 | 2.6 | 2.77 | 41.0 | 3, 3.2 | 0.000 |
| Saturn | 4.1 | 2025-10-06 05:23 | 8.58 | 0.70 | 6.75 | 0.171 | 39.4 | 2.4 | 2.75 | 44.2 | 3, 1.4 | 0.010 |
| Saturn | 4.1 | 2025-12-16 04:12 | 9.46 | 0.73 | 11.92 | 0.155 | 76.7 | 3.3 | 3.85 | 92.9 | 3, 2.4 | 0.000 |
| Mars | 1.1 | 2018-01-01 14:30 | 1.95 | 1.01 | 5.92 | 0.138 | 43.0 | 0.3 | 3.88 | 67.3 | 3, 1.9 | 0.023 |
| Mars | 1.2 | 2019-03-24 21:40 | 1.96 | 1.02 | 3.79 | 0.153 | 24.8 | 0.2 | 2.90 | 40.9 | 4, 2.7 | 0.000 |
| Mars | 1.2 | 2019-04-05 20:02 | 2.06 | 0.96 | 4.08 | 0.131 | 31.3 | 0.5 | 2.96 | 47.9 | 2, 2.4 | 0.010 |
| Mars | 2.1 | 2020-08-17 11:45 | 0.56 | 0.77 | 10.73 | 0.168 | 63.7 | 2.9 | 3.21 | 60.4 | 3, 1.9 | 0.000 |
| Uranus | 1.1 | 2017-10-25 08:57 | 18.92 | 0.80 | 7.33 | 0.155 | 47.4 | 0.4 | 2.83 | 33.4 | 3, 2.5 | 0.005 |
| Uranus | 2.1 | 2020-08-01 10:38 | 19.78 | 0.91 | 7.56 | 0.152 | 49.8 | 0.5 | 2.71 | 31.2 | 3, 2.5 | 0.000 |
| Uranus | 3.1 | 2023-01-31 23:17 | 19.59 | 0.94 | 7.88 | 0.121 | 65.4 | 0.4 | 2.59 | 37.3 | 3, 2.5 | 0.000 |
| Uranus | 3.2 | 2024-06-28 15:18 | 20.33 | 1.14 | 6.71 | 0.122 | 55.2 | 0.3 | 2.32 | 31.1 | 2, 2.5 | 0.000 |
| Neptune | 2.1 | 2020-08-07 13:11 | 29.09 | 0.73 | 4.59 | 0.225 | 20.4 | 0.4 | 5.53 | 21.2 | 3, 2.3 | 0.030 |
| Neptune | 3.1 | 2023-01-22 21:58 | 30.53 | 0.95 | 3.75 | 0.143 | 26.1 | 0.2 | 2.87 | 22.2 | 2, 2.6 | 0.005 |
| Neptune | 4.1 | 2025-09-09 08:35 | 28.91 | 1.21 | 4.02 | 0.179 | 22.5 | 0.2 | 2.70 | 18.0 | 3, 2.0 | 0.000 |
| Vesta | 1.1 | 2018-01-01 17:08 | 2.73 | 0.94 | 0.37 | 0.139 | 2.7 | 2.4 | 3.52 | 0.5 | 3, 1.9 | 0.000 |
| Vesta | 2.2 | 2022-02-05 17:05 | 2.91 | 0.99 | 0.42 | 0.138 | 3.0 | 1.2 | 2.79 | 0.5 | 2, 1.7 | 0.000 |
| Vesta | 3.1 | 2023-03-19 20:25 | 3.40 | 1.06 | 0.29 | 0.152 | 1.9 | 2.5 | 2.54 | 0.3 | 3, 1.3 | 0.000 |
| Hygiea | 1.2 | 2019-06-07 15:34 | 4.33 | 1.12 | 0.46 | 0.135 | 3.4 | 1.6 | 2.92 | 0.1 | 2, 1.2 | 0.000 |

- **Positive controls:** all 15 planet snapshots found at 20 to 77σ within one beam of the track (Saturn 4/4, Mars 4/4, Uranus 4/4, Neptune 3/3). The plan 3.11 gate (the two strongest Saturn and two strongest Mars snapshots at ≥ 10σ, at least 3 of 4) passes 4 of 4. Measured peaks are 0.6 to 1.8 times the 200 K disk estimate.
- **Placebos:** Vesta 3 and Hygiea 1 snapshots, none at ≥ 5σ (highest 3.4σ, Hygiea, 124 min window). Their thermal glow is expected at 0.1 to 0.5σ, so these test the false-alarm side only.
- **Reference epochs:** 52 measurements at the bodies' fixed mid positions in other epochs; highest 3.2σ (one, a Saturn field), none at ≥ 5σ. The Tier A rule "< 3σ in every reference epoch" would have been failed by chance once in 52.
- **rms at control positions:** median 0.152 mJy/beam (0.121 to 0.225).

### RACS-mid1 per-epoch catalogue (`radio_public.py racsmid`, `results/radio_racsmid_controls.csv`)

Found = a component within one PSF major axis of the track; noise = median component noise within 15′.

| Body | SBID | Date | Distance (AU) | Peak (mJy) | Noise (mJy) | SNR | Expected SNR at 200 K |
|---|---|---|---|---|---|---|---|
| Saturn | 22487 | 2021-02-06 | 10.94 | 18.37 | 0.206 | 89.3 | 62.7 |
| Mars | 20701 | 2021-01-02 | 0.91 | 10.67 | 0.424 | 25.2 | 28.8 |
| Mars | 20769 | 2021-01-03 | 0.92 | 8.16 | 0.258 | 31.6 | 42.5 |
| Pallas | 21446, 29578 | 2021 | 4.28, 2.44 | none | 0.21, 0.23 | | 0.0, 0.1 |
| Hygiea | 21410, 40928 | 2021, 2022 | 2.26, 1.88 | none | 0.23, 0.18 | | 0.1 |

3 of 3 planet snapshots found; 0 of 4 placebos have a component on their track. The catalogue route can only give a limit from completeness (the flux at which the catalogue holds 90% of sources known from other epochs). Other epochs overlap a tile only near its edge: at 1.07 degree from a field centre (Pallas SB21446) there were no such sources at all, at 1.5 to 1.6 degree only 4 to 31 per bin. For Ceres snapshot 2, at 0.94 degree, a completeness limit may therefore not be measurable; this is checked only after the freeze.

## What the pre-registration must say

- **VLASS as a third radio route** (`radio_public.py`), with the rules above. Positions for measurement are VLA topocentric (`CENTER='-5@399'`): Ceres' parallax is 2.5 to 3.4″, about one VLASS beam, so geocentric positions would put the aperture partly off the source. Snapshot finding stays geocentric, as in 3.11.
- **Ceres' own glow is not a usable positive control in VLASS.** At 180 K the model gives 0.24 to 0.48 mJy at 1.80 to 2.54 AU; at the median control rms of 0.152 mJy that is 1.6 to 3.1σ. The plan's 0.6 mJy at 1.6 AU does not occur in these four snapshots (closest 1.80 AU). Record the measured SNR after the freeze as a descriptive number only.
- **Expected VLASS limits (projection, not measured at Ceres):** with 5 × 0.152 mJy = 0.76 mJy, divided by 0.85 for the Quick Look flux scale (0.89 mJy), minus the thermal model, over the 2.07 GHz band, EIRP limits would be about 2.1 × 10⁴ W (V1), 7.9 × 10³ W (V2), 1.1 × 10⁴ W (V3) and 2.5 × 10⁴ W (V4), similar to the RACS projections, over 2 to 4 GHz instead of about 1 GHz.
- **RACS-mid1 per-epoch catalogue** gives a weaker, catalogue-only check of snapshot 2 (detection or a completeness limit), like the existing VAST DR1 route. It must be labelled as a separate method.
- **LoTSS DR3:** one field (P144+22, 2017-12-14) contained Ceres but at about 0.40 of peak sensitivity; dropped by the half-sensitivity rule. No other public anonymous single-epoch survey contained Ceres in this check.
- **Re-run `vlass-search` at execution:** epoch 4.2 is not yet at CADC, and 7,722 epoch images lack CADC time bounds; the search fills those from headers only for images a body comes within 1 degree of (114 here).
- **VLASS Quick Look flux scale.** Published figures, all for epoch 1 Quick Look images: peak brightness about 15% low and integrated flux about 10% low, with about 8% scatter, from more than 50 VLA calibrators (Lacy et al. 2019, as quoted in Gordon et al. 2021, arXiv:2102.11753, sec. 3.2); Gordon et al.'s own fit to TGSS, WENSS, SUMSS and FIRST gives S_VLASS = 0.87 × S_3GHz (sec. 3.2.2), and they call fluxes below 3 mJy/beam often unreliable. A search snippet of VLASS Memo 13 (Lacy et al.) gives peak about 15% low for epoch 1.1 and about 8% low for 1.2; the memo itself returned 404 (`library.nrao.edu`, as all NRAO web pages tried today) and was not read. No figure for epochs 2.1 to 4.1 was found. `vlass-measure` therefore divides the 5 × rms limit by 0.85 (peak, the quantity measured here) for every epoch and writes `s_lim_raw_mjy`, `s_lim_mjy` (corrected) and `eirp_lim_w` (from the corrected value). This replaces the 0.8 of pre-registration Open A12. Our limits (about 0.8 mJy) lie below the 3 mJy where Gordon et al. trust Quick Look fluxes, so the scale at these levels is not established; the planet controls (measured peak 0.6 to 1.8 times a rough 200 K model) do not constrain it either. Ceres limits are written only when the plan 3.11 planet gate passes.

## Bug found on the way

Horizons returns TLIST results in time order, not request order. In `radio_public.py` the first VLASS search sent overlapping image windows unsorted and mixed up start, middle and end positions (a Mars control was then missed). `exact()` now sorts and maps back. `radio.py search` builds its list the same way; its 82 rows in `results/radio_snapshots.csv` were checked against fresh Horizons positions at their own mid times and all agree within 5″ (its windows do not overlap), so the 11 Ceres snapshots of plan 5G are not affected.

## Commands

```
.venv/bin/python src/radio_public.py vlass-search
.venv/bin/python src/radio_public.py vlass-measure                  # controls
.venv/bin/python src/radio_public.py vlass-measure --open-main      # after the freeze
curl -L -o /tmp/racs_mid_td.fits https://data.csiro.au/dap/ws/v2/collections/60982/data/67386675
.venv/bin/python src/radio_public.py racsmid --table /tmp/racs_mid_td.fits [--open-main]
```

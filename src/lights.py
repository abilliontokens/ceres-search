"""Night-side lights: find point sources in Framing Camera frames beyond the terminator (plan 3.8).

Work is in raw detector geometry. ISIS gives every pixel its latitude, longitude, incidence and emission
(phocube on the 482 x 482 x 446 km ellipsoid). Night pixels have incidence > 100 deg and emission < 80 deg and lie at
least 20 px from the limb. A source is a local maximum at least 5 sigma above the 9 x 9 median whose
Gaussian FWHM is 0.8 to 3.0 px and whose centre holds at most 70% of the 3 x 3 sum (sharper is a cosmic
ray). Long night exposures are smeared by the spacecraft's motion: the smear over the exposure is measured
from the pointing one exposure later, and when it reaches 2 px a lamp must instead be a matched-filter peak
whose light runs along the whole smear track (a compact spot there is a cosmic ray). Pixels that exceed 5 sigma
at the same detector position in 3 or more practice frames are hot and are dropped. Fake lamps of in-band power
P (W into 2 pi sr), drawn with each filter's optical PSF, measure the recall.

Each source also gets its ground point on the HAMO DTM (lat_dtm, lon_dtm): the line of sight through the
ellipsoid point is traced to the terrain. The ellipsoid point is off by h x tan(emission), kilometres at night
emission angles, so repeats in different frames must be matched on the DTM point.

Closed until the freeze: the Ahuna region and box, and the whole Occator crater box (lat 15..25, lon 235..245).
The main run processes every night frame; practice frames keep their label and are counted separately.

Usage (on the server):
    python src/lights.py run                 # practice frames: process, then report
    python src/lights.py run --open-main     # every night frame (after the freeze), then report
    python src/lights.py report [--open-main]
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import tempfile
from datetime import datetime, timedelta
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor, as_completed
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import ndimage, signal
from scipy.optimize import least_squares
from scipy.special import erf

from diskguard import wait_for_memory
from fetch import BASE, download, volume_md5
from frames import AHUNA_LATLON, AREAS, REGION_KM, hash_mod, select_night
from isis import isis, read_cube
from limits import limit
from pds import DATA, R_KM, ROOT, gc_km, read_label, read_map

POWERS = [1, 3, 10, 30, 100, 300, 1000, 3000, 10000]  # W in band
MIN_INC, MAX_EMI, LIMB_PX = 100.0, 80.0, 20
NSIGMA, FWHM_PX, MAX_CENTRE = 5.0, (0.8, 3.0), 0.70
# Optical PSF per filter F1..F8: 80% encircled-energy diameters 1.4, 0.9, 1.2, 1.0, 1.2, 0.9, 1.1, 2.2 px
# (Schroeder et al. 2017, sec. 2), taken as optics only; a Gaussian holds 80% within 1.794 sigma. psf() adds the
# pixel. The plan's 0.6 px is the blur of the structure fakes, wider than this camera draws a point.
PSF_SIGMA = {f: d / (2 * 1.794) for f, d in enumerate((1.4, 0.9, 1.2, 1.0, 1.2, 0.9, 1.1, 2.2), start=1)}
# Filter FWHM in nm (Sierks et al. 2011; calibration table for F1). The L1B values are per nm for every filter:
# the label says W m-2 sr-1 for F1, but its dayside and night values only make sense per nm (as F2 to F8 do).
BAND_NM = {1: 371.0, 2: 43.0, 3: 44.0, 4: 45.0, 5: 86.0, 6: 36.0, 7: 42.0, 8: 40.0}
SMEAR_MIN_PX = 2.0
MAX_GROUND_KM_S = 0.35  # faster than any Ceres orbit phase moves over the ground
HOT_MIN_FRAMES = 3
MAX_CAND, MAX_EXC = 3000, 5000
MIN_NIGHT_PX = 200
OCCATOR_CRATER = (15.0, 25.0, 235.0, 245.0)  # closed area; frames.occator_box() only picks frames of the square
DTM = DATA / "maps" / "CE_HAMO_G_00N_180E_EQU_DTM.IMG"
OUT = DATA / "lights"


def background(img: np.ndarray) -> np.ndarray:
    return ndimage.median_filter(img, 9, mode="nearest")


def noise(resid: np.ndarray, mask: np.ndarray) -> float:
    r = resid[mask]
    return float(1.4826 * np.median(np.abs(r - np.median(r))))


def fit_fwhm(cut: np.ndarray) -> float:
    """FWHM in px of a circular Gaussian fitted to a background-subtracted 7 x 7 cut-out."""
    y, x = np.mgrid[-3:4, -3:4].astype(float)
    peak = float(cut[3, 3])

    def res(p):
        a, x0, y0, s = p
        return (a * np.exp(-((x - x0) ** 2 + (y - y0) ** 2) / (2 * s * s)) - cut).ravel() / peak

    fit = least_squares(res, [peak, 0.0, 0.0, 0.8], bounds=([0, -1, -1, 0.15], [np.inf, 1, 1, 6]), max_nfev=60)
    return float(2.3548 * fit.x[3])


def source_at(img: np.ndarray, bg: np.ndarray, line: int, samp: int) -> tuple[float, float, float] | None:
    """(centre fraction, FWHM, 3 x 3 flux) of the peak at (line, samp) if it passes the source rules."""
    if not (3 <= line < img.shape[0] - 3 and 3 <= samp < img.shape[1] - 3):
        return None
    cut = img[line - 3 : line + 4, samp - 3 : samp + 4].astype(float) - float(bg[line, samp])
    total = cut[2:5, 2:5].sum()
    if total <= 0 or cut[3, 3] / total > MAX_CENTRE:
        return None
    fwhm = fit_fwhm(cut)
    if not FWHM_PX[0] <= fwhm <= FWHM_PX[1]:
        return None
    return float(cut[3, 3] / total), fwhm, float(total)


def track_kernel(smear: tuple[float, float], psf_sigma: float = PSF_SIGMA[1]) -> np.ndarray:
    """PSF drawn along the smear track (dline, dsamp), unit total."""
    half = int(np.ceil(max(abs(smear[0]), abs(smear[1])) / 2)) + 3
    n = 2 * half + 1
    steps = np.linspace(-0.5, 0.5, int(4 * np.hypot(*smear)) + 1)
    return sum(psf((n, n), half + t * smear[0], half + t * smear[1], psf_sigma) for t in steps) / len(steps)


def along_track(resid: np.ndarray, line: int, samp: int, smear, sigma: float) -> bool:
    """True when the light runs along the whole track and stands out against parallel lines 3 px to each side."""
    length = np.hypot(*smear)
    u = np.array(smear) / length
    t = np.linspace(-0.5, 0.5, int(np.ceil(length)) + 1) * length

    def sample(offset):
        yx = [line + t * u[0] + offset * u[1], samp + t * u[1] - offset * u[0]]
        return ndimage.map_coordinates(resid, yx, order=1, mode="nearest")

    on = sample(0.0)
    parts = np.array_split(on, 4 if length >= 4 else 2)
    mean = on.mean()
    return bool(mean > 0 and all(p.mean() > 0.3 * mean for p in parts) and np.sort(on)[:-2].mean() > 0.4 * mean
                and max(sample(3.0).mean(), sample(-3.0).mean()) < 0.5 * mean)


def detect_streaks(resid: np.ndarray, mask: np.ndarray, sigma: float, smear, psf_sigma: float) -> list[dict]:
    k = track_kernel(smear, psf_sigma)
    norm = float((k**2).sum())
    z = (signal.fftconvolve(resid, k[::-1, ::-1], mode="same") / (sigma * np.sqrt(norm))).astype(np.float32)
    peaks = mask & (z >= NSIGMA) & (ndimage.maximum_filter(z, 5) == z)
    ll, ss = np.nonzero(peaks)
    order = np.argsort(z[ll, ss])[::-1][:MAX_CAND]
    out = []
    for line, samp in zip(ll[order].tolist(), ss[order].tolist()):
        if along_track(resid, line, samp, smear, sigma):
            # matched-filter estimate of the total flux
            out.append({"line": line, "samp": samp, "z": float(z[line, samp]),
                        "flux": float(z[line, samp] * sigma / np.sqrt(norm))})
    return out


def detect(img: np.ndarray, mask: np.ndarray, sigma: float, bg: np.ndarray | None = None,
           smear: tuple[float, float] = (0.0, 0.0), psf_sigma: float = PSF_SIGMA[1]) -> list[dict]:
    """All sources in the masked part of the image. smear = (dline, dsamp) over the exposure in px."""
    bg = background(img) if bg is None else bg
    resid = img - bg
    if np.hypot(*smear) >= SMEAR_MIN_PX:
        return detect_streaks(resid, mask, sigma, smear, psf_sigma)
    in_3x3 = float(erf(1.5 / (psf_sigma * np.sqrt(2))) ** 2)  # share of a centred source's flux in the 3 x 3
    peaks = mask & (resid >= NSIGMA * sigma) & (ndimage.maximum_filter(resid, 3) == resid)
    ll, ss = np.nonzero(peaks)
    order = np.argsort(resid[ll, ss])[::-1][:MAX_CAND]
    out = []
    for line, samp in zip(ll[order], ss[order]):
        if (hit := source_at(img, bg, int(line), int(samp))) is not None:
            frac, fwhm, flux = hit
            out.append({"line": int(line), "samp": int(samp), "z": float(resid[line, samp] / sigma),
                        "flux": flux / in_3x3, "frac": frac, "fwhm": fwhm})
    return out


def psf(shape: tuple[int, int], y: float, x: float, sigma: float = PSF_SIGMA[1]) -> np.ndarray:
    """Pixel-integrated Gaussian of unit total around (y, x), coordinates relative to the pixel centres."""
    def axis(n, c):
        e = erf((np.arange(n + 1) - 0.5 - c) / (sigma * np.sqrt(2)))
        return 0.5 * np.diff(e)

    return np.outer(axis(shape[0], y), axis(shape[1], x)).astype(np.float32)


def lamp_radiance(power_w: float, res_m: float, filt: int) -> float:
    """Radiance a pixel holding the whole lamp gains, per nm of the filter.

    Intensity I = P / (2 pi) reaches the camera as irradiance I / d^2; one pixel sees the solid angle IFOV^2,
    so its radiance is I / (d IFOV)^2. res_m must therefore be slant distance x IFOV, which is ISIS's
    PixelResolution (checked on FC21B0071946: 50.39 m = 540.12 km x 93.3 urad, while ObliquePixelResolution
    is 129.8 m at emission 67 deg). This equals the plan's P / (2 pi) / (ground area x cos(emission)),
    because a pixel's ground area is (d IFOV)^2 / cos(emission)."""
    return power_w / (2 * np.pi) / res_m**2 / BAND_NM.get(filt, 1.0)


def found_at(img, sigma, filt, smear, line_f: float, samp_f: float, res_m: float, power: float) -> list[dict]:
    """Sources found within 3 px of a lamp of in-band power `power` added at (line_f, samp_f) to a crop of the
    frame, in frame coordinates. Empty when the crop would leave the frame."""
    half = 15 + int(np.ceil(np.hypot(*smear) / 2))
    line, samp = int(round(line_f)), int(round(samp_f))
    if not (half <= line < img.shape[0] - half and half <= samp < img.shape[1] - half):
        return []
    width = PSF_SIGMA[filt]
    crop = img[line - half : line + half + 1, samp - half : samp + half + 1].copy()
    dy, dx = line_f - line, samp_f - samp
    if np.hypot(*smear) >= SMEAR_MIN_PX:
        track = track_kernel(smear, width)
        shape = ndimage.shift(np.pad(track, half - len(track) // 2), (dy, dx), order=1)
    else:
        shape = psf(crop.shape, half + dy, half + dx, width)
    crop += lamp_radiance(power, res_m, filt) * shape
    near = np.zeros(crop.shape, bool)
    near[half - 3 : half + 4, half - 3 : half + 4] = True
    return [s | {"line": s["line"] + line - half, "samp": s["samp"] + samp - half}
            for s in detect(crop, near, sigma, smear=smear, psf_sigma=width)]


def inject(img, mask, res, sigma, filt, rng, n: int, smear=(0.0, 0.0)) -> list[dict]:
    """Single-detection recall of n fakes per power at random night pixels (a description of the detector;
    the limits come from steady lamps through the Tier A rule, see plant())."""
    half = 15 + int(np.ceil(np.hypot(*smear) / 2))
    ok = ndimage.binary_erosion(mask, iterations=4)
    ok[: half + 1], ok[-half - 1 :], ok[:, : half + 1], ok[:, -half - 1 :] = False, False, False, False
    ll, ss = np.nonzero(ok)
    out = []
    if not len(ll):
        return out
    for power in POWERS:
        for i in rng.choice(len(ll), size=min(n, len(ll)), replace=False):
            line, samp = int(ll[i]), int(ss[i])
            dy, dx = rng.uniform(-0.5, 0.5, 2)
            hit = found_at(img, sigma, filt, smear, line + dy, samp + dx, float(res[line, samp]), power)
            out.append({"power": power, "found": bool(hit), "line": line, "samp": samp,
                        "res": float(res[line, samp])})
    return out


def in_box(lat, lon, box) -> np.ndarray:
    return (lat >= box[0]) & (lat <= box[1]) & ((lon - box[2]) % 360.0 <= box[3] - box[2])


def blind_mask(lat: np.ndarray, lon: np.ndarray) -> np.ndarray:
    """Pixels of the Ahuna region, the Ahuna box and the Occator crater box (closed until the freeze)."""
    return (gc_km(lat, lon, *AHUNA_LATLON) <= REGION_KM) | in_box(lat, lon, AREAS["ahuna"]) \
        | in_box(lat, lon, OCCATOR_CRATER)


@lru_cache(1)
def dtm():
    return read_map(DTM)


def unit(lat, lon) -> np.ndarray:
    la, lo = np.radians(lat), np.radians(lon)
    return np.array([np.cos(la) * np.cos(lo), np.cos(la) * np.sin(lo), np.sin(la)])


def terrain(x: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """(lat, lon, |x| minus the HAMO DTM radius in km, DTM height in m) for body-fixed points x [n, 3] in km.
    Missing DTM cells count as the 470 km sphere."""
    r = np.linalg.norm(x, axis=1)
    la, lo = np.degrees(np.arcsin(x[:, 2] / r)), np.degrees(np.arctan2(x[:, 1], x[:, 0])) % 360.0
    m = dtm()
    line, samp = m.grid.to_pix(la, lo)
    line = np.clip(np.round(line).astype(int), 0, m.grid.shape[0] - 1)
    samp = np.round(samp).astype(int) % m.grid.shape[1]
    h = m.data[line, samp].astype(float)
    h[h == m.missing] = 0.0
    return la, lo, r - (R_KM + h / 1000.0), h


def on_dtm(sc_km: np.ndarray, radii_km: np.ndarray, lat: float, lon: float,
           reach_km: float = 60.0, step_km: float = 0.02) -> tuple[float, float, float]:
    """(lat, lon, height in m above the 470 km sphere) where the line of sight from the spacecraft through the
    ellipsoid point (lat, lon) first meets the HAMO DTM; NaN when it does not within reach_km of that point."""
    d = unit(lat, lon)
    p = d / np.sqrt(((d / radii_km) ** 2).sum())
    u = (p - sc_km) / np.linalg.norm(p - sc_km)
    la, lo, above, h = terrain(p + np.arange(-reach_km, reach_km, step_km)[:, None] * u)
    k = np.flatnonzero((above[:-1] > 0) & (above[1:] <= 0))
    if not len(k):
        return np.nan, np.nan, np.nan
    k = k[0]
    f = above[k] / (above[k] - above[k + 1])
    return float(la[k] + f * (la[k + 1] - la[k])), float(lo[k] + f * ((lo[k + 1] - lo[k] + 180) % 360 - 180)) % 360.0, \
        float(h[k])


def sunlit(lat: float, lon: float, h_m: float, sun_lat: float, sun_lon: float,
           reach_km: float = 500.0, step_km: float = 0.05) -> bool:
    """True when nothing on the HAMO DTM blocks the line from the ground point to the Sun (direction of the
    sub-solar point): a peak or crater rim still in sunlight past the ellipsoid terminator, not a lamp."""
    p = unit(lat, lon) * (R_KM + h_m / 1000.0 + 0.01)
    _, _, above, _ = terrain(p + np.arange(step_km, reach_km, step_km)[:, None] * unit(sun_lat, sun_lon))
    return bool((above > 0).all())


def view(cube: Path, work: Path, on: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(spacecraft position, target radii), body-fixed km, from campt at an on-body pixel and the cube label."""
    ll, ss = np.nonzero(on)
    mid = np.argmin((ll - ll.mean()) ** 2 + (ss - ss.mean()) ** 2)
    text = isis("campt", from_=cube, cwd=work, sample=int(ss[mid]) + 1, line=int(ll[mid]) + 1)
    sc = re.search(r"SpacecraftPosition\s*=\s*\(([^)]*)\)", text)[1]
    radii = re.search(r"BODY2000001_RADII\s*=\s*\(([^)]*)\)", isis("catlab", from_=cube))[1]
    return np.array([float(v) for v in sc.split(",")]), np.array([float(v) for v in radii.split(",")])


def campt(cube: Path, work: Path, **where) -> dict[str, float]:
    text = isis("campt", from_=cube, cwd=work, **where)
    return {k: float(m[1]) for k in ("Sample", "Line", "PlanetocentricLatitude", "PositiveEast360Longitude")
            if (m := re.search(rf"\b{k}\s*=\s*([-\d.]+)", text))}


SCLK_TICKS = 256  # Dawn SCLK fractions per second (SCLK01_MODULI_203 = (4294967296 256))


def at_time(cube: Path, work: Path, name: str, delta_s: float) -> Path:
    """Copy of the cube whose clock is moved by delta_s, with SPICE attached again (ISIS evaluates a frame at
    start clock + exposure / 2)."""
    out = work / f"{name}.cub"
    shutil.copy(cube, out)
    lab = isis("catlab", from_=cube)
    sec, tick = (int(v) for v in re.search(r"SpacecraftClockStartCount\s*=\s*(\d+):(\d+)", lab).groups())
    total = sec * SCLK_TICKS + tick + round(delta_s * SCLK_TICKS)
    start = datetime.strptime(re.search(r"\bStartTime\s*=\s*(\S+)", lab)[1], "%Y-%jT%H:%M:%S.%f")
    for key, value in (("SpacecraftClockStartCount", f"{total // SCLK_TICKS}:{total % SCLK_TICKS}"),
                       ("StartTime", (start + timedelta(seconds=delta_s)).strftime("%Y-%jT%H:%M:%S.%f")[:-3])):
        isis("editlab", from_=out, options="modkey", grpname="Instrument", keyword=key, value=value, cwd=work)
    isis("spiceinit", from_=out, web="true", shape="ellipsoid", cwd=work, tries=5)
    return out


def measure_smear(cube: Path, work: Path, exposure_s: float, on: np.ndarray) -> tuple[float, float]:
    """(dline, dsamp) a fixed ground point moves from the start to the end of the exposure: the frame's pointing
    is evaluated at both ends and a ground point from mid-frame is located in each. The ends matter: Dawn's
    attitude rate changes within seconds, so the motion over the next exposure length is a different vector
    (on FC21B0072928 it pointed 26 degrees away from the star trails in the frame)."""
    ll, ss = np.nonzero(on)
    mid = np.argmin((ll - ll.mean()) ** 2 + (ss - ss.mean()) ** 2)
    here = campt(cube, work, sample=int(ss[mid]) + 1, line=int(ll[mid]) + 1)
    ground = {"type": "ground", "latitude": here["PlanetocentricLatitude"],
              "longitude": here["PositiveEast360Longitude"]}
    first = campt(at_time(cube, work, "start", -exposure_s / 2), work, **ground)
    last = campt(at_time(cube, work, "end", exposure_s / 2), work, **ground)
    return last["Line"] - first["Line"], last["Sample"] - first["Sample"]


def geometry(img: Path, work: Path) -> tuple[np.ndarray, dict[str, np.ndarray]]:
    """(radiance, {emission, incidence, lat, lon, res}) in detector order. Leaves work/a.cub spiceinit'ed."""
    a, p = work / "a.cub", work / "p.cub"
    isis("dawnfc2isis", from_=img, to=a, cwd=work)
    isis("spiceinit", from_=a, web="true", shape="ellipsoid", cwd=work, tries=5)
    isis("phocube", from_=a, to=p, phase="false", emission="true", incidence="true", latitude="true",
         longitude="true", pixelresolution="true", cwd=work)
    names = re.search(r"Name\s*=\s*\(([^)]*)\)", isis("catlab", from_=p)).group(1)
    keys = {"Emission Angle": "emi", "Incidence Angle": "inc", "Latitude": "lat", "Longitude": "lon",
            "Pixel Resolution": "res"}
    bands, _ = read_cube(p)
    geo = {keys[n.strip().strip('"')]: b for n, b in zip(names.split(","), bands)}
    return read_cube(a)[0][0], geo


def process(row: dict, open_main: bool) -> dict:
    """One night frame. Before the freeze (open_main False) the closed areas are masked out."""
    wait_for_memory()
    raw = DATA / "fc" / f"{row['product']}.IMG"
    out = OUT / ("main" if open_main else "practice") / f"{row['product']}.json"
    rec = {k: row[k] for k in ("product", "volume", "time", "filter")} | {"practice": bool(row["practice"])}
    work = Path(tempfile.mkdtemp(prefix="cs_", dir=DATA / "tmp"))
    try:
        exposure = float(getattr(v := read_label(raw)["EXPOSURE_DURATION"], "value", v))
        img, g = geometry(raw, work)
        on = np.isfinite(g["inc"])
        mask = on & (g["inc"] > MIN_INC) & (g["emi"] < MAX_EMI) & np.isfinite(img)
        if not on.all():
            mask &= ndimage.distance_transform_edt(on) >= LIMB_PX
        if not open_main:
            closed = mask & blind_mask(g["lat"], g["lon"])
            rec["n_closed"] = int(closed.sum())
            mask &= ~closed
        rec |= {"exposure_ms": exposure, "n_night": int(mask.sum())}
        if mask.sum() < MIN_NIGHT_PX:
            rec["status"] = "no night pixels"
        else:
            img = np.where(np.isfinite(img), img, np.nanmedian(img)).astype(np.float32)
            bg = background(img)
            sigma = noise(img - bg, mask)
            if not sigma > 0:
                rec["status"] = "zero noise"
            else:
                res = g["res"]
                rec |= {"status": "ok", "sigma": sigma, "res_m": float(np.median(res[mask]))}
                smear = (0.0, 0.0)
                if exposure / 1000 * MAX_GROUND_KM_S * 1000 / rec["res_m"] >= SMEAR_MIN_PX:
                    smear = measure_smear(work / "a.cub", work, exposure / 1000, on)
                rec["smear_px"] = [round(float(v), 2) for v in smear]
                exc = np.flatnonzero((mask & (img - bg >= NSIGMA * sigma)).ravel())
                rec["exceed"] = exc[:MAX_EXC].tolist()
                rec["n_exceed"] = int(len(exc))
                filt = int(row["filter"])
                sources = detect(img, mask, sigma, bg, smear, PSF_SIGMA[filt])
                sc, radii = view(work / "a.cub", work, on) if sources else (None, None)
                for s in sources:
                    at = s["line"], s["samp"]
                    s |= {k: float(g[k][at]) for k in ("lat", "lon", "inc", "emi", "res")}
                    s["power_w"] = s["flux"] / lamp_radiance(1.0, s["res"], filt)
                    s["lat_dtm"], s["lon_dtm"], s["h_dtm_m"] = on_dtm(sc, radii, s["lat"], s["lon"])
                rec["sources"] = sources
                rng = np.random.default_rng(hash_mod(row["product"], 2**32))
                rec["fakes"] = inject(img, mask, res, sigma, filt, rng, 1 if open_main else 10, smear)
                rec["planted"] = plant(img, mask, g, sigma, filt, smear, work, on, row["product"],
                                       planted_points(open_main))
    except Exception as e:  # recorded per frame; the report counts them and a rerun retries
        rec["status"] = f"error: {type(e).__name__}: {e}"[:300]
    finally:
        shutil.rmtree(work, ignore_errors=True)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".tmp")
    tmp.write_text(json.dumps(rec))
    tmp.replace(out)
    return {"product": row["product"], "status": rec["status"]}


def night(open_main: bool) -> pd.DataFrame:
    """Practice frames before the freeze; every night frame after it (practice ones keep their label)."""
    df = select_night()
    return (df if open_main else df[df["practice"]]).reset_index(drop=True)


def kept_frames() -> set[str]:
    mf = DATA / "manifests" / "frames.csv"
    return set(pd.read_csv(mf)["path"]) if mf.exists() else set()


def done(path: Path) -> bool:
    if not path.exists():
        return False
    rec = json.loads(path.read_text())
    return not rec["status"].startswith("error") and (rec["status"] != "ok" or "planted" in rec)


def run(open_main: bool, workers: int, batch: int) -> None:
    df = night(open_main)
    make_planted(open_main)
    where = OUT / ("main" if open_main else "practice")
    todo = [r for r in df.to_dict("records") if not done(where / f"{r['product']}.json")]
    print(f"{len(df)} frames, {len(todo)} to do", flush=True)
    keep = kept_frames()
    (DATA / "tmp").mkdir(exist_ok=True)

    def get(r):
        vol = f"fc/{r['volume']}"
        try:
            download(f"{BASE}/{vol}/{r['path']}", DATA / "fc" / f"{r['product']}.IMG", volume_md5(vol).get(r["path"], ""))
        except Exception as e:  # process() then records the missing file
            print("download", r["product"], e, flush=True)

    for k in range(0, len(todo), batch):
        part = todo[k : k + batch]
        for vol in {r["volume"] for r in part}:
            volume_md5(f"fc/{vol}")
        with ThreadPoolExecutor(8) as ex:
            list(ex.map(get, [r for r in part if not (DATA / "fc" / f"{r['product']}.IMG").exists()]))
        with ProcessPoolExecutor(workers) as ex:
            jobs = [ex.submit(process, r, open_main) for r in part]
            for n, j in enumerate(as_completed(jobs), 1):
                rec = j.result()
                if rec["status"].startswith("error"):
                    print(rec["product"], rec["status"], flush=True)
                if n % 50 == 0 or n == len(part):
                    print(f"{k + n}/{len(todo)}", flush=True)
        for r in part:
            if f"fc/{r['product']}.IMG" not in keep:
                (DATA / "fc" / f"{r['product']}.IMG").unlink(missing_ok=True)


def load_records(kind: str) -> list[dict]:
    return [json.loads(p.read_text()) for p in sorted((OUT / kind).glob("*.json"))]


def hot_pixels(records: list[dict]) -> dict[str, set[int]]:
    """{camera: flat detector indices above 5 sigma in HOT_MIN_FRAMES or more frames}."""
    hot = {}
    for cam in ("FC1", "FC2"):
        idx = [i for r in records if r["product"].startswith(cam) for i in r.get("exceed", [])]
        u, n = np.unique(np.array(idx, int), return_counts=True)
        hot[cam] = set(u[n >= HOT_MIN_FRAMES].tolist())
    return hot


def near_hot(line: int, samp: int, hot: set[int], width: int) -> bool:
    return any((line + i) * width + samp + j in hot for i in (-1, 0, 1) for j in (-1, 0, 1))


def classes(r: dict) -> dict[str, str]:
    res = ["<50", "50-150", "150-400", ">400"][int(np.searchsorted([50, 150, 400], r["res_m"]))]
    exp = ["<100", "100-1000", ">1000"][int(np.searchsorted([100, 1000], r["exposure_ms"]))]
    smear = ["<2", "2-10", ">10"][int(np.searchsorted([2, 10], np.hypot(*r["smear_px"])))]
    return {"filter": "clear" if int(r["filter"]) == 1 else "colour", "m_px": res, "exposure_ms": exp,
            "smear_px": smear}


def summary(records: list[dict], hot: dict[str, set[int]]) -> tuple[dict, pd.DataFrame]:
    ok = [r for r in records if r["status"] == "ok"]
    sun = select_night().set_index("product")[["sun_lat", "sun_lon"]]
    cands, fakes, n_hot = [], [], 0
    for r in ok:
        cam = r["product"][:3]
        for s in r["sources"]:
            if near_hot(s["line"], s["samp"], hot[cam], 1024):
                n_hot += 1
                continue
            lit = None
            if np.isfinite(s.get("lat_dtm", np.nan)):
                lit = sunlit(s["lat_dtm"], s["lon_dtm"], s["h_dtm_m"], *sun.loc[r["product"]])
            cands.append({"product": r["product"], "time": r["time"], "filter": r["filter"],
                          "exposure_ms": r["exposure_ms"], **s, "sunlit": lit})
        cl = classes(r)
        for f in r["fakes"]:
            found = f["found"] and not near_hot(f["line"], f["samp"], hot[cam], 1024)
            fakes.append({**cl, "power": f["power"], "found": found, "product": r["product"]})
    f = pd.DataFrame(fakes, columns=["filter", "m_px", "exposure_ms", "smear_px", "power", "found", "product"])
    n_src = pd.Series([c["product"] for c in cands], dtype=object).value_counts()
    per_frame = np.array([n_src.get(r["product"], 0) for r in ok])
    out = {
        "frames": len(records),
        "status": pd.Series([r["status"].split(":")[0] for r in records], dtype=object).value_counts().to_dict(),
        "night_pixels": int(sum(r["n_night"] for r in ok)),
        "closed_night_pixels_masked": int(sum(r.get("n_closed", 0) for r in records)),
        "sources_dropped_hot": n_hot,
        "sources": len(cands),
        "sources_sunlit_terrain": int(sum(c["sunlit"] is True for c in cands)),
        "frames_with_a_source": int((per_frame > 0).sum()),
        "sources_per_frame_mean": float(per_frame.mean()) if len(ok) else None,
        "sources_per_frame_median": float(np.median(per_frame)) if len(ok) else None,
        "recall": f.groupby("power")["found"].mean().round(3).to_dict(),
        "n_fakes_per_power": int((f["power"] == POWERS[0]).sum()),
        "recall_by_class": {
            key: {str(c): {"frames": int(sum(classes(r)[key] == c for r in ok)),
                           **g.groupby("power")["found"].mean().round(3).to_dict()}
                  for c, g in f.groupby(key)}
            for key in ("filter", "m_px", "exposure_ms", "smear_px")},
        "single_detection_limits": {str(p): clustered_limit(g["found"], g["product"]) for p, g in f.groupby("power")},
        "single_detection_limits_by_pixel_class": {str(c): {str(p): clustered_limit(gp["found"], gp["product"])
                                           for p, gp in g.groupby("power")} for c, g in f.groupby("m_px")},
    }
    return out, pd.DataFrame(cands)


def clustered_limit(found, cluster) -> dict:
    """limits.limit with each frame (or cube) as one trial. Fakes of one frame share its noise level, exposure,
    smear and fit, so they are not independent trials, and a binomial bound over all fakes would be too narrow
    when recall differs between frames. The frame-level bound uses planted = number of frames and found = the
    pooled recall times that number (rounded down)."""
    g = pd.DataFrame({"found": np.asarray(found, bool), "c": np.asarray(cluster)}).groupby("c")["found"]
    return cluster_limit(g.sum().to_numpy(float), g.size().to_numpy(float))


def cluster_limit(f_c: np.ndarray, n_c: np.ndarray) -> dict:
    """clustered_limit from per-cluster found and planted counts (found may be fractional)."""
    f_c, n_c = np.asarray(f_c, float), np.asarray(n_c, float)
    k, p = len(n_c), f_c.sum() / n_c.sum()
    return limit(int(np.floor(p * k + 1e-9)), k) | {"fakes": int(n_c.sum()), "frames": k}


def report(open_main: bool) -> dict:
    """Counts, recall and candidates. In the main run, frames labelled practice are summarised separately
    and kept out of the main numbers and the main candidate table."""
    kind = "main" if open_main else "practice"
    records = load_records(kind)
    hot = hot_pixels(load_records("practice"))  # hot pixels come from the practice run only
    main_recs = [r for r in records if not (open_main and r.get("practice"))]
    out, cands = summary(main_recs, hot)
    out["tier_a"] = tier_a(main_recs, hot, open_main)
    out = {"set": kind, "hot_pixels": {k: len(v) for k, v in hot.items()}} | out
    OUT.mkdir(parents=True, exist_ok=True)
    cands.to_csv(OUT / f"candidates_{kind}.csv", index=False)
    if open_main:
        out["practice_frames"], prac = summary([r for r in records if r.get("practice")], hot)
        prac.to_csv(OUT / "candidates_main_practice_frames.csv", index=False)
    path = ROOT / "results" / kind / "lights.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))
    return out


# --- steady lamps and the Tier A repeat rule -----------------------------------------------------------

FOV_R_DEG = 3.08  # radius of the circle with the area of the camera's 5.46 x 5.46 deg field
AREA_SAMPLES = {"ceres": 20000, "ahuna_box": 4000, "ahuna_region": 4000, "occator_crater": 4000}


def area_points(area: str, n: int, rng) -> tuple[np.ndarray, np.ndarray]:
    """n points uniform on the sphere over an area: 'ceres', 'ahuna_box', 'ahuna_region' (within 300 km of
    Ahuna, outside the box) or 'occator_crater'."""
    def box(b, k):
        lat = np.degrees(np.arcsin(rng.uniform(np.sin(np.radians(b[0])), np.sin(np.radians(b[1])), k)))
        return lat, (b[2] + rng.uniform(0, (b[3] - b[2]) % 360.0, k)) % 360.0
    if area == "ceres":
        return box((-90.0, 90.0, 0.0, 360.0), n)
    if area in ("ahuna_box", "haulani", "ikapati"):
        return box(AREAS["ahuna" if area == "ahuna_box" else area], n)
    if area == "occator_crater":
        return box(OCCATOR_CRATER, n)
    lat, lon = np.empty(0), np.empty(0)
    while len(lat) < n:  # cap around Ahuna, then drop the box
        a = np.arccos(rng.uniform(np.cos(REGION_KM / R_KM), 1.0, n))
        az = rng.uniform(0, 2 * np.pi, n)
        c = unit(*AHUNA_LATLON)
        e = np.cross([0.0, 0.0, 1.0], c); e /= np.linalg.norm(e)
        nn = np.cross(c, e)
        v = np.cos(a)[:, None] * c + np.sin(a)[:, None] * (np.cos(az)[:, None] * e + np.sin(az)[:, None] * nn)
        la, lo = np.degrees(np.arcsin(v[:, 2])), np.degrees(np.arctan2(v[:, 1], v[:, 0])) % 360.0
        keep = ~in_box(la, lo, AREAS["ahuna"])
        lat, lon = np.r_[lat, la[keep]], np.r_[lon, lo[keep]]
    return lat[:n], lon[:n]


def seeing_frames(frames: pd.DataFrame, lat: np.ndarray, lon: np.ndarray) -> pd.DataFrame:
    """(point, frame) pairs where a frame sees the point at night: inside the frame's field (circle of equal
    area around the frame centre, from the index), sphere incidence > 100 and emission < 80 deg, and the plan's
    night cut at the point (local incidence on the HAMO DTM, smoothed to the frame's pixel, > 100 deg; the
    function candidates.py applies to every light). Metadata and DTM only, no pixels."""
    from candidates import night_rule

    p = unit(lat, lon).T * R_KM
    rows = []
    for k, r in enumerate(frames.itertuples()):
        s = unit(r.sc_lat, r.sc_lon) * r.center_km
        v0 = unit(r.lat_c, r.lon_c) * R_KM - s
        v0 /= np.linalg.norm(v0)
        d = p - s
        dist = np.linalg.norm(d, axis=1)
        nrm = p / R_KM
        ok = ((d @ v0) / dist >= np.cos(np.radians(FOV_R_DEG))) \
            & (-(d * nrm).sum(1) / dist > np.cos(np.radians(MAX_EMI))) \
            & (nrm @ unit(r.sun_lat, r.sun_lon) < np.cos(np.radians(MIN_INC)))
        for i in np.flatnonzero(ok):
            rows.append((i, k, r.product, r.m_px, lat[i], lon[i], r.sun_lat, r.sun_lon))
    df = pd.DataFrame(rows, columns=["point", "frame", "product", "res_m", "lat", "lon", "sun_lat", "sun_lon"])
    if len(df):
        df = df[night_rule(df.lat, df.lon, df.res_m, df.sun_lat, df.sun_lon)]
    return df.reset_index(drop=True)


def covered(seen: pd.DataFrame, n_points: int) -> np.ndarray:
    """Points that enough frames see at night for the Tier A rule: 2 frames <= 60 m/px or 3 <= 150 m/px."""
    from candidates import LIGHT_FINE_M, LIGHT_MID_M

    fine = np.bincount(seen.loc[seen.res_m <= LIGHT_FINE_M, "point"], minlength=n_points)
    mid = np.bincount(seen.loc[seen.res_m <= LIGHT_MID_M, "point"], minlength=n_points)
    return (fine >= 2) | (mid >= 3)


PLANTED = 400  # steady lamp ground points per set (practice) or per area (main)
FOOT = 0.75  # candidate points lie within FOOT x 1024 frame pixels of the frame centre (half-diagonal 0.71)


def planted_path(open_main: bool) -> Path:
    return OUT / f"planted_{'main' if open_main else 'practice'}.csv"


def make_planted(open_main: bool) -> pd.DataFrame:
    """Steady lamps at fixed ground points, saved once. Practice: points seen at night by at least two
    practice frames (the practice frames never meet the <= 60 m/px pair, so their Tier A recall is read with
    the relaxed matching rule). Main: covered points (Tier A geometry) in each area."""
    path = planted_path(open_main)
    if path.exists():
        return pd.read_csv(path)
    frames = night(open_main)
    rng = np.random.default_rng(20261226)
    out = []
    if open_main:
        for area in AREA_SAMPLES:
            lat, lon = area_points(area, 25000 if area == "ceres" else 8000, rng)
            seen = seeing_frames(frames, lat, lon)
            cov = set(np.flatnonzero(covered(seen, len(lat))).tolist())
            for i in sorted(cov)[:PLANTED]:
                out.append({"area": area, "lat": lat[i], "lon": lon[i]})
    else:
        lat, lon = area_points("ceres", 40000, rng)
        seen = seeing_frames(frames, lat, lon)
        seen = seen[~blind_mask(seen.lat.to_numpy(), seen.lon.to_numpy())]
        n = seen.groupby("point")["frame"].nunique()
        for i in n[n >= 2].index.tolist()[:PLANTED]:
            out.append({"area": "practice", "lat": lat[i], "lon": lon[i]})
    df = pd.DataFrame(out, columns=["area", "lat", "lon"]).reset_index(names="point")
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False)
    print(f"planted {len(df)} steady lamps", flush=True)
    return df


def planted_points(open_main: bool) -> pd.DataFrame:
    path = planted_path(open_main)
    return pd.read_csv(path) if path.exists() else pd.DataFrame(columns=["point", "area", "lat", "lon"])


def spice_error(rng) -> tuple[float, float]:
    """SPICE ground error in frame pixels: the Haulani registration shifts (data/proj/haulani, measured
    shifts in metres over the frame pixel), drawn with a random direction. Planting at the exact SPICE
    geometry would match too easily, because the reported ground points carry this error."""
    idx = DATA / "proj" / "haulani" / "index.csv"
    d = pd.read_csv(idx)
    d = d[d.status == "ok"]
    s = np.hypot(d.dl, d.ds) * 32.0 / d.m_px
    v = float(s.iloc[rng.integers(len(s))])
    a = rng.uniform(0, 2 * np.pi)
    return v * np.cos(a), v * np.sin(a)


def plant(img, mask, g, sigma, filt, smear, work, on, product, points: pd.DataFrame) -> list[dict]:
    """Steady lamps of every tested power at the planted ground points this frame sees at night. The lamp
    position is the pixel whose ellipsoid point lies on the line of sight to the ground point; the injection
    is displaced by the frame's SPICE error (spice_error), as every reported ground point is. Detections are
    kept with their DTM ground point."""
    if not len(points):
        return []
    row = select_night().set_index("product").loc[product]
    near = points[gc_km(points.lat, points.lon, row.lat_c, row.lon_c) < FOOT * 1024 * row.m_px / 1000.0]
    near = near.reset_index(drop=True)
    if not len(near):
        return []
    sc, radii = view(work / "a.cub", work, on)
    rng = np.random.default_rng(hash_mod(product, 2**31))
    err = spice_error(rng)
    val = np.isfinite(g["lat"]) & np.isfinite(g["lon"])
    ll, ss = np.nonzero(val)
    glat, glon = g["lat"][val], g["lon"][val]
    xs = unit(near.lat.to_numpy(), near.lon.to_numpy()).T
    tol_deg = 2.0 * row.m_px / 1000.0 / R_KM * 180.0 / np.pi  # two frame pixels
    out = []
    for k, p in enumerate(xs):
        gp = p * (R_KM + terrain(np.array([p * R_KM]))[3][0] / 1000.0)
        d = (gp - sc) / np.linalg.norm(gp - sc)  # line of sight, spacecraft to ground
        # first crossing of the line of sight with the ellipsoid that ISIS uses for lat/lon
        A, B, C = ((d / radii) ** 2).sum(), (gp * d / radii**2).sum(), ((gp / radii) ** 2).sum() - 1.0
        disc = B * B - A * C
        if disc < 0:
            continue
        q = gp + d * (-B - np.sqrt(disc)) / A
        r = np.linalg.norm(q)
        la_q, lo_q = np.degrees(np.arcsin(q[2] / r)), np.degrees(np.arctan2(q[1], q[0])) % 360.0
        dst = (la_q - glat) ** 2 + (((lo_q - glon + 180) % 360 - 180) * np.cos(np.radians(la_q))) ** 2
        m = int(np.argmin(dst))
        line, samp = int(ll[m]), int(ss[m])
        if not mask[line, samp] or dst[m] > tol_deg**2:
            continue
        res_m = float(g["res"][line, samp])
        for power in POWERS:
            for h in found_at(img, sigma, filt, smear, line + err[0], samp + err[1], res_m, power):
                at = h["line"], h["samp"]
                la_d, lo_d, h_d = on_dtm(sc, radii, float(g["lat"][at]), float(g["lon"][at]))
                out.append({"point": int(near.point[k]), "power": power, "frame": product,
                            "line": at[0], "samp": at[1], "res_m": res_m, "lat": la_d, "lon": lo_d,
                            "h_m": h_d, "z": h["z"], "flux": h["flux"], "sunlit": False})
    return out


def tier_a(records: list[dict], hot: dict[str, set[int]], open_main: bool) -> dict:
    """Steady-lamp recall through the Tier A rule, per power and area, with limits (limits.limit, ground
    points as trials; see clustered_limit). Detections pass the same cuts as real ones: hot pixels, the
    shadow ray, and candidates.night_rule at the DTM point. The practice frames never meet the Tier A
    geometry, so there the matching is read with the relaxed rule "matched in any two frames"."""
    from candidates import MATCH, light_repeat, match_pairs, night_rule
    pts = planted_points(open_main)
    rows = [h | {"camera": r["product"][:3]} for r in records for h in r.get("planted", [])]
    df = pd.DataFrame(rows, columns=["point", "power", "frame", "line", "samp", "res_m", "lat", "lon", "h_m",
                                     "z", "flux", "camera", "sunlit"])
    if len(df):
        sun = select_night().set_index("product")[["sun_lat", "sun_lon"]]
        df = df.assign(sun_lat=df["frame"].map(sun.sun_lat), sun_lon=df["frame"].map(sun.sun_lon),
                       on_dtm=np.isfinite(df.lat), emi=0.0, parallax_emi=0.0)  # DTM points: no parallax
        df = df[np.isfinite(df.lat) & night_rule(df.lat, df.lon, df.res_m, df.sun_lat, df.sun_lon)]
        df = df[[not near_hot(int(h.line), int(h.samp), hot[h.camera], 1024) for h in df.itertuples()]]
    if len(df):  # the shadow ray of real sources (once per frame and point: all powers share the pixel)
        lit = {k: sunlit(h.lat, h.lon, h.h_m, h.sun_lat, h.sun_lon)
               for k, h in {(h.frame, h.point): h for h in df.itertuples()}.items()}
        df = df[[not lit[(h.frame, h.point)] for h in df.itertuples()]]
    m = MATCH["lights"]
    seen_frames = {int(p): len(set(g["frame"])) for p, g in (df.groupby("point") if len(df) else [])}
    cover_key = {int(p): tuple(sorted(set(g["frame"]))) for p, g in (df.groupby("point") if len(df) else [])}
    out = {"planted_points": int(len(pts)), "points_seen": int(len(seen_frames)), "areas": {}}
    for area, gp in pts.groupby("area"):
        sub = df[df.point.isin(gp.point)] if len(df) else df
        keys = {}
        for p in gp.point.astype(int):
            keys.setdefault(cover_key.get(p, ()), []).append(p)
        by_power = {}
        for power in POWERS:
            s = sub[sub.power == power] if len(sub) else sub
            found = set()
            for point, g in (s.groupby("point") if len(s) else []):
                ok = (light_repeat(g, m) is not None) if open_main else (len(match_pairs(g, m)[0]) > 0)
                if ok:
                    found.add(int(point))
            f_c = np.array([sum(p in found for p in ps) for ps in keys.values()], float)
            n_c = np.array([len(ps) for ps in keys.values()], float)
            by_power[str(power)] = cluster_limit(f_c, n_c) | {"tier_a_points": len(found),
                                                             "trial_clusters": len(keys)}
        out["areas"][area] = {"points": int(len(gp)), "by_power": by_power}
    out["rule"] = ("Tier A: matched in >= 2 frames both <= 60 m/px or >= 3 frames all <= 150 m/px "
                   "(k = 4 x coarser pixel, detector separation >= 3 px, night_rule and shadow ray pass)")
    return out


def coverage() -> dict:
    """Share of each area that the night frames can bring to Tier A, for the practice frames and for the main
    frames (metadata and DTM only, so it needs no opening of the main set). Practice ground excludes the
    closed areas."""
    nd = select_night()
    out = {}
    for name, frames in (("practice", nd[nd["practice"]]), ("main", nd[~nd["practice"]])):
        frames = frames[frames["m_px"] <= 150.0].reset_index(drop=True)  # coarser frames never count for Tier A
        rng = np.random.default_rng(20261226)
        out[name] = {"frames": len(frames)}
        for area, n in AREA_SAMPLES.items():
            lat, lon = area_points(area, n, rng)
            cov = covered(seeing_frames(frames, lat, lon), n)
            if name == "practice":
                cov &= ~blind_mask(lat, lon)
            out[name][area] = {"points": n, "covered": int(cov.sum()), "share": round(float(cov.mean()), 4),
                               "share_low95": limit(int(cov.sum()), n)["recall_low95"]}
    path = ROOT / "results" / "lights_coverage.json"
    path.write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description="Night-side point sources (plan 3.8)")
    ap.add_argument("cmd", choices=["run", "report", "coverage"])
    ap.add_argument("--open-main", action="store_true", help="work on the main sample (only after the freeze)")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--batch", type=int, default=500)
    a = ap.parse_args()
    if a.cmd == "coverage":
        coverage()
        return
    if a.cmd == "run":
        run(a.open_main, a.workers, a.batch)
    report(a.open_main)


if __name__ == "__main__":
    main()

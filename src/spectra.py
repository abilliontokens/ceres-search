"""VIR infrared spectrum of a spot against its surroundings (plan 3.7 colour check, Phase 7 candidate checks).

For a point (lat, lon) and a radius, every VIR IR L1B cube that covers the point is read (cube download and
per-pixel geometry come from src/vir_heat.py). Per pixel: detector elements measured as bad and single-value
spikes are masked; a thermal term is removed by fitting radiance = R e(lambda) + 0.9 B(lambda, T) over
4.40-5.05 um with R constant (e = solar irradiance / (pi d^2) from the VIR team's solar spectrum and the Sun
distance in the label); I/F = (radiance - 0.9 B) / e, divided by the Lommel-Seeliger factor
2 cos(i) / (cos(i) + cos(e)) with the local incidence from the HAMO DTM. Values whose level-normalised I/F departs
from the cube's median shape by more than 50% are masked as readout glitches. Measured thermal share of the
signal in the Haulani cubes: about 1% at 3.06 um and 1-2.5% at 3.2 um; beyond 3.2 um the values depend on the
thermal model (23-43% of the signal at 3.95 um).

Spot pixels have their centre within the radius; ring pixels lie between two larger radii. The output is the
ratio spectrum spot / ring and the band depths at 2.7, 3.1, 3.4 and 3.95 um. Errors come from the ring: 200
pseudo-spots, each the n ring pixels nearest a random ring pixel (n = spot pixel count), are treated exactly like
the spot. The ratio spectrum is summarised by its level (median ratio over 1.2-2.4 um, an albedo contrast) and
its shape (RMS over bands of the z-score of the level-normalised ratio against the pseudo-spots). A spot is
flagged when the level, the shape or the fraction of masked values in the spot lies above the 99.9th percentile
of random spots in the Haulani box of the same phase and spot pixel count class.

Usage (on the server):
    python src/spectra.py practice [--spots 12000]   # bad channels, Haulani test, thresholds -> results/practice/spectra.json
    python src/spectra.py spot LAT LON RADIUS_KM [--ring IN_KM OUT_KM] [--phase HAMO] [--open-main] [--out FILE]
"""
from __future__ import annotations

import argparse
import json
import sys
import warnings
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

from fetch import BASE, download
from frames import AREAS, overlaps
from isis import shape_model
from lights import blind_mask
from pds import R_KM, ROOT, gc_km
from vir_heat import EMISSIVITY, MAX_INC, SHAPE, VIR, VOLUMES, cube_list, fetch_cube, planck, prepare_kernels, \
    process, read_qube, select

CACHE = VIR / "qub"
SOLAR = VIR / "calib" / "DAWN_VIR_IR_SOLAR_SPECTRUM_V2.TAB"
RESULT = ROOT / "results" / "practice" / "spectra.json"
MAX_EMI = 60.0
THERMAL_UM = (4.40, 5.05)
CUT_UM = 3.2
NORM_UM = (1.2, 2.4)
STAT_UM = (1.05, 4.25)
T_GRID = np.arange(100.0, 350.01, 0.25)
# (band, left shoulder, right shoulder) windows in um, applied to spectra averaged over adjacent band pairs
# (VIR IR has an odd/even band pattern). Depth = 1 - band / straight continuum at the band's mean wavelength.
BANDS = {
    "2.7": ((2.71, 2.75), (2.59, 2.65), (2.88, 2.95)),
    "3.1": ((3.03, 3.10), (2.88, 2.95), (3.17, 3.25)),
    "3.4": ((3.33, 3.43), (3.17, 3.25), (3.57, 3.66)),
    "3.95": ((3.91, 3.99), (3.68, 3.76), (4.06, 4.14)),
}
SHARE_UM = (2.73, 3.06, 3.2, 3.38, 3.95, 4.10)  # where the thermal share of the signal is reported
SLOPE_UM = ((1.15, 1.25), (2.15, 2.25))  # ratio slope from 1.2 to 2.2 um (published: Haulani is bluer)
SPIKE_SIGMA, SPIKE_MIN = 8.0, 0.15  # spike: log residual above 8 robust sigma of its band and above 0.15
BAD_LOG, BAD_FRACTION = 0.10, 0.5   # persistent bad element: median log residual > 0.10, in >= half the cubes
# Outlier: a pixel's level-normalised I/F differs from the cube median shape by more than 8 robust sigma of that
# band and by more than 50%. This removes readout glitches spanning several samples and bands (seen: I/F of -0.7
# from 3.39 to 3.56 um in five neighbouring samples of one line), and would also remove a real feature that strong;
# the masked fraction in the spot is therefore reported and flagged.
OUTLIER_SIGMA, OUTLIER_MIN = 8.0, 0.5
PSEUDO = 200
MIN_RING_PX = 20
CLASSES = [(1, 1), (2, 3), (4, 7), (8, 15), (16, 31), (32, 63), (64, 10**9)]
PCTS = (50, 90, 99, 99.9)
HAULANI = (5.76, 10.77)  # gazetteer centre; crater 34 km across
# Practice check: the floor against distant terrain, and a smaller pair that fits inside a LAMO strip.
HAULANI_TESTS = [{"radius_km": 10.0, "ring_km": (50.0, 100.0)}, {"radius_km": 5.0, "ring_km": (25.0, 45.0)}]


# --- inputs -----------------------------------------------------------------------------------


def solar() -> np.ndarray:
    """Solar spectral irradiance at 1 AU for the 432 IR bands, W m-2 um-1 (VIR team, Cebula + Kurucz)."""
    if not SOLAR.exists():
        download(f"{BASE}/vir/DWNCLVIR_I1B/CALIB/{SOLAR.name}", SOLAR)
    return np.loadtxt(SOLAR)


def cube_file(row: dict) -> Path:
    """Label of the cached cube (data/vir/qub/<product>/), downloaded on first use."""
    work = CACHE / row["product"]
    label = work / f"{row['product']}.LBL"
    if not label.with_suffix(".QUB").exists():
        work.mkdir(parents=True, exist_ok=True)
        for p in work.iterdir():
            p.unlink()
        fetch_cube(row, work)
    return label


def geometry(row: dict) -> dict | None:
    """Per-pixel lat, lon, local incidence, emission and IFOV size from vir_heat (computed there if missing)."""
    path = VIR / "geo" / f"{row['product']}.npz"
    if not path.exists():
        prepare_kernels()
        rec = process(row, shape_model(SHAPE))
        if rec["status"] != "ok":
            print(row["product"], rec["status"], file=sys.stderr)
            return None
    with np.load(path) as z:
        return {k: z[k] for k in ("lat", "lon", "inc", "emi", "res")}


def bad_elements() -> np.ndarray:
    """(sample, band) mask of the persistent bad elements measured by `practice`."""
    mask = np.zeros((256, 432), bool)
    for s, b in json.loads(RESULT.read_text())["bad_channels"]["persistent"]["elements"]:
        mask[s, b] = True
    return mask


# --- cleaning and calibration -----------------------------------------------------------------


def shift(a: np.ndarray, k: int, axis: int) -> np.ndarray:
    """a moved by k along axis, NaN where nothing moved in."""
    out = np.full_like(a, np.nan)
    dst, src = [slice(None)] * a.ndim, [slice(None)] * a.ndim
    dst[axis], src[axis] = (slice(k, None), slice(None, -k)) if k > 0 else (slice(None, k), slice(-k, None))
    out[tuple(dst)] = a[tuple(src)]
    return out


def residual(rad: np.ndarray, spectral: bool = True) -> np.ndarray:
    """Log radiance [line, sample, band] minus the median of samples s-2..s+2 (same line and band); with
    `spectral`, also minus the median of that residual over bands b-3..b+3, so that a scene edge, which changes
    every band together, leaves nothing and what is left is specific to one detector element."""
    with warnings.catch_warnings(), np.errstate(divide="ignore", invalid="ignore"):
        warnings.simplefilter("ignore", RuntimeWarning)
        lr = np.log(np.where(rad > 0, rad, np.nan)).astype(np.float32)
        rs = lr - np.nanmedian(np.stack([shift(lr, k, 1) for k in (-2, -1, 1, 2)]), 0)
        if not spectral:
            return rs
        return rs - np.nanmedian(np.stack([shift(rs, k, 2) for k in (-3, -2, -1, 1, 2, 3)]), 0)


def spikes(rad: np.ndarray) -> np.ndarray:
    """Single values whose element residual exceeds 8 robust sigma of its band and 0.15 (16%)."""
    r = residual(rad)
    flat = r.reshape(-1, r.shape[-1])
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        sig = 1.4826 * np.nanmedian(np.abs(flat - np.nanmedian(flat, 0)), 0)
    return np.nan_to_num(np.abs(r), nan=0.0) > np.maximum(SPIKE_SIGMA * np.nan_to_num(sig, nan=np.inf), SPIKE_MIN)


class Model:
    """Per-pixel thermal fit and conversion to I/F."""

    def __init__(self, wl: np.ndarray, sun_au: float, sun: np.ndarray):
        self.wl = wl
        self.e = sun / (np.pi * sun_au**2)  # radiance of a white Lambert surface at normal incidence
        self.win = (wl >= THERMAL_UM[0]) & (wl <= THERMAL_UM[1])
        self.b = EMISSIVITY * planck(wl[None, :], T_GRID[:, None])  # [T, band]

    def fit(self, rad: np.ndarray) -> np.ndarray:
        """Index into T_GRID per spectrum [n, band] minimising sum (rad - R e - 0.9 B(T))^2 over the window,
        with R by least squares for each T; -1 when under half the window bands are valid."""
        e, b = self.e[self.win], self.b[:, self.win]
        out = np.empty(len(rad), int)
        for i in range(0, len(rad), 4000):
            y = rad[i:i + 4000, self.win].astype(float)
            v = np.isfinite(y)
            y = np.where(v, y, 0.0)
            v = v.astype(float)
            see, sey, syy = v @ e**2, y @ e, (y**2).sum(1)
            seb, syb, sbb = v @ (e * b).T, y @ b.T, v @ (b**2).T
            with np.errstate(divide="ignore", invalid="ignore"):
                r = (sey[:, None] - seb) / see[:, None]
                sse = syy[:, None] - 2 * r * sey[:, None] - 2 * syb + r**2 * see[:, None] + 2 * r * seb + sbb
            j = np.nan_to_num(sse, nan=np.inf).argmin(1)
            j[v.sum(1) < 0.5 * self.win.sum()] = -1
            out[i:i + 4000] = j
        return out

    def iof(self, rad: np.ndarray, ls: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """(I/F [n, band] after thermal removal and photometric normalisation, T [n], thermal share of the
        radiance at SHARE_UM [n, k]). Where the fit fails or ends on the edge of the 100-350 K grid, nothing is
        subtracted and bands beyond 3.2 um are NaN."""
        j = self.fit(rad)
        ok = (j > 0) & (j < len(T_GRID) - 1)
        th = np.where(ok[:, None], self.b[np.clip(j, 0, None)], 0.0)
        out = (rad - th) / self.e / np.asarray(ls)[:, None]
        out[np.ix_(~ok, self.wl > CUT_UM)] = np.nan
        k = [int(np.argmin(np.abs(self.wl - x))) for x in SHARE_UM]
        with np.errstate(divide="ignore", invalid="ignore"):
            share = np.where(ok[:, None], th[:, k] / rad[:, k], np.nan)
        return out.astype(np.float32), np.where(ok, T_GRID[np.clip(j, 0, None)], np.nan), share


def pixel_size(lat: np.ndarray, lon: np.ndarray, res: np.ndarray, use: np.ndarray) -> dict:
    """Median IFOV footprint and measured ground spacing of neighbouring samples and of neighbouring lines (m)."""
    ds = gc_km(lat[:, :-1], lon[:, :-1], lat[:, 1:], lon[:, 1:])[use[:, :-1] & use[:, 1:]]
    dl = gc_km(lat[:-1], lon[:-1], lat[1:], lon[1:])[use[:-1] & use[1:]]
    return {"ifov_m": float(np.median(res[use])), "sample_step_m": float(np.median(ds) * 1000),
            "line_step_m": float(np.median(dl) * 1000) if dl.size else float("nan")}


def outliers(wl: np.ndarray, iof: np.ndarray) -> np.ndarray:
    """[n, band] values whose level-normalised I/F departs from the median shape of all pixels (see OUTLIER_*)."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        level = np.nanmedian(iof[:, (wl >= NORM_UM[0]) & (wl <= NORM_UM[1])], 1)
        d = iof / level[:, None]
        d = d / np.nanmedian(d, 0) - 1
        sig = 1.4826 * np.nanmedian(np.abs(d - np.nanmedian(d, 0)), 0)
    return np.nan_to_num(np.abs(d), nan=0.0) > np.maximum(OUTLIER_SIGMA * np.nan_to_num(sig, nan=np.inf), OUTLIER_MIN)


def load(row: dict, mask: np.ndarray | None, practice: bool, sun: np.ndarray) -> dict | None:
    """One cube: usable pixels with I/F [n, band], temperature, masked-value flags, positions and geometry."""
    g = geometry(row)
    if g is None:
        return None
    label = cube_file(row)
    rad, wl, sun_au = read_qube(label, label.with_suffix(".QUB"))
    if rad.shape[:2] != g["lat"].shape:
        print(row["product"], "geometry does not match the cube", file=sys.stderr)
        return None
    if mask is not None:
        rad[:, mask[: rad.shape[1]]] = np.nan
    spike = spikes(rad)
    rad[spike] = np.nan
    mu0, mu = np.cos(np.radians(g["inc"])), np.cos(np.radians(g["emi"]))
    use = (np.isfinite(g["lat"]) & (g["inc"] <= MAX_INC) & (g["emi"] <= MAX_EMI)
           & (np.isfinite(rad).mean(-1) > 0.8))
    if practice:
        use &= ~blind_mask(g["lat"], g["lon"])
    if use.sum() < 50:
        return None
    iof, t, share = Model(wl, sun_au, sun).iof(rad[use], (2 * mu0 / (mu0 + mu))[use])
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        keep = np.nanmedian(iof[:, (wl >= NORM_UM[0]) & (wl <= NORM_UM[1])], 1) > 0
    iof, t, share = iof[keep], t[keep], share[keep]
    out = outliers(wl, iof)
    iof[out] = np.nan
    use[use] = keep
    return {"product": row["product"], "phase": VOLUMES[row["volume"]], "wl": wl, "sun_au": sun_au,
            "iof": iof, "t": t, "masked": spike[use] | out, "lat": g["lat"][use], "lon": g["lon"][use],
            "inc": g["inc"][use], "size": pixel_size(g["lat"], g["lon"], g["res"], use),
            "thermal_share": np.nanmedian(share, 0)}


# --- spectral numbers -------------------------------------------------------------------------


def pairs(wl: np.ndarray, spec: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Average of adjacent bands, which removes the odd/even band pattern."""
    return 0.5 * (wl[:-1] + wl[1:]), 0.5 * (spec[..., :-1] + spec[..., 1:])


def window(wl: np.ndarray, spec: np.ndarray, lo: float, hi: float) -> tuple[np.ndarray, float]:
    sel = (wl >= lo) & (wl <= hi)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        return np.nanmedian(spec[..., sel], -1), float(wl[sel].mean())


def band_depths(wl: np.ndarray, spec: np.ndarray) -> dict[str, np.ndarray]:
    """Band depths of spectra [..., band] on the full VIR band grid."""
    w2, s2 = pairs(wl, spec)
    out = {}
    for name, (band, left, right) in BANDS.items():
        (rb, xb), (rl, xl), (rr, xr) = (window(w2, s2, *w) for w in (band, left, right))
        out[name] = 1 - rb / (rl + (rr - rl) * (xb - xl) / (xr - xl))
    return out


def level_shape(wl: np.ndarray, ratio: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(level, ratio / level) of ratio spectra [..., band]."""
    level = window(wl, ratio, *NORM_UM)[0]
    return level, ratio / np.asarray(level)[..., None]


def size_class(n: int) -> str:
    lo, hi = next(c for c in CLASSES if c[0] <= n <= c[1])
    return str(lo) if lo == hi else (f"{lo}-{hi}" if hi < 10**9 else f"{lo}+")


# --- one spot in one cube ---------------------------------------------------------------------


def default_ring(r_km: float, size: dict) -> tuple[float, float]:
    """Inner radius max(2r, r + one line step); width max(2r, three line steps)."""
    step = max(size["line_step_m"], size["sample_step_m"]) / 1000
    inner = max(2 * r_km, r_km + step)
    return inner, inner + max(2 * r_km, 3 * step)


def compare(c: dict, lat: float, lon: float, r_km: float, ring: tuple[float, float] | None,
            rng: np.random.Generator, detail: bool = True) -> dict:
    """Spot against ring in one loaded cube; 'status' is 'ok' or the reason it could not be measured."""
    # Random spots, and so the flag limits, cover radii up to three line steps with the default ring only.
    calibrated = ring is None and r_km <= 3 * max(c["size"]["line_step_m"], c["size"]["sample_step_m"]) / 1000
    ring = ring or default_ring(r_km, c["size"])
    dlon = (c["lon"] - lon + 180.0) % 360.0 - 180.0
    xy = np.stack([R_KM * np.radians(dlon) * np.cos(np.radians(lat)), R_KM * np.radians(c["lat"] - lat)], 1)
    d = np.hypot(*xy.T)
    pix = c["size"]["sample_step_m"] / 1000
    spot = np.flatnonzero(d <= r_km)
    base = {"product": c["product"], "phase": c["phase"], "ring_km": [round(ring[0], 3), round(ring[1], 3)],
            "flag_calibrated": bool(calibrated)}
    note = None
    if spot.size == 0:
        k = int(np.argmin(d))
        if d[k] > 0.75 * pix:
            return base | {"status": f"no usable pixel within {0.75 * pix * 1000:.0f} m (nearest {d[k] * 1000:.0f} m)"}
        spot = np.array([k])
        note = (f"radius below the pixel spacing: the nearest pixel ({d[k] * 1000:.0f} m away) is used, so a "
                f"feature of this radius fills at most {min(1.0, np.pi * r_km**2 / pix**2):.2g} of it")
    n = spot.size
    ring_i = np.flatnonzero((d >= ring[0]) & (d <= ring[1]))
    if ring_i.size < max(MIN_RING_PX, 3 * n):
        return base | {"status": f"ring has {ring_i.size} usable pixels, needs {max(MIN_RING_PX, 3 * n)}"}
    iof, wl = c["iof"], c["wl"]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        spec, ring_spec = np.nanmean(iof[spot], 0), np.nanmean(iof[ring_i], 0)
        # Pseudo-spots: the n ring pixels nearest a random ring pixel.
        tree = cKDTree(xy[ring_i])
        _, nn = tree.query(xy[ring_i][rng.choice(ring_i.size, PSEUDO)], k=n)
        nn = ring_i[np.asarray(nn).reshape(PSEUDO, n)]
        step = max(1, 50_000 // n)
        p_spec = np.concatenate([np.nanmean(iof[nn[i:i + step]], 1) for i in range(0, PSEUDO, step)])
        ratio, p_ratio = spec / ring_spec, p_spec / ring_spec
        lev, q = level_shape(wl, ratio)
        p_lev, p_q = level_shape(wl, p_ratio)
        sd_q = np.nanstd(p_q, 0)
        z = (q - np.nanmean(p_q, 0)) / sd_q
        good = (wl >= STAT_UM[0]) & (wl <= STAT_UM[1]) & np.isfinite(z)
        bd_s, bd_r, bd_p = band_depths(wl, spec), band_depths(wl, ring_spec), band_depths(wl, p_spec)
        bd = {}
        for k in BANDS:
            dp = bd_p[k] - bd_r[k]
            bd[k] = {"spot": float(bd_s[k]), "ring": float(bd_r[k]), "diff": float(bd_s[k] - bd_r[k]),
                     "sigma": float(np.nanstd(dp)), "z": float((bd_s[k] - bd_r[k] - np.nanmean(dp)) / np.nanstd(dp))}
        t_spot, t_ring = float(np.nanmedian(c["t"][spot])), float(np.nanmedian(c["t"][ring_i]))
        slope = window(wl, ratio, *SLOPE_UM[1])[0] / window(wl, ratio, *SLOPE_UM[0])[0] - 1
        p_slope = window(wl, p_ratio, *SLOPE_UM[1])[0] / window(wl, p_ratio, *SLOPE_UM[0])[0] - 1
    out = base | {
        "status": "ok", "spot_px": int(n), "ring_px": int(ring_i.size), "size_class": size_class(n),
        "pixel_m": {k: round(v) if np.isfinite(v) else None for k, v in c["size"].items()},
        "T_spot_K": t_spot, "T_ring_K": t_ring, "dT_K": t_spot - t_ring,
        "incidence_spot_deg": float(np.median(c["inc"][spot])),
        "level": float(lev), "level_sigma": float(np.nanstd(p_lev)),
        "z_level": float((lev - np.nanmean(p_lev)) / np.nanstd(p_lev)),
        "slope_1.2_to_2.2": float(slope), "slope_sigma": float(np.nanstd(p_slope)),
        "shape_rms_z": float(np.sqrt(np.mean(z[good] ** 2))), "shape_bands": int(good.sum()),
        "band_depth": bd,
        "masked_fraction_spot": float(c["masked"][spot].mean()), "masked_fraction_ring": float(c["masked"][ring_i].mean()),
        "masked_in_spot_by_um": {f"{wl[b]:.3f}": int(m) for b, m in enumerate(c["masked"][spot].sum(0)) if m},
    }
    if note:
        out["note"] = note
    if detail:
        out |= {"wavelength_um": np.round(wl, 4).tolist(), "ratio": np.round(ratio, 5).tolist(),
                "ratio_sigma": np.round(np.nanstd(p_ratio, 0), 5).tolist(),
                "iof_spot": np.round(spec, 6).tolist(), "iof_ring": np.round(ring_spec, 6).tolist()}
    return out


# --- practice: bad channels, thresholds, Haulani ----------------------------------------------


def tidy(x):
    """JSON-safe copy: NaN and infinity become null, numpy numbers become Python numbers."""
    if isinstance(x, dict):
        return {str(k): tidy(v) for k, v in x.items()}
    if isinstance(x, (list, tuple, np.ndarray)):
        return [tidy(v) for v in x]
    if isinstance(x, (float, np.floating)):
        return float(x) if np.isfinite(x) else None
    if isinstance(x, np.integer):
        return int(x)
    return x


def method() -> dict:
    return {"thermal_fit_um": THERMAL_UM, "emissivity": EMISSIVITY, "thermal_model": "radiance = R e + 0.9 B(T), "
            "R constant over the window, T on a 0.25 K grid from 100 to 350 K, per pixel",
            "photometric": "I/F / (2 cos i / (cos i + cos e)), i = local incidence on the HAMO DTM",
            "max_incidence_deg": MAX_INC, "max_emission_deg": MAX_EMI, "bands_um": BANDS,
            "band_depth": "1 - band / straight continuum, window medians of spectra averaged over adjacent band pairs",
            "level_um": NORM_UM, "shape_um": STAT_UM, "slope_um": SLOPE_UM, "pseudo_spots": PSEUDO,
            "spike_rule": f"element residual > max({SPIKE_SIGMA} robust sigma of its band, {SPIKE_MIN})",
            "persistent_rule": f"median over lines and cubes of the sample-neighbour log residual > {BAD_LOG} "
                               f"and > {BAD_LOG} in at least {BAD_FRACTION:.0%} of cubes",
            "outlier_rule": f"|level-normalised I/F / cube median shape - 1| > max({OUTLIER_SIGMA} robust sigma "
                            f"of its band, {OUTLIER_MIN})",
            "solar_spectrum": SOLAR.name, "ground_correction_factor": "not applied (VIR_IR_CORRECTION_FACTOR is a "
            "per-band multiplier, which cancels in spot / ring ratios)"}


def haulani_rows() -> list[dict]:
    df = select(False)
    return df[overlaps(df, AREAS["haulani"])].to_dict("records")


def element_stats(row: dict) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(median over lines of the sample-neighbour log residual [sample, band], spike rate [sample, band], wl)."""
    label = cube_file(row)
    rad, wl, _ = read_qube(label, label.with_suffix(".QUB"))
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        med = np.nanmedian(residual(rad, spectral=False), 0)
    return med, spikes(rad).mean(0), wl


def measure_bad_channels(rows: list[dict]) -> dict:
    with ProcessPoolExecutor(2) as ex:
        stats = list(ex.map(element_stats, rows))
    res, rate, wl = np.array([s[0] for s in stats]), np.array([s[1] for s in stats]), stats[0][2]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        d = np.nanmedian(res, 0)
        frac = np.nanmean(np.abs(res) > BAD_LOG, 0)
    bad = (np.abs(np.nan_to_num(d)) > BAD_LOG) & (frac >= BAD_FRACTION)
    mean_rate = rate.mean(0)
    order = np.column_stack(np.unravel_index(np.argsort(mean_rate, axis=None)[::-1], mean_rate.shape))
    element = lambda s, b: {"sample": int(s), "band": int(b), "um": round(float(wl[b]), 3),  # noqa: E731
                            "median_log_residual": round(float(d[s, b]), 3), "spike_rate_mean": round(float(mean_rate[s, b]), 4),
                            "spike_rate_max_cube": round(float(rate[:, s, b].max()), 4),
                            "cubes_with_rate_over_5pct": int((rate[:, s, b] > 0.05).sum())}
    per_sample = np.bincount(np.argwhere(bad)[:, 0], minlength=bad.shape[0])
    return {
        "cubes": len(rows),
        "persistent": {"count": int(bad.sum()), "elements": np.argwhere(bad).tolist(),
                       "samples_with_most": [[int(s), int(per_sample[s])] for s in np.argsort(per_sample)[::-1][:12]],
                       "strongest": [element(s, b) for s, b in sorted(np.argwhere(bad).tolist(),
                                                                      key=lambda e: -abs(d[e[0], e[1]]))[:20]]},
        "spikes": {"fraction_of_all_values": float(rate.mean()),
                   "intermittent_top": [element(s, b) for s, b in order if not bad[s, b]][:20],
                   "sample_108_at_4.965um": element(108, int(np.argmin(np.abs(wl - 4.965)))),
                   "bands_with_most": [[round(float(wl[b]), 3), round(float(v), 4)]
                                       for b, v in sorted(enumerate(rate.mean((0, 1))), key=lambda e: -e[1])[:12]]},
    }


def usable_pixels(row: dict) -> int:
    g = geometry(row)
    return 0 if g is None else int((np.isfinite(g["lat"]) & (g["inc"] <= MAX_INC) & (g["emi"] <= MAX_EMI)).sum())


def random_spots(job: tuple[dict, int, int]) -> list[dict]:
    """`count` spots centred on random usable pixels of one cube, radius log-uniform between 0.3 pixel and three
    line steps, each with the default ring."""
    row, count, seed = job
    c = load(row, bad_elements(), True, solar())
    if c is None or not count:
        return []
    rng = np.random.default_rng(seed)
    lo = 0.3 * c["size"]["sample_step_m"] / 1000
    hi = 3 * np.nanmax([c["size"]["line_step_m"], c["size"]["sample_step_m"]]) / 1000
    out = []
    for _ in range(count):
        k = int(rng.integers(len(c["lat"])))
        r = float(np.exp(rng.uniform(np.log(lo), np.log(hi))))
        rec = compare(c, float(c["lat"][k]), float(c["lon"][k]), r, None, rng, detail=False)
        if rec["status"] != "ok":
            out.append({"phase": c["phase"], "status": rec["status"].split(" ")[0]})
            continue
        out.append({"phase": c["phase"], "status": "ok", "product": c["product"], "radius_km": r,
                    "spot_px": rec["spot_px"], "size_class": rec["size_class"], "z_level": rec["z_level"],
                    "level_sigma": rec["level_sigma"], "shape_rms_z": rec["shape_rms_z"], "dT_K": rec["dT_K"],
                    "slope_sigma": rec["slope_sigma"], "masked_fraction_spot": rec["masked_fraction_spot"],
                    **{f"bd{k}_{v}": rec["band_depth"][k][v] for k in BANDS for v in ("diff", "sigma", "z")}})
    return out


def pct(x: np.ndarray) -> dict:
    x = x[np.isfinite(x)]
    return {str(p): float(np.percentile(x, p)) for p in PCTS} | {"max": float(x.max())} if x.size else {}


def thresholds(df: pd.DataFrame) -> dict:
    """Per phase and spot pixel class: percentiles of |z_level|, shape RMS z and band-depth |z| of random spots,
    median errors, and the slope of each band-depth difference against the spot - ring temperature difference."""
    out = {}
    for phase, ph in df.groupby("phase"):
        out[phase] = {"by_size_class": {}, "bd_diff_per_K": {}}
        for k in BANDS:
            x, y = ph["dT_K"].to_numpy(), ph[f"bd{k}_diff"].to_numpy()
            ok = np.isfinite(x) & np.isfinite(y)
            for _ in range(5):  # 3-sigma clipped straight line
                a, b = np.polyfit(x[ok], y[ok], 1)
                r = y - (a * x + b)
                ok &= np.abs(r) < 3 * 1.4826 * np.nanmedian(np.abs(r[ok]))
            out[phase]["bd_diff_per_K"][k] = float(a)
        for cls in [size_class(lo) for lo, _ in CLASSES]:
            s = ph[ph["size_class"] == cls]
            if s.empty:
                continue
            out[phase]["by_size_class"][cls] = {
                "spots": len(s), "few_spots": len(s) < 1000,
                "abs_z_level": pct(s["z_level"].abs().to_numpy()), "shape_rms_z": pct(s["shape_rms_z"].to_numpy()),
                "abs_z_band_depth": {k: pct(s[f"bd{k}_z"].abs().to_numpy()) for k in BANDS},
                "median_level_sigma": float(s["level_sigma"].median()),
                "median_slope_sigma": float(s["slope_sigma"].median()),
                "masked_fraction_spot": pct(s["masked_fraction_spot"].to_numpy()),
                "median_band_depth_sigma": {k: float(s[f"bd{k}_sigma"].median()) for k in BANDS},
            }
    return out


def flags(rec: dict, ref: dict) -> dict:
    """Level and shape against the 99.9th percentiles of random Haulani spots of the same phase and size class;
    band-depth differences with the temperature trend of random spots removed."""
    th = ref.get("thresholds", {}).get(rec["phase"], {})
    cls = th.get("by_size_class", {}).get(rec["size_class"])
    for k, per_k in th.get("bd_diff_per_K", {}).items():
        rec["band_depth"][k]["diff_minus_temperature_trend"] = rec["band_depth"][k]["diff"] - per_k * rec["dT_K"]
    if cls is None:
        return rec | {"flag": None, "flag_note": f"no random Haulani spots for {rec['phase']}, class {rec['size_class']}"}
    lim_level, lim_shape = cls["abs_z_level"]["99.9"], cls["shape_rms_z"]["99.9"]
    lim_masked = cls["masked_fraction_spot"]["99.9"]
    out = rec | {"flag_level": abs(rec["z_level"]) > lim_level, "flag_shape": rec["shape_rms_z"] > lim_shape,
                 "flag_masked": rec["masked_fraction_spot"] > lim_masked,
                 "limits_99.9": {"abs_z_level": lim_level, "shape_rms_z": lim_shape, "masked_fraction_spot": lim_masked,
                                 "random_spots": cls["spots"]}}
    out["flag"] = out["flag_level"] or out["flag_shape"] or out["flag_masked"]
    notes = []
    if cls["few_spots"]:
        notes.append(f"threshold from only {cls['spots']} random spots")
    if not rec["flag_calibrated"]:
        notes.append("limits extrapolated: random spots used the default ring and radii up to three line steps")
    if notes:
        out["flag_note"] = "; ".join(notes)
    return out


def false_flag_rate(df: pd.DataFrame, th: dict) -> dict:
    """Share of the random spots, per phase, that any of the three flag tests picks out in one cube."""
    out = {}
    for phase, s in df.groupby("phase"):
        limit = lambda k: s["size_class"].map({c: v[k]["99.9"] for c, v in th[phase]["by_size_class"].items()})  # noqa: E731, B023
        hit = ((s["z_level"].abs() > limit("abs_z_level")) | (s["shape_rms_z"] > limit("shape_rms_z"))
               | (s["masked_fraction_spot"] > limit("masked_fraction_spot")))
        out[phase] = {"spots": len(s), "cubes": int(s["product"].nunique()), "any_flag_per_cube": float(hit.mean())}
    return out


def combine(recs: list[dict]) -> dict:
    """Per phase: inverse-variance mean of band-depth differences and of the level and slope over cubes."""
    out = {}
    for phase in sorted({r["phase"] for r in recs}):
        mine = [r for r in recs if r["phase"] == phase]
        mean = lambda v, s: (float(np.sum(v / s**2) / np.sum(1 / s**2)), float(np.sum(1 / s**2) ** -0.5))  # noqa: E731
        row = {"cubes": len(mine), "flagged_cubes": sum(bool(r.get("flag")) for r in mine),
               "dT_K_median": float(np.median([r["dT_K"] for r in mine]))}
        for key, sig in (("level", "level_sigma"), ("slope_1.2_to_2.2", "slope_sigma")):
            row[key], row[sig] = mean(np.array([r[key] for r in mine]), np.array([r[sig] for r in mine]))
        for k in BANDS:
            v = np.array([r["band_depth"][k]["diff"] for r in mine])
            s = np.array([r["band_depth"][k]["sigma"] for r in mine])
            row[f"bd{k}_diff"], row[f"bd{k}_sigma"] = mean(v, s)
            if "diff_minus_temperature_trend" in mine[0]["band_depth"][k]:
                row[f"bd{k}_diff_minus_temperature_trend"] = mean(
                    np.array([r["band_depth"][k]["diff_minus_temperature_trend"] for r in mine]), s)[0]
        out[phase] = row
    return out


# Published behaviour of Haulani's floor and bright ejecta against the surroundings (Tosi et al. 2017, LPSC 48
# abstract 1857; Tosi et al. 2018 Icarus 304, Ac-H-6 quadrangle; Tosi et al. 2018 MAPS, Haulani temperature).
EXPECTED = {"level": ("> 1", "level_sigma", "brighter"), "slope_1.2_to_2.2": ("< 0", "slope_sigma", "bluer slope"),
            "bd2.7_diff": ("< 0", "bd2.7_sigma", "weaker 2.7 um (Mg phyllosilicate) band"),
            "bd3.1_diff": ("< 0", "bd3.1_sigma", "weaker 3.06 um (NH4 phyllosilicate) band"),
            "bd3.95_diff": ("> 0", "bd3.95_sigma", "more carbonate"),
            "bd3.95_diff_minus_temperature_trend": ("> 0", "bd3.95_sigma", "more carbonate"),
            "dT_K_median": ("< 0", None, "cooler")}


def agrees(value: float, sigma: float | None, sign: str) -> str:
    """'yes' or 'no' when the value lies at least 2 sigma from the reference on one side, else 'not significant'
    (sign only when there is no sigma)."""
    op, ref = sign.split()
    off = value - float(ref)
    if sigma is not None and abs(off) < 2 * sigma:
        return "not significant"
    return "yes" if (off > 0) == (op == ">") else "no"


def haulani_test(rows: list[dict], ref: dict, sun: np.ndarray) -> tuple[dict, dict]:
    """Haulani's floor against distant terrain in every cube that covers it; also the thermal share per phase."""
    rng = np.random.default_rng(1)
    mask = bad_elements()
    tests = {f"r{t['radius_km']:g}km_ring{t['ring_km'][0]:g}-{t['ring_km'][1]:g}km": t for t in HAULANI_TESTS}
    recs, skipped, share = {name: [] for name in tests}, {name: {} for name in tests}, {}
    for row in rows:
        g = geometry(row)
        if g is None or np.nanmin(gc_km(*HAULANI, g["lat"], g["lon"])) > max(t["radius_km"] for t in HAULANI_TESTS):
            continue
        c = load(row, mask, True, sun)
        if c is None:
            continue
        share.setdefault(c["phase"], []).append(c["thermal_share"])
        for name, t in tests.items():
            rec = compare(c, *HAULANI, t["radius_km"], t["ring_km"], rng)
            if rec["status"] == "ok":
                recs[name].append(flags(rec, ref))
            else:
                skipped[name][c["product"]] = rec["status"]
    out = {}
    for name, mine in recs.items():
        summary = combine(mine)
        for phase, row in summary.items():
            row["agrees_with_published"] = {
                k: {"expected": f"{sign} ({what})", "measured": row[k], "sigma": row.get(sig),
                    "agrees": agrees(row[k], row.get(sig), sign)}
                for k, (sign, sig, what) in EXPECTED.items() if k in row}
        # Keep the full spectra only for the cube with the most spot pixels in each phase.
        keep = {max((r for r in mine if r["phase"] == p), key=lambda r: r["spot_px"])["product"] for p in summary}
        out[name] = {"spot": {"lat": HAULANI[0], "lon": HAULANI[1], **tests[name]}, "by_phase": summary,
                     "cubes": [r if r["product"] in keep else {k: v for k, v in r.items() if k not in
                               ("wavelength_um", "ratio", "ratio_sigma", "iof_spot", "iof_ring")} for r in mine],
                     "cubes_skipped": skipped[name]}
    thermal = {p: dict(zip([f"{x}um" for x in SHARE_UM], np.nanmedian(np.array(v), 0))) for p, v in share.items()}
    return out, thermal


def pixel_sizes(rows: list[dict]) -> dict:
    """Measured on the practice cubes; for every phase also the index slant distance times the measured IFOV."""
    meas, ratio = {}, []
    for row in rows:
        g = geometry(row)
        if g is None:
            continue
        use = np.isfinite(g["lat"]) & (g["inc"] <= MAX_INC) & (g["emi"] <= MAX_EMI)
        if use.sum() < 50:
            continue
        s = pixel_size(g["lat"], g["lon"], g["res"], use)
        meas.setdefault(VOLUMES[row["volume"]], []).append(s)
        ratio.append(s["ifov_m"] / (row["slant_km"] * 1000))
    ifov_rad = float(np.median(ratio))
    out = {"ifov_urad_measured": ifov_rad * 1e6}
    index = pd.concat([cube_list(v) for v in VOLUMES], ignore_index=True)
    for vol, phase in VOLUMES.items():
        sub = index[index["volume"] == vol]
        row = {"cubes_in_index": len(sub), "ifov_m_from_index_median": float(sub["slant_km"].median() * 1000 * ifov_rad),
               "ifov_m_from_index_10_90pct": [float(sub["slant_km"].quantile(q) * 1000 * ifov_rad) for q in (0.1, 0.9)]}
        if phase in meas:
            m = pd.DataFrame(meas[phase])
            row |= {"practice_cubes": len(m), **{f"{k}_median": float(m[k].median()) for k in m.columns}}
            line = row["line_step_m_median"]
            row["smallest_spot"] = (
                f"one pixel, {row['ifov_m_median']:.0f} m across; lines are {line:.0f} m apart, so a spot narrower "
                f"than about {line:.0f} m can fall between lines and be missed. A spot smaller than a pixel is "
                f"diluted by the fraction of the pixel it fills.")
        else:
            row["smallest_spot"] = (f"about one pixel, {row['ifov_m_from_index_median']:.0f} m across (from the "
                                    f"index); line spacing not measured, no practice cubes in this phase")
        out[phase] = row
    return out


def practice(n_spots: int) -> dict:
    rows = haulani_rows()
    with ThreadPoolExecutor(2) as ex:
        list(ex.map(cube_file, rows))
    sun = solar()
    out = {"set": "practice", "area": "Haulani box", "cubes": len(rows), "method": method()}
    print(f"{len(rows)} cubes; bad channels", flush=True)
    out["bad_channels"] = measure_bad_channels(rows)
    RESULT.parent.mkdir(parents=True, exist_ok=True)
    RESULT.write_text(json.dumps(tidy(out), indent=1))  # load() reads the mask from here
    usable = {r["product"]: usable_pixels(r) for r in rows}
    jobs = []
    for phase in sorted({VOLUMES[r["volume"]] for r in rows}):
        mine = [r for r in rows if VOLUMES[r["volume"]] == phase]
        total = sum(usable[r["product"]] for r in mine)
        jobs += [(r, round(n_spots * usable[r["product"]] / total), i) for i, r in enumerate(mine) if total]
    print(f"random spots: {sum(j[1] for j in jobs)}", flush=True)
    with ProcessPoolExecutor(2) as ex:
        recs = [r for part in ex.map(random_spots, jobs) for r in part]
    df = pd.DataFrame(recs)
    df.to_csv(VIR / "spectra_random_spots.csv", index=False)
    ok = df[df["status"] == "ok"]
    out["random_spots"] = {p: {"requested": int(sum(j[1] for j in jobs if VOLUMES[j[0]["volume"]] == p)),
                               "measured": int((ok["phase"] == p).sum()),
                               "not_measured": {k: int(v) for k, v in df[(df["phase"] == p) & (df["status"] != "ok")]
                                                ["status"].value_counts().items()}}
                           for p in sorted(df["phase"].unique())}
    out["thresholds"] = thresholds(ok)
    out["false_flag_rate"] = false_flag_rate(ok, out["thresholds"])
    print("Haulani test", flush=True)
    out["haulani_test"], out["thermal_share_median"] = haulani_test(rows, out, sun)
    out["pixel_size_by_phase"] = pixel_sizes(rows)
    RESULT.write_text(json.dumps(tidy(out), indent=1))
    return out


# --- one candidate ----------------------------------------------------------------------------


def spot(lat: float, lon: float, radius_km: float, ring: tuple[float, float] | None = None, phase: str | None = None,
         open_main: bool = False, detail: bool = True) -> dict:
    """Spectrum of a spot against its surroundings in every VIR IR cube covering it (see the module docstring)."""
    lon %= 360.0
    if not open_main and blind_mask(np.array([lat]), np.array([lon]))[0]:
        raise SystemExit("point in the Ahuna region, Ahuna box or Occator box: closed until the freeze (--open-main)")
    ref = json.loads(RESULT.read_text())
    mask, sun = bad_elements(), solar()
    df = select(open_main)
    if phase:
        df = df[df["volume"].map(VOLUMES) == phase]
    half = np.degrees((radius_km + 2.0) / R_KM)
    wide = half / max(np.cos(np.radians(lat)), 0.05)
    df = df[overlaps(df, (lat - half, lat + half, (lon - wide) % 360, (lon + wide) % 360))]
    rng = np.random.default_rng(0)
    cubes, other = [], {}
    for row in df.to_dict("records"):
        g = geometry(row)
        if g is None:
            other[row["product"]] = "no geometry"
            continue
        near = gc_km(lat, lon, g["lat"], g["lon"])
        if not np.isfinite(near).any() or np.nanmin(near) > radius_km + 0.75 * np.nanmedian(g["res"]) / 1000:
            continue
        c = load(row, mask, not open_main, sun)
        if c is None:
            other[row["product"]] = "too few usable pixels"
            continue
        rec = compare(c, lat, lon, radius_km, ring, rng, detail)
        if rec["status"] == "ok":
            cubes.append(flags(rec, ref))
        else:
            other[row["product"]] = rec["status"]
    return tidy({"lat": lat, "lon": lon, "radius_km": radius_km, "ring_km": ring, "phase": phase,
                 "cubes_measured": len(cubes), "cubes_flagged": sum(bool(r.get("flag")) for r in cubes),
                 "by_phase": combine(cubes), "cubes": cubes, "cubes_not_measured": other,
                 "pixel_size_by_phase": ref.get("pixel_size_by_phase")})


def main() -> None:
    ap = argparse.ArgumentParser(description="VIR spot / surroundings spectra (plan 3.7, Phase 7)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("practice", help="bad channels, random Haulani spots, Haulani test")
    p.add_argument("--spots", type=int, default=12000, help="random spots per phase")
    s = sub.add_parser("spot", help="one spot against its surroundings")
    s.add_argument("lat", type=float)
    s.add_argument("lon", type=float, help="degrees east, 0-360")
    s.add_argument("radius_km", type=float)
    s.add_argument("--ring", type=float, nargs=2, metavar=("IN_KM", "OUT_KM"),
                   help="default: inner max(2r, r + one line step), width max(2r, three line steps)")
    s.add_argument("--phase", choices=sorted(set(VOLUMES.values())))
    s.add_argument("--open-main", action="store_true", help="allowed only after the freeze")
    s.add_argument("--brief", action="store_true", help="omit the spectra arrays")
    s.add_argument("--out", type=Path, help="write JSON here instead of stdout")
    a = ap.parse_args()
    if a.cmd == "practice":
        out = practice(a.spots)
        print(json.dumps(tidy({k: out[k] for k in ("haulani_test", "pixel_size_by_phase", "thermal_share_median")}),
                         indent=1)[:20000])
        return
    out = spot(a.lat, a.lon, a.radius_km, tuple(a.ring) if a.ring else None, a.phase, a.open_main, not a.brief)
    text = json.dumps(out, indent=1)
    if a.out:
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(text)
    else:
        print(text)


if __name__ == "__main__":
    main()

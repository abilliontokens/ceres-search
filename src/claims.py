"""Claim tests C1 (is Ahuna Mons a pyramid), C2 (is the neighbouring crater an
inverted copy of Ahuna) and C3 (Occator square), Plan 3.12 and Phase 8.

Usage (on the server, in the repo root):
  .venv/bin/python src/claims.py synth [--workers 4]        C1 gate on synthetic data
  .venv/bin/python src/claims.py synth --n-pyr 100 --n-dome 100 --n-blur 0 --n-hard 0 --seed 914000000 --holdout
  .venv/bin/python src/claims.py c2-controls                control craters only
  .venv/bin/python src/claims.py c3-trial                   C3 frame test and chance control on Haulani
  .venv/bin/python src/claims.py c1 --open-main
  .venv/bin/python src/claims.py c2 --open-main
  .venv/bin/python src/claims.py domes --open-main          10 named reference domes
  .venv/bin/python src/claims.py c3 --open-main

C1: height above a robust plane through the 13 to 20 km annulus (which removes
the ellipsoid tilt), an elliptical dome (M1) against polyhedral cones with 3 to
6 faces and an optional flat top (M2), 20 random starts each. The 8-sector
cross-validation refits each model from its full-data optimum with one
azimuthal eighth held out; the best M2 has the fewest faces within 1 percent
of the lowest cross-validated RMS. Fits run on the DTM block-medianed to 0.25 km.
c1 and domes then test synthetic pyramids of the target's fitted size and slope
with noise at the target's own roughness: "pyramid-like" if both criteria pass,
"dome-like" if they fail and at least 90 percent of the matched pyramids pass,
otherwise "inconclusive". c1 runs on the DLR 32 m DTM and, as a check, on the
HAMO DTM; if the two verdicts differ the verdict is "inconclusive".

C2: 64 by 64 fields; S is the largest Pearson r over rotations (5 degree
steps), mirroring and five scales. c2-controls never opens Ahuna or Crater B.
c2 also reports the D2 percentiles of Ahuna's and Crater B's global tiles. The
neighbour is masked out of both fields (and of every control, as a phantom at the same
offset), so the two fields do not contaminate each other.

C3: D2 percentile of the square's global tile among the practice tiles, and the
number of Framing Camera frames with different Sun azimuths that show the
square's two edge directions, compared with the same test at 200 spots in the
Occator crater box whose Canny edge density matches the square's within 20 percent.

c1, c2, c3 and domes refuse to run without --open-main (used after the freeze).
"""
from __future__ import annotations

import argparse
import json
import multiprocessing
import time
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import ndimage, sparse
from scipy.optimize import least_squares

from diskguard import wait_for_memory
from frames import AHUNA_LATLON, CRATER_B, index, select_all
from pds import DATA, R_KM, gc_km, read_craters, read_gazetteer, read_map

ROOT = Path(__file__).resolve().parent.parent
HAMO_DTM = "CE_HAMO_G_00N_180E_EQU_DTM"
AHUNA_DTM = "CE_LAMO_L_AHUNAMONS_EQU_DTM"
OCCATOR_DTM = "CE_LAMO_L_OCCATOR_EQU_DTM"
HAULANI_DTM = "CE_LAMO_L_HAULANI_EQU_DTM"
REFERENCE_DOMES = ["Lughnasa Tholus", "Dalien Tholus", "Wangala Tholus", "Liberalia Mons", "Cosecha Tholus",
                   "Kwanzaa Tholus", "Aymuray Tholi", "Hosil Tholus", "Mikeli Tholus", "Yamor Mons"]
AHUNA_D_KM = 20.0
FIT_SPACING_KM = 0.25
CV_GAIN_MIN = 0.20
EDGE_RATIO_MIN = 3.0
MATCH_MIN_RATE = 0.9
ROUGH_SIGMA_KM = 2.0


# --- base plane -----------------------------------------------------------------------------

def robust_plane(x, y, z, n_iter=4):
    """z = c0 + c1 x + c2 y with 3-sigma (1.4826 MAD) clipping; NaN ignored."""
    x, y, z = (np.asarray(a, float).ravel() for a in (x, y, z))
    ok = np.isfinite(z)
    A = np.column_stack([np.ones(ok.sum()), x[ok], y[ok]])
    z = z[ok]
    keep = np.ones(len(z), bool)
    for _ in range(n_iter):
        coef = np.linalg.lstsq(A[keep], z[keep], rcond=None)[0]
        r = z - A @ coef
        med = np.median(r[keep])
        mad = 1.4826 * np.median(np.abs(r[keep] - med))
        if mad <= 0:
            break
        new = np.abs(r - med) < 3.0 * mad
        if (new == keep).all():
            break
        keep = new
    return coef


def plane_eval(coef, x, y):
    return coef[0] + coef[1] * x + coef[2] * y


def block_median(a, f):
    if f <= 1:
        return a
    n, m = a.shape[0] // f, a.shape[1] // f
    return np.nanmedian(a[: n * f, : m * f].reshape(n, f, m, f), axis=(1, 3))


# --- C1 models, unit height; the height h0 is solved in closed form --------------------------

DOME_LO = np.array([-4, -4, 3, 0.35, -np.pi, 0.4, 0.3])
DOME_HI = np.array([4, 4, 26, 1.0, 2 * np.pi, 5, 5])


def dome_unit(p, x, y):
    """(1 - r^p)^q over an ellipse: centre, semi-axis a, axis ratio k, angle th."""
    cx, cy, a, k, th, pp, qq = p
    dx, dy = x - cx, y - cy
    u = np.cos(th) * dx + np.sin(th) * dy
    v = -np.sin(th) * dx + np.cos(th) * dy
    r = np.sqrt(u * u + (v / k) ** 2) / a
    return np.clip(1.0 - r ** pp, 0.0, None) ** qq


def cone_unit(p, x, y):
    """Polyhedral cone min(clip(1 - max_j n_j.(x - c) / s_j, 0), top).

    p = [cx, cy, top, angle_1..angle_N, support_1..support_N]."""
    n = (len(p) - 3) // 2
    dx, dy = x - p[0], y - p[1]
    t = None
    for al, s in zip(p[3:3 + n], p[3 + n:]):
        tj = (np.cos(al) * dx + np.sin(al) * dy) / s
        t = tj if t is None else np.maximum(t, tj, out=t)
    return np.minimum(np.clip(1.0 - t, 0.0, None), p[2])


def _solve_h0(u, z):
    d = float(u @ u)
    return max(0.0, float(u @ z) / d) if d > 0 else 0.0


def _fit(unit, p0, lo, hi, x, y, z, max_nfev):
    def resid(p):
        u = unit(p, x, y)
        return z - _solve_h0(u, z) * u

    r = least_squares(resid, np.clip(p0, lo, hi), bounds=(lo, hi), method="trf", max_nfev=max_nfev,
                      xtol=1e-8, ftol=1e-8)
    u = unit(r.x, x, y)
    return {"params": r.x, "h0": _solve_h0(u, z), "rms": float(np.sqrt(np.mean(r.fun ** 2))), "lo": lo, "hi": hi}


def _screen_then_polish(unit, starts, x, y, z):
    """starts = [(p0, lo, hi)]; short fits from all, long fits from the best two."""
    found = sorted((_fit(unit, p0, lo, hi, x, y, z, 40) for p0, lo, hi in starts), key=lambda d: d["rms"])
    return min((_fit(unit, c["params"], c["lo"], c["hi"], x, y, z, 300) for c in found[:2]), key=lambda d: d["rms"])


def fit_models(x, y, z, n_starts, rng):
    """(best dome, {N: best cone} for N = 3..6)."""
    r_mean = float(np.mean(np.hypot(x, y)))
    starts = [(np.array([rng.uniform(-1.5, 1.5), rng.uniform(-1.5, 1.5), r_mean * rng.uniform(1.0, 2.0),
                         rng.uniform(0.45, 1.0), rng.uniform(0, np.pi), rng.uniform(0.8, 2.5),
                         rng.uniform(0.8, 2.2)]), DOME_LO, DOME_HI) for _ in range(n_starts)]
    m1 = _screen_then_polish(dome_unit, starts, x, y, z)
    high = z > 0.15 * np.nanmax(z)
    hx, hy = x[high], y[high]
    cones = {}
    for n in (3, 4, 5, 6):
        starts = []
        for _ in range(n_starts):
            al = rng.uniform(0, 2 * np.pi) + np.arange(n) * 2 * np.pi / n
            s = np.array([np.percentile(np.cos(a) * hx + np.sin(a) * hy, 98) for a in al])
            s = np.clip(s * rng.uniform(0.9, 1.35, n), 2.0, 28.0)
            top = rng.uniform(0.6, 1.0)
            p0 = np.concatenate([rng.uniform(-1.5, 1.5, 2), [top], al, s])
            # face normals may turn by up to one face spacing from their start
            lo = np.concatenate([[-4, -4, 0.05], al - 2 * np.pi / n, np.full(n, 1.5)])
            hi = np.concatenate([[4, 4, 1.0], al + 2 * np.pi / n, np.full(n, 30.0)])
            starts.append((p0, lo, hi))
        cones[n] = _screen_then_polish(cone_unit, starts, x, y, z)
    return m1, cones


def sector_cv(unit, best, x, y, z):
    """Pooled RMS over 8 azimuthal sectors, each predicted by a warm refit without it."""
    sector = np.floor((np.arctan2(y, x) + np.pi) / (np.pi / 4)).astype(int) % 8
    sq = 0.0
    for s in range(8):
        te = sector == s
        if not te.any():
            continue
        fit = _fit(unit, best["params"], best["lo"], best["hi"], x[~te], y[~te], z[~te], 100)
        sq += float(np.sum((z[te] - fit["h0"] * unit(fit["params"], x[te], y[te])) ** 2))
    return float(np.sqrt(sq / len(z)))


def edge_ratio(h, X, Y, cone, footprint):
    """Mean |Laplacian| of the sigma-2-px DTM on the fitted face edges over that on the other flank pixels.

    Flank means the fitted cone's height between 0.12 and 0.88 (below the flat top), which keeps the
    foot and top creases out of both sets. h rows run north to south; X, Y are km coordinates."""
    lap = np.abs(ndimage.laplace(ndimage.gaussian_filter(np.nan_to_num(h), 2.0)))
    p = cone["params"]
    n = (len(p) - 3) // 2
    order = np.argsort(p[3:3 + n] % (2 * np.pi))
    al, s = p[3:3 + n][order], p[3 + n:][order]
    normals = np.column_stack([np.cos(al), np.sin(al)])
    grads = normals / s[:, None]
    edges = np.zeros(h.shape, bool)
    x0, y0, step = X[0, 0], Y[0, 0], X[0, 1] - X[0, 0]
    radii = np.arange(step, 30.0, step / 2)
    for j in range(n):
        k = (j + 1) % n
        dg = grads[j] - grads[k]
        d = np.array([-dg[1], dg[0]]) / np.hypot(*dg)  # direction where faces j and k tie
        if d @ (normals[j] + normals[k]) < 0:
            d = -d
        frac = 1.0 - radii * (d @ grads[j])
        r = radii[(frac > max(0.12, 1.0 - p[2] - 0.02)) & (frac < 0.88)]
        col = np.round((p[0] + d[0] * r - x0) / step).astype(int)
        row = np.round((y0 - p[1] - d[1] * r) / step).astype(int)
        ok = (row >= 0) & (row < h.shape[0]) & (col >= 0) & (col < h.shape[1])
        edges[row[ok], col[ok]] = True
    u = cone_unit(p, X, Y)
    flank = footprint & (u > 0.12) & (u < min(0.88, p[2] - 0.02))
    edges &= flank
    flank &= ~ndimage.binary_dilation(edges, iterations=2)
    if edges.sum() < 8 or flank.sum() < 50:
        return float("nan")
    return float(lap[edges].mean() / lap[flank].mean())


def analyse_heightfield(z, px_km, py_km, summit_rc, crater_b_xy=None, n_starts=20, seed=0, extras=None):
    """C1 on a DTM window (rows north to south). Coordinates are km east and north of the summit."""
    t0 = time.time()
    rows, cols = np.indices(z.shape)
    x = (cols - summit_rc[1]) * px_km
    y = (summit_rc[0] - rows) * py_km
    r = np.hypot(x, y)
    ann = np.isfinite(z) & (r >= 13.0) & (r <= 20.0)
    if crater_b_xy is not None:
        ann &= np.hypot(x - crater_b_xy[0], y - crater_b_xy[1]) > 12.0
    coef = robust_plane(x[ann], y[ann], z[ann])
    h = z - plane_eval(coef, x, y)

    f = max(1, int(round(FIT_SPACING_KM / px_km)))
    hd = block_median(h, f)
    step = px_km * f  # px_km == py_km up to cos(latitude); y uses its own spacing below
    step_y = py_km * f
    x0 = float(x[0, 0] + px_km * (f - 1) / 2)
    y0 = float(y[0, 0] - py_km * (f - 1) / 2)
    X = x0 + np.arange(hd.shape[1])[None, :] * step + 0 * hd
    Y = y0 - np.arange(hd.shape[0])[:, None] * step_y + 0 * hd

    lab, _ = ndimage.label(hd > 200.0)
    near_summit = np.where(lab > 0, np.hypot(X, Y), np.inf)
    footprint = lab == lab.flat[int(np.argmin(near_summit))]
    sel = np.isfinite(hd) & ndimage.binary_dilation(footprint, iterations=max(1, int(round(2.0 / step))))
    xs, ys, zs = X[sel], Y[sel], hd[sel].astype(float)

    rng = np.random.default_rng(seed)
    m1, cones = fit_models(xs, ys, zs, n_starts, rng)
    cvs = {n: sector_cv(cone_unit, c, xs, ys, zs) for n, c in cones.items()}
    # Fewest faces within 1 percent of the lowest CV RMS: a redundant face ties on RMS but adds a false edge.
    best_n = min(n for n in cvs if cvs[n] <= 1.01 * min(cvs.values()))
    m2 = cones[best_n]
    cv1 = sector_cv(dome_unit, m1, xs, ys, zs)
    cv2 = cvs[best_n]
    ratio = edge_ratio(hd, X, Y, m2, footprint)

    def pack(m):
        return {"params": [float(v) for v in m["params"]], "h0": m["h0"], "rms": m["rms"]}

    gain = 1.0 - cv2 / cv1
    if extras is not None:
        extras.update(h=hd, X=X, Y=Y, m1=m1, m2=m2, cv1=cv1, cv2=cv2, crater_b_xy=crater_b_xy)
    flagged = bool(gain >= CV_GAIN_MIN and ratio >= EDGE_RATIO_MIN)
    return {
        "base_plane_coef": [float(v) for v in coef], "downsample_factor": f, "fit_spacing_km": step,
        "n_fit_points": int(sel.sum()), "footprint_km2": float(footprint.sum() * step * step_y),
        "peak_height_m": float(np.nanmax(hd[footprint])),
        "m1": pack(m1), "m1_cv_rms": cv1,
        "m2_rms_by_n": {str(n): c["rms"] for n, c in cones.items()},
        "m2_cv_rms_by_n": {str(n): v for n, v in cvs.items()},
        "m2_best": {"n_faces": (len(m2["params"]) - 3) // 2, **pack(m2)}, "m2_cv_rms": cv2,
        "cv_improvement": gain, "edge_laplacian_ratio": ratio, "pyramid_like": flagged,
        "verdict": "pyramid-like" if flagged else "dome-like", "runtime_s": time.time() - t0,
    }


# --- DTM sampling -----------------------------------------------------------------------------

def _spacings_km(grid, lat):
    """(east, north) km per pixel of an equirectangular grid at this latitude."""
    north = grid.m_per_px / 1000.0
    return north * float(np.cos(np.radians(lat))), north


def extract_window(prod, lat, lon, half_km=23.0, summit_km=8.0, wrap=False):
    """Square window around a point: (z, px_km, py_km, summit_rc, (line0, samp0)).

    summit_rc is the highest pixel within summit_km of the point. wrap=True reads a global
    equirectangular map across the 0/360 edge (C2)."""
    px, py = _spacings_km(prod.grid, lat)
    lc, sc = prod.grid.to_pix(lat, lon)
    nl, ns = 2 * int(np.ceil(half_km / py)) + 1, 2 * int(np.ceil(half_km / px)) + 1
    l0, s0 = int(round(float(lc))) - nl // 2, int(round(float(sc))) - ns // 2
    z = wrapped_window(prod, l0, l0 + nl, s0, s0 + ns) if wrap else prod.window(l0, l0 + nl, s0, s0 + ns)
    rows, cols = np.indices(z.shape)
    near = np.where((np.hypot((rows - nl // 2) * py, (cols - ns // 2) * px) <= summit_km) & np.isfinite(z),
                    z, -np.inf)
    rc = np.unravel_index(int(np.argmax(near)), z.shape)
    return z, px, py, (int(rc[0]), int(rc[1])), (l0, s0)


def analyse_product(prod, lat, lon, crater_b=None, diameter_km=AHUNA_D_KM, **kw):
    """C1 on a mountain in a DTM product. Larger or smaller mountains are scaled to Ahuna's size."""
    scale = diameter_km / AHUNA_D_KM
    z, px, py, rc, (l0, s0) = extract_window(prod, lat, lon, 23.0 * scale, 8.0 * scale, wrap=True)
    cb_xy = None
    if crater_b is not None:
        bl, bs = prod.grid.to_pix(*crater_b)
        cb_xy = ((float(bs) - s0 - rc[1]) * px / scale, (l0 + rc[0] - float(bl)) * py / scale)
    out = analyse_heightfield(z, px / scale, py / scale, rc, cb_xy, **kw)
    slat, slon = prod.grid.to_latlon(l0 + rc[0], s0 + rc[1])
    return out | {"summit_latlon": [float(slat), float(slon)], "horizontal_scale": scale}


# --- C1 verdict: could a pyramid like this one have been recognised on ground like this? -----------

def highpass_rms(a, mask, step_km):
    """RMS of a about its ROUGH_SIGMA_KM Gaussian mean, both computed inside the mask only."""
    m = mask & np.isfinite(a)
    sigma = ROUGH_SIGMA_KM / step_km
    w = ndimage.gaussian_filter(m.astype(float), sigma, mode="constant")
    smooth = ndimage.gaussian_filter(np.where(m, a, 0.0), sigma, mode="constant") / np.maximum(w, 1e-9)
    return float(np.sqrt(np.mean((a[m] - smooth[m]) ** 2)))


def _annulus(X, Y, crater_b_xy=None):
    r = np.hypot(X, Y)
    ann = (r >= 13.0) & (r <= 20.0)
    if crater_b_xy is not None:
        ann &= np.hypot(X - crater_b_xy[0], Y - crater_b_xy[1]) > 12.0
    return ann


def _flank(unit):
    """The band of a fitted model (unit height) between the foot and the top creases."""
    return (unit > 0.12) & (unit < min(0.88, float(unit.max()) - 0.02))


def target_roughness(extras, patches):
    """Target roughness in the annulus and on the flanks of the better model, and the factor
    that scales the noise patches to the larger of the two, both measured the same way."""
    h, X, Y = extras["h"], extras["X"], extras["Y"]
    dome_better = extras["cv1"] <= extras["cv2"]
    fit, unit = (extras["m1"], dome_unit) if dome_better else (extras["m2"], cone_unit)
    resid = h - fit["h0"] * unit(fit["params"], X, Y)
    step = float(X[0, 1] - X[0, 0])
    sx, sy = _frame_xy()
    masks = {"annulus": (h, _annulus(X, Y, extras["crater_b_xy"]), _annulus(sx, sy)),
             "flank": (resid, _flank(unit(fit["params"], X, Y)), _flank(unit(fit["params"], sx, sy)))}
    out = {"better_model": "dome" if dome_better else "cone"}
    for name, (field, mask, syn_mask) in masks.items():
        out[f"{name}_rms_m"] = highpass_rms(field, mask, step)
        out[f"{name}_noise_rms_m"] = float(np.mean([highpass_rms(p, syn_mask, SYN_STEP) for p in patches]))
    name = max(("annulus", "flank"), key=lambda k: out[f"{k}_rms_m"])
    out["roughness_m"] = out[f"{name}_rms_m"]
    out["noise_scale"] = out["roughness_m"] / out[f"{name}_noise_rms_m"]
    return out


def pyramid_spec(cone):
    """Base area, elongation, height and flat-top fraction of the fitted cone."""
    X, Y = _frame_xy()
    base = cone_unit(cone["params"], X, Y) > 0
    ev = np.linalg.eigvalsh(np.cov(np.vstack([X[base], Y[base]])))
    return {"base_km2": float(base.sum()) * SYN_STEP ** 2, "axis_ratio": float(np.sqrt(ev[0] / ev[1])),
            "h0_m": float(cone["h0"]), "flat": float(np.clip(1.0 - cone["params"][2], 0.0, 0.6))}


def matched_pyramid(rng, spec):
    """4- or 5-face pyramid with the target's base area, elongation, apex height and flat top."""
    X, Y = _frame_xy()
    n = int(rng.choice([4, 5]))
    a = float(np.sqrt(spec["base_km2"] / (n / 2 * np.sin(2 * np.pi / n) * spec["axis_ratio"])))
    b = a * spec["axis_ratio"]
    ang = 2 * np.pi * (np.arange(n) + rng.uniform(-0.2, 0.2, n)) / n
    rot = rng.uniform(0, np.pi)
    cr, sr = np.cos(rot), np.sin(rot)
    verts = np.column_stack([a * np.cos(ang), b * np.sin(ang)]) @ np.array([[cr, sr], [-sr, cr]])
    z, _ = _faceted(X, Y, verts, rng.uniform(-0.1, 0.1, 2) * b, spec["h0_m"], spec["flat"])
    return z


def _matched_case(task):
    spec, scale, blur_km, i, seed, n_starts = task
    wait_for_memory()
    rng = np.random.default_rng(seed)
    z = matched_pyramid(rng, spec)
    if blur_km > 0:
        z = ndimage.gaussian_filter(z, blur_km / SYN_STEP)
    z = z + scale * _noise(_PATCHES["match"], i)
    return analyse_heightfield(z, SYN_STEP, SYN_STEP, _summit(z), n_starts=n_starts, seed=seed)["pyramid_like"]


def width_at(blurs_km, rates, level):
    """Edge blur sigma (km) where the flagged rate first falls below level; None if it never does."""
    for i, rate in enumerate(rates):
        if rate < level:
            if i == 0:
                return 0.0
            return float(np.interp(level, [rate, rates[i - 1]], [blurs_km[i], blurs_km[i - 1]]))
    return None


def c1_verdict(flagged, matched_rate):
    if flagged:
        return "pyramid-like"
    return "dome-like" if matched_rate >= MATCH_MIN_RATE else "inconclusive"


def combined_verdict(primary, check):
    """The DLR verdict stands only if the HAMO check agrees."""
    return primary if primary == check else "inconclusive"


def matched_test(extras, workers, n_first=50, n_sweep=30, blurs_km=(0.0, 0.125, 0.25, 0.375, 0.5, 0.75, 1.0),
                 n_starts=20, seed0=731000000):
    """Flagged rate of pyramids matched to the target, with growing edge blur until under 50 percent."""
    _PATCHES["match"] = haulani_patches()[0]
    rough = target_roughness(extras, _PATCHES["match"])
    spec = pyramid_spec(extras["m2"])
    done, rates, counts = [], [], []
    with ProcessPoolExecutor(workers, mp_context=multiprocessing.get_context("fork")) as ex:
        for k, blur in enumerate(blurs_km):
            n = n_first if k == 0 else n_sweep
            flags = list(ex.map(_matched_case, [(spec, rough["noise_scale"], blur, i, seed0 + 1000 * k + i, n_starts)
                                                for i in range(n)]))
            done.append(blur)
            rates.append(float(np.mean(flags)))
            counts.append(f"{sum(flags)}/{n}")
            print("matched pyramids, edge blur", blur, "km:", counts[-1], flush=True)
            if rates[-1] < 0.5:
                break
    return {"roughness": rough, "spec": spec, "blur_sigma_km": done, "flagged": counts, "rate_sharp": rates[0],
            "edge_width_below_90pct_km": width_at(done, rates, 0.9),
            "edge_width_below_50pct_km": width_at(done, rates, 0.5)}


def c1_on_target(prod, lat, lon, workers, **kw):
    """analyse_product plus the matched-pyramid test and the three-way verdict."""
    extras = {}
    out = analyse_product(prod, lat, lon, extras=extras, **kw)
    out["matched"] = matched_test(extras, workers)
    out["verdict"] = c1_verdict(out["pyramid_like"], out["matched"]["rate_sharp"])
    return out


# --- C1 synthetic gate ------------------------------------------------------------------------

SYN_STEP = 0.25
SYN_HALF = 22.0
SYN_N = int(round(2 * SYN_HALF / SYN_STEP)) + 1


def _haulani_windows(a, w):
    """Plane-removed w by w windows of a, flattest first: (std, row, col, window)."""
    rows, cols = np.indices((w, w))
    out = []
    for r in range(0, a.shape[0] - w, w // 2):
        for c in range(0, a.shape[1] - w, w // 2):
            d = a[r:r + w, c:c + w]
            if np.isfinite(d).all():
                flat = (d - plane_eval(robust_plane(cols, rows, d), cols, rows)).astype(np.float32)
                out.append((float(flat.std()), r, c, flat))
    return sorted(out, key=lambda t: t[0])


def haulani_patches(n_patch=8, flat_km=11.0, flat_fraction=0.05, seed=0, holdout=False):
    """Noise fields of the synthetic grid size from the Haulani DLR DTM.

    fine (the gate noise): overlapping Hann-weighted mosaic of the flattest 5 percent
    of 11 km windows. full (hard series): the flattest 44 km windows, all relief.
    holdout: instead use the next flattest windows that share no pixel with those."""
    prod = read_map(DATA / "maps" / f"{HAULANI_DTM}.IMG")
    f = int(round(SYN_STEP * 1000 / prod.grid.m_per_px))
    a = block_median(prod.window(0, prod.data.shape[0], 0, prod.data.shape[1]), f)
    w = int(round(flat_km / SYN_STEP)) // 2 * 2
    flat = _haulani_windows(a, w)
    used = flat[: max(20, int(flat_fraction * len(flat)))]
    if holdout:
        flat = [t for t in flat[len(used):] if all(abs(t[1] - u[1]) >= w or abs(t[2] - u[2]) >= w for u in used)]
    flat = flat[: len(used)]
    hann = np.sin(np.pi * (np.arange(w) + 0.5) / w) ** 2
    weight = np.outer(hann, hann).astype(np.float32)
    rng = np.random.default_rng(seed)
    fine = []
    for _ in range(n_patch):
        acc = np.zeros((SYN_N + 2 * w, SYN_N + 2 * w), np.float32)
        norm = np.zeros_like(acc)
        for r in range(0, SYN_N + w, w // 2):
            for c in range(0, SYN_N + w, w // 2):
                piece = np.rot90(flat[rng.integers(len(flat))][3], rng.integers(4))
                if rng.integers(2):
                    piece = piece.T
                acc[r:r + w, c:c + w] += weight * piece
                norm[r:r + w, c:c + w] += weight ** 2
        fine.append(acc[w:w + SYN_N, w:w + SYN_N] / np.sqrt(norm[w:w + SYN_N, w:w + SYN_N]))
    wide = _haulani_windows(a, SYN_N)
    full = []
    for c in wide:
        if all(abs(c[1] - p[1]) >= SYN_N or abs(c[2] - p[2]) >= SYN_N for p in full):
            full.append(c)
    full = [p[3] for p in full[:n_patch]]
    info = {"dtm": HAULANI_DTM, "flat_window_km": w * SYN_STEP, "n_flat_windows": len(flat),
            "flat_window_std_m": [round(flat[0][0], 1), round(flat[-1][0], 1)],
            "fine_std_m": [round(float(x.std()), 1) for x in fine],
            "full_std_m": [round(float(x.std()), 1) for x in full]}
    return fine, full, info


def _frame_xy():
    ax = np.arange(SYN_N) * SYN_STEP - SYN_HALF
    return np.meshgrid(ax, ax[::-1])  # row 0 is north


def synth_pyramid(rng):
    """4- or 5-face pyramid of Ahuna's size (about 21 by 13 km, 4 km high), optional flat top."""
    X, Y = _frame_xy()
    n = int(rng.choice([4, 5]))
    a, b = rng.uniform(9.5, 11.5), rng.uniform(5.8, 7.5)
    ang = 2 * np.pi * (np.arange(n) + rng.uniform(-0.2, 0.2, n)) / n
    rot = rng.uniform(0, np.pi)
    cr, sr = np.cos(rot), np.sin(rot)
    verts = np.column_stack([a * np.cos(ang), b * np.sin(ang)]) @ np.array([[cr, sr], [-sr, cr]])
    apex = rng.uniform(-1.0, 1.0, 2)
    h0, flat = rng.uniform(3600, 4600), rng.uniform(0.0, 0.3)
    z, slopes = _faceted(X, Y, verts, apex, h0, flat)
    return z, {"n_faces": n, "a_km": a, "b_km": b, "h0_m": h0, "flat": flat, "flank_slopes_deg": slopes}


def _faceted(X, Y, verts, apex, h0, flat):
    """Height of a pyramid over the polygon verts with its apex at `apex`, truncated at h0 (1 - flat)."""
    n = len(verts)
    t = np.full(X.shape, -np.inf)
    slopes = []
    for j in range(n):
        p1, e = verts[j], verts[(j + 1) % n] - verts[j]
        nrm = np.array([e[1], -e[0]]) / np.hypot(*e)
        if nrm @ p1 < 0:
            nrm = -nrm
        s = float(nrm @ (p1 - apex))
        slopes.append(float(np.degrees(np.arctan(h0 / 1000.0 / s))))
        t = np.maximum(t, ((X - apex[0]) * nrm[0] + (Y - apex[1]) * nrm[1]) / s)
    return np.minimum(h0 * np.clip(1.0 - t, 0.0, None), h0 * (1.0 - flat)), slopes


def synth_dome(rng, kind):
    """Smooth elliptical dome: plain, with a trough, asymmetric, with a side bump, or rough."""
    X, Y = _frame_xy()
    a, b = rng.uniform(9.5, 11.5), rng.uniform(5.8, 7.5)
    rot = rng.uniform(0, np.pi)
    cx, cy = rng.uniform(-1.0, 1.0, 2)
    h0, pp, qq = rng.uniform(3600, 4600), rng.uniform(1.4, 2.6), rng.uniform(0.9, 1.8)
    u = np.cos(rot) * (X - cx) + np.sin(rot) * (Y - cy)
    v = -np.sin(rot) * (X - cx) + np.cos(rot) * (Y - cy)
    z = h0 * np.clip(1.0 - (np.sqrt(u ** 2 + (v * a / b) ** 2) / a) ** pp, 0.0, None) ** qq
    if kind == "asym":
        z *= 1.0 + 0.25 * np.clip(u / a, -1, 1)
    elif kind == "trough":
        ta, off = rng.uniform(0, np.pi), rng.uniform(-4, 4)
        line = -np.sin(ta) * (X - cx) + np.cos(ta) * (Y - cy) - off
        cut = rng.uniform(300, 700) * np.exp(-line ** 2 / (2 * rng.uniform(0.6, 1.6) ** 2))
        z = np.where(z > 300, np.maximum(z - cut, 0.0), z)
    elif kind == "bump":
        bx, by = cx + rng.uniform(-6, 6), cy + rng.uniform(-6, 6)
        z += rng.uniform(300, 900) * np.exp(-((X - bx) ** 2 + (Y - by) ** 2) / (2 * rng.uniform(1.0, 2.5) ** 2))
    elif kind == "rough":
        w = ndimage.gaussian_filter(rng.standard_normal(z.shape), 2.0)
        z += rng.uniform(80, 180) * w / w.std()
    return z, {"kind": kind, "a_km": a, "b_km": b, "h0_m": h0, "p": pp, "q": qq}


_PATCHES: dict[str, list] = {}
DOME_KINDS = ("plain", "trough", "asym", "bump", "rough")


def _noise(patches, i):
    """Patch i with one of its 8 rotations and reflections."""
    noise = np.rot90(patches[i % len(patches)], (i // len(patches)) % 4)
    return noise.T if (i // (4 * len(patches))) % 2 else noise


def _summit(z):
    """Highest pixel within 8 km of the synthetic grid's centre."""
    rows, cols = np.indices(z.shape)
    near = np.hypot(rows - SYN_N // 2, cols - SYN_N // 2) * SYN_STEP <= 8.0
    return np.unravel_index(int(np.argmax(np.where(near, z, -np.inf))), z.shape)


def synth_oof(rng, kind):
    """Shapes outside both fitted families, for description only: a dome with a summit pit or a
    lobe, and a pyramid eroded by a 3 px Gaussian (0.75 km)."""
    if kind == "eroded_pyramid":
        z, meta = synth_pyramid(rng)
        return ndimage.gaussian_filter(z, 3.0), {**meta, "kind": kind}
    z, meta = synth_dome(rng, "plain")
    X, Y = _frame_xy()
    rows, cols = np.indices(z.shape)
    px, py = X.flat[int(np.argmax(z))], Y.flat[int(np.argmax(z))]
    if kind == "pit":
        z = z - rng.uniform(600, 1000) * np.exp(-((X - px) ** 2 + (Y - py) ** 2) / (2 * rng.uniform(1.2, 2.0) ** 2))
    else:
        bx, by = px + rng.uniform(-7, 7), py + rng.uniform(-7, 7)
        z = z + rng.uniform(800, 1500) * np.exp(-((X - bx) ** 2 + (Y - by) ** 2) / (2 * rng.uniform(2.5, 4.0) ** 2))
    return z, {**meta, "kind": kind}


def _synth_case(task):
    series, shape, i, seed, blur_km, n_starts = task
    wait_for_memory()
    rng = np.random.default_rng(seed)
    if series == "oof":
        z, meta = synth_oof(rng, ("pit", "lobe", "eroded_pyramid")[i % 3])
    else:
        z, meta = synth_pyramid(rng) if shape == "pyramid" else synth_dome(rng, DOME_KINDS[i % 5])
    if blur_km > 0:
        z = ndimage.gaussian_filter(z, blur_km / SYN_STEP)
    z = z + _noise(_PATCHES["full" if series == "hard" else "fine"], i)
    res = analyse_heightfield(z, SYN_STEP, SYN_STEP, _summit(z), n_starts=n_starts, seed=seed)
    return {"series": series, "shape": shape, "seed": seed, "blur_km": blur_km, "meta": meta,
            **{k: res[k] for k in ("pyramid_like", "cv_improvement", "edge_laplacian_ratio", "m1_cv_rms",
                                   "m2_cv_rms", "runtime_s")},
            "m2_n": res["m2_best"]["n_faces"]}


def run_synth(n_pyr=50, n_dome=50, n_blur=12, n_hard=10, n_oof=20, blurs_km=(0.25, 0.5, 1.0, 2.0), n_starts=20,
              workers=1, seed0=20261226, holdout=False):
    t0 = time.time()
    _PATCHES["fine"], _PATCHES["full"], info = haulani_patches(seed=seed0 if holdout else 0, holdout=holdout)
    tasks = [("gate", "pyramid", i, seed0 + i, 0.0, n_starts) for i in range(n_pyr)]
    tasks += [("gate", "dome", i, seed0 + 10000 + i, 0.0, n_starts) for i in range(n_dome)]
    tasks += [("blur", "pyramid", i, seed0 + 20000 + i, b, n_starts) for b in blurs_km for i in range(n_blur)]
    tasks += [("hard", s, i, seed0 + 30000 + i, 0.0, n_starts) for s in ("pyramid", "dome") for i in range(n_hard)]
    tasks += [("oof", "oof", i, seed0 + 40000 + i, 0.0, n_starts) for i in range(n_oof)]
    if workers > 1:
        ctx = multiprocessing.get_context("fork")  # workers inherit _PATCHES
        with ProcessPoolExecutor(workers, mp_context=ctx) as ex:
            cases = list(ex.map(_synth_case, tasks))
    else:
        cases = [_synth_case(t) for t in tasks]

    def tally(series, shape, blur=0.0):
        sub = [c for c in cases if c["series"] == series and c["shape"] == shape and c["blur_km"] == blur]
        return {"n": len(sub), "flagged": sum(c["pyramid_like"] for c in sub),
                "gain_passed": sum(c["cv_improvement"] >= CV_GAIN_MIN for c in sub),
                "edge_passed": sum(c["edge_laplacian_ratio"] >= EDGE_RATIO_MIN for c in sub),
                "median_gain": float(np.median([c["cv_improvement"] for c in sub])) if sub else None,
                "median_edge_ratio": float(np.nanmedian([c["edge_laplacian_ratio"] for c in sub])) if sub else None}

    pyr, dom = tally("gate", "pyramid"), tally("gate", "dome")
    slopes = [s for c in cases if c["shape"] == "pyramid" for s in c["meta"]["flank_slopes_deg"]]
    return {
        "seed0": seed0, "holdout_noise_windows": holdout,
        "thresholds": {"cv_improvement": CV_GAIN_MIN, "edge_ratio": EDGE_RATIO_MIN}, "n_starts": n_starts,
        "pyramids": pyr, "domes": dom,
        "gate_pass": bool(pyr["n"] and pyr["flagged"] >= 0.9 * pyr["n"] and dom["flagged"] <= 0.1 * dom["n"]),
        "domes_flagged_by_kind": {k: sum(c["pyramid_like"] for c in cases if c["series"] == "gate"
                                         and c["shape"] == "dome" and c["meta"]["kind"] == k) for k in DOME_KINDS},
        "blurred_pyramids_by_sigma_km": {str(b): tally("blur", "pyramid", b) for b in blurs_km},
        "hard_full_relief": {"pyramids": tally("hard", "pyramid"), "domes": tally("hard", "dome")},
        "out_of_family_descriptive": {k: {"n": sum(1 for c in cases if c["series"] == "oof" and c["meta"]["kind"] == k),
            "flagged": sum(c["pyramid_like"] for c in cases if c["series"] == "oof" and c["meta"]["kind"] == k)}
            for k in ("pit", "lobe", "eroded_pyramid")},
        "flank_slope_deg_5_50_95": [float(v) for v in np.percentile(slopes, [5, 50, 95])] if slopes else None,
        "noise": info, "median_case_s": float(np.median([c["runtime_s"] for c in cases])),
        "runtime_s": time.time() - t0, "workers": workers, "cases": cases,
    }


# --- C2 ---------------------------------------------------------------------------------------

def wrapped_window(prod, l0, l1, s0, s1):
    """prod.window, but on an equirectangular map spanning all 360 degrees column 0 follows the
    last column, so windows read across the 0/360 edge. Other maps are read as they are."""
    g, n = prod.grid, prod.grid.shape[1]
    if g.kind != "equ" or round(360.0 * g.ppd) != n or (s0 >= 0 and s1 <= n):
        return prod.window(l0, l1, s0, s1)
    parts, s = [], s0
    while s < s1:
        k = s % n
        e = min(s1, s + n - k)
        parts.append(prod.window(l0, l1, k, k + e - s))
        s = e
    return np.hstack(parts)


def sample_grid(prod, lat, lon, half_km, n):
    """n by n bilinear sample over +-half_km, north up; returns (z, X km east, Y km north).
    A global map is read across the 0/360 edge."""
    px, py = _spacings_km(prod.grid, lat)
    lc, sc = (float(v) for v in prod.grid.to_pix(lat, lon))
    ax = np.linspace(-half_km, half_km, n)
    X, Y = np.meshgrid(ax, ax[::-1])
    l0, s0 = int(lc - half_km / py) - 3, int(sc - half_km / px) - 3
    w = wrapped_window(prod, l0, int(lc + half_km / py) + 4, s0, int(sc + half_km / px) + 4)
    z = ndimage.map_coordinates(w, [lc - Y / py - l0, sc + X / px - s0], order=1, mode="constant", cval=np.nan)
    return z, X, Y


def neighbour_offset():
    """(east, north) km from Crater B to Ahuna's gazetteer centre: where the mountain sits."""
    dlon = np.radians((AHUNA_LATLON[1] - CRATER_B[1] + 180) % 360 - 180)
    return (float(dlon * R_KM * np.cos(np.radians(np.mean([AHUNA_LATLON[0], CRATER_B[0]])))),
            float(np.radians(AHUNA_LATLON[0] - CRATER_B[0]) * R_KM))


def mountain_field(prod, lat, lon, crater_b=None, db_km=None):
    """64 by 64 height above base in a +-14 km box about the summit, and the volume above 0 (m km2).

    With crater_b given, pixels within 0.9 D_B of it are set missing in the field:
    they hold Crater B's cavity, not Ahuna."""
    _, _, _, rc, (l0, s0) = extract_window(prod, lat, lon, summit_km=8.0, wrap=True)
    slat, slon = (float(v) for v in prod.grid.to_latlon(l0 + rc[0], s0 + rc[1]))
    big, X, Y = sample_grid(prod, slat, slon, 22.0, 221)
    ann = np.isfinite(big) & (np.hypot(X, Y) >= 13.0) & (np.hypot(X, Y) <= 20.0)
    cbx = cby = None
    if crater_b is not None:
        cbx = float(np.radians((crater_b[1] - slon + 180) % 360 - 180) * R_KM * np.cos(np.radians(slat)))
        cby = float(np.radians(crater_b[0] - slat) * R_KM)
        ann &= np.hypot(X - cbx, Y - cby) > 12.0
    coef = robust_plane(X[ann], Y[ann], big[ann])
    h = big - plane_eval(coef, X, Y)
    lab, _ = ndimage.label(h > 200.0)
    near = np.where(lab > 0, np.hypot(X, Y), np.inf)
    foot = lab == lab.flat[int(np.argmin(near))]
    vol = float(h[foot].sum()) * 0.2 ** 2
    z, x, y = sample_grid(prod, slat, slon, 14.0, 64)
    field = z - plane_eval(coef, x, y)
    if crater_b is not None:
        field[np.hypot(x - cbx, y - cby) <= 0.9 * db_km] = np.nan
        vol = float(np.nansum(np.where(foot, np.clip(h, 0, None), 0.0))) * 0.2 ** 2
    return field.astype(np.float32), {"volume_m_km2": vol, "summit_latlon": [slat, slon]}


def crater_field(prod, lat, lon, d_km, neighbour=None):
    """(64 by 64 inverted field in +-14 D/19 km, cavity volume in m km2), or (None, None) if not fully covered.

    Base: robust plane through 0.6 D to 0.9 D from the centre. Volume: below base within 0.55 D.
    neighbour = (dx, dy, radius_km) of the neighbouring mountain relative to the crater centre:
    those pixels are left out of the base fit, the volume and the field itself."""
    big, X, Y = sample_grid(prod, lat, lon, float(d_km), 129)
    r = np.hypot(X, Y)
    z, x, y = sample_grid(prod, lat, lon, 14.0 * d_km / 19.0, 64)
    if not (np.isfinite(big[r <= 0.95 * d_km]).all() and np.isfinite(z).all()):
        return None, None
    ann = np.isfinite(big) & (r >= 0.6 * d_km) & (r <= 0.9 * d_km)
    if neighbour is not None:
        ann &= np.hypot(X - neighbour[0], Y - neighbour[1]) > neighbour[2]
    coef = robust_plane(X[ann], Y[ann], big[ann])
    cavity = plane_eval(coef, X, Y) - big
    inside = r <= 0.55 * d_km
    if neighbour is not None:
        inside &= np.hypot(X - neighbour[0], Y - neighbour[1]) > neighbour[2]
    vol = float(np.clip(cavity[inside], 0, None).sum()) * (2 * d_km / 128) ** 2
    field = plane_eval(coef, x, y) - z
    if neighbour is not None:
        field[np.hypot(x - neighbour[0], y - neighbour[1]) <= neighbour[2]] = np.nan
    return field.astype(np.float32), vol


@lru_cache(1)
def _warps(n=64):
    """Sparse bilinear operator for all 720 (mirror, rotation, scale) warps and their inside-image masks."""
    c = (n - 1) / 2.0
    yy, xx = np.indices((n, n))
    dx, dy = (xx - c).ravel(), (yy - c).ravel()
    cfg = [(m, t, s) for m in (False, True) for t in range(0, 360, 5) for s in (0.8, 0.9, 1.0, 1.1, 1.25)]
    ri, ci, vals = [], [], []
    mask = np.zeros((len(cfg), n * n), bool)
    for i, (mirror, th, sc) in enumerate(cfg):
        ct, st = np.cos(np.radians(th)), np.sin(np.radians(th))
        sx = np.round((ct * dx + st * dy) / sc + c, 9)
        sy = np.round((-st * dx + ct * dy) / sc + c, 9)
        if mirror:
            sx = n - 1 - sx
        inside = (sx >= 0) & (sx <= n - 1) & (sy >= 0) & (sy <= n - 1)
        mask[i] = inside
        out = np.flatnonzero(inside)
        x0 = np.minimum(sx[out].astype(int), n - 2)
        y0 = np.minimum(sy[out].astype(int), n - 2)
        fx, fy = sx[out] - x0, sy[out] - y0
        for oy, ox, w in ((0, 0, (1 - fy) * (1 - fx)), (0, 1, (1 - fy) * fx), (1, 0, fy * (1 - fx)), (1, 1, fy * fx)):
            ri.append(i * n * n + out)
            ci.append((y0 + oy) * n + x0 + ox)
            vals.append(w.astype(np.float32))
    op = sparse.csr_matrix((np.concatenate(vals), (np.concatenate(ri), np.concatenate(ci))),
                           shape=(len(cfg) * n * n, n * n))
    return cfg, op, mask


def similarity(mountain, crater):
    """(S, best config): the largest Pearson r of the warped crater field against the mountain field."""
    cfg, op, inside = _warps(mountain.shape[0])
    a = np.asarray(mountain, np.float32).ravel()
    m = inside & np.isfinite(a)
    a = np.where(np.isfinite(a), a - np.nanmean(a), 0).astype(np.float32)  # a already masked by caller
    b = np.asarray(crater, np.float32).ravel()
    finite = np.isfinite(b)
    b = (op @ np.where(finite, b - np.nanmean(b), 0)).reshape(m.shape)
    valid_warp = (op @ finite.astype(np.float32)).reshape(m.shape) > 0.999  # every contributing pixel present
    m &= valid_warp
    b *= m
    n = m.sum(1, dtype=np.float64)
    mf = m.astype(np.float32)
    sa, saa = (mf @ a).astype(float), (mf @ (a * a)).astype(float)
    sb, sbb = b.sum(1, dtype=np.float64), np.einsum("ij,ij->i", b, b, dtype=np.float64)
    sab = (b @ a).astype(float)
    den = np.sqrt(np.clip(saa - sa ** 2 / n, 0, None) * np.clip(sbb - sb ** 2 / n, 0, None))
    r = np.where((n >= 500) & (den > 0), (sab - sa * sb / n) / np.where(den > 0, den, 1), -np.inf)
    i = int(np.argmax(r))
    mirror, th, sc = cfg[i]
    return float(r[i]), {"mirror": mirror, "rotation_deg": th, "scale": sc}


def control_craters(craters):
    """(control craters, how many the Ahuna exclusion removed).

    Database craters with 14 <= D <= 24 km and |lat| <= 60, not Crater B, and over 40 km
    from Ahuna: Ahuna stayed closed before the freeze, and the windows of closer craters
    would contain the mountain itself."""
    c = craters[(craters["D_km"] >= 14) & (craters["D_km"] <= 24) & (craters["lat"].abs() <= 60)]
    c = c[gc_km(c["lat"].values, c["lon"].values, *CRATER_B) > 5.0]
    far = gc_km(c["lat"].values, c["lon"].values, *AHUNA_LATLON) > 40.0
    return c[far].reset_index(drop=True), int((~far).sum())


# --- C3 ---------------------------------------------------------------------------------------

def d2_percentile(value, reference):
    """Percentile (0 to 100) of value among the reference scores; ties count half."""
    ref = np.asarray(reference, float)
    ref = ref[np.isfinite(ref)]
    return float(100.0 * (np.sum(ref < value) + 0.5 * np.sum(ref == value)) / len(ref))


def angle_diff180(a, b):
    d = abs(a - b) % 180.0
    return min(d, 180.0 - d)


def edge_directions(img, n_dirs=4):
    """Strongest straight-edge directions of a north-up image, degrees anticlockwise from east, mod 180."""
    a = np.asarray(img, float)
    a = np.where(np.isfinite(a), a, np.nanmean(a))
    gy, gx = np.gradient(ndimage.gaussian_filter(a, 1.0))
    ang = (np.degrees(np.arctan2(-gy, gx)) + 90.0) % 180.0  # rows run south
    hist = ndimage.gaussian_filter1d(np.histogram(ang, 180, (0, 180), weights=np.hypot(gx, gy) ** 2)[0],
                                     1.5, mode="wrap")
    peaks = []
    for i in np.argsort(hist)[::-1]:
        local_max = hist[i] >= hist[i - 1] and hist[i] >= hist[(i + 1) % 180]
        if local_max and hist[i] >= 0.25 * hist.max() and all(angle_diff180(i + 0.5, p) > 12 for p in peaks):
            peaks.append(float(i + 0.5))
            if len(peaks) == n_dirs:
                break
    return sorted(peaks)


def matched_directions(expected, found, tol_deg=3.0):
    return [e for e in expected if any(angle_diff180(e, f) <= tol_deg for f in found)]


def sun_azimuth(lat, lon, sun_lat, sun_lon):
    a, b, dl = np.radians(lat), np.radians(sun_lat), np.radians(sun_lon - lon)
    return float(np.degrees(np.arctan2(np.sin(dl) * np.cos(b),
                                       np.cos(a) * np.sin(b) - np.sin(a) * np.cos(b) * np.cos(dl))) % 360)


def edge_density(img):
    """Canny edge density with D2's parameters, over the finite pixels."""
    from detect import stretch01
    from skimage.feature import canny

    ok = np.isfinite(img)
    edges = canny(stretch01(img), sigma=1.5, low_threshold=0.80, high_threshold=0.95,
                  use_quantiles=True, mask=ok if not ok.all() else None)
    return float(edges[ok].mean()) if ok.any() else float("nan")


def _window_density(ref_map, lat, lon, half):
    lc, sc = (int(round(float(v))) for v in ref_map.grid.to_pix(lat, lon))
    win = ref_map.window(lc - half, lc + half, sc - half, sc + half)
    return edge_density(win), float(np.isfinite(win).mean())


def sample_spots(box, square, ref_map, frames, half, n=200, min_sep_km=2.0, seed=0, square_density=None):
    """Random spots in box, matched to the square's edge density within a band.

    Returns (spots, info). Spots covered by at least half of the frames' footprint boxes are
    taken first, then a quarter, then any. The band is +-20 percent, widened to +-30 percent
    if fewer than n spots qualify."""
    rng = np.random.default_rng(seed)
    if square_density is None:
        square_density, _ = _window_density(ref_map, *square, half)
    lat = rng.uniform(box[0], box[1], 8000)
    lon = rng.uniform(box[2], box[3], 8000)
    cover = np.zeros(len(lat))
    for r in frames.itertuples():
        cover += (lat >= r.lat_min) & (lat <= r.lat_max) & (((lon - r.lon_w) % 360) <= (r.lon_e - r.lon_w) % 360)
    cover /= len(frames)
    dens = np.full(len(lat), np.nan)
    for i in range(len(lat)):
        d, valid = _window_density(ref_map, lat[i], lon[i], half)
        if valid >= 0.8:
            dens[i] = d
    info = {"square_edge_density": float(square_density), "n_candidates_with_valid_window": int(np.isfinite(dens).sum())}
    for band in (0.20, 0.30):
        qualified = np.flatnonzero(np.abs(dens - square_density) <= band * square_density)
        info.update(edge_density_band=band, n_density_qualified=int(len(qualified)))
        spots = [square]
        for need in (0.5, 0.25, 0.0):
            for i in qualified[cover[qualified] >= need]:
                if len(spots) > n:
                    break
                if (gc_km(lat[i], lon[i], *np.array(spots).T) <= min_sep_km).any():
                    continue
                spots.append((float(lat[i]), float(lon[i])))
            if len(spots) > n:
                break
        if len(spots) > n or band == 0.30:
            return spots[1:], info
    return [], info


def spot_shows(dn, line0, samp0, grid, spot, expected, half):
    """None if the frame covers under 80 percent of the box at spot, else whether both
    expected edge directions (or the only one) are among the frame's strong ones."""
    lc, sc = (int(round(float(v))) for v in grid.to_pix(*spot))
    r0, c0 = lc - half - line0, sc - half - samp0
    win = dn[max(r0, 0):max(r0 + 2 * half, 0), max(c0, 0):max(c0 + 2 * half, 0)]
    if np.isfinite(win).sum() < 0.8 * (2 * half) ** 2:
        return None
    return len(matched_directions(expected, edge_directions(win))) >= min(2, len(expected))


def _box_window(row, box, grid):
    """Grid window of a frame's footprint box (plus 2 km) cut to the crater box."""
    pad = 0.25
    la0, la1 = max(row["lat_min"] - pad, box[0]), min(row["lat_max"] + pad, box[1])
    west = (row["lon_w"] - pad - box[2] + 180) % 360 - 180 + box[2]
    lo = max(west, box[2])
    hi = min(west + (row["lon_e"] - row["lon_w"]) % 360 + 2 * pad, box[3])
    if la1 <= la0 or hi <= lo:
        return None
    (l1, l0), _ = grid.to_pix([la0, la1], [lo, lo])
    _, (s0, s1) = grid.to_pix([la0, la0], [lo, hi])
    w = max(int(l0), 0), min(int(l1), grid.shape[0]), max(int(s0), 0), min(int(s1), grid.shape[1])
    return w if w[1] - w[0] >= 64 and w[3] - w[2] >= 64 else None


def _registered(row, area, box, ref_map):
    """(dn, line0, samp0) of a frame on the DLR grid, or a string saying why not.

    haulani: the stored projection. occator: the stored ones are cut to 1 degree, so the
    frame is projected over the crater box here with isis_map's projection and registration."""
    if area == "haulani":
        with np.load(DATA / "proj" / area / f"{row['product']}.npz") as z:
            if float(z["residual_px"]) > 1.0:
                return "residual over 1 px"
            return z["dn"], int(z["line0"]), int(z["samp0"])
    import shutil
    import tempfile

    import isis_map
    window = _box_window(row, box, ref_map.grid)
    img = DATA / "fc" / f"{row['product']}.IMG"
    if window is None:
        return "outside the crater box"
    if not img.exists():
        return "frame not downloaded"
    work = Path(tempfile.mkdtemp(prefix="cs_c3_", dir=DATA / "tmp"))
    try:
        got = isis_map.project(img, area, work, window)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    if got is None:
        return "no overlap with the grid"
    dn, l0, s0 = got
    ref = ref_map.window(l0, l0 + dn.shape[0], s0, s0 + dn.shape[1])
    if (np.isfinite(dn) & np.isfinite(ref)).sum() < 4096:
        return "overlap under 4096 px"
    shift, resid, corr = isis_map.register(dn, ref, row["m_px"] / ref_map.grid.m_per_px)
    if (why := isis_map.verdict(shift, resid, corr)) != "ok":
        return f"registration failed: {why}"
    ok = np.isfinite(dn)
    moved = ndimage.shift(np.where(ok, dn, 0), shift, order=1, cval=0)
    moved[ndimage.shift(ok.astype(np.float32), shift, order=1, cval=0) <= 0.999] = np.nan
    return moved, l0, s0


def _c3_frame(task):
    row, area, box, spots, dirs, half, out = task
    wait_for_memory()
    try:
        ref_map = read_map(DATA / "maps" / f"CE_LAMO_L_{area.upper()}_EQU_CLR.IMG")
        got = _registered(row, area, box, ref_map)
        if isinstance(got, str):
            rec = {"status": got, "shows": {}}
        else:
            shows = {i: spot_shows(*got, ref_map.grid, p, d, half) for i, (p, d) in enumerate(zip(spots, dirs))}
            rec = {"status": "ok", "shows": {i: int(v) for i, v in shows.items() if v is not None}}
    except Exception as e:  # recorded per frame and counted
        rec = {"status": f"error: {type(e).__name__}: {e}"[:300], "shows": {}}
    tmp = out.with_suffix(".tmp")
    tmp.write_text(json.dumps(rec))
    tmp.replace(out)


def chance_test(shows, azimuths):
    """shows: per frame {spot index: 0/1}, spot 0 = the square. Each control spot is compared
    with the square on the frames that cover both."""
    def strength(i, frames):
        return distinct_azimuth_count([azimuths[f] for f in frames if shows[f][i]])

    square = [f for f in shows if 0 in shows[f]]
    n_square = strength(0, square)
    ids = sorted({i for s in shows.values() for i in s} - {0})
    at_least, shared = 0, []
    for i in ids:
        both = [f for f in square if i in shows[f]]
        shared.append(len(both))
        at_least += strength(i, both) >= strength(0, both)
    p = (1 + at_least) / (1 + len(ids))
    return {"n_frames_usable": len(square), "n_frames_showing": sum(shows[f][0] for f in square),
            "n_distinct_sun_azimuths_showing": n_square, "n_control_spots": len(ids),
            "spots_at_least_as_strong": int(at_least), "p_chance": float(p),
            "median_shared_frames": float(np.median(shared)) if shared else 0.0,
            "control_show_rate": float(np.mean([v for s in shows.values() for i, v in s.items() if i])) if ids else None,
            "persists": bool(n_square >= 3 and p <= 0.05)}


def frame_test(area, square, box, frames, half_km, workdir, workers):
    """Edge persistence at the square and at 200 random spots, on the frames that cover each."""
    ref_map = read_map(DATA / "maps" / f"CE_LAMO_L_{area.upper()}_EQU_CLR.IMG")
    half = int(round(half_km * 1000.0 / ref_map.grid.m_per_px))
    square_density, _ = _window_density(ref_map, *square, half)
    spots, control_info = sample_spots(box, square, ref_map, frames, half, square_density=square_density)
    dirs = []
    for lat, lon in spots:
        lc, sc = (int(round(float(v))) for v in ref_map.grid.to_pix(lat, lon))
        dirs.append(edge_directions(ref_map.window(lc - half, lc + half, sc - half, sc + half), n_dirs=2))
    setup = json.dumps({"spots": spots, "dirs": dirs, "half_px": half}, default=float)
    workdir.mkdir(parents=True, exist_ok=True)
    (DATA / "tmp").mkdir(parents=True, exist_ok=True)
    if (workdir / "setup.txt").exists() and (workdir / "setup.txt").read_text() != setup:
        raise SystemExit(f"{workdir} holds results for other spots; delete it first")
    (workdir / "setup.txt").write_text(setup)
    if area != "haulani":
        from isis import shape_model
        shape_model(f"CE_LAMO_L_{area.upper()}_EQU_DTM")  # once, before the workers
    rows = frames.to_dict("records")

    def failed(r):
        f = workdir / f"{r['product']}.json"
        return not f.exists() or json.loads(f.read_text())["status"].startswith("error")

    todo = [(r, area, box, spots, dirs, half, workdir / f"{r['product']}.json") for r in rows if failed(r)]
    with ProcessPoolExecutor(workers, mp_context=multiprocessing.get_context("fork")) as ex:
        for k, _ in enumerate(ex.map(_c3_frame, todo), 1):
            if k % 25 == 0 or k == len(todo):
                print(k, "/", len(todo), "frames", flush=True)
    shows, az, status = {}, {}, {}
    for r in rows:
        rec = json.loads((workdir / f"{r['product']}.json").read_text())
        status[rec["status"]] = status.get(rec["status"], 0) + 1
        shows[r["product"]] = {int(i): v for i, v in rec["shows"].items()}
        az[r["product"]] = sun_azimuth(*square, r["sun_lat"], r["sun_lon"])
    return {"square_latlon": list(square), "edge_dirs_deg": dirs[0], "half_km": half_km, "controls": control_info,
            "frame_status": status, **chance_test(shows, az)}


def tile_d2(point, scores_path):
    """D2 z-score of the global 256 px tile centred nearest the square, and its percentile
    among the practice tiles' D2 z-scores (a hashed 5 percent sample of Ceres)."""
    from detect import band_stats, d2_details
    from tiles import Maps, fill_weak_sun, get_tile, load_table, tile_sun

    table = load_table("global")
    table = table[table["source"] == "global_equ"].reset_index(drop=True)
    dist = gc_km(table["lat_c"].to_numpy(), table["lon_c"].to_numpy(), *point)
    near = table.iloc[np.argsort(dist)[:25]].reset_index(drop=True)  # neighbours fill a weak Sun direction
    maps = Maps()
    sun = [tile_sun(row, get_tile(row, maps), maps) for row in near.to_dict("records")]
    near = fill_weak_sun(near.assign(sun_az=[s[0] for s in sun], sun_el=[s[1] for s in sun],
                                     sun_corr=[s[2] for s in sun]))
    row = near.iloc[0].to_dict()
    d2 = d2_details(get_tile(row, maps), row["sun_az"])["d2"]
    ref = pd.read_csv(scores_path)
    med, sc = band_stats(ref, "d2", np.array([row["lat_c"]]))
    z = float((d2 - med[0]) / sc[0])
    return {"tile_id": row["tile_id"], "d2": d2, "d2_z": z, "d2_percentile": d2_percentile(z, ref["d2_z"]),
            "n_practice_tiles": len(ref), "percentile_step": 100.0 / len(ref)}


def distinct_azimuth_count(azimuths, min_sep=20.0):
    """Frames that differ in Sun azimuth by at least min_sep from each other (greedy)."""
    kept = []
    for a in sorted(azimuths):
        if all(min(abs(a - k), 360 - abs(a - k)) >= min_sep for k in kept):
            kept.append(a)
    return len(kept)


def relief_along(prod, centre, dirs_deg, half_km):
    """DTM height range (5th to 95th percentile, m) along lines through the centre, after a plane fit."""
    z, X, Y = sample_grid(prod, centre[0], centre[1], half_km, 201)
    zd = z - plane_eval(robust_plane(X, Y, z), X, Y)
    t = np.linspace(-half_km, half_km, 101)
    k = 100.0 / half_km  # pixels per km of the 201-pixel grid
    out = {}
    for d in dirs_deg:
        th = np.radians(d)
        v = ndimage.map_coordinates(zd, [100 - t * np.sin(th) * k, 100 + t * np.cos(th) * k], order=1,
                                    mode="constant", cval=np.nan)
        out[f"{d:.1f}"] = float(np.nanpercentile(v, 95) - np.nanpercentile(v, 5))
    return out


# --- command line -----------------------------------------------------------------------------

def _write_json(path: Path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, indent=1, default=float))
    tmp.replace(path)
    print(f"wrote {path}")


def _map(name):
    return read_map(DATA / "maps" / f"{name}.IMG")


def cmd_synth(args):
    res = run_synth(workers=args.workers, n_pyr=args.n_pyr, n_dome=args.n_dome, n_blur=args.n_blur,
                    n_hard=args.n_hard, n_oof=args.n_oof, n_starts=args.starts, seed0=args.seed, holdout=args.holdout)
    _write_json(args.out, res)
    print(json.dumps({k: v for k, v in res.items() if k != "cases"}, indent=1))


def cmd_c2_controls(args):
    t0 = time.time()
    prod = _map(HAMO_DTM)
    cand, n_near = control_craters(read_craters())
    phantom = (*neighbour_offset(), 12.0)  # a phantom Ahuna at the same offset from every control
    fields, vols = {}, {}
    for row in cand.itertuples():
        field, vol = crater_field(prod, row.lat, row.lon, row.D_km, neighbour=phantom)
        if field is not None:
            fields[row.id], vols[row.id] = field, vol
    args.fields.parent.mkdir(parents=True, exist_ok=True)
    tmp = args.fields.with_suffix(".tmp.npz")
    np.savez_compressed(tmp, **fields)
    tmp.replace(args.fields)
    t_fields = time.time() - t0
    # the S distribution against a practice mountain, and its cost: the frozen run does the same against Ahuna
    mountain, _ = mountain_field(_map(HAULANI_DTM), 5.8, 10.8)
    t1 = time.time()
    ss = np.array([similarity(mountain, f)[0] for f in fields.values()])
    per_s = (time.time() - t1) / max(len(ss), 1)
    res = {"dtm": HAMO_DTM, "n_candidates": len(cand), "n_valid": len(fields),
           "n_removed_within_40km_of_ahuna": n_near, "volumes_m_km2": vols,
           "phantom_neighbour_km": list(phantom),
           "control_S_vs_haulani_mountain_percentiles_50_95_100": [float(v) for v in np.percentile(ss, [50, 95, 100])],
           "extract_s": t_fields, "seconds_per_similarity": per_s, "estimated_c2_run_s": per_s * len(fields) + 30}
    _write_json(args.out, res)
    print({k: v for k, v in res.items() if k != "volumes_m_km2"})


def cmd_c1(args):
    runs = {key: c1_on_target(_map(name), *AHUNA_LATLON, args.workers, crater_b=CRATER_B, seed=1) | {"dtm": name}
            for key, name in (("dlr", AHUNA_DTM), ("hamo_check", HAMO_DTM))}
    verdicts = {key: r["verdict"] for key, r in runs.items()}
    out = {"verdict": combined_verdict(verdicts["dlr"], verdicts["hamo_check"]), "verdict_by_dtm": verdicts, **runs}
    _write_json(args.out, out)
    for key, r in runs.items():
        m = r["matched"]
        print(key, r["verdict"], f"cv improvement {r['cv_improvement']:.2f}, edge ratio "
              f"{r['edge_laplacian_ratio']:.2f}, matched pyramids {m['flagged'][0]}, "
              f"under 90% at {m['edge_width_below_90pct_km']} km edge blur")
    print("verdict:", out["verdict"])


def cmd_c2(args):
    craters = read_craters()
    b = craters.iloc[int(np.argmin(gc_km(craters["lat"].values, craters["lon"].values, *CRATER_B)))]
    out = {"crater_B": {"id": b["id"], "lat": b["lat"], "lon": b["lon"], "D_km": b["D_km"]}}
    for key, name in (("hamo", HAMO_DTM), ("dlr_check", AHUNA_DTM)):
        prod = _map(name)
        mountain, info = mountain_field(prod, *AHUNA_LATLON, crater_b=CRATER_B, db_km=float(b["D_km"]))
        cavity, vol = crater_field(prod, b["lat"], b["lon"], b["D_km"],
                                   neighbour=(*neighbour_offset(), 12.0))
        s, cfg = similarity(mountain, cavity)
        out[key] = {"S_B": s, "config": cfg, "ahuna_volume_m_km2": info["volume_m_km2"],
                    "crater_B_volume_m_km2": vol, "volume_ratio": info["volume_m_km2"] / vol,
                    "summit_latlon": info["summit_latlon"]}
        if key == "hamo":
            with np.load(args.fields) as z:
                ss = np.array([similarity(mountain, z[k])[0] for k in z.files])
            vols = np.array(list(json.loads(args.controls.read_text())["volumes_m_km2"].values()))
            out["n_controls"] = len(ss)
            out["p_value"] = float((1 + np.sum(ss >= s)) / (1 + len(ss)))
            out["control_S_percentiles_50_95_100"] = [float(v) for v in np.percentile(ss, [50, 95, 100])]
            out["ahuna_volume_percentile_among_control_cavities"] = float(100 * np.mean(vols < info["volume_m_km2"]))
            # for scale: what S any smooth random field reaches against this mountain
            rng = np.random.default_rng(0)
            noise = [similarity(mountain, ndimage.gaussian_filter(rng.standard_normal((64, 64)), 3.0))[0]
                     for _ in range(200)]
            out["smoothed_noise_S_percentiles_50_95_100"] = [float(v) for v in np.percentile(noise, [50, 95, 100])]
    out["verdict"] = "unusual" if out["p_value"] <= 0.05 else "not unusual"
    out["selection_caveat"] = ("p is conditional on Crater B having been picked for looking similar to Ahuna: "
                               "a low p is weaker evidence than it seems; a high p is unaffected.")
    out["d2_tiles"] = {"ahuna": tile_d2(out["hamo"]["summit_latlon"], args.d2_scores),
                       "crater_B": tile_d2((b["lat"], b["lon"]), args.d2_scores)}
    print({k: round(v["d2_percentile"], 2) for k, v in out["d2_tiles"].items()}, "D2 percentile")
    _write_json(args.out, out)
    print(f"S_B {out['hamo']['S_B']:.3f}, p {out['p_value']:.3f}: {out['verdict']}")
    print("S of Ahuna against smoothed noise (3 px), median/95th/max:", out["smoothed_noise_S_percentiles_50_95_100"])


def cmd_domes(args):
    gaz = read_gazetteer()
    prod = _map(HAMO_DTM)
    out = {}
    for name in REFERENCE_DOMES:
        row = gaz[gaz["name"] == name]
        if row.empty:
            out[name] = {"status": "not in the gazetteer"}
            continue
        row = row.iloc[0]
        out[name] = c1_on_target(prod, row["lat"], row["lon"], args.workers, diameter_km=row["diameter_km"], seed=2)
        print(name, out[name]["verdict"])
    _write_json(args.out, {"dtm": HAMO_DTM, "domes": out})


def cmd_c3(args):
    r = pd.read_csv(ROOT / "docs" / "occator_square.csv").iloc[0]
    square, half_km = (float(r["lat"]), float(r["lon"])), float(r["size_m"]) / 1000.0
    d2 = tile_d2(square, args.d2_scores)
    frames = select_all()
    frames = frames[frames["area"] == "occator"]
    from tiles import OCCATOR_BOX
    test = frame_test("occator", square, OCCATOR_BOX, frames, half_km, DATA / "claims" / "c3_occator", args.workers)
    out = {**d2, **test, "relief_range_m": relief_along(_map(OCCATOR_DTM), square, test["edge_dirs_deg"], half_km),
           "verdict": "geometric outlier" if d2["d2_percentile"] >= 99.9 and test["persists"] else "not an outlier"}
    _write_json(args.out, out)
    print(out["verdict"], f"D2 percentile {d2['d2_percentile']:.2f}, azimuths {test['n_distinct_sun_azimuths_showing']}, "
          f"chance p {test['p_chance']:.3f}")


def cmd_c3_trial(args):
    """The C3 frame test on Haulani with a random spot standing in for the square."""
    frames = index().drop_duplicates("product")
    have = {p.stem for p in (DATA / "proj" / "haulani").glob("*.npz")}
    frames = frames[frames["product"].isin(have)]
    pseudo = (5.0, 11.5)
    res = frame_test("haulani", pseudo, (0.8, 10.8, 5.8, 15.8), frames, 0.47,
                     DATA / "claims" / "c3_trial", args.workers)
    _write_json(args.out, res)
    print(res)


def main():
    ap = argparse.ArgumentParser(description="Claim tests C1, C2, C3 (see the module docstring)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    fields = ROOT / "data" / "claims" / "c2_control_fields.npz"
    controls = ROOT / "results" / "practice" / "claims_c2_controls.json"

    p = sub.add_parser("synth")
    p.add_argument("--n-pyr", type=int, default=50)
    p.add_argument("--n-dome", type=int, default=50)
    p.add_argument("--n-blur", type=int, default=12)
    p.add_argument("--n-hard", type=int, default=10)
    p.add_argument("--n-oof", type=int, default=20)
    p.add_argument("--starts", type=int, default=20)
    p.add_argument("--seed", type=int, default=20261226)
    p.add_argument("--holdout", action="store_true", help="validation: noise windows never used in tuning")
    p.add_argument("--workers", type=int, default=4)
    p.add_argument("--out", type=Path, default=ROOT / "results" / "practice" / "claims.json")
    p.set_defaults(func=cmd_synth)

    p = sub.add_parser("c2-controls")
    p.add_argument("--fields", type=Path, default=fields)
    p.add_argument("--out", type=Path, default=controls)
    p.set_defaults(func=cmd_c2_controls)

    p = sub.add_parser("c3-trial")
    p.add_argument("--workers", type=int, default=4)
    p.add_argument("--out", type=Path, default=ROOT / "results" / "practice" / "claims_c3_trial.json")
    p.set_defaults(func=cmd_c3_trial)

    main_cmds = {"c1": cmd_c1, "c2": cmd_c2, "c3": cmd_c3, "domes": cmd_domes}
    for name, func in main_cmds.items():
        p = sub.add_parser(name)
        p.add_argument("--open-main", action="store_true")
        p.add_argument("--out", type=Path, default=ROOT / "results" / "claims" / f"{name}.json")
        p.set_defaults(func=func)
    p = sub.choices["c2"]
    p.add_argument("--fields", type=Path, default=fields)
    p.add_argument("--controls", type=Path, default=controls)
    for name in ("c1", "domes", "c3"):
        sub.choices[name].add_argument("--workers", type=int, default=4)
    for name in ("c2", "c3"):
        sub.choices[name].add_argument("--d2-scores", type=Path, default=DATA / "scores" / "practice.csv")

    args = ap.parse_args()
    if args.cmd in main_cmds and not args.open_main:
        raise SystemExit("refused: this opens a main target (Ahuna or Occator). Pass --open-main after the freeze.")
    args.func(args)


if __name__ == "__main__":
    main()

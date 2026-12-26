"""Claim tests C1 (is Ahuna Mons a pyramid), C2 (is the neighbouring crater an
inverted copy of Ahuna) and C3 helpers (Occator square), Plan 3.12 and Phase 8.

Usage (on the server, in the repo root):
  .venv/bin/python src/claims.py synth [--n-pyr 50 --n-dome 50 --workers 4]
  .venv/bin/python src/claims.py c2-controls
  .venv/bin/python src/claims.py c1 --open-main [--dtm dlr|hamo]
  .venv/bin/python src/claims.py c2 --open-main
  .venv/bin/python src/claims.py c3 --open-main --square-lat LAT --square-lon LON
      --d2-score S --d2-table results/detect_d2_global.csv
  .venv/bin/python src/claims.py domes --open-main

C1 fits an elliptical dome (M1) and polyhedral cones with 3 to 6 faces and an
optional flat top (M2) to the height above a robust base plane through the
13 to 20 km annulus, as in the plan. The 8-sector cross-validated RMS refits
each model from the full-data optimum with one azimuthal eighth held out
(warm start, the only affordable reading of the plan at this data size).
C2 fields are 64 by 64; S is the maximum Pearson r over rotations (5 degree
steps), mirroring and scales 0.8 to 1.25. The C2 control set (c2-controls)
stores control-crater fields and cavity volumes only; it never opens the
Ahuna field, so it is allowed before the freeze.

Blindness: c1, c2, c3 and domes refuse to run without --open-main, which is
also the freeze switch for these three claims.
"""
from __future__ import annotations

import argparse
import json
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from scipy import ndimage
from scipy.optimize import least_squares

from frames import AHUNA_LATLON, CRATER_B
from pds import DATA, R_KM, gc_km, read_craters, read_gazetteer, read_map

ROOT = Path(__file__).resolve().parent.parent
HAMO_DTM = "CE_HAMO_G_00N_180E_EQU_DTM"
DLR_DTM = {"ahuna": "CE_LAMO_L_AHUNAMONS_EQU_DTM", "occator": "CE_LAMO_L_OCCATOR_EQU_DTM",
           "haulani": "CE_LAMO_L_HAULANI_EQU_DTM"}
REFERENCE_DOMES = ["Lughnasa Tholus", "Dalien Tholus", "Wangala Tholus", "Liberalia Mons",
                   "Cosecha Tholus", "Kwanzaa Tholus", "Aymuray Tholi", "Hosil Tholus",
                   "Mikeli Tholus", "Yamor Mons"]
SCALES = (0.8, 0.9, 1.0, 1.1, 1.25)


# --- plane detrending (heights sit above a 470 km sphere, so tilt is large) -----------------

def robust_plane(x, y, z, n_iter=4):
    """Plane z = c0 + c1 x + c2 y fitted with iterative MAD sigma clipping."""
    x, y, z = np.asarray(x, float).ravel(), np.asarray(y, float).ravel(), np.asarray(z, float).ravel()
    ok = np.isfinite(x) & np.isfinite(y) & np.isfinite(z)
    x, y, z = x[ok], y[ok], z[ok]
    A = np.column_stack([np.ones_like(x), x, y])
    keep = np.ones(len(z), bool)
    coef = np.linalg.lstsq(A, z, rcond=None)[0]
    for _ in range(n_iter):
        coef = np.linalg.lstsq(A[keep], z[keep], rcond=None)[0]
        r = z - A @ coef
        mad = np.median(np.abs(r[keep] - np.median(r[keep])))
        if mad <= 0:
            break
        new = np.abs(r - np.median(r[keep])) < 3.0 * 1.4826 * mad
        if new.sum() < max(20, len(z) // 4) or (new == keep).all():
            break
        keep = new
    return coef


def plane_eval(coef, x, y):
    return coef[0] + coef[1] * x + coef[2] * y


def block_median(a, f):
    """Downsample a 2-D array by integer factor f with a NaN-aware median."""
    if f <= 1:
        return a
    n, m = (a.shape[0] // f) * f, (a.shape[1] // f) * f
    b = a[:n, :m].reshape(n // f, f, m // f, f)
    return np.nanmedian(b, axis=(1, 3)).astype(np.float32)


# --- C1 models (height h0 profiled out analytically) ----------------------------------------

def _profile(u, z):
    d = float(u @ u)
    return max(0.0, float(u @ z) / d) if d > 0 else 0.0


def dome_unit(p, x, y):
    cx, cy, a, k, th, pp, qq = p
    dx, dy = x - cx, y - cy
    u = np.cos(th) * dx + np.sin(th) * dy
    v = -np.sin(th) * dx + np.cos(th) * dy
    re = np.sqrt(u * u + (v / k) ** 2) / a
    return np.clip(1.0 - re ** pp, 0.0, None) ** qq


def cone_unit(p, n_face, x, y):
    """Polyhedral cone: unit height = min(clip(1 - max_j n_j.(x-c)/s_j, 0, None), top).

    p = [cx, cy, top, alpha_0..alpha_{N-1}, s_0..s_{N-1}], n_j the outward face
    normals and s_j their support distances from the apex projection.
    """
    c = p[:2]
    top = p[2]
    al = p[3:3 + n_face]
    s = p[3 + n_face:3 + 2 * n_face]
    dx, dy = x - c[0], y - c[1]
    t = np.full(x.shape, -np.inf)
    for j in range(n_face):
        t = np.maximum(t, (np.cos(al[j]) * dx + np.sin(al[j]) * dy) / s[j])
    return np.minimum(np.clip(1.0 - t, 0.0, None), top)


def _fit(unit, p0, lo, hi, x, y, z, max_nfev):
    def resid(p):
        u = unit(p)
        return z - _profile(u, z) * u
    try:
        r = least_squares(resid, np.clip(p0, lo + 1e-9, hi - 1e-9), bounds=(lo, hi),
                          method="trf", max_nfev=max_nfev, xtol=1e-10, ftol=1e-10)
        p, fun = r.x, r.fun
    except Exception:
        p, fun = np.asarray(p0, float), resid(np.asarray(p0, float))
    u = unit(p)
    h0 = _profile(u, z)
    return {"params": [float(v) for v in p], "h0": float(h0),
            "rms": float(np.sqrt(np.mean(fun ** 2))) if len(fun) else float("nan")}


def _support_estimates(x, y, centre, n_face, rng):
    """Face normal angles (regular plus jitter) and support radii from footprint points."""
    base = rng.uniform(0, 2 * np.pi) + np.arange(n_face) * (2 * np.pi / n_face)
    al = base + rng.uniform(-0.3, 0.3, n_face) * (np.pi / n_face)
    dx, dy = x - centre[0], y - centre[1]
    s = np.array([np.max(np.cos(a) * dx + np.sin(a) * dy) for a in al])
    s = np.clip(s, 2.0, 28.0) * rng.uniform(0.85, 1.15, n_face)
    return al, s


def fit_models(x, y, z, n_starts=20, rng=None, screen_nfev=90, polish_nfev=500):
    """Fit M1 and M2 (N = 3..6) from n_starts random starts each.

    Starts are screened at screen_nfev evaluations; the best two per model are
    polished. Returns (m1, m2_by_n, m2_best).
    """
    rng = rng or np.random.default_rng(0)
    x, y, z = np.asarray(x, float), np.asarray(y, float), np.asarray(z, float)
    rad = np.hypot(x, y)
    r_mean = float(np.mean(rad[rad > 0])) if (rad > 0).any() else 8.0

    def dome_starts(k):
        return np.array([rng.uniform(-1.5, 1.5), rng.uniform(-1.5, 1.5),
                         r_mean * rng.uniform(1.2, 2.2), rng.uniform(0.45, 1.0),
                         rng.uniform(0, np.pi), rng.uniform(0.8, 2.5), rng.uniform(0.8, 2.2)])[:k]

    m1_lo = np.array([-4, -4, 3, 0.35, -np.pi, 0.4, 0.3])
    m1_hi = np.array([4, 4, 26, 1.0, 2 * np.pi, 5, 5])
    cands = [_fit(lambda p: dome_unit(p, x, y), dome_starts(7), m1_lo, m1_hi, x, y, z, screen_nfev)
             for _ in range(n_starts)]
    cands.sort(key=lambda d: d["rms"])
    m1 = min([_fit(lambda p: dome_unit(p, x, y), c["params"], m1_lo, m1_hi, x, y, z, polish_nfev)
              for c in cands[:2]] + cands[:1], key=lambda d: d["rms"])

    m2_by_n = {}
    for n_face in (3, 4, 5, 6):
        sector = np.pi / n_face

        def cone_starts():
            al, s = _support_estimates(x, y, (0.0, 0.0), n_face, rng)
            top = rng.uniform(0.35, 1.0) if rng.random() < 0.6 else rng.uniform(0.85, 1.0)
            return al, s, np.concatenate([[rng.uniform(-1.5, 1.5), rng.uniform(-1.5, 1.5), top], al, s])

        raw = [cone_starts() for _ in range(n_starts)]
        # bounds follow the median start so face sectors stay ordered
        al_med = np.median([r[0] for r in raw], axis=0)
        lo = np.concatenate([[-4, -4, 0.05], al_med - 0.85 * sector, np.full(n_face, 1.5)])
        hi = np.concatenate([[4, 4, 1.0], al_med + 0.85 * sector, np.full(n_face, 30.0)])
        unit = lambda p, nf=n_face: cone_unit(p, nf, x, y)  # noqa: E731
        cand = [_fit(unit, r[2], lo, hi, x, y, z, screen_nfev) for r in raw]
        cand.sort(key=lambda d: d["rms"])
        best = min([_fit(unit, c["params"], lo, hi, x, y, z, polish_nfev) for c in cand[:2]] + cand[:1],
                   key=lambda d: d["rms"])
        best["n_faces"] = n_face
        best["_lo"], best["_hi"] = lo, hi
        m2_by_n[n_face] = best
    m2 = min(m2_by_n.values(), key=lambda d: d["rms"])
    return m1, m2_by_n, m2


def sector_cv(x, y, z, best, kind, n_face=None, centre=(0.0, 0.0)):
    """Leave-one-azimuthal-eighth-out RMS: warm refit without each sector, pooled residuals."""
    ang = np.arctan2(y - centre[1], x - centre[0])
    sector = np.floor((ang + np.pi) / (np.pi / 4)).astype(int) % 8
    if kind == "dome":
        unit_all = lambda p, xx, yy: dome_unit(p, xx, yy)  # noqa: E731
        lo = np.array([-4, -4, 3, 0.35, -np.pi, 0.4, 0.3])
        hi = np.array([4, 4, 26, 1.0, 2 * np.pi, 5, 5])
    else:
        unit_all = lambda p, xx, yy, nf=n_face: cone_unit(p, nf, xx, yy)  # noqa: E731
        lo, hi = best["_lo"], best["_hi"]
    resid_all = []
    for s in range(8):
        te, tr = sector == s, sector != s
        if te.sum() < 20 or tr.sum() < 100:
            resid_all.append(z[te] - best["h0"] * unit_all(np.array(best["params"]), x[te], y[te]))
            continue
        refit = _fit(lambda p, xx=x[tr], yy=y[tr]: unit_all(p, xx, yy), best["params"], lo, hi,
                     x[tr], y[tr], z[tr], 160)
        resid_all.append(z[te] - refit["h0"] * unit_all(np.array(refit["params"]), x[te], y[te]))
    r = np.concatenate(resid_all)
    return float(np.sqrt(np.mean(r ** 2)))


def _edge_ratio(h, xs_km, ys_km, m2_best, footprint):
    """h on a regular km grid (xs east, ys north ascending rows flipped by caller)."""
    sm = ndimage.gaussian_filter(np.where(np.isfinite(h), h, 0.0), 2.0)
    lap = np.abs(ndimage.laplace(sm))
    p = np.array(m2_best["params"])
    n_face = int(m2_best["n_faces"])
    al, s = p[3:3 + n_face], p[3 + n_face:3 + 2 * n_face]
    order = np.argsort(al)
    al, s = al[order], s[order]
    normals = np.column_stack([np.cos(al), np.sin(al)])
    grads = normals / s[:, None]
    edge_mask = np.zeros(h.shape, bool)
    dx = float(xs_km[1] - xs_km[0]) if len(xs_km) > 1 else 0.25
    dy = float(ys_km[1] - ys_km[0]) if len(ys_km) > 1 else dx
    hmax = float(np.nanmax(h)) if np.isfinite(h).any() else 0.0
    cx, cy = p[0], p[1]
    for j in range(n_face):
        # face-edge ray: direction where the two adjacent constraints tie,
        # perpendicular to the gradient difference, pointing outward
        dg = grads[j] - grads[(j + 1) % n_face]
        d = np.array([-dg[1], dg[0]])
        nrm = np.linalg.norm(d)
        if nrm == 0:
            continue
        d = d / nrm
        if d @ (normals[j] + normals[(j + 1) % n_face]) < 0:
            d = -d
        for r in np.arange(0.5, 30.0, min(dx, dy)):
            t = max(float(normals[j] @ (d * r) / s[j]), float(normals[(j + 1) % n_face] @ (d * r) / s[(j + 1) % n_face]))
            frac = 1.0 - t
            if frac < 0.12 or frac > 0.88:
                continue
            gx, gy = cx + d[0] * r, cy + d[1] * r
            ci = int(round((gx - xs_km[0]) / dx))
            ri = int(round((gy - ys_km[0]) / dy))
            if 0 <= ri < h.shape[0] and 0 <= ci < h.shape[1] and footprint[ri, ci]:
                edge_mask[ri, ci] = True
    near_edge = ndimage.binary_dilation(edge_mask, iterations=2)
    flank = footprint & np.isfinite(h) & (h > 200.0) & (h < 0.9 * hmax) & ~near_edge
    if edge_mask.sum() < 8 or flank.sum() < 50:
        return float("nan"), int(edge_mask.sum()), int(flank.sum())
    edge_sample = ndimage.binary_dilation(edge_mask, iterations=1)
    edge_mean = float(np.mean(lap[edge_sample & np.isfinite(lap)]))
    flank_mean = float(np.mean(lap[flank]))
    return (edge_mean / flank_mean if flank_mean > 0 else float("nan")), int(edge_mask.sum()), int(flank.sum())


def analyse_heightfield(z, px_km, py_km, summit_rc, crater_b_xy=None, n_starts=20, seed=0,
                        annulus_km=(13.0, 20.0), exclude_km=12.0, min_height_m=200.0,
                        target_px=84, do_cv=True):
    """C1 on a DTM window. z rows run north to south; summit_rc is (row, col) of the summit.

    Returns a JSON-ready dict. Coordinates are km east/north of the summit.
    """
    t0 = time.time()
    rng = np.random.default_rng(seed)
    z = np.asarray(z, float)
    nrow, ncol = z.shape
    rr, cc = np.mgrid[0:nrow, 0:ncol]
    x = (cc - summit_rc[1]) * px_km
    y = (summit_rc[0] - rr) * py_km
    r = np.hypot(x, y)
    ann = np.isfinite(z) & (r >= annulus_km[0]) & (r <= annulus_km[1])
    if crater_b_xy is not None:
        ann &= np.hypot(x - crater_b_xy[0], y - crater_b_xy[1]) > exclude_km
    if ann.sum() < 100:
        raise ValueError(f"annulus has only {int(ann.sum())} valid pixels; window too small")
    coef = robust_plane(x[ann], y[ann], z[ann])
    h = z - plane_eval(coef, x, y)
    above = np.isfinite(h) & (h > min_height_m)
    lab, _ = ndimage.label(above)
    sid = lab[summit_rc]
    if sid == 0:  # summit pixel itself below threshold (noisy DTM): take nearest labelled pixel
        dist, inds = ndimage.distance_transform_edt(lab == 0, return_indices=True)
        sid = lab[tuple(inds[:, summit_rc[0], summit_rc[1]])]
    footprint = lab == sid
    fr, fc = np.where(footprint)
    if len(fr) < 50:
        raise ValueError("footprint above 200 m has fewer than 50 pixels")
    margin_px = max(2, int(round(2.0 / max(px_km, py_km))))
    r0, r1 = max(fr.min() - margin_px, 0), min(fr.max() + margin_px + 1, nrow)
    c0, c1 = max(fc.min() - margin_px, 0), min(fc.max() + margin_px + 1, ncol)
    f = max(1, int(round(max(r1 - r0, c1 - c0) / target_px)))
    h_ds = block_median(h[r0:r1, c0:c1].astype(np.float32), f)
    fp_ds = block_median(footprint[r0:r1, c0:c1].astype(np.float32), f) > 0.25
    xs = x[r0:r1, c0:c1][::f, ::f][:(h_ds.shape[0]), :(h_ds.shape[1])] if f > 1 else x[r0:r1, c0:c1]
    ys = y[r0:r1, c0:c1][::f, ::f][:(h_ds.shape[0]), :(h_ds.shape[1])] if f > 1 else y[r0:r1, c0:c1]
    # block_median trims to whole blocks; rebuild coordinate grids to match its shape
    xs1 = x[r0, c0] + np.arange(h_ds.shape[1]) * (px_km * f)
    ys1 = y[r0, c0] - np.arange(h_ds.shape[0]) * (py_km * f)  # descending (row 0 = north)
    near = ndimage.binary_dilation(fp_ds, iterations=max(1, int(round(2.0 / (px_km * f)))))
    sel = np.isfinite(h_ds) & near
    X, Y, Z = xs1[None, :].repeat(h_ds.shape[0], 0), ys1[:, None].repeat(h_ds.shape[1], 1), h_ds
    m1, m2_by_n, m2 = fit_models(X[sel], Y[sel], Z[sel], n_starts=n_starts, rng=rng)
    cv1 = sector_cv(X[sel], Y[sel], Z[sel], m1, "dome") if do_cv else m1["rms"]
    cv2 = sector_cv(X[sel], Y[sel], Z[sel], m2, "cone", int(m2["n_faces"])) if do_cv else m2["rms"]
    # edge ratio on the downsampled grid flipped so rows ascend northward
    ratio, n_edge, n_flank = _edge_ratio(h_ds[::-1], xs1, ys1[::-1].copy(), m2, fp_ds[::-1])
    footprint_km2 = float(footprint.sum() * px_km * py_km)
    out = {
        "base_plane_coef": [float(v) for v in coef],
        "footprint_px": int(footprint.sum()), "footprint_km2": footprint_km2,
        "footprint_rows_cols": [int(r0), int(r1), int(c0), int(c1)],
        "peak_height_m": float(np.nanmax(h[footprint])) if footprint.any() else float("nan"),
        "downsample_factor": int(f), "downsampled_spacing_km": float(px_km * f),
        "n_fit_points": int(sel.sum()),
        "m1": {k: m1[k] for k in ("params", "h0", "rms")}, "m1_cv_rms": cv1,
        "m2_by_n": {str(k): {kk: v[kk] for kk in ("params", "h0", "rms", "n_faces")} for k, v in m2_by_n.items()},
        "m2_best": {k: m2[k] for k in ("params", "h0", "rms", "n_faces")}, "m2_cv_rms": cv2,
        "cv_improvement": float(1.0 - cv2 / cv1) if cv1 > 0 else float("nan"),
        "full_improvement": float(1.0 - m2["rms"] / m1["rms"]) if m1["rms"] > 0 else float("nan"),
        "edge_laplacian_ratio": ratio, "edge_px": n_edge, "flank_px": n_flank,
        "runtime_s": time.time() - t0,
    }
    out["pyramid_like"] = bool(out["cv_improvement"] >= 0.20 and np.isfinite(ratio) and ratio >= 3.0)
    out["verdict"] = "pyramid-like" if out["pyramid_like"] else "dome-like"
    return out


# --- synthetic C1 gate data -----------------------------------------------------------------

def correlated_noise(rng, shape, amp_m, sigma_px=1.5):
    w = rng.standard_normal(shape)
    sm = ndimage.gaussian_filter(w, sigma_px)
    sm /= np.std(sm) or 1.0
    return (amp_m * sm).astype(np.float32)


def synth_pyramid(rng, spacing_km=0.25, half_km=22.0, blur_sigma_px=0.0, noise=None):
    """4- or 5-face pyramid, about 21 by 13 km and 4 km high, on a flat noisy base."""
    n = int(round(2 * half_km / spacing_km)) + 1
    ax = np.linspace(-half_km, half_km, n)
    X, Y = np.meshgrid(ax, ax)  # rows: y ascending; caller flips to north-up rows
    n_face = int(rng.choice([4, 5]))
    a, b = rng.uniform(9.0, 11.5), rng.uniform(5.5, 7.5)
    rot = rng.uniform(0, np.pi)
    cx, cy = rng.uniform(-1.5, 1.5, 2)
    h0 = rng.uniform(3400, 4400)
    flat = rng.uniform(0.0, 0.35)
    angs = np.sort(rng.uniform(0, 2 * np.pi, n_face) * 0 + (np.arange(n_face) * 2 * np.pi / n_face
               + rng.uniform(-0.2, 0.2, n_face) * (np.pi / n_face)))
    verts = np.column_stack([a * np.cos(angs), b * np.sin(angs)])
    cr, sr = np.cos(rot), np.sin(rot)
    verts = verts @ np.array([[cr, sr], [-sr, cr]]).T
    t = np.full(X.shape, -np.inf)
    for j in range(n_face):
        p1, p2 = verts[j], verts[(j + 1) % n_face]
        e = p2 - p1
        nrm = np.array([e[1], -e[0]])
        nrm = nrm / np.linalg.norm(nrm)
        if nrm @ (p1 - np.array([cx, cy])) < 0:
            nrm = -nrm
        s = float(nrm @ (p1 - np.array([cx, cy])))
        t = np.maximum(t, ((X - cx) * nrm[0] + (Y - cy) * nrm[1]) / s)
    z = h0 * np.clip(1.0 - t, 0.0, None)
    z = np.minimum(z, h0 * (1.0 - flat))
    if blur_sigma_px > 0:
        z = ndimage.gaussian_filter(z, blur_sigma_px)
    z = z + (noise if noise is not None else correlated_noise(rng, z.shape, rng.uniform(8, 25)))
    summit = np.unravel_index(int(np.argmax(z)), z.shape)
    return _north_up(z, ax), spacing_km, spacing_km, summit, {"n_faces": n_face, "a_km": a, "b_km": b, "h0_m": h0, "flat": flat}


def synth_dome(rng, spacing_km=0.25, half_km=22.0, noise=None, kind=None):
    """Smooth elliptical dome, some with troughs, asymmetry or a side bump (non-ideal)."""
    n = int(round(2 * half_km / spacing_km)) + 1
    ax = np.linspace(-half_km, half_km, n)
    X, Y = np.meshgrid(ax, ax)
    kind = kind or rng.choice(["plain", "trough", "asym", "bump", "rough"], p=[0.3, 0.2, 0.2, 0.15, 0.15])
    a, b = rng.uniform(9.0, 11.5), rng.uniform(5.5, 7.5)
    rot = rng.uniform(0, np.pi)
    cx, cy = rng.uniform(-1.5, 1.5, 2)
    h0 = rng.uniform(3400, 4400)
    pp, qq = rng.uniform(1.4, 2.6), rng.uniform(0.9, 1.8)
    dx, dy = X - cx, Y - cy
    u = np.cos(rot) * dx + np.sin(rot) * dy
    v = -np.sin(rot) * dx + np.cos(rot) * dy
    re = np.sqrt(u ** 2 + (v * a / b) ** 2) / a
    z = h0 * np.clip(1.0 - re ** pp, 0.0, None) ** qq
    if kind == "asym":
        z = z * (1.0 + 0.18 * np.clip(u / a, -1, 1)) + 120.0 * (X / half_km)
    elif kind == "trough":
        ta = rng.uniform(0, np.pi)
        off = rng.uniform(-4, 4)
        dline = np.abs(-np.sin(ta) * (X - cx) + np.cos(ta) * (Y - cy) - off)
        z = np.maximum(z - rng.uniform(250, 650) * np.exp(-(dline ** 2) / (2 * rng.uniform(0.8, 1.8) ** 2))
                       * (z > 300), 0.0)
    elif kind == "bump":
        bx, by = cx + rng.uniform(-6, 6), cy + rng.uniform(-6, 6)
        z = z + rng.uniform(300, 800) * np.exp(-(((X - bx) ** 2 + (Y - by) ** 2) / (2 * rng.uniform(1.5, 3.0) ** 2)))
    amp = rng.uniform(60, 160) if kind == "rough" else rng.uniform(8, 25)
    z = z + correlated_noise(rng, z.shape, amp)
    if noise is not None:
        z = z + noise
    summit = np.unravel_index(int(np.argmax(z)), z.shape)
    return _north_up(z, ax), spacing_km, spacing_km, summit, {"kind": str(kind), "a_km": a, "b_km": b, "h0_m": h0, "p": pp, "q": qq}


def _north_up(z_y_ascending, ax):
    return z_y_ascending[::-1].copy()


def haulani_noise_patches(n_patch=6, shape=(89, 89), spacing_km=0.25, seed=0):
    """Detrended roughness patches from flat parts of the Haulani DLR DTM.

    Returns (list of arrays matching shape, info dict). Falls back to synthetic
    correlated noise when the DTM is not on this machine.
    """
    rng = np.random.default_rng(seed)
    path = DATA / "maps" / f"{DLR_DTM['haulani']}.IMG"
    if not path.exists():
        return [correlated_noise(rng, shape, 20.0) for _ in range(n_patch)], {"source": "synthetic fallback (Haulani DTM missing)"}
    prod = read_map(path)
    px_km = prod.grid.m_per_px / 1000.0
    f = max(1, int(round(spacing_km / px_km)))
    win = int(shape[0] * f)
    cands = []
    step = max(win // 2, 64)
    for l0 in range(0, prod.data.shape[0] - win, step):
        for s0 in range(0, prod.data.shape[1] - win, step):
            w = prod.window(l0, l0 + win, s0, s0 + win)
            if np.isfinite(w).mean() < 0.99:
                continue
            ds = block_median(w, f)[:shape[0], :shape[1]]
            if ds.shape != shape or not np.isfinite(ds).all():
                continue
            yy, xx = np.mgrid[0:shape[0], 0:shape[1]]
            plane = plane_eval(robust_plane(xx.ravel(), yy.ravel(), ds.ravel()), xx, yy)
            rough = ds - plane - ndimage.gaussian_filter(ds - plane, 2.0)
            cands.append((float(np.std(rough)), (l0, s0), rough.astype(np.float32)))
    cands.sort(key=lambda c: c[0])
    picked, used = [], []
    for sd, origin, rough in cands:
        if any(abs(origin[0] - u[0]) < win and abs(origin[1] - u[1]) < win for u in used):
            continue
        picked.append(rough)
        used.append(origin)
        if len(picked) >= n_patch:
            break
    while len(picked) < n_patch:
        picked.append(correlated_noise(rng, shape, 20.0))
    info = {"source": str(path), "downsample_factor": f, "patch_origins": [list(u) for u in used],
            "roughness_std_m": [float(np.std(p)) for p in picked]}
    return picked, info


def _synth_case(task):
    kind, seed, n_starts, blur_px, noise_idx = task
    rng = np.random.default_rng(seed)
    spacing = 0.25
    shape = (int(round(44 / spacing)) + 1,) * 2
    cache = _synth_case._patches
    noise = None
    if cache is not None:
        base = cache[noise_idx % len(cache)]
        if base.shape == shape:
            noise = base
    if kind == "pyramid":
        z, px, py, summit, meta = synth_pyramid(rng, spacing_km=spacing, blur_sigma_px=blur_px, noise=noise)
    else:
        z, px, py, summit, meta = synth_dome(rng, spacing_km=spacing, noise=noise)
    try:
        res = analyse_heightfield(z, px, py, summit, n_starts=n_starts, seed=seed)
        return {"kind": kind, "seed": seed, "blur_sigma_px": blur_px, "meta": meta,
                "pyramid_like": res["pyramid_like"], "verdict": res["verdict"],
                "cv_improvement": res["cv_improvement"], "edge_laplacian_ratio": res["edge_laplacian_ratio"],
                "m1_cv_rms": res["m1_cv_rms"], "m2_cv_rms": res["m2_cv_rms"],
                "m1_rms": res["m1"]["rms"], "m2_rms": res["m2_best"]["rms"], "m2_n": res["m2_best"]["n_faces"],
                "runtime_s": res["runtime_s"]}
    except Exception as e:  # a failed case counts against the gate, recorded honestly
        return {"kind": kind, "seed": seed, "blur_sigma_px": blur_px, "meta": meta,
                "pyramid_like": False, "verdict": "error", "error": str(e)}


def run_synth(n_pyr=50, n_dome=50, n_starts=20, workers=1, seed0=20261226, blur_sigmas_px=(1.0, 2.0, 4.0),
              n_blur=8, spacing_km=0.25):
    patches, info = haulani_noise_patches(n_patch=8, shape=(int(round(44 / spacing_km)) + 1,) * 2, spacing_km=spacing_km)
    _synth_case._patches = patches
    tasks = ([("pyramid", seed0 + i, n_starts, 0.0, i) for i in range(n_pyr)]
             + [("dome", seed0 + 10000 + i, n_starts, 0.0, i) for i in range(n_dome)]
             + [("pyramid", seed0 + 50000 + i, n_starts, float(sg), i)
                for sg in blur_sigmas_px for i in range(n_blur)])
    # patches must be visible to workers: passed through cloudpickle via the function attribute in fork start method
    t0 = time.time()
    if workers > 1:
        import multiprocessing as mp
        ctx = mp.get_context("fork")
        with ProcessPoolExecutor(max_workers=workers, mp_context=ctx) as ex:
            results = list(ex.map(_synth_case, tasks))
    else:
        results = [_synth_case(t) for t in tasks]
    pyr = [r for r in results if r["kind"] == "pyramid" and r["blur_sigma_px"] == 0.0]
    dom = [r for r in results if r["kind"] == "dome"]
    blur = {}
    for sg in blur_sigmas_px:
        sub = [r for r in results if r["kind"] == "pyramid" and r["blur_sigma_px"] == float(sg)]
        blur[str(sg)] = {"n": len(sub), "flagged": int(sum(r["pyramid_like"] for r in sub))}
    return {"n_pyr": n_pyr, "n_dome": n_dome, "n_starts": n_starts, "workers": workers,
            "pyramid_flagged": int(sum(r["pyramid_like"] for r in pyr)),
            "pyramid_rate": float(np.mean([r["pyramid_like"] for r in pyr])) if pyr else float("nan"),
            "dome_flagged": int(sum(r["pyramid_like"] for r in dom)),
            "dome_rate": float(np.mean([r["pyramid_like"] for r in dom])) if dom else float("nan"),
            "gate_pass": bool(pyr and dom and np.mean([r["pyramid_like"] for r in pyr]) >= 0.90
                              and np.mean([r["pyramid_like"] for r in dom]) <= 0.10),
            "blur_pyramid_flagged": blur, "noise_info": info,
            "runtime_s": time.time() - t0, "cases": results}


_synth_case._patches = None


# --- DTM window extraction on a product grid ------------------------------------------------

def _equ_spacings(prod, lat_c):
    north_km = prod.grid.m_per_px / 1000.0
    east_km = north_km * abs(np.cos(np.radians(lat_c)))
    return east_km, north_km


def extract_window(prod, lat_c, lon_c, half_km=22.0):
    """Square DTM window around a point; returns (z, px_km, py_km, summit_rc, (line0, samp0)).

    summit_rc is the highest pixel within 8 km of the point; (line0, samp0) is
    the absolute pixel of the window's top-left corner.
    """
    if prod.grid.kind != "equ":
        raise ValueError("extract_window needs an equirectangular product")
    px_km, py_km = _equ_spacings(prod, lat_c)
    lc, sc = prod.grid.to_pix(lat_c, lon_c)
    nl = int(np.ceil(2 * half_km / py_km)) + 1
    ns = int(np.ceil(2 * half_km / px_km)) + 1
    l0, s0 = int(round(lc)) - nl // 2, int(round(sc)) - ns // 2
    z = prod.window(l0, l0 + nl, s0, s0 + ns)
    dist = np.hypot((np.arange(nl)[:, None] - nl // 2) * py_km, (np.arange(ns)[None, :] - ns // 2) * px_km)
    near = np.where(dist <= 8.0, z, -np.inf)
    rc = np.unravel_index(int(np.nanargmax(near)), z.shape)
    return z, px_km, py_km, (int(rc[0]), int(rc[1])), (l0, s0)


def analyse_product(prod, lat_c, lon_c, crater_b_latlon=None, **kw):
    z, px_km, py_km, rc, origin = extract_window(prod, lat_c, lon_c, half_km=23.0)
    cb_xy = None
    if crater_b_latlon is not None:
        bl, bs = prod.grid.to_pix(crater_b_latlon[0], crater_b_latlon[1])
        cb_xy = (float((bs - (origin[1] + rc[1])) * px_km), float(((origin[0] + rc[0]) - bl) * py_km))
    return analyse_heightfield(z, px_km, py_km, rc, crater_b_xy=cb_xy, **kw)


# --- C2 --------------------------------------------------------------------------------------

def _sample_grid(prod, lat_c, lon_c, half_km, n):
    """n by n height sample, north up, plus km coordinate vectors (x east, y north)."""
    if prod.grid.kind != "equ":
        raise ValueError("_sample_grid needs an equirectangular product")
    px_km, py_km = _equ_spacings(prod, lat_c)
    lc, sc = prod.grid.to_pix(lat_c, lon_c)
    xs = np.linspace(-half_km, half_km, n)
    ys = np.linspace(half_km, -half_km, n)  # row 0 northmost
    pad = 3
    l0 = int(np.floor(lc - half_km / py_km)) - pad
    l1 = int(np.ceil(lc + half_km / py_km)) + pad + 1
    s0 = int(np.floor(sc - half_km / px_km)) - pad
    s1 = int(np.ceil(sc + half_km / px_km)) + pad + 1
    w = prod.window(l0, l1, s0, s1)
    lines = lc - ys[:, None] / py_km - l0
    samps = sc + xs[None, :] / px_km - s0
    out = ndimage.map_coordinates(w, [np.repeat(lines, n, axis=1).ravel(), np.repeat(samps, n, axis=0).ravel()],
                                  order=1, mode="constant", cval=np.nan).reshape(n, n)
    return out, xs, ys


def ahuna_field(prod, summit_latlon, crater_b_latlon=CRATER_B):
    """64 by 64 height-above-base field in a plus/minus 14 km box, and its volume (m km^2)."""
    z_big, xs_big, ys_big = _sample_grid(prod, summit_latlon[0], summit_latlon[1], 22.0, 221)
    X, Y = np.meshgrid(xs_big, ys_big)
    r = np.hypot(X, Y)
    ann = np.isfinite(z_big) & (r >= 13.0) & (r <= 20.0)
    dlon = (crater_b_latlon[1] - summit_latlon[1] + 180) % 360 - 180
    cbx = np.radians(dlon) * R_KM * np.cos(np.radians(summit_latlon[0]))
    cby = np.radians(crater_b_latlon[0] - summit_latlon[0]) * R_KM
    ann &= np.hypot(X - cbx, Y - cby) > 12.0
    coef = robust_plane(X[ann], Y[ann], z_big[ann])
    h_big = z_big - plane_eval(coef, X, Y)
    z64, xs, ys = _sample_grid(prod, summit_latlon[0], summit_latlon[1], 14.0, 64)
    X64, Y64 = np.meshgrid(xs, ys)
    h64 = z64 - plane_eval(coef, X64, Y64)
    lab, _ = ndimage.label(np.isfinite(h_big) & (h_big > 200.0))
    cid = int(lab[110, 110])
    cell_big = (float(xs_big[1] - xs_big[0])) ** 2
    vol = float(np.nansum(np.where(lab == cid, np.clip(h_big, 0, None), 0.0)) * cell_big)
    return h64.astype(np.float32), {"volume_m_km2": vol, "base_plane_coef": [float(v) for v in coef]}


def crater_field(prod, lat, lon, d_km):
    """64 by 64 inverted-cavity field for a crater, plus cavity volume and validity."""
    half = 14.0 * d_km / 19.0
    z_big, xs_big, ys_big = _sample_grid(prod, lat, lon, float(d_km), 129)
    X, Y = np.meshgrid(xs_big, ys_big)
    r = np.hypot(X, Y)
    disc = r <= 0.95 * d_km
    valid_frac = float(np.isfinite(z_big[disc]).mean()) if disc.any() else 0.0
    ann = np.isfinite(z_big) & (r >= 0.6 * d_km) & (r <= 0.9 * d_km)
    if valid_frac < 1.0 or ann.sum() < 100:
        return None, {"valid": False, "valid_frac_disc": valid_frac, "n_annulus_px": int(ann.sum())}
    coef = robust_plane(X[ann], Y[ann], z_big[ann])
    z64, xs, ys = _sample_grid(prod, lat, lon, half, 64)
    X64, Y64 = np.meshgrid(xs, ys)
    field = -(z64 - plane_eval(coef, X64, Y64))
    cavity = -(z_big - plane_eval(coef, X, Y))
    cell = float(xs_big[1] - xs_big[0]) ** 2
    vol = float(np.nansum(np.where(r <= 0.55 * d_km, np.clip(cavity, 0, None), 0.0)) * cell)
    return field.astype(np.float32), {"valid": True, "valid_frac_disc": valid_frac,
                                      "n_annulus_px": int(ann.sum()), "volume_m_km2": vol,
                                      "half_km": half, "base_plane_coef": [float(v) for v in coef]}


def select_controls(craters, exclude_km_from_ahuna=40.0):
    sel = craters[(craters["D_km"] >= 14) & (craters["D_km"] <= 24) & (craters["lat"].abs() <= 60)].copy()
    d_ahuna = gc_km(sel["lat"].values, sel["lon"].values, AHUNA_LATLON[0], AHUNA_LATLON[1])
    d_b = gc_km(sel["lat"].values, sel["lon"].values, CRATER_B[0], CRATER_B[1])
    sel = sel[(d_ahuna > exclude_km_from_ahuna) & (d_b > 1.0)]
    return sel.reset_index(drop=True)


def run_c2_controls(prod=None):
    """All valid control craters: fields and cavity volumes. Never touches Ahuna or Crater B."""
    t0 = time.time()
    prod = prod or read_map(DATA / "maps" / f"{HAMO_DTM}.IMG")
    ctr = select_controls(read_craters())
    rows, fields = [], {}
    for _, row in ctr.iterrows():
        field, info = crater_field(prod, float(row["lat"]), float(row["lon"]), float(row["D_km"]))
        rec = {"id": str(row["id"]), "lat": float(row["lat"]), "lon": float(row["lon"]),
               "D_km": float(row["D_km"]), "depth_km": float(row["depth_km"]) if np.isfinite(row["depth_km"]) else None,
               **{k: info.get(k) for k in ("valid", "valid_frac_disc", "n_annulus_px", "volume_m_km2")}}
        rows.append(rec)
        if field is not None:
            fields[str(row["id"])] = field
    return {"rows": rows, "fields": fields, "n_candidates": int(len(ctr)), "n_valid": len(fields),
            "runtime_s": time.time() - t0, "dtm": HAMO_DTM}


def similarity(ahuna, crater, scales=SCALES):
    """Max Pearson r of crater field against ahuna over rotation (5 deg), mirror and scale."""
    ahuna = np.asarray(ahuna, float)
    crater = np.asarray(crater, float)
    n = crater.shape[0]
    yy, xx = np.mgrid[0:n, 0:n]
    cx = xx - (n - 1) / 2.0
    cy = yy - (n - 1) / 2.0
    best, best_cfg = -np.inf, None
    a_flat = ahuna.ravel()
    for mirror in (False, True):
        base = crater[:, ::-1] if mirror else crater
        base_f = np.where(np.isfinite(base), base, np.nan)
        for th_deg in range(0, 360, 5):
            th = np.radians(th_deg)
            ct, st = np.cos(th), np.sin(th)
            for sc in scales:
                sx = (ct * cx + st * cy) / sc + (n - 1) / 2.0
                sy = (-st * cx + ct * cy) / sc + (n - 1) / 2.0
                warped = ndimage.map_coordinates(base_f, [sy.ravel(), sx.ravel()], order=1,
                                                 mode="constant", cval=np.nan).reshape(n, n).ravel()
                ok = np.isfinite(a_flat) & np.isfinite(warped)
                if ok.sum() < 500:
                    continue
                a, b = a_flat[ok], warped[ok]
                if np.std(a) == 0 or np.std(b) == 0:
                    continue
                r = float(np.corrcoef(a, b)[0, 1])
                if r > best:
                    best, best_cfg = r, {"rotation_deg": th_deg, "mirror": mirror, "scale": sc}
    return best, best_cfg


def run_c2(prod_hamo=None, prod_dlr=None, control_fields=None, n_check_controls=None, control_volumes=None):
    """Full C2: S for Crater B against Ahuna in HAMO, p over stored controls, volumes, DLR repeat."""
    prod_hamo = prod_hamo or read_map(DATA / "maps" / f"{HAMO_DTM}.IMG")
    ah, ah_info = ahuna_field(prod_hamo, AHUNA_LATLON)
    b_crater = read_craters()
    brow = b_crater.iloc[int(np.argmin(gc_km(b_crater["lat"].values, b_crater["lon"].values, *CRATER_B)))]
    bf, b_info = crater_field(prod_hamo, float(brow["lat"]), float(brow["lon"]), float(brow["D_km"]))
    s_b, cfg_b = similarity(ah, bf)
    out = {"S_B": s_b, "S_B_config": cfg_b, "crater_B": {"id": str(brow["id"]), "lat": float(brow["lat"]),
             "lon": float(brow["lon"]), "D_km": float(brow["D_km"])},
           "ahuna_volume_m_km2": ah_info["volume_m_km2"], "crater_B_cavity_volume_m_km2": b_info["volume_m_km2"],
           "volume_ratio_ahuna_to_craterB": ah_info["volume_m_km2"] / b_info["volume_m_km2"]}
    if control_fields:
        ss, vols = [], {}
        items = list(control_fields.items())
        if n_check_controls:
            items = items[:n_check_controls]
        for cid, field in items:
            s, _ = similarity(ah, field)
            ss.append(s)
        out["n_controls_used"] = len(ss)
        out["p_value"] = float((1 + sum(1 for s in ss if s >= s_b)) / (1 + len(ss)))
        out["control_S_max"] = float(max(ss)) if ss else None
        out["control_S_median"] = float(np.median(ss)) if ss else None
    if control_volumes:
        cv = np.asarray(control_volumes, float)
        out["ahuna_volume_percentile_among_control_cavities"] = float(100.0 * np.mean(cv < ah_info["volume_m_km2"]))
        out["n_control_volumes"] = int(len(cv))
    out["verdict"] = "unusual" if out.get("p_value") is not None and out["p_value"] <= 0.05 else "not unusual"
    if prod_dlr is not None:
        ah_d, _ = ahuna_field(prod_dlr, AHUNA_LATLON)
        bf_d, _ = crater_field(prod_dlr, float(brow["lat"]), float(brow["lon"]), float(brow["D_km"]))
        s_d, cfg_d = similarity(ah_d, bf_d)
        out["dlr_repeat"] = {"S_B": s_d, "config": cfg_d}
    return out


# --- C3 helpers --------------------------------------------------------------------------------

def d2_percentile(value, reference):
    """Percentile (0 to 100) of value among reference D2 scores; ties count half."""
    ref = np.asarray(reference, float)
    ref = ref[np.isfinite(ref)]
    if len(ref) == 0:
        return float("nan")
    return float(100.0 * (np.sum(ref < value) + 0.5 * np.sum(ref == value)) / len(ref))


def dominant_edge_directions(img, n_dirs=4, min_peak_frac=0.25):
    """Strongest edge orientations (degrees, modulo 180) from a gradient orientation histogram."""
    a = np.asarray(img, float)
    ok = np.isfinite(a)
    a = np.where(ok, a, np.nanmean(a[ok]) if ok.any() else 0.0)
    gy, gx = np.gradient(ndimage.gaussian_filter(a, 1.0))
    mag = np.hypot(gx, gy)
    ang = (np.degrees(np.arctan2(gy, gx)) + 90.0) % 180.0  # edge direction, perpendicular to gradient
    hist, edges = np.histogram(ang, bins=180, range=(0, 180), weights=mag)
    hist = ndimage.gaussian_filter1d(hist, 1.5, mode="wrap")
    peaks = []
    order = np.argsort(hist)[::-1]
    for idx in order:
        if hist[idx] < min_peak_frac * hist.max():
            break
        c = float(edges[idx] + 0.5)
        if all(min(abs(c - p), 180 - abs(c - p)) > 12 for p in peaks):
            peaks.append(c)
        if len(peaks) >= n_dirs:
            break
    return sorted(peaks)


def _angle_diff180(a, b):
    d = abs((a - b) % 180.0)
    return min(d, 180.0 - d)


def edge_persistence(square_latlon, expected_dirs_deg, proj_dir=None, half_km=2.0, tol_deg=3.0, ppd=256.0):
    """For each projected Occator frame, which expected edge directions appear (within tol).

    Frames are the data/proj/occator npz files from isis_map.load (dn on the
    DLR Occator grid). Returns one record per frame file found.
    """
    proj_dir = Path(proj_dir) if proj_dir else DATA / "proj" / "occator"
    records = []
    if not proj_dir.exists():
        return records
    # square pixel on the Occator DLR grid
    prod = read_map(DATA / "maps" / f"{DLR_DTM['occator']}.IMG")
    lc, sc = prod.grid.to_pix(square_latlon[0], square_latlon[1])
    half_px = int(round(half_km * 1000.0 / prod.grid.m_per_px))
    for path in sorted(proj_dir.glob("*.npz")):
        with np.load(path) as z:
            dn = z["dn"].astype(float)
            l0, s0 = int(z["line0"]), int(z["samp0"])
        r0, c0 = int(round(lc)) - half_px - l0, int(round(sc)) - half_px - s0
        win = dn[max(r0, 0):r0 + 2 * half_px, max(c0, 0):c0 + 2 * half_px]
        if win.size < 400 or np.isfinite(win).mean() < 0.5:
            records.append({"product": path.stem, "status": "window too small or mostly missing"})
            continue
        found = dominant_edge_directions(win)
        matched = [float(e) for e in expected_dirs_deg
                   if any(_angle_diff180(e, f) <= tol_deg for f in found)]
        records.append({"product": path.stem, "status": "ok", "directions_found_deg": found,
                        "expected_matched_deg": matched, "n_matched": len(matched)})
    return records


def relief_along_edges(prod, centre_latlon, edge_dirs_deg, half_km=2.0, n_samples=101):
    """DTM height variation along straight segments through the centre in each edge direction.

    Heights are plane-detrended over the sampled box. Reports the robust range
    (95th minus 5th percentile, m) and standard deviation along each segment.
    """
    z, xs, ys = _sample_grid(prod, centre_latlon[0], centre_latlon[1], half_km * 1.2, 201)
    X, Y = np.meshgrid(xs, ys)
    coef = robust_plane(X[np.isfinite(z)], Y[np.isfinite(z)], z[np.isfinite(z)])
    zd = z - plane_eval(coef, X, Y)
    out = {}
    for d in edge_dirs_deg:
        th = np.radians(float(d))
        ts = np.linspace(-half_km, half_km, n_samples)
        cols = (ts * np.cos(th) - xs[0]) / (xs[1] - xs[0])
        rows = (ys[0] - ts * np.sin(th)) / (ys[0] - ys[1])
        vals = ndimage.map_coordinates(zd, [rows, cols], order=1, mode="constant", cval=np.nan)
        v = vals[np.isfinite(vals)]
        out[f"{float(d):.1f}"] = {"n": int(len(v)),
                                  "robust_range_m": float(np.percentile(v, 95) - np.percentile(v, 5)) if len(v) > 10 else float("nan"),
                                  "std_m": float(np.std(v)) if len(v) else float("nan")}
    return out


def c3_verdict(d2_pct, persistence_records):
    n_frames = sum(1 for r in persistence_records if r.get("status") == "ok")
    n_persist = sum(1 for r in persistence_records if r.get("status") == "ok" and r.get("n_matched", 0) >= 1)
    outlier = bool(np.isfinite(d2_pct) and d2_pct >= 99.9 and n_persist >= 3)
    return {"d2_percentile": d2_pct, "n_frames_usable": n_frames, "n_frames_edge_persistent": n_persist,
            "verdict": "geometric outlier" if outlier else "not an outlier"}


# --- CLIs -------------------------------------------------------------------------------------

def _write_json(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, indent=1, default=float))
    tmp.replace(path)
    print(f"wrote {path}")


def _guard_open(args):
    if not getattr(args, "open_main", False):
        raise SystemExit("refused: this opens a main target (Ahuna box/region or Occator). "
                         "Pass --open-main after the freeze, or use synth / c2-controls for practice.")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("synth", help="C1 synthetic gate: pyramids vs smooth domes, plus blur series")
    p.add_argument("--n-pyr", type=int, default=50)
    p.add_argument("--n-dome", type=int, default=50)
    p.add_argument("--starts", type=int, default=20)
    p.add_argument("--workers", type=int, default=1)
    p.add_argument("--n-blur", type=int, default=8)
    p.add_argument("--out", default="results/practice/claims_synth.json")

    p = sub.add_parser("c2-controls", help="extract all valid control crater fields/volumes (HAMO DTM)")
    p.add_argument("--out", default="results/practice/c2_controls.json")
    p.add_argument("--fields-out", default="results/practice/c2_control_fields.npz")

    p = sub.add_parser("c1", help="C1 on Ahuna Mons (frozen target only)")
    p.add_argument("--open-main", action="store_true")
    p.add_argument("--dtm", choices=["dlr", "hamo"], default="dlr")
    p.add_argument("--out", default="results/claims/c1.json")

    p = sub.add_parser("c2", help="C2 on Ahuna vs Crater B (frozen target only)")
    p.add_argument("--open-main", action="store_true")
    p.add_argument("--controls-fields", default="results/practice/c2_control_fields.npz")
    p.add_argument("--controls-json", default="results/practice/c2_controls.json")
    p.add_argument("--out", default="results/claims/c2.json")

    p = sub.add_parser("c3", help="C3 helpers on the Occator square (frozen target only)")
    p.add_argument("--open-main", action="store_true")
    p.add_argument("--square-lat", type=float, required=True)
    p.add_argument("--square-lon", type=float, required=True)
    p.add_argument("--edge-dirs", default="", help="comma-separated edge directions in degrees; default: DTM gradient peaks")
    p.add_argument("--d2-score", type=float, default=None)
    p.add_argument("--d2-table", default="", help="CSV with a column starting 'd2' holding all tiles' D2 scores")
    p.add_argument("--d2-col", default="")
    p.add_argument("--out", default="results/claims/c3.json")

    p = sub.add_parser("domes", help="C1 pipeline on the 10 named reference domes (frozen targets only)")
    p.add_argument("--open-main", action="store_true")
    p.add_argument("--out", default="results/claims/domes.json")
    args = ap.parse_args()

    if args.cmd == "synth":
        res = run_synth(args.n_pyr, args.n_dome, args.starts, args.workers, n_blur=args.n_blur)
        _write_json(ROOT / args.out, res)
        print(f"pyramids flagged {res['pyramid_flagged']}/{res['n_pyr']}, domes flagged "
              f"{res['dome_flagged']}/{res['n_dome']}, gate {'PASS' if res['gate_pass'] else 'FAIL'}, "
              f"{res['runtime_s']:.0f}s")
        return
    if args.cmd == "c2-controls":
        res = run_c2_controls()
        fields = res.pop("fields")
        _write_json(ROOT / args.out, res)
        fpath = ROOT / args.fields_out
        fpath.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(fpath, **fields)
        print(f"valid controls {res['n_valid']} of {res['n_candidates']} candidates, "
              f"fields -> {fpath}, {res['runtime_s']:.0f}s")
        return

    _guard_open(args)
    if args.cmd == "c1":
        prod_name = DLR_DTM["ahuna"] if args.dtm == "dlr" else HAMO_DTM
        prod = read_map(DATA / "maps" / f"{prod_name}.IMG")
        res = analyse_product(prod, *AHUNA_LATLON, crater_b_latlon=CRATER_B, n_starts=20, seed=1)
        res["dtm"] = prod_name
        res["summit_gazetteer_latlon"] = list(AHUNA_LATLON)
        _write_json(ROOT / args.out, res)
        print(res["verdict"], f"CV improvement {res['cv_improvement']:.2f}, edge ratio {res['edge_laplacian_ratio']:.2f}")
    elif args.cmd == "c2":
        fields = {}
        fpath = ROOT / args.controls_fields
        if fpath.exists():
            with np.load(fpath) as z:
                fields = {k: z[k] for k in z.files}
        control_vols = []
        cpath = ROOT / args.controls_json
        if cpath.exists():
            cj = json.loads(cpath.read_text())
            control_vols = [r["volume_m_km2"] for r in cj["rows"] if r.get("volume_m_km2") is not None]
        prod_hamo = read_map(DATA / "maps" / f"{HAMO_DTM}.IMG")
        prod_dlr = read_map(DATA / "maps" / f"{DLR_DTM['ahuna']}.IMG")
        res = run_c2(prod_hamo, prod_dlr, fields, control_volumes=control_vols)
        _write_json(ROOT / args.out, res)
        print(f"S_B {res['S_B']:.3f}, p {res.get('p_value')}, verdict {res['verdict']}")
    elif args.cmd == "c3":
        prod = read_map(DATA / "maps" / f"{DLR_DTM['occator']}.IMG")
        centre = (args.square_lat, args.square_lon)
        square_csv = DATA / "occator_square.csv"
        if square_csv.exists() and args.square_lat == 0.0 and args.square_lon == 0.0:
            import pandas as pd
            r = pd.read_csv(square_csv).iloc[0]
            centre = (float(r["lat"]), float(r["lon"]))
        if args.edge_dirs:
            dirs = [float(v) for v in args.edge_dirs.split(",") if v.strip()]
        else:
            z, _, _ = _sample_grid(prod, centre[0], centre[1], 2.4, 201)
            dirs = dominant_edge_directions(z)
        records = edge_persistence(centre, dirs)
        relief = relief_along_edges(prod, centre, dirs)
        ref = None
        if args.d2_table:
            import pandas as pd
            tpath = Path(args.d2_table)
            t = pd.read_csv(tpath if tpath.is_absolute() else ROOT / tpath)
            col = args.d2_col or [c for c in t.columns if c.lower().startswith("d2")][0]
            ref = t[col].to_numpy(float)
        pct = d2_percentile(args.d2_score, ref) if (ref is not None and args.d2_score is not None) else None
        res = {"square_latlon": list(centre), "edge_dirs_deg": dirs, "persistence": records,
               "dtm_relief": relief, **c3_verdict(pct if pct is not None else float("nan"), records)}
        _write_json(ROOT / args.out, res)
        print(res["verdict"], f"D2 percentile {pct}, persistent frames {res['n_frames_edge_persistent']}")
    elif args.cmd == "domes":
        gaz = read_gazetteer()
        prod = read_map(DATA / "maps" / f"{HAMO_DTM}.IMG")
        results = {}
        for name in REFERENCE_DOMES:
            row = gaz[gaz["name"].str.lower() == name.lower()]
            if not len(row):
                results[name] = {"status": "not in gazetteer"}
                continue
            lat, lon = float(row.iloc[0]["lat"]), float(row.iloc[0]["lon"])
            try:
                r = analyse_product(prod, lat, lon, n_starts=20, seed=2)
                r["gazetteer_latlon"] = [lat, lon]
                results[name] = r
            except Exception as e:
                results[name] = {"status": f"error: {e}", "gazetteer_latlon": [lat, lon]}
        _write_json(ROOT / args.out, {"dtm": HAMO_DTM, "domes": results})
        for name, r in results.items():
            print(name, r.get("verdict", r.get("status")))




if __name__ == "__main__":
    main()

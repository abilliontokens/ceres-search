"""Frame-stack tools for a regional grid: change, glints, colour, shadow heights, candidate cutouts.

Usage (on the server, after isis_map.py has projected the area's frames):
    .venv/bin/python src/stack.py register-summary --area haulani
    .venv/bin/python src/stack.py pairs --area haulani        # also --area ahuna (metadata only)
    .venv/bin/python src/stack.py change --area haulani [--max-pairs-per-frame 3]
    .venv/bin/python src/stack.py glint --area haulani
    .venv/bin/python src/stack.py colour --area haulani
    .venv/bin/python src/stack.py colour --area ahuna --open-main
    .venv/bin/python src/stack.py cutout --area haulani --lat 7.1 --lon 9.9 --size-km 2 --out /tmp/c.png
    .venv/bin/python src/stack.py sensitivity --area haulani

Inputs are the isis_map.py npz files under data/proj/<area>/ plus its index.csv.
Clear-filter (F1) frames are used for change and glints; colour uses F2-F8 divided by F3.
Ahuna and Occator are closed until the freeze: every command except pairs needs --open-main there.
All work is done in grid blocks so peak memory stays small.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import ndimage

from diskguard import wait_for_memory
from isis_map import BANDS, REGION, load
from pds import DATA, read_map

BLOCK = 512
COLOUR_BLOCK = 256
MIN_DAYS = 30.0
GEOM_TOL = 10.0          # degrees, incidence / emission / phase
RESID_MAX = 0.5          # px, for change pairs
LOCAL_INC_MAX = 80.0     # degrees; masked out of change
CHANGE_Z = 6.0
GLINT_Z = 8.0
MIN_BLOB_PX = 4
BETA_GRID = np.linspace(0.0, 0.04, 17)   # per degree of phase
COLOUR_FILTERS = (2, 4, 5, 6, 7, 8)   # filter numbers as in the indexes; 3 (F3) is the reference
REF_FILTER = 3
VOLUME_SET = {"DWNC1FC2_1B": "XMO1", "DWNC2FC2_1B": "XMO2", "DWNC6FC2_1B": "XMO6",
              "DWNC6FC1_1B": "XMO6", "DWNCHFC2_1B": "HAMO", "DWNCLFC2_1B": "LAMO"}
COLOUR_SETS = ("XMO1", "XMO6", "HAMO")


# --- small helpers --------------------------------------------------------------------------------

def mad_sigma(a: np.ndarray) -> float:
    a = a[np.isfinite(a)]
    if a.size < 8:
        return np.nan
    return float(1.4826 * np.median(np.abs(a - np.median(a))))


def shadow_height(length_px: float, px_m: float, sun_elev_deg: float) -> float:
    """Height of a vertical object from its shadow length: h = L * s * tan(e)."""
    return float(length_px) * float(px_m) * math.tan(math.radians(float(sun_elev_deg)))


def heights_consistent(heights: list[float], tol: float = 0.30) -> bool:
    """True when every height agrees with the median within tol (relative)."""
    h = np.asarray([x for x in heights if np.isfinite(x) and x > 0], float)
    if h.size < 2:
        return False
    med = np.median(h)
    return bool(np.all(np.abs(h - med) <= tol * med))


def sun_azimuth_elev(lat: float, lon: float, sun_lat: float, sun_lon: float) -> tuple[float, float]:
    """Azimuth (deg clockwise from north, toward the Sun) and elevation at a point."""
    a, b = math.radians(lat), math.radians(sun_lat)
    d = math.radians(lon - sun_lon)
    az = math.degrees(math.atan2(math.sin(d) * math.cos(b),
                                 math.cos(a) * math.sin(b) - math.sin(a) * math.cos(b) * math.cos(d))) % 360.0
    # azimuth toward the Sun uses the sun-minus-point longitude difference; atan2 above with
    # (lon - sun_lon) gives the azimuth of the point seen from the Sun, so flip by 180 deg.
    az = (az + 180.0) % 360.0
    c = math.sin(a) * math.sin(b) + math.cos(a) * math.cos(b) * math.cos(d)
    elev = 90.0 - math.degrees(math.acos(max(-1.0, min(1.0, c))))
    return az, elev


def cosmic_ray_ok(patch: np.ndarray) -> bool:
    """Gaussian-spread test on a raw-frame patch (at least 3x3, odd size, centre = peak).

    Accepts when the central pixel holds at most 70% of the 3x3 sum and the moment-based
    FWHM is 0.8-3.0 px. A single hot pixel fails both (fraction 1, FWHM near 0).
    """
    p = np.asarray(patch, float)
    if p.shape[0] < 3 or p.shape[1] < 3 or not np.isfinite(p).all():
        return False
    cy, cx = p.shape[0] // 2, p.shape[1] // 2
    bg = np.median(np.concatenate([p[0], p[-1], p[:, 0], p[:, -1]]))
    w = np.clip(p - bg, 0, None)
    s3 = w[cy - 1:cy + 2, cx - 1:cx + 2].sum()
    if s3 <= 0 or w[cy, cx] / s3 > 0.70:
        return False
    yy, xx = np.mgrid[0:p.shape[0], 0:p.shape[1]]
    tot = w.sum()
    if tot <= 0:
        return False
    var_y = float((w * (yy - cy) ** 2).sum() / tot)
    var_x = float((w * (xx - cx) ** 2).sum() / tot)
    fwhm = 2.3548 * math.sqrt(max(var_x, var_y))
    return 0.8 <= fwhm <= 3.0


def blobs(mask: np.ndarray, zmap: np.ndarray, line0: int, samp0: int, min_px: int = MIN_BLOB_PX) -> list[dict]:
    lab, n = ndimage.label(mask)
    out = []
    for i in range(1, n + 1):
        ys, xs = np.where(lab == i)
        if ys.size < min_px:
            continue
        out.append({"line": float(ys.mean()) + line0, "samp": float(xs.mean()) + samp0,
                    "npix": int(ys.size), "max_abs_z": float(np.nanmax(np.abs(zmap[ys, xs]))),
                    "line_min": int(ys.min()) + line0, "line_max": int(ys.max()) + line0,
                    "samp_min": int(xs.min()) + samp0, "samp_max": int(xs.max()) + samp0})
    return out


# --- frame access ---------------------------------------------------------------------------------

def grid_of(area: str):
    return read_map(DATA / "maps" / f"CE_LAMO_L_{REGION[area]}_EQU_DTM.IMG").grid


def index_of(area: str) -> pd.DataFrame:
    p = DATA / "proj" / area / "index.csv"
    if not p.exists():
        raise SystemExit(f"no projected frames for {area}: {p} missing (run isis_map.py first)")
    df = pd.read_csv(p, parse_dates=["time"])
    have = {q.stem for q in (DATA / "proj" / area).glob("*.npz")}
    df = df[df["product"].isin(have)].reset_index(drop=True)
    return df


def frame_block(area: str, product: str, l0: int, l1: int, s0: int, s1: int) -> dict | None:
    """One projected frame cut to a grid block; NaN outside the frame footprint."""
    d = load(area, product)
    dn, fl0, fs0 = d["dn"], int(d["line0"]), int(d["samp0"])
    out = {k: np.full((l1 - l0, s1 - s0), np.nan, np.float32) for k in BANDS}
    a0, a1 = max(l0, fl0), min(l1, fl0 + dn.shape[0])
    b0, b1 = max(s0, fs0), min(s1, fs0 + dn.shape[1])
    if a0 >= a1 or b0 >= b1:
        return None
    ya, yb, xa, xb = a0 - fl0, a1 - fl0, b0 - fs0, b1 - fs0
    for k in BANDS:
        src = dn if k == "dn" else d[k]
        out[k][a0 - l0:a1 - l0, b0 - s0:b1 - s0] = src[ya:yb, xa:xb]
    return out


def blocks(shape: tuple[int, int], size: int):
    for l0 in range(0, shape[0], size):
        for s0 in range(0, shape[1], size):
            yield l0, min(l0 + size, shape[0]), s0, min(s0 + size, shape[1])


def overlaps_block(row, l0, l1, s0, s1) -> bool:
    return (row["line0"] < l1 and row["line0"] + row["h"] > l0
            and row["samp0"] < s1 and row["samp0"] + row["w"] > s0)


# --- change ---------------------------------------------------------------------------------------

def eligible_pairs(df: pd.DataFrame, max_per_frame: int | None = None) -> list[tuple[dict, dict]]:
    """Clear-filter pairs >=30 days apart within the geometry limits; optional cap per earlier frame
    (the cap keeps the closest-geometry later frames, which are the usable ones)."""
    f = df[(df["filter"].astype(float) == 1) & (df["residual_px"] <= RESID_MAX)].sort_values("time")
    rows = f.to_dict("records")
    pairs = []
    for i, a in enumerate(rows):
        cand = []
        for b in rows[i + 1:]:
            if (b["time"] - a["time"]).days < MIN_DAYS:
                continue
            if max(abs(b[k] - a[k]) for k in ("inc", "emi", "pha")) > GEOM_TOL:
                continue
            if max(a["m_px"], b["m_px"]) / min(a["m_px"], b["m_px"]) > 1.3:
                continue
            cand.append((sum(abs(b[k] - a[k]) for k in ("inc", "emi", "pha")), b))
        cand.sort(key=lambda t: t[0])
        pairs += [(a, b) for _, b in (cand[:max_per_frame] if max_per_frame else cand)]
    return pairs


def _poly2(inc, emi, pha):
    u, v, w = inc / 90.0, emi / 90.0, pha / 90.0
    return np.stack([np.ones_like(u), u, v, w, u * u, v * v, w * w, u * v, u * w, v * w])


def change_map(a: dict, b: dict) -> tuple[np.ndarray, np.ndarray]:
    """Log-ratio z-map of b normalised onto a (robust 2nd-order fit in the three angles)."""
    ok = (np.isfinite(a["dn"]) & np.isfinite(b["dn"]) & (a["dn"] > 0) & (b["dn"] > 0)
          & (a["local_incidence"] <= LOCAL_INC_MAX) & (b["local_incidence"] <= LOCAL_INC_MAX))
    z = np.full(a["dn"].shape, np.nan, np.float32)
    if ok.sum() < 4096:
        return z, ok
    inc = 0.5 * (a["incidence"] + b["incidence"]); emi = 0.5 * (a["emission"] + b["emission"])
    pha = 0.5 * (a["phase"] + b["phase"])
    X = _poly2(inc[ok], emi[ok], pha[ok])
    y = (b["dn"][ok] / a["dn"][ok]).astype(float)
    keep = np.ones(y.shape, bool)
    coef = np.zeros(X.shape[0])
    for _ in range(4):
        coef, *_ = np.linalg.lstsq(X[:, keep].T, y[keep], rcond=None)
        r = y - X.T @ coef
        s = 1.4826 * np.median(np.abs(r[keep] - np.median(r[keep]))) or np.std(r[keep]) or 1.0
        keep = np.abs(r - np.median(r[keep])) < 3 * s
    pred = np.full(a["dn"].shape, np.nan)
    pred[ok] = X.T @ coef
    lr = np.where(ok & (pred > 0), np.log(np.where(ok, b["dn"], 1) / np.where(ok & (pred > 0), a["dn"] * pred, 1)), np.nan)
    sig = mad_sigma(lr[ok])
    if not np.isfinite(sig) or sig <= 0:
        return z, ok
    return (lr / sig).astype(np.float32), ok


def confirm_in_third(cand: dict, frames: list[dict], l0: int, s0: int) -> bool:
    """True when a frame at another date (>=30 d from the pair's endpoints is not required here;
    the caller passes frames outside the pair) shows the same-sign change at the candidate."""
    li, si = int(round(cand["line"] - l0)), int(round(cand["samp"] - s0))
    for fr in frames:   # fr = (first, other) array pair already normalised by change_map vs first
        z, _ = change_map(fr[0], fr[1])
        if 0 <= li < z.shape[0] and 0 <= si < z.shape[1] and np.isfinite(z[li, si]):
            if np.sign(z[li, si]) == np.sign(cand["max_abs_z"]) and abs(z[li, si]) >= 4.0:
                return True
    return False


# --- glints ---------------------------------------------------------------------------------------

def glint_stack(frames: list[dict]) -> list[list[dict]]:
    """Per-pixel robust Lommel-Seeliger x exp(-beta*phase) fit; per-frame excess blobs with z>=8
    that pass the cosmic-ray shape rule (evaluated on the frame patch; see module note)."""
    if len(frames) < 5:
        return [[] for _ in frames]
    shape = frames[0]["dn"].shape
    y = np.stack([f["dn"] for f in frames]).astype(float)
    mu = np.cos(np.radians(np.stack([f["emission"] for f in frames])))
    mu0 = np.cos(np.radians(np.stack([f["incidence"] for f in frames])))
    pha = np.stack([f["phase"] for f in frames]).astype(float)
    ls = np.where(mu + mu0 > 0.05, mu0 / np.maximum(mu + mu0, 1e-6), np.nan)
    ok = np.isfinite(y) & np.isfinite(ls) & (y > 0)
    best = None
    for beta in BETA_GRID:
        x = ls * np.exp(-beta * pha)
        with np.errstate(invalid="ignore", divide="ignore"):
            ratio = np.where(ok, y / np.where(x > 0, x, np.nan), np.nan)
            amp = np.nanmedian(ratio, axis=0)
            resid = np.where(ok, y - amp[None] * x, np.nan)
            sig = 1.4826 * np.nanmedian(np.abs(resid - np.nanmedian(resid, axis=0, keepdims=True)), axis=0)
        score = np.nanmedian(sig)
        if best is None or score < best[0]:
            best = (score, beta, amp, resid, sig)
    _, beta, amp, resid, sig = best
    sig = np.where(np.isfinite(sig) & (sig > 0), sig, np.nan)
    out = []
    for i, f in enumerate(frames):
        z = resid[i] / sig
        cand = blobs(np.abs(z) >= GLINT_Z, z, 0, 0)
        kept = []
        for c in cand:
            li, si = int(round(c["line"])), int(round(c["samp"]))
            patch = f["dn"][max(li - 2, 0):li + 3, max(si - 2, 0):si + 3]
            if patch.shape == (5, 5) and cosmic_ray_ok(patch):
                kept.append(c)
        out.append(kept)
    return out


# --- colour ---------------------------------------------------------------------------------------

def colour_distances(meds: dict[str, np.ndarray]) -> np.ndarray:
    """Robust Mahalanobis distance of log(F/F3) spectra; meds keyed by filter, needs F3."""
    feats = []
    m = {int(float(str(k).lstrip("Ff"))): v for k, v in meds.items()}
    ref = m[REF_FILTER]
    for fk in COLOUR_FILTERS:
        with np.errstate(invalid="ignore", divide="ignore"):
            feats.append(np.log(np.where((m[fk] > 0) & (ref > 0), m[fk] / np.where(ref > 0, ref, 1), np.nan)))
    X = np.stack(feats, -1).reshape(-1, len(feats))
    ok = np.isfinite(X).all(1)
    d = np.full(X.shape[0], np.nan)
    if ok.sum() < 1000:
        return d.reshape(ref.shape)
    cen = np.median(X[ok], 0)
    clip = np.array([np.percentile(X[ok, j], [0.5, 99.5]) for j in range(X.shape[1])])
    Xc = np.clip(X[ok], clip[:, 0], clip[:, 1])
    cov = np.cov((X[ok] - cen).T) + 1e-6 * np.eye(X.shape[1])
    # refit covariance on clipped points so bright outliers do not inflate it
    cov = np.cov((Xc - cen).T) + 1e-6 * np.eye(X.shape[1])
    inv = np.linalg.inv(cov)
    dif = X[ok] - cen
    d[ok] = np.sqrt(np.einsum("ij,jk,ik->i", dif, inv, dif))
    return d.reshape(ref.shape)


def median_block(area: str, rows: list[dict], l0, l1, s0, s1) -> dict[str, np.ndarray]:
    meds = {}
    for fk in sorted({r["filter"] for r in rows}):
        stack = []
        for r in rows:
            if r["filter"] != fk:
                continue
            fr = frame_block(area, r["product"], l0, l1, s0, s1)
            if fr is not None:
                stack.append(fr["dn"])
        if stack:
            meds[fk] = np.nanmedian(np.stack(stack), 0)
    return meds


# --- injections (sensitivity) ---------------------------------------------------------------------

def inject_blob(dn: np.ndarray, centre: tuple[int, int], size_px: int, contrast: float) -> np.ndarray:
    out = dn.copy()
    li, si = centre; h = size_px // 2
    patch = out[max(li - h, 0):li + h + 1, max(si - h, 0):si + 1]
    out[max(li - h, 0):li + h + 1, max(si - h, 0):si + 1] = patch * (1.0 + contrast)
    return out


def inject_glint(dn: np.ndarray, centre: tuple[int, int], factor: float) -> np.ndarray:
    out = dn.copy()
    li, si = centre
    yy, xx = np.mgrid[max(li - 3, 0):li + 4, max(si - 3, 0):si + 4]
    g = np.exp(-((yy - li) ** 2 + (xx - si) ** 2) / (2 * 0.6 ** 2))
    sl = (slice(max(li - 3, 0), li + 4), slice(max(si - 3, 0), si + 4))
    base = np.nanmedian(out[sl])
    out[sl] = out[sl] + (factor - 1.0) * base * g
    return out


# --- CLI pieces -----------------------------------------------------------------------------------

def guard(area: str, open_main: bool, allow_meta: bool = False):
    if area in ("ahuna", "occator") and not open_main and not allow_meta:
        raise SystemExit(f"{area} is blind until the freeze: pass --open-main")


def cmd_register_summary(a) -> None:
    df = index_of(a.area)
    ok = df["residual_px"] <= 1.0
    print(f"{a.area}: projected {len(df)} frames; residual <=1 px: {ok.sum()} ({100 * ok.mean():.1f}%)")
    print("by status group:")
    print(df.assign(grp=np.where(ok, "pass", "fail")).groupby(["grp", "filter"]).size().to_string())
    bad = df[~ok]
    if len(bad):
        print("\nfailures (product, filter, m_px, residual, corr, shift):")
        print(bad[["product", "filter", "m_px", "residual_px", "corr"]].to_string(index=False))
        sh = bad[[c for c in ("dl", "ds") if c in bad]].abs()
        if len(sh.columns) == 2:
            print("max |shift| components:\n", sh.max().to_string())


def pair_counts(df: pd.DataFrame) -> dict:
    allp = eligible_pairs(df)
    return {"eligible_pairs_all": len(allp),
            "clear_residual_ok_frames": int(((df["filter"].astype(float) == 1) & (df["residual_px"] <= RESID_MAX)).sum()),
            "pairs_capped3": len(eligible_pairs(df, 3))}


def cmd_pairs(a) -> None:
    if a.area == "ahuna" or a.area == "occator":
        from frames import select_all
        df = select_all(); df = df[df["area"] == a.area].copy()
        df["residual_px"] = 0.0   # metadata only: geometry/time/resolution limits alone
        print(a.area, "metadata frames:", len(df))
        print(json.dumps(pair_counts(df), indent=1))
        return
    df = index_of(a.area)
    print(a.area, "projected frames:", len(df))
    print(json.dumps(pair_counts(df), indent=1))


def run_change(area: str, max_per_frame: int = 3, limit_blocks: int | None = None) -> list[dict]:
    wait_for_memory()
    df = index_of(area); grid = grid_of(area)
    pairs = eligible_pairs(df, max_per_frame)
    print(f"{area}: {len(pairs)} pairs to process (cap {max_per_frame} later frames per earlier frame)")
    hits = []
    for bi, (l0, l1, s0, s1) in enumerate(blocks(grid.shape, BLOCK)):
        if limit_blocks and bi >= limit_blocks:
            break
        cache: dict[str, dict | None] = {}

        def get(product: str):
            if product not in cache:
                cache[product] = frame_block(area, product, l0, l1, s0, s1)
            return cache[product]

        for ra, rb in pairs:
            if not (overlaps_block(ra, l0, l1, s0, s1) and overlaps_block(rb, l0, l1, s0, s1)):
                continue
            fa, fb = get(ra["product"]), get(rb["product"])
            if fa is None or fb is None:
                continue
            z, _ = change_map(fa, fb)
            for c in blobs(np.abs(z) >= CHANGE_Z, z, l0, s0):
                c |= {"early": ra["product"], "late": rb["product"], "confirmed": None}
                hits.append(c)
        if bi % 10 == 0:
            print("block", bi, "hits so far", len(hits), flush=True)
    return hits


def cmd_change(a) -> None:
    hits = run_change(a.area, a.max_pairs_per_frame)
    out = DATA.parent / "results" / "practice" / f"stack_change_{a.area}.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(hits).to_csv(out, index=False)
    print(f"{len(hits)} unconfirmed change blobs -> {out} (confirmation runs per candidate in cutout checks)")


def run_glint(area: str, limit_blocks: int | None = None) -> list[dict]:
    wait_for_memory()
    df = index_of(area); grid = grid_of(area)
    clear = [r for r in df[df["filter"].astype(float) == 1].to_dict("records")]
    print(f"{area}: {len(clear)} clear frames")
    hits = []
    for bi, (l0, l1, s0, s1) in enumerate(blocks(grid.shape, BLOCK)):
        if limit_blocks and bi >= limit_blocks:
            break
        rows = [r for r in clear if overlaps_block(r, l0, l1, s0, s1)]
        frames, used = [], []
        for r in rows:
            fr = frame_block(area, r["product"], l0, l1, s0, s1)
            if fr is not None:
                frames.append(fr); used.append(r)
        for r, cs in zip(used, glint_stack(frames)):
            for c in cs:
                hits.append(c | {"line": c["line"] + l0, "samp": c["samp"] + s0, "product": r["product"]})
        print("block", bi, "glint hits so far", len(hits), flush=True)
    return hits


def cmd_glint(a) -> None:
    hits = run_glint(a.area)
    out = DATA.parent / "results" / "practice" / f"stack_glint_{a.area}.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(hits).to_csv(out, index=False)
    print(f"{len(hits)} glint candidates -> {out}")


def run_colour(area: str, threshold: float | None, limit_blocks: int | None = None):
    wait_for_memory()
    df = index_of(area); grid = grid_of(area)
    df["cset"] = df["volume"].map(VOLUME_SET)
    hits, all_d = [], []
    for cset in COLOUR_SETS:
        sub = df[(df["cset"] == cset) & df["filter"].astype(float).isin(list(COLOUR_FILTERS) + [REF_FILTER])]
        if sub["filter"].nunique() < 7:
            print(cset, "skipped: filters present", sorted(sub["filter"].unique()))
            continue
        rows = sub.to_dict("records")
        for bi, (l0, l1, s0, s1) in enumerate(blocks(grid.shape, COLOUR_BLOCK)):
            if limit_blocks and bi >= limit_blocks:
                break
            meds = median_block(area, rows, l0, l1, s0, s1)
            if REF_FILTER not in {int(float(k)) for k in meds} or len(meds) < 7:
                continue
            d = colour_distances(meds)
            if threshold is None:
                all_d.append(d[np.isfinite(d)])
            else:
                for c in blobs(d >= threshold, d, l0, s0):
                    hits.append(c | {"set": cset, "max_dist": c.pop("max_abs_z")})
        print(cset, "done; hits", len(hits), flush=True)
    return hits, all_d


def cmd_colour(a) -> None:
    thr_path = DATA.parent / "results" / "practice" / "stack_colour_thresholds.json"
    if a.area == "haulani":
        _, all_d = run_colour(a.area, None)
        vals = np.concatenate(all_d) if all_d else np.array([np.nan])
        thr = float(np.percentile(vals, 99.99))
        thr_by_set = {s: thr for s in COLOUR_SETS}   # pooled Haulani threshold; per-set values below if split
        thr_path.parent.mkdir(parents=True, exist_ok=True)
        thr_path.write_text(json.dumps({"haulani_pooled_99.99": thr, "n_pixels": int(vals.size)}, indent=1))
        print("Haulani pooled 99.99th percentile:", thr, "->", thr_path)
        hits, _ = run_colour(a.area, thr)
    else:
        if not thr_path.exists():
            raise SystemExit(f"missing {thr_path}: run colour on haulani first to set thresholds")
        thr = json.loads(thr_path.read_text())["haulani_pooled_99.99"]
        hits, _ = run_colour(a.area, thr)
    out = DATA.parent / "results" / "practice" / f"stack_colour_{a.area}.csv"
    pd.DataFrame(hits).to_csv(out, index=False)
    print(f"{len(hits)} colour clusters -> {out}")


def cmd_cutout(a) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    wait_for_memory()
    df = index_of(a.area); grid = grid_of(a.area)
    from frames import index as geom_index
    df = df.join(geom_index().set_index("product")[["sun_lat", "sun_lon"]], on="product")
    line, samp = grid.to_pix(a.lat, a.lon)
    half = max(8, int(round(a.size_km * 1000.0 / grid.m_per_px / 2)))
    l0, l1, s0, s1 = int(line - half), int(line + half), int(samp - half), int(samp + half)
    rows = [r for r in df.to_dict("records") if overlaps_block(r, l0, l1, s0, s1)]
    for r in rows:
        r["sun_az"] = sun_azimuth_elev(a.lat, a.lon, r["sun_lat"], r["sun_lon"])[0]
    rows.sort(key=lambda r: r["sun_az"])
    if len(rows) > a.max_frames:
        idx = np.linspace(0, len(rows) - 1, a.max_frames).round().astype(int)
        rows = [rows[i] for i in sorted(set(idx))]
    ncol = 4
    nrow = math.ceil(len(rows) / ncol) or 1
    fig, axes = plt.subplots(nrow, ncol, figsize=(4 * ncol, 3.2 * nrow))
    axes = np.atleast_1d(axes).ravel()
    for ax, r in zip(axes, rows):
        fr = frame_block(a.area, r["product"], l0, l1, s0, s1)
        if fr is None:
            ax.set_visible(False); continue
        dn = fr["dn"]
        lo, hi = np.nanpercentile(dn, [1, 99])
        ax.imshow(dn, cmap="gray", vmin=lo, vmax=hi, interpolation="nearest")
        az = math.radians(r["sun_az"])
        ax.annotate("", xy=(dn.shape[1] * 0.78 + 12 * math.sin(az), dn.shape[0] * 0.12 - 12 * math.cos(az)),
                    xytext=(dn.shape[1] * 0.78, dn.shape[0] * 0.12),
                    arrowprops=dict(arrowstyle="->", color="red", lw=1.5))
        ax.set_title(f"{r['product'][-12:-4]} {r['filter']} az {r['sun_az']:.0f} "
                     f"inc {r['inc']:.0f} {r['m_px']:.0f} m/px", fontsize=8)
        ax.set_axis_off()
    for ax in axes[len(rows):]:
        ax.set_visible(False)
    fig.suptitle(f"{a.area} lat {a.lat} lon {a.lon} size {a.size_km} km; red arrow = toward the Sun")
    fig.tight_layout()
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(a.out, dpi=100)
    print(f"{len(rows)} frames -> {a.out}")


def cmd_sensitivity(a) -> None:
    """Inject known changes/glints into real Haulani frame pairs/a clear stack and measure recovery."""
    rng = np.random.default_rng(26)
    df = index_of(a.area); grid = grid_of(a.area)
    pairs = eligible_pairs(df, 1)
    # pick a central block with many overlaps
    l0 = grid.shape[0] // 2 - BLOCK // 2; s0 = grid.shape[1] // 2 - BLOCK // 2
    usable = []
    for ra, rb in pairs:
        if overlaps_block(ra, l0, l0 + BLOCK, s0, s0 + BLOCK) and overlaps_block(rb, l0, l0 + BLOCK, s0, s0 + BLOCK):
            usable.append((ra, rb))
        if len(usable) >= 3:
            break
    rows_out = []
    for ra, rb in usable:
        fa = frame_block(a.area, ra["product"], l0, l0 + BLOCK, s0, s0 + BLOCK)
        fb0 = frame_block(a.area, rb["product"], l0, l0 + BLOCK, s0, s0 + BLOCK)
        if fa is None or fb0 is None:
            continue
        for size in (2, 3, 4, 6, 8, 12):
            for contrast in (0.15, 0.30, 0.50):
                for trial in range(3):
                    li = int(rng.integers(40, BLOCK - 40)); si = int(rng.integers(40, BLOCK - 40))
                    fb = dict(fb0); fb["dn"] = inject_blob(fb0["dn"], (li, si), size, contrast)
                    z, _ = change_map(fa, fb)
                    det = any(abs(c["line"] - li) <= 2 and abs(c["samp"] - si) <= 2
                              for c in blobs(np.abs(z) >= CHANGE_Z, z, 0, 0))
                    rows_out.append({"kind": "change", "size_px": size, "contrast": contrast, "recovered": det})
    # glints: clear stack on the same block
    clear = [r for r in df[df["filter"].astype(float) == 1].to_dict("records") if overlaps_block(r, l0, l0 + BLOCK, s0, s0 + BLOCK)]
    frames, used = [], []
    for r in clear[:24]:
        fr = frame_block(a.area, r["product"], l0, l0 + BLOCK, s0, s0 + BLOCK)
        if fr is not None:
            frames.append(fr); used.append(r)
    if len(frames) >= 8:
        for factor in (3.0, 10.0):
            targ = len(frames) // 2
            for trial in range(3):
                li = int(rng.integers(40, BLOCK - 40)); si = int(rng.integers(40, BLOCK - 40))
                mod = [dict(f) for f in frames]
                mod[targ] = dict(frames[targ]); mod[targ]["dn"] = inject_glint(frames[targ]["dn"], (li, si), factor)
                hits = glint_stack(mod)[targ]
                det = any(abs(c["line"] - li) <= 3 and abs(c["samp"] - si) <= 3 for c in hits)
                rows_out.append({"kind": f"glint_x{factor:g}", "size_px": 1, "contrast": factor, "recovered": det})
    res = pd.DataFrame(rows_out)
    out = DATA.parent / "results" / "practice" / f"stack_sensitivity_{a.area}.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    res.to_csv(out, index=False)
    if len(res):
        print(res.groupby(["kind", "size_px", "contrast"])["recovered"].mean().round(2).to_string())
    print("->", out)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("cmd", choices=["register-summary", "pairs", "change", "glint", "colour", "cutout", "sensitivity"])
    ap.add_argument("--area", required=True, choices=["haulani", "ahuna", "occator", "ikapati"])
    ap.add_argument("--open-main", action="store_true", help="required for ahuna/occator")
    ap.add_argument("--max-pairs-per-frame", type=int, default=3)
    ap.add_argument("--lat", type=float); ap.add_argument("--lon", type=float)
    ap.add_argument("--size-km", type=float, default=4.0)
    ap.add_argument("--out", default="/tmp/cutout.png")
    ap.add_argument("--max-frames", type=int, default=24)
    a = ap.parse_args()
    if a.area == "ahuna" and a.cmd == "pairs":
        cmd_pairs(a); return
    guard(a.area, a.open_main)
    if a.cmd == "register-summary":
        cmd_register_summary(a)
    elif a.cmd == "pairs":
        cmd_pairs(a)
    elif a.cmd == "change":
        cmd_change(a)
    elif a.cmd == "glint":
        cmd_glint(a)
    elif a.cmd == "colour":
        cmd_colour(a)
    elif a.cmd == "cutout":
        if a.lat is None or a.lon is None:
            ap.error("cutout needs --lat and --lon")
        cmd_cutout(a)
    elif a.cmd == "sensitivity":
        cmd_sensitivity(a)


if __name__ == "__main__":
    main()

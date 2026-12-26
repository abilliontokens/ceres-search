"""Frame-stack tools for a regional grid: change, glints, colour, shadow heights, candidate cutouts.

Usage (on the server, after isis_map.py has projected the area's frames):
    .venv/bin/python src/stack.py register-summary --area haulani
    .venv/bin/python src/stack.py pairs --area haulani        # --area ahuna is a metadata count
    .venv/bin/python src/stack.py cache --area haulani        # once; reduced copies of every frame
    .venv/bin/python src/stack.py change --area haulani
    .venv/bin/python src/stack.py glint --area haulani        # includes the raw-frame check
    .venv/bin/python src/stack.py colour --area haulani       # sets the thresholds used elsewhere
    .venv/bin/python src/stack.py cutout --area haulani --lat 7.1 --lon 9.9 --size-km 2 --out /tmp/c.png
    .venv/bin/python src/stack.py sensitivity --area haulani  # single stages, then the complete rules
    add --open-main for ahuna / occator (blind until the freeze)

Each volume is reduced by block means to about one camera pixel (HAMO and XMO2 4, XMO6 2, LAMO and
XMO1 1, grid pixel 32 m); sizes "px" below are these reduced pixels. Cache: data/stackcache/<area>/.
Change and glints use the clear filter; colour uses F2-F8 divided by F3.
Results: results/practice/stack_*_<area>.csv (main areas: results/main/). A change place or glint spot
is as good as it gets when pass_all is true and its score is above stack_bars.json, the strongest
Haulani score that passes everything.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import shutil
import tempfile
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import ndimage
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree
from skimage.registration import phase_cross_correlation

from diskguard import ensure_room, wait_for_memory
from frames import AREAS, index as geom_index, select_all, sun_angle
from isis import IsisError, isis, shape_model
from isis_map import MIN_CORR, REGION, block_mean, highpass, load
from lights import background, psf, source_at
from pds import DATA, read_frame, read_map

FACTOR = {"DWNCHFC2_1B": 4, "DWNC2FC2_1B": 4, "DWNC6FC2_1B": 2, "DWNC6FC1_1B": 2,
          "DWNCLFC2_1B": 1, "DWNC1FC2_1B": 1, "DWNC7FC2_1B": 1, "DWNC7FC1_1B": 1}
PLANES = ("dn", "incidence", "emission", "phase", "local_incidence", "local_emission")
CACHE = DATA / "stackcache"
MIN_DAYS = 30.0
GEOM_TOL = 10.0          # degrees, incidence / emission / phase at the frame centres
SUN_TOL = 3.0            # degrees between the Sun directions in Ceres' frame: moves the shadow edge of a
                         # 118 m high object by half a 32 m px at 50 degrees incidence
COVER_PX = 32            # grid px; cell of the coverage count
RESID_MAX = 0.5          # grid px, for change pairs
NOISE_TILE = 32          # reduced px; side of the squares the local change noise is measured in
LOCAL_INC_MAX = 80.0     # degrees; masked out
CHANGE_Z = 6.0
CONFIRM_Z = 3.0          # mean z over the blob's own size that counts as "differs" in a further frame
MERGE_PX = 3             # change blobs this close, in any pair, are one place
SIDE_FRAMES = 4          # further frames compared per time range (before, between, after the pair)
GLINT_Z = 8.0
GLINT_MAX_PX = 16        # a point source (FWHM <= 3 px) cannot cover more
MAX_RAW = 100            # strongest compact blobs per frame that get the raw-frame check
RAW_NSIGMA = 5.0         # peak over the 9 x 9 median in the raw frame, as for the night lights
MIN_BLOB_PX = 4
MIN_DATES = 2            # dates needed on each side of a step
MAX_RHO = 0.6            # Spearman of the brightness series with an angle; above it the cause may be relief
BREAK_PERCENTILE = 95    # of the DTM's |Laplacian| (sigma 2 px); within 2 grid px of these is a slope break
GLINT_MERGE_PX = 2
MIN_DETECTOR_PX = 3      # a real glint falls on different detector pixels
OTHER_SIGMA = 2.0        # median excess of the spot in its other frames; above it the spot is always bright
BETA_GRID = np.linspace(0.0, 0.04, 17)   # per degree of phase
BLOCK = 256              # reduced px
COLOUR_FILTERS = (2, 4, 5, 6, 7, 8)
REF_FILTER = 3
VOLUME_SET = {"DWNC1FC2_1B": "XMO1", "DWNC6FC2_1B": "XMO6", "DWNC6FC1_1B": "XMO6", "DWNCHFC2_1B": "HAMO",
              "DWNCLFC2_1B": "LAMO", "DWNC2FC2_1B": "XMO2"}
WORKERS = 4


# --- small helpers --------------------------------------------------------------------------------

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
    """Azimuth (degrees clockwise from north, towards the Sun) and elevation at a point."""
    a, b = math.radians(lat), math.radians(sun_lat)
    d = math.radians(sun_lon - lon)
    az = math.degrees(math.atan2(math.sin(d) * math.cos(b),
                                 math.cos(a) * math.sin(b) - math.sin(a) * math.cos(b) * math.cos(d))) % 360.0
    c = math.sin(a) * math.sin(b) + math.cos(a) * math.cos(b) * math.cos(d)
    return az, 90.0 - math.degrees(math.acos(max(-1.0, min(1.0, c))))


def nanmed(a: np.ndarray) -> np.ndarray:
    """nanmedian along axis 0, by sorting (much faster than np.nanmedian on large stacks)."""
    s = np.sort(a, axis=0)
    n = np.isfinite(a).sum(0)
    lo = np.take_along_axis(s, np.maximum((n - 1) // 2, 0)[None], 0)[0]
    hi = np.take_along_axis(s, (n // 2)[None].clip(0, len(a) - 1), 0)[0]
    return np.where(n > 0, 0.5 * (lo + hi), np.nan)


def blobs(mask: np.ndarray, z: np.ndarray, min_px: int = MIN_BLOB_PX) -> list[dict]:
    lab, _ = ndimage.label(mask)
    out = []
    for i, sl in enumerate(ndimage.find_objects(lab), 1):
        m = lab[sl] == i
        n = int(m.sum())
        if n < min_px:
            continue
        ys, xs = np.nonzero(m)
        out.append({"line": float(ys.mean()) + sl[0].start, "samp": float(xs.mean()) + sl[1].start,
                    "npix": n, "peak_z": float(z[sl][m][np.argmax(np.abs(z[sl][m]))])})
    return out


def results_dir(area: str) -> Path:
    d = DATA.parent / "results" / ("practice" if area in ("haulani", "ikapati") else "main")
    d.mkdir(parents=True, exist_ok=True)
    return d


# --- frame access ---------------------------------------------------------------------------------

def grid_of(area: str):
    return read_map(DATA / "maps" / f"CE_LAMO_L_{REGION[area]}_EQU_DTM.IMG").grid


def index_of(area: str) -> pd.DataFrame:
    """Projected frames of the area with their sun and spacecraft columns."""
    p = DATA / "proj" / area / "index.csv"
    if not p.exists():
        raise SystemExit(f"no projected frames for {area}: {p} missing (run isis_map.py first)")
    df = pd.read_csv(p, parse_dates=["time"])
    have = {q.stem for q in (DATA / "proj" / area).glob("*.npz")}
    # A strip too thin to correlate has no corr; isis_map.verdict() does not accept it, older index rows say ok.
    df = df[df["product"].isin(have) & (df["status"] == "ok") & (df["corr"] >= MIN_CORR)].drop_duplicates("product", keep="last")
    geo = geom_index().drop_duplicates("product").set_index("product")[["sun_lat", "sun_lon"]]
    df = df.join(geo, on="product").reset_index(drop=True)
    df["factor"] = df["volume"].map(FACTOR)
    df["filter"] = df["filter"].astype(int)
    return df


def reduce_one(task: tuple) -> dict:
    area, product, f = task
    wait_for_memory()
    d = load(area, product)
    l0, s0 = int(d["line0"]), int(d["samp0"])
    pad_l, pad_s = l0 % f, s0 % f
    h, w = d["dn"].shape
    shape = (h + pad_l + (-(h + pad_l)) % f, w + pad_s + (-(w + pad_s)) % f)
    planes = []
    for k in PLANES:
        a = np.full(shape, np.nan, np.float32)
        a[pad_l:pad_l + h, pad_s:pad_s + w] = d.pop(k)
        planes.append((block_mean(a, f) if f > 1 else a).astype(np.float16))
    out = CACHE / area / f"{product}.npy"
    tmp = out.with_suffix(".tmp.npy")
    np.save(tmp, np.stack(planes))
    tmp.replace(out)
    return {"product": product, "cl0": (l0 - pad_l) // f, "cs0": (s0 - pad_s) // f,
            "ch": planes[0].shape[0], "cw": planes[0].shape[1]}


def cached_index(area: str) -> pd.DataFrame:
    p = CACHE / area / "index.csv"
    if not p.exists():
        raise SystemExit(f"no cache for {area}: run stack.py cache first")
    return index_of(area).merge(pd.read_csv(p), on="product")


@lru_cache(maxsize=16)
def _mmap(area: str, product: str) -> np.ndarray:
    return np.load(CACHE / area / f"{product}.npy", mmap_mode="r")


def window(area: str, r: dict, l0: int, l1: int, s0: int, s1: int) -> dict[str, np.ndarray]:
    """One cached frame cut to a reduced-grid window; NaN outside the footprint."""
    out = {k: np.full((l1 - l0, s1 - s0), np.nan, np.float32) for k in PLANES}
    a0, a1 = max(l0, r["cl0"]), min(l1, r["cl0"] + r["ch"])
    b0, b1 = max(s0, r["cs0"]), min(s1, r["cs0"] + r["cw"])
    if a0 < a1 and b0 < b1:
        m = _mmap(area, r["product"])
        for i, k in enumerate(PLANES):
            out[k][a0 - l0:a1 - l0, b0 - s0:b1 - s0] = m[i, a0 - r["cl0"]:a1 - r["cl0"], b0 - r["cs0"]:b1 - r["cs0"]]
    return out


def overlap(a: dict, b: dict) -> tuple[int, int, int, int] | None:
    l0, l1 = max(a["cl0"], b["cl0"]), min(a["cl0"] + a["ch"], b["cl0"] + b["ch"])
    s0, s1 = max(a["cs0"], b["cs0"]), min(a["cs0"] + a["cw"], b["cs0"] + b["cw"])
    return (l0, l1, s0, s1) if l1 - l0 >= 32 and s1 - s0 >= 32 else None


def overlaps_block(r: dict, l0: int, l1: int, s0: int, s1: int) -> bool:
    return r["cl0"] < l1 and r["cl0"] + r["ch"] > l0 and r["cs0"] < s1 and r["cs0"] + r["cw"] > s0


# --- change ---------------------------------------------------------------------------------------

def geometry_close(a: dict, b: dict) -> bool:
    """The plan's limits, plus nearly the same Sun direction. The plan compares the angles at two frame
    centres, so shadows at a shared point may still differ, and their slow drift looks like a change."""
    return (max(abs(b[k] - a[k]) for k in ("inc", "emi", "pha")) <= GEOM_TOL
            and max(a["m_px"], b["m_px"]) / min(a["m_px"], b["m_px"]) <= 1.3
            and sun_angle(a["sun_lat"], a["sun_lon"], b["sun_lat"], b["sun_lon"]) <= SUN_TOL)


def eligible_pairs(df: pd.DataFrame, shares_ground) -> list[tuple[dict, dict]]:
    """Clear-filter pairs >=30 days apart, within the geometry limits, for which shares_ground(a, b).

    Whether two frames agree well enough is measured on the pair itself (align, in change_task),
    not from the index's residual_px: that number re-correlates the same mosaic pair whose shift
    was chosen to make it small, so it says nothing about two frames from different days."""
    f = df[(df["filter"] == 1)].sort_values("time")
    rows = f.to_dict("records")
    return [(a, b) for i, a in enumerate(rows) for b in rows[i + 1:]
            if (b["time"] - a["time"]).days >= MIN_DAYS and geometry_close(a, b) and shares_ground(a, b)]


def same_scale_overlap(a: dict, b: dict) -> bool:
    return a["factor"] == b["factor"] and overlap(a, b) is not None


def _design(u, v, w):
    u, v, w = u / 90.0, v / 90.0, w / 90.0
    return np.stack([np.ones_like(u), u, v, w, u * u, v * v, w * w, u * v, u * w, v * w])


def local_noise(r: np.ndarray) -> np.ndarray:
    """1.4826 x median |r| in squares of NOISE_TILE px, interpolated; never below the whole map's value.

    Rough ground scatters more than plains, so one value per frame pair would flag every steep slope."""
    whole = 1.4826 * np.nanmedian(np.abs(r))
    t = NOISE_TILE
    h, w = -(-r.shape[0] // t), -(-r.shape[1] // t)
    pad = np.full((h * t, w * t), np.nan, np.float32)
    pad[:r.shape[0], :r.shape[1]] = np.abs(r)
    cells = pad.reshape(h, t, w, t).swapaxes(1, 2).reshape(h, w, -1)
    few = np.isfinite(cells).sum(-1) < t * t // 8
    cells[few] = whole / 1.4826
    tiles = np.maximum(1.4826 * np.nanmedian(cells, axis=-1), whole)
    yy, xx = np.mgrid[:r.shape[0], :r.shape[1]].astype(np.float32)
    return ndimage.map_coordinates(tiles, [(yy + 0.5) / t - 0.5, (xx + 0.5) / t - 0.5], order=1, mode="nearest")


def change_residual(a: dict, b: dict) -> tuple[np.ndarray, np.ndarray]:
    """(log ratio of b to a, its local noise), after removing a robust 2nd-order polynomial in the local
    incidence, local emission and phase of both frames (as their differences and means)."""
    ok = (np.isfinite(a["dn"]) & np.isfinite(b["dn"]) & (a["dn"] > 0) & (b["dn"] > 0)
          & (a["local_incidence"] <= LOCAL_INC_MAX) & (b["local_incidence"] <= LOCAL_INC_MAX))
    z = np.full(a["dn"].shape, np.nan, np.float32)
    if ok.sum() < 2048:
        return z, z
    y = np.log(b["dn"][ok] / a["dn"][ok]).astype(float)
    ang = [(a[k][ok] + b[k][ok]) * 0.5 for k in ("local_incidence", "local_emission", "phase")]
    dif = [(b[k][ok] - a[k][ok]) / 90.0 for k in ("local_incidence", "local_emission", "phase")]
    X = np.concatenate([_design(*ang), np.stack(dif)]).astype(float)
    step = max(1, y.size // 100_000)
    keep = np.ones(y[::step].shape, bool)
    for _ in range(4):
        coef, *_ = np.linalg.lstsq(X[:, ::step][:, keep].T, y[::step][keep], rcond=None)
        r = y[::step] - coef @ X[:, ::step]
        med = np.median(r[keep])
        s = 1.4826 * np.median(np.abs(r[keep] - med)) or 1e-6
        keep = np.abs(r - med) < 3 * s
    r = y - coef @ X
    z[ok] = r - np.median(r)
    return z, local_noise(z)


def change_map(a: dict, b: dict) -> np.ndarray:
    """The log ratio of b to a in units of its local noise."""
    r, noise = change_residual(a, b)
    return np.where(noise > 0, r / np.where(noise > 0, noise, 1), np.nan)


def pair_shift(a: np.ndarray, b: np.ndarray) -> np.ndarray | None:
    """(line, sample) shift in reduced px that puts b onto a; None when under 2,048 px are shared."""
    both = np.isfinite(a) & np.isfinite(b)
    if both.sum() < 2048:
        return None
    hp = [highpass(np.where(both, x, np.nan), 8.0) for x in (a, b)]
    lim = 1.5 * np.percentile(np.abs(hp[0][both]), 99)
    return phase_cross_correlation(*(np.clip(x, -lim, lim) for x in hp), upsample_factor=20, normalization=None)[0]


def move(b: dict, s: np.ndarray) -> dict:
    """b with its radiance shifted; the angles belong to the grid and stay."""
    return b | {"dn": ndimage.shift(b["dn"], s, order=1, cval=np.nan)}


def align(a: dict, b: dict, factor: int) -> tuple[dict, float, float]:
    """b moved onto a, and the offset between them before and after, in grid px (NaN: too little overlap).

    The index's residual_px compares a frame with the mosaic by the same correlation that set its
    shift, so it does not say how well two frames agree; this does."""
    s = pair_shift(a["dn"], b["dn"])
    if s is None:
        return b, np.nan, np.nan
    moved = move(b, s)
    left = pair_shift(a["dn"], moved["dn"])
    return moved, float(np.hypot(*s)) * factor, np.nan if left is None else float(np.hypot(*left)) * factor


def step_verdict(before_like: list, after_like: list, early, late) -> str:
    """Verdict from the times of further frames that look like the early or like the late frame.

    A real change is one step: everything before it looks like the early frame, everything after it
    like the late one. An early frame that is itself odd makes older frames look like the late one."""
    if not before_like and not after_like:
        return "no further frame"
    if any(t < early for t in after_like) or any(t > late for t in before_like):
        return "refuted"
    if before_like and after_like:
        return "confirmed" if max(before_like) < min(after_like) else "refuted"
    return "one side only"


@lru_cache(1)
def slope_breaks(area: str) -> np.ndarray:
    """Grid pixels within 2 px of a slope break: |Laplacian| of the DTM (Gaussian sigma 2 px) above its
    95th percentile, or without heights."""
    p = read_map(DATA / "maps" / f"CE_LAMO_L_{REGION[area]}_EQU_DTM.IMG")
    h = p.window(0, p.grid.shape[0], 0, p.grid.shape[1])
    bad = ~np.isfinite(h)
    lap = np.abs(ndimage.gaussian_laplace(np.where(bad, np.nanmedian(h), h), 2.0))
    lap[ndimage.binary_dilation(bad, iterations=8)] = np.nan
    return ndimage.binary_dilation(~(lap <= np.nanpercentile(lap, BREAK_PERCENTILE)), np.ones((3, 3)), iterations=2)


def step_test(s: pd.DataFrame, early, late, sign: float) -> tuple[bool, bool, float]:
    """(testable, before and after do not overlap, size of the step in sigma) for a brightness series.

    The step may fall between any two neighbouring dates from the early to the late frame, with at least
    MIN_DATES dates on each side."""
    days = s["time"].dt.normalize()
    dates = sorted(days.unique())
    testable, best = False, (False, np.nan)
    for d0, d1 in zip(dates, dates[1:]):
        if d0 < early.normalize() or d1 > late.normalize():
            continue
        lo, hi = days <= d0, days >= d1
        if days[lo].nunique() < MIN_DATES or days[hi].nunique() < MIN_DATES:
            continue
        testable = True
        a, b = sign * s.loc[lo, "value"], sign * s.loc[hi, "value"]
        got = (bool(b.min() > a.max()), float((b.median() - a.median()) / s["sigma"].median()))
        if not np.isfinite(best[1]) or got > best:
            best = got
    return testable, best[0], best[1] if np.isfinite(best[1]) else 0.0


def relief_rho(s: pd.DataFrame) -> float:
    """Largest |Spearman| between the brightness series and local incidence, local emission or Sun azimuth."""
    az = np.radians(s["sun_azimuth"])
    mid = math.degrees(math.atan2(np.sin(az).mean(), np.cos(az).mean()))
    angles = (s["local_incidence"], s["local_emission"], (s["sun_azimuth"] - mid + 180.0) % 360.0 - 180.0)
    rho = [abs(s["value"].corr(a, method="spearman")) for a in angles]
    return float(np.nanmax(rho)) if np.isfinite(rho).any() else np.nan


def confirm_task(task: tuple) -> dict:
    """Compare one changed place with the further frames that cover it. If they confirm a step, test the
    whole series of all usable frames there (key `series`). A sixth item (size, contrast, since) plants a
    change there in every frame from `since` on (used by the sensitivity test)."""
    area, c, early, late, rows, *plant = task
    cl, cs, sign = int(round(c["line"])), int(round(c["samp"])), np.sign(c["peak_z"])
    win = (cl - 64, cl + 64, cs - 64, cs + 64)
    k = max(2, int(round(math.sqrt(c["npix"]))))

    def cut(r):
        w = window(area, r, *win)
        if plant and r["time"] >= plant[0][2]:
            return w | {"dn": inject_blob(w["dn"], (64, 64), *plant[0][:2])}
        return w

    def differs(ref, r, flip):
        """Mean signed z over k x k px, the best within 1 px of the place; NaN when not measurable."""
        other, _, left = align(ref, cut(r), r["factor"])
        if not left <= RESID_MAX:
            return np.nan
        z = change_map(ref, other)[64 - k - 2:64 + k + 3, 64 - k - 2:64 + k + 3]
        return float(ndimage.uniform_filter(flip * sign * z, k)[k + 1:k + 4, k + 1:k + 4].max())

    # A further frame needs the geometry limits against one of the two pair frames, not both: both
    # leaves 0-3 frames per place. A comparison that cannot be measured (NaN) is untestable: it is
    # counted as unclear, never as a refutation or a confirmation.
    use = [r for r in rows if r["product"] not in (early["product"], late["product"])
           and r["factor"] == early["factor"] and (geometry_close(early, r) or geometry_close(late, r))
           and overlaps_block(r, cl - 2, cl + 3, cs - 2, cs + 3)]
    use.sort(key=lambda r: sum(abs(r[k] - early[k]) + abs(r[k] - late[k]) for k in ("inc", "emi", "pha")))
    first, last = cut(early), cut(late)
    looks: dict[str, list] = {"before": [], "after": []}
    unclear = 0
    for side in (lambda t: t < early["time"], lambda t: early["time"] < t < late["time"], lambda t: t > late["time"]):
        for r in [r for r in use if side(r["time"])][:SIDE_FRAMES]:
            from_early, to_late = differs(first, r, 1.0), differs(last, r, -1.0)
            if not (np.isfinite(from_early) and np.isfinite(to_late)):
                unclear += 1
            elif from_early >= CONFIRM_Z > to_late:
                looks["after"].append(r["time"])
            elif to_late >= CONFIRM_Z > from_early:
                looks["before"].append(r["time"])
            else:
                unclear += 1
    verdict = step_verdict(looks["before"], looks["after"], early["time"], late["time"])
    if verdict == "no further frame" and unclear:
        verdict = "unclear in further frames"
    c = c | {"status": verdict, "n_before": len(looks["before"]), "n_after": len(looks["after"]), "n_unclear": unclear,
             "pass_third": verdict == "confirmed"}
    if verdict != "confirmed":
        return c | {"pass_all": False}
    f = early["factor"]
    lat, lon = (float(v) for v in grid_of(area).to_latlon(c["line"] * f + (f - 1) / 2, c["samp"] * f + (f - 1) / 2))
    series = []
    for r in rows:
        if r["factor"] != f or not overlaps_block(r, cl - 2, cl + 3, cs - 2, cs + 3):
            continue
        w = cut(r)
        value, sigma = 0.0, np.nan  # the early frame is the reference
        if r["product"] != early["product"]:
            w, _, left = align(first, w, f)
            if not left <= RESID_MAX:
                continue
            resid, noise = change_residual(first, w)
            value, sigma = (float(ndimage.uniform_filter(x[64 - k:65 + k, 64 - k:65 + k], k)[k, k]) for x in (resid, noise))
            if not np.isfinite(value):
                continue
        series.append({"time": r["time"], "product": r["product"], "value": value, "sigma": sigma,
                       "local_incidence": float(w["local_incidence"][64, 64]),
                       "local_emission": float(w["local_emission"][64, 64]),
                       "sun_azimuth": sun_azimuth_elev(lat, lon, r["sun_lat"], r["sun_lon"])[0]})
    s = pd.DataFrame(series)
    testable, step, score = step_test(s, early["time"], late["time"], sign)
    rho = relief_rho(s)
    breaks = slope_breaks(area)
    at = [min(max(int(round(c[key] * f + (f - 1) / 2)), 0), n - 1) for key, n in zip(("line", "samp"), breaks.shape)]
    on_break = bool(breaks[at[0], at[1]])
    relief_ok = rho <= MAX_RHO and not on_break
    return c | {"n_series": len(s), "step_testable": testable, "pass_step": step, "relief_rho": rho, "slope_break": on_break,
                "pass_relief": relief_ok, "score": score, "pass_all": step and relief_ok, "series": series}


def row_px_km2(area: str, factor: int, lines) -> np.ndarray:
    """Ground area of one reduced pixel in each of the given reduced lines."""
    g = grid_of(area)
    lat, _ = g.to_latlon(np.asarray(lines) * factor + (factor - 1) / 2, 0.0)
    return np.cos(np.radians(lat)) * (factor * g.m_per_px / 1000.0) ** 2


def change_task(task: tuple) -> tuple[list[dict], list[dict], set]:
    """(blobs, one row per pair, coverage cells with a measured change value) for a batch of pairs."""
    area, pairs = task
    wait_for_memory()
    out, info, cells = [], [], set()
    for early, late in pairs:
        w = overlap(early, late)
        first = window(area, early, *w)
        second, before, left = align(first, window(area, late, *w), early["factor"])
        z = change_map(first, second) if left <= RESID_MAX else np.full((1, 1), np.nan)
        found = blobs(np.abs(z) >= CHANGE_Z, z)
        valid = np.isfinite(z).sum(1)
        info.append({"early": early["product"], "late": late["product"], "factor": early["factor"],
                     "offset_before_px": before, "offset_after_px": left, "valid_px": int(valid.sum()),
                     "km2": float(valid @ row_px_km2(area, early["factor"], w[0] + np.arange(len(valid)))), "blobs": len(found)})
        out += [c | {"line": c["line"] + w[0], "samp": c["samp"] + w[2], "factor": early["factor"],
                     "early": early["product"], "late": late["product"]} for c in found]
        n = COVER_PX // early["factor"]
        ys, xs = np.nonzero(np.isfinite(z[-w[0] % n::n, -w[2] % n::n]))
        cells |= set(zip(((ys * n + w[0] + -w[0] % n) // n).tolist(), ((xs * n + w[2] + -w[2] % n) // n).tolist()))
    return out, info, cells


def merge_places(hits: pd.DataFrame) -> pd.DataFrame:
    """One row per place and sign (blobs linked within MERGE_PX): the strongest blob, with the pair count."""
    if hits.empty:
        return hits.assign(n_pairs=[])
    out = []
    for _, g in hits.groupby(["factor", hits["peak_z"] > 0]):
        near = cKDTree(g[["line", "samp"]].to_numpy()).query_pairs(MERGE_PX, output_type="ndarray")
        links = coo_matrix((np.ones(len(near)), near.T), shape=(len(g), len(g)))
        g = g.assign(place=connected_components(links, directed=False)[1])
        best = g.loc[g["peak_z"].abs().groupby(g["place"]).idxmax()].set_index("place")
        out.append(best.assign(n_pairs=g.groupby("place").size()))
    return pd.concat(out, ignore_index=True)


def run_change(area: str) -> tuple[pd.DataFrame, dict]:
    df = cached_index(area)
    rows = df[df["filter"] == 1].to_dict("records")
    pairs = eligible_pairs(df, same_scale_overlap)
    print(f"{area}: {len(pairs)} pairs", flush=True)
    with ProcessPoolExecutor(WORKERS) as ex:
        parts = list(ex.map(change_task, [(area, pairs[i:i + 8]) for i in range(0, len(pairs), 8)]))
    hits = pd.DataFrame([h for p in parts for h in p[0]],
                        columns=["line", "samp", "npix", "peak_z", "factor", "early", "late"])
    info = pd.DataFrame([i for p in parts for i in p[1]], columns=["early", "late", "factor", "offset_before_px",
                                                                   "offset_after_px", "valid_px", "km2", "blobs"])
    info.to_csv(CACHE / area / "change_pairs.csv", index=False)
    places = merge_places(hits)
    print(len(hits), "blobs at", len(places), "places; checking each in further frames", flush=True)
    by = {r["product"]: r for r in rows}
    breaks = slope_breaks(area)  # computed here once; the workers inherit it
    with ProcessPoolExecutor(WORKERS) as ex:
        done = list(ex.map(confirm_task, [(area, c, by[c["early"]], by[c["late"]], rows)
                                          for c in places.to_dict("records")], chunksize=8))
    series = [{"spot": i} | s for i, d in enumerate(done) for s in d.pop("series", [])]
    pd.DataFrame(series).to_csv(CACHE / area / "change_series.csv", index_label="row")
    places = pd.DataFrame(done, columns=[*places.columns, "status", "n_before", "n_after", "n_unclear", "pass_third",
                                         "n_series", "step_testable", "pass_step", "relief_rho", "slope_break",
                                         "pass_relief", "score", "pass_all"]).rename_axis("spot").reset_index()
    third = places[places["pass_third"]]
    step_ok = third[third["pass_step"].astype(bool)]
    cells = set().union(*(p[2] for p in parts))
    grid = grid_of(area)
    cell_lat, _ = grid.to_latlon(np.array([y for y, _ in cells]) * COVER_PX, np.zeros(len(cells)))
    used = info[info["valid_px"] > 0]
    measured = info.dropna(subset=["offset_after_px"])
    flow = {"clear_frames": int((df["filter"] == 1).sum()), "clear_frames_residual_ok": len(rows),
            "pairs_sharing_ground": len(pairs), "pairs_with_too_little_overlap": len(info) - len(measured),
            "pairs_over_0.5_px_after_alignment": int((measured["offset_after_px"] > RESID_MAX).sum()),
            "pairs_searched": len(used),
            "offset_before_px_by_factor": {int(f): {"pairs": len(g), "median": round(float(g.median()), 3),
                                                    "p90": round(float(g.quantile(0.9)), 3), "max": round(float(g.max()), 3),
                                                    "share_within_1px": round(float((g <= 1).mean()), 3),
                                                    "share_within_0.5px": round(float((g <= 0.5).mean()), 3)}
                                           for f, g in measured.groupby("factor")["offset_before_px"]},
            "share_of_grid_searched": round(len(cells) / np.prod([s / COVER_PX for s in grid.shape]), 3),
            "searched_km2": round(float(np.cos(np.radians(cell_lat)).sum()) * (COVER_PX * grid.m_per_px / 1000.0) ** 2, 1),
            "exposure_km2": round(float(info["km2"].sum()), 1),
            "share_of_grid_on_slope_breaks": round(float(breaks.mean()), 3),
            "blobs_per_pair_median": float(used["blobs"].median()) if len(used) else None,
            "blobs": len(hits), "places": len(places), "status": places["status"].value_counts().to_dict(),
            "1_confirmed_in_further_frames": len(third),
            "1_of_these_step_not_testable": int((~third["step_testable"].astype(bool)).sum()),
            "2_and_step_over_all_frames": len(step_ok),
            "3_and_not_relief": int(step_ok["pass_relief"].astype(bool).sum())}
    return places, flow


def add_latlon(df: pd.DataFrame, area: str) -> pd.DataFrame:
    """Latitude and longitude of the reduced-pixel positions."""
    if len(df):
        f = df["factor"].to_numpy()
        lat, lon = grid_of(area).to_latlon(df["line"].to_numpy() * f + (f - 1) / 2, df["samp"].to_numpy() * f + (f - 1) / 2)
        df["lat"], df["lon"] = np.round(lat, 4), np.round(lon, 4)
    return df


# --- glints ---------------------------------------------------------------------------------------

def glint_stack(frames: list[dict]) -> list[list[dict]]:
    """Per pixel: amplitude x Lommel-Seeliger x exp(-beta*phase), one beta per block and one brightness
    factor per frame and block, medians and MAD over frames. Returns for each frame its excess blobs
    with z >= 8 against both the pixel's scatter over time and the frame's own scatter in the block."""
    if len(frames) < 5:
        return [[] for _ in frames]
    y = np.stack([f["dn"] for f in frames]).astype(np.float32)
    mu = np.cos(np.radians(np.stack([f["local_emission"] for f in frames])))
    mu0 = np.cos(np.radians(np.stack([f["local_incidence"] for f in frames])))
    pha = np.stack([f["phase"] for f in frames])
    good = (y > 0) & (mu0 > math.cos(math.radians(LOCAL_INC_MAX))) & (mu > 0.1)
    ls = np.where(good, mu0 / np.maximum(mu + mu0, 1e-3), np.nan)
    y = np.where(good, y, np.nan)
    enough = good.sum(0) >= 5

    def fit(beta, sub):
        x = ls[sub] * np.exp(-beta * pha[sub])
        amp = nanmed(y[sub] / x)
        resid = y[sub] - amp * x
        return resid, 1.4826 * nanmed(np.abs(resid - nanmed(resid)))

    sample = (slice(None), slice(None, None, 4), slice(None, None, 4))
    scores = [np.nanmedian(fit(b, sample)[1][enough[sample[1:]]]) if enough[sample[1:]].any() else np.inf
              for b in BETA_GRID]
    beta = BETA_GRID[int(np.nanargmin(scores))]
    model = y - fit(beta, (slice(None),))[0]
    with np.errstate(invalid="ignore", divide="ignore"):
        gain = [np.nanmedian(a[np.isfinite(a)]) if np.isfinite(a).any() else 1.0 for a in y / model]
    y = y / np.array(gain, np.float32)[:, None, None]
    resid, sig = fit(beta, (slice(None),))
    # A MAD from a dozen values is often far too small: no pixel gets less than the block's typical
    # relative noise.
    level = nanmed(y)
    with np.errstate(invalid="ignore", divide="ignore"):
        rel = (sig / level)[enough]
    if rel.size:
        sig = np.maximum(sig, np.nanmedian(rel) * level)
    sig = np.where(enough & (sig > 0), sig, np.nan)
    out = []
    for i in range(len(frames)):
        z = resid[i] / sig
        v = z[np.isfinite(z)]
        if v.size:
            z = z / max(1.0, 1.4826 * float(np.median(np.abs(v - np.median(v)))))
        found = blobs(z >= GLINT_Z, z, min_px=1)
        out.append(found)
    return out


def raw_check(img: np.ndarray, line: int, samp: int) -> dict | None:
    """The point-source rule of lights.py (FWHM 0.8-3 px, centre <= 70% of 3x3) on a raw-frame crop,
    at the brightest pixel within 2 px of (line, samp), which must stand RAW_NSIGMA above the 9 x 9
    median. None when it fails (cosmic ray, extended, or nothing there)."""
    a0, b0 = max(line - 2, 3), max(samp - 2, 3)
    sub = img[a0:line + 3, b0:samp + 3]
    if sub.size == 0:
        return None
    bg = background(img)
    over = img - bg
    dl, ds = np.unravel_index(np.argmax(sub), sub.shape)
    y, x = int(a0 + dl), int(b0 + ds)
    if over[y, x] <= max(0.0, RAW_NSIGMA * 1.4826 * float(np.median(np.abs(over - np.median(over))))):
        return None
    hit = source_at(img, bg, y, x)
    return None if hit is None else {"centre_frac": hit[0], "fwhm": hit[1], "det_line": y, "det_samp": x}


def raw_positions(area: str, product: str, lat, lon, work: Path) -> tuple[Path, list]:
    """(cube, [(sample, line) or None]) of ground points in the raw frame, through ISIS campt."""
    cub = work / "a.cub"
    isis("dawnfc2isis", from_=DATA / "fc" / f"{product}.IMG", to=cub, cwd=work)
    pts, flat = work / "pts.lis", work / "campt.csv"
    pts.write_text("".join(f"{a:.6f}, {o:.6f}\n" for a, o in zip(lat, lon)))
    for dem in (f"CE_LAMO_L_{REGION[area]}_EQU_DTM", "CE_HAMO_G_00N_180E_EQU_DTM"):
        flat.unlink(missing_ok=True)
        try:
            isis("spiceinit", from_=cub, web="true", shape="user", model=shape_model(dem), cwd=work, tries=5)
            isis("campt", from_=cub, to=flat, format="flat", append="false", usecoordlist="true",
                 coordlist=pts, coordtype="ground", allowoutside="false", allowerror="true", cwd=work)
        except IsisError:
            continue
        # Points off the frame get longer lines than the header, which pandas refuses.
        with open(flat, newline="") as f:
            got = list(csv.DictReader(f))
        pos = []
        for g in got:
            try:
                pos.append((float(g["Sample"]), float(g["Line"])))
            except ValueError:  # NULL for a point the camera did not see
                pos.append(None)
        if len(pos) == len(lat) and any(pos):
            return cub, pos
    return cub, [None] * len(lat)


def raw_verify_task(task: tuple) -> list[dict]:
    """Run the raw-frame rule for every candidate of one frame."""
    area, product, cands, shift = task
    wait_for_memory()
    grid = grid_of(area)
    work = Path(tempfile.mkdtemp(prefix="cs_st_", dir=DATA / "tmp"))
    try:
        f = np.array([c["factor"] for c in cands])
        # Projected pixels were moved by the registration shift; undo it to get the camera's ground point.
        lat, lon = grid.to_latlon(np.array([c["line"] for c in cands]) * f + (f - 1) / 2 - shift[0],
                                  np.array([c["samp"] for c in cands]) * f + (f - 1) / 2 - shift[1])
        cub, pos = raw_positions(area, product, lat, lon, work)
        raw = work / "full.raw"
        isis("isis2raw", from_=cub, to=raw, bittype="32bit", endian="lsb", storageorder="bsq", stretch="none", cwd=work)
        img = np.fromfile(raw, "<f4").reshape(1024, 1024)
        img = np.where(np.abs(img) < 1e30, img, np.nan)
        out = []
        for c, p in zip(cands, pos):
            if p is None:
                out.append(c | {"raw": "not located"})
                continue
            line, samp = int(round(p[1] - 1)), int(round(p[0] - 1))
            a0, b0 = max(line - 12, 0), max(samp - 12, 0)
            crop = np.nan_to_num(img[a0:line + 13, b0:samp + 13], nan=float(np.nanmedian(img)))
            hit = raw_check(crop, line - a0, samp - b0)
            if hit is None:
                out.append(c | {"raw": "cosmic ray or extended"})
            else:
                out.append(c | hit | {"raw": "point source", "det_line": hit["det_line"] + a0, "det_samp": hit["det_samp"] + b0})
        return out
    except Exception as e:  # recorded per candidate; counted in the summary
        return [c | {"raw": f"error: {type(e).__name__}: {e}"[:200]} for c in cands]
    finally:
        shutil.rmtree(work, ignore_errors=True)


def glint_task(task: tuple) -> tuple[list[dict], tuple[int, int, float, float]]:
    """(excess blobs, (pixels seen at all, pixels seen in >= 5 frames, km2 of the latter once, and once
    per frame that sees them)) for one block."""
    area, factor, rows, (l0, l1, s0, s1) = task
    wait_for_memory()
    frames = [window(area, r, l0, l1, s0, s1) for r in rows]
    seen = sum(np.isfinite(f["dn"]) & (f["dn"] > 0) & (f["local_incidence"] < LOCAL_INC_MAX) for f in frames)
    hits = [c | {"line": c["line"] + l0, "samp": c["samp"] + s0, "factor": factor, "product": r["product"],
                 "n_frames": len(rows)}
            for r, found in zip(rows, glint_stack(frames)) for c in found]
    px = row_px_km2(area, factor, np.arange(l0, l1))
    deep = np.where(seen >= 5, seen, 0)
    return hits, (int((seen > 0).sum()), int((deep > 0).sum()), float((deep > 0).sum(1) @ px), float(deep.sum(1) @ px))


def other_excess(w: dict, npix: int) -> float:
    """How far the centre of a 32 px window stands above its 9 x 9 median, in the window's own noise."""
    dn = w["dn"]
    if np.isfinite(dn).mean() < 0.9 or not np.isfinite(dn[12:21, 12:21]).all():
        return np.nan
    dn = np.where(np.isfinite(dn), dn, np.nanmedian(dn))
    over = dn - background(dn)
    k = max(1, int(round(math.sqrt(npix))))
    noise = 1.4826 * float(np.median(np.abs(over - np.median(over))))
    return float(ndimage.uniform_filter(over, k)[16, 16]) / noise if noise > 0 else np.nan


def glint_spot(area: str, g: pd.DataFrame, rows: list[dict]) -> tuple[dict, list[dict]]:
    """The complete rule for the detections g of one ground spot, and the spot's series in all frames.

    The other frames are compared with the spot's own surroundings: against the per-pixel brightness
    model their median is zero by construction, because the model's amplitude is that median."""
    top = g.loc[g["peak_z"].idxmax()]
    points = g[g["raw"] == "point source"].sort_values("peak_z", ascending=False).drop_duplicates("product")
    cl, cs = int(round(top["line"])), int(round(top["samp"]))
    hit = g.drop_duplicates("product").set_index("product")
    series, other = [], []
    for r in rows:
        if r["factor"] != top["factor"] or not overlaps_block(r, cl - 2, cl + 3, cs - 2, cs + 3):
            continue
        w = window(area, r, cl - 16, cl + 16, cs - 16, cs + 16)
        z = other_excess(w, top["npix"])
        if not np.isfinite(z):
            continue
        seen = r["product"] in hit.index
        if not seen:
            other.append(z)
        d = hit.loc[r["product"]] if seen else {}
        series.append({"time": r["time"], "product": r["product"], "flagged": seen, "excess_sigma": z,
                       "stack_z": d.get("peak_z"), "det_line": d.get("det_line"), "det_samp": d.get("det_samp")}
                      | {k: float(w[k][16, 16]) for k in ("local_incidence", "local_emission", "phase")})
    at = [(p.product[:3], p.det_line, p.det_samp) for p in points.itertuples()]
    apart = any(a[0] != b[0] or math.hypot(a[1] - b[1], a[2] - b[2]) >= MIN_DETECTOR_PX for a in at for b in at)
    median = float(np.median(other)) if other else np.nan
    out = {"line": top["line"], "samp": top["samp"], "npix": int(top["npix"]), "factor": int(top["factor"]),
           "products": ";".join(points["product"]), "n_flagged": g["product"].nunique(), "n_point_like": len(points),
           "pass_repeat": len(points) >= 2, "background_testable": bool(other), "n_other": len(other),
           "other_median_z": median, "pass_background": abs(median) <= OTHER_SIGMA,
           "det_positions": ";".join(f"{b:.0f},{c:.0f}" for _, b, c in at), "pass_detector": apart,
           "score": float(points["peak_z"].iloc[1]) if len(points) >= 2 else np.nan}
    return out | {"pass_all": out["pass_repeat"] and out["pass_background"] and apart}, series


def glint_spots(area: str, hits: pd.DataFrame, rows: list[dict]) -> pd.DataFrame:
    """One row per ground spot with at least one point-like raw detection."""
    out, series = [], []
    for _, g in hits.groupby("factor"):
        g = g.reset_index(drop=True)
        near = cKDTree(g[["line", "samp"]].to_numpy()).query_pairs(GLINT_MERGE_PX, output_type="ndarray")
        links = coo_matrix((np.ones(len(near)), near.T), shape=(len(g), len(g)))
        for _, s in g.groupby(connected_components(links, directed=False)[1]):
            if (s["raw"] == "point source").any():
                row, one = glint_spot(area, s, rows)
                series += [{"spot": len(out)} | t for t in one]
                out.append(row)
    pd.DataFrame(series).to_csv(CACHE / area / "glint_series.csv", index_label="row")
    cols = ["line", "samp", "npix", "factor", "products", "n_flagged", "n_point_like", "pass_repeat", "background_testable",
            "n_other", "other_median_z", "pass_background", "det_positions", "pass_detector", "score", "pass_all"]
    return pd.DataFrame(out, columns=cols).rename_axis("spot").reset_index()


def run_glint(area: str) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """(ground spots, single detections, cut-flow)."""
    df = cached_index(area)
    grid = grid_of(area)
    tasks = []
    for factor, g in df[df["filter"] == 1].groupby("factor"):
        recs = g.to_dict("records")
        for l0 in range(0, grid.shape[0] // factor, BLOCK):
            for s0 in range(0, grid.shape[1] // factor, BLOCK):
                box = (l0, l0 + BLOCK, s0, s0 + BLOCK)
                rows = [r for r in recs if overlaps_block(r, *box)]
                if rows:
                    tasks.append((area, int(factor), rows, box))
    print(f"{area}: {len(tasks)} blocks", flush=True)
    with ProcessPoolExecutor(WORKERS) as ex:
        parts = list(ex.map(glint_task, tasks))
    hits = [h for p in parts for h in p[0]]
    cover = {int(f): [sum(p[1][i] for t, p in zip(tasks, parts) if t[1] == f) for i in (0, 1)]
             for f in {t[1] for t in tasks}}
    print(len(hits), "excesses with z >= 8; checking the compact ones in the raw frames", flush=True)
    done, by_frame = [], {}
    for h in hits:
        if h["npix"] > GLINT_MAX_PX:
            done.append(h | {"raw": "over 16 px"})
        else:
            by_frame.setdefault(h["product"], []).append(h)
    shifts = {r.product: (r.dl, r.ds) for r in df.itertuples()}
    checks, over = [], 0
    for p, c in by_frame.items():
        c.sort(key=lambda c: -c["peak_z"])
        checks.append((area, p, c[:MAX_RAW], shifts[p]))
        done += [h | {"raw": "not checked"} for h in c[MAX_RAW:]]
        over += len(c) > MAX_RAW
    shape_model(f"CE_LAMO_L_{REGION[area]}_EQU_DTM")
    (DATA / "tmp").mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(WORKERS) as ex:
        done += [h for part in ex.map(raw_verify_task, checks) for h in part]
    out = pd.DataFrame(done, columns=["line", "samp", "npix", "peak_z", "factor", "product", "n_frames",
                                      "raw", "centre_frac", "fwhm", "det_line", "det_samp"])
    places = glint_spots(area, out, df[df["filter"] == 1].to_dict("records"))
    km2, exposure = ({f: sum(p[1][i] for t, p in zip(tasks, parts) if t[1] == f) for f in cover} for i in (2, 3))
    repeat = places[places["pass_repeat"].astype(bool)]
    quiet = repeat[repeat["pass_background"].astype(bool)]
    flow = {"clear_frames": int((df["filter"] == 1).sum()), "blocks": len(tasks),
            "px_seen_and_px_in_5_frames_by_factor": cover,
            "searched_km2_by_factor": {f: round(v, 1) for f, v in km2.items()}, "searched_km2": round(max(km2.values()), 1),
            "exposure_km2": round(sum(exposure.values()), 1),
            "excess_blobs": len(out), "frames_with_compact_blobs": len(by_frame), "frames_over_raw_limit": over,
            "raw": out["raw"].str.slice(0, 60).value_counts().to_dict(),
            "spots_with_a_point_source": len(places), "1_point_like_in_2_frames": len(repeat),
            "1_of_these_background_not_testable": int((~repeat["background_testable"].astype(bool)).sum()),
            "2_and_quiet_in_other_frames": len(quiet), "3_and_detector_positions_apart": int(quiet["pass_detector"].astype(bool).sum())}
    return places, out, flow


# --- colour ---------------------------------------------------------------------------------------

def colour_distances(meds: dict[int, np.ndarray], stats: tuple | None = None) -> np.ndarray:
    """Mahalanobis distance of each pixel's log(F/F3) spectrum from (centre, inverse covariance)."""
    ref = meds[REF_FILTER]
    with np.errstate(invalid="ignore", divide="ignore"):
        X = np.stack([np.log(np.where((meds[f] > 0) & (ref > 0), meds[f] / ref, np.nan))
                      for f in COLOUR_FILTERS], -1)
    ok = np.isfinite(X).all(-1)
    d = np.full(ref.shape, np.nan, np.float32)
    if not ok.any():
        return d
    cen, inv = colour_stats(X[ok]) if stats is None else stats
    dif = X[ok] - cen
    d[ok] = np.sqrt(np.einsum("ij,jk,ik->i", dif, inv, dif))
    return d


def colour_stats(X: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Median and inverse covariance of spectra, the covariance from values clipped at 0.5/99.5%."""
    lo, hi = np.percentile(X, [0.5, 99.5], axis=0)
    cen = np.median(X, 0)
    cov = np.cov((np.clip(X, lo, hi) - cen).T) + 1e-6 * np.eye(X.shape[1])
    return cen, np.linalg.inv(cov)


def colour_medians(task: tuple) -> tuple | None:
    area, rows, box = task
    wait_for_memory()
    meds = {}
    for filt in (REF_FILTER, *COLOUR_FILTERS):
        stack = [window(area, r, *box)["dn"] for r in rows if r["filter"] == filt and overlaps_block(r, *box)]
        if not stack:
            return None
        meds[filt] = nanmed(np.stack(stack)).astype(np.float32)
    return box, meds


def run_colour(area: str, thresholds: dict | None) -> tuple[pd.DataFrame, dict]:
    """Per set: median image per filter, distances, clusters above the threshold. With thresholds=None
    (Haulani) the threshold of each set is its own 99.99th percentile."""
    df = cached_index(area)
    grid = grid_of(area)
    df["cset"] = df["volume"].map(VOLUME_SET)
    hits, thr_out = [], {}
    for cset, g in df.dropna(subset=["cset"]).groupby("cset"):
        have = set(g["filter"])
        if not {REF_FILTER, *COLOUR_FILTERS} <= have:
            print(cset, "skipped: filters present", sorted(have))
            continue
        if thresholds is not None and cset not in thresholds:
            # Haulani has no frames of this set (its download holds HAMO, LAMO and XMO1 only).
            print(cset, "skipped: no Haulani threshold for this set")
            continue
        factor = int(g["factor"].iloc[0])
        rows = g.to_dict("records")
        tasks = [(area, rows, (l0, l0 + BLOCK, s0, s0 + BLOCK))
                 for l0 in range(0, grid.shape[0] // factor, BLOCK) for s0 in range(0, grid.shape[1] // factor, BLOCK)]
        with ProcessPoolExecutor(WORKERS) as ex:
            parts = [p for p in ex.map(colour_medians, tasks) if p is not None]
        sample = []
        for _, meds in parts:
            ref = meds[REF_FILTER][::4, ::4]
            with np.errstate(invalid="ignore", divide="ignore"):
                X = np.stack([np.log(meds[f][::4, ::4] / ref) for f in COLOUR_FILTERS], -1).reshape(-1, len(COLOUR_FILTERS))
            sample.append(X[np.isfinite(X).all(1)])
        stats = colour_stats(np.concatenate(sample))
        dist = [(box, colour_distances(meds, stats)) for box, meds in parts]
        vals = np.concatenate([d[np.isfinite(d)] for _, d in dist])
        thr = thresholds[cset] if thresholds else float(np.percentile(vals, 99.99))
        thr_out[cset] = thr
        for (l0, _, s0, _), d in dist:
            for c in blobs(d >= thr, d):
                hits.append(c | {"line": c["line"] + l0, "samp": c["samp"] + s0, "factor": factor, "set": cset})
        print(cset, "pixels", vals.size, "threshold", round(thr, 2), "clusters so far", len(hits), flush=True)
    return pd.DataFrame(hits, columns=["line", "samp", "npix", "peak_z", "factor", "set"]), thr_out


# --- injections -----------------------------------------------------------------------------------

def inject_blob(dn: np.ndarray, centre: tuple[int, int], size_px: int, contrast: float) -> np.ndarray:
    """Multiply a size_px x size_px square, blurred by the sigma 0.6 px camera PSF, by 1 + contrast."""
    pad = 4
    m = np.zeros((size_px + 2 * pad,) * 2, np.float32)
    m[pad:pad + size_px, pad:pad + size_px] = contrast
    out = dn.copy()
    li, si = centre[0] - size_px // 2 - pad, centre[1] - size_px // 2 - pad
    out[li:li + m.shape[0], si:si + m.shape[1]] *= 1.0 + ndimage.gaussian_filter(m, 0.6)
    return out


def inject_glint(dn: np.ndarray, centre: tuple[int, int], factor: float, offset=(0.0, 0.0)) -> np.ndarray:
    """Add a point source blurred by the camera PSF. Centred on a pixel (offset 0) it makes that pixel
    `factor` times the local level; elsewhere the same light is spread by its sub-pixel offset."""
    out = dn.copy()
    li, si = centre
    sl = (slice(li - 3, li + 4), slice(si - 3, si + 4))
    flux = (factor - 1.0) * np.nanmedian(out[sl]) / psf((7, 7), 3.0, 3.0)[3, 3]
    out[sl] += flux * psf((7, 7), 3.0 + offset[0], 3.0 + offset[1])
    return out


def spots(mask: np.ndarray, n: int, rng) -> list[tuple[int, int]]:
    """n random positions at least 16 px inside the valid area."""
    ys, xs = np.nonzero(ndimage.binary_erosion(mask, iterations=16))
    if ys.size == 0:
        return []
    return [(int(ys[i]), int(xs[i])) for i in rng.choice(ys.size, min(n, ys.size), replace=False)]


def sensitivity(area: str) -> pd.DataFrame:
    """Recovery of planted changes and glints in real cached frames per reduction factor, and of the
    raw-frame rule on glints planted in real raw frames. `control` says whether the same test already
    succeeds at that place with nothing planted. Glint spots are drawn where >= 5 frames overlap;
    the area without that cover is counted in the glint cut-flow."""
    rng = np.random.default_rng(26)
    df = cached_index(area)
    rows_out = []

    def add(kind, factor, size, contrast, rec, control):
        rows_out.append({"kind": kind, "factor": factor, "size_px": size, "contrast": contrast,
                         "recovered": rec, "control": control})

    def near(found, li, si, tol):
        return any(abs(c["line"] - li) <= tol and abs(c["samp"] - si) <= tol for c in found)

    pairs = eligible_pairs(df, same_scale_overlap)
    for factor in sorted(df["factor"].unique()):
        mine = [p for p in pairs if p[0]["factor"] == factor]
        for k in rng.choice(len(mine), min(20, len(mine)), replace=False) if mine else []:
            a, b = mine[int(k)]
            w = overlap(a, b)
            fa, fb = window(area, a, *w), window(area, b, *w)
            aligned, _, left = align(fa, fb, factor)
            if not left <= RESID_MAX:
                continue
            s = pair_shift(fa["dn"], fb["dn"])
            z0 = change_map(fa, aligned)
            before = blobs(np.abs(z0) >= CHANGE_Z, z0)
            for size in (1, 2, 3, 4, 6, 8, 12):
                for contrast in (-0.30, -0.15, -0.05, 0.05, 0.15, 0.30, 0.50):
                    where = spots(np.isfinite(z0), 5, rng)
                    dn = fb["dn"]
                    for p in where:
                        dn = inject_blob(dn, p, size, contrast)
                    z = change_map(fa, move(fb | {"dn": dn}, s))
                    found = blobs(np.abs(z) >= CHANGE_Z, z)
                    for li, si in where:
                        tol = size / 2 + 1
                        add("change", factor, size, contrast, near(found, li, si, tol), near(before, li, si, tol))
        clear = df[(df["filter"] == 1) & (df["factor"] == factor)].to_dict("records")
        if len(clear) < 8:
            continue
        for k in rng.choice(len(clear), min(12, len(clear)), replace=False):
            r = clear[int(k)]
            l0, s0 = r["cl0"] + r["ch"] // 2 - BLOCK // 2, r["cs0"] + r["cw"] // 2 - BLOCK // 2
            box = (l0, l0 + BLOCK, s0, s0 + BLOCK)
            rows = [q for q in clear if overlaps_block(q, *box)]
            target = [q["product"] for q in rows].index(r["product"])
            frames = [window(area, q, *box) for q in rows]
            covered = sum(np.isfinite(f["dn"]) for f in frames) >= 5
            before = [c for c in glint_stack(frames)[target] if c["npix"] <= GLINT_MAX_PX]
            for factor_x in (1.1, 1.25, 1.5, 2.0, 3.0, 10.0):
                where = spots(np.isfinite(frames[target]["dn"]) & covered, 8, rng)
                dn = frames[target]["dn"]
                for p in where:
                    dn = inject_glint(dn, p, factor_x, rng.uniform(-0.5, 0.5, 2))
                mod = list(frames)
                mod[target] = frames[target] | {"dn": dn}
                found = [c for c in glint_stack(mod)[target] if c["npix"] <= GLINT_MAX_PX]
                for li, si in where:
                    add("glint stack", factor, 1, factor_x, near(found, li, si, 2), near(before, li, si, 2))
            img, _ = read_frame(DATA / "fc" / f"{r['product']}.IMG")
            for factor_x in (1.1, 1.25, 1.5, 2.0, 3.0, 10.0):
                for li, si in spots(img > 0.5 * np.median(img), 20, rng):
                    crop = img[li - 12:li + 13, si - 12:si + 13]
                    lit = inject_glint(crop, (12, 12), factor_x, rng.uniform(-0.5, 0.5, 2))
                    add("glint raw rule", factor, 1, factor_x, raw_check(lit, 12, 12) is not None,
                        raw_check(crop, 12, 12) is not None)
    return pd.DataFrame(rows_out)


BARS = DATA.parent / "results" / "practice" / "stack_bars.json"


def set_bar(name: str, hits: pd.DataFrame) -> None:
    """The strongest Haulani score that passes every test; 0 when nothing does."""
    bars = json.loads(BARS.read_text()) if BARS.exists() else {}
    ok = hits.loc[hits["pass_all"].astype(bool), "score"]
    bars[name] = float(ok.max()) if len(ok) else 0.0
    BARS.write_text(json.dumps(bars, indent=1))


def change_trial(task: tuple) -> dict:
    """Plant one lasting change at a random time between two frames of a real pair, then search the pair
    and apply the complete rule."""
    area, early, late, rows, size, contrast, seed, bar = task
    wait_for_memory()
    rng = np.random.default_rng(seed)
    out = {"kind": "change", "size_px": size, "contrast": contrast, "found": False, "pass_third": False,
           "step_testable": False, "pass_step": False, "pass_relief": False, "pass_all": False, "above_bar": False}
    w = overlap(early, late)
    first, second = window(area, early, *w), window(area, late, *w)
    where = spots(np.isfinite(first["dn"]) & np.isfinite(second["dn"]), 1, rng)
    if not where:
        return out | {"kind": "change, no room"}
    li, si = where[0]
    moved, _, left = align(first, second | {"dn": inject_blob(second["dn"], (li, si), size, contrast)}, early["factor"])
    if not left <= RESID_MAX:
        return out
    z = change_map(first, moved)
    near = [c for c in blobs(np.abs(z) >= CHANGE_Z, z) if np.sign(c["peak_z"]) == np.sign(contrast)
            and max(abs(c["line"] - li), abs(c["samp"] - si)) <= size / 2 + 1]
    if not near:
        return out
    since = early["time"] + (late["time"] - early["time"]) * float(rng.uniform(0.001, 1.0))
    # The planted centre is used, not the blob's, so that every frame gets the change in the same place.
    place = max(near, key=lambda c: abs(c["peak_z"])) | {"line": li + w[0], "samp": si + w[2]}
    got = confirm_task((area, place, early, late, rows, (size, contrast, since)))
    out |= {"found": True} | {k: bool(got.get(k, False)) for k in ("pass_third", "step_testable", "pass_step", "pass_relief", "pass_all")}
    return out | {"above_bar": out["pass_all"] and got["score"] > bar}


def glint_trial(task: tuple) -> dict:
    """Plant the same glint in two frames of a real block and in those two raw frames, then apply the
    complete rule. The raw positions are random, so the detector-position test is taken as passed."""
    area, rows, box, times, seed, bar = task
    wait_for_memory()
    rng = np.random.default_rng(seed)
    out = {"kind": "glint", "size_px": 1, "contrast": times, "found": False, "pass_repeat": False,
           "pass_background": False, "pass_all": False, "above_bar": False}
    frames = [window(area, q, *box) for q in rows]
    covered = sum(np.isfinite(f["dn"]) for f in frames) >= 5
    pair = rng.choice(len(rows), 2, replace=False)
    where = spots(covered & np.isfinite(frames[pair[0]]["dn"]) & np.isfinite(frames[pair[1]]["dn"]), 1, rng)
    if not where:
        return out | {"kind": "glint, no room"}
    li, si = where[0]
    for i in pair:
        frames[i] = frames[i] | {"dn": inject_glint(frames[i]["dn"], (li, si), times, rng.uniform(-0.5, 0.5, 2))}
    found = glint_stack(frames)
    peaks = [max((c["peak_z"] for c in found[i] if c["npix"] <= GLINT_MAX_PX
                  and max(abs(c["line"] - li), abs(c["samp"] - si)) <= 2), default=np.nan) for i in pair]
    out["found"] = bool(np.isfinite(peaks).all())
    raw = []
    for i in pair:
        img, _ = read_frame(DATA / "fc" / f"{rows[i]['product']}.IMG")
        y, x = spots(img > 0.5 * np.median(img), 1, rng)[0]
        lit = inject_glint(img[y - 12:y + 13, x - 12:x + 13], (12, 12), times, rng.uniform(-0.5, 0.5, 2))
        raw.append(raw_check(lit, 12, 12) is not None)
    out["pass_repeat"] = out["found"] and all(raw)
    flagged = {i for i, f in enumerate(found) for c in f if max(abs(c["line"] - li), abs(c["samp"] - si)) <= 2} | set(pair)
    other = [other_excess(window(area, q, box[0] + li - 16, box[0] + li + 16, box[2] + si - 16, box[2] + si + 16), 4)
             for i, q in enumerate(rows) if i not in flagged]
    other = [v for v in other if np.isfinite(v)]
    out["pass_background"] = bool(other) and abs(float(np.median(other))) <= OTHER_SIGMA
    out["pass_all"] = out["pass_repeat"] and out["pass_background"]
    return out | {"above_bar": out["pass_all"] and min(peaks) > bar}


def full_sensitivity(area: str, trials: int = 60) -> pd.DataFrame:
    """Share of planted changes and glints that survive each test of the complete rule and the bar."""
    rng = np.random.default_rng(27)
    bars = json.loads(BARS.read_text())
    df = cached_index(area)
    clear = df[df["filter"] == 1]
    rows = clear.to_dict("records")
    pairs = eligible_pairs(df, same_scale_overlap)
    changes, glints = [], []
    for size in (2, 3, 4, 6, 8, 12):
        for contrast in (-0.50, -0.30, -0.15, 0.15, 0.30, 0.50):
            changes += [(area, *pairs[int(k)], rows, size, contrast, int(rng.integers(2**31)), bars["change"])
                        for k in rng.integers(len(pairs), size=trials)]
    fine = clear[clear["factor"] == clear["factor"].min()].to_dict("records")
    for times in (1.25, 1.5, 2.0, 3.0, 10.0):
        for k in rng.integers(len(fine), size=trials):
            r = fine[int(k)]
            l0, s0 = r["cl0"] + r["ch"] // 2 - BLOCK // 2, r["cs0"] + r["cw"] // 2 - BLOCK // 2
            box = (l0, l0 + BLOCK, s0, s0 + BLOCK)
            glints.append((area, [q for q in fine if overlaps_block(q, *box)], box, times, int(rng.integers(2**31)), bars["glint"]))
    slope_breaks(area)  # computed here once; the workers inherit it
    with ProcessPoolExecutor(WORKERS) as ex:
        res = list(ex.map(change_trial, changes, chunksize=8)) + list(ex.map(glint_trial, glints, chunksize=4))
    res = pd.DataFrame(res)
    tests = [c for c in res.columns if c not in ("kind", "size_px", "contrast")]
    g = res.groupby(["kind", "size_px", "contrast"])
    table = res.assign(**res[tests].astype(float)).groupby(["kind", "size_px", "contrast"])[tests].mean().round(3)
    table["n"] = g.size()
    return table.reset_index()


# --- CLI ------------------------------------------------------------------------------------------

def cmd_register_summary(a) -> None:
    df = pd.read_csv(DATA / "proj" / a.area / "index.csv")
    status = df["status"].str.slice(0, 60).value_counts()
    # Frames that never reach the grid, or cover too little of it, have nothing to register.
    reg = df[~df["status"].isin(["no overlap with the grid", "overlap under 4096 px"])]
    ok = (reg["status"] == "ok") & (reg["corr"] >= MIN_CORR)  # isis_map.verdict(); errors count as failures
    shift = np.hypot(reg["dl"], reg["ds"])
    out = {"frames": len(df), "status": status.to_dict(), "to_register": len(reg), "passed": int(ok.sum()),
           "pass_rate": round(float(ok.mean()), 4), "residual_px_max": round(float(reg["residual_px"].max()), 3),
           "corr_median": round(float(reg["corr"].median()), 3), "corr_min": round(float(reg["corr"].min()), 3),
           "corr_missing": int(reg["corr"].isna().sum()), "corr_below_0.3": int((reg["corr"] < 0.3).sum()),
           "shift_px_median": round(float(shift.median()), 2), "shift_px_95th": round(float(shift.quantile(0.95)), 2)}
    pairs = CACHE / a.area / "change_pairs.csv"
    if pairs.exists():  # the registration of a frame against a frame, per phase
        q = pd.read_csv(pairs).join(reg.set_index("product")["volume"], on="early").dropna(subset=["offset_before_px"])
        out["pair_cross_residual_px"] = {str(k): {"pairs": len(g), "median": round(float(g.median()), 3),
                                                  "p90": round(float(g.quantile(0.9)), 3), "max": round(float(g.max()), 3),
                                                  "share_within_1px": round(float((g <= 1).mean()), 3),
                                                  "share_over_0.5px": round(float((g > 0.5).mean()), 3)}
                                         for k, g in q.groupby(q["volume"].map(VOLUME_SET))["offset_before_px"] if k}
    print(json.dumps(out, indent=1))
    (results_dir(a.area) / f"stack_register_{a.area}.json").write_text(json.dumps(out, indent=1))
    print(reg.assign(ok=ok).groupby(["volume", "filter"]).ok.agg(["size", "mean"]).to_string())


def cmd_pairs(a) -> None:
    """Pair counts from the geometry index alone (no images are read)."""
    df = select_all()
    df = df[df["area"] == a.area].copy()
    df["residual_px"] = 0.0
    df["time"] = pd.to_datetime(df["time"])
    lat0, lat1, west, east = AREAS[a.area]

    def box(r):
        """Footprint box inside the area, longitudes counted from the area's western edge."""
        w = (r["lon_w"] - west + 180.0) % 360.0 - 180.0
        return (max(r["lat_min"], lat0), min(r["lat_max"], lat1), max(w, 0.0),
                min(w + (r["lon_e"] - r["lon_w"]) % 360.0, (east - west) % 360.0))

    def shares_ground(p, q):
        u, v = box(p), box(q)
        return min(u[1], v[1]) - max(u[0], v[0]) > 0.125 and min(u[3], v[3]) - max(u[2], v[2]) > 0.125

    pairs = eligible_pairs(df, shares_ground)
    print(a.area, "frames", len(df), "clear", int((df["filter"] == 1).sum()),
          "pairs in geometry", len(eligible_pairs(df, lambda p, q: True)), "that share ground", len(pairs))


def cmd_cache(a) -> None:
    df = index_of(a.area)
    (CACHE / a.area).mkdir(parents=True, exist_ok=True)
    idx = CACHE / a.area / "index.csv"
    done = pd.read_csv(idx).to_dict("records") if idx.exists() else []
    seen = {d["product"] for d in done}
    todo = [(a.area, p, int(f)) for p, f in zip(df["product"], df["factor"]) if p not in seen]
    ensure_room(len(todo) * 20_000_000)
    with ProcessPoolExecutor(WORKERS) as ex:
        for k, rec in enumerate(ex.map(reduce_one, todo), 1):
            done.append(rec)
            if k % 50 == 0 or k == len(todo):
                pd.DataFrame(done).to_csv(idx, index=False)
                print(k, "/", len(todo), flush=True)


def write_stream(name: str, area: str, hits: pd.DataFrame, flow: dict, keep: pd.Series) -> None:
    """Everything goes to the cache folder; the repo gets the kept rows and the cut-flow counts."""
    hits = add_latlon(hits, area)
    hits.to_csv(CACHE / area / f"{name}_all.csv", index=False)
    hits[keep].to_csv(results_dir(area) / f"stack_{name}_{area}.csv", index=False)
    (results_dir(area) / f"stack_{name}_{area}_cutflow.json").write_text(json.dumps(flow, indent=1))
    print(json.dumps(flow, indent=1))


def cmd_change(a) -> None:
    hits, flow = run_change(a.area)
    if a.area == "haulani":
        set_bar("change", hits)
    write_stream("change", a.area, hits, flow, hits["status"] != "refuted")


def cmd_glint(a) -> None:
    hits, single, flow = run_glint(a.area)
    if a.area == "haulani":
        set_bar("glint", hits)
    single = add_latlon(single, a.area)
    single.to_csv(CACHE / a.area / "glint_detections_all.csv", index=False)
    single[~single["raw"].isin(["over 16 px", "not checked", "cosmic ray or extended"])].to_csv(
        results_dir(a.area) / f"stack_glint_detections_{a.area}.csv", index=False)
    write_stream("glint", a.area, hits, flow, pd.Series(True, hits.index))


def cmd_colour(a) -> None:
    path = DATA.parent / "results" / "practice" / "stack_colour_thresholds.json"
    thr = None
    if a.area != "haulani":
        if not path.exists():
            raise SystemExit(f"missing {path}: run colour on haulani first")
        thr = json.loads(path.read_text())
    hits, used = run_colour(a.area, thr)
    if a.area == "haulani":
        results_dir("haulani")
        path.write_text(json.dumps(used, indent=1))
    add_latlon(hits, a.area).to_csv(results_dir(a.area) / f"stack_colour_{a.area}.csv", index=False)
    print(len(hits), "colour clusters")


def cmd_cutout(a) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    wait_for_memory()
    df = index_of(a.area)
    grid = grid_of(a.area)
    line, samp = grid.to_pix(a.lat, a.lon)
    half = max(16, int(round(a.size_km * 1000.0 / grid.m_per_px / 2)))
    l0, s0 = int(line) - half, int(samp) - half
    n = 2 * half
    crops = []
    cover = df[(df["line0"] <= line) & (df["line0"] + df["h"] > line) & (df["samp0"] <= samp) & (df["samp0"] + df["w"] > samp)]
    for r in cover.to_dict("records"):
        d = load(a.area, r["product"], with_angles=False)
        crop = np.full((n, n), np.nan, np.float32)
        y0, x0 = l0 - int(d["line0"]), s0 - int(d["samp0"])
        src = d["dn"][max(y0, 0):y0 + n, max(x0, 0):x0 + n]
        crop[max(-y0, 0):max(-y0, 0) + src.shape[0], max(-x0, 0):max(-x0, 0) + src.shape[1]] = src
        if np.isfinite(crop[half, half]):
            crops.append((sun_azimuth_elev(a.lat, a.lon, r["sun_lat"], r["sun_lon"]), r, crop))
    crops.sort(key=lambda t: t[0][0])
    ncol = 6
    nrow = max(1, math.ceil(len(crops) / ncol))
    fig, axes = plt.subplots(nrow, ncol, figsize=(2.6 * ncol, 2.8 * nrow), squeeze=False)
    for ax in axes.ravel():
        ax.set_axis_off()
    for ax, ((az, elev), r, crop) in zip(axes.ravel(), crops):
        lo, hi = np.nanpercentile(crop, [1, 99])
        ax.imshow(crop, cmap="gray", vmin=lo, vmax=hi, interpolation="nearest")
        x, y, ln = n * 0.82, n * 0.18, n * 0.14
        ax.annotate("", xy=(x + ln * math.sin(math.radians(az)), y - ln * math.cos(math.radians(az))), xytext=(x, y),
                    arrowprops=dict(arrowstyle="->", color="red", lw=1.5))
        ax.set_title(f"{r['time']:%Y-%m-%d} F{r['filter']} az {az:.0f} el {elev:.0f} {r['m_px']:.0f} m\n{r['product'][:21]}",
                     fontsize=7)
    fig.suptitle(f"{a.area} {a.lat} {a.lon}, {n * grid.m_per_px / 1000:.1f} km, north up, red arrow towards the Sun")
    fig.tight_layout()
    fig.savefig(a.out, dpi=110)
    print(len(crops), "frames ->", a.out)


def cmd_sensitivity(a) -> None:
    full = full_sensitivity(a.area)
    full.to_csv(results_dir(a.area) / f"stack_sensitivity_full_{a.area}.csv", index=False)
    print(full.to_string(index=False), flush=True)
    res = sensitivity(a.area)
    table = res.groupby(["kind", "factor", "size_px", "contrast"])[["recovered", "control"]].mean().round(3)
    table["n"] = res.groupby(["kind", "factor", "size_px", "contrast"]).size()
    table = table.reset_index()
    table.to_csv(results_dir(a.area) / f"stack_sensitivity_{a.area}.csv", index=False)
    print(table.to_string(index=False))


COMMANDS = {"register-summary": cmd_register_summary, "pairs": cmd_pairs, "cache": cmd_cache, "change": cmd_change,
            "glint": cmd_glint, "colour": cmd_colour, "cutout": cmd_cutout, "sensitivity": cmd_sensitivity}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=COMMANDS)
    ap.add_argument("--area", required=True, choices=["haulani", "ahuna", "occator"])
    ap.add_argument("--open-main", action="store_true", help="required for ahuna/occator")
    ap.add_argument("--lat", type=float)
    ap.add_argument("--lon", type=float)
    ap.add_argument("--size-km", type=float, default=4.0)
    ap.add_argument("--out", default="/tmp/cutout.png")
    a = ap.parse_args()
    if a.area != "haulani" and a.cmd != "pairs" and not a.open_main:
        ap.error(f"{a.area} is blind until the freeze: pass --open-main")
    if a.area == "occator" and a.cmd == "colour":
        ap.error("colour is not run on Occator: its salt deposits are strongly coloured by nature")
    if a.cmd == "cutout" and (a.lat is None or a.lon is None):
        ap.error("cutout needs --lat and --lon")
    COMMANDS[a.cmd](a)


if __name__ == "__main__":
    main()

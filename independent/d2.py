"""Phase 9 independent check: detector D2 (rectilinear score).

Written from preregistration.md section 6.3 (D2, pinned 305963c) only; it does not import or
read src/detect.py. Tiles are cut with src/tiles.py (tile cutting, section 6.2, is upstream of
D2) and the sun azimuths of the practice tiles come from data/scores/practice.csv.

Recipe as written there (scikit-image 0.26.0):
- tile stretched to 0..1 by its 1st-99th percentiles, missing filled with the tile median (0 if
  nothing is finite); valid = finite pixels eroded by 4 px; Canny sigma 1.5, quantile thresholds
  0.80/0.95 over the valid pixels, mask = valid set, only if >= 1,000 valid pixels; the
  erosion counts pixels outside the tile as valid (README A1).
- probabilistic Hough threshold 10, line_length 6, line_gap 1, rng 0; keep the 300 longest;
  seam filter drops segments >= 60 px whose sides (4 px either side, 25 points) differ in mean
  by > 5% of the whole-tile mean with along-line std of the difference < 1% of that mean.
- direction = degrees clockwise from north, atan2(dx, -dy), modulo 180. Right-angle pairs: any
  endpoint within 2 px of any endpoint, 90 +- 4 deg. Parallel pairs: angle difference <= 3 deg,
  both >= 8 px; i before j in stable longest-first order; gap = j midpoint to the line through
  i midpoint along i, 2-12 px; overlap of endpoint projections on i >= 50% of the
  shorter segment. Pairs with one segment within +-10 deg of the sun azimuth and the other
  within +-10 deg of perpendicular are skipped (both kinds).
- score = (n_right + n_parallel) / sqrt(1 + n_segments); z per 10 deg latitude band
  floor(lat_c/10), median and 1.4826 x MAD (a band with < 20 tiles uses all tiles).

Commands (server, repo root):
  .venv/bin/python independent/d2.py practice          # all 6,170 practice tiles vs data/scores/practice.csv
  .venv/bin/python independent/d2.py region --open-main  # after the freeze: Ahuna box tiles (784)
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import ndimage
from skimage.feature import canny
from skimage.transform import probabilistic_hough_line

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
import tiles as T  # noqa: E402

OUT = ROOT / "independent" / "results"
KEEP = 300


def stretch(tile: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    ok = np.isfinite(tile)
    fill = float(np.median(tile[ok])) if ok.any() else 0.0
    a = np.where(ok, tile, fill).astype(np.float64)
    lo, hi = np.percentile(a, [1, 99])
    img = np.clip((a - lo) / (hi - lo), 0, 1) if hi > lo else np.zeros_like(a)
    return img, ok


def segments(tile: np.ndarray) -> tuple[np.ndarray, dict]:
    """Kept segments as an (n, 4) array of x0, y0, x1, y1 (image coordinates), longest first."""
    img, ok = stretch(tile)
    # Erosion of the missing-data mask only: the tile edge counts as valid (border_value=1).
    # With the default border_value=0 the 4 px frame is lost and the committed segment counts
    # are not reproduced (independent/README.md, ambiguity A1).
    valid = ndimage.binary_erosion(ok, iterations=4, border_value=1)
    counts = {"n_valid": int(valid.sum()), "n_hough": 0, "n_kept300": 0, "n_seam_dropped": 0}
    if valid.sum() < 1000:
        return np.zeros((0, 4)), counts
    edges = canny(img, sigma=1.5, low_threshold=0.80, high_threshold=0.95, mask=valid, use_quantiles=True)
    lines = probabilistic_hough_line(edges, threshold=10, line_length=6, line_gap=1, rng=0)
    if not lines:
        return np.zeros((0, 4)), counts
    seg = np.array([[p0[0], p0[1], p1[0], p1[1]] for p0, p1 in lines], float)
    counts["n_hough"] = len(seg)
    length = np.hypot(seg[:, 2] - seg[:, 0], seg[:, 3] - seg[:, 1])
    seg = seg[np.argsort(-length, kind="stable")][:KEEP]
    counts["n_kept300"] = len(seg)
    mean = float(img.mean())
    keep = []
    for s in seg:
        L = math.hypot(s[2] - s[0], s[3] - s[1])
        if L >= 60 and mean > 0:
            t = np.linspace(0, 1, 25)
            x = s[0] + t * (s[2] - s[0])
            y = s[1] + t * (s[3] - s[1])
            nx, ny = -(s[3] - s[1]) / L, (s[2] - s[0]) / L
            a = ndimage.map_coordinates(img, [y + 4 * ny, x + 4 * nx], order=1, mode="nearest")
            b = ndimage.map_coordinates(img, [y - 4 * ny, x - 4 * nx], order=1, mode="nearest")
            d = a - b
            if abs(d.mean()) > 0.05 * mean and d.std() < 0.01 * mean:
                counts["n_seam_dropped"] += 1
                continue
        keep.append(s)
    return (np.array(keep) if keep else np.zeros((0, 4))), counts


def _angdiff(a, b):
    d = np.abs(a - b) % 180.0
    return np.minimum(d, 180.0 - d)


def d2_score(tile: np.ndarray, sun_az: float) -> dict:
    seg, counts = segments(tile)
    n = len(seg)
    out = dict(counts, n_segments=n, n_right=0, n_parallel=0, d2=0.0)
    if n < 2:
        return out
    dx, dy = seg[:, 2] - seg[:, 0], seg[:, 3] - seg[:, 1]
    length = np.hypot(dx, dy)
    ang = np.degrees(np.arctan2(dx, -dy)) % 180.0
    ux, uy = dx / length, dy / length
    sun = sun_az % 180.0
    near_sun = _angdiff(ang, sun) <= 10.0
    near_perp = _angdiff(ang, sun + 90.0) <= 10.0
    i, j = np.triu_indices(n, 1)
    skip = (near_sun[i] & near_perp[j]) | (near_perp[i] & near_sun[j])
    dang = _angdiff(ang[i], ang[j])
    # right-angle pairs: 90 +- 4 deg and some endpoint pair within 2 px
    cand = (np.abs(dang - 90.0) <= 4.0) & ~skip
    if cand.any():
        a = np.stack([seg[i[cand], 0:2], seg[i[cand], 2:4]], 1)[..., None, :]
        b = np.stack([seg[j[cand], 0:2], seg[j[cand], 2:4]], 1)[:, None, :, :]
        out["n_right"] = int((np.hypot(*(a - b).transpose(3, 0, 1, 2)).reshape(len(a), 4).min(1) <= 2.0).sum())
    # parallel pairs
    cand = (dang <= 3.0) & ~skip & (length[i] >= 8) & (length[j] >= 8)
    if cand.any():
        # Pinned (preregistration cf2db90): i precedes j in longest-first order; gap is j's
        # midpoint from the line through i's midpoint along u_i; overlap of both segments'
        # endpoint projections onto u_i.
        ii, jj = i[cand], j[cand]
        mid_i = (seg[ii, 0:2] + seg[ii, 2:4]) / 2
        mid_j = (seg[jj, 0:2] + seg[jj, 2:4]) / 2
        gap = np.abs((mid_j[:, 0] - mid_i[:, 0]) * -uy[ii] + (mid_j[:, 1] - mid_i[:, 1]) * ux[ii])
        pi = np.stack([seg[ii, 0] * ux[ii] + seg[ii, 1] * uy[ii], seg[ii, 2] * ux[ii] + seg[ii, 3] * uy[ii]], 1)
        pj = np.stack([seg[jj, 0] * ux[ii] + seg[jj, 1] * uy[ii], seg[jj, 2] * ux[ii] + seg[jj, 3] * uy[ii]], 1)
        overlap = np.minimum(pi.max(1), pj.max(1)) - np.maximum(pi.min(1), pj.min(1))
        good = (gap >= 2) & (gap <= 12) & (overlap >= 0.5 * np.minimum(length[ii], length[jj]))
        out["n_parallel"] = int(good.sum())
    out["d2"] = (out["n_right"] + out["n_parallel"]) / math.sqrt(1 + n)
    return out


def band_z(df: pd.DataFrame, col="d2") -> pd.Series:
    band = np.floor(df.lat_c / 10.0)
    z = np.empty(len(df))
    all_med = df[col].median()
    all_mad = 1.4826 * np.median(np.abs(df[col] - all_med))
    for b, idx in df.groupby(band).groups.items():
        part = df.loc[idx, col]
        if len(part) >= 20:
            med = part.median()
            mad = 1.4826 * np.median(np.abs(part - med))
        else:
            med, mad = all_med, all_mad
        z[df.index.get_indexer(idx)] = (part - med) / mad if mad > 0 else 0.0
    return pd.Series(z, index=df.index)


def _score_rows(tab: pd.DataFrame, maps) -> pd.DataFrame:
    """Shadow-pair skip uses each tile's own hillshade azimuth (src/tiles.tile_sun), even when its
    correlation is below 0.2, NaN -> 0 deg (preregistration 1a78334, README A8)."""
    rows = []
    for r in tab.itertuples():
        row = r._asdict()
        tile = T.get_tile(row, maps)
        az = float(T.tile_sun(row, tile, maps)[0])
        az = 0.0 if math.isnan(az) else az
        s = d2_score(tile, az)
        rows.append({"tile_id": r.tile_id, "lat_c": r.lat_c, "sun_az_used": az, **s})
    out = pd.DataFrame(rows)
    out["d2_z"] = band_z(out)
    return out


def cmd_practice(a):
    ref = pd.read_csv(T.DATA / "scores" / "practice.csv")
    tab = T.load_table("global").set_index("tile_id").loc[ref.tile_id].reset_index()
    if a.limit:
        tab, ref = tab.head(a.limit), ref.head(a.limit)
    mine = _score_rows(tab, T.Maps())
    OUT.mkdir(parents=True, exist_ok=True)
    mine.to_csv(OUT / "d2_practice.csv", index=False)
    m = mine.set_index("tile_id")
    r = ref.set_index("tile_id")

    def top(df, col):
        return set(df[col].nlargest(50).index)

    res = {
        "n_tiles": len(mine),
        "top50_overlap_d2_z": len(top(m, "d2_z") & top(r, "d2_z")),
        "top50_overlap_d2_raw": len(top(m, "d2") & top(r, "d2")),
        "spearman_d2": float(m.d2.corr(r.d2, method="spearman")),
        "n_segments_equal_frac": float((m.n_segments == r.n_segments).mean()),
        "n_segments_corr": float(m.n_segments.corr(r.n_segments)),
        "d2_equal_frac": float((np.abs(m.d2 - r.d2) < 1e-9).mean()),
    }
    res["pass_80pct_top50"] = bool(res["top50_overlap_d2_z"] >= 40)
    (OUT / "d2_practice.json").write_text(json.dumps(res, indent=1))
    print(json.dumps(res, indent=1))


def _require_freeze():
    import subprocess

    tags = subprocess.run(["git", "-C", str(ROOT), "tag", "-l", "prereg-freeze-v1"], capture_output=True, text=True).stdout
    if "prereg-freeze-v1" not in tags:
        raise SystemExit("prereg-freeze-v1 does not exist: the Ahuna box stays closed")


def _practice_band_z(tile: pd.Series, prac: pd.DataFrame) -> float:
    """z of one tile in its 10-degree band of the practice tiles (band_z rule, practice as reference)."""
    band = np.floor(prac.lat_c / 10.0)
    part = prac.d2[band == math.floor(tile.lat_c / 10.0)]
    if len(part) < 20:
        part = prac.d2
    med = part.median()
    mad = 1.4826 * np.median(np.abs(part - med))
    return float((tile.d2 - med) / mad) if mad > 0 else 0.0


def cmd_region(a):
    if not a.open_main:
        raise SystemExit("needs --open-main")
    _require_freeze()
    mine = _score_rows(T.load_table("ahuna"), T.Maps())
    OUT.mkdir(parents=True, exist_ok=True)
    mine.to_csv(OUT / "d2_ahuna.csv", index=False)
    band = np.floor(mine.lat_c / 10.0)
    bands = {str(int(b)): {"n": int(len(p)), "median": float(p.median()),
                           "mad_x1.4826": float(1.4826 * np.median(np.abs(p - p.median())))}
             for b, p in mine.d2.groupby(band)}
    top = mine.nlargest(50, "d2")
    res = {"n_tiles": len(mine), "n_d2_zero": int((mine.d2 == 0).sum()), "d2_max": float(mine.d2.max()),
           "z_bands": bands, "z_all_zero": bool((mine.d2_z == 0).all()),
           "top50_by_raw_d2": top[["tile_id", "lat_c", "d2", "n_segments", "n_right", "n_parallel"]].to_dict("records")}

    # The D2 numbers the main run did commit: the global tiles of C2 (Ahuna, Crater B) and C3.
    prac = pd.read_csv(OUT / "d2_practice.csv")
    c2 = json.loads((ROOT / "results" / "claims" / "c2.json").read_text())["d2_tiles"]
    c3 = json.loads((ROOT / "results" / "claims" / "c3.json").read_text())
    ref = {"C2 ahuna": c2["ahuna"], "C2 crater_B": c2["crater_B"], "C3 occator_square": c3}
    glob = T.load_table("global").set_index("tile_id").loc[[v["tile_id"] for v in ref.values()]].reset_index()
    scored = _score_rows(glob, T.Maps()).set_index("tile_id")
    claims = []
    for name, v in ref.items():
        t = scored.loc[v["tile_id"]]
        z = _practice_band_z(t, prac)
        claims.append({"tile": name, "tile_id": v["tile_id"], "d2_indep": float(t.d2), "d2_committed": v["d2"],
                       "d2_z_indep": z, "d2_z_committed": v["d2_z"],
                       "percentile_lt_indep": float(100 * (prac.d2_z < z).mean()),
                       "percentile_le_indep": float(100 * (prac.d2_z <= z).mean()),
                       "percentile_committed": v["d2_percentile"]})
    res["claims_tiles"] = claims
    (OUT / "d2_ahuna.json").write_text(json.dumps(res, indent=1))
    print(json.dumps({k: res[k] for k in ("n_tiles", "n_d2_zero", "d2_max", "z_bands", "z_all_zero", "claims_tiles")}, indent=1))
    print(top[["tile_id", "d2", "n_segments"]].head(10).to_string())


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    q = sub.add_parser("practice")
    q.add_argument("--limit", type=int, default=0)
    q = sub.add_parser("region")
    q.add_argument("--open-main", action="store_true")
    a = p.parse_args()
    {"practice": cmd_practice, "region": cmd_region}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())

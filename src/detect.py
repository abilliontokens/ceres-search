"""Structure detectors D1-D3 for mosaic tiles (plan 3.4).

Usage:
    from detect import DetectorSet, robust_z, review_thresholds, passes_cut

D1: DINOv2-small patch tokens (256 per 224 px tile), PCA to 64 dims, FAISS IVF bank of
practice patches; a patch score is the mean distance to its 5 nearest bank patches more
than 20 km away, a tile score is the max patch score.
D2: Canny edges + probabilistic Hough, right-angle and parallel segment pairs, with sun
and seam filters. Segments are capped at the 300 longest per tile for speed (recorded
deviation; the plan does not state a cap).
D3: scale-normalised Laplacian of Gaussian at sigma 1, 1.5, 2, 3 px.
All scores are z-normalised per 10 degree latitude band with median and 1.4826 x MAD.
Regional tiles use their own median/MAD (stated reference) unless a reference stats
table is passed to robust_z.
"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import ndimage

ROOT = Path(__file__).resolve().parent.parent
BANK_DIR = ROOT / "data" / "banks"

# ---------------------------------------------------------------- helpers

def _fill(tile: np.ndarray) -> np.ndarray:
    a = np.asarray(tile, float)
    ok = np.isfinite(a)
    if not ok.any():
        return np.zeros_like(a)
    fill = float(np.nanmedian(a))
    return np.where(ok, a, fill)


def stretch01(tile: np.ndarray) -> np.ndarray:
    a = _fill(tile)
    lo, hi = np.nanpercentile(a, [1, 99])
    if hi <= lo:
        return np.zeros_like(a)
    return np.clip((a - lo) / (hi - lo), 0, 1)


def robust_z(scores: pd.DataFrame, cols=("d1", "d2", "d3"), reference: pd.DataFrame | None = None) -> pd.DataFrame:
    """Per-10-degree-band robust z. `reference` (with lat_c and raw cols) supplies per-band
    median/MAD; bands with <20 tiles fall back to global reference stats."""
    out = scores.copy()
    ref = reference if reference is not None else scores
    ref_band = (np.floor(ref["lat_c"].to_numpy(float) / 10.0) * 10).astype(int)
    band = (np.floor(scores["lat_c"].to_numpy(float) / 10.0) * 10).astype(int)
    out["lat_band"] = band
    for c in cols:
        if c not in out:
            continue
        z = np.zeros(len(out), float)
        glob_med = float(np.nanmedian(ref[c])) if c in ref else 0.0
        mad = float(np.nanmedian(np.abs(ref[c].to_numpy(float) - glob_med))) if c in ref else 1.0
        glob_scale = 1.4826 * mad if mad > 0 else 1.0
        for b in np.unique(band):
            sel_ref = ref_band == b
            if sel_ref.sum() >= 20 and c in ref:
                v = ref.loc[sel_ref, c].to_numpy(float)
                med = float(np.nanmedian(v))
                sc = 1.4826 * float(np.nanmedian(np.abs(v - med)))
                if sc <= 0:
                    med, sc = glob_med, glob_scale
            else:
                med, sc = glob_med, glob_scale
            m = band == b
            z[m] = (out.loc[m, c].to_numpy(float) - med) / sc
        out[c + "_z"] = z
    return out


def review_thresholds(zdf: pd.DataFrame, frac: float = 0.0022, cols=("d1_z", "d2_z", "d3_z")) -> dict:
    """Z at the Nth-ranked tile per detector, N = frac of tiles (plan review cut)."""
    n = max(1, int(round(frac * len(zdf))))
    th = {}
    for c in cols:
        if c in zdf:
            th[c] = float(np.sort(zdf[c].to_numpy(float))[-n])
    return th


def passes_cut(row, thresholds: dict) -> bool:
    return any(float(row[c]) >= t for c, t in thresholds.items() if c in row)


# ---------------------------------------------------------------- D3

def d3_score(tile: np.ndarray) -> float:
    a = _fill(tile)
    best = 0.0
    for s in (1.0, 1.5, 2.0, 3.0):
        r = -ndimage.gaussian_laplace(a, s) * (s ** 2)
        med = np.median(r)
        mad = np.median(np.abs(r - med))
        if mad <= 0:
            continue
        z = np.max(np.abs(r - med)) / (1.4826 * mad)
        best = max(best, float(z))
    return best


# ---------------------------------------------------------------- D2

def _canny_like(a01: np.ndarray) -> np.ndarray:
    from skimage.filters import apply_hysteresis_threshold
    sm = ndimage.gaussian_filter(a01, 1.5)
    gy, gx = np.gradient(sm)
    mag = np.hypot(gx, gy)
    lo, hi = np.quantile(mag, [0.80, 0.95])
    if hi <= 0:
        return np.zeros_like(mag, bool)
    return apply_hysteresis_threshold(mag, lo, hi)


def _seam_drop(segs: np.ndarray, img: np.ndarray) -> np.ndarray:
    """Drop segments >=60 px whose two sides differ by >5% in mean brightness with
    along-line std of that difference <1% (relative). segs: (n,4) x0,y0,x1,y1."""
    if len(segs) == 0:
        return segs
    keep = np.ones(len(segs), bool)
    for i, (x0, y0, x1, y1) in enumerate(segs):
        length = math.hypot(x1 - x0, y1 - y0)
        if length < 60:
            continue
        dx, dy = (x1 - x0) / length, (y1 - y0) / length
        nx, ny = -dy, dx
        ts = np.linspace(0.15, 0.85, 15)
        xs, ys = x0 + dx * length * ts, y0 + dy * length * ts
        left = ndimage.map_coordinates(img, [ys + 2 * ny, xs + 2 * nx], order=1, mode="nearest")
        right = ndimage.map_coordinates(img, [ys - 2 * ny, xs - 2 * nx], order=1, mode="nearest")
        mean_lvl = max(float(np.mean(img)), 1e-9)
        diff = (left - right) / mean_lvl
        if abs(float(diff.mean())) > 0.05 and float(diff.std()) < 0.01:
            keep[i] = False
    return segs[keep]


def _compass_line_angle(x0, y0, x1, y1) -> float:
    # line orientation as compass azimuth of its direction, mod 180; north up, y down
    return math.degrees(math.atan2(x1 - x0, -(y1 - y0))) % 180.0


def _angle_diff180(a: float, b: float) -> float:
    d = abs(a - b) % 180.0
    return min(d, 180.0 - d)


def d2_details(tile: np.ndarray, sun_az: float = 0.0, sun_el: float = 45.0, max_segs: int = 300) -> dict:
    from skimage.transform import probabilistic_hough_line
    from scipy.spatial import cKDTree
    img = stretch01(tile)
    edges = _canny_like(img)
    if edges.sum() < 10:
        return {"d2": 0.0, "n_segments": 0, "n_right": 0, "n_parallel": 0}
    try:
        lines = probabilistic_hough_line(edges, threshold=10, line_length=6, line_gap=1, rng=0)
    except TypeError:  # older/newer skimage keyword spellings
        lines = probabilistic_hough_line(edges, threshold=10, line_length=6, line_gap=1)
    if not lines:
        return {"d2": 0.0, "n_segments": 0, "n_right": 0, "n_parallel": 0}
    segs = np.array([[*p0, *p1] for p0, p1 in lines], float)  # x0,y0,x1,y1 in image coords
    lens = np.hypot(segs[:, 2] - segs[:, 0], segs[:, 3] - segs[:, 1])
    order = np.argsort(-lens)[:max_segs]
    segs, lens = segs[order], lens[order]
    segs = _seam_drop(segs, img)
    lens = np.hypot(segs[:, 2] - segs[:, 0], segs[:, 3] - segs[:, 1])
    n = len(segs)
    if n == 0:
        return {"d2": 0.0, "n_segments": 0, "n_right": 0, "n_parallel": 0}
    angs = np.array([_compass_line_angle(*s) for s in segs])
    mids = (segs[:, :2] + segs[:, 2:]) / 2.0
    # sun filter pairs later: a pair is skipped if one seg is within 10 deg of sun azimuth
    # and the other within 10 deg of perpendicular to it.
    near_sun = np.array([_angle_diff180(a, sun_az % 180.0) <= 10.0 for a in angs])
    near_perp = np.array([_angle_diff180(a, (sun_az + 90.0) % 180.0) <= 10.0 for a in angs])

    def sun_blocked(i, j):
        return (near_sun[i] and near_perp[j]) or (near_sun[j] and near_perp[i])

    # right angles: endpoint pairs within 2 px (KDTree on endpoints)
    right_pairs = set()
    ends = np.vstack([segs[:, :2], segs[:, 2:]])
    owner = np.concatenate([np.arange(n), np.arange(n)])
    tree = cKDTree(ends)
    for a, b in tree.query_pairs(2.0):
        i, j = owner[a], owner[b]
        if i == j:
            continue
        d = _angle_diff180(angs[i], angs[j])
        if abs(d - 90.0) <= 4.0 and not sun_blocked(i, j):
            right_pairs.add((min(i, j), max(i, j)))
    # parallel pairs: bin by angle (3 deg), check within bin
    par_pairs = set()
    bins = np.floor(angs / 3.0).astype(int)
    for b in np.unique(bins):
        idx = np.where(bins == b)[0]
        for ii in range(len(idx)):
            for jj in range(ii + 1, len(idx)):
                i, j = idx[ii], idx[jj]
                if lens[i] < 8 or lens[j] < 8:
                    continue
                if _angle_diff180(angs[i], angs[j]) > 3.0 or sun_blocked(i, j):
                    continue
                a = math.radians(angs[i])
                # direction unit (east, north) from compass azimuth; image y down flips north
                ux, uy = math.sin(a), -math.cos(a)
                nx, ny = -uy, ux
                delta = mids[j] - mids[i]
                gap = abs(float(delta @ np.array([nx, ny])))
                if not (2.0 <= gap <= 12.0):
                    continue
                def proj(seg):
                    p = np.array([seg[0], seg[1]]), np.array([seg[2], seg[3]])
                    return sorted([float(p[0] @ np.array([ux, uy])), float(p[1] @ np.array([ux, uy]))])
                pa, pb = proj(segs[i]), proj(segs[j])
                overlap = min(pa[1], pb[1]) - max(pa[0], pb[0])
                if overlap >= 0.5 * min(lens[i], lens[j]):
                    par_pairs.add((min(i, j), max(i, j)))
    score = (len(right_pairs) + len(par_pairs)) / math.sqrt(1 + n)
    return {"d2": float(score), "n_segments": int(n), "n_right": len(right_pairs), "n_parallel": len(par_pairs)}


def d2_score(tile: np.ndarray, sun_az: float = 0.0, sun_el: float = 45.0) -> float:
    return d2_details(tile, sun_az, sun_el)["d2"]


# ---------------------------------------------------------------- D1

class D1Bank:
    """DINOv2 patch embedding + PCA + FAISS bank. Built by build_bank()."""

    def __init__(self, bank_dir: Path | None = None, threads: int = 8):
        self.bank_dir = Path(bank_dir) if bank_dir else BANK_DIR
        self.threads = threads
        self.model = None
        self.mean = np.array([0.485, 0.456, 0.406], np.float32)
        self.std = np.array([0.229, 0.224, 0.225], np.float32)
        self.pca_mean = None
        self.pca_components = None
        self.index = None
        self.bank_lat = None
        self.bank_lon = None

    def _load_model(self):
        if self.model is not None:
            return
        import torch
        from transformers import AutoModel
        torch.set_num_threads(self.threads)
        self.model = AutoModel.from_pretrained("facebook/dinov2-small")
        self.model.eval()

    def embed_tiles(self, tiles: list[np.ndarray], batch: int = 32) -> np.ndarray:
        """(n_tiles, 256, 384) patch tokens."""
        import torch
        self._load_model()
        out = []
        with torch.no_grad():
            for k in range(0, len(tiles), batch):
                chunk = tiles[k:k + batch]
                arrs = []
                for t in chunk:
                    a = stretch01(torch_resize(t, 224))
                    a = (a[..., None] - self.mean) / self.std
                    arrs.append(np.transpose(a, (2, 0, 1)).astype(np.float32))
                x = torch.from_numpy(np.stack(arrs))
                y = self.model(pixel_values=x).last_hidden_state[:, 1:, :]
                out.append(y.cpu().numpy().astype(np.float32))
        return np.concatenate(out, axis=0) if out else np.empty((0, 256, 384), np.float32)

    def fit_pca(self, tokens: np.ndarray, n_components: int = 64, max_fit: int = 200_000, seed: int = 0) -> None:
        flat = tokens.reshape(-1, tokens.shape[-1])
        rng = np.random.default_rng(seed)
        if len(flat) > max_fit:
            flat = flat[rng.choice(len(flat), max_fit, replace=False)]
        self.pca_mean = flat.mean(axis=0)
        centered = flat - self.pca_mean
        omega = rng.standard_normal((centered.shape[1], n_components + 10)).astype(np.float64)
        y = centered @ omega
        q, _ = np.linalg.qr(y)
        b = q.T @ centered
        _, _, vt = np.linalg.svd(b, full_matrices=False)
        self.pca_components = vt[:n_components].astype(np.float32)

    def project(self, tokens: np.ndarray) -> np.ndarray:
        return ((tokens - self.pca_mean) @ self.pca_components.T).astype(np.float32)

    # bank -----------------------------------------------------------
    def build_index(self, patches: np.ndarray, lats: np.ndarray, lons: np.ndarray) -> None:
        import faiss
        self.bank_lat = np.asarray(lats, float)
        self.bank_lon = np.asarray(lons, float)
        d = patches.shape[1]
        nlist = int(max(64, min(4096, len(patches) // 500)))
        index = faiss.IndexIVFFlat(faiss.IndexFlatL2(d), d, nlist)
        index.train(patches.astype(np.float32))
        index.add(patches.astype(np.float32))
        index.nprobe = 16
        self.index = index
        self.bank_patches = patches.astype(np.float32)

    def save(self, name: str = "global") -> Path:
        import faiss
        out = self.bank_dir / name
        out.mkdir(parents=True, exist_ok=True)
        faiss.write_index(self.index, str(out / "index.faiss"))
        np.savez_compressed(out / "bank.npz", pca_mean=self.pca_mean, pca_components=self.pca_components,
                            bank_lat=self.bank_lat, bank_lon=self.bank_lon)
        return out

    def load(self, name: str = "global") -> bool:
        import faiss
        out = self.bank_dir / name
        if not (out / "index.faiss").exists():
            return False
        self.index = faiss.read_index(str(out / "index.faiss"))
        self.index.nprobe = 16
        z = np.load(out / "bank.npz")
        self.pca_mean, self.pca_components = z["pca_mean"], z["pca_components"]
        self.bank_lat, self.bank_lon = z["bank_lat"], z["bank_lon"]
        return True

    def score_tokens_faiss(self, proj: np.ndarray, patch_lats: np.ndarray, patch_lons: np.ndarray, k_each: int = 64) -> float:
        """Score using FAISS distances directly (bank vectors not needed)."""
        if self.index is None or len(proj) == 0:
            return 0.0
        dists, idx = self.index.search(proj.astype(np.float32), k_each)
        best = 0.0
        for qi in range(len(proj)):
            far = []
            for d2, bi in zip(dists[qi], idx[qi]):
                if bi < 0:
                    continue
                if float(gc_km_arr(patch_lats[qi], patch_lons[qi], self.bank_lat[bi], self.bank_lon[bi])) > 20.0:
                    far.append(math.sqrt(max(float(d2), 0.0)))
                    if len(far) >= 5:
                        break
            if far:
                best = max(best, float(np.mean(far)))
        return best


def torch_resize(tile: np.ndarray, n: int) -> np.ndarray:
    a = _fill(tile)
    return ndimage.zoom(a, (n / a.shape[0], n / a.shape[1]), order=1, mode="nearest")[:n, :n]


def gc_km_arr(lat1, lon1, lat2, lon2) -> float:
    a, b = math.radians(lat1), math.radians(lat2)
    h = math.sin((a - b) / 2) ** 2 + math.cos(a) * math.cos(b) * math.sin(math.radians(lon1 - lon2) / 2) ** 2
    return 2 * 470.0 * math.asin(min(1.0, math.sqrt(h)))


def patch_positions(lat_c: float, lon_c: float, m_per_px: float, tile_px: int = 256, grid_n: int = 16):
    """(256,) lat/lon of the 16x16 patch centres of one tile (north up, east right)."""
    offs = (np.arange(grid_n) + 0.5) / grid_n - 0.5  # in tile widths
    lats, lons = [], []
    coslat = max(math.cos(math.radians(lat_c)), 0.05)
    for r in range(grid_n):
        for c in range(grid_n):
            dlat = -offs[r] * tile_px * m_per_px / 1000.0 / 470.0 * 180.0 / math.pi
            dlon = offs[c] * tile_px * m_per_px / 1000.0 / (470.0 * coslat) * 180.0 / math.pi
            lats.append(lat_c + dlat)
            lons.append((lon_c + dlon) % 360.0)
    return np.array(lats), np.array(lons)

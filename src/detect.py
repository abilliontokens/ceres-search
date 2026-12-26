"""Structure detectors D1-D3 for mosaic tiles (plan 3.4).

Usage:
    from detect import D1Bank, d2_score, d3_score, robust_z, thresholds_top_n

D1: DINOv2-small patch tokens (256 per 224 px image), PCA to 64 dims, FAISS IVF bank of
practice patches; patch score = mean distance to the 5 nearest bank patches more than
20 km away (among the 32 nearest); tile score = max patch score.
D2: Canny + probabilistic Hough, right-angle and parallel segment pairs, sun and seam
filters. Only the 300 longest segments of a tile are paired.
D3: scale-normalised Laplacian of Gaussian at sigma 1, 1.5, 2, 3 px; max abs(z).
Scores are z-normalised per 10 degree latitude band with median and 1.4826 x MAD of a
reference table of real tiles.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from scipy import ndimage
from scipy.spatial import cKDTree
from skimage.feature import canny
from skimage.transform import probabilistic_hough_line

from pds import DATA, R_KM

BANK_DIR = DATA / "banks"
DETECTORS = ("d1", "d2", "d3")
MAX_SEGMENTS = 300


def _fill(tile: np.ndarray) -> np.ndarray:
    ok = np.isfinite(tile)
    if ok.all():
        return tile.astype(np.float64)
    return np.where(ok, tile, np.median(tile[ok]) if ok.any() else 0.0).astype(np.float64)


def stretch01(tile: np.ndarray) -> np.ndarray:
    a = _fill(tile)
    lo, hi = np.percentile(a, [1, 99])
    if hi <= lo:
        return np.zeros_like(a)
    return np.clip((a - lo) / (hi - lo), 0, 1)


def _valid(tile: np.ndarray, grow: int) -> np.ndarray:
    ok = np.isfinite(tile)
    return ok if ok.all() else ndimage.binary_erosion(ok, iterations=grow, border_value=1)


# ---------------------------------------------------------------- D3

def d3_score(tile: np.ndarray) -> float:
    a = _fill(tile)
    valid = _valid(tile, 4)
    if valid.sum() < 100:
        return 0.0
    best = 0.0
    for s in (1.0, 1.5, 2.0, 3.0):
        r = ndimage.gaussian_laplace(a, s)[valid] * s * s
        med = np.median(r)
        mad = 1.4826 * np.median(np.abs(r - med))
        if mad > 0:
            best = max(best, float(np.max(np.abs(r - med)) / mad))
    return best
def d3_score(tile: np.ndarray) -> float:
    a = _fill(tile)
    # Flat patches (shadow floor, saturation) would drive the spread of the response to zero.
    valid = _valid(tile, 4) & (ndimage.maximum_filter(a, 5) != ndimage.minimum_filter(a, 5))

def _seam_keep(segs: np.ndarray, length: np.ndarray, img: np.ndarray) -> np.ndarray:
    """False for segments >= 60 px whose two sides differ by > 5% in mean with std < 1%."""
    keep = np.ones(len(segs), bool)
    mean = max(float(img.mean()), 1e-9)
    ts = np.linspace(0.1, 0.9, 25)
    for i in np.flatnonzero(length >= 60):
        x0, y0, x1, y1 = segs[i]
        xs, ys = x0 + (x1 - x0) * ts, y0 + (y1 - y0) * ts
        nx, ny = -(y1 - y0) / length[i], (x1 - x0) / length[i]
        sides = [ndimage.map_coordinates(img, [ys + k * ny, xs + k * nx], order=1, mode="nearest") for k in (4, -4)]
        diff = (sides[0] - sides[1]) / mean
        keep[i] = not (abs(diff.mean()) > 0.05 and diff.std() < 0.01)
    return keep


def _angle_diff(a, b):
    d = np.abs(a - b) % 180.0
    return np.minimum(d, 180.0 - d)


def d2_details(tile: np.ndarray, sun_az: float = 0.0) -> dict:
    """sun_az: compass azimuth of the Sun in the north-up tile."""
    none = {"d2": 0.0, "n_segments": 0, "n_right": 0, "n_parallel": 0}
    valid = _valid(tile, 4)
    if valid.sum() < 1000:
        return none
    img = stretch01(tile)
    edges = canny(img, sigma=1.5, low_threshold=0.80, high_threshold=0.95, use_quantiles=True,
                  mask=None if valid.all() else valid)
    lines = probabilistic_hough_line(edges, threshold=10, line_length=6, line_gap=1, rng=0)
    if not lines:
        return none
    segs = np.array([[*p0, *p1] for p0, p1 in lines], float)  # x0, y0, x1, y1
    length = np.hypot(segs[:, 2] - segs[:, 0], segs[:, 3] - segs[:, 1])
    order = np.argsort(-length, kind="stable")[:MAX_SEGMENTS]
    segs, length = segs[order], length[order]
    keep = _seam_keep(segs, length, _fill(tile))
    segs, length = segs[keep], length[keep]
    n = len(segs)
    if n == 0:
        return none
    ang = np.degrees(np.arctan2(segs[:, 2] - segs[:, 0], segs[:, 1] - segs[:, 3])) % 180.0
    along = _angle_diff(ang, sun_az) <= 10.0
    across = _angle_diff(ang, sun_az + 90.0) <= 10.0
    shadow_pair = (along[:, None] & across[None, :]) | (across[:, None] & along[None, :])
    between = _angle_diff(ang[:, None], ang[None, :])

    ends = segs.reshape(2 * n, 2)  # row 2i, 2i+1 are the ends of segment i
    pairs = cKDTree(ends).query_pairs(2.0, output_type="ndarray") // 2
    pairs = np.unique(np.sort(pairs, axis=1), axis=0)
    pairs = pairs[pairs[:, 0] != pairs[:, 1]]
    i, j = pairs[:, 0], pairs[:, 1]
    n_right = int(np.sum((np.abs(between[i, j] - 90.0) <= 4.0) & ~shadow_pair[i, j]))

    long_ = length >= 8
    cand = (between <= 3.0) & long_[:, None] & long_[None, :] & ~shadow_pair
    i, j = np.nonzero(np.triu(cand, 1))
    a = np.radians(ang[i])
    ux, uy = np.sin(a), -np.cos(a)
    mids = (segs[:, :2] + segs[:, 2:]) / 2.0
    dx, dy = (mids[j] - mids[i]).T
    gap = np.abs(-dx * uy + dy * ux)

    def span(k):
        p0 = segs[k, 0] * ux + segs[k, 1] * uy
        p1 = segs[k, 2] * ux + segs[k, 3] * uy
        return np.minimum(p0, p1), np.maximum(p0, p1)

    (a0, a1), (b0, b1) = span(i), span(j)
    overlap = np.minimum(a1, b1) - np.maximum(a0, b0)
    n_par = int(np.sum((gap >= 2.0) & (gap <= 12.0) & (overlap >= 0.5 * np.minimum(length[i], length[j]))))
    return {"d2": (n_right + n_par) / float(np.sqrt(1 + n)), "n_segments": n, "n_right": n_right, "n_parallel": n_par}


def d2_score(tile: np.ndarray, sun_az: float = 0.0) -> float:
    return d2_details(tile, sun_az)["d2"]


# ---------------------------------------------------------------- D1

def patch_positions(lat_c, lon_c, ground_m, grid_n: int = 16):
    """Lat/lon of the grid_n x grid_n patch centres of north-up square tiles; arrays of shape (tiles, grid_n**2)."""
    lat_c, lon_c, ground_km = (np.atleast_1d(np.asarray(v, float)) for v in (lat_c, lon_c, ground_m))
    ground_km = ground_km / 1000.0
    offs = (np.arange(grid_n) + 0.5) / grid_n - 0.5
    north = -np.repeat(offs, grid_n)[None, :] * ground_km[:, None]
    east = np.tile(offs, grid_n)[None, :] * ground_km[:, None]
    lat = lat_c[:, None] + np.degrees(north / R_KM)
    coslat = np.maximum(np.cos(np.radians(lat_c)), 0.05)[:, None]
    return lat.astype(np.float32), ((lon_c[:, None] + np.degrees(east / (R_KM * coslat))) % 360.0).astype(np.float32)


def _unit_xyz(lat, lon):
    lat, lon = np.radians(lat), np.radians(lon)
    return np.stack([np.cos(lat) * np.cos(lon), np.cos(lat) * np.sin(lon), np.sin(lat)], -1).astype(np.float32)


class D1Bank:
    """DINOv2 patch embedding, PCA and FAISS bank."""

    MEAN = np.array([0.485, 0.456, 0.406], np.float32)[:, None, None]
    STD = np.array([0.229, 0.224, 0.225], np.float32)[:, None, None]

    def __init__(self, threads: int = 8):
        import faiss
        import torch
        from transformers import AutoModel

        torch.set_num_threads(threads)
        faiss.omp_set_num_threads(threads)
        self.torch = torch
        self.model = AutoModel.from_pretrained("facebook/dinov2-small").eval()
        self.pca_mean = self.pca_components = self.index = self.xyz = None

    def embed(self, tiles: list[np.ndarray], batch: int = 32) -> np.ndarray:
        """(n, 256, 384) patch tokens. A list of 2-D tiles of any size; each is resized to 224."""
        out = []
        with self.torch.inference_mode():
            for k in range(0, len(tiles), batch):
                x = np.stack([ndimage.zoom(stretch01(t), 224 / t.shape[0], order=1, grid_mode=True, mode="nearest")
                              for t in tiles[k:k + batch]]).astype(np.float32)
                x = (x[:, None] - self.MEAN) / self.STD
                out.append(self.model(pixel_values=self.torch.from_numpy(x)).last_hidden_state[:, 1:].numpy())
        return np.concatenate(out)

    def fit_pca(self, tokens: np.ndarray, max_fit: int = 500_000, seed: int = 0) -> None:
        flat = tokens.reshape(-1, tokens.shape[-1])
        if len(flat) > max_fit:
            flat = flat[np.random.default_rng(seed).choice(len(flat), max_fit, replace=False)]
        self.pca_mean = flat.mean(axis=0)
        c = flat - self.pca_mean
        _, vecs = np.linalg.eigh((c.T @ c).astype(np.float64))
        self.pca_components = vecs[:, ::-1][:, :64].T.astype(np.float32)

    def project(self, tokens: np.ndarray) -> np.ndarray:
        return ((tokens - self.pca_mean) @ self.pca_components.T).astype(np.float32)

    def build(self, patches: np.ndarray, lats: np.ndarray, lons: np.ndarray) -> None:
        import faiss

        nlist = int(min(4096, max(1, len(patches) // 40)))
        self.index = faiss.IndexIVFFlat(faiss.IndexFlatL2(patches.shape[1]), patches.shape[1], nlist)
        self.index.train(patches)
        self.index.add(patches)
        self.index.nprobe = 16
        self.xyz = _unit_xyz(lats, lons)

    def save(self, name: str) -> None:
        import faiss

        out = BANK_DIR / name
        out.mkdir(parents=True, exist_ok=True)
        faiss.write_index(self.index, str(out / "index.faiss"))
        np.savez(out / "bank.tmp.npz", pca_mean=self.pca_mean, pca_components=self.pca_components, xyz=self.xyz)
        (out / "bank.tmp.npz").replace(out / "bank.npz")

    def load(self, name: str) -> "D1Bank":
        import faiss

        out = BANK_DIR / name
        if not (out / "bank.npz").exists():
            raise SystemExit(f"D1 bank {name} missing; run run_structures.py build-bank first")
        self.index = faiss.read_index(str(out / "index.faiss"))
        self.index.nprobe = 16
        with np.load(out / "bank.npz") as z:
            self.pca_mean, self.pca_components, self.xyz = z["pca_mean"], z["pca_components"], z["xyz"]
        return self

    def scores(self, tiles: list[np.ndarray], lats, lons, ground_m) -> np.ndarray:
        """One D1 score per tile."""
        proj = self.project(self.embed(tiles))
        n, p, dim = proj.shape
        d2, idx = self.index.search(proj.reshape(n * p, dim), 32)
        here = _unit_xyz(*patch_positions(lats, lons, ground_m)).reshape(n * p, 1, 3)
        chord = np.linalg.norm(self.xyz[idx] - here, axis=2)
        far = (chord > 20.0 / R_KM) & (idx >= 0)
        take = far & (np.cumsum(far, axis=1) <= 5)
        dist = np.sqrt(np.maximum(d2, 0))
        count = take.sum(1)
        # no patch beyond 20 km among the 32 nearest: everything alike is local, use the 32nd distance
        patch = np.where(count > 0, (dist * take).sum(1) / np.maximum(count, 1), dist[:, -1])
        return patch.reshape(n, p).max(axis=1)


# ---------------------------------------------------------------- normalisation and cuts

def band_stats(ref: pd.DataFrame, col: str, lats: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Median and 1.4826 x MAD of ref[col] in each latitude's 10 degree band (all of ref if < 20 tiles)."""
    def stats(v):
        med = float(np.median(v))
        return med, 1.4826 * float(np.median(np.abs(v - med)))

    values = ref[col].to_numpy(float)
    ref_band = np.floor(ref["lat_c"].to_numpy(float) / 10.0)
    band = np.floor(np.asarray(lats, float) / 10.0)
    g_med, g_sc = stats(values)
    if g_sc <= 0:
        g_sc = float(values.std()) or 1.0
    med, sc = np.full(len(band), g_med), np.full(len(band), g_sc)
    for b in np.unique(band):
        v = values[ref_band == b]
        if len(v) >= 20:
            m, s = stats(v)
            med[band == b] = m
            sc[band == b] = s if s > 0 else g_sc
    return med, sc


def robust_z(scores: pd.DataFrame, ref: pd.DataFrame | None = None) -> pd.DataFrame:
    ref = scores if ref is None else ref
    out = scores.copy()
    for c in DETECTORS:
        if c in out:
            med, sc = band_stats(ref, c, out["lat_c"].to_numpy())
            out[c + "_z"] = (out[c].to_numpy(float) - med) / sc
    return out


def thresholds_top_n(real: pd.DataFrame, n: int) -> dict:
    """Per detector, the z of the n-th ranked real tile."""
    return {c + "_z": float(np.sort(real[c + "_z"].to_numpy(float))[-min(n, len(real))])
            for c in DETECTORS if c + "_z" in real}

"""Replace the blurred fill in NASA's PIA21925 mosaic (Vinalia Faculae) with real close-up frames.

    python src/vinalia.py [--max-m-px 11] [--workers 4]

PIA21925 fills the gaps between its close-up frames with 35 m per pixel imagery. This script finds
that fill (little fine detail), projects every other close-up clear frame of the area onto the same
map, aligns it to the sharp parts of PIA21925, and copies it into the blurred parts only. Nothing is
sharpened or invented: each replaced pixel comes from one Dawn frame, listed in the source map.

Needs data/vinalia/PIA21925.jpg. Writes data/vinalia/{filled,source}.png and frames.csv.
"""
from __future__ import annotations

import argparse
import shutil
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
from PIL import Image
from scipy import ndimage
from skimage.registration import phase_cross_correlation

from fetch import BASE, download, volume_md5
from frames import index, overlaps
from isis import isis, map_file, offset_on, read_cube, shape_model
from pds import DATA, Grid

Image.MAX_IMAGE_PIXELS = None
OUT = DATA / "vinalia"
PPD = 256.0 * 32.0431542 / 5.0  # PIA21925 matches the DLR mosaic at 5.0 m per pixel
SQUARE_PIX, SQUARE_LATLON = (3152.0, 2530.0), (20.0788, 242.0421)  # measured by template match


def pia_grid(shape) -> Grid:
    la, lo = SQUARE_LATLON
    # Whole numbers keep the lattice simple; the affine fit below removes the remainder.
    return Grid("equ", PPD, 242.0, float(round(SQUARE_PIX[0] + la * PPD)),
                float(round(SQUARE_PIX[1] - (lo - 242.0) * PPD)), shape)


def detail(a: np.ndarray) -> np.ndarray:
    """Fine-scale relative contrast, averaged over about 100 m."""
    f = np.nan_to_num(a)
    d = (f - ndimage.gaussian_filter(f, 1.5)) / np.maximum(ndimage.gaussian_filter(f, 8), 3)
    return np.sqrt(ndimage.gaussian_filter(d * d, 6))


def contrast(a: np.ndarray, sigma: float = 25.0) -> np.ndarray:
    ok = np.isfinite(a) & (a > 0)
    w = ndimage.gaussian_filter(ok.astype(np.float32), sigma)
    s = ndimage.gaussian_filter(np.where(ok, a, 0).astype(np.float32), sigma) / np.maximum(w, 1e-3)
    return np.clip(np.where(ok & (s > 0), a / np.maximum(s, 1e-9) - 1, 0), -1, 1).astype(np.float32)


def fit_affine(img: np.ndarray, ref: np.ndarray, use: np.ndarray, block: int = 384):
    """Affine map from ref coordinates to img coordinates, from block shifts where `use` is true."""
    a, b = contrast(img), contrast(ref)
    h, w = img.shape
    # Coarse shift on a 4x reduced copy first: pointing errors reach tens of pixels at this scale.
    m = use & np.isfinite(img)
    if m.sum() < 40_000:
        return None
    lo = [ndimage.zoom(ndimage.gaussian_filter(np.where(m, x, 0), 2), 0.25, order=1) for x in (b, a)]
    coarse = phase_cross_correlation(*lo, upsample_factor=4, normalization=None)[0] * 4
    pts = []
    for y in range(0, h - block + 1, block // 2):
        for x in range(0, w - block + 1, block // 2):
            sl = np.s_[y : y + block, x : x + block]
            if m[sl].mean() < 0.6:
                continue
            y2, x2 = int(y - coarse[0]), int(x - coarse[1])
            if y2 < 0 or x2 < 0 or y2 + block > h or x2 + block > w:
                continue
            p, q = np.where(m[sl], b[sl], 0), a[y2 : y2 + block, x2 : x2 + block]
            win = np.outer(np.hanning(block), np.hanning(block)).astype(np.float32)
            sh = phase_cross_correlation(p * win, q * win, upsample_factor=10, normalization=None)[0]
            c = np.corrcoef(p[m[sl]], ndimage.shift(q, sh, order=1)[m[sl]])[0, 1]
            if c > 0.45 and np.hypot(*sh) < 40:
                cy, cx = y + block / 2, x + block / 2
                pts.append((cy, cx, cy + (y2 - y) - sh[0], cx + (x2 - x) - sh[1], c))
    if len(pts) < 4:
        return None
    p = np.array(pts)
    A = np.c_[p[:, :2], np.ones(len(p))]
    keep = np.ones(len(p), bool)
    for _ in range(4):
        M = np.linalg.lstsq(A[keep], p[keep, 2:4], rcond=None)[0]
        r = np.hypot(*(A @ M - p[:, 2:4]).T)
        keep = r < max(2.0, 2.5 * np.median(r[keep]))
        if keep.sum() < 4:
            return None
    return M.T, float(np.sqrt(np.mean(r[keep] ** 2))), int(keep.sum()), float(np.median(p[keep, 4]))


def one(row: dict) -> dict:
    rec = {k: row[k] for k in ("product", "m_px", "inc", "emi", "time")}
    work = Path(tempfile.mkdtemp(prefix="vin_", dir=DATA / "tmp"))
    try:
        img = OUT / "raw" / f"{row['product']}.IMG"
        if not img.exists():
            download(f"{BASE}/fc/{row['volume']}/{row['path']}", img, row["md5"])
        pia = np.asarray(Image.open(OUT / "PIA21925.jpg").convert("L")).astype(np.float32)
        g = pia_grid(pia.shape)
        a, c, m = work / "a.cub", work / "c.cub", work / "grid.map"
        isis("dawnfc2isis", from_=img, to=a, cwd=work)
        isis("spiceinit", from_=a, web="true", shape="user", model=shape_model("CE_LAMO_L_OCCATOR_EQU_DTM"),
             cwd=work, tries=5)
        # Only the footprint box, with 1 km to spare for pointing error.
        (y1, y0), (x0, x1) = g.to_pix([row["lat_min"], row["lat_max"]], [row["lon_w"], row["lon_e"]])
        y0, y1 = max(int(y0) - 200, 0), min(int(y1) + 200, g.shape[0])
        x0, x1 = max(int(x0) - 200, 0), min(int(x1) + 200, g.shape[1])
        if y1 - y0 < 400 or x1 - x0 < 400:
            return rec | {"status": "too little overlap"}
        map_file(g, m, (y0, y1, x0, x1))
        isis("cam2map", from_=a, map=m, to=c, pixres="map", defaultrange="map", trim="true", cwd=work)
        arr, info = read_cube(c)
        l0, s0 = offset_on(g, info)
        full = np.full((y1 - y0, x1 - x0), np.nan, np.float32)
        oy, ox = l0 - y0, s0 - x0
        part = arr[0][max(-oy, 0) :, max(-ox, 0) :]
        oy, ox = max(oy, 0), max(ox, 0)
        part = part[: full.shape[0] - oy, : full.shape[1] - ox]
        full[oy : oy + part.shape[0], ox : ox + part.shape[1]] = part
        pia = pia[y0:y1, x0:x1]
        sharp = np.load(OUT / "sharp.npy", mmap_mode="r")[y0:y1, x0:x1]
        got = fit_affine(full, pia, sharp)
        if got is None:
            return rec | {"status": "could not be aligned"}
        M, rms, n, corr = got
        ok = np.isfinite(full)
        v = ndimage.affine_transform(np.where(ok, full, 0), M[:, :2], M[:, 2], order=1, cval=0)
        good = ndimage.affine_transform(ok.astype(np.float32), M[:, :2], M[:, 2], order=1, cval=0) > 0.999
        good = ndimage.binary_erosion(good, iterations=6)
        v[~good] = np.nan
        np.savez_compressed(OUT / "warped" / f"{row['product']}.npz", v=v.astype(np.float32), at=(y0, x0))
        return rec | {"status": "ok", "rms_px": rms, "blocks": n, "corr": corr, "mpix": float(good.sum() / 1e6)}
    except Exception as e:  # recorded per frame and printed at the end
        return rec | {"status": f"error: {type(e).__name__}: {e}"[:300]}
    finally:
        shutil.rmtree(work, ignore_errors=True)


def compose(pia: np.ndarray, blur: np.ndarray, table: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    """Fill the blurred area, sharpest frame first, matching each frame's brightness to the mosaic."""
    out, src = pia.copy(), np.zeros(pia.shape, np.uint8)
    left = blur.copy()
    smooth = ndimage.gaussian_filter(pia, 40)
    for k, r in enumerate(table.itertuples(), 1):
        with np.load(OUT / "warped" / f"{r.product}.npz") as z:
            v, (y, x) = z["v"], z["at"]
        sl = np.s_[y : y + v.shape[0], x : x + v.shape[1]]
        ok = np.isfinite(v)
        here = left[sl] & ok
        if here.sum() < 500:
            continue
        w = ndimage.gaussian_filter(ok.astype(np.float32), 40)
        vs = ndimage.gaussian_filter(np.where(ok, v, 0), 40) / np.maximum(w, 1e-3)
        # The mosaic is not linear in radiance: match on a power law, then on the 200 m local mean.
        q = pia[sl]
        ref = ok & ~blur[sl] & (q > 4) & (q < 250)
        if ref.sum() < 10_000:
            ref = ok & (q > 4) & (q < 250)
        gam, _ = np.polyfit(np.log(v[ref][::50].clip(1e-9)), np.log(q[ref][::50]), 1)
        gam = float(np.clip(gam, 0.4, 2.5))
        t = smooth[sl] * (np.maximum(v, 0) / np.maximum(vs, 1e-9)) ** gam
        # Feather over about 8 px so the seam does not look like an edge.
        a = np.clip(ndimage.distance_transform_edt(left[sl]) / 8.0, 0, 1) * np.clip(
            ndimage.distance_transform_edt(ok) / 8.0, 0, 1)
        out[sl][here] = ((1 - a) * out[sl] + a * np.nan_to_num(t))[here]
        src[sl][here] = k
        left[sl] &= ~here
    return np.clip(out, 0, 255), src


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-m-px", type=float, default=11.0)
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    for d in (OUT / "raw", OUT / "warped", DATA / "tmp"):
        d.mkdir(parents=True, exist_ok=True)
    pia = np.asarray(Image.open(OUT / "PIA21925.jpg").convert("L")).astype(np.float32)
    g = pia_grid(pia.shape)
    d = detail(pia)
    # The border is LAMO fill everywhere, so it sets what "no fine detail" looks like.
    edge = np.concatenate([d[200:900, 200:5500].ravel(), d[-900:-200, 200:5500].ravel()])
    cut = 2.0 * np.median(edge)
    sharp = ndimage.binary_opening(d > cut, iterations=6)
    np.save(OUT / "sharp.npy", sharp)
    la1, lo0 = g.to_latlon(0, 0)
    la0, lo1 = g.to_latlon(g.shape[0], g.shape[1])
    df = index()
    df = df[overlaps(df, (float(la0), float(la1), float(lo0), float(lo1))) & (df["m_px"] <= a.max_m_px)
            & (df["filter"] == 1)].drop_duplicates("product").sort_values("m_px")
    sums = {v: volume_md5(f"fc/{v}") for v in df["volume"].unique()}
    df["md5"] = [sums[v].get(p, "") for v, p in zip(df["volume"], df["path"])]
    print("detail cut", cut, "sharp share", sharp.mean(), "frames", len(df), flush=True)
    shape_model("CE_LAMO_L_OCCATOR_EQU_DTM")
    with ProcessPoolExecutor(a.workers) as ex:
        t = pd.DataFrame(ex.map(one, df.to_dict("records")))
    t.to_csv(OUT / "frames.csv", index=False)
    print(t.drop(columns=["time"]).to_string())
    good = t[(t["status"] == "ok") & (t["rms_px"] < 3.0)].reset_index(drop=True)
    # Blurred = no fine detail in the mosaic although an aligned close-up frame covers the spot.
    blur = ndimage.binary_dilation(~sharp, iterations=10)
    out, src = compose(pia, blur, good)
    Image.fromarray(out.astype(np.uint8)).save(OUT / "filled.png")
    Image.fromarray(src).save(OUT / "source.png")
    good[["product", "m_px"]].to_csv(OUT / "source_key.csv", index_label="zero_based_rank")
    print("blurred share", blur.mean(), "replaced share of it", (src > 0).sum() / blur.sum())


if __name__ == "__main__":
    main()

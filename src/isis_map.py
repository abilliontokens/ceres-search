"""Project Framing Camera frames onto a regional DLR grid and co-register them to the DLR mosaic.

    python src/isis_map.py --area ahuna|haulani|occator [--workers 4] [--only PRODUCT]

Per frame: dawnfc2isis -> spiceinit (web SPICE, DLR DTM as shape) -> phocube -> cam2map.
Output data/proj/<area>/<product>.npz: arr float32 [6, h, w] = radiance, phase, emission, incidence,
local emission, local incidence; line0, samp0 on the DLR grid; shift (registration, applied);
residual_px; corr. data/proj/<area>/index.csv has one row per frame with a status.
"""
from __future__ import annotations

import argparse
import shutil
import tempfile
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import ndimage
from skimage.registration import phase_cross_correlation

from diskguard import ensure_room, wait_for_memory
from frames import select_all
from isis import isis, map_file, offset_on, read_cube, shape_model
from pds import DATA, read_map

REGION = {"ahuna": "AHUNAMONS", "haulani": "HAULANI", "occator": "OCCATOR", "ikapati": "IKAPATI"}
BANDS = ("dn", "phase", "emission", "incidence", "local_emission", "local_incidence")
MAX_SHIFT = 12.0


def project(img: Path, area: str, work: Path, crop: tuple[int, int, int, int] | None = None):
    """Frame -> (bands array, line0, samp0) on the area's DLR grid, before registration.

    crop = (line0, line1, samp0, samp1) limits the output to a window of the grid."""
    name = f"CE_LAMO_L_{REGION[area]}_EQU"
    grid = read_map(DATA / "maps" / f"{name}_DTM.IMG").grid
    dem = shape_model(f"{name}_DTM")
    a, b, c, m = work / "a.cub", work / "b.cub", work / "c.cub", work / "grid.map"
    isis("dawnfc2isis", from_=img, to=a, cwd=work)
    isis("spiceinit", from_=a, web="true", shape="user", model=dem, cwd=work, tries=5)
    isis("phocube", from_=a, to=b, dn="true", phase="true", emission="true", incidence="true",
         localemission="true", localincidence="true", latitude="false", longitude="false", cwd=work)
    map_file(grid, m, bounds=True)
    isis("cam2map", from_=b, map=m, to=c, pixres="map", defaultrange="map", trim="true", cwd=work)
    arr, info = read_cube(c)
    l0, s0 = offset_on(grid, info)
    ok = np.isfinite(arr[0])
    if not ok.any():
        return None
    ys, xs = np.where(ok.any(1))[0], np.where(ok.any(0))[0]
    y0, y1, x0, x1 = ys[0], ys[-1] + 1, xs[0], xs[-1] + 1
    if crop:
        y0, y1 = max(y0, crop[0] - l0), min(y1, crop[1] - l0)
        x0, x1 = max(x0, crop[2] - s0), min(x1, crop[3] - s0)
        if y1 <= y0 or x1 <= x0:
            return None
    return arr[:, y0:y1, x0:x1], l0 + int(y0), s0 + int(x0)


def highpass(a: np.ndarray, sigma: float) -> np.ndarray:
    """Local contrast: (a - smooth) / smooth, zero where a is missing."""
    ok = np.isfinite(a)
    w = ndimage.gaussian_filter(ok.astype(np.float32), sigma)
    s = ndimage.gaussian_filter(np.where(ok, a, 0), sigma) / np.maximum(w, 1e-3)
    return np.where(ok & (s > 0), (a - s) / np.where(s > 0, s, 1), 0).astype(np.float32)


def register(dn: np.ndarray, ref: np.ndarray, scale: float) -> tuple[np.ndarray, float, float]:
    """Shift that puts dn onto ref, the residual after applying it, and the correlation.

    scale = frame pixel size / grid pixel size; the reference is blurred to the frame's sharpness."""
    ref = ndimage.gaussian_filter(np.where(np.isfinite(ref), ref, np.nanmedian(ref)), 0.5 * scale) \
        if scale > 1.2 else ref
    sig = 8.0 * max(1.0, scale)
    both = np.isfinite(dn) & np.isfinite(ref)
    a, b = highpass(np.where(both, dn, np.nan), sig), highpass(np.where(both, ref, np.nan), sig)
    lim = np.percentile(np.abs(b[both]), 99) if both.any() else 1
    a, b = np.clip(a, -lim * 1.5, lim * 1.5), np.clip(b, -lim * 1.5, lim * 1.5)
    total = np.zeros(2)
    resid = np.inf
    cur = a
    for _ in range(3):
        sh = phase_cross_correlation(b, cur, upsample_factor=10, normalization=None)[0]
        resid = float(np.hypot(*sh))
        if resid < 0.15:
            break
        total += sh
        cur = ndimage.shift(a, total, order=1)
    core = ndimage.binary_erosion(both, iterations=16)
    corr = float(np.corrcoef(cur[core], b[core])[0, 1]) if core.sum() > 1000 else np.nan
    return total, resid, corr


def one(row: dict, area: str) -> dict:
    wait_for_memory()
    out = DATA / "proj" / area / f"{row['product']}.npz"
    rec = {k: row[k] for k in ("product", "volume", "time", "filter", "m_px", "inc", "emi", "pha")}
    work = Path(tempfile.mkdtemp(prefix="cs_", dir=DATA / "tmp"))
    try:
        crop = None
        ref_map = read_map(DATA / "maps" / f"CE_LAMO_L_{REGION[area]}_EQU_CLR.IMG")
        if area == "occator":
            from frames import occator_box
            la0, la1, lo0, lo1 = occator_box()
            (l1, l0), (s0, s1) = (ref_map.grid.to_pix([la0, la1], [lo0, lo1])[i].astype(int) for i in (0, 1))
            crop = (l0, l1, s0, s1)
        got = project(DATA / "fc" / f"{row['product']}.IMG", area, work, crop)
        if got is None:
            return rec | {"status": "no overlap with the grid"}
        arr, l0, s0 = got
        ref = ref_map.window(l0, l0 + arr.shape[1], s0, s0 + arr.shape[2])
        if (np.isfinite(arr[0]) & np.isfinite(ref)).sum() < 4096:
            return rec | {"status": "overlap under 4096 px"}
        sh, resid, corr = register(arr[0], ref, row["m_px"] / ref_map.grid.m_per_px)
        rec |= {"dl": sh[0], "ds": sh[1], "residual_px": resid, "corr": corr, "line0": l0, "samp0": s0,
                "h": arr.shape[1], "w": arr.shape[2]}
        if np.hypot(*sh) > MAX_SHIFT:
            return rec | {"status": f"shift over {MAX_SHIFT:g} px"}
        ok = np.isfinite(arr[0])
        moved = np.stack([ndimage.shift(np.where(np.isfinite(x), x, 0), sh, order=1, cval=0) for x in arr])
        good = ndimage.shift(ok.astype(np.float32), sh, order=1, cval=0) > 0.999
        moved[:, ~good] = np.nan
        out.parent.mkdir(parents=True, exist_ok=True)
        tmp = out.with_suffix(".tmp.npz")
        # Angles need 0.01 degree at most; float16 keeps the archive small.
        np.savez_compressed(tmp, dn=moved[0].astype(np.float32), ang=moved[1:].astype(np.float16),
                            line0=l0, samp0=s0, shift=sh, residual_px=resid, corr=corr)
        tmp.replace(out)
        return rec | {"status": "ok" if resid <= 1.0 else "residual over 1 px"}
    except Exception as e:  # recorded per frame; the caller reports the count
        return rec | {"status": f"error: {type(e).__name__}: {e}"[:300]}
    finally:
        shutil.rmtree(work, ignore_errors=True)


def load(area: str, product: str) -> dict:
    with np.load(DATA / "proj" / area / f"{product}.npz") as z:
        d = {k: z[k] for k in z.files}
    d |= dict(zip(BANDS[1:], d.pop("ang").astype(np.float32)))
    return d


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--area", required=True, choices=["ahuna", "haulani", "occator"])
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--only")
    a = ap.parse_args()
    df = select_all()
    df = df[df["area"] == a.area]
    if a.only:
        df = df[df["product"] == a.only]
    (DATA / "tmp").mkdir(parents=True, exist_ok=True)
    (DATA / "proj" / a.area).mkdir(parents=True, exist_ok=True)
    idx = DATA / "proj" / a.area / "index.csv"
    done = pd.read_csv(idx).to_dict("records") if idx.exists() else []
    done = [d for d in done if not str(d["status"]).startswith("error") and d["product"] not in {a.only}]
    seen = {d["product"] for d in done}
    todo = [r for r in df.to_dict("records") if r["product"] not in seen]
    shape_model(f"CE_LAMO_L_{REGION[a.area]}_EQU_DTM")
    ensure_room(len(todo) * 12_000_000)
    with ProcessPoolExecutor(a.workers) as ex:
        futs = [ex.submit(one, r, a.area) for r in todo]
        for k, f in enumerate(as_completed(futs), 1):
            done.append(f.result())
            if k % 25 == 0 or k == len(futs):
                pd.DataFrame(done).to_csv(idx, index=False)
                print(k, "/", len(futs), flush=True)
    out = pd.DataFrame(done)
    print(out[["product", "status", "dl", "ds", "residual_px", "corr"]].to_string() if a.only
          else out["status"].str.slice(0, 60).value_counts().to_string())


if __name__ == "__main__":
    main()

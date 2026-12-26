"""Project Framing Camera frames onto a regional DLR grid and co-register them to the DLR mosaic.

    python src/isis_map.py --area ahuna|haulani|occator|occatorbox [--workers 4] [--only PRODUCT]

Per frame: dawnfc2isis -> spiceinit (web SPICE, DLR DTM as shape) -> cam2map.
Output data/proj/<area>/<product>.npz: dn (radiance, rounded to 12 significant bits, under 0.025%
error against about 1% pixel noise), line0, samp0 on the DLR grid; shift (registration, applied);
residual_px (what the same correlation still finds after the shift: a convergence check, not an
accuracy); corr. load() adds phase, emission, incidence, local emission and local incidence,
recomputed with geometry.py from the frame's index row. data/proj/<area>/index.csv has one row per
frame with a status.
"""
from __future__ import annotations

import argparse
import shutil
import tempfile
import zipfile
from concurrent.futures import ProcessPoolExecutor, as_completed
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import ndimage
from skimage.registration import phase_cross_correlation

from diskguard import ensure_room, wait_for_memory
from frames import index as geom_index, occator_box, select_all
from geometry import angles, region_surface
from isis import IsisError, isis, map_file, offset_on, read_cube, shape_model
from pds import DATA, read_map

REGION = {"ahuna": "AHUNAMONS", "haulani": "HAULANI", "occator": "OCCATOR", "occatorbox": "OCCATOR",
          "ikapati": "IKAPATI"}
BANDS = ("dn", "phase", "emission", "incidence", "local_emission", "local_incidence")
MAX_SHIFT = 25.0  # grid px (800 m): XMO6 and XMO7 pointing is off by a steady 0.4 to 0.6 km
MIN_CORR = 0.4  # over all four areas every real match has 0.47 or more, every false one under 0.1


def project(img: Path, area: str, work: Path, window: tuple[int, int, int, int]):
    """Frame -> (radiance array, line0, samp0) on the area's DLR grid, before registration.

    window = (line0, line1, samp0, samp1) limits the output."""
    name = f"CE_LAMO_L_{REGION[area]}_EQU"
    grid = read_map(DATA / "maps" / f"{name}_DTM.IMG").grid
    a, c, m = work / "a.cub", work / "c.cub", work / "grid.map"
    isis("dawnfc2isis", from_=img, to=a, cwd=work)
    map_file(grid, m, window)

    def run(dem: Path) -> None:
        isis("spiceinit", from_=a, web="true", shape="user", model=dem, cwd=work, tries=5)
        isis("cam2map", from_=a, map=m, to=c, pixres="map", defaultrange="map", trim="true", cwd=work)

    try:
        run(shape_model(f"{name}_DTM"))
    except IsisError as e:
        # A frame whose centre lies off the regional DEM (it only clips the grid) makes cam2map fail.
        if "non-Null special pixel" not in str(e):
            raise
        run(shape_model("CE_HAMO_G_00N_180E_EQU_DTM"))
    arr, info = read_cube(c)
    l0, s0 = offset_on(grid, info)
    ok = np.isfinite(arr[0])
    if not ok.any():
        return None
    ys, xs = np.where(ok.any(1))[0], np.where(ok.any(0))[0]
    y0, y1, x0, x1 = ys[0], ys[-1] + 1, xs[0], xs[-1] + 1
    return arr[0, y0:y1, x0:x1], l0 + int(y0), s0 + int(x0)


def footprint_window(row: dict, area: str, grid) -> tuple[int, int, int, int] | None:
    """The frame's footprint box (plus 2 km) cut to the grid, or to the 1-degree box for the Occator square."""
    pad = 0.25
    la0, la1 = row["lat_min"] - pad, row["lat_max"] + pad
    west, width = row["lon_w"] - pad, (row["lon_e"] - row["lon_w"]) % 360.0 + 2 * pad
    if area == "occator":
        box = occator_box()
        la0, la1 = max(la0, box[0]), min(la1, box[1])
    l1, l0 = grid.to_pix([la0, la1], [grid.lon0] * 2)[0]
    s0 = grid.samp0 + ((west - grid.lon0 + 180.0) % 360.0 - 180.0) * grid.ppd
    s1 = s0 + width * grid.ppd
    lo, hi = 0, grid.shape[1]
    if area == "occator":
        lo, hi = grid.to_pix([box[0]] * 2, [box[2], box[3]])[1]
    w = max(int(l0), 0), min(int(l1), grid.shape[0]), max(int(s0), int(lo)), min(int(s1), int(hi))
    return w if w[1] - w[0] >= 32 and w[3] - w[2] >= 32 else None


def highpass(a: np.ndarray, sigma: float) -> np.ndarray:
    """Local contrast: (a - smooth) / smooth, zero where a is missing."""
    ok = np.isfinite(a)
    w = ndimage.gaussian_filter(ok.astype(np.float32), sigma)
    s = ndimage.gaussian_filter(np.where(ok, a, 0), sigma) / np.maximum(w, 1e-3)
    return np.where(ok & (s > 0), (a - s) / np.where(s > 0, s, 1), 0).astype(np.float32)


def block_mean(a: np.ndarray, f: int) -> np.ndarray:
    """f x f block average; a block with under half its pixels valid becomes NaN."""
    h, w = a.shape[0] // f * f, a.shape[1] // f * f
    b = a[:h, :w].reshape(h // f, f, w // f, f)
    ok = np.isfinite(b)
    n = ok.sum((1, 3), dtype=np.int32)
    total = np.where(ok, b, 0).sum((1, 3), dtype=np.float32)
    return np.where(n * 2 >= f * f, total / np.maximum(n, 1), np.nan).astype(np.float32)


def register(dn: np.ndarray, ref: np.ndarray, scale: float) -> tuple[np.ndarray, float, float]:
    """Shift that puts dn onto ref, the residual after applying it, and the correlation.

    scale = frame pixel size / grid pixel size; the reference is blurred to the frame's sharpness.
    Coarse frames are correlated on f x f block means (f = min(int(scale), 4)) to bound memory;
    shift and residual are returned in grid pixels."""
    f = max(1, min(int(scale), 4))
    if f > 1:
        dn, ref = block_mean(dn, f), block_mean(ref, f)
        scale /= f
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
    core = ndimage.binary_erosion(both, iterations=max(4, 16 // f))
    corr = float(np.corrcoef(cur[core], b[core])[0, 1]) if core.sum() > 1000 // f else np.nan
    return total * f, resid * f, corr


def verdict(shift, resid: float, corr: float) -> str:
    """"ok", or why a registration is not accepted. A match must be good, not only near."""
    if not corr >= MIN_CORR:
        return f"no match (correlation under {MIN_CORR:g})"
    if np.hypot(*shift) > MAX_SHIFT:
        return f"shift over {MAX_SHIFT:g} px"
    return "ok" if resid <= 1.0 else "residual over 1 px"


def one(row: dict, area: str) -> dict:
    wait_for_memory()
    out = DATA / "proj" / area / f"{row['product']}.npz"
    rec = {k: row[k] for k in ("product", "volume", "time", "filter", "m_px", "inc", "emi", "pha")}
    work = Path(tempfile.mkdtemp(prefix="cs_", dir=DATA / "tmp"))
    try:
        ref_map = read_map(DATA / "maps" / f"CE_LAMO_L_{REGION[area]}_EQU_CLR.IMG")
        window = footprint_window(row, area, ref_map.grid)
        if window is None:
            return rec | {"status": "no overlap with the grid"}
        got = project(DATA / "fc" / f"{row['product']}.IMG", area, work, window)
        if got is None:
            return rec | {"status": "no overlap with the grid"}
        dn, l0, s0 = got
        ref = ref_map.window(l0, l0 + dn.shape[0], s0, s0 + dn.shape[1])
        if (np.isfinite(dn) & np.isfinite(ref)).sum() < 4096:
            return rec | {"status": "overlap under 4096 px"}
        sh, resid, corr = register(dn, ref, row["m_px"] / ref_map.grid.m_per_px)
        rec |= {"dl": sh[0], "ds": sh[1], "residual_px": resid, "corr": corr, "line0": l0, "samp0": s0,
                "h": dn.shape[0], "w": dn.shape[1]}
        status = verdict(sh, resid, corr)
        if status not in ("ok", "residual over 1 px"):
            return rec | {"status": status}
        ok = np.isfinite(dn)
        moved = ndimage.shift(np.where(ok, dn, 0), sh, order=1, cval=0)
        good = ndimage.shift(ok.astype(np.float32), sh, order=1, cval=0) > 0.999
        moved[~good] = np.nan
        out.parent.mkdir(parents=True, exist_ok=True)
        save(out, moved, line0=l0, samp0=s0, shift=sh, residual_px=resid, corr=corr)
        return rec | {"status": status}
    except Exception as e:  # recorded per frame; the caller reports the count
        return rec | {"status": f"error: {type(e).__name__}: {e}"[:300]}
    finally:
        shutil.rmtree(work, ignore_errors=True)


def save(out: Path, dn: np.ndarray, **meta) -> None:
    """Atomic npz with dn rounded to 11 mantissa bits (zero low bits deflate well) at the fastest level."""
    rounded = ((dn.astype(np.float32, copy=False).view(np.uint32) + 0x800) & 0xFFFFF000).view(np.float32)
    tmp = out.with_suffix(".tmp.npz")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=1) as z:
        for name, value in {"dn": rounded, **meta}.items():
            with z.open(f"{name}.npy", "w", force_zip64=True) as f:
                np.lib.format.write_array(f, np.asanyarray(value), allow_pickle=False)
    tmp.replace(out)


@lru_cache(1)
def frame_rows() -> pd.DataFrame:
    return geom_index().drop_duplicates("product").set_index("product")


def frame_angles(area: str, row, line0: int, samp0: int, shape: tuple[int, int]) -> dict[str, np.ndarray]:
    """The five angle bands of a window, in strips so that a full grid needs only a few hundred MB extra."""
    out = {k: np.empty(shape, np.float32) for k in BANDS[1:]}
    for y in range(0, shape[0], 512):
        y1 = min(y + 512, shape[0])
        part = angles(*region_surface(f"CE_LAMO_L_{REGION[area]}_EQU_DTM", line0 + y, line0 + y1, samp0,
                                      samp0 + shape[1]), row)
        for k in out:
            out[k][y:y1] = part[k]
    return out


def load(area: str, product: str, with_angles: bool = True) -> dict:
    with np.load(DATA / "proj" / area / f"{product}.npz") as z:
        d = {k: z[k] for k in z.files if k != "ang"}
    if with_angles:
        d |= frame_angles(area, frame_rows().loc[product], int(d["line0"]), int(d["samp0"]), d["dn"].shape)
    return d


def recheck(row: dict, area: str) -> dict | None:
    """Judge a finished row by the current rule: None if the frame now passes but was never saved (redo it);
    a frame that no longer passes loses its file."""
    if not np.isfinite(float(row.get("corr", np.nan))) and "shift" not in str(row["status"]):
        return row
    out = DATA / "proj" / area / f"{row['product']}.npz"
    row = row | {"status": verdict((row["dl"], row["ds"]), row["residual_px"], row["corr"])}
    if row["status"] in ("ok", "residual over 1 px"):
        return row if out.exists() else None
    out.unlink(missing_ok=True)
    return row


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--area", required=True, choices=["ahuna", "haulani", "occator", "occatorbox"])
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
    done = [d for d in (recheck(d, a.area) for d in done) if d]
    seen = {d["product"] for d in done}
    todo = [r for r in df.to_dict("records") if r["product"] not in seen]
    shape_model(f"CE_LAMO_L_{REGION[a.area]}_EQU_DTM")
    ensure_room(len(todo) * 12_000_000)
    with ProcessPoolExecutor(a.workers) as ex:
        futs = [ex.submit(one, r, a.area) for r in todo]
        for k, f in enumerate(as_completed(futs), 1):
            done.append(f.result())
            tmp = idx.with_suffix(".tmp")
            pd.DataFrame(done).to_csv(tmp, index=False)
            tmp.replace(idx)
            if k % 25 == 0 or k == len(futs):
                print(k, "/", len(futs), flush=True)
    out = pd.DataFrame(done)
    print(out[out["product"] == a.only].T.to_string() if a.only
          else out["status"].str.slice(0, 60).value_counts().to_string())


if __name__ == "__main__":
    main()

"""Night-side lights: find point sources in Framing Camera frames beyond the terminator (plan 3.8).

Work is in raw detector geometry. ISIS gives every pixel its latitude, longitude, incidence and emission
(phocube on the 470 km ellipsoid). Night pixels have incidence > 100 deg and emission < 80 deg and lie at
least 20 px from the limb. A source is a local maximum at least 5 sigma above the 9 x 9 median whose
Gaussian FWHM is 0.8 to 3.0 px and whose centre holds at most 70% of the 3 x 3 sum (sharper is a cosmic
ray). Pixels that exceed 5 sigma at the same detector position in 3 or more practice frames are hot and are
dropped. Fake lamps of in-band power P (W into 2 pi sr) measure the recall.

Usage (on the server):
    python src/lights.py run                 # practice frames: process, then report
    python src/lights.py run --open-main     # all other night frames (after the freeze), then report
    python src/lights.py report [--open-main]
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import tempfile
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor, as_completed
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import ndimage
from scipy.optimize import least_squares
from scipy.special import erf

from diskguard import wait_for_memory
from fetch import BASE, download, volume_md5
from frames import AHUNA_LATLON, AREAS, REGION_KM, hash_mod, occator_box, select_night
from isis import isis, read_cube
from pds import DATA, ROOT, gc_km, read_label

POWERS = [1, 3, 10, 30, 100, 300, 1000, 3000, 10000]  # W in band
MIN_INC, MAX_EMI, LIMB_PX = 100.0, 80.0, 20
NSIGMA, FWHM_PX, MAX_CENTRE = 5.0, (0.8, 3.0), 0.70
PSF_SIGMA = 0.6
# Colour filter FWHM in nm (Sierks et al. 2011). F1 (clear) radiance is already band-integrated.
BAND_NM = {2: 43.0, 3: 44.0, 4: 45.0, 5: 86.0, 6: 36.0, 7: 42.0, 8: 40.0}
HOT_MIN_FRAMES = 3
MAX_CAND, MAX_EXC = 3000, 5000
MIN_NIGHT_PX = 200
OUT = DATA / "lights"


def background(img: np.ndarray) -> np.ndarray:
    return ndimage.median_filter(img, 9, mode="nearest")


def noise(resid: np.ndarray, mask: np.ndarray) -> float:
    r = resid[mask]
    return float(1.4826 * np.median(np.abs(r - np.median(r))))


def fit_fwhm(cut: np.ndarray) -> float:
    """FWHM in px of a circular Gaussian fitted to a background-subtracted 7 x 7 cut-out."""
    y, x = np.mgrid[-3:4, -3:4].astype(float)
    peak = float(cut[3, 3])

    def res(p):
        a, x0, y0, s = p
        return (a * np.exp(-((x - x0) ** 2 + (y - y0) ** 2) / (2 * s * s)) - cut).ravel() / peak

    fit = least_squares(res, [peak, 0.0, 0.0, 0.8], bounds=([0, -1, -1, 0.15], [np.inf, 1, 1, 6]), max_nfev=60)
    return float(2.3548 * fit.x[3])


def source_at(img: np.ndarray, bg: np.ndarray, line: int, samp: int) -> tuple[float, float, float] | None:
    """(centre fraction, FWHM, 3 x 3 flux) of the peak at (line, samp) if it passes the source rules."""
    if not (3 <= line < img.shape[0] - 3 and 3 <= samp < img.shape[1] - 3):
        return None
    cut = img[line - 3 : line + 4, samp - 3 : samp + 4].astype(float) - float(bg[line, samp])
    total = cut[2:5, 2:5].sum()
    if total <= 0 or cut[3, 3] / total > MAX_CENTRE:
        return None
    fwhm = fit_fwhm(cut)
    if not FWHM_PX[0] <= fwhm <= FWHM_PX[1]:
        return None
    return float(cut[3, 3] / total), fwhm, float(total)


def detect(img: np.ndarray, mask: np.ndarray, sigma: float, bg: np.ndarray | None = None) -> list[dict]:
    """All sources in the masked part of the image."""
    bg = background(img) if bg is None else bg
    resid = img - bg
    peaks = mask & (resid >= NSIGMA * sigma) & (ndimage.maximum_filter(resid, 3) == resid)
    ll, ss = np.nonzero(peaks)
    order = np.argsort(resid[ll, ss])[::-1][:MAX_CAND]
    out = []
    for line, samp in zip(ll[order], ss[order]):
        if (hit := source_at(img, bg, int(line), int(samp))) is not None:
            frac, fwhm, flux = hit
            out.append({"line": int(line), "samp": int(samp), "z": float(resid[line, samp] / sigma),
                        "frac": frac, "fwhm": fwhm, "flux3": flux})
    return out


def psf(shape: tuple[int, int], y: float, x: float) -> np.ndarray:
    """Pixel-integrated Gaussian of unit total around (y, x), coordinates relative to the pixel centres."""
    def axis(n, c):
        e = erf((np.arange(n + 1) - 0.5 - c) / (PSF_SIGMA * np.sqrt(2)))
        return 0.5 * np.diff(e)

    return np.outer(axis(shape[0], y), axis(shape[1], x)).astype(np.float32)


def lamp_radiance(power_w: float, res_m: float, filt: int) -> float:
    """Radiance a pixel holding the whole lamp gains. Intensity P/(2 pi) over the pixel's area seen face on
    (surface area times cos(emission)); colour filters are per nm."""
    return power_w / (2 * np.pi) / res_m**2 / BAND_NM.get(filt, 1.0)


def inject(img, mask, res, sigma, filt, rng, n: int) -> list[dict]:
    """Recall of n fakes per power: the lamp is added to a crop of the frame and searched for there."""
    ok = ndimage.binary_erosion(mask, iterations=4)
    ok[:16], ok[-16:], ok[:, :16], ok[:, -16:] = False, False, False, False
    ll, ss = np.nonzero(ok)
    out = []
    if not len(ll):
        return out
    for power in POWERS:
        for i in rng.choice(len(ll), size=min(n, len(ll)), replace=False):
            line, samp = int(ll[i]), int(ss[i])
            crop = img[line - 15 : line + 16, samp - 15 : samp + 16].copy()
            dy, dx = rng.uniform(-0.5, 0.5, 2)
            crop += lamp_radiance(power, float(res[line, samp]), filt) * psf(crop.shape, 15 + dy, 15 + dx)
            near = np.zeros(crop.shape, bool)
            near[13:18, 13:18] = True
            out.append({"power": power, "found": bool(detect(crop, near, sigma)), "line": line, "samp": samp,
                        "res": float(res[line, samp])})
    return out


def blind_mask(lat: np.ndarray, lon: np.ndarray) -> np.ndarray:
    """Pixels of the Ahuna region, the Ahuna box and the Occator box (closed until the freeze)."""
    closed = gc_km(lat, lon, *AHUNA_LATLON) <= REGION_KM
    for box in (AREAS["ahuna"], occator_box()):
        if box is not None:
            closed |= (lat >= box[0]) & (lat <= box[1]) & ((lon - box[2]) % 360.0 <= box[3] - box[2])
    return closed


def geometry(img: Path, work: Path) -> tuple[np.ndarray, dict[str, np.ndarray]]:
    """(radiance, {emission, incidence, lat, lon, res}) in detector order."""
    a, p = work / "a.cub", work / "p.cub"
    isis("dawnfc2isis", from_=img, to=a, cwd=work)
    isis("spiceinit", from_=a, web="true", shape="ellipsoid", cwd=work, tries=5)
    isis("phocube", from_=a, to=p, phase="false", emission="true", incidence="true", latitude="true",
         longitude="true", pixelresolution="true", cwd=work)
    names = re.search(r"Name\s*=\s*\(([^)]*)\)", isis("catlab", from_=p)).group(1)
    keys = {"Emission Angle": "emi", "Incidence Angle": "inc", "Latitude": "lat", "Longitude": "lon",
            "Pixel Resolution": "res"}
    bands, _ = read_cube(p)
    geo = {keys[n.strip().strip('"')]: b for n, b in zip(names.split(","), bands)}
    return read_cube(a)[0][0], geo


def process(row: dict, practice: bool) -> dict:
    wait_for_memory()
    raw = DATA / "fc" / f"{row['product']}.IMG"
    out = OUT / ("practice" if practice else "main") / f"{row['product']}.json"
    rec = {k: row[k] for k in ("product", "volume", "time", "filter")}
    work = Path(tempfile.mkdtemp(prefix="cs_", dir=DATA / "tmp"))
    try:
        exposure = float(getattr(v := read_label(raw)["EXPOSURE_DURATION"], "value", v))
        img, g = geometry(raw, work)
        on = np.isfinite(g["inc"])
        mask = on & (g["inc"] > MIN_INC) & (g["emi"] < MAX_EMI) & np.isfinite(img)
        if not on.all():
            mask &= ndimage.distance_transform_edt(on) >= LIMB_PX
        if practice:
            mask &= ~blind_mask(g["lat"], g["lon"])
        rec |= {"exposure_ms": exposure, "n_night": int(mask.sum())}
        if mask.sum() < MIN_NIGHT_PX:
            rec["status"] = "no night pixels"
        else:
            img = np.where(np.isfinite(img), img, np.nanmedian(img)).astype(np.float32)
            bg = background(img)
            sigma = noise(img - bg, mask)
            if not sigma > 0:
                rec["status"] = "zero noise"
            else:
                res = g["res"]
                rec |= {"status": "ok", "sigma": sigma, "res_m": float(np.median(res[mask]))}
                exc = np.flatnonzero((mask & (img - bg >= NSIGMA * sigma)).ravel())
                rec["exceed"] = exc[:MAX_EXC].tolist()
                rec["n_exceed"] = int(len(exc))
                sources = detect(img, mask, sigma, bg)
                for s in sources:
                    at = s["line"], s["samp"]
                    s |= {k: float(g[k][at]) for k in ("lat", "lon", "inc", "emi", "res")}
                    # in-band power of a lamp with this 3 x 3 flux (the PSF puts 97.5% of it there)
                    s["power_w"] = s["flux3"] / 0.975 / lamp_radiance(1.0, s["res"], int(row["filter"]))
                rec["sources"] = sources
                rng = np.random.default_rng(hash_mod(row["product"], 2**32))
                rec["fakes"] = inject(img, mask, res, sigma, int(row["filter"]), rng, 10 if practice else 1)
    except Exception as e:  # recorded per frame; the report counts them and a rerun retries
        rec["status"] = f"error: {type(e).__name__}: {e}"[:300]
    finally:
        shutil.rmtree(work, ignore_errors=True)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".tmp")
    tmp.write_text(json.dumps(rec))
    tmp.replace(out)
    return {"product": row["product"], "status": rec["status"]}


def night(open_main: bool) -> pd.DataFrame:
    df = select_night()
    return df[df["practice"] != open_main].reset_index(drop=True)


def kept_frames() -> set[str]:
    mf = DATA / "manifests" / "frames.csv"
    return set(pd.read_csv(mf)["path"]) if mf.exists() else set()


def done(path: Path) -> bool:
    return path.exists() and not json.loads(path.read_text())["status"].startswith("error")


def run(open_main: bool, workers: int, batch: int) -> None:
    df = night(open_main)
    where = OUT / ("main" if open_main else "practice")
    todo = [r for r in df.to_dict("records") if not done(where / f"{r['product']}.json")]
    print(f"{len(df)} frames, {len(todo)} to do", flush=True)
    keep = kept_frames()
    (DATA / "tmp").mkdir(exist_ok=True)

    def get(r):
        vol = f"fc/{r['volume']}"
        try:
            download(f"{BASE}/{vol}/{r['path']}", DATA / "fc" / f"{r['product']}.IMG", volume_md5(vol).get(r["path"], ""))
        except Exception as e:  # process() then records the missing file
            print("download", r["product"], e, flush=True)

    for k in range(0, len(todo), batch):
        part = todo[k : k + batch]
        for vol in {r["volume"] for r in part}:
            volume_md5(f"fc/{vol}")
        with ThreadPoolExecutor(8) as ex:
            list(ex.map(get, [r for r in part if not (DATA / "fc" / f"{r['product']}.IMG").exists()]))
        with ProcessPoolExecutor(workers) as ex:
            jobs = [ex.submit(process, r, not open_main) for r in part]
            for n, j in enumerate(as_completed(jobs), 1):
                rec = j.result()
                if rec["status"].startswith("error"):
                    print(rec["product"], rec["status"], flush=True)
                if n % 50 == 0 or n == len(part):
                    print(f"{k + n}/{len(todo)}", flush=True)
        for r in part:
            if f"fc/{r['product']}.IMG" not in keep:
                (DATA / "fc" / f"{r['product']}.IMG").unlink(missing_ok=True)


def load_records(kind: str) -> list[dict]:
    return [json.loads(p.read_text()) for p in sorted((OUT / kind).glob("*.json"))]


def hot_pixels(records: list[dict]) -> dict[str, set[int]]:
    """{camera: flat detector indices above 5 sigma in HOT_MIN_FRAMES or more frames}."""
    hot = {}
    for cam in ("FC1", "FC2"):
        idx = [i for r in records if r["product"].startswith(cam) for i in r.get("exceed", [])]
        u, n = np.unique(np.array(idx, int), return_counts=True)
        hot[cam] = set(u[n >= HOT_MIN_FRAMES].tolist())
    return hot


def near_hot(line: int, samp: int, hot: set[int], width: int) -> bool:
    return any((line + i) * width + samp + j in hot for i in (-1, 0, 1) for j in (-1, 0, 1))


def classes(r: dict) -> dict[str, str]:
    res = ["<50", "50-150", "150-400", ">400"][int(np.searchsorted([50, 150, 400], r["res_m"]))]
    exp = ["<100", "100-1000", ">1000"][int(np.searchsorted([100, 1000], r["exposure_ms"]))]
    return {"filter": "clear" if int(r["filter"]) == 1 else "colour", "m_px": res, "exposure_ms": exp}


def report(open_main: bool) -> dict:
    kind = "main" if open_main else "practice"
    records = load_records(kind)
    practice = load_records("practice") if open_main else records
    hot = hot_pixels(practice)
    ok = [r for r in records if r["status"] == "ok"]
    cands, fakes, n_hot = [], [], 0
    for r in ok:
        cam = r["product"][:3]
        for s in r["sources"]:
            if near_hot(s["line"], s["samp"], hot[cam], 1024):
                n_hot += 1
            else:
                cands.append({"product": r["product"], "time": r["time"], "filter": r["filter"],
                              "exposure_ms": r["exposure_ms"], **s})
        cl = classes(r)
        for f in r["fakes"]:
            found = f["found"] and not near_hot(f["line"], f["samp"], hot[cam], 1024)
            fakes.append({**cl, "power": f["power"], "found": found})
    OUT.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(cands).to_csv(OUT / f"candidates_{kind}.csv", index=False)
    f = pd.DataFrame(fakes)
    per_frame = np.array([sum(c["product"] == r["product"] for c in cands) for r in ok])
    out = {
        "set": kind,
        "frames": len(records),
        "status": pd.Series([r["status"].split(":")[0] for r in records]).value_counts().to_dict(),
        "night_pixels": int(sum(r["n_night"] for r in ok)),
        "hot_pixels": {k: len(v) for k, v in hot.items()},
        "sources_dropped_hot": n_hot,
        "sources": len(cands),
        "frames_with_a_source": int((per_frame > 0).sum()),
        "sources_per_frame_mean": float(per_frame.mean()) if len(ok) else None,
        "sources_per_frame_median": float(np.median(per_frame)) if len(ok) else None,
        "recall": f.groupby("power")["found"].mean().round(3).to_dict(),
        "n_fakes_per_power": int((f["power"] == POWERS[0]).sum()),
        "recall_by_class": {
            key: {str(c): {"frames": int(sum(classes(r)[key] == c for r in ok)),
                           **g.groupby("power")["found"].mean().round(3).to_dict()}
                  for c, g in f.groupby(key)}
            for key in ("filter", "m_px", "exposure_ms")},
    }
    path = ROOT / "results" / kind / "lights.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description="Night-side point sources (plan 3.8)")
    ap.add_argument("cmd", choices=["run", "report"])
    ap.add_argument("--open-main", action="store_true", help="work on the main sample (only after the freeze)")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--batch", type=int, default=500)
    a = ap.parse_args()
    if a.cmd == "run":
        run(a.open_main, a.workers, a.batch)
    report(a.open_main)


if __name__ == "__main__":
    main()

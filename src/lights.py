"""Night-side lights: find point sources in Framing Camera frames beyond the terminator (plan 3.8).

Work is in raw detector geometry. ISIS gives every pixel its latitude, longitude, incidence and emission
(phocube on the 470 km ellipsoid). Night pixels have incidence > 100 deg and emission < 80 deg and lie at
least 20 px from the limb. A source is a local maximum at least 5 sigma above the 9 x 9 median whose
Gaussian FWHM is 0.8 to 3.0 px and whose centre holds at most 70% of the 3 x 3 sum (sharper is a cosmic
ray). Long night exposures are smeared by the spacecraft's motion: the smear over the exposure is measured
from the pointing one exposure later, and when it reaches 2 px a lamp must instead be a matched-filter peak
whose light runs along the whole smear track (a compact spot there is a cosmic ray). Pixels that exceed 5 sigma at the same detector position in 3 or more practice frames are hot and are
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
from datetime import datetime, timedelta
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor, as_completed
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import ndimage, signal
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
# Filter FWHM in nm (Sierks et al. 2011; calibration table for F1). The L1B values are per nm for every filter:
# the label says W m-2 sr-1 for F1, but its dayside and night values only make sense per nm (as F2 to F8 do).
BAND_NM = {1: 371.0, 2: 43.0, 3: 44.0, 4: 45.0, 5: 86.0, 6: 36.0, 7: 42.0, 8: 40.0}
SMEAR_MIN_PX = 2.0
MAX_GROUND_KM_S = 0.35  # faster than any Ceres orbit phase moves over the ground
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


def track_kernel(smear: tuple[float, float]) -> np.ndarray:
    """PSF drawn along the smear track (dline, dsamp), unit total."""
    half = int(np.ceil(max(abs(smear[0]), abs(smear[1])) / 2)) + 3
    n = 2 * half + 1
    steps = np.linspace(-0.5, 0.5, int(4 * np.hypot(*smear)) + 1)
    return sum(psf((n, n), half + t * smear[0], half + t * smear[1]) for t in steps) / len(steps)


def along_track(resid: np.ndarray, line: int, samp: int, smear, sigma: float) -> bool:
    """True when the light runs along the whole track and stands out against parallel lines 3 px to each side."""
    length = np.hypot(*smear)
    u = np.array(smear) / length
    t = np.linspace(-0.5, 0.5, int(np.ceil(length)) + 1) * length

    def sample(offset):
        yx = [line + t * u[0] + offset * u[1], samp + t * u[1] - offset * u[0]]
        return ndimage.map_coordinates(resid, yx, order=1, mode="nearest")

    on = sample(0.0)
    parts = np.array_split(on, 4 if length >= 4 else 2)
    mean = on.mean()
    return bool(mean > 0 and all(p.mean() > 0.3 * mean for p in parts) and np.sort(on)[:-2].mean() > 0.4 * mean
                and max(sample(3.0).mean(), sample(-3.0).mean()) < 0.5 * mean)


def detect_streaks(resid: np.ndarray, mask: np.ndarray, sigma: float, smear) -> list[dict]:
    k = track_kernel(smear)
    norm = float((k**2).sum())
    z = (signal.fftconvolve(resid, k[::-1, ::-1], mode="same") / (sigma * np.sqrt(norm))).astype(np.float32)
    peaks = mask & (z >= NSIGMA) & (ndimage.maximum_filter(z, 5) == z)
    ll, ss = np.nonzero(peaks)
    order = np.argsort(z[ll, ss])[::-1][:MAX_CAND]
    out = []
    for line, samp in zip(ll[order].tolist(), ss[order].tolist()):
        if along_track(resid, line, samp, smear, sigma):
            # matched-filter estimate of the total flux
            out.append({"line": line, "samp": samp, "z": float(z[line, samp]),
                        "flux": float(z[line, samp] * sigma / np.sqrt(norm))})
    return out


def detect(img: np.ndarray, mask: np.ndarray, sigma: float, bg: np.ndarray | None = None,
           smear: tuple[float, float] = (0.0, 0.0)) -> list[dict]:
    """All sources in the masked part of the image. smear = (dline, dsamp) over the exposure in px."""
    bg = background(img) if bg is None else bg
    resid = img - bg
    if np.hypot(*smear) >= SMEAR_MIN_PX:
        return detect_streaks(resid, mask, sigma, smear)
    peaks = mask & (resid >= NSIGMA * sigma) & (ndimage.maximum_filter(resid, 3) == resid)
    ll, ss = np.nonzero(peaks)
    order = np.argsort(resid[ll, ss])[::-1][:MAX_CAND]
    out = []
    for line, samp in zip(ll[order], ss[order]):
        if (hit := source_at(img, bg, int(line), int(samp))) is not None:
            frac, fwhm, flux = hit
            # the PSF puts 97.5% of a source's flux in the 3 x 3
            out.append({"line": int(line), "samp": int(samp), "z": float(resid[line, samp] / sigma),
                        "flux": flux / 0.975, "frac": frac, "fwhm": fwhm})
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


def inject(img, mask, res, sigma, filt, rng, n: int, smear=(0.0, 0.0)) -> list[dict]:
    """Recall of n fakes per power: the lamp is added to a crop of the frame and searched for there."""
    half = 15 + int(np.ceil(np.hypot(*smear) / 2))
    streak = np.hypot(*smear) >= SMEAR_MIN_PX
    track = track_kernel(smear) if streak else None
    ok = ndimage.binary_erosion(mask, iterations=4)
    ok[: half + 1], ok[-half - 1 :], ok[:, : half + 1], ok[:, -half - 1 :] = False, False, False, False
    ll, ss = np.nonzero(ok)
    out = []
    if not len(ll):
        return out
    for power in POWERS:
        for i in rng.choice(len(ll), size=min(n, len(ll)), replace=False):
            line, samp = int(ll[i]), int(ss[i])
            crop = img[line - half : line + half + 1, samp - half : samp + half + 1].copy()
            dy, dx = rng.uniform(-0.5, 0.5, 2)
            if streak:
                shape = ndimage.shift(np.pad(track, half - len(track) // 2), (dy, dx), order=1)
            else:
                shape = psf(crop.shape, half + dy, half + dx)
            crop += lamp_radiance(power, float(res[line, samp]), filt) * shape
            near = np.zeros(crop.shape, bool)
            near[half - 3 : half + 4, half - 3 : half + 4] = True
            out.append({"power": power, "found": bool(detect(crop, near, sigma, smear=smear)), "line": line,
                        "samp": samp, "res": float(res[line, samp])})
    return out


def blind_mask(lat: np.ndarray, lon: np.ndarray) -> np.ndarray:
    """Pixels of the Ahuna region, the Ahuna box and the Occator box (closed until the freeze)."""
    closed = gc_km(lat, lon, *AHUNA_LATLON) <= REGION_KM
    for box in (AREAS["ahuna"], occator_box()):
        if box is not None:
            closed |= (lat >= box[0]) & (lat <= box[1]) & ((lon - box[2]) % 360.0 <= box[3] - box[2])
    return closed


def campt(cube: Path, work: Path, **where) -> dict[str, float]:
    text = isis("campt", from_=cube, cwd=work, **where)
    return {k: float(m[1]) for k in ("Sample", "Line", "PlanetocentricLatitude", "PositiveEast360Longitude")
            if (m := re.search(rf"\b{k}\s*=\s*([-\d.]+)", text))}


def measure_smear(cube: Path, work: Path, exposure_s: float, on: np.ndarray) -> tuple[float, float]:
    """(dline, dsamp) a fixed ground point moves during the exposure: the frame's pointing is evaluated again
    a whole number of seconds later and a ground point from mid-frame is located in it."""
    ll, ss = np.nonzero(on)
    mid = np.argmin((ll - ll.mean()) ** 2 + (ss - ss.mean()) ** 2)
    line, samp = int(ll[mid]) + 1, int(ss[mid]) + 1
    here = campt(cube, work, sample=samp, line=line)
    dt = max(1, round(exposure_s))
    later = work / "later.cub"
    shutil.copy(cube, later)
    lab = isis("catlab", from_=cube)
    sec, tick = re.search(r"SpacecraftClockStartCount\s*=\s*(\d+):(\d+)", lab).groups()
    start = datetime.strptime(re.search(r"\bStartTime\s*=\s*(\S+)", lab)[1], "%Y-%jT%H:%M:%S.%f")
    for key, value in (("SpacecraftClockStartCount", f"{int(sec) + dt}:{tick}"),
                       ("StartTime", (start + timedelta(seconds=dt)).strftime("%Y-%jT%H:%M:%S.%f")[:-3])):
        isis("editlab", from_=later, options="modkey", grpname="Instrument", keyword=key, value=value, cwd=work)
    isis("spiceinit", from_=later, web="true", shape="ellipsoid", cwd=work, tries=5)
    there = campt(later, work, type="ground", latitude=here["PlanetocentricLatitude"],
                  longitude=here["PositiveEast360Longitude"])
    return (there["Line"] - line) * exposure_s / dt, (there["Sample"] - samp) * exposure_s / dt


def geometry(img: Path, work: Path) -> tuple[np.ndarray, dict[str, np.ndarray]]:
    """(radiance, {emission, incidence, lat, lon, res}) in detector order. Leaves work/a.cub spiceinit'ed."""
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
                smear = (0.0, 0.0)
                if exposure / 1000 * MAX_GROUND_KM_S * 1000 / rec["res_m"] >= SMEAR_MIN_PX:
                    smear = measure_smear(work / "a.cub", work, exposure / 1000, on)
                rec["smear_px"] = [round(float(v), 2) for v in smear]
                exc = np.flatnonzero((mask & (img - bg >= NSIGMA * sigma)).ravel())
                rec["exceed"] = exc[:MAX_EXC].tolist()
                rec["n_exceed"] = int(len(exc))
                sources = detect(img, mask, sigma, bg, smear)
                for s in sources:
                    at = s["line"], s["samp"]
                    s |= {k: float(g[k][at]) for k in ("lat", "lon", "inc", "emi", "res")}
                    s["power_w"] = s["flux"] / lamp_radiance(1.0, s["res"], int(row["filter"]))
                rec["sources"] = sources
                rng = np.random.default_rng(hash_mod(row["product"], 2**32))
                rec["fakes"] = inject(img, mask, res, sigma, int(row["filter"]), rng, 10 if practice else 1, smear)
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
    smear = ["<2", "2-10", ">10"][int(np.searchsorted([2, 10], np.hypot(*r["smear_px"])))]
    return {"filter": "clear" if int(r["filter"]) == 1 else "colour", "m_px": res, "exposure_ms": exp,
            "smear_px": smear}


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
            for key in ("filter", "m_px", "exposure_ms", "smear_px")},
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

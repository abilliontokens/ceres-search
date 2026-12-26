"""Daytime hot spots in VIR infrared cubes (plan 3.9).

Per cube: ISIS geometry (dawnvir2isis, spiceinit with local Dawn kernels and the HAMO DTM, phocube),
median radiance of the bands from 4.90 to 5.00 um, brightness temperature for emissivity 0.9, and a small file per cube in
data/vir/geo/. The report fits T_b = a + b cos(local incidence)^(1/4) per cube (incidence <= 70 deg),
takes the residual dT, and flags 2 or more touching pixels above the 99.99th percentile of the practice
residuals or one pixel above the 99.999th. Fake hot spots of temperature T_hot filling a fraction f of a
pixel give the recall against hot area.

Usage (on the server):
    python src/vir_heat.py run                 # practice cubes (Haulani, Ikapati boxes), then report
    python src/vir_heat.py run --open-main     # all IR cubes (after the freeze), then report
    python src/vir_heat.py report [--open-main]
"""
from __future__ import annotations

import argparse
import fcntl
import json
import re
import shutil
import subprocess
import tempfile
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import ndimage

from diskguard import wait_for_memory
from limits import limit
from fetch import BASE, download, volume_md5
from frames import AREAS, overlaps
from isis import ENV, ISISDATA, IsisError, isis, read_cube, shape_model
from lights import blind_mask, cluster_limit
from pds import DATA, ROOT, read_geom_index, read_label

VOLUMES = {"DWNCHVIR_I1B": "HAMO", "DWNCLVIR_I1B": "LAMO", "DWNC6VIR_I1B": "XMO6", "DWNC7VIR_I1B": "XMO7"}
PRACTICE_BOXES = ("haulani", "ikapati")
WINDOW_UM = (4.90, 5.00)
EMISSIVITY = 0.9
MAX_INC = 70.0
HOT_K = [300, 400, 600, 1000]
FILL = [1e-6, 3e-6, 1e-5, 3e-5, 1e-4, 3e-4, 1e-3, 3e-3, 1e-2, 3e-2, 1e-1]
H, C, KB = 6.62607015e-34, 2.99792458e8, 1.380649e-23
T_SUN, R_SUN_AU = 5772.0, 6.957e8 / 1.495978707e11
AU_KM = 1.495978707e8
VIR = DATA / "vir"
SHAPE = "CE_HAMO_G_00N_180E_EQU_DTM"


def planck(wl_um, t):
    """Spectral radiance of a black body, W m-2 sr-1 um-1."""
    wl = np.asarray(wl_um, float) * 1e-6
    return 2 * H * C**2 / wl**5 / np.expm1(H * C / (wl * KB * np.asarray(t, float))) * 1e-6


class Band:
    """Mean black-body radiance over a set of wavelengths, and its inverse."""

    def __init__(self, wl_um: np.ndarray):
        self.t = np.arange(60.0, 1500.5, 0.5)
        self.b = planck(wl_um[:, None], self.t).mean(0)

    def radiance(self, t):
        return np.interp(t, self.t, self.b)

    def temperature(self, radiance, emissivity: float = EMISSIVITY):
        """Brightness temperature in K; NaN where the radiance is not positive."""
        x = np.asarray(radiance, float) / emissivity
        with np.errstate(divide="ignore", invalid="ignore"):
            t = np.interp(np.log(x), np.log(self.b), self.t)
        return np.where(x > 0, t, np.nan)

    def with_hot_spot(self, radiance, t_b, t_hot: float, fill: float):
        """Pixel radiance when a fraction `fill` of it is at t_hot instead of t_b."""
        return radiance + fill * EMISSIVITY * (self.radiance(t_hot) - self.radiance(t_b))


def reflected(wl_um, sun_au: float, cos_inc, reflectance: float):
    """Sunlight reflected by a flat Lambert surface, W m-2 sr-1 um-1, with a 5772 K black body as the Sun."""
    return reflectance * planck(wl_um, T_SUN) * R_SUN_AU**2 / sun_au**2 * cos_inc


def fit_residual(t: np.ndarray, cos_inc: np.ndarray) -> tuple[np.ndarray, float, float]:
    """dT from a robust fit T = a + b cos(inc)^(1/4) (5 rounds of 3-sigma clipping)."""
    x = np.stack([np.ones_like(t), cos_inc**0.25], 1)
    use = np.ones(len(t), bool)
    for _ in range(5):
        coef = np.linalg.lstsq(x[use], t[use], rcond=None)[0]
        d = t - x @ coef
        use = np.abs(d - np.median(d)) < 3 * 1.4826 * np.median(np.abs(d - np.median(d))) + 1e-9
    return d, float(coef[0]), float(coef[1])


def flag(dt: np.ndarray, lo: float, hi: float) -> np.ndarray:
    """Pixels in a group of 2 or more touching pixels above lo, or above hi alone. NaN never flags."""
    over = np.nan_to_num(dt, nan=-np.inf) > lo
    lab, n = ndimage.label(over, structure=np.ones((3, 3)))
    size = np.bincount(lab.ravel(), minlength=n + 1)
    return over & ((size[lab] >= 2) | (np.nan_to_num(dt, nan=-np.inf) > hi))


# --- geometry ---------------------------------------------------------------------------------


def rclone(remote: str, dest: Path, include: str) -> None:
    subprocess.run([ENV / "bin/rclone", "--config", ENV / "etc/isis/rclone.conf", "copy", remote, str(dest),
                    "--include", include], check=True, capture_output=True, text=True)


def fetch_kernel(rel: str, pattern: str) -> None:
    """Copy kernels matching pattern from $ISISDATA/<rel> on the USGS store (one process at a time)."""
    mission, sub = rel.split("/", 1)
    remote = f"{mission}:{sub}" if mission == "base" else f"{mission}_usgs:{sub}"
    ISISDATA.mkdir(exist_ok=True)
    with open(ISISDATA / ".cs_fetch.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        rclone(remote, ISISDATA / rel, pattern)


def prepare_kernels() -> None:
    """The kernel database files and small kernels that spiceinit reads before it knows what it needs."""
    for rel, pattern in (("dawn/kernels/ck", "*.db"), ("dawn/kernels/ck", "*.conf"), ("dawn/kernels/ck", "dawn_vir_zero.bc"),
                         ("dawn/kernels/spk", "*.db"), ("dawn/kernels/tspk", "*"), ("base/dems", "kernels.*.db")):
        fetch_kernel(rel, pattern)


def spiceinit(cube: Path, model: Path, work: Path) -> None:
    """spiceinit with local kernels, fetching each one it reports as missing."""
    log = work / "print.prt"
    for _ in range(12):
        log.unlink(missing_ok=True)
        try:
            isis("spiceinit", from_=cube, shape="user", model=model, cwd=work)
            return
        except IsisError:
            text = re.sub(r"\s*\n\s*", " ", re.sub(r"-\s*\n\s*", "", log.read_text("latin-1")))
            if m := re.search(rf"Spice file does not exist \[{re.escape(str(ISISDATA))}/([^\]]+)/([^/\]]+)\]", text):
                fetch_kernel(m[1], m[2])
            elif m := re.search(rf"matching \[([^\]]+)\] in \[{re.escape(str(ISISDATA))}/([^\]]+)\]", text):
                fetch_kernel(m[2], m[1])
            else:
                raise
    raise IsisError("spiceinit: still missing kernels after 12 rounds")


# --- per cube ---------------------------------------------------------------------------------


def cube_list(volume: str) -> pd.DataFrame:
    """IR science cubes of a volume with their footprint boxes."""
    tab = VIR / "index" / f"{volume}.TAB"
    if not tab.exists():
        download(f"{BASE}/vir/{volume}/INDEX/GEOM_INDEX.TAB", tab)
    df = read_geom_index(tab, volume)
    df = df[df["product"].str.fullmatch(r"VIR_IR_1B_1_\d+_\d+")].drop_duplicates("product")
    # The index's west/east limits are not consistently ordered: take the arc that holds the centre.
    w, e, c = df["lon_w"] % 360, df["lon_e"] % 360, df["lon_c"] % 360
    swap = (c - w) % 360 > (e - w) % 360
    df = df.assign(lon_w=np.where(swap, e, w), lon_e=np.where(swap, w, e))
    return df.reset_index(drop=True)


def select(open_main: bool) -> pd.DataFrame:
    """Practice cubes (over the Haulani or Ikapati box, not the Ahuna box) before the freeze; every IR cube after
    it, with the practice ones labelled."""
    df = pd.concat([cube_list(v) for v in VOLUMES], ignore_index=True)
    hit = overlaps(df, AREAS[PRACTICE_BOXES[0]]) | overlaps(df, AREAS[PRACTICE_BOXES[1]])
    df["practice"] = hit & ~overlaps(df, AREAS["ahuna"])
    if not open_main:
        df = df[df["practice"]]
    return df.reset_index(drop=True)


def read_qube(label: Path, data: Path) -> tuple[np.ndarray, np.ndarray, float]:
    """(radiance [line, sample, band] with NaN for special values, wavelengths in um, Sun distance in AU)."""
    lab = read_label(label)
    q = lab["QUBE"]
    bands, samples, lines = (int(v) for v in q["CORE_ITEMS"])
    cube = np.fromfile(data, ">f4").reshape(lines, samples, bands).astype(np.float32)
    cube[~(cube > -30000)] = np.nan
    wl = np.array([float(getattr(v, "value", v)) for v in q["BAND_BIN"]["BAND_BIN_CENTER"]])
    d = lab["SPACECRAFT_SOLAR_DISTANCE"]
    return cube, wl, float(getattr(d, "value", d)) / AU_KM


def saturated(data: Path, shape: tuple[int, int, int], window: np.ndarray) -> np.ndarray:
    """[line, sample] True where a band of the window holds the label's saturation code -32767. Such a pixel has
    no radiance, so the hot-spot rule can never flag it; the report lists the daytime ones on their own."""
    raw = np.memmap(data, ">f4", "r").reshape(shape)
    return (raw[..., window] == -32767).any(-1)


def fetch_cube(row: dict, work: Path) -> Path:
    vol = f"vir/{row['volume']}"
    sums = volume_md5(vol)
    rel = row["file"].strip().lstrip("/")
    folder, name = rel.rsplit("/", 1)
    stem = name.removesuffix(".LBL")
    base, v = stem.rsplit("_", 1)
    for n in (f"{stem}.LBL", f"{stem}.QUB", f"{base}_HK_{v}.LBL", f"{base}_HK_{v}.TAB"):
        download(f"{BASE}/{vol}/{folder}/{n}", work / n, sums.get(f"{folder}/{n}", ""))
    # dawnvir2isis looks for the housekeeping under the level 1A name.
    for ext in ("LBL", "TAB"):
        (work / f"{stem.replace('_1B_', '_1A_')}_HK.{ext}").symlink_to(f"{base}_HK_{v}.{ext}")
    return work / f"{stem}.LBL"


def process(row: dict, model: Path) -> dict:
    wait_for_memory()
    out = VIR / "geo" / f"{row['product']}.npz"
    work = Path(tempfile.mkdtemp(prefix="cs_vir_", dir=DATA / "tmp"))
    try:
        label = fetch_cube(row, work)
        cube, wl, sun_au = read_qube(label, label.with_suffix(".QUB"))
        v, p = work / "v.cub", work / "p.cub"
        isis("dawnvir2isis", from_=label, to=v, cwd=work)
        spiceinit(v, model, work)
        isis("phocube", from_=f"{v}+1", to=p, phase="false", emission="true", incidence="false",
             localincidence="true", latitude="true", longitude="true", pixelresolution="true", cwd=work)
        names = re.search(r"Name\s*=\s*\(([^)]*)\)", isis("catlab", from_=p)).group(1)
        keys = {"Emission Angle": "emi", "Local Incidence Angle": "inc", "Latitude": "lat", "Longitude": "lon",
                "Pixel Resolution": "res"}
        bands, _ = read_cube(p)
        g = {keys[n.strip().strip('"')]: b for n, b in zip(names.split(","), bands)}
        if g["inc"].shape != cube.shape[:2]:
            raise ValueError(f"geometry {g['inc'].shape} does not match the cube {cube.shape[:2]}")
        window = (wl >= WINDOW_UM[0]) & (wl <= WINDOW_UM[1])
        good = np.isfinite(cube[..., window]).sum(-1)
        # The median, not the mean: single detector elements spike (sample 108 reads 20 times high at 4.965 um).
        rad = np.where(good >= window.sum() // 2 + 1, np.nanmedian(cube[..., window], -1), np.nan)
        # Reflectance from 1.9 to 2.1 um, where heat adds nothing, gives the sunlight share near 5 um.
        ref_wl = wl[(wl >= 1.9) & (wl <= 2.1)]
        ref = np.nanmean(cube[..., (wl >= 1.9) & (wl <= 2.1)], -1)
        cosi = np.cos(np.radians(g["inc"]))
        day = (g["inc"] < 60) & (ref > 0)
        share = np.nan
        if day.sum() > 100:
            r = float(np.median(ref[day] / reflected(ref_wl[:, None], sun_au, cosi[day], 1.0).mean(0)))
            refl5 = reflected(wl[window][:, None], sun_au, cosi[day], r).mean(0)
            share = float(np.nanmedian(refl5 / rad[day]))
        out.parent.mkdir(parents=True, exist_ok=True)
        tmp = out.with_suffix(".tmp.npz")
        np.savez_compressed(tmp, rad=rad.astype(np.float32), wl=wl[window], share=share,
                            sat=saturated(label.with_suffix(".QUB"), cube.shape, window),
                            **{k: a.astype(np.float32) for k, a in g.items()})
        tmp.replace(out)
        return {"product": row["product"], "status": "ok"}
    except Exception as e:  # recorded per cube; the report counts them and a rerun retries
        return {"product": row["product"], "status": f"error: {type(e).__name__}: {e}"[:400]}
    finally:
        shutil.rmtree(work, ignore_errors=True)


def run(open_main: bool, workers: int) -> None:
    df = select(open_main)
    todo = [r for r in df.to_dict("records") if not (VIR / "geo" / f"{r['product']}.npz").exists()]
    print(f"{len(df)} cubes, {len(todo)} to do", flush=True)
    (DATA / "tmp").mkdir(exist_ok=True)
    errors = {}
    if todo:
        prepare_kernels()
        model = shape_model(SHAPE)
        for vol in {r["volume"] for r in todo}:
            volume_md5(f"vir/{vol}")
        with ProcessPoolExecutor(workers) as ex:
            jobs = [ex.submit(process, r, model) for r in todo]
            for n, j in enumerate(as_completed(jobs), 1):
                rec = j.result()
                if rec["status"] != "ok":
                    errors[rec["product"]] = rec["status"]
                    print(rec["product"], rec["status"], flush=True)
                if n % 20 == 0 or n == len(todo):
                    print(f"{n}/{len(todo)}", flush=True)
    (VIR / f"errors_{'main' if open_main else 'practice'}.json").write_text(json.dumps(errors, indent=1))


# --- report -----------------------------------------------------------------------------------


def residuals(row: dict, practice: bool) -> dict | None:
    path = VIR / "geo" / f"{row['product']}.npz"
    if not path.exists():
        return None
    with np.load(path) as z:
        d = {k: z[k] for k in z.files}
    day = (d["inc"] <= MAX_INC) & np.isfinite(d["lat"])
    if practice:
        day &= ~blind_mask(d["lat"], d["lon"])
    use = day & np.isfinite(d["rad"]) & (d["rad"] > 0)
    if use.sum() < 200:
        return None
    band = Band(d["wl"])
    t = np.where(use, band.temperature(d["rad"]), np.nan)
    dt = np.full(t.shape, np.nan)
    dt[use], a, b = fit_residual(t[use], np.cos(np.radians(d["inc"][use])))
    return d | {"use": use, "day": day, "sat": d.get("sat", np.zeros(use.shape, bool)), "t": t, "dt": dt,
                "a": a, "b": b, "band": band, "phase": VOLUMES[row["volume"]], "product": row["product"],
                "time": row.get("time", "")}


def recall(c: dict, lo: float, hi: float) -> np.ndarray:
    """Found fraction [T_hot, fill] when the fake sits in each usable pixel in turn."""
    use = c["use"]
    near = ndimage.maximum_filter(np.nan_to_num(c["dt"], nan=-np.inf), footprint=np.array(
        [[1, 1, 1], [1, 0, 1], [1, 1, 1]]), mode="constant", cval=-np.inf)[use] > lo
    model = c["t"][use] - c["dt"][use]
    out = np.zeros((len(HOT_K), len(FILL)))
    for i, t_hot in enumerate(HOT_K):
        for j, fill in enumerate(FILL):
            rad = c["band"].with_hot_spot(c["rad"][use], c["t"][use], t_hot, fill)
            dt = c["band"].temperature(rad) - model
            out[i, j] = np.mean((dt > hi) | ((dt > lo) & near))
    return out


def fake_dt(c: dict, t_hot: float, fill: float) -> tuple[np.ndarray, np.ndarray]:
    """(dt, near) when a fake hot spot sits in each usable pixel in turn; near: a neighbour is above lo."""
    use = c["use"]
    model = c["t"][use] - c["dt"][use]
    rad = c["band"].with_hot_spot(c["rad"][use], c["t"][use], t_hot, fill)
    return c["band"].temperature(rad) - model, None


def tier_a_heat(cubes: list[dict], lo: float, hi: float) -> dict:
    """Hot spots reaching Tier A (>= 2 cubes of different dates at the same ground point, within 2 VIR px),
    among ground points covered by >= 2 cubes of different dates. Ground points are sampled usable pixels;
    a point found in several cubes is one trial. Chance repeats come from shifting the flagged spots."""
    from scipy.spatial import cKDTree

    near_cube = []
    pts = []  # (cube index, usable-pixel index, lat, lon, res_m, date)
    date_of = {}
    for ci, c in enumerate(cubes):
        near_cube.append(ndimage.maximum_filter(np.nan_to_num(c["dt"], nan=-np.inf), footprint=np.array(
            [[1, 1, 1], [1, 0, 1], [1, 1, 1]]), mode="constant", cval=-np.inf)[c["use"]] > lo)
        idx = np.flatnonzero(c["use"].ravel())[::97]
        for k in idx:
            i, j = np.unravel_index(k, c["lat"].shape)
            pts.append((ci, k, float(c["lat"][i, j]), float(c["lon"][i, j]), float(c["res"][i, j])))
    u = np.c_[np.cos(np.radians([p[2] for p in pts])) * np.cos(np.radians([p[3] for p in pts])),
              np.cos(np.radians([p[2] for p in pts])) * np.sin(np.radians([p[3] for p in pts])),
              np.sin(np.radians([p[2] for p in pts]))]
    # cluster sampled pixels from different cubes within 2 x the coarser pixel (the Tier A match radius);
    # a cube contributes at most one pixel to a point, so one hot spot cannot chain a ground point together
    cluster_of = np.full(len(pts), -1)
    reps, rep_cube = [], []
    for i, p in enumerate(pts):
        hit = -1
        for ci_, (ru, rres) in enumerate(reps):
            if p[0] in rep_cube[ci_]:
                continue
            if 470.0 * np.arccos(np.clip(u[i] @ ru, -1, 1)) <= 2.0 * max(p[4], rres) / 1000.0:
                hit = ci_
                break
        if hit < 0:
            reps.append((u[i], p[4])); rep_cube.append({p[0]})
            hit = len(reps) - 1
        else:
            rep_cube[hit].add(p[0])
        cluster_of[i] = hit
    dates = [str(c.get("time", ""))[:10] for c in cubes]
    covered = {}
    for r in range(len(reps)):
        mem = np.flatnonzero(cluster_of == r)
        if len(mem) >= 2 and len({dates[pts[i][0]] for i in mem}) >= 2:
            covered[r] = mem
    if not covered:
        return {"covered_points": 0, "by_phase": {}}
    area = float(np.median(np.concatenate(
        [c["res"][c["use"]] ** 2 / np.cos(np.radians(c["emi"][c["use"]])) for c in cubes])))
    found_dt = {}
    for ci, c in enumerate(cubes):
        use_idx = np.flatnonzero(c["use"].ravel())
        pos = {int(u): n for n, u in enumerate(use_idx)}
        hits = [i for i in range(len(pts)) if pts[i][0] == ci and cluster_of[i] in covered]
        if not hits:
            continue
        for ti, t_hot in enumerate(HOT_K):
            for fj, fill in enumerate(FILL):
                dt, _ = fake_dt(c, t_hot, fill)
                det = (dt > hi) | ((dt > lo) & near_cube[ci])
                for i in hits:
                    if det[pos[pts[i][1]]]:
                        found_dt.setdefault((int(cluster_of[i]), ti, fj), set()).add(ci)
    # trials: ground points that share the same covering cubes are one cluster
    keys = {}
    for r, mem in covered.items():
        keys.setdefault(tuple(sorted({pts[i][0] for i in mem})), []).append(r)
    out = {"covered_points": len(covered), "trial_clusters": len(keys), "pixel_area_m2": round(area),
           "by_temperature": {}}
    for ti, t_hot in enumerate(HOT_K):
        by_fill = {}
        for fj, fill in enumerate(FILL):
            def tier_a(r):
                return len({dates[ci] for ci in found_dt.get((r, ti, fj), ())}) >= 2
            f_c = np.array([sum(tier_a(r) for r in rs) for rs in keys.values()], float)
            n_c = np.array([len(rs) for rs in keys.values()], float)
            by_fill[f"{fill * area:.3g} m2"] = cluster_limit(f_c, n_c)
        out["by_temperature"][str(t_hot)] = by_fill
    return out


def chance_tier_a(flags: list[dict], cubes: list[dict]) -> dict:
    """Expected chance Tier A heat repeats in this set: spots shifted per cube at random
    (candidates.chance_repeats), recounting groups flagged on >= 2 dates."""
    if not flags:
        return {"expected": 0.0}
    from candidates import MATCH, REPEAT, chance_repeats

    df = pd.DataFrame(flags)
    out = []
    for _, g in df.groupby("product"):
        ln, sm = g["line"].to_numpy(), g["samp"].to_numpy()
        img = np.zeros((ln.max() - ln.min() + 1, sm.max() - sm.min() + 1), bool)
        img[ln - ln.min(), sm - sm.min()] = True
        lab = ndimage.label(img, structure=np.ones((3, 3)))[0][ln - ln.min(), sm - sm.min()]
        for u in np.unique(lab):
            s = g[lab == u]
            out.append(s.loc[s["dT"].idxmax()].to_dict())
    spots = pd.DataFrame(out)
    times = {c["product"]: c.get("time", "") for c in cubes}
    spots = spots.assign(frame=spots["product"], time=spots["product"].map(times))
    return chance_repeats(spots, MATCH["heat"], REPEAT["heat"]) | {"spots": len(spots)}


def summary(cubes: list[dict], lo: float, hi: float) -> tuple[dict, list[dict], list[dict]]:
    """(numbers, flagged pixels, saturated daytime pixels) for a set of cubes."""
    pooled = np.concatenate([c["dt"][c["use"]] for c in cubes]) if cubes else np.array([])
    flags, sat, per_cube = [], [], []
    for c in cubes:
        f = flag(c["dt"], lo, hi)
        per_cube.append(int(f.sum()))
        flags += [{"product": c["product"], "phase": c["phase"], "line": int(i), "samp": int(j),
                   "lat": float(c["lat"][i, j]), "lon": float(c["lon"][i, j]), "dT": float(c["dt"][i, j]),
                   "T_b": float(c["t"][i, j]), "res_m": float(c["res"][i, j])} for i, j in np.argwhere(f)]
        s = c["sat"] & c["day"]
        sat += [{"product": c["product"], "phase": c["phase"], "line": int(i), "samp": int(j),
                 "lat": float(c["lat"][i, j]), "lon": float(c["lon"][i, j]), "res_m": float(c["res"][i, j])}
                for i, j in np.argwhere(s)]
    limits = {}
    for phase in sorted({c["phase"] for c in cubes}):
        mine = [c for c in cubes if c["phase"] == phase]
        weight = np.array([c["use"].sum() for c in mine], float)
        found_cube = np.array([recall(c, lo, hi) for c in mine])  # [cube, T_hot, fill]
        r = np.average(found_cube, axis=0, weights=weight)
        area = float(np.median(np.concatenate(
            [c["res"][c["use"]] ** 2 / np.cos(np.radians(c["emi"][c["use"]])) for c in mine])))
        limits[phase] = {
            "cubes": len(mine), "pixels": int(sum(weight)), "pixel_area_m2": round(area),
            "recall": {str(t): {f"{f * area:.3g} m2": round(float(v), 3) for f, v in zip(FILL, r[i])}
                       for i, t in enumerate(HOT_K)},
            **{f"area_m2_at_{q}pct": {str(t): (round(area * FILL[np.argmax(r[i] >= q / 100)], 2)
                                               if (r[i] >= q / 100).any() else None)
                                      for i, t in enumerate(HOT_K)} for q in (50, 90)},
            # every usable pixel holds one fake; the pixels of a cube share its fit, so cubes are the clusters
            "single_detection_limits": {str(t): {f"{f * area:.3g} m2": cluster_limit(found_cube[:, i, j] * weight, weight)
                                for j, f in enumerate(FILL)} for i, t in enumerate(HOT_K)},
        }
    share = np.array([c["share"] for c in cubes], float)
    out = {
        "cubes_used": len(cubes), "pixels": int(len(pooled)),
        "residual_sigma_K": float(1.4826 * np.median(np.abs(pooled - np.median(pooled)))) if len(pooled) else None,
        "residual_sigma_K_per_cube_median": float(np.median(
            [1.4826 * np.median(np.abs(c["dt"][c["use"]])) for c in cubes])) if cubes else None,
        "reflected_sunlight_share_at_5um": {"median": float(np.nanmedian(share)),
                                            "max_cube": float(np.nanmax(share))} if cubes else None,
        "flagged_pixels": int(sum(per_cube)),
        "flagged_pixels_per_cube_mean": float(np.mean(per_cube)) if cubes else None,
        "cubes_with_flags": int(sum(n > 0 for n in per_cube)),
        "saturated_daytime_pixels": len(sat),
        "tier_a": tier_a_heat(cubes, lo, hi),
        "chance_tier_a": chance_tier_a(flags, cubes),
        "by_phase": limits,
    }
    return out, flags, sat


def report(open_main: bool) -> dict:
    """Thresholds, flags and recall. The main run reports the cubes labelled practice separately and keeps them
    out of the main numbers and the main candidate table; its thresholds are the practice ones."""
    kind = "main" if open_main else "practice"
    rows = select(open_main).to_dict("records")
    cubes = [c | {"practice": r["practice"]} for r in rows if (c := residuals(r, not open_main)) is not None]
    if open_main:  # thresholds are fixed by the practice residuals
        ref = json.loads((ROOT / "results/practice/heat.json").read_text())
        lo, hi = ref["threshold_9999_K"], ref["threshold_99999_K"]
    else:
        lo, hi = (float(v) for v in np.percentile(np.concatenate([c["dt"][c["use"]] for c in cubes]), [99.99, 99.999]))
    main_cubes = [c for c in cubes if not (open_main and c["practice"])]
    numbers, flags, sat = summary(main_cubes, lo, hi)
    out = {"set": kind, "cubes_listed": sum(not (open_main and r["practice"]) for r in rows),
           "threshold_9999_K": lo, "threshold_99999_K": hi} | numbers
    pd.DataFrame(flags).to_csv(VIR / f"candidates_{kind}.csv", index=False)
    pd.DataFrame(sat).to_csv(VIR / f"saturated_{kind}.csv", index=False)
    if open_main:
        prac = [c for c in cubes if c["practice"]]
        out["practice_cubes"], pflags, psat = summary(prac, lo, hi)
        out["practice_cubes"]["cubes_listed"] = sum(bool(r["practice"]) for r in rows)
        pd.DataFrame(pflags + [s | {"saturated": True} for s in psat]).to_csv(
            VIR / "candidates_main_practice_cubes.csv", index=False)
    errors = VIR / f"errors_{kind}.json"
    out["cube_errors"] = len(json.loads(errors.read_text())) if errors.exists() else 0
    path = ROOT / "results" / kind / "heat.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, indent=1))
    if open_main:
        ahuna_map(main_cubes)
    print(json.dumps(out, indent=1))
    return out


def ahuna_map(cubes: list[dict], ppd: int = 16) -> None:
    """Median dT per 1/ppd degree cell of the Ahuna box (plan 5E)."""
    lat0, lat1, w, e = AREAS["ahuna"]
    cells = []
    for c in cubes:
        u = c["use"] & (c["lat"] >= lat0) & (c["lat"] < lat1) & (c["lon"] >= w) & (c["lon"] < e)
        cells.append(pd.DataFrame({"lat": np.floor(c["lat"][u] * ppd) / ppd, "lon": np.floor(c["lon"][u] * ppd) / ppd,
                                   "dT": c["dt"][u], "product": c["product"]}))
    df = pd.concat(cells, ignore_index=True)
    m = df.groupby(["lat", "lon"]).agg(dT=("dT", "median"), n=("dT", "size"), cubes=("product", "nunique"))
    m.round(3).to_csv(ROOT / "results/main/heat_ahuna_dT.csv")


def main() -> None:
    ap = argparse.ArgumentParser(description="VIR daytime hot spots (plan 3.9)")
    ap.add_argument("cmd", choices=["run", "report"])
    ap.add_argument("--open-main", action="store_true", help="work on the main sample (only after the freeze)")
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    if a.cmd == "run":
        run(a.open_main, a.workers)
    report(a.open_main)


if __name__ == "__main__":
    main()

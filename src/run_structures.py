"""Structure search driver: D1 banks, tile scoring, fake injection, review cuts (plan 3.4-3.6, 5A-5C, 6).

Usage (on the server, through src/jobs.sh):
    python src/run_structures.py build-bank --bank global
    python src/run_structures.py build-bank --bank regional
    python src/run_structures.py score --area practice [--workers 4] [--limit N]
    python src/run_structures.py inject --area practice [--tiles-per-combo 20]
    python src/run_structures.py cut --area practice
    python src/run_structures.py summary
Main areas (global, ahuna, occator, region) need --open-main, and their own banks first:
    python src/run_structures.py build-bank --bank global --open-main
    python src/run_structures.py build-bank --bank regional --open-main
    python src/run_structures.py score --area global --open-main     (also covers region)
    python src/run_structures.py score --area ahuna --open-main
    python src/run_structures.py score --area occator --open-main
    python src/run_structures.py inject --area global|region|ahuna --open-main

Areas: practice = hashed 5% global tiles; haulani/ikapati = DLR practice tiles; occator =
DLR tiles inside the Occator crater box; region = the global tiles within 300 km of Ahuna.
Scores go to data/scores/<area>.csv, per-fake results to data/fakes/<area>.csv, both written
in resumable chunks. Fakes are scored without touching the banks.
"""
from __future__ import annotations

import argparse
import json
import multiprocessing
import shutil
import time
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from detect import DETECTORS, D1Bank, band_stats, d2_details, d3_score, robust_z, thresholds_top_n
from diskguard import ensure_room, wait_for_memory
from fakes import combo_label, fake_combos, long_side_px, render_fake, seed_for
from pds import DATA, ROOT
from tiles import OCCATOR_BOX, REGIONAL_PX, Maps, fill_weak_sun, get_tile, load_table, resample, tile_sun

MAIN_AREAS = {"global", "region", "ahuna", "occator"}
REGIONAL = {"haulani", "ikapati", "ahuna", "occator"}
PRACTICE = {"practice", "haulani", "ikapati"}
SCORE_DIR = DATA / "scores"
FAKE_DIR = DATA / "fakes"
RESULTS = ROOT / "results"
FRACTION = 0.0022
BUDGET = {"global": 300, "region": 150, "occator": 100}
TILES_PER_COMBO = {"practice": 20, "haulani": 10, "ikapati": 10, "global": 100, "region": 40, "ahuna": 20,
                   "occator": 20}
CHUNK = 1024

_maps: Maps | None = None


def guard(area: str, open_main: bool) -> None:
    if area in MAIN_AREAS and not open_main:
        raise SystemExit(f"area {area} is blind main sample; pass --open-main (after the freeze)")


def area_table(area: str) -> pd.DataFrame:
    if area in ("practice", "global", "region"):
        df = load_table("global")
        if area == "practice":
            df = df[df["practice"]]
        elif area == "region":
            df = df[df["area"] == "region"]
    else:
        df = load_table(area)
        if area == "occator":
            lat0, lat1, lon0, lon1 = OCCATOR_BOX
            df = df[df["lat_c"].between(lat0, lat1) & df["lon_c"].between(lon0, lon1)]
    return df.reset_index(drop=True)


def bank_name(area: str) -> str:
    """Practice banks hold practice tiles only; main areas use the banks drawn from all tiles."""
    name = "regional" if area in REGIONAL else "global"
    return name + "_main" if area in MAIN_AREAS else name


def real_scores(area: str) -> pd.DataFrame:
    """Scores of the area's real tiles (region rows come from the global run)."""
    path = SCORE_DIR / f"{'global' if area == 'region' else area}.csv"
    if not path.exists():
        raise SystemExit(f"{path} missing; run score first")
    return pd.read_csv(path)


def review_cut(area: str, real: pd.DataFrame) -> dict:
    if area == "region":
        return thresholds_top_n(real[real["area"] == "region"], BUDGET["region"])
    n = BUDGET.get(area) or max(1, int(round(FRACTION * len(real))))
    return thresholds_top_n(real, n)


# ---------------------------------------------------------------- workers

def _init() -> None:
    global _maps
    _maps = Maps()


def _real_job(row: dict):
    wait_for_memory()
    tile = get_tile(row, _maps)
    az, el, corr = tile_sun(row, tile, _maps)
    return tile, az, el, corr


def _score_job(args):
    tile, az = args
    d = d2_details(tile, az)
    return d["d2"], d["n_segments"], d3_score(tile)


def _fake_job(args):
    row, combo = args
    wait_for_memory()
    tile = get_tile(row, _maps)
    fake = render_fake(tile, combo, row["sun_az"], row["sun_el"], row["m_per_px"], seed_for(row["tile_id"], combo))
    d = d2_details(fake, row["sun_az"])
    return fake, d["d2"], d3_score(fake)


def _pool(workers: int) -> ProcessPoolExecutor:
    # spawn: the parent holds torch threads, forking it can deadlock
    return ProcessPoolExecutor(workers, mp_context=multiprocessing.get_context("spawn"), initializer=_init)


def _d1(bank: D1Bank, tiles: list, rows: list[dict]) -> np.ndarray:
    return bank.scores(tiles, [r["lat_c"] for r in rows], [r["lon_c"] for r in rows],
                       [t.shape[0] * r["m_per_px"] for t, r in zip(tiles, rows)])


def _write(df: pd.DataFrame, path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    df.to_csv(tmp, index=False)
    tmp.replace(path)


def _chunks(parts, n: int, run, label: str) -> pd.DataFrame:
    """Run `run(k0, k1) -> DataFrame` over n items in resumable chunks and concatenate."""
    t0 = time.time()
    for k in range(0, n, CHUNK):
        path = parts / f"{k:07d}.csv"
        if not path.exists():
            _write(run(k, min(k + CHUNK, n)), path)
            print(f"{label}: {min(k + CHUNK, n)}/{n} {time.time() - t0:.0f}s", flush=True)
    return pd.concat([pd.read_csv(p) for p in sorted(parts.glob("*.csv"))], ignore_index=True)


# ---------------------------------------------------------------- commands

def cmd_build_bank(a) -> None:
    """Bank of up to 2,000,000 patches: from practice tiles, or with --open-main from 20,000 random
    global tiles (saved as <bank>_main). regional: tiles cut into 4 subtiles of 128 px, embedded at 2x."""
    ensure_room(400_000_000)
    t0 = time.time()
    name = a.bank + ("_main" if a.open_main else "")
    rows = load_table("global") if a.open_main else area_table("practice")
    rows = rows[rows["missing_frac"] < 0.5]
    rows = rows.sample(min(a.limit or 20_000, len(rows)), random_state=26).to_dict("records")
    per_tile = 4 if a.bank == "regional" else 1
    total = len(rows) * per_tile * 256
    keep_frac = min(1.0, 2_000_000 / total)
    rng = np.random.default_rng(26)
    bank = D1Bank(a.threads)
    patches, lats, lons = [], [], []
    maps = Maps()
    from detect import patch_positions
    for k in range(0, len(rows), 256):
        wait_for_memory()
        tiles, meta = [], []
        for r in rows[k:k + 256]:
            t = get_tile(r, maps)
            if a.bank != "regional":
                tiles.append(t)
                meta.append((r["lat_c"], r["lon_c"], t.shape[0] * r["m_per_px"]))
                continue
            quarter_km = REGIONAL_PX * r["m_per_px"] / 1000.0
            for dy, dx in ((-0.5, -0.5), (-0.5, 0.5), (0.5, -0.5), (0.5, 0.5)):
                y, x = int((dy + 0.5) * REGIONAL_PX), int((dx + 0.5) * REGIONAL_PX)
                tiles.append(t[y:y + REGIONAL_PX, x:x + REGIONAL_PX])
                lat = r["lat_c"] - np.degrees(dy * quarter_km / 470.0)
                lon = r["lon_c"] + np.degrees(dx * quarter_km / 470.0 / max(np.cos(np.radians(r["lat_c"])), 0.05))
                meta.append((lat, lon % 360.0, REGIONAL_PX * r["m_per_px"]))
        tokens = bank.embed(tiles)
        if bank.pca_components is None:
            # PCA from an even spread of tiles, not the first chunk only
            spread = rows[:: max(1, len(rows) // 512)][:512]
            bank.fit_pca(bank.embed([get_tile(r, maps) for r in spread]) if a.bank != "regional" else
                         bank.embed([get_tile(r, maps)[64:192, 64:192] for r in spread]))
        lat, lon = patch_positions(*(np.array(v) for v in zip(*meta)))
        proj = bank.project(tokens).reshape(-1, 64)
        take = rng.random(len(proj)) < keep_frac
        patches.append(proj[take])
        lats.append(lat.ravel()[take])
        lons.append(lon.ravel()[take])
        print(f"bank {a.bank}: tiles {min(k + 256, len(rows))}/{len(rows)} {time.time() - t0:.0f}s", flush=True)
    patches = np.concatenate(patches)
    bank.build(patches, np.concatenate(lats), np.concatenate(lons))
    bank.save(name)
    print(f"bank {name}: {len(patches)} patches from {len(rows)} tiles in {time.time() - t0:.0f}s")


def cmd_score(a) -> None:
    if a.area == "region":
        raise SystemExit("region tiles are global tiles: run score --area global")
    guard(a.area, a.open_main)
    rows = area_table(a.area)
    if a.limit:
        rows = rows.iloc[:: max(1, len(rows) // a.limit)].head(a.limit).reset_index(drop=True)
    ensure_room(len(rows) * 600)
    t0 = time.time()
    bank = D1Bank(a.threads).load(bank_name(a.area))
    parts = SCORE_DIR / "parts" / (a.area + (f"_limit{a.limit}" if a.limit else ""))
    records = rows.to_dict("records")
    with _pool(a.workers) as ex:
        def run(k0, k1):
            chunk = records[k0:k1]
            got = list(ex.map(_real_job, chunk, chunksize=8))
            tiles = [g[0] for g in got]
            keep = [c for c in ("tile_id", "area", "source", "lat_c", "lon_c", "line0", "samp0", "m_per_px", "missing_frac") if c in rows]
            out = rows.iloc[k0:k1][keep].copy()
            out["sun_az"] = [g[1] for g in got]
            out["sun_el"] = [g[2] for g in got]
            out["sun_corr"] = [g[3] for g in got]
            res = list(ex.map(_score_job, [(t, az if az == az else 0.0) for t, az in zip(tiles, out["sun_az"])],
                              chunksize=8))
            out["d1"] = _d1(bank, tiles, chunk)
            out["d2"] = [r[0] for r in res]
            out["n_segments"] = [r[1] for r in res]
            out["d3"] = [r[2] for r in res]
            return out

        out = _chunks(parts, len(rows), run, a.area)
    out = robust_z(fill_weak_sun(out))
    name = a.area + (f"_limit{a.limit}" if a.limit else "")
    _write(out, SCORE_DIR / f"{name}.csv")
    shutil.rmtree(parts)
    meta = {"area": a.area, "tiles": len(out), "seconds": round(time.time() - t0, 1),
            "sun_corr_median": round(float(out["sun_corr"].median()), 3),
            "sun_corr_below_0.2": round(float((out["sun_corr"] < 0.2).mean()), 3),
            "review_cut_z": review_cut(a.area, out)}
    if a.area in PRACTICE:
        (RESULTS / "practice").mkdir(parents=True, exist_ok=True)
        (RESULTS / "practice" / f"structures_score_{name}.json").write_text(json.dumps(meta, indent=1))
    print(json.dumps(meta))


def cmd_inject(a) -> None:
    guard(a.area, a.open_main)
    real = real_scores(a.area)
    cut = review_cut(a.area, real)
    n_per = a.tiles_per_combo or TILES_PER_COMBO[a.area]
    pool_rows = real[real["missing_frac"] < 0.1]
    if a.area == "region":
        pool_rows = pool_rows[pool_rows["area"] == "region"]
    combos = fake_combos()
    jobs = []
    rng = np.random.default_rng(26)
    records = pool_rows.to_dict("records")
    for combo in combos:
        # "one fake per tile copy": n_per distinct base tiles, drawn afresh for every combination
        for i in rng.choice(len(records), size=n_per, replace=len(records) < n_per):
            jobs.append((records[i], combo))
    ensure_room(len(jobs) * 300)
    t0 = time.time()
    bank = D1Bank(a.threads).load(bank_name(a.area))
    parts = FAKE_DIR / "parts" / a.area
    with _pool(a.workers) as ex:
        def run(k0, k1):
            chunk = jobs[k0:k1]
            got = list(ex.map(_fake_job, chunk, chunksize=8))
            rows = [r for r, _ in chunk]
            out = pd.DataFrame({"tile_id": [r["tile_id"] for r in rows], "lat_c": [r["lat_c"] for r in rows],
                                "combo": [combo_label(c) for _, c in chunk],
                                "type": [c["type"] for _, c in chunk], "size": [c["size"] for _, c in chunk],
                                "width": [c["width"] for _, c in chunk], "aspect": [c["aspect"] for _, c in chunk],
                                "contrast": [c["contrast"] for _, c in chunk],
                                "long_side": [long_side_px(c) for _, c in chunk]})
            out["d1"] = _d1(bank, [g[0] for g in got], rows)
            out["d2"] = [g[1] for g in got]
            out["d3"] = [g[2] for g in got]
            return out

        out = _chunks(parts, len(jobs), run, f"inject {a.area}")
    passed = np.zeros(len(out), bool)
    for det in DETECTORS:
        med, sc = band_stats(real, det, out["lat_c"].to_numpy())
        out[det + "_z"] = (out[det] - med) / sc
        out["pass_" + det] = out[det + "_z"] >= cut[det + "_z"]
        passed |= out["pass_" + det].to_numpy()
    out["pass_any"] = passed
    _write(out, FAKE_DIR / f"{a.area}.csv")
    shutil.rmtree(parts)
    summ = out.groupby(["type", "size", "width", "aspect", "contrast", "long_side"]).agg(
        n=("pass_any", "size"), recall_any=("pass_any", "mean"), recall_d1=("pass_d1", "mean"),
        recall_d2=("pass_d2", "mean"), recall_d3=("pass_d3", "mean")).reset_index()
    summ.insert(0, "area", a.area)
    sub = "practice" if a.area in PRACTICE else "fakes"
    _write(summ.round(4), RESULTS / sub / f"structures_recall_{a.area}.csv")
    print(f"{len(out)} fakes in {time.time() - t0:.0f}s; review cut {cut}")
    print_gate(summ)


def print_gate(summ: pd.DataFrame) -> None:
    gate = summ[(summ["type"] == "block") & (summ["size"] == 12) & (summ["contrast"].abs() == 0.3)]
    print("gate, 12 px blocks at +-30% (need >= 0.50):")
    print(gate.to_string(index=False))
    print("mean recall_any:", round(float(gate["recall_any"].mean()), 3))


def cmd_cut(a) -> None:
    guard(a.area, a.open_main)
    real = real_scores(a.area)
    cut = review_cut(a.area, real)
    keep = np.zeros(len(real), bool)
    for c, t in cut.items():
        keep |= real[c].to_numpy() >= t
    if a.area == "region":
        keep &= (real["area"] == "region").to_numpy()
    _write(real[keep], SCORE_DIR / f"{a.area}_cut.csv")
    print(f"{a.area}: {int(keep.sum())} of {len(real)} tiles pass a detector; thresholds {cut}")


def cmd_summary(a) -> None:
    files = sorted((RESULTS / "practice").glob("structures_recall_*.csv"))
    out = pd.concat([pd.read_csv(f) for f in files], ignore_index=True)
    _write(out, RESULTS / "practice" / "structures_recall.csv")
    for area, g in out.groupby("area"):
        print(area)
        print_gate(g)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["build-bank", "score", "inject", "cut", "summary"])
    ap.add_argument("--area", default="practice", choices=["practice", "haulani", "ikapati", *sorted(MAIN_AREAS)])
    ap.add_argument("--open-main", action="store_true")
    ap.add_argument("--bank", default="global", choices=["global", "regional"])
    ap.add_argument("--limit", type=int)
    ap.add_argument("--tiles-per-combo", type=int)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--threads", type=int, default=8)
    a = ap.parse_args()
    {"build-bank": cmd_build_bank, "score": cmd_score, "inject": cmd_inject, "cut": cmd_cut,
     "summary": cmd_summary}[a.cmd](a)


if __name__ == "__main__":
    main()

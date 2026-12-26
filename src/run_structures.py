"""Structure search driver: bank, scoring, fake injection, review cuts (plan 3.4-3.6).

Usage (on the server):
    python src/run_structures.py build-bank --area practice [--tiles 2500]
    python src/run_structures.py score --area practice [--limit N] [--workers 4]
    python src/run_structures.py inject --area practice [--tiles-per-combo 20]
    python src/run_structures.py inject --area haulani [--tiles-per-combo 10]
    python src/run_structures.py cut --area practice
    python src/run_structures.py summary

Areas global/region/ahuna/occator are the blind main sample and need --open-main.
Practice means the hashed 5% practice tiles of the global table. Injection scores a
modified copy of each tile (D2/D3 directly, D1 in batches) without recomputing banks.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

os.environ.setdefault("OMP_NUM_THREADS", "1")

from detect import D1Bank, d2_score, d3_score, patch_positions, review_thresholds, robust_z
from diskguard import wait_for_memory
from fakes import combo_label, fake_combos, render_fake
from pds import DATA, ROOT
from tiles import get_tile, load_table, open_dtm_products, open_products, add_sun_columns, dtm_window_for
from tiles import estimate_sun

MAIN_AREAS = {"global", "region", "ahuna", "occator"}
RESULTS = ROOT / "results"
PRACTICE_DIR = RESULTS / "practice"
DEFAULT_TILES_PER_COMBO = {"practice": 20, "haulani": 10, "global": 100, "region": 40, "ahuna": 20, "occator": 20}


def guard(area: str, open_main: bool) -> None:
    if area in MAIN_AREAS and not open_main:
        raise SystemExit(f"area {area} is main-sample (blind); pass --open-main to run it")


def area_table(area: str) -> pd.DataFrame:
    if area == "practice":
        df = load_table("global")
        return df[df["practice"]].reset_index(drop=True)
    if area == "global":
        return load_table("global")
    if area == "region":
        df = load_table("global")
        return df[df["area"] == "region"].reset_index(drop=True)
    return load_table(area)


def ensure_sun(df: pd.DataFrame, area: str) -> pd.DataFrame:
    if "sun_az" in df and df["sun_az"].notna().all():
        return df
    prods = open_products((area if area in ("haulani", "ikapati", "ahuna", "occator") else "global",))
    dtms = open_dtm_products()
    filled = add_sun_columns(df, prods, dtms)
    df["sun_az"], df["sun_el"], df["sun_corr"] = filled["sun_az"], filled["sun_el"], filled["sun_corr"]
    return df


def _d23_one(args):
    tile, sun_az, sun_el = args
    return d2_score(tile, sun_az, sun_el), d3_score(tile)


def score_rows(df: pd.DataFrame, tiles: list[np.ndarray], use_d1: bool, bank_name: str = "global",
               workers: int = 1, batch: int = 32) -> pd.DataFrame:
    out = df[["tile_id", "area", "lat_c", "lon_c", "m_per_px", "missing_frac"]].copy() if "missing_frac" in df else \
        df[["tile_id", "area", "lat_c", "lon_c", "m_per_px"]].copy()
    if "sun_az" in df:
        out["sun_az"] = df["sun_az"].to_numpy(float)
        out["sun_el"] = df["sun_el"].to_numpy(float)
    jobs = [(t, float(a) if np.isfinite(a) else 0.0, float(e) if np.isfinite(e) else 45.0)
            for t, a, e in zip(tiles, df.get("sun_az", pd.Series([0.0] * len(df))).to_numpy(float),
                               df.get("sun_el", pd.Series([45.0] * len(df))).to_numpy(float))]
    if workers > 1 and len(jobs) > 1:
        with ProcessPoolExecutor(max_workers=workers) as ex:
            res = list(ex.map(_d23_one, jobs, chunksize=16))
    else:
        res = [_d23_one(j) for j in jobs]
    out["d2"] = [r[0] for r in res]
    out["d3"] = [r[1] for r in res]
    if use_d1:
        bank = D1Bank()
        if not bank.load(bank_name):
            raise SystemExit(f"D1 bank {bank_name} not found; run build-bank first (or score without D1)")
        d1 = np.zeros(len(tiles))
        for k in range(0, len(tiles), batch):
            wait_for_memory()
            chunk = tiles[k:k + batch]
            toks = bank.embed_tiles(chunk, batch=batch)
            proj = bank.project(toks)
            for j, p in enumerate(proj):
                row = df.iloc[k + j]
                tile_px = chunk[j].shape[0]
                pla, plo = patch_positions(float(row["lat_c"]), float(row["lon_c"]), float(row["m_per_px"]), tile_px)
                d1[k + j] = bank.score_tokens_faiss(p, pla, plo)
        out["d1"] = d1
    return out


def load_tiles(df: pd.DataFrame, products: dict) -> list[np.ndarray]:
    return [get_tile(row, products) for _, row in df.iterrows()]


def scores_path(area: str, outdir: Path) -> Path:
    return outdir / f"{area}_scores.csv"


def cmd_build_bank(args) -> None:
    df = area_table("practice" if args.area == "practice" else args.area)
    if args.limit:
        df = df.iloc[:: max(1, len(df) // args.limit)][: args.limit].reset_index(drop=True)
    elif args.tiles:
        df = df.iloc[:: max(1, len(df) // args.tiles)][: args.tiles].reset_index(drop=True)
    prods = open_products(("global",))
    bank = D1Bank(threads=args.threads)
    patches, lats, lons = [], [], []
    t0 = time.time()
    for k in range(0, len(df), 256):
        wait_for_memory()
        chunk = df.iloc[k:k + 256]
        tiles = load_tiles(chunk, prods)
        toks = bank.embed_tiles(tiles, batch=32)
        if bank.pca_components is None:
            bank.fit_pca(toks)
        proj = bank.project(toks)
        for j, (_, row) in enumerate(chunk.iterrows()):
            pla, plo = patch_positions(float(row["lat_c"]), float(row["lon_c"]), float(row["m_per_px"]), tiles[j].shape[0])
            patches.append(proj[j])
            lats.append(pla)
            lons.append(plo)
        print(f"bank tiles {min(k + 256, len(df))}/{len(df)} elapsed {time.time() - t0:.0f}s", flush=True)
    patches = np.concatenate(patches, axis=0)
    bank.build_index(patches, np.concatenate(lats), np.concatenate(lons))
    bank.save(args.bank)
    print(f"bank {args.bank}: {len(patches)} patches from {len(df)} tiles in {time.time() - t0:.0f}s")


def cmd_score(args) -> None:
    guard(args.area, args.open_main)
    t0 = time.time()
    df = area_table(args.area)
    if args.limit:
        df = df.head(args.limit).reset_index(drop=True)
    df = ensure_sun(df, args.area)
    prods = open_products(("global",) if args.area in ("practice", "global", "region") else (args.area,))
    tiles = load_tiles(df, prods)
    scored = score_rows(df, tiles, use_d1=not args.no_d1, bank_name=args.bank, workers=args.workers)
    scored = robust_z(scored)  # regional areas: own median/MAD, stated in the summary json
    outdir = PRACTICE_DIR if args.area in ("practice", "haulani", "ikapati") else RESULTS / "scores"
    outdir.mkdir(parents=True, exist_ok=True)
    path = scores_path(args.area, outdir)
    scored.to_csv(path, index=False)
    meta = {"area": args.area, "n_tiles": len(scored), "seconds": round(time.time() - t0, 1),
            "norm_reference": "per-10deg-band median/MAD of this run's tiles (regional: own tiles)",
            "thresholds_0.22pct": review_thresholds(scored)}
    (outdir / f"{args.area}_scores.json").write_text(json.dumps(meta, indent=1))
    print(path, meta)


def _thresholds_from_practice() -> tuple[dict, pd.DataFrame]:
    p = PRACTICE_DIR / "practice_scores.csv"
    if not p.exists():
        raise SystemExit(f"{p} missing; run score --area practice first")
    zdf = pd.read_csv(p)
    return review_thresholds(zdf), zdf


def _stats_for_band(lat: float, ref: pd.DataFrame, col: str) -> tuple[float, float]:
    band = math.floor(float(lat) / 10.0) * 10
    rb = (np.floor(ref["lat_c"].to_numpy(float) / 10.0) * 10).astype(int)
    v = ref.loc[rb == band, col].to_numpy(float) if col in ref else np.array([])
    if len(v) < 20:
        v = ref[col].to_numpy(float)
    med = float(np.nanmedian(v))
    sc = 1.4826 * float(np.nanmedian(np.abs(v - med)))
    return med, (sc if sc > 0 else 1.0)


def cmd_inject(args) -> None:
    guard(args.area, args.open_main)
    thresholds, ref = _thresholds_from_practice()
    df = area_table(args.area)
    df = ensure_sun(df, args.area)
    n_per = args.tiles_per_combo or DEFAULT_TILES_PER_COMBO.get(args.area, 20)
    # evenly spaced distinct base tiles, one fake per tile copy
    step = max(1, len(df) // (n_per * 4))
    base_idx = list(range(0, len(df), step))[:n_per]
    prods = open_products(("global",) if args.area in ("practice", "global", "region") else (args.area,))
    base_tiles = {i: get_tile(df.iloc[i], prods) for i in base_idx}
    combos = fake_combos()
    rows = []
    bank = None
    if not args.no_d1:
        bank = D1Bank()
        if not bank.load(args.bank):
            raise SystemExit("D1 bank missing; run build-bank first (or inject --no-d1)")
    chunk_tiles, chunk_meta = [], []

    def flush():
        if not chunk_tiles:
            return
        fake_df = pd.DataFrame(chunk_meta)
        scored = score_rows(fake_df.assign(**{c: fake_df[c] for c in ("tile_id", "area", "lat_c", "lon_c", "m_per_px")}),
                            chunk_tiles, use_d1=bank is not None, bank_name=args.bank, workers=args.workers)
        for j, m in enumerate(chunk_meta):
            r = {"combo": m["combo"], "type": m["type"], "size": m["size"], "aspect": m.get("aspect", 1.0),
                 "contrast": m["contrast"], "tile_id": m["tile_id"], "lat_c": m["lat_c"], "area": args.area}
            passed = False
            for det, raw in (("d1", scored.get("d1", pd.Series([np.nan] * len(scored))).iloc[j]),
                             ("d2", scored["d2"].iloc[j]), ("d3", scored["d3"].iloc[j])):
                zcol = det + "_z"
                if zcol in thresholds and np.isfinite(raw):
                    med, sc = _stats_for_band(m["lat_c"], ref, det)
                    z = (float(raw) - med) / sc
                    r[det + "_z"] = z
                    r["pass_" + det] = bool(z >= thresholds[zcol])
                    passed = passed or r["pass_" + det]
                else:
                    r[det + "_z"] = np.nan
                    r["pass_" + det] = False
            r["pass_any"] = bool(passed)
            rows.append(r)
        chunk_tiles.clear()
        chunk_meta.clear()

    t0 = time.time()
    for ci, combo in enumerate(combos):
        for idx in base_idx:
            wait_for_memory()
            row = df.iloc[idx]
            tile = base_tiles[idx]
            sun_az = float(row["sun_az"]) if "sun_az" in row and np.isfinite(row["sun_az"]) else 0.0
            sun_el = float(row["sun_el"]) if "sun_el" in row and np.isfinite(row["sun_el"]) else 45.0
            fake = render_fake(tile, combo, sun_az, sun_el, float(row["m_per_px"]))
            chunk_tiles.append(fake)
            chunk_meta.append({**combo, "combo": combo_label(combo), "tile_id": row["tile_id"],
                               "lat_c": float(row["lat_c"]), "lon_c": float(row["lon_c"]),
                               "area": args.area, "m_per_px": float(row["m_per_px"]),
                               "sun_az": sun_az, "sun_el": sun_el})
            if len(chunk_tiles) >= 256:
                flush()
        if ci % 20 == 0:
            print(f"combo {ci}/{len(combos)} rows={len(rows)} elapsed {time.time() - t0:.0f}s", flush=True)
    flush()
    out = pd.DataFrame(rows)
    outdir = PRACTICE_DIR if args.area in ("practice", "haulani", "ikapati") else RESULTS / "fakes"
    outdir.mkdir(parents=True, exist_ok=True)
    per_fake = outdir / f"{args.area}_fakes.csv"
    out.to_csv(per_fake, index=False)
    summ = out.groupby(["combo", "type", "size", "aspect", "contrast"], dropna=False).agg(
        n=("pass_any", "size"), recall_any=("pass_any", "mean"),
        recall_d1=("pass_d1", "mean"), recall_d2=("pass_d2", "mean"), recall_d3=("pass_d3", "mean")).reset_index()
    summ.insert(0, "area", args.area)
    summ_path = outdir / f"{args.area}_recall.csv"
    summ.to_csv(summ_path, index=False)
    if args.area == "practice":
        (PRACTICE_DIR / "structures_recall.csv").write_text(summ.to_csv(index=False))
    gate = summ[(summ["type"] == "block") & (summ["size"] == 12) & (summ["contrast"].abs() == 0.3)]
    print(f"wrote {per_fake} ({len(out)} fakes, {time.time() - t0:.0f}s)")
    print("12 px block at +-30% recall_any:\n", gate.to_string(index=False) if len(gate) else "none")
    print("mean recall_any over those combos:", float(gate["recall_any"].mean()) if len(gate) else None)


def cmd_cut(args) -> None:
    guard(args.area, args.open_main)
    p = (PRACTICE_DIR if args.area in ("practice", "haulani", "ikapati") else RESULTS / "scores") / f"{args.area}_scores.csv"
    zdf = pd.read_csv(p)
    th, _ = _thresholds_from_practice()
    # for the practice area itself the thresholds are its own top fraction
    if args.area == "practice":
        th = review_thresholds(zdf)
    keep = np.zeros(len(zdf), bool)
    for c, t in th.items():
        if c in zdf:
            keep |= zdf[c].to_numpy(float) >= t
    out = zdf[keep]
    outdir = PRACTICE_DIR if args.area in ("practice", "haulani", "ikapati") else RESULTS / "scores"
    out.to_csv(outdir / f"{args.area}_cut.csv", index=False)
    print(f"{args.area}: {len(zdf)} tiles, {len(out)} pass any detector at thresholds {th}")


def cmd_summary(args) -> None:
    p = PRACTICE_DIR / "structures_recall.csv"
    if not p.exists():
        raise SystemExit(f"{p} missing; run inject first")
    df = pd.read_csv(p)
    gate = df[(df["type"] == "block") & (df["size"] == 12) & (df["contrast"].abs() == 0.3)]
    print("Gate (plan 3.4): recall for 12 px blocks at +-30% should be >= 0.50")
    print(gate.to_string(index=False) if len(gate) else "no such combos")
    if len(gate):
        print("mean recall_any:", float(gate["recall_any"].mean()))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("cmd", choices=["build-bank", "score", "inject", "cut", "summary"])
    ap.add_argument("--area", default="practice", choices=["practice", "global", "region", "ahuna", "haulani", "ikapati", "occator"])
    ap.add_argument("--open-main", action="store_true")
    ap.add_argument("--bank", default="global")
    ap.add_argument("--tiles", type=int, default=None)
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--tiles-per-combo", type=int, default=None)
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--threads", type=int, default=8)
    ap.add_argument("--no-d1", action="store_true")
    args = ap.parse_args()
    dispatch = {"build-bank": cmd_build_bank, "score": cmd_score, "inject": cmd_inject, "cut": cmd_cut, "summary": cmd_summary}
    dispatch[args.cmd](args)


if __name__ == "__main__":
    main()

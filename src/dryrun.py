"""End-to-end dry run of the Ahuna box review on Haulani (plan, Verification).

The automated detectors failed their gate, so the path tested is the one the Ahuna box will use:
tiles -> two-panel blind sheets (DLR mosaic | single frame) -> two reviewers who must agree ->
candidate checks (candidates.py) on frames that carry the same planted objects.

Usage (server, real checkout):
    python src/dryrun.py prepare        # plant 20 blocks, sheets in review/sheets/dryrun, key in data/review_keys
    python src/dryrun.py shadow         # /tmp clone whose data/proj/haulani is the planted frame set
    python src/sheets.py merge --key data/review_keys/dryrun.csv --reviews A=<a1>+<a2>,B=<b1>+<b2>
    (cd /tmp/cs-dryrun && <venv python> src/candidates.py structures --area haulani --with-fakes \
        --set-name dryrun --reviews data/review_keys/dryrun_merged.csv)
    python src/dryrun.py report --models models.csv [--notes notes.txt]  # results/practice/dryrun.json

candidates.py runs on the planted frames because the clone's data/proj/haulani is the planted set;
--with-fakes lets the planted tiles flow as candidates.

Planting: 20 blocks of 12 px (10 at +30%, 10 at -30%; aspect 1:1 and 2:1 alternately) go into
Haulani tiles with fakes.render_fake. The same seed puts the block at the same ground position in
the mosaic tile and in every projected frame (any filter, any resolution) that covers the tile; each
copy casts its shadow from that frame's own Sun at the tile centre. Frames coarser than the 32 m
grid get extra blur so that the block is no sharper than the camera could show it. Planted frames
go to data/proj/dryrun_haulani (untouched frames are symlinks); the plant log stays next to the key.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import ndimage

from fakes import MIN_SUN_EL, SIGMA_PSF, fake_combos, height_m, render_fake, seed_for, shadow_length_px
from frames import index as geom_index
from isis_map import save
from pds import DATA, ROOT, read_map
from sheets import KEY_DIR, _fake_item, frame_crops, make_sheets
from stack import sun_azimuth_elev
from tiles import REGIONAL_PX, Maps, get_tile

AREA = "haulani"
NAME = "dryrun"
PLANT_AREA = "dryrun_haulani"
PLANT_DIR = DATA / "proj" / PLANT_AREA
N_PLANT, N_REAL = 20, 140
SIZE, CONTRAST = 12, 0.3
MAX_FRAME_M = 40.0      # resolution limit of the second panel and of "close-up" frames
SEED = 2612
SHADOW_ROOT = Path("/tmp/cs-dryrun")
VOLUME_NAME = {"DWNCLFC2_1B": "LAMO", "DWNC1FC2_1B": "XMO1", "DWNCHFC2_1B": "HAMO"}


# ---------------------------------------------------------------- inputs

def frame_table(area: str = AREA) -> pd.DataFrame:
    """Projected frames of the area (status ok, file present) with the sub-solar point."""
    proj = DATA / "proj" / area
    f = pd.read_csv(proj / "index.csv")
    have = {p.stem for p in proj.glob("*.npz")}
    f = f[(f["status"] == "ok") & f["product"].isin(have)].drop_duplicates("product", keep="last")
    geo = geom_index().drop_duplicates("product").set_index("product")[["sun_lat", "sun_lon"]]
    f = f.join(geo, on="product").reset_index(drop=True)
    f["filter"] = f["filter"].astype(int)
    for k in ("line0", "samp0", "h", "w"):
        f[k] = f[k].astype(int)
    return f


def hits(f: pd.DataFrame, r: dict, full: bool) -> pd.DataFrame:
    """Frames whose window contains the whole tile window (full) or touches it."""
    l0, s0, n = int(r["line0"]), int(r["samp0"]), REGIONAL_PX
    if full:
        sel = (f["line0"] <= l0) & (f["line0"] + f["h"] >= l0 + n) & (f["samp0"] <= s0) & (f["samp0"] + f["w"] >= s0 + n)
    else:
        sel = (f["line0"] < l0 + n) & (f["line0"] + f["h"] > l0) & (f["samp0"] < s0 + n) & (f["samp0"] + f["w"] > s0)
    return f[sel]


def frame_sun(r: dict, fr: dict) -> tuple[float, float]:
    return sun_azimuth_elev(r["lat_c"], r["lon_c"], fr["sun_lat"], fr["sun_lon"])


def az_spread(az: list[float]) -> float:
    a = np.asarray(az)
    return float(np.abs((a[:, None] - a[None, :] + 180.0) % 360.0 - 180.0).max()) if len(a) > 1 else 0.0


def tile_pool(tiles: pd.DataFrame, f: pd.DataFrame) -> pd.DataFrame:
    """Per tile: clear frames <= 40 m/px containing it, their volumes and sun-azimuth spread."""
    close = f[(f["filter"] == 1) & (f["m_px"] <= MAX_FRAME_M)]
    rows = []
    for r in tiles.to_dict("records"):
        h = hits(close, r, full=True)
        az = [frame_sun(r, fr)[0] for fr in h.to_dict("records")]
        rows.append({"tile_id": r["tile_id"], "n_close": len(h), "n_volumes": h["volume"].nunique(),
                     "az_spread": az_spread(az)})
    return tiles.merge(pd.DataFrame(rows), on="tile_id")


def combos() -> list[dict]:
    """10 bright and 10 dark 12 px blocks, aspect 1:1 and 2:1 alternately."""
    by = {(c["contrast"], c["aspect"]): c for c in fake_combos()
          if c["type"] == "block" and c["size"] == SIZE and abs(c["contrast"]) == CONTRAST}
    return [by[(sign * CONTRAST, 1.0 + k % 2)] for sign in (1, -1) for k in range(N_PLANT // 2)]


# ---------------------------------------------------------------- planting

def extra_sigma(frame_m: float, grid_m: float) -> float:
    """Gaussian sigma (grid px) to add after render_fake's 0.6 px PSF: the camera PSF of 0.6 native px
    plus the native pixel's box (width/sqrt(12)), both in grid px. Zero for frames at the grid scale."""
    k = frame_m / grid_m
    total = k * math.sqrt(SIGMA_PSF**2 + 1.0 / 12.0)
    return math.sqrt(max(total**2 - SIGMA_PSF**2, 0.0)) if k > 1.0 else 0.0


def footprint(c: dict, seed: int) -> np.ndarray:
    """Pixels the block itself (not its shadow) changes in a flat tile, from the same seed."""
    flat = np.ones((REGIONAL_PX, REGIONAL_PX), np.float32)
    lit = render_fake(flat, c, 0.0, 89.0, 1.0, seed)  # 0.5 m high: no shadow beyond the footprint
    return np.abs(lit - 1.0) > 0.5 * abs(c["contrast"])


def plant_frames(plants: list[dict], f: pd.DataFrame) -> pd.DataFrame:
    """Write planted copies of every frame touching a planted tile; symlink the rest. Returns the log."""
    if PLANT_DIR.exists():
        shutil.rmtree(PLANT_DIR)
    PLANT_DIR.mkdir(parents=True)
    src = DATA / "proj" / AREA
    by_frame: dict[str, list[dict]] = {}
    for p in plants:
        for fr in hits(f, p, full=False).to_dict("records"):
            by_frame.setdefault(fr["product"], []).append(p)
    log = []
    for fr in f.to_dict("records"):
        prod = fr["product"]
        if prod not in by_frame:
            os.symlink(src / f"{prod}.npz", PLANT_DIR / f"{prod}.npz")
            continue
        with np.load(src / f"{prod}.npz") as z:
            arrays = {k: z[k] for k in z.files}
        dn = arrays.pop("dn").astype(np.float32)
        l0, s0 = int(arrays["line0"]), int(arrays["samp0"])
        h, w = dn.shape
        for p in by_frame[prod]:
            n = REGIONAL_PX
            y0, x0 = int(p["line0"]) - l0, int(p["samp0"]) - s0
            ys, xs = slice(max(y0, 0), min(y0 + n, h)), slice(max(x0, 0), min(x0 + n, w))
            cy, cx = slice(ys.start - y0, ys.stop - y0), slice(xs.start - x0, xs.stop - x0)
            crop = np.full((n, n), np.nan, np.float32)
            crop[cy, cx] = dn[ys, xs]
            ok = np.isfinite(crop)
            az, el = frame_sun(p, fr)
            seen = float(ok[p["mask"]].mean())
            rec = {"tile_id": p["tile_id"], "product": prod, "volume": fr["volume"], "filter": fr["filter"],
                   "m_px": fr["m_px"], "sun_az": az, "sun_el": el, "block_px_seen": seen}
            if el <= 0 or seen == 0.0:
                log.append(rec | {"planted": False})
                continue
            out = render_fake(crop, p["combo"], az, el, p["m_per_px"], p["seed"])
            delta = np.where(ok, out - np.where(ok, crop, 0.0), 0.0)
            sig = extra_sigma(fr["m_px"], p["m_per_px"])
            if sig > 0:
                delta = ndimage.gaussian_filter(delta, sig)
            dn[ys, xs] = np.where(ok[cy, cx], dn[ys, xs] + delta[cy, cx], dn[ys, xs])
            log.append(rec | {"planted": True, "extra_sigma_px": sig})
        save(PLANT_DIR / f"{prod}.npz", dn, **arrays)
    idx = pd.read_csv(src / "index.csv")
    idx[idx["product"].isin(f["product"])].to_csv(PLANT_DIR / "index.csv", index=False)  # frames mapped so far
    return pd.DataFrame(log)


def plant_mosaic(plants: list[dict]) -> Path:
    """Copy of the area's DLR mosaic with the blocks drawn in (data/dryrun/, beside the real map).

    candidates.py picks the feature in the mosaic, so the shadow clone needs the planted mosaic too;
    the real file is never touched."""
    src = DATA / "maps" / f"CE_LAMO_L_{AREA.upper()}_EQU_CLR.IMG"
    out_dir = DATA / "dryrun"
    out_dir.mkdir(exist_ok=True)
    out = out_dir / src.name
    if out.exists():
        out.unlink()
    raw = bytearray(src.read_bytes())
    prod = read_map(src)
    header = len(raw) - prod.data.nbytes
    arr = np.frombuffer(memoryview(raw)[header:], prod.data.dtype).reshape(prod.data.shape)
    miss = np.float32(prod.missing)
    for p in plants:
        l0, s0, n = int(p["line0"]), int(p["samp0"]), REGIONAL_PX
        win = prod.window(l0, l0 + n, s0, s0 + n)
        done = render_fake(win, p["combo"], p["sun_az"], p["sun_el"], p["m_per_px"], p["seed"])
        ok = np.isfinite(done)
        block = arr[l0:l0 + n, s0:s0 + n]
        block[ok] = done[ok]
        block[~ok] = miss
    out.write_bytes(bytes(raw))
    return out


# ---------------------------------------------------------------- commands

def cmd_prepare(a) -> None:
    tiles = pd.read_csv(DATA / "scores" / f"{AREA}.csv")
    f = frame_table()
    pool = tile_pool(tiles[tiles["missing_frac"] < 0.1], f)
    need_vol = min(2, int(pool["n_volumes"].max()))
    pool = pool[(pool["n_close"] >= 2) & (pool["n_volumes"] >= need_vol)]
    print(f"frames ok {len(f)}, close-up clear {int(((f['filter'] == 1) & (f['m_px'] <= MAX_FRAME_M)).sum())}; "
          f"pool tiles {len(pool)} (>= 2 close-up frames from {need_vol} phases); "
          f"azimuth spread in the pool: median {pool['az_spread'].median():.1f}, max {pool['az_spread'].max():.1f} deg")
    rng = np.random.default_rng(SEED)
    chosen = pool.iloc[rng.choice(len(pool), N_PLANT + N_REAL, replace=False)].to_dict("records")
    planted, untouched = chosen[:N_PLANT], chosen[N_PLANT:]
    for p, c in zip(planted, combos()):
        p["combo"], p["seed"] = c, seed_for(p["tile_id"], c)
        p["mask"] = footprint(c, p["seed"])
    log = plant_frames(planted, f)
    plant_mosaic(planted)
    crops = frame_crops(PLANT_AREA, chosen, MAX_FRAME_M)
    maps = Maps()
    items = []
    for r in chosen:
        tile = get_tile(r, maps)
        sun = (float(r["sun_az"]), float(r["sun_el"]))
        info = {"lat_c": r["lat_c"], "lon_c": r["lon_c"], "sun_az_mosaic": round(sun[0], 2),
                "sun_el_mosaic": round(sun[1], 2), "frame_product": ""}
        frame = np.full_like(tile, np.nan)
        if (c := crops.get(r["tile_id"])) is not None:
            frame = c["crop"]  # from the planted frame set: already carries the block
            info |= {"frame_product": c["product"], "frame_m_px": round(c["m_px"], 2), "frame_time": c["time"],
                     "sun_az_frame": round(c["sun"][0], 2), "sun_el_frame": round(c["sun"][1], 2),
                     "sun_az_diff": round(c["az_diff"], 2)}
        if "combo" in r:
            item = _fake_item(r, r["combo"], [tile], [sun])
            item["images"].append(frame)
            if "sun_el_frame" in info:
                h = height_m(r["combo"], r["m_per_px"])
                item["fake_shadow_px_frame"] = round(shadow_length_px(h, max(info["sun_el_frame"], MIN_SUN_EL), r["m_per_px"]), 2)
        else:
            item = {"images": [tile, frame], "m_per_px": r["m_per_px"], "tile_id": r["tile_id"], "kind": "real",
                    "pick": "all"}
        items.append(item | info)
    key = make_sheets(items, NAME)
    log.to_csv(KEY_DIR / f"{NAME}_plants.csv", index=False)
    pl = log[log["planted"]]
    print(f"{len(key)} tiles on {key['sheet'].nunique()} sheets; frames written {log['product'].nunique()}, "
          f"block copies in frames {len(pl)}; tiles without a second panel {int(key['frame_product'].eq('').sum())}")
    print(f"sheets: {ROOT / 'review' / 'sheets' / NAME}  key: {KEY_DIR / (NAME + '.csv')}")


def cmd_shadow(a) -> None:
    """Clone of the committed code in /tmp; data/ links to the real data except proj, where haulani
    is the planted set (and the closed areas are absent)."""
    root = Path(a.root)
    if not root.exists():
        subprocess.run(["git", "clone", "-q", str(ROOT), str(root)], check=True)
    subprocess.run(["git", "-C", str(root), "pull", "-q", "--ff-only", str(ROOT), "HEAD"], check=True)
    data = root / "data"
    data.mkdir(exist_ok=True)
    for entry in DATA.iterdir():
        link = data / entry.name
        if entry.name in ("proj", "stackcache", "maps") or link.exists() or link.is_symlink():
            continue
        os.symlink(entry, link)
    (data / "proj").mkdir(exist_ok=True)
    link = data / "proj" / AREA
    if link.is_symlink():
        link.unlink()
    os.symlink(PLANT_DIR, link)
    (data / "maps").mkdir(exist_ok=True)
    for entry in (DATA / "maps").iterdir():
        link = data / "maps" / entry.name
        if link.exists() or link.is_symlink():
            link.unlink()
        os.symlink(DATA / "dryrun" / entry.name if entry.stem.endswith(f"{AREA.upper()}_EQU_CLR") else entry, link)
    print("shadow root", root, "->", sorted(p.name for p in data.iterdir()))


def cmd_mosaic(a) -> None:
    """Planted mosaic on its own, from an existing key (after prepare)."""
    scores = pd.read_csv(DATA / "scores" / f"{AREA}.csv").set_index("tile_id")
    plants = []
    for r in pd.read_csv(KEY_DIR / f"{NAME}.csv").query("kind == 'fake'").to_dict("records"):
        combo = {"type": r["fake_type"], "size": int(r["fake_size"]), "contrast": float(r["fake_contrast"]),
                 "aspect": float(r["fake_aspect"]), "width": 0}
        row = scores.loc[r["tile_id"]].to_dict()
        plants.append(row | {"combo": combo, "seed": seed_for(r["tile_id"], combo)})
    print(len(plants), "blocks ->", plant_mosaic(plants))


def _note_side(note) -> str:
    s = str(note).strip().lower() if isinstance(note, str) else ""
    return next((p for p in ("both", "left only", "right only") if s.startswith(p)), "none")


def _auto_checks(folder: Path, r: pd.Series) -> dict:
    """What the automatic structure checks of candidates.py saw of a planted block."""
    out = {}
    checks = folder / "checks.json"
    if checks.exists():
        c = json.loads(checks.read_text())
        fl, fs = (int(v) for v in c["feature_px"].split(","))
        out |= {"seam": c.get("seam"), "max_az_diff_all": c.get("max_az_diff_all"),
                "max_az_diff_usable": c.get("max_az_diff_usable"),
                "auto_feature_px_from_block": round(math.hypot(fl - r["fake_row"], fs - r["fake_col"]), 1)}
    frames = folder / "frames.csv"
    if frames.exists():
        fr = pd.read_csv(frames)
        h_true = height_m({"type": "block", "size": SIZE}, float(fr["grid_m"].iloc[0]))  # 0.5 x 12 px x 32 m
        h = fr["height_m_auto"].dropna()
        sharp = fr[(fr["m_px"] <= MAX_FRAME_M)]
        out |= {"projected_clear_frames": len(fr), "sharp_frames": len(sharp),
                "sharp_frames_with_auto_shadow": int(sharp["height_m_auto"].notna().sum()),
                "true_height_m": h_true,
                "auto_height_m_median_sharp": (round(float(sharp["height_m_auto"].median()), 1)
                                               if sharp["height_m_auto"].notna().any() else None),
                "auto_heights_within_30pct_of_true": int((abs(h - h_true) <= 0.3 * h_true).sum())}
    return out


def cmd_report(a) -> None:
    key = pd.read_csv(KEY_DIR / f"{NAME}.csv", dtype={"blind_id": str})
    merged = pd.read_csv(KEY_DIR / f"{NAME}_merged.csv", dtype={"blind_id": str})
    log = pd.read_csv(KEY_DIR / f"{NAME}_plants.csv")
    cand_dir = Path(a.root) / "results" / NAME / "candidates" / AREA
    tiers = pd.read_csv(cand_dir / "tiers_structures.csv", dtype={"blind_id": str})
    cutflow = pd.read_csv(cand_dir / "cutflow_structures.csv")
    m = merged.assign(art=merged["class"].eq("artificial-looking"), unclear=merged["class"].eq("unclear"),
                      side=merged["note"].map(_note_side))
    models = pd.read_csv(a.models)  # reviewer,sheet,model,agent: who labelled each sheet in each slot
    m = m.merge(models, on=["reviewer", "sheet"], how="left")

    def stats(g: pd.DataFrame) -> dict:
        gf, gr = g[g["kind"] == "fake"], g[g["kind"] == "real"]
        art = g[g["art"]]
        return {"sheets": int(g["sheet"].nunique()), "planted": len(gf), "planted_artificial": int(gf["art"].sum()),
                "planted_unclear": int(gf["unclear"].sum()), "untouched": len(gr),
                "untouched_artificial": int(gr["art"].sum()), "untouched_unclear": int(gr["unclear"].sum()),
                "planted_classes_when_missed": gf.loc[~gf["art"], "class"].value_counts().to_dict(),
                "artificial_note_side": art["side"].value_counts().to_dict(),
                "artificial_confidence": art["confidence"].value_counts().sort_index().to_dict()}

    per = {rv: stats(g) | {"models_by_sheets": g.groupby("model")["sheet"].nunique().to_dict()}
           for rv, g in m.groupby("reviewer")}
    per_model = {md: stats(g) for md, g in m.groupby("model")}
    wide = m.pivot(index="blind_id", columns="reviewer", values="art")
    both = wide.all(axis=1)
    k = key.set_index("blind_id")
    fake = k["kind"].eq("fake")
    t = tiers.set_index("blind_id")
    blocks = []
    for bid, r in k[fake].iterrows():
        rows = m[m["blind_id"] == bid].set_index("reviewer")
        pl = log[(log["tile_id"] == r["tile_id"]) & log["planted"]]
        close = pl[(pl["filter"] == 1) & (pl["m_px"] <= MAX_FRAME_M)]
        tier = str(t.loc[bid, "tier"]) if bid in t.index else None
        if not both.get(bid, False):
            lost = "review: " + "; ".join(f"{rv} {c}" for rv, c in rows["class"].items() if c != "artificial-looking")
        elif tier is None:
            lost = "candidate checks: not in the tier table"
        elif tier.startswith("C"):
            lost = f"candidate checks: Tier C ({t.loc[bid, 'reason']})"
        else:
            lost = ""
        b = {"blind_id": bid, "sheet": r["sheet"], "contrast": r["fake_contrast"], "aspect": r["fake_aspect"],
             "frame_sun_az_diff": r.get("sun_az_diff"),
             "labels": rows[["model", "class", "confidence", "note"]].to_dict("index"),
             "tier": tier, "tier_reason": t.loc[bid, "reason"] if tier else None, "lost_at": lost,
             "frames_with_block": len(pl), "close_up_clear_frames_with_block": len(close),
             "close_up_az_spread_deg": round(az_spread(close["sun_az"].tolist()), 1)}
        if tier and isinstance(t.loc[bid, "dossier"], str):
            b["auto_checks"] = _auto_checks(Path(a.root) / t.loc[bid, "dossier"], r)
        blocks.append(b)
    reached = [b for b in blocks if b["tier"] and b["tier"][:1] in ("A", "B")]
    real_t = t[t.index.isin(k.index[~fake])]
    out = {
        "date": pd.Timestamp.now(tz="UTC").strftime("%Y-%m-%d %H:%M UTC"),
        "setup": {"area": AREA, "planted": int(fake.sum()), "untouched": int((~fake).sum()), "block_px": SIZE,
                  "contrast": CONTRAST, "sheets": int(key["sheet"].nunique()), "tiles_per_sheet": 8,
                  "frames_with_planted_copies": int(log.loc[log["planted"], "product"].nunique()),
                  "block_copies_in_frames": int(log["planted"].sum())},
        "pass_rule": "at least 10 of 20 planted blocks reach the candidate table at Tier B or better",
        "reached_tier_b_or_better": len(reached),
        "tiers_of_planted": pd.Series([b["tier"] for b in blocks], dtype=object).fillna("none").value_counts().to_dict(),
        "passed": len(reached) >= 10,
        "reviewers": per,
        "models": per_model,
        "both_artificial": {"planted": int(both.reindex(k.index[fake]).sum()),
                            "untouched": int(both.reindex(k.index[~fake]).fillna(False).sum())},
        "untouched_in_candidate_table": real_t["tier"].value_counts().to_dict(),
        "cutflow": cutflow.to_dict("records"),
        "blocks": blocks,
    }
    if a.notes:
        out["glitches"] = [ln.strip("- ").strip() for ln in Path(a.notes).read_text().splitlines() if ln.strip()]
    path = ROOT / "results" / "practice" / "dryrun.json"
    path.write_text(json.dumps(out, indent=1, default=str) + "\n")
    print(json.dumps({k2: out[k2] for k2 in ("reached_tier_b_or_better", "tiers_of_planted", "passed", "reviewers",
                                             "models", "both_artificial", "untouched_in_candidate_table")},
                     indent=1, default=str))
    print("->", path)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["prepare", "mosaic", "shadow", "report"])
    ap.add_argument("--root", default=str(SHADOW_ROOT))
    ap.add_argument("--models", help="report: CSV reviewer,sheet,model,agent (who labelled each sheet per slot)")
    ap.add_argument("--notes", help="text file, one glitch per line (report)")
    a = ap.parse_args()
    {"prepare": cmd_prepare, "mosaic": cmd_mosaic, "shadow": cmd_shadow, "report": cmd_report}[a.cmd](a)


if __name__ == "__main__":
    main()

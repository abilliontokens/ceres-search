"""Blind review contact sheets, blind keys and reviewer merge (plan 3.6, 7).

Usage:
    python src/sheets.py practice                       # 160 practice tiles + 80 fakes
    python src/sheets.py practice2                      # after the rubric revision: 160 random + 80 fakes, new tiles
    python src/sheets.py review --area global|region|ahuna|occator --open-main
    python src/sheets.py merge --key data/review_keys/practice.csv --reviews review/r1,review/r2

Sheets: 16 tiles as 4 x 4 panels of 256 px (1024 x 1024 PNG), north up, 1-99% stretch,
random 6-character ID, 1 km bar, no scores, written to review/sheets/<set>/. The Ahuna box
uses 8 tiles per sheet with two panels each (DLR mosaic | single frame). The key (ID ->
tile or fake) goes to data/review_keys/<set>.csv, never next to the sheets.
Reviewer CSVs have columns tile_id,class,confidence,note where tile_id is the printed ID.
"""
from __future__ import annotations

import argparse
import secrets
import string
from pathlib import Path

import numpy as np
import pandas as pd
from PIL import Image, ImageDraw, ImageFont

from detect import DETECTORS, stretch01
from fakes import fake_combos, long_side_px, render_fake, seed_for
from pds import DATA, ROOT
from tiles import REGIONAL_PX, Maps, get_tile

SHEET_ROOT = ROOT / "review" / "sheets"
KEY_DIR = DATA / "review_keys"
FAKE_TYPES = ("block", "pad", "road", "grid", "lshape")
ALPHABET = "".join(c for c in string.ascii_uppercase + string.digits if c not in "0O1I")


def panel(arr: np.ndarray, m_per_px: float, label: str) -> Image.Image:
    a = (stretch01(arr) * 255).astype(np.uint8)
    a[~np.isfinite(arr)] = 0
    img = Image.fromarray(a).resize((256, 256), Image.BILINEAR if arr.shape[0] > 256 else Image.BICUBIC).convert("RGB")
    d = ImageDraw.Draw(img)
    bar = int(round(1000.0 / m_per_px * 256 / arr.shape[1]))
    d.rectangle([8, 242, 8 + bar, 246], fill=(255, 255, 255), outline=(0, 0, 0))
    font = ImageFont.load_default(size=18)
    d.rectangle([0, 0, d.textlength(label, font=font) + 8, 22], fill=(0, 0, 0))
    d.text((4, 2), label, fill=(255, 255, 0), font=font)
    d.rectangle([0, 0, 255, 255], outline=(255, 0, 0))
    return img


def make_sheets(items: list[dict], name: str) -> pd.DataFrame:
    """items: dicts with images (1 or 2 arrays), m_per_px and key fields. Shuffled, then IDs assigned."""
    two = len(items[0]["images"]) == 2
    per, cols = (8, 2) if two else (16, 4)
    out = SHEET_ROOT / name
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("sheet*.png"):
        old.unlink()
    secrets.SystemRandom().shuffle(items)
    ids: set[str] = set()
    while len(ids) < len(items):
        ids.add("".join(secrets.choice(ALPHABET) for _ in range(6)))
    rows = []
    for s in range(0, len(items), per):
        sheet = Image.new("RGB", (1024, 1024))
        sheet_name = f"sheet{s // per + 1:03d}.png"
        for j, (item, bid) in enumerate(zip(items[s:s + per], sorted(ids)[s:s + per])):
            r, c = divmod(j, cols)
            for k, img in enumerate(item["images"]):
                sheet.paste(panel(img, item["m_per_px"], bid), ((c * len(item["images"]) + k) * 256, r * 256))
            rows.append({"blind_id": bid, "sheet": sheet_name,
                         **{k: v for k, v in item.items() if k not in ("images", "m_per_px")}})
        sheet.save(out / sheet_name)
        # Quarter sheets at twice the size, so that every reviewer sees small details equally well.
        for q in range(4):
            y, x = divmod(q, 2)
            part = sheet.crop((x * 512, y * 512, x * 512 + 512, y * 512 + 512))
            part.resize((1024, 1024), Image.BICUBIC).save(out / sheet_name.replace(".png", f"_q{q + 1}.png"))
    key = pd.DataFrame(rows)
    KEY_DIR.mkdir(parents=True, exist_ok=True)
    key.to_csv(KEY_DIR / f"{name}.csv", index=False)
    return key


def _fake_item(row: dict, combo: dict, images: list[np.ndarray], suns: list[tuple[float, float]]) -> dict:
    seed = seed_for(row["tile_id"], combo)
    return {"images": [render_fake(img, combo, az, el, row["m_per_px"], seed) for img, (az, el) in zip(images, suns)],
            "m_per_px": row["m_per_px"], "tile_id": row["tile_id"], "kind": "fake", "pick": "fake",
            "fake_type": combo["type"], "fake_size": combo["size"], "fake_long_side": long_side_px(combo),
            "fake_contrast": combo["contrast"]}


def _combos_for(type_: str, recall: pd.DataFrame | None) -> list[dict]:
    """Practice: every size with long side >= 8 px at +-30%. Main: the smallest size of the type with
    >= 90% detector recall at +-30% (largest size if none reaches it)."""
    combos = [c for c in fake_combos() if c["type"] == type_ and abs(c["contrast"]) == 0.3]
    if recall is None:
        return [c for c in combos if long_side_px(c) >= 8]
    r = recall[(recall["type"] == type_) & (recall["contrast"].abs() == 0.3)]
    by_size = r.groupby("long_side")["recall_any"].mean()
    good = by_size[by_size >= 0.9]
    size = int(good.index.min() if len(good) else by_size.index.max())
    return [c for c in combos if long_side_px(c) == size]


def _fake_plan(rows: list[dict], n: int, recall: pd.DataFrame | None, rng) -> list[tuple[dict, dict]]:
    """n (tile row, combo) pairs, types equally often, on distinct tiles."""
    base = rng.choice(len(rows), size=n, replace=n > len(rows))
    plan = []
    for k, i in enumerate(base):
        options = _combos_for(FAKE_TYPES[k % 5], recall)
        plan.append((rows[i], options[(k // 5) % len(options)]))
    return plan


def build_practice(seed: int = 26) -> pd.DataFrame:
    """Round 1: 80 top, 80 random, 80 fakes. Round 2 (after the rubric was revised): 160 random and
    80 fakes on tiles that were not in round 1, so that the false-flag rate is measured better."""
    from run_structures import real_scores

    s = real_scores("practice")
    s = s[s["missing_frac"] < 0.5]
    s["max_z"] = s[[d + "_z" for d in DETECTORS]].max(axis=1)
    top, n_random, name = s.nlargest(80, "max_z"), 80, "practice"
    if seed != 26:
        used = pd.read_csv(KEY_DIR / "practice.csv")["tile_id"].astype(str)
        s = s[~s["tile_id"].astype(str).isin(used)]
        top, n_random, name = s.iloc[:0], 160, "practice2"
    rest = s.drop(top.index)
    random = rest.sample(n_random, random_state=seed)
    other = rest.drop(random.index).to_dict("records")
    maps = Maps()
    items = [{"images": [get_tile(r, maps)], "m_per_px": r["m_per_px"], "tile_id": r["tile_id"], "kind": "real",
              "pick": pick} for pick, part in (("top", top), ("random", random)) for r in part.to_dict("records")]
    for row, combo in _fake_plan(other, 80, None, np.random.default_rng(seed)):
        items.append(_fake_item(row, combo, [get_tile(row, maps)], [(row["sun_az"], row["sun_el"])]))
    return make_sheets(items, name)


# ---------------------------------------------------------------- Ahuna-box second panel

def frame_crops(area: str, rows: list[dict], max_m_px: float = 40.0) -> dict:
    """tile_id -> (frame crop on the tile's grid window, (sun azimuth, elevation)) for the frame <= 40 m/px
    (max_m_px) covering >= 90% of the tile whose sun azimuth differs most from the mosaic's. Tiles without one are absent."""
    from frames import index

    proj = DATA / "proj" / area
    frames = pd.read_csv(proj / "index.csv")
    frames = frames[(frames["status"] == "ok") & (frames["filter"] == 1) & (frames["m_px"] <= max_m_px)]
    geom = index().drop_duplicates("product").set_index("product")
    best: dict[str, tuple[float, np.ndarray, tuple[float, float]]] = {}
    for f in frames.to_dict("records"):
        sun_lat, sun_lon = geom.loc[f["product"], ["sun_lat", "sun_lon"]]
        l0, s0, h, w = int(f["line0"]), int(f["samp0"]), int(f["h"]), int(f["w"])
        hit = [r for r in rows if r["line0"] < l0 + h and r["line0"] + REGIONAL_PX > l0
               and r["samp0"] < s0 + w and r["samp0"] + REGIONAL_PX > s0]
        if not hit:
            continue
        with np.load(proj / f"{f['product']}.npz") as z:
            dn = z["dn"]
        for r in hit:
            crop = np.full((REGIONAL_PX, REGIONAL_PX), np.nan, np.float32)
            y0, x0 = int(r["line0"]) - l0, int(r["samp0"]) - s0
            ys, xs = slice(max(y0, 0), min(y0 + REGIONAL_PX, h)), slice(max(x0, 0), min(x0 + REGIONAL_PX, w))
            crop[ys.start - y0:ys.stop - y0, xs.start - x0:xs.stop - x0] = dn[ys, xs]
            if np.isfinite(crop).mean() < 0.9:
                continue
            la, lb = np.radians(r["lat_c"]), np.radians(sun_lat)
            dlon = np.radians(sun_lon - r["lon_c"])
            az = np.degrees(np.arctan2(np.sin(dlon) * np.cos(lb),
                                       np.cos(la) * np.sin(lb) - np.sin(la) * np.cos(lb) * np.cos(dlon))) % 360.0
            el = np.degrees(np.arcsin(np.sin(la) * np.sin(lb) + np.cos(la) * np.cos(lb) * np.cos(dlon)))
            diff = abs((az - r["sun_az"] + 180.0) % 360.0 - 180.0)
            if r["tile_id"] not in best or diff > best[r["tile_id"]][0]:
                best[r["tile_id"]] = (diff, crop, (float(az), float(el)))
    return {k: (v[1], v[2]) for k, v in best.items()}


# ---------------------------------------------------------------- main review sets (Phase 7)

def build_review(area: str, seed: int = 26) -> pd.DataFrame:
    from run_structures import RESULTS, real_scores

    real = real_scores(area)
    recall = pd.read_csv(RESULTS / "fakes" / f"structures_recall_{area if area != 'occator' else 'ahuna'}.csv")
    rng = np.random.default_rng(seed)
    maps = Maps()
    sub = real[real["area"] == "region"] if area == "region" else real
    sub = sub[sub["missing_frac"] < 0.5]
    budget = {"global": (300, 300, 150), "region": (150, 100, 60), "occator": (100, 50, 30), "ahuna": (0, 0, 75)}
    n_top, n_random, n_fake = budget[area]
    if area == "ahuna":
        picks = sub.assign(pick="all")
    else:
        exclude = set()
        if area == "region":
            exclude = set(pd.read_csv(KEY_DIR / "global.csv").query("kind == 'real'")["tile_id"])
        cand = sub[~sub["tile_id"].isin(exclude)]
        top_ids = set()
        for d in DETECTORS:
            top_ids |= set(cand.nlargest(n_top, d + "_z")["tile_id"])
        top = cand[cand["tile_id"].isin(top_ids)].assign(pick="top")
        rest = cand[~cand["tile_id"].isin(top_ids)]
        picks = pd.concat([top, rest.sample(min(n_random, len(rest)), random_state=seed).assign(pick="random")])
        if area == "occator":
            from frames import occator_box

            box = occator_box()
            lat, lon = (box[0] + box[1]) / 2, (box[2] + box[3]) / 2
            d2 = (sub["lat_c"] - lat) ** 2 + ((sub["lon_c"] - lon) * np.cos(np.radians(lat))) ** 2
            square = sub.loc[[d2.idxmin()]]
            if not picks["tile_id"].isin(square["tile_id"]).any():
                picks = pd.concat([picks, square.assign(pick="square")])
    picks = picks.to_dict("records")
    used = {r["tile_id"] for r in picks}
    others = [r for r in sub.to_dict("records") if r["tile_id"] not in used] if area != "ahuna" else picks
    plan = _fake_plan(others, n_fake, recall, rng)
    crops = frame_crops("ahuna", picks + [r for r, _ in plan]) if area == "ahuna" else None

    def images(r):
        tile = get_tile(r, maps)
        suns = [(r["sun_az"], r["sun_el"])]
        if crops is None:
            return [tile], suns
        frame, sun = crops.get(r["tile_id"], (np.full_like(tile, np.nan), suns[0]))
        return [tile, frame], suns + [sun]

    items = [{"images": images(r)[0], "m_per_px": r["m_per_px"], "tile_id": r["tile_id"], "kind": "real",
              "pick": r["pick"]} for r in picks]
    items += [_fake_item(r, c, *images(r)) for r, c in plan]
    if crops is not None:
        print(f"tiles without a qualifying single frame: {sum(r['tile_id'] not in crops for r in picks)}")
    return make_sheets(items, area)


# ---------------------------------------------------------------- merge

MAX_CORRECTED = 0.02  # share of misread IDs above which a reviewer is rejected


def one_slip(a: str, b: str) -> bool:
    """One wrong character, or two neighbouring characters swapped."""
    d = [i for i, (x, y) in enumerate(zip(a, b)) if x != y]
    if len(a) != len(b):
        return False
    return len(d) == 1 or (len(d) == 2 and d[1] == d[0] + 1 and a[d[0]] == b[d[1]] and a[d[1]] == b[d[0]])


def fix_ids(ids: pd.Series, want: set[str]) -> tuple[pd.Series, dict[str, str]]:
    """Repair misread IDs: one slip, and exactly one missing ID it can be (and vice versa).

    An invented ID has a chance of about 1 in 10,000 of landing that close to any of 1,000 real ones."""
    bad, missing = sorted(set(ids) - want), sorted(want - set(ids))
    near = {b: [m for m in missing if one_slip(m, b)] for b in bad}
    claimed = [m for ms in near.values() for m in ms]
    fixed = {b: ms[0] for b, ms in near.items() if len(ms) == 1 and claimed.count(ms[0]) == 1}
    return ids.replace(fixed), fixed


def merge_reviews(key: pd.DataFrame, reviews: dict[str, pd.DataFrame]) -> tuple[pd.DataFrame, dict]:
    """reviews: reviewer name -> rows of tile_id (the printed ID), class, confidence, note.

    Every printed ID must be there exactly once: a reviewer who did not look at a sheet tends to
    invent IDs, and those rows would otherwise vanish in the join."""
    merged, summary = [], {}
    for name, rev in reviews.items():
        want = set(key["blind_id"])
        ids, fixed = fix_ids(rev["tile_id"], want)
        rev = rev.assign(tile_id=ids)
        bad = sorted(set(ids) - want)
        if bad or set(ids) != want or ids.duplicated().any() or len(fixed) > MAX_CORRECTED * len(want):
            raise ValueError(f"{name}: {len(bad)} IDs not on the sheets {bad[:5]}, {len(want - set(ids))} missing, "
                             f"{int(ids.duplicated().sum())} repeated, {len(fixed)} misread; do not use this reviewer")
        m = key.merge(rev.rename(columns={"tile_id": "blind_id"}), on="blind_id", how="left")
        m["reviewer"] = name
        merged.append(m)
        art = m["class"].eq("artificial-looking")
        cand = m["class"].isin(["artificial-looking", "unclear"])
        big = m["kind"].eq("fake") & (m.get("fake_long_side", pd.Series(0, m.index)) >= 8)

        def rate(flag, sel):
            return round(float(flag[sel].mean()), 4) if sel.any() else None

        summary[name] = {
            "labelled": int(m["class"].notna().sum()), "of": len(m),
            "ids_corrected": fixed,
            "artificial_rate_random_real": rate(art, m["pick"].eq("random")),
            "artificial_rate_all_real": rate(art, m["kind"].eq("real")),
            "candidate_rate_all_real": rate(cand, m["kind"].eq("real")),
            "fake_recall_ge8px": rate(art, big),
            "fake_recall_ge8px_incl_unclear": rate(cand, big),
            "fake_recall_by_type": {t: rate(art, m["fake_type"].eq(t)) for t in m.get("fake_type", pd.Series()).dropna().unique()},
        }
    return pd.concat(merged, ignore_index=True), summary


def _read_reviews(folders: str) -> dict[str, pd.DataFrame]:
    out = {}
    for part in folders.split(","):
        p = Path(part)
        files = sorted(p.glob("*.csv")) if p.is_dir() else [p]
        out[p.name] = pd.concat([pd.read_csv(f, dtype={"tile_id": str}) for f in files], ignore_index=True)
        out[p.name]["tile_id"] = out[p.name]["tile_id"].str.strip().str.upper()  # printed IDs are upper case
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["practice", "practice2", "review", "merge"])
    ap.add_argument("--area", choices=["global", "region", "ahuna", "occator"])
    ap.add_argument("--open-main", action="store_true")
    ap.add_argument("--key", type=Path)
    ap.add_argument("--reviews", help="comma-separated reviewer folders (one per reviewer) or CSV files")
    a = ap.parse_args()
    if a.cmd == "merge":
        import json

        merged, summary = merge_reviews(pd.read_csv(a.key, dtype={"blind_id": str}), _read_reviews(a.reviews))
        out = a.key.with_name(a.key.stem + "_merged.csv")
        merged.to_csv(out, index=False)
        print(json.dumps(summary, indent=1))
        print("merged ->", out)
        return
    if a.cmd == "review":
        if not a.open_main:
            raise SystemExit("review sets use main-sample tiles; pass --open-main (after the freeze)")
        key, name = build_review(a.area), a.area
    else:
        key, name = build_practice(27 if a.cmd == "practice2" else 26), a.cmd
    print(f"{len(key)} tiles ({key['kind'].value_counts().to_dict()}) on {key['sheet'].nunique()} sheets")
    print(f"sheets: {SHEET_ROOT / name}  key: {KEY_DIR / (name + '.csv')}")


if __name__ == "__main__":
    main()

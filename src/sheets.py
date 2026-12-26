"""Blind review contact sheets and reviewer merge (plan 3.6).

Usage:
    python src/sheets.py practice [--out review/sheets/practice] [--key data/review_keys/practice_key.csv]
    python src/sheets.py merge --key data/review_keys/practice_key.csv --reviews review/r1/,review/r2/

Sheets hold 16 tiles as a 4 x 4 grid of 256 px panels in a 1024 x 1024 PNG, each with a
1-99% stretch, a random 6-character ID and a 1 km scale bar, north up, no scores. The key
mapping blind IDs to tiles/fakes is written to data/review_keys/, never next to the sheets.
Two-panel Ahuna-box sheets (8 tiles, DLR mosaic | best single frame) use data/proj/<area>.
"""
from __future__ import annotations

import argparse
import string
from pathlib import Path

import numpy as np
import pandas as pd
from PIL import Image, ImageDraw

from detect import stretch01
from pds import ROOT

SHEETS_PER = 16
ALPHABET = string.ascii_uppercase + string.digits


def random_ids(n: int, seed: int = 26, length: int = 6) -> list[str]:
    rng = np.random.default_rng(seed)
    seen = set()
    out = []
    while len(out) < n:
        s = "".join(rng.choice(list(ALPHABET), size=length))
        if s not in seen:
            seen.add(s)
            out.append(s)
    return out


def panel_image(arr: np.ndarray, m_per_px: float, size: int = 256) -> Image.Image:
    a = stretch01(arr)
    img = Image.fromarray((a * 255).astype(np.uint8), mode="L").resize((size, size), Image.BILINEAR).convert("RGB")
    d = ImageDraw.Draw(img)
    bar = int(round(1000.0 / m_per_px * size / arr.shape[1])) if arr.shape[1] else 28
    bar = max(4, min(bar, size - 8))
    d.rectangle([4, size - 12, 4 + bar, size - 8], fill=(255, 255, 255))
    return img


def make_sheets(items: list[dict], outdir: Path, key_path: Path, seed: int = 26) -> pd.DataFrame:
    """items: dicts with tile_id, kind (real/fake), fake info, image (ndarray), m_per_px."""
    outdir.mkdir(parents=True, exist_ok=True)
    key_path.parent.mkdir(parents=True, exist_ok=True)
    ids = random_ids(len(items), seed=seed)
    rows = []
    for s in range(0, len(items), SHEETS_PER):
        sheet = Image.new("RGB", (1024, 1024), (0, 0, 0))
        sheet_no = s // SHEETS_PER + 1
        for j, item in enumerate(items[s:s + SHEETS_PER]):
            r, c = divmod(j, 4)
            pan = panel_image(item["image"], float(item["m_per_px"]))
            sheet.paste(pan, (c * 256, r * 256))
            rows.append({"blind_id": ids[s + j], "sheet": f"sheet{sheet_no:03d}.png",
                         "tile_id": item["tile_id"], "kind": item["kind"],
                         "fake_type": item.get("fake_type", ""), "fake_size": item.get("fake_size", ""),
                         "fake_contrast": item.get("fake_contrast", ""), "area": item.get("area", "")})
        sheet.save(outdir / f"sheet{sheet_no:03d}.png")
    key = pd.DataFrame(rows)
    key.to_csv(key_path, index=False)
    return key


def make_box_sheets(items: list[dict], outdir: Path, key_rows: list[dict], seed: int = 27) -> pd.DataFrame:
    """8 tiles per sheet, two 256 px panels each (DLR mosaic | single frame), 2 x 4 layout."""
    outdir.mkdir(parents=True, exist_ok=True)
    ids = random_ids(len(items), seed=seed)
    rows = []
    for s in range(0, len(items), 8):
        sheet = Image.new("RGB", (1024, 1024), (0, 0, 0))
        sheet_no = s // 8 + 1
        for j, item in enumerate(items[s:s + 8]):
            row, col = divmod(j, 2)
            x0, y0 = col * 512, row * 256
            for k, key_img in enumerate(("dlr", "frame")):
                pan = panel_image(item[key_img], float(item["m_per_px"]))
                sheet.paste(pan, (x0 + k * 256, y0))
            rows.append({"blind_id": ids[s + j], "sheet": f"boxsheet{sheet_no:03d}.png",
                         "tile_id": item["tile_id"], "kind": item.get("kind", "real"),
                         "fake_type": item.get("fake_type", ""), "fake_size": item.get("fake_size", ""),
                         "fake_contrast": item.get("fake_contrast", ""), "area": item.get("area", "")})
        sheet.save(outdir / f"boxsheet{sheet_no:03d}.png")
    return pd.DataFrame(rows)


def merge_reviews(key_path: Path, review_csvs: list[Path]) -> tuple[pd.DataFrame, dict]:
    key = pd.read_csv(key_path)
    frames = []
    for p in review_csvs:
        r = pd.read_csv(p)
        r["reviewer"] = Path(p).parent.name or Path(p).stem
        frames.append(r)
    lab = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
    merged = lab.merge(key, on="blind_id", how="left", suffixes=("", "_key"))
    summary = {}
    for rev, g in merged.groupby("reviewer"):
        reals = g[g["kind"] == "real"]
        fakes = g[g["kind"] == "fake"]
        big = fakes[pd.to_numeric(fakes.get("fake_size", pd.Series(dtype=float)), errors="coerce") >= 8] \
            if "fake_size" in fakes else fakes
        summary[str(rev)] = {
            "n_labelled": int(len(g)),
            "false_alarm_rate_real": float((reals["class"] == "artificial-looking").mean()) if len(reals) else None,
            "fake_recall_all": float((fakes["class"] == "artificial-looking").mean()) if len(fakes) else None,
            "fake_recall_ge8px": float((big["class"] == "artificial-looking").mean()) if len(big) else None,
        }
    return merged, summary


def build_practice_set(outdir: Path, key_path: Path, n_top: int = 80, n_random: int = 80, n_fakes: int = 80,
                       seed: int = 26) -> pd.DataFrame:
    from fakes import combo_label, fake_combos, render_fake
    from run_structures import area_table, ensure_sun
    from tiles import get_tile, open_products, load_table

    scores = pd.read_csv(ROOT / "results" / "practice" / "practice_scores.csv")
    for c in ("d1_z", "d2_z", "d3_z"):
        if c not in scores:
            scores[c] = 0.0
    scores["max_z"] = scores[["d1_z", "d2_z", "d3_z"]].max(axis=1)
    top = scores.nlargest(n_top, "max_z")
    rest = scores.drop(top.index)
    rnd = rest.sample(n=min(n_random, len(rest)), random_state=seed)
    chosen = pd.concat([top, rnd], ignore_index=True)
    table = load_table("global").set_index("tile_id")
    prods = open_products(("global",))
    items = []
    for r in chosen.itertuples():
        trow = table.loc[r.tile_id]
        img = get_tile(trow, prods)
        items.append({"tile_id": r.tile_id, "kind": "real", "image": img,
                      "m_per_px": float(r.m_per_px), "area": "practice"})
    # fakes: long side >= 8 px at +-30%, cycled over combos and base tiles
    combos = [c for c in fake_combos()
              if c.get("size", 0) >= 8 and abs(c.get("contrast", 0) or 0) == 0.3 and c["type"] != "glint"]
    sun_df = ensure_sun(load_table("global").query("practice").reset_index(drop=True), "practice")
    sun = sun_df.set_index("tile_id")
    rng = np.random.default_rng(seed)
    base_ids = list(chosen["tile_id"])
    for k in range(n_fakes):
        combo = combos[k % len(combos)]
        tid = base_ids[int(rng.integers(0, len(base_ids)))]
        trow = table.loc[tid]
        img = get_tile(trow, prods)
        srow = sun.loc[tid] if tid in sun.index else trow
        az = float(srow["sun_az"]) if "sun_az" in srow and np.isfinite(srow["sun_az"]) else 0.0
        el = float(srow["sun_el"]) if "sun_el" in srow and np.isfinite(srow["sun_el"]) else 45.0
        fake_img = render_fake(img, combo, az, el, float(trow["m_per_px"]))
        items.append({"tile_id": tid, "kind": "fake", "image": fake_img, "m_per_px": float(trow["m_per_px"]),
                      "area": "practice", "fake_type": combo["type"], "fake_size": combo["size"],
                      "fake_contrast": combo["contrast"]})
    rng.shuffle(items)
    return make_sheets(items, outdir, key_path, seed=seed)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("cmd", choices=["practice", "merge"])
    ap.add_argument("--out", type=Path, default=ROOT / "review" / "sheets" / "practice")
    ap.add_argument("--key", type=Path, default=ROOT / "data" / "review_keys" / "practice_key.csv")
    ap.add_argument("--reviews", default="", help="comma-separated reviewer CSV paths or folders")
    ap.add_argument("--merged-out", type=Path, default=None)
    args = ap.parse_args()
    if args.cmd == "practice":
        key = build_practice_set(args.out, args.key)
        print(f"built {len(key)} tiles: real={int((key['kind'] == 'real').sum())} fake={int((key['kind'] == 'fake').sum())}")
        print(f"sheets: {args.out}  key: {args.key}")
        return
    paths = []
    for part in args.reviews.split(","):
        p = Path(part.strip())
        if p.is_dir():
            paths += sorted(p.glob("*.csv"))
        elif p:
            paths.append(p)
    merged, summary = merge_reviews(args.key, paths)
    out = args.merged_out or (args.key.parent / "merged_reviews.csv")
    merged.to_csv(out, index=False)
    print(summary)
    print(f"merged -> {out} ({len(merged)} rows)")


if __name__ == "__main__":
    main()

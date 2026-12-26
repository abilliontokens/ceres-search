"""Blind review contact sheets, blind keys and reviewer merge (plan 3.6, 7).

Usage:
    python src/sheets.py practice                       # 160 practice tiles + 80 fakes
    python src/sheets.py practice2                      # after the rubric revision: 160 random + 80 fakes, new tiles
    python src/sheets.py trial --area haulani           # practice trial of the two-panel (Ahuna-box) format
    python src/sheets.py plan --area ahuna|occator|region   # tile, fake and sheet counts only, no images
    python src/sheets.py review --area ahuna|occator|region --open-main
    python src/sheets.py merge --key data/review_keys/ahuna.csv --reviews A=review/a1+review/a2,B=review/b1

Sheets: 16 tiles as 4 x 4 panels of 256 px (1024 x 1024 PNG), north up, 1-99% stretch,
random 6-character ID, 1 km bar, no scores, written to review/sheets/<set>/, with each quarter
also saved at twice the size (_q1.._q4). Two-panel sets (Ahuna box, Occator crater box, the
Haulani trial) hold 8 tiles per sheet: DLR mosaic | the single clear frame <= 40 m/px covering
>= 90% of the tile whose Sun azimuth differs most from the mosaic's (black where none exists).
The key (ID -> tile or fake, both panels' Sun, the frame used, the fake's place) goes to
data/review_keys/<set>.csv, never next to the sheets.

Review sets (no detector scores, no injection results): every tile of the area plus fakes on
a fixed ladder of sizes at +-30% (LADDER, 16 type-and-size combinations), the same number for
every combination, +30% and -30% split evenly. A fake is drawn on a copy of a tile that is also
shown untouched; the two never share a sheet or sit on neighbouring sheets. Ahuna box: 784
tiles + 160 fakes (10 per combination); Occator crater box (lat 15..25, lon 235..245): its
tiles + 64 fakes (4 per combination); Ahuna region: the non-overlapping 256 px global tiles
within 300 km of the summit outside the box, single panel, + 160 fakes (10 per combination).
Merge writes the recall per type, size and reviewer and the both-reviewer limits per size
(limits.py) to results/review/<set>_recall.csv and <set>_limits.csv.

Reviewer CSVs have columns tile_id,class,confidence,note where tile_id is the printed ID. A
reviewer may work in several batches: --reviews takes NAME=folder+folder+... per reviewer
(a bare folder is one reviewer named after it), each folder one batch. A batch with an invented
or repeated ID is void and named in the report so that its sheets can be redone; the other
batches stand. A structure candidate is a real tile every
reviewer labels artificial-looking; tiles labelled so by only one are listed, not candidates.
"""
from __future__ import annotations

import argparse
import json
import secrets
import string
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd
from PIL import Image, ImageDraw, ImageFont

from detect import DETECTORS, stretch01
from fakes import MIN_SUN_EL, fake_combos, height_m, long_side_px, placement, render_fake, seed_for, shadow_length_px
from limits import limit, size_limits
from pds import DATA, R_KM, ROOT
from tiles import REGIONAL_PX, Maps, fill_weak_sun, get_tile, tile_sun

SHEET_ROOT = ROOT / "review" / "sheets"
KEY_DIR = DATA / "review_keys"
FAKE_TYPES = ("block", "pad", "road", "grid", "lshape")
ALPHABET = "".join(c for c in string.ascii_uppercase + string.digits if c not in "0O1I")
PANELS = ("mosaic", "frame")
# Review fake ladder at +-30%: block and L-shape long side, pad diameter, road length, grid n x n.
LADDER = {"block": (4, 6, 8, 12, 16), "pad": (3, 5, 8, 12), "road": (20, 60, 150), "grid": (3, 5), "lshape": (6, 12)}
# (fakes per type-and-size combination of LADDER, two panels) per review set
REVIEW_SETS = {"ahuna": (10, True), "occator": (4, True), "region": (10, False)}
N_COMBOS = sum(map(len, LADDER.values()))  # 16
TWIN_GAP = 2  # a fake and its untouched tile are at least this many sheets apart
MAX_FRAME_M_PX = 40.0
# projection folders (data/proj/<name>) whose frames can give an area's second panels
PROJ_DIRS = {"occator": ("occator", "occatorbox")}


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


def separate_twins(items: list, per: int, rng, gap: int = TWIN_GAP, key=lambda it: it["tile_id"]) -> list:
    """items reordered so that items with the same key sit at least `gap` sheets of `per` apart.

    Random swaps that lower the number of conflicts, starting from the given (shuffled) order."""
    items = list(items)
    where: dict = defaultdict(set)
    for i, it in enumerate(items):
        where[key(it)].add(i)

    def conflicts(i: int) -> int:
        return sum(abs(j // per - i // per) < gap for j in where[key(items[i])] if j != i)

    for _ in range(200 * len(items) + 1000):
        bad = [i for i in range(len(items)) if len(where[key(items[i])]) > 1 and conflicts(i)]
        if not bad:
            return items
        i = bad[rng.randrange(len(bad))]
        j = rng.randrange(len(items))
        if key(items[i]) == key(items[j]):
            continue
        before = conflicts(i) + conflicts(j)
        ki, kj = key(items[i]), key(items[j])
        where[ki].remove(i), where[kj].remove(j)
        items[i], items[j] = items[j], items[i]
        where[kj].add(i), where[ki].add(j)
        if conflicts(i) + conflicts(j) >= before:
            where[kj].remove(i), where[ki].remove(j)
            items[i], items[j] = items[j], items[i]
            where[ki].add(i), where[kj].add(j)
    raise ValueError(f"could not keep repeated tiles {gap} sheets apart with {per} per sheet")


def make_sheets(items: list[dict], name: str) -> pd.DataFrame:
    """items: dicts with images (1 or 2 arrays), m_per_px and key fields. Shuffled (a fake and the
    untouched copy of its tile kept TWIN_GAP sheets apart), then IDs assigned."""
    two = len(items[0]["images"]) == 2
    per, cols = (8, 2) if two else (16, 4)
    out = SHEET_ROOT / name
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("sheet*.png"):
        old.unlink()
    rng = secrets.SystemRandom()
    rng.shuffle(items)
    items = separate_twins(items, per, rng)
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


# ---------------------------------------------------------------- fakes

def _fake_item(row: dict, combo: dict, images: list[np.ndarray], suns: list[tuple[float, float]]) -> dict:
    """One fake on every panel at the same ground position, each shadow cast by that panel's own Sun.

    The key gets the fake's place (tile pixel, grid line/sample for regional tiles, approximate
    lat/lon), its rotation, and per panel the drawn shadow length."""
    seed = seed_for(row["tile_id"], combo)
    m = row["m_per_px"]
    n = images[0].shape[0]
    cy, cx, angle = placement(images[0].shape, seed)
    lat = row["lat_c"] - np.degrees((cy - (n - 1) / 2) * m / 1000.0 / R_KM)
    lon = row["lon_c"] + np.degrees((cx - (n - 1) / 2) * m / 1000.0 / R_KM / max(np.cos(np.radians(lat)), 0.05))
    item = {"images": [render_fake(img, combo, az, el, m, seed) for img, (az, el) in zip(images, suns)],
            "m_per_px": m, "tile_id": row["tile_id"], "kind": "fake", "pick": "fake",
            "fake_type": combo["type"], "fake_size": combo["size"], "fake_long_side": long_side_px(combo),
            "fake_aspect": combo["aspect"], "fake_width": combo["width"], "fake_contrast": combo["contrast"],
            "fake_row": cy, "fake_col": cx, "fake_angle_deg": round(float(np.degrees(angle)), 2),
            "fake_lat": round(float(lat), 5), "fake_lon": round(float(lon) % 360.0, 5)}
    if pd.notna(row.get("line0", np.nan)):
        item |= {"fake_line": int(row["line0"]) + cy, "fake_samp": int(row["samp0"]) + cx}
    height = height_m(combo, m)
    for name, (_, el) in zip(PANELS, suns):
        item[f"fake_shadow_px_{name}"] = round(shadow_length_px(height, max(el, MIN_SUN_EL), m), 2) if height else 0.0
    return item


def practice_combos() -> dict[str, list[dict]]:
    """Practice rounds: every size with long side >= 8 px at +-30%."""
    return {t: [c for c in fake_combos() if c["type"] == t and abs(c["contrast"]) == 0.3 and long_side_px(c) >= 8]
            for t in FAKE_TYPES}


def ladder_plan(rows: list[dict], n_per_combo: int, rng) -> list[tuple[dict, dict]]:
    """n_per_combo fakes of every type-and-size combination of LADDER at +-30%, on distinct tiles drawn
    from rows. Within a combination the variants alternate in fake_combos order (sign first, then
    aspect or road width), so an even n_per_combo splits +30% and -30% evenly."""
    combos = []
    for t, sizes in LADDER.items():
        for s in sizes:
            variants = [c for c in fake_combos() if c["type"] == t and abs(c["contrast"]) == 0.3 and c["size"] == s]
            combos += [variants[v % len(variants)] for v in range(n_per_combo)]
    hosts = rng.choice(len(rows), size=len(combos), replace=len(combos) > len(rows))
    return [(rows[i], c) for i, c in zip(hosts, combos)]


def _fake_plan(rows: list[dict], n: int, combos: dict[str, list[dict]], rng) -> list[tuple[dict, dict]]:
    """Practice rounds: n (tile row, combo) pairs, types in turn, on distinct tiles; the k-th fake of
    a type takes that type's combo k (cyclically)."""
    base = rng.choice(len(rows), size=n, replace=n > len(rows))
    plan = []
    for k, i in enumerate(base):
        options = combos[FAKE_TYPES[k % 5]]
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
    for row, combo in _fake_plan(other, 80, practice_combos(), np.random.default_rng(seed)):
        items.append(_fake_item(row, combo, [get_tile(row, maps)], [(row["sun_az"], row["sun_el"])]))
    return make_sheets(items, name)


# ---------------------------------------------------------------- review sets

def frame_crops(area: str, rows: list[dict], max_m_px: float = MAX_FRAME_M_PX) -> dict[str, dict]:
    """tile_id -> {"crop", "sun": (azimuth, elevation), "product", "m_px", "time", "az_diff"} for the clear
    frame <= max_m_px covering >= 90% of the tile whose Sun azimuth differs most from the mosaic tile's.

    The crop sits on the tile's grid window, taken from the registered projection (the shift is already
    applied), so a pixel of the crop and of the mosaic tile is the same ground point. Sun direction at the
    tile centre from the frame's sub-solar point (sphere). Tiles without such a frame are absent; an area
    with no projected frames gives an empty dict."""
    from frames import index

    dirs = [DATA / "proj" / d for d in PROJ_DIRS.get(area, (area,)) if (DATA / "proj" / d / "index.csv").exists()]
    if not dirs:
        print(f"{area}: no projected frames under data/proj; second panels stay empty")
        return {}
    frames = pd.concat([pd.read_csv(d / "index.csv").assign(proj=str(d)) for d in dirs], ignore_index=True)
    frames = frames[(frames["status"] == "ok") & (frames["filter"] == 1) & (frames["m_px"] <= max_m_px)]
    geom = index().drop_duplicates("product").set_index("product")
    best: dict[str, dict] = {}
    for f in frames.to_dict("records"):
        sun_lat, sun_lon = geom.loc[f["product"], ["sun_lat", "sun_lon"]]
        l0, s0, h, w = int(f["line0"]), int(f["samp0"]), int(f["h"]), int(f["w"])
        hit = [r for r in rows if r["line0"] < l0 + h and r["line0"] + REGIONAL_PX > l0
               and r["samp0"] < s0 + w and r["samp0"] + REGIONAL_PX > s0]
        if not hit:
            continue
        with np.load(Path(f["proj"]) / f"{f['product']}.npz") as z:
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
            if r["tile_id"] not in best or diff > best[r["tile_id"]]["az_diff"]:
                best[r["tile_id"]] = {"crop": crop, "sun": (float(az), float(el)), "product": f["product"],
                                      "m_px": float(f["m_px"]), "time": f["time"], "az_diff": float(diff)}
    return best


def with_sun(rows: pd.DataFrame, maps: Maps) -> list[dict]:
    """Rows with the mosaic Sun of plan 3.3 (hillshade azimuth, weak tiles from their neighbours)."""
    sun = [tile_sun(r, get_tile(r, maps), maps) for r in rows.to_dict("records")]
    rows = rows.assign(sun_az=[s[0] for s in sun], sun_el=[s[1] for s in sun], sun_corr=[s[2] for s in sun])
    return fill_weak_sun(rows.reset_index(drop=True)).to_dict("records")


def review_items(area: str, picks: list[dict], n_per_combo: int, two_panel: bool, rng) -> list[dict]:
    """Every pick as a real item, plus n_per_combo fakes of each LADDER combination on copies of picked tiles.

    Two panels: fakes go on tiles that have a qualifying frame (if fewer than needed, on any tile)."""
    maps = Maps()
    crops = frame_crops(area, picks) if two_panel else {}
    if two_panel:
        print(f"{area}: {sum(r['tile_id'] not in crops for r in picks)} of {len(picks)} tiles without a qualifying frame")
    n_fake = N_COMBOS * n_per_combo
    hosts = [r for r in picks if r["tile_id"] in crops]
    if len(hosts) < n_fake:
        if two_panel:
            print(f"{area}: only {len(hosts)} tiles with a frame for {n_fake} fakes; fakes go on any tile")
        hosts = picks

    def build(r):
        tile = get_tile(r, maps)
        sun = (float(r["sun_az"]), float(r["sun_el"]))
        info = {"lat_c": r["lat_c"], "lon_c": r["lon_c"], "sun_az_mosaic": round(sun[0], 2),
                "sun_el_mosaic": round(sun[1], 2)}
        if not two_panel:
            return [tile], [sun], info
        c = crops.get(r["tile_id"])
        if c is None:
            return [tile, np.full_like(tile, np.nan)], [sun, sun], info | {"frame_product": ""}
        info |= {"frame_product": c["product"], "frame_m_px": round(c["m_px"], 2), "frame_time": c["time"],
                 "sun_az_frame": round(c["sun"][0], 2), "sun_el_frame": round(c["sun"][1], 2),
                 "sun_az_diff": round(c["az_diff"], 2)}
        return [tile, c["crop"]], [sun, c["sun"]], info

    items = []
    for r in picks:
        images, _, info = build(r)
        items.append({"images": images, "m_per_px": r["m_per_px"], "tile_id": r["tile_id"], "kind": "real",
                      "pick": "all", **info})
    for r, combo in ladder_plan(hosts, n_per_combo, rng):
        images, suns, info = build(r)
        items.append(_fake_item(r, combo, images, suns) | info)
    return items


def region_rows() -> pd.DataFrame:
    """Ahuna-region global tiles that do not overlap: every other latitude row of centres, and every
    other centre along each row (centres step by 128 true px, tiles are 256 px)."""
    from run_structures import area_table

    df = area_table("region")
    lats = np.sort(df["lat_c"].unique())
    keep_lat = set(lats[::2])
    parts = [g.sort_values("lon_c").iloc[::2] for lat, g in df.groupby("lat_c") if lat in keep_lat]
    return pd.concat(parts).reset_index(drop=True)


def review_rows(area: str) -> pd.DataFrame:
    """Tile table rows of a review set (metadata only), tiles over half missing dropped."""
    from run_structures import area_table

    df = region_rows() if area == "region" else area_table(area)
    return df[df["missing_frac"] < 0.5].reset_index(drop=True)


def plan_counts(area: str) -> dict:
    n_per_combo, two = REVIEW_SETS[area]
    rows = review_rows(area)
    from run_structures import area_table

    total = len(region_rows() if area == "region" else area_table(area))
    n = len(rows) + N_COMBOS * n_per_combo
    per = 8 if two else 16
    return {"area": area, "tiles": len(rows), "tiles_dropped_over_half_missing": total - len(rows),
            "fakes": N_COMBOS * n_per_combo, "fakes_per_type_and_size": n_per_combo, "panels": 2 if two else 1,
            "per_sheet": per, "sheets": -(-n // per)}


def build_review(area: str, seed: int = 26) -> pd.DataFrame:
    n_per_combo, two = REVIEW_SETS[area]
    picks = with_sun(review_rows(area), Maps())
    return make_sheets(review_items(area, picks, n_per_combo, two, np.random.default_rng(seed)), area)


def build_trial(area: str = "haulani", n_real: int = 24, n_per_combo: int = 1, seed: int = 26) -> pd.DataFrame:
    """The two-panel review format on a practice area: n_real random tiles that have a qualifying
    frame, with n_per_combo fakes of each ladder combination on copies of some of them."""
    from run_structures import area_table

    rows = area_table(area)
    rows = rows[rows["missing_frac"] < 0.5]
    rng = np.random.default_rng(seed)
    rows = rows.iloc[rng.permutation(len(rows))[:8 * n_real]]
    rows = with_sun(rows, Maps())
    have = frame_crops(area, rows)
    picks = [r for r in rows if r["tile_id"] in have][:n_real]
    return make_sheets(review_items(area, picks, n_per_combo, True, rng), f"{area}_2panel")


# ---------------------------------------------------------------- merge

MAX_CORRECTED = 0.02  # share of misread IDs above which a reviewer is rejected
ART = "artificial-looking"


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


def recall_table(key: pd.DataFrame, art: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(per type, long side and reviewer; both-reviewer limits per type and size) for the fakes labelled
    artificial-looking. Reviewer 'both' means every reviewer. Recall bounds, N_max, 'this size or
    larger' and the ladder average come from limits.py (limit, size_limits).
    art: blind_id x reviewer booleans."""
    fakes = key[key["kind"].eq("fake")].set_index("blind_id")
    if fakes.empty:
        return pd.DataFrame(), pd.DataFrame()
    flags = art.loc[fakes.index].assign(both=art.loc[fakes.index].all(axis=1))
    rows, pooled = [], []
    for t, gt in fakes.groupby("fake_type"):
        both = []
        for size, g in gt.groupby("fake_long_side"):
            for who in flags.columns:
                k, n = int(flags.loc[g.index, who].sum()), len(g)
                rows.append({"fake_type": t, "long_side_px": int(size), "reviewer": who, **limit(k, n)})
            both.append((int(size), int(flags.loc[g.index, "both"].sum()), len(g)))
        pooled += [{"fake_type": t, **r} for r in size_limits(both)]
    return pd.DataFrame(rows), pd.DataFrame(pooled)


MAX_BATCH_SHEETS = 5  # reviewers work in batches of at most this many sheets (providers fail above 5)


def check_batches(name: str, batches: list[tuple[str, pd.DataFrame]], key: pd.DataFrame,
                  max_sheets: int | None = MAX_BATCH_SHEETS) -> tuple[pd.DataFrame, dict, dict]:
    """One reviewer's batches -> (rows with repaired IDs, repairs, report per batch).

    A batch spans at most max_sheets sheets; a larger batch is refused outright (ValueError). None
    turns the cap off, for a reviewer table already assembled from small batches (the committed
    practice rounds). Misreads are repaired within each batch against the IDs of the sheets it covers.
    A batch with an invented ID (not on any sheet after repair) or a repeated ID is void and reported
    by name, so that its sheets can be redone; the other batches stand. The kept batches together must
    hold every printed ID exactly once, with at most MAX_CORRECTED of them repaired, or the reviewer
    cannot be used yet."""
    want = set(key["blind_id"])
    sheet_of = dict(zip(key["blind_id"], key["sheet"] if "sheet" in key else ["all"] * len(key)))
    kept, fixed_all, report = [], {}, {}
    for bname, df in batches:
        sheets = sorted({sheet_of[i] for i in df["tile_id"] if i in want})
        if max_sheets is not None and len(sheets) > max_sheets:
            raise ValueError(f"{name}: batch {bname} spans {len(sheets)} sheets, over the "
                             f"{max_sheets}-sheet batch limit; split it into batches of at most "
                             f"{max_sheets} sheets")
        ids, fixed = fix_ids(df["tile_id"], {i for i in want if sheet_of[i] in set(sheets)})
        invented, repeated = sorted(set(ids) - want), int(ids.duplicated().sum())
        if invented or repeated:
            report[bname] = (f"void: {len(invented)} invented IDs {invented[:5]}, {repeated} repeated; "
                             f"redo sheets {sheets}")
            continue
        report[bname] = f"ok: {len(ids)} IDs on {len(sheets)} sheets, {len(fixed)} misread repaired"
        kept.append(df.assign(tile_id=ids))
        fixed_all |= fixed
    rev = pd.concat(kept, ignore_index=True) if kept else pd.DataFrame(columns=["tile_id", "class"])
    missing = want - set(rev["tile_id"])
    repeated = int(rev["tile_id"].duplicated().sum())
    if missing or repeated or len(fixed_all) > MAX_CORRECTED * len(want):
        void = {b: s for b, s in report.items() if s.startswith("void")}
        raise ValueError(f"{name}: {len(missing)} IDs missing (sheets {sorted({sheet_of[i] for i in missing})[:12]}), "
                         f"{repeated} repeated across batches, {len(fixed_all)} misread; void batches {void}")
    return rev, fixed_all, report


def merge_reviews(key: pd.DataFrame, reviews: dict) -> tuple[pd.DataFrame, dict]:
    """reviews: reviewer name -> a list of (batch name, rows) as read from the batch folders, each batch
    at most MAX_BATCH_SHEETS sheets (see check_batches); or one table of rows, already assembled from
    batches, which is not capped (the committed practice rounds). Rows: tile_id (the printed ID),
    class, confidence, note.

    Every printed ID must be there exactly once: a reviewer who did not look at a sheet tends to
    invent IDs, and those rows would otherwise vanish in the join. Returns the long table (one row
    per ID and reviewer) and a summary with the structure candidates (real tiles every reviewer
    labels artificial-looking), the one-reviewer-only list, and the fake recall table."""
    merged, summary = [], {}
    for name, rev in reviews.items():
        whole = isinstance(rev, pd.DataFrame)
        batches = [(name, rev)] if whole else list(rev)
        rev, fixed, report = check_batches(name, batches, key, None if whole else MAX_BATCH_SHEETS)
        m = key.merge(rev.rename(columns={"tile_id": "blind_id"}), on="blind_id", how="left")
        m["reviewer"] = name
        merged.append(m)
        art = m["class"].eq(ART)
        cand = m["class"].isin([ART, "unclear"])
        big = m["kind"].eq("fake") & (m.get("fake_long_side", pd.Series(0, m.index)) >= 8)

        def rate(flag, sel):
            return round(float(flag[sel].mean()), 4) if sel.any() else None

        summary[name] = {
            "labelled": int(m["class"].notna().sum()), "of": len(m), "ids_corrected": fixed, "batches": report,
            "artificial_rate_random_real": rate(art, m["pick"].eq("random")) if "pick" in m else None,
            "artificial_rate_all_real": rate(art, m["kind"].eq("real")),
            "candidate_rate_all_real": rate(cand, m["kind"].eq("real")),
            "fake_recall_ge8px": rate(art, big),
            "fake_recall_ge8px_incl_unclear": rate(cand, big),
            "fake_recall_by_type": {t: rate(art, m["fake_type"].eq(t))
                                    for t in m.get("fake_type", pd.Series(dtype=object)).dropna().unique()},
        }
    long = pd.concat(merged, ignore_index=True)
    art = long.assign(a=long["class"].eq(ART)).pivot(index="blind_id", columns="reviewer", values="a")[list(reviews)]
    n_art = art.sum(axis=1)
    k = key.set_index("blind_id")
    real = k["kind"].eq("real")
    cols = [c for c in ("tile_id", "sheet", "lat_c", "lon_c") if c in k.columns]

    def listing(sel):
        out = k.loc[sel[sel].index, cols].reset_index()
        out["artificial_by"] = [",".join(art.columns[art.loc[b]]) for b in out["blind_id"]]
        return out.to_dict("records")

    both = real & n_art.eq(len(reviews)).reindex(k.index)
    one = real & n_art.between(1, len(reviews) - 1).reindex(k.index)
    summary["structure_candidates"] = {"rule": f"real tile labelled {ART} by every reviewer",
                                       "n": int(both.sum()), "tiles": listing(both)}
    summary["one_reviewer_only"] = {"n": int(one.sum()), "tiles": listing(one), "note": "listed, not candidates"}
    rec, pooled = recall_table(key, art)
    summary["fake_recall"] = rec.to_dict("records")
    summary["limits_both"] = pooled.to_dict("records")
    return long, summary


def _read_reviews(spec: str) -> dict[str, list[tuple[str, pd.DataFrame]]]:
    """spec: comma-separated reviewers, each NAME=PATH+PATH+... or one PATH (named after it).
    Each PATH (a folder of CSVs or one CSV file) is one batch."""
    out = {}
    for part in spec.split(","):
        name, _, paths = part.rpartition("=")
        paths = [Path(p) for p in paths.split("+")]
        out[name or paths[0].name] = batches = []
        for p in paths:
            files = sorted(p.glob("*.csv")) if p.is_dir() else [p]
            df = pd.concat([pd.read_csv(f, dtype={"tile_id": str}) for f in files], ignore_index=True)
            df["tile_id"] = df["tile_id"].str.strip().str.upper()  # printed IDs are upper case
            batches.append((str(p), df))
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["practice", "practice2", "trial", "plan", "review", "merge"])
    ap.add_argument("--area")
    ap.add_argument("--open-main", action="store_true")
    ap.add_argument("--key", type=Path)
    ap.add_argument("--reviews", help="NAME=folder+folder,NAME=folder (folders or CSV files per reviewer)")
    a = ap.parse_args()
    if a.cmd == "merge":
        merged, summary = merge_reviews(pd.read_csv(a.key, dtype={"blind_id": str}), _read_reviews(a.reviews))
        out = a.key.with_name(a.key.stem + "_merged.csv")
        merged.to_csv(out, index=False)
        res = ROOT / "results" / "review"
        res.mkdir(parents=True, exist_ok=True)
        pd.DataFrame(summary["fake_recall"]).to_csv(res / f"{a.key.stem}_recall.csv", index=False)
        pd.DataFrame(summary["limits_both"]).to_csv(res / f"{a.key.stem}_limits.csv", index=False)
        a.key.with_name(a.key.stem + "_summary.json").write_text(json.dumps(summary, indent=1, default=str))
        print(json.dumps({k: v for k, v in summary.items() if k not in ("fake_recall", "limits_both")}, indent=1,
                         default=str))
        print(pd.DataFrame(summary["limits_both"]).to_string(index=False))
        print(f"recall and limits -> {res}")
        print("merged ->", out)
        return
    if a.cmd == "plan":
        if a.area not in REVIEW_SETS:
            raise SystemExit(f"--area must be one of {sorted(REVIEW_SETS)}")
        print(json.dumps(plan_counts(a.area)))
        return
    if a.cmd == "trial":
        if a.area != "haulani":
            raise SystemExit("the trial runs on the practice area haulani only")
        key, name = build_trial(a.area), f"{a.area}_2panel"
    elif a.cmd == "review":
        if a.area not in REVIEW_SETS:
            raise SystemExit(f"--area must be one of {sorted(REVIEW_SETS)}")
        if not a.open_main:
            raise SystemExit("review sets use main-sample tiles; pass --open-main (after the freeze)")
        key, name = build_review(a.area), a.area
    else:
        key, name = build_practice(27 if a.cmd == "practice2" else 26), a.cmd
    print(f"{len(key)} tiles ({key['kind'].value_counts().to_dict()}) on {key['sheet'].nunique()} sheets")
    print(f"sheets: {SHEET_ROOT / name}  key: {KEY_DIR / (name + '.csv')}")


if __name__ == "__main__":
    main()

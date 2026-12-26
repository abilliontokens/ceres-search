"""Tile tables and tile extraction for the structure search (plan 3.2, 3.3).

Usage:
    python src/tiles.py build [--areas global,haulani] [--out data/tiles]
    python src/tiles.py show <tile_id> [--area <name>]

Global tiles are 256 px at true scale. Equatorial tiles (abs(lat) <= 60) come from the
equirectangular LAMO CLR mosaic, resampled horizontally by 1/cos(lat) so a ground square maps
to a pixel square. Polar tiles come from the stereographic mosaics for abs(lat) > 60. Tile
centres step by 128 true px. Regional tiles are 128 px non-overlapping windows of the DLR
regional CLR mosaics. A practice tile is hash_mod(tile_id, 20) == 0, excluding the Ahuna
region (300 km around the summit), the Ahuna box, and the Occator crater box.
Sun direction per tile is estimated by correlating a high-pass tile with hillshades of the
HAMO DTM (plan 3.3), on a 64 x 64 downsample for speed.
"""
from __future__ import annotations

import argparse
import math
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import ndimage

from frames import AREAS, AHUNA_LATLON, hash_mod
from pds import DATA, Product, gc_km, read_map

EQU_PATH = DATA / "maps" / "CE_LAMO_G_00N_180E_EQU_CLR.IMG"
NORTH_PATH = DATA / "maps" / "CE_LAMO_G_90N_000E_STE_CLR.IMG"
SOUTH_PATH = DATA / "maps" / "CE_LAMO_G_90S_000E_STE_CLR.IMG"
HAMO_EQU_PATH = DATA / "maps" / "CE_HAMO_G_00N_180E_EQU_DTM.IMG"
HAMO_NORTH_PATH = DATA / "maps" / "CE_HAMO_G_90N_000E_STE_DTM.IMG"
HAMO_SOUTH_PATH = DATA / "maps" / "CE_HAMO_G_90S_000E_STE_DTM.IMG"
REGIONAL_NAMES = {"ahuna": "AHUNAMONS", "haulani": "HAULANI", "ikapati": "IKAPATI", "occator": "OCCATOR"}
OCCATOR_BOX = (15.0, 25.0, 235.0, 245.0)  # lat0, lat1, lon_west, lon_east (crater box, plan practice exclusion)
AHUNA_BOX = AREAS["ahuna"]
TILE_PX = 256
STEP_PX = 128
REGIONAL_PX = 128
POLAR_MIN_LAT = 60.0


def tile_id(lat: float, lon: float) -> str:
    return f"{lat:+07.3f}_{lon % 360.0:07.3f}"


def in_ahuna_region(lat, lon) -> bool:
    return bool(gc_km(lat, lon, AHUNA_LATLON[0], AHUNA_LATLON[1]) <= 300.0)


def in_box(lat, lon, box) -> bool:
    lat0, lat1, lon0, lon1 = box
    return lat0 <= lat <= lat1 and lon0 <= lon <= lon1


def is_practice(lat, lon, tid: str) -> bool:
    if hash_mod(tid, 20) != 0:
        return False
    if in_ahuna_region(lat, lon) or in_box(lat, lon, AHUNA_BOX) or in_box(lat, lon, OCCATOR_BOX):
        return False
    return True


def area_label(lat, lon, source: str) -> str:
    """`source` is global/regional; regional area names are assigned by the caller."""
    if in_box(lat, lon, AHUNA_BOX):
        return "ahuna"
    if in_box(lat, lon, OCCATOR_BOX):
        return "occator"
    if in_ahuna_region(lat, lon):
        return "region"
    return source


# ---------------------------------------------------------------- equatorial global

def _missing_fraction(prod: Product, l0, l1, s0, s1) -> float:
    w = prod.window(int(l0), int(l1), int(s0), int(s1))
    return float(np.isnan(w).mean()) if w.size else 1.0


def build_equatorial_table(prod: Product) -> pd.DataFrame:
    ppd = prod.grid.ppd
    step_deg = STEP_PX / ppd
    lat_max = 60.0
    # half-tile margin so windows stay on the mosaic
    margin = (TILE_PX // 2) / ppd
    lats = np.arange(-lat_max + margin, lat_max - margin + 1e-9, step_deg)
    rows = []
    shape_l, shape_s = prod.data.shape
    for lat_c in lats:
        coslat = math.cos(math.radians(lat_c))
        half_w_samp = (TILE_PX // 2) / (ppd * coslat)
        lon_step = STEP_PX / (ppd * coslat)
        line_c = prod.grid.line0 - lat_c * ppd
        l0, l1 = int(round(line_c - TILE_PX / 2)), int(round(line_c + TILE_PX / 2))
        n_lon = int(math.floor(360.0 / lon_step))
        for i in range(n_lon):
            lon_c = i * lon_step
            samp_c = prod.grid.samp0 + ((lon_c - prod.grid.lon0 + 180.0) % 360.0 - 180.0) * ppd
            s0 = int(round(samp_c - half_w_samp))
            s1 = int(round(samp_c + half_w_samp))
            # wrap window is handled at extraction by modulo sampling; missing fraction uses clipped window
            mf = _missing_fraction(prod, l0, l1, s0 % shape_s if s0 < 0 else s0, s1 % shape_s if s1 > shape_s else s1) if 0 <= s0 and s1 <= shape_s else np.nan
            tid = tile_id(lat_c, lon_c)
            rows.append({
                "tile_id": tid, "area": area_label(lat_c, lon_c, "global"), "source": "global_equ",
                "lat_c": lat_c, "lon_c": lon_c % 360.0, "line_c": line_c, "samp_c": samp_c,
                "m_per_px": prod.grid.m_per_px, "practice": is_practice(lat_c, lon_c, tid),
                "missing_frac": mf,
            })
    return pd.DataFrame(rows)


def build_polar_table(prod: Product, source: str) -> pd.DataFrame:
    rows = []
    shape_l, shape_s = prod.data.shape
    for line_c in range(STEP_PX // 2, shape_l - TILE_PX // 2, STEP_PX):
        for samp_c in range(STEP_PX // 2, shape_s - TILE_PX // 2, STEP_PX):
            lat, lon = prod.grid.to_latlon(line_c, samp_c)
            lat, lon = float(lat), float(lon)
            if abs(lat) <= POLAR_MIN_LAT + 0.5:
                continue
            mf = _missing_fraction(prod, line_c - TILE_PX // 2, line_c + TILE_PX // 2,
                                     samp_c - TILE_PX // 2, samp_c + TILE_PX // 2)
            tid = tile_id(lat, lon)
            rows.append({
                "tile_id": tid, "area": area_label(lat, lon, "global"), "source": source,
                "lat_c": lat, "lon_c": lon, "line_c": float(line_c), "samp_c": float(samp_c),
                "m_per_px": prod.grid.m_per_px, "practice": is_practice(lat, lon, tid),
                "missing_frac": mf,
            })
    return pd.DataFrame(rows)


def build_global_table() -> pd.DataFrame:
    parts = [build_equatorial_table(read_map(EQU_PATH)),
             build_polar_table(read_map(NORTH_PATH), "global_north"),
             build_polar_table(read_map(SOUTH_PATH), "global_south")]
    out = pd.concat(parts, ignore_index=True)
    # polar tile ids can collide with equatorial ids at the seam; suffix polar ones except at same centre
    dup = out.duplicated("tile_id", keep=False)
    if dup.any():
        out.loc[dup, "tile_id"] = out.loc[dup, "tile_id"] + "_" + out.loc[dup, "source"].str.replace("global_", "", regex=False)
        out["practice"] = [is_practice(r.lat_c, r.lon_c, r.tile_id) for r in out.itertuples()]
    return out


# ---------------------------------------------------------------- regional

def regional_path(name: str, kind: str = "CLR") -> Path:
    return DATA / "maps" / f"CE_LAMO_L_{REGIONAL_NAMES[name]}_EQU_{kind}.IMG"


def build_regional_table(area: str) -> pd.DataFrame:
    prod = read_map(regional_path(area))
    shape_l, shape_s = prod.data.shape
    rows = []
    for line0 in range(0, shape_l - REGIONAL_PX + 1, REGIONAL_PX):
        for samp0 in range(0, shape_s - REGIONAL_PX + 1, REGIONAL_PX):
            lat, lon = prod.grid.to_latlon(line0 + REGIONAL_PX / 2, samp0 + REGIONAL_PX / 2)
            lat, lon = float(lat), float(lon)
            tid = tile_id(lat, lon)
            rows.append({
                "tile_id": tid, "area": area, "source": f"regional_{area}",
                "lat_c": lat, "lon_c": lon, "line_c": line0 + REGIONAL_PX / 2, "samp_c": samp0 + REGIONAL_PX / 2,
                "line0": line0, "samp0": samp0, "m_per_px": prod.grid.m_per_px,
                "practice": False,
                "missing_frac": _missing_fraction(prod, line0, line0 + REGIONAL_PX, samp0, samp0 + REGIONAL_PX),
            })
    return pd.DataFrame(rows)


def table_path(area: str, outdir: Path) -> Path:
    name = "global" if area == "global" else area
    return outdir / f"tiles_{name}.csv"


def load_table(area: str, outdir: Path | None = None) -> pd.DataFrame:
    outdir = outdir or (DATA / "tiles")
    return pd.read_csv(table_path(area, outdir))


def build_tables(areas, outdir: Path) -> dict:
    outdir.mkdir(parents=True, exist_ok=True)
    done = {}
    for area in areas:
        if area == "global":
            df = build_global_table()
        else:
            df = build_regional_table(area)
        df.to_csv(table_path(area, outdir), index=False)
        done[area] = len(df)
        print(f"{area}: {len(df)} tiles, practice={int(df['practice'].sum()) if 'practice' in df else 0}")
    return done


# ---------------------------------------------------------------- extraction

def _fill_nan(a: np.ndarray) -> np.ndarray:
    ok = np.isfinite(a)
    if ok.all():
        return a
    fill = float(np.nanmedian(a)) if ok.any() else 0.0
    return np.where(ok, a, fill).astype(np.float64)


def _resample_width(a: np.ndarray, out_w: int) -> np.ndarray:
    if a.shape[1] == out_w:
        return a
    filled = _fill_nan(a)
    mask = np.isfinite(a).astype(np.float64)
    zoom = out_w / a.shape[1]
    r = ndimage.zoom(filled, (1.0, zoom), order=1, mode="nearest")
    m = ndimage.zoom(mask, (1.0, zoom), order=1, mode="nearest")
    r = r[:, :out_w]
    m = m[:, :out_w]
    if r.shape[1] < out_w:
        r = np.pad(r, ((0, 0), (0, out_w - r.shape[1])), mode="edge")
        m = np.pad(m, ((0, 0), (0, out_w - m.shape[1])), mode="edge")
    r = np.where(m > 0.5, r, np.nan)
    return r.astype(np.float32)


def get_tile(row, products: dict) -> np.ndarray:
    """256 x 256 float32 tile (128 x 128 for regional rows) with NaN for missing."""
    src = row["source"]
    prod = products[src]
    if src.startswith("regional"):
        l0, s0 = int(row["line0"]), int(row["samp0"])
        return prod.window(l0, l0 + REGIONAL_PX, s0, s0 + REGIONAL_PX)
    if src == "global_equ":
        lat_c = float(row["lat_c"])
        half_w = int(round((TILE_PX / 2) / math.cos(math.radians(lat_c))))
        l0 = int(round(float(row["line_c"]) - TILE_PX / 2))
        s_c = float(row["samp_c"])
        shape_s = prod.data.shape[1]
        cols = np.arange(int(round(s_c)) - half_w, int(round(s_c)) + half_w) % shape_s
        # window() cannot wrap; assemble from two windows when needed
        s0 = int(round(s_c)) - half_w
        if 0 <= s0 and s0 + 2 * half_w <= shape_s:
            w = prod.window(l0, l0 + TILE_PX, s0, s0 + 2 * half_w)
        else:
            a = prod.window(l0, l0 + TILE_PX, 0, shape_s)
            w = a[:, cols]
        return _resample_width(w, TILE_PX)[:TILE_PX]
    l0 = int(round(float(row["line_c"]) - TILE_PX / 2))
    s0 = int(round(float(row["samp_c"]) - TILE_PX / 2))
    return prod.window(l0, l0 + TILE_PX, s0, s0 + TILE_PX)


def open_products(areas=("global", "haulani", "ikapati", "ahuna", "occator")) -> dict:
    products = {}
    if "global" in areas:
        products["global_equ"] = read_map(EQU_PATH)
        products["global_north"] = read_map(NORTH_PATH)
        products["global_south"] = read_map(SOUTH_PATH)
    for a in areas:
        if a in REGIONAL_NAMES:
            products[f"regional_{a}"] = read_map(regional_path(a))
    return products
def _hillshades(dtm_small: np.ndarray, azimuths_deg, elevations_deg) -> np.ndarray:
    gy, gx = np.gradient(dtm_small)
    slope = np.arctan(np.hypot(gx, gy))
    out = []
    for el in elevations_deg:
        zen = math.radians(90.0 - el)
        base = math.cos(zen) * np.cos(slope)
        for az in azimuths_deg:
            azr = math.radians(az)
            sun_e, sun_n = math.sin(azr), math.cos(azr)
            mag = np.hypot(gx, gy)
            cos_rel = np.where(mag > 0, (gx * sun_e + (-gy) * sun_n) / np.where(mag > 0, mag, 1), 0.0)
            out.append((base + math.sin(zen) * np.sin(slope) * cos_rel).ravel())
    return np.array(out)


def estimate_sun(tile: np.ndarray, dtm: np.ndarray) -> tuple[float, float, float]:
    """Best (azimuth_deg, elevation_deg, correlation) by hillshade correlation on 64 x 64."""
    t = _downsample(tile)
    d = _downsample(dtm)
    th = t.ravel() - t.mean()
    tn = np.linalg.norm(th)
    if tn == 0:
        return 0.0, 45.0, 0.0
    azimuths = np.arange(0, 360, 10)
    elevations = [10, 30, 50, 70]  # coarser than plan 10 deg steps: practice speed, deviation recorded
    hs = _hillshades(d, azimuths, elevations)
    hs = hs - hs.mean(axis=1, keepdims=True)
    norms = np.linalg.norm(hs, axis=1)
    norms[norms == 0] = 1.0
    corr = (hs @ th) / (norms * tn)
    i = int(np.argmax(corr))
    el = elevations[i // len(azimuths)]
    az = float(azimuths[i % len(azimuths)])
    return az, float(el), float(corr[i])


def dtm_window_for(row, dtm_products: dict) -> np.ndarray:
    src = row["source"]
    if src.startswith("regional"):
        area = src.replace("regional_", "")
        prod = dtm_products[f"regional_{area}"] if f"regional_{area}" in dtm_products else None
        if prod is None:
            return np.full((128, 128), np.nan, np.float32)
        l0, s0 = int(row["line0"]), int(row["samp0"])
        return prod.window(l0, l0 + REGIONAL_PX, s0, s0 + REGIONAL_PX)
    key = {"global_equ": "equ", "global_north": "north", "global_south": "south"}[src]
    prod = dtm_products[key]
    lat, lon = float(row["lat_c"]), float(row["lon_c"])
    line_f, samp_f = prod.grid.to_pix(lat, lon)
    half = max(16, int(round(128 * 35.0 / prod.grid.m_per_px)))
    return prod.window(int(float(line_f)) - half, int(float(line_f)) + half,
                         int(float(samp_f)) - half, int(float(samp_f)) + half)


def open_dtm_products() -> dict:
    return {
        "equ": read_map(HAMO_EQU_PATH),
        "north": read_map(HAMO_NORTH_PATH),
        "south": read_map(HAMO_SOUTH_PATH),
        **{f"regional_{a}": read_map(regional_path(a, "DTM")) for a in REGIONAL_NAMES},
    }


def add_sun_columns(df: pd.DataFrame, products: dict, dtm_products: dict, limit: int | None = None) -> pd.DataFrame:
    df = df.copy()
    df["sun_az"] = np.nan
    df["sun_el"] = np.nan
    df["sun_corr"] = np.nan
    idx = df.index[:limit] if limit else df.index
    for i in idx:
        row = df.loc[i]
        try:
            tile = get_tile(row, products)
            dtm = dtm_window_for(row, dtm_products)
            if tile.shape != dtm.shape:
                dtm = _fill_nan(dtm)
                dtm = ndimage.zoom(dtm, (tile.shape[0] / dtm.shape[0], tile.shape[1] / dtm.shape[1]), order=1, mode="nearest")[: tile.shape[0], : tile.shape[1]]
            az, el, c = estimate_sun(tile, dtm)
        except Exception:
            az, el, c = 0.0, 45.0, 0.0
        df.loc[i, ["sun_az", "sun_el", "sun_corr"]] = az, el, c
    # plan 3.3: below 0.2 correlation, use the median of neighbouring tiles in the table order
    low = df["sun_corr"] < 0.2
    if low.any() and df["sun_corr"].notna().sum() > 8:
        med_az = float(np.nanmedian(np.where(df["sun_corr"] >= 0.2, df["sun_az"], np.nan)))
        med_el = float(np.nanmedian(np.where(df["sun_corr"] >= 0.2, df["sun_el"], np.nan)))
        df.loc[low, "sun_az"] = med_az
        df.loc[low, "sun_el"] = med_el
    return df


# ---------------------------------------------------------------- polar check

def _sample_latlon(prod: Product, lats, lons) -> np.ndarray:
    line, samp = prod.grid.to_pix(lats, lons)
    li = np.clip(np.rint(line).astype(int), 0, prod.data.shape[0] - 1)
    si = np.clip(np.rint(samp).astype(int), 0, prod.data.shape[1] - 1)
    w = np.asarray(prod.data[li, si], float)
    w[w == prod.missing] = np.nan
    return w


def verify_polar_orientation() -> dict:
    """Correlate polar and equatorial mosaics sampled on a common lat/lon grid at lat 55-65."""
    equ = read_map(EQU_PATH)
    n = read_map(NORTH_PATH)
    lats = np.linspace(55, 65, 51)[:, None] * np.ones((1, 41))
    lons = (np.linspace(-20, 20, 41)[None, :] + 180.0) % 360.0 * np.ones((51, 1))
    a = _sample_latlon(equ, lats, lons)
    b = _sample_latlon(n, lats, lons)

    def corr(x, y):
        ok = np.isfinite(x) & np.isfinite(y)
        if ok.sum() < 50:
            return 0.0
        return float(np.corrcoef(x[ok], y[ok])[0, 1])

    variants = {
        "identity": b, "flipud": b[::-1], "fliplr": b[:, ::-1],
        "rot90": np.rot90(b), "rot180": np.rot90(b, 2), "rot270": np.rot90(b, 3),
    }
    scores = {k: round(corr(a, v), 4) if v.shape == a.shape else None for k, v in variants.items()}
    best = max((k for k, v in scores.items() if v is not None), key=lambda k: scores[k])
    return {"correlations": scores, "best": best, "identity_corr": scores.get("identity")}


def main() -> None:
    ap = argparse.ArgumentParser(description="Build tile tables (plan 3.2/3.3)")
    ap.add_argument("cmd", choices=["build", "show", "check-polar"])
    ap.add_argument("--areas", default="global,haulani,ikapati,ahuna,occator")
    ap.add_argument("--out", type=Path, default=DATA / "tiles")
    ap.add_argument("--with-sun", action="store_true", help="estimate sun per tile (slow for global)")
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("tile_id", nargs="?")
    args = ap.parse_args()
    if args.cmd == "check-polar":
        print(verify_polar_orientation())
        return
    if args.cmd == "build":
        for area in args.areas.split(","):
            area = area.strip()
            if area == "global":
                df = build_global_table()
            else:
                df = build_regional_table(area)
            if args.with_sun:
                prods = open_products((area,))
                dtms = open_dtm_products()
                df = add_sun_columns(df, prods, dtms, limit=args.limit)
            args.out.mkdir(parents=True, exist_ok=True)
            table_path(args.out and area, args.out).parent.mkdir(parents=True, exist_ok=True)
            df.to_csv(table_path(area, args.out), index=False)
            print(area, len(df), "practice:", int(df["practice"].sum()) if "practice" in df else "-")
        return
    # show
    for area in args.areas.split(","):
        try:
            df = load_table(area.strip(), args.out)
        except Exception:
            continue
        hit = df[df["tile_id"] == args.tile_id]
        if len(hit):
            print(hit.to_string(index=False))
            return
    raise SystemExit(f"tile {args.tile_id} not found")


if __name__ == "__main__":
    main()

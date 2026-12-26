"""Tile tables, tile extraction and sun direction for the structure search (plan 3.2, 3.3).

Usage:
    python src/tiles.py build [--areas global,haulani,ikapati,ahuna,occator]
    python src/tiles.py check-polar

Every tile is returned north up, east right. Global tiles are 256 px at true scale: for
abs(lat) <= 60 from the equirectangular LAMO mosaic with columns resampled by cos(lat),
for abs(lat) > 60 sampled (rotated north up) from the polar stereographic mosaics.
Centres step by 128 true px. Regional tiles are non-overlapping 128 px windows of the DLR
mosaics. A practice tile is hash_mod(tile_id, 20) == 0, outside the Ahuna region, the
Ahuna box and the Occator crater box.
Sun azimuth per tile comes from hillshade correlation with the DTM (plan 3.3). The Lambert
hillshade does not constrain the elevation, so it is taken from the median incidence of
LAMO clear frames at the tile's latitude.
"""
from __future__ import annotations

import argparse
import math
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import ndimage

from frames import AHUNA_LATLON, AREAS, OCCATOR_BOX, REGION_KM, hash_mod
from pds import DATA, R_KM, Product, gc_km, read_map

TILE_PX = 256
STEP_PX = 128
REGIONAL_PX = 128
EQU_MAX_LAT = 60.0
REGIONAL_NAMES = {"ahuna": "AHUNAMONS", "haulani": "HAULANI", "ikapati": "IKAPATI", "occator": "OCCATOR"}
TILE_DIR = DATA / "tiles"
_GLOBAL = {"global_equ": "00N_180E_EQU", "global_north": "90N_000E_STE", "global_south": "90S_000E_STE"}
SUN_AZ = np.arange(0, 360, 10)
SUN_EL = np.arange(10, 90, 10)


def tile_id(lat: float, lon: float) -> str:
    return f"{lat:+07.3f}_{lon % 360.0:07.3f}"


def in_box(lat, lon, box) -> bool:
    return box[0] <= lat <= box[1] and box[2] <= lon <= box[3]


def area_label(lat: float, lon: float) -> str:
    if in_box(lat, lon, AREAS["ahuna"]):
        return "ahuna"
    if in_box(lat, lon, OCCATOR_BOX):
        return "occator"
    if gc_km(lat, lon, *AHUNA_LATLON) <= REGION_KM:
        return "region"
    return "global"


def is_practice(area: str, tid: str) -> bool:
    return area == "global" and hash_mod(tid, 20) == 0


def map_path(name: str, kind: str) -> Path:
    if name in _GLOBAL:
        res, what = ("LAMO", "CLR") if kind == "CLR" else ("HAMO", "DTM")
        return DATA / "maps" / f"CE_{res}_G_{_GLOBAL[name]}_{what}.IMG"
    return DATA / "maps" / f"CE_LAMO_L_{REGIONAL_NAMES[name.removeprefix('regional_')]}_EQU_{kind}.IMG"


class Maps(dict):
    """source name -> (mosaic Product, DTM Product), opened on first use."""

    def __missing__(self, source: str) -> tuple[Product, Product]:
        self[source] = (read_map(map_path(source, "CLR")), read_map(map_path(source, "DTM")))
        return self[source]


# ---------------------------------------------------------------- extraction

def _north_up_polar(prod: Product, line_c: float, samp_c: float, px: int, step: float) -> np.ndarray:
    """px x px north-up window of a polar map centred on (line_c, samp_c), sampling every `step` map px."""
    g = prod.grid
    sign = 1.0 if g.kind == "north" else -1.0
    nl, ns = sign * (g.line0 - line_c), sign * (g.samp0 - samp_c)
    norm = math.hypot(nl, ns)
    nl, ns = (nl / norm, ns / norm) if norm > 0 else (-1.0, 0.0)
    offs = (np.arange(px) - (px - 1) / 2.0) * step
    east, north = offs[None, :], -offs[:, None]
    lines = line_c + north * nl + east * ns
    samps = samp_c + north * ns - east * nl
    l0, l1 = int(np.floor(lines.min())), int(np.ceil(lines.max())) + 2
    s0, s1 = int(np.floor(samps.min())), int(np.ceil(samps.max())) + 2
    win = prod.window(l0, l1, s0, s1)
    ok = np.isfinite(win)
    coords = np.stack([lines - l0, samps - s0])
    val = ndimage.map_coordinates(np.where(ok, win, 0), coords, order=1, mode="nearest")
    wgt = ndimage.map_coordinates(ok.astype(np.float32), coords, order=1, mode="nearest")
    return np.where(wgt > 0.999, val, np.nan).astype(np.float32)


def _window_wrap(prod: Product, l0: int, l1: int, s0: int, s1: int) -> np.ndarray:
    """window() of a global equirectangular map, wrapping in longitude."""
    n = prod.data.shape[1]
    if 0 <= s0 and s1 <= n:
        return prod.window(l0, l1, s0, s1)
    k = s0 // n
    a, b = s0 - k * n, s1 - k * n
    if b <= n:
        return prod.window(l0, l1, a, b)
    return np.hstack([prod.window(l0, l1, a, n), prod.window(l0, l1, 0, b - n)])


def _cut(prod: Product, row, px: int, m_per_px: float) -> np.ndarray:
    """px x px north-up true-scale window of `prod`, `m_per_px` per output pixel, centred on the row."""
    g = prod.grid
    step = m_per_px / g.m_per_px  # map px per output px where the map is at true scale
    line_c, samp_c = (float(v) for v in g.to_pix(row["lat_c"], row["lon_c"]))
    if g.kind != "equ":
        # The polar grids are true scale at the pole; at latitude phi a map pixel covers
        # (1 + sin|phi|) / 2 of its nominal ground size (0.933 at 60 degrees).
        k = 2.0 / (1.0 + math.sin(math.radians(abs(float(row["lat_c"])))))
        return _north_up_polar(prod, line_c, samp_c, px, step * k)
    coslat = math.cos(math.radians(row["lat_c"]))
    h = int(round(px * step))
    w = int(round(px * step / coslat))
    l0, s0 = int(round(line_c - h / 2)), int(round(samp_c - w / 2))
    win = _window_wrap(prod, l0, l0 + h, s0, s0 + w)
    return resample(win, px, px)


def resample(a: np.ndarray, h: int, w: int) -> np.ndarray:
    """Bilinear resize that keeps missing pixels missing."""
    if a.shape == (h, w):
        return a
    ok = np.isfinite(a)
    zoom = (h / a.shape[0], w / a.shape[1])
    val = ndimage.zoom(np.where(ok, a, 0), zoom, order=1, mode="nearest", grid_mode=True)
    wgt = ndimage.zoom(ok.astype(np.float32), zoom, order=1, mode="nearest", grid_mode=True)
    return np.where(wgt > 0.5, val / np.maximum(wgt, 1e-6), np.nan).astype(np.float32)


def get_tile(row, maps: Maps) -> np.ndarray:
    """256 x 256 (global) or 128 x 128 (regional) float32 tile, NaN where missing."""
    prod = maps[row["source"]][0]
    if row["source"].startswith("regional"):
        l0, s0 = int(row["line0"]), int(row["samp0"])
        return prod.window(l0, l0 + REGIONAL_PX, s0, s0 + REGIONAL_PX)
    if row["source"] == "global_equ":
        h, w = TILE_PX, int(round(TILE_PX / math.cos(math.radians(row["lat_c"]))))
        line_c, samp_c = (float(v) for v in prod.grid.to_pix(row["lat_c"], row["lon_c"]))
        l0, s0 = int(round(line_c - h / 2)), int(round(samp_c - w / 2))
        return resample(_window_wrap(prod, l0, l0 + h, s0, s0 + w), TILE_PX, TILE_PX)
    return _cut(prod, row, TILE_PX, prod.grid.m_per_px)


# ---------------------------------------------------------------- tables

def _global_rows(source: str, maps: Maps) -> list[dict]:
    prod = maps[source][0]
    g = prod.grid
    rows = []
    if source == "global_equ":
        half = (TILE_PX // 2) / g.ppd
        n_lat = int(math.floor(2 * (EQU_MAX_LAT - half) * g.ppd / STEP_PX))
        lats = (np.arange(n_lat + 1) - n_lat / 2) * STEP_PX / g.ppd
        centres = []
        for lat in lats:
            n_lon = int(round(360.0 * g.ppd * math.cos(math.radians(lat)) / STEP_PX))
            centres += [(float(lat), i * 360.0 / n_lon) for i in range(n_lon)]
    else:
        centres = []
        for line in range(STEP_PX, g.shape[0], STEP_PX):
            for samp in range(STEP_PX, g.shape[1], STEP_PX):
                lat, lon = g.to_latlon(line, samp)
                if abs(float(lat)) > EQU_MAX_LAT:
                    centres.append((float(lat), float(lon)))
    for lat, lon in centres:
        tid, area = tile_id(lat, lon), area_label(lat, lon)
        rows.append({"tile_id": tid, "area": area, "source": source, "lat_c": lat, "lon_c": lon,
                     "m_per_px": g.m_per_px, "practice": is_practice(area, tid)})
    return rows


def _missing_global(rows: list[dict], maps: Maps) -> None:
    """Missing fraction from every 8th pixel of each tile footprint (uint8 0 = missing)."""
    for r in rows:
        prod = maps[r["source"]][0]
        g = prod.grid
        line_c, samp_c = (float(v) for v in g.to_pix(r["lat_c"], r["lon_c"]))
        h = TILE_PX // 2
        w = int(h / math.cos(math.radians(r["lat_c"]))) if r["source"] == "global_equ" else h
        lines = np.clip(np.arange(int(line_c) - h, int(line_c) + h, 8), 0, g.shape[0] - 1)
        samps = np.arange(int(samp_c) - w, int(samp_c) + w, 8)
        samps = samps % g.shape[1] if r["source"] == "global_equ" else np.clip(samps, 0, g.shape[1] - 1)
        r["missing_frac"] = float(np.mean(prod.data[np.ix_(lines, samps)] == prod.missing))


def build_table(area: str) -> pd.DataFrame:
    maps = Maps()
    if area == "global":
        rows = []
        for source in _GLOBAL:
            part = _global_rows(source, maps)
            _missing_global(part, maps)
            rows += part
        df = pd.DataFrame(rows)
        dup = df["tile_id"].duplicated()
        df.loc[dup, "tile_id"] = df.loc[dup, "tile_id"] + "_p"
        return df
    source = f"regional_{area}"
    prod = maps[source][0]
    rows = []
    for line0 in range(0, prod.data.shape[0] - REGIONAL_PX + 1, REGIONAL_PX):
        for samp0 in range(0, prod.data.shape[1] - REGIONAL_PX + 1, REGIONAL_PX):
            lat, lon = (float(v) for v in prod.grid.to_latlon(line0 + REGIONAL_PX / 2, samp0 + REGIONAL_PX / 2))
            win = prod.window(line0, line0 + REGIONAL_PX, samp0, samp0 + REGIONAL_PX)
            rows.append({"tile_id": tile_id(lat, lon), "area": area, "source": source, "lat_c": lat, "lon_c": lon,
                         "line0": line0, "samp0": samp0, "m_per_px": prod.grid.m_per_px, "practice": False,
                         "missing_frac": float(np.isnan(win).mean())})
    return pd.DataFrame(rows)


def load_table(area: str) -> pd.DataFrame:
    return pd.read_csv(TILE_DIR / f"tiles_{area}.csv")


# ---------------------------------------------------------------- sun direction (3.3)

def _highpass64(a: np.ndarray) -> np.ndarray:
    ok = np.isfinite(a)
    a = np.where(ok, a, np.median(a[ok]) if ok.any() else 0.0)
    return a - ndimage.gaussian_filter(a, 8.0)


def estimate_sun(tile: np.ndarray, dtm: np.ndarray, ground_m: float) -> tuple[float, float, float]:
    """(azimuth, elevation, correlation) of the hillshade that best matches the high-passed tile.

    tile and dtm cover the same north-up square of side ground_m; both are compared at 64 x 64."""
    t = _highpass64(resample(tile, 64, 64).astype(np.float64)).ravel()
    d = resample(dtm, 64, 64).astype(np.float64)
    ok = np.isfinite(d)
    if not ok.any() or t.std() == 0:
        return math.nan, math.nan, 0.0
    d = ndimage.gaussian_filter(np.where(ok, d, np.median(d[ok])), 0.7)
    gy, gx = np.gradient(d, ground_m / 64.0)
    east, north = gx, -gy  # uphill gradient
    nz = 1.0 / np.sqrt(1.0 + east**2 + north**2)
    az, el = np.radians(SUN_AZ), np.radians(SUN_EL)
    ne, nn = (-east * nz).ravel(), (-north * nz).ravel()
    # Lambert: cos(el) * (n . sun azimuth) + sin(el) * nz, high-passed per term.
    basis = np.stack([_highpass64(v.reshape(64, 64)).ravel() for v in (ne, nn, nz.ravel())])
    coef = np.stack([np.outer(np.cos(el), np.sin(az)), np.outer(np.cos(el), np.cos(az)),
                     np.repeat(np.sin(el)[:, None], len(az), 1)], axis=-1).reshape(-1, 3)
    hs = coef @ basis
    hs -= hs.mean(axis=1, keepdims=True)
    t = t - t.mean()
    corr = hs @ t / np.maximum(np.linalg.norm(hs, axis=1) * np.linalg.norm(t), 1e-12)
    i = int(np.argmax(corr))
    return float(SUN_AZ[i % len(SUN_AZ)]), float(SUN_EL[i // len(SUN_AZ)]), float(corr[i])


def mosaic_sun_el(lat: float) -> float:
    """90 minus the median LAMO clear-frame incidence at this latitude (measured from GEOM_INDEX),
    clipped to 10..45 degrees."""
    inc = np.interp(abs(lat), [5, 15, 25, 35, 45, 55, 65, 75, 85], [45.5, 48.9, 53.4, 59.1, 65.0, 71.2, 77.4, 84.2, 88.7])
    return float(np.clip(90.0 - inc, 10.0, 45.0))


def tile_sun(row, tile: np.ndarray, maps: Maps) -> tuple[float, float, float]:
    """(azimuth from the hillshade match, elevation from the latitude, correlation)."""
    ground = tile.shape[0] * row["m_per_px"]
    dtm_prod = maps[row["source"]][1]
    if row["source"].startswith("regional"):
        l0, s0 = int(row["line0"]), int(row["samp0"])
        dtm = dtm_prod.window(l0, l0 + REGIONAL_PX, s0, s0 + REGIONAL_PX)
    else:
        dtm = _cut(dtm_prod, row, 64, ground / 64.0)
    az, _, corr = estimate_sun(tile, dtm, ground)
    return az, mosaic_sun_el(row["lat_c"]), corr


def fill_weak_sun(df: pd.DataFrame, min_corr: float = 0.2) -> pd.DataFrame:
    """Where the correlation is below min_corr use the 8 nearest good tiles (circular median azimuth)."""
    from scipy.spatial import cKDTree

    lat, lon = np.radians(df["lat_c"].to_numpy()), np.radians(df["lon_c"].to_numpy())
    xyz = R_KM * np.stack([np.cos(lat) * np.cos(lon), np.cos(lat) * np.sin(lon), np.sin(lat)], 1)
    good = (df["sun_corr"] >= min_corr).to_numpy() & df["sun_az"].notna().to_numpy()
    df = df.copy()
    weak = np.flatnonzero(~good)
    if not good.any():
        df.loc[df.index[weak], ["sun_az", "sun_el"]] = 0.0, 45.0
        return df
    gi = np.flatnonzero(good)
    _, nb = cKDTree(xyz[gi]).query(xyz[weak], k=min(8, len(gi)))
    nb = gi[np.atleast_2d(nb.T).T]
    az = np.radians(df["sun_az"].to_numpy()[nb])
    ref = np.arctan2(np.sin(az).mean(1), np.cos(az).mean(1))[:, None]
    med = ref[:, 0] + np.median((az - ref + np.pi) % (2 * np.pi) - np.pi, axis=1)
    df.iloc[weak, df.columns.get_loc("sun_az")] = np.degrees(med) % 360.0
    df.iloc[weak, df.columns.get_loc("sun_el")] = np.median(df["sun_el"].to_numpy()[nb], axis=1)
    return df


# ---------------------------------------------------------------- polar check

def check_polar() -> dict:
    """Correlate each polar mosaic with the equatorial one at lat 61-63 (the band polar tiles use) through the grid transforms."""
    maps = Maps()
    equ = maps["global_equ"][0]
    out = {}
    for source, sign in (("global_north", 1.0), ("global_south", -1.0)):
        polar = maps[source][0]
        lats = sign * np.linspace(61, 63, 200)[:, None] * np.ones((1, 600))
        lons = np.linspace(0, 360, 600, endpoint=False)[None, :] * np.ones((200, 1))
        vals = []
        for prod, dlon in ((equ, 0.0), (polar, 0.0), (polar, 180.0)):
            line, samp = prod.grid.to_pix(lats, lons + dlon)
            li = np.clip(np.rint(line).astype(int), 0, prod.grid.shape[0] - 1)
            si = np.clip(np.rint(samp).astype(int), 0, prod.grid.shape[1] - 1)
            vals.append(prod.data[li, si].astype(float))
        ok = (vals[0] > 0) & (vals[1] > 0) & (vals[2] > 0)
        out[source] = {"r": round(float(np.corrcoef(vals[0][ok], vals[1][ok])[0, 1]), 4),
                       "r_rotated_180": round(float(np.corrcoef(vals[0][ok], vals[2][ok])[0, 1]), 4)}
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description="Build tile tables (plan 3.2)")
    ap.add_argument("cmd", choices=["build", "check-polar"])
    ap.add_argument("--areas", default="global,haulani,ikapati,ahuna,occator")
    args = ap.parse_args()
    if args.cmd == "check-polar":
        print(check_polar())
        return
    TILE_DIR.mkdir(parents=True, exist_ok=True)
    for area in args.areas.split(","):
        df = build_table(area)
        tmp = TILE_DIR / f"tiles_{area}.tmp"
        df.to_csv(tmp, index=False)
        tmp.replace(TILE_DIR / f"tiles_{area}.csv")
        print(f"{area}: {len(df)} tiles, practice {int(df['practice'].sum())}, "
              f"over half missing {int((df['missing_frac'] > 0.5).sum())}", df["area"].value_counts().to_dict())


if __name__ == "__main__":
    main()

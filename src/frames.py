"""Study areas, the hashed practice split, and Framing Camera frame selection from the geometry indexes."""
from __future__ import annotations

import argparse
import hashlib
from functools import lru_cache

import numpy as np
import pandas as pd

from pds import DATA, R_KM, read_geom_index

SALT = "ceres-search-2026-12-26:"
IFOV_M_PER_KM = 0.0937

# (lat_min, lat_max, lon_west, lon_east)
AREAS = {
    "ahuna": (-17.0, -3.0, 308.0, 322.0),
    "haulani": (-3.0, 17.0, 0.0, 20.0),
    "ikapati": (22.0, 44.0, 32.0, 54.0),
}
AHUNA_LATLON = (-10.4778, 316.1996)  # gazetteer centre
CRATER_B = (-8.47, 315.30)
REGION_KM = 300.0
OCCATOR_BOX = (15.0, 25.0, 235.0, 245.0)  # Occator crater box: the closed Occator area until the freeze

FC_VOLUMES = [
    "DWNCAFC2_1B", "DWNCSFC2_1B", "DWNCHFC2_1B", "DWNCLFC2_1B", "DWNC1FC2_1B", "DWNC2FC2_1B", "DWNC3FC2_1B",
    "DWNC4FC2_1B", "DWNC6FC2_1B", "DWNC7FC2_1B", "DWNCFC1_1B", "DWNC6FC1_1B", "DWNC7FC1_1B",
]
AHUNA_VOLUMES = ["DWNCHFC2_1B", "DWNCLFC2_1B", "DWNC1FC2_1B", "DWNC2FC2_1B", "DWNC6FC2_1B", "DWNC6FC1_1B"]
HAULANI_VOLUMES = ["DWNCHFC2_1B", "DWNCLFC2_1B", "DWNC1FC2_1B"]


def hash_mod(name: str, n: int) -> int:
    return int(hashlib.sha256((SALT + name).encode()).hexdigest(), 16) % n


@lru_cache(1)
def index() -> pd.DataFrame:
    df = pd.concat([read_geom_index(DATA / "index" / f"{v}.TAB", v) for v in FC_VOLUMES], ignore_index=True)
    df["m_px"] = df["slant_km"] * IFOV_M_PER_KM
    # Frames that straddle longitude 0 are listed as 0..360. Away from the poles, rebuild their width
    # from the footprint diagonal (1.45 x half of the 1024 px side) around the frame centre.
    half = np.degrees(1.45 * 512 * df["m_px"] / 1000.0 / R_KM)
    top = df[["lat_min", "lat_max"]].abs().max(axis=1)
    bad = ((df["lon_e"] - df["lon_w"]) > 180.0) & (top + half < 88.0) & (df["m_px"] <= 200.0)
    w = (half / np.cos(np.radians(top.clip(upper=88.0))))[bad]
    df.loc[bad, "lon_w"] = (df.loc[bad, "lon_c"] - w) % 360.0
    df.loc[bad, "lon_e"] = (df.loc[bad, "lon_c"] + w) % 360.0
    return df


def overlaps(df: pd.DataFrame, box) -> pd.Series:
    """Footprint box overlaps the area box; longitudes wrap when west > east."""
    lat0, lat1, w, e = box
    fw = df["lon_w"] % 360.0
    width = (df["lon_e"] - df["lon_w"]) % 360.0
    # Two arcs overlap when the start of one lies inside the other.
    lon_ok = ((w - fw) % 360.0 <= width) | ((fw - w) % 360.0 <= (e - w))
    return (df["lat_min"] <= lat1) & (df["lat_max"] >= lat0) & lon_ok


def select_area(area: str, volumes: list[str] | None = None, max_m_px: float = 200.0) -> pd.DataFrame:
    df = index()
    sel = overlaps(df, AREAS[area]) & (df["m_px"] <= max_m_px)
    if volumes:
        sel &= df["volume"].isin(volumes)
    return df[sel].drop_duplicates("product").reset_index(drop=True)


def occator_box():
    """Frame-selection box: 1 degree around the square's measured position (docs/occator_square.csv).
    Not the closed area, which is the whole crater box OCCATOR_BOX."""
    p = DATA.parent / "docs" / "occator_square.csv"
    if not p.exists():
        return None
    r = pd.read_csv(p).iloc[0]
    return (r["lat"] - 0.5, r["lat"] + 0.5, r["lon"] - 0.5, r["lon"] + 0.5)


def select_all() -> pd.DataFrame:
    """Frames of the Ahuna box, the Haulani box and the Occator square, tagged by area."""
    parts = [select_area("ahuna", AHUNA_VOLUMES).assign(area="ahuna"),
             select_area("haulani", HAULANI_VOLUMES).assign(area="haulani")]
    if (box := occator_box()) is not None:
        AREAS["occator"] = box
        occ = select_area("occator")
        # Cap of 1,000 frames: finest resolution first.
        parts.append(occ.sort_values("m_px").head(1000).assign(area="occator"))
    return pd.concat(parts, ignore_index=True)


def sun_angle(lat, lon, sun_lat, sun_lon):
    a, b = np.radians(lat), np.radians(sun_lat)
    c = np.sin(a) * np.sin(b) + np.cos(a) * np.cos(b) * np.cos(np.radians(lon - sun_lon))
    return np.degrees(np.arccos(np.clip(c, -1, 1)))


def select_night(min_inc: float = 100.0, max_emi: float = 80.0, max_m_px: float = 1000.0) -> pd.DataFrame:
    """Frames whose footprint corners or centre lie beyond the terminator by the sphere model.

    Approach (1.3 km/px and coarser) and XMO4 (4 km/px) frames are left out: a pixel there holds
    more than a hundred times the area of a LAMO pixel."""
    df = index()
    inc = np.stack([sun_angle(df[a], df[b], df["sun_lat"], df["sun_lon"]) for a, b in
                    (("lat_c", "lon_c"), ("lat_min", "lon_w"), ("lat_min", "lon_e"), ("lat_max", "lon_w"),
                     ("lat_max", "lon_e"))])
    sel = (np.nanmax(np.where(np.isfinite(inc), inc, -1), axis=0) > min_inc) & (df["emi"] < max_emi) & (df["m_px"] <= max_m_px)
    out = df[sel].drop_duplicates("product").reset_index(drop=True)
    main = overlaps(out, AREAS["ahuna"]) | overlaps(out, OCCATOR_BOX)
    out["practice"] = ~main & (out["product"].map(lambda p: hash_mod(p, 10)) == 0)
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description="Print frame counts per area and volume")
    ap.parse_args()
    df = select_all()
    print(df.groupby(["area", "volume"]).size().to_string())
    print("rows", len(df), "unique frames", df["product"].nunique())
    n = select_night()
    print("night frames", len(n), "practice", int(n["practice"].sum()))
    print(n.groupby(["volume", "filter"]).size().unstack(fill_value=0).to_string())


if __name__ == "__main__":
    main()

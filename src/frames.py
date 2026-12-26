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


def sun_azimuth(lat, lon, sun_lat, sun_lon):
    """Degrees clockwise from north, towards the Sun."""
    a, b, dl = np.radians(lat), np.radians(sun_lat), np.radians(np.asarray(sun_lon) - lon)
    return np.degrees(np.arctan2(np.sin(dl) * np.cos(b), np.cos(a) * np.sin(b) - np.sin(a) * np.cos(b) * np.cos(dl))) % 360


def select_occator_cover(max_m_px: float = 40.0, max_inc: float = 80.0) -> pd.DataFrame:
    """Fewest clear frames <= max_m_px that give the Occator crater-box review tiles a second panel.

    Greedy cover from the index alone: a frame counts as covering a 128 px tile when the tile centre
    lies within (512 px x m_px) - half a tile side of the frame centre, i.e. inside the frame's inscribed
    circle less half a tile (the >= 90% check is made again on the projected frame). Each step takes,
    among the frames adding at least 80% of the best gain, the one whose Sun azimuth (at the box centre)
    is farthest from those already chosen. Frames with centre incidence >= max_inc are left out. Empty
    when the Occator tile table has not been built."""
    path = DATA / "tiles" / "tiles_occator.csv"
    if not path.exists():
        return index().iloc[:0].assign(tiles_added=0, sun_az_box=0.0)
    lat0, lat1, west, east = OCCATOR_BOX
    tiles = pd.read_csv(path)
    tiles = tiles[tiles["lat_c"].between(lat0, lat1) & tiles["lon_c"].between(west, east)]
    df = index()
    df = df[overlaps(df, OCCATOR_BOX) & (df["m_px"] <= max_m_px) & (df["filter"] == 1) & (df["inc"] < max_inc)]
    df = df.drop_duplicates("product").reset_index(drop=True)

    def unit(lat, lon):
        a, b = np.radians(np.asarray(lat, float)), np.radians(np.asarray(lon, float))
        return np.stack([np.cos(a) * np.cos(b), np.cos(a) * np.sin(b), np.sin(a)], -1)

    dist = R_KM * np.arccos(np.clip(unit(tiles["lat_c"], tiles["lon_c"]) @ unit(df["lat_c"], df["lon_c"]).T, -1, 1))
    reach = 512 * df["m_px"].to_numpy() / 1000.0 - 0.5 * 128 * tiles["m_per_px"].to_numpy()[:, None] / 1000.0
    cover = dist <= reach
    az = sun_azimuth((lat0 + lat1) / 2, (west + east) / 2, df["sun_lat"], df["sun_lon"]).to_numpy()
    covered = np.zeros(len(tiles), bool)
    chosen, added = [], []
    while True:
        gain = cover[~covered].sum(axis=0)
        if gain.max(initial=0) == 0:
            break
        ok = np.flatnonzero(gain >= 0.8 * gain.max())
        sep = np.array([min((abs((az[i] - az[j] + 180) % 360 - 180) for j in chosen), default=180.0) for i in ok])
        pick = int(ok[np.lexsort((-gain[ok], -sep))[0]])
        chosen.append(pick)
        added.append(int(gain[pick]))
        covered |= cover[:, pick]
    out = df.iloc[chosen].assign(tiles_added=added, sun_az_box=az[chosen]).reset_index(drop=True)
    out.attrs["tiles"], out.attrs["tiles_covered"] = len(tiles), int(covered.sum())
    return out


def select_all() -> pd.DataFrame:
    """Frames of the Ahuna box, the Haulani box, the Occator square, and the greedy second-panel
    cover of the Occator crater box (area occatorbox), tagged by area."""
    parts = [select_area("ahuna", AHUNA_VOLUMES).assign(area="ahuna"),
             select_area("haulani", HAULANI_VOLUMES).assign(area="haulani")]
    if (box := occator_box()) is not None:
        AREAS["occator"] = box
        occ = select_area("occator")
        # Cap of 1,000 frames: finest resolution first.
        parts.append(occ.sort_values("m_px").head(1000).assign(area="occator"))
    parts.append(select_occator_cover().drop(columns=["tiles_added", "sun_az_box"]).assign(area="occatorbox"))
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

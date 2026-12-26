"""Readers for the PDS3 products used in this study, and the map grids they sit on.

Conventions: planetocentric latitude, east longitude 0..360 (prime meridian through crater Kait),
pixel indices are 0-based and refer to pixel centres.
"""
from __future__ import annotations

import math
import re
import zipfile
from dataclasses import dataclass
from pathlib import Path
from xml.etree import ElementTree

import numpy as np
import pandas as pd
import pvl

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
R_KM = 470.0  # reference sphere of every product used here

_DTYPES = {
    ("MSB_INTEGER", 16): ">i2",
    ("LSB_INTEGER", 16): "<i2",
    ("UNSIGNED_INTEGER", 8): "u1",
    ("MSB_UNSIGNED_INTEGER", 8): "u1",
    ("IEEE_REAL", 32): ">f4",
    ("PC_REAL", 32): "<f4",
}


def _num(v):
    return getattr(v, "value", v)


def read_label(path: Path) -> dict:
    """Parse the attached PDS3 label (LABEL_RECORDS x RECORD_BYTES, or up to END)."""
    with open(path, "rb") as f:
        head = f.read(65536)
    end = re.search(rb"[\r\n]END[ \t]*[\r\n]", head)
    text = head[: end.end() if end else len(head)].decode("latin-1")
    # Some FC labels hold backslash paths and bare N/A units that confuse strict parsers.
    return pvl.loads(text, grammar=pvl.grammar.OmniGrammar())


@dataclass(frozen=True)
class Grid:
    """Simple cylindrical grid or polar stereographic grid on the 470 km sphere."""

    kind: str  # "equ", "north" or "south"
    ppd: float  # pixels per degree (at the equator, or at the pole for polar grids)
    lon0: float
    line0: float  # 0-based line of latitude 0 (equ) or of the pole
    samp0: float  # 0-based sample of longitude lon0 or of the pole
    shape: tuple[int, int]

    @property
    def m_per_px(self) -> float:
        return math.radians(1.0) * R_KM * 1000.0 / self.ppd

    def to_pix(self, lat, lon):
        lat, lon = np.asarray(lat, float), np.asarray(lon, float)
        if self.kind == "equ":
            dlon = (lon - self.lon0 + 180.0) % 360.0 - 180.0
            return self.line0 - lat * self.ppd, self.samp0 + dlon * self.ppd
        s = 1.0 if self.kind == "north" else -1.0
        rho = 2.0 * np.tan(np.radians(90.0 - s * lat) / 2.0) * np.degrees(1.0) * self.ppd
        a = np.radians(lon - self.lon0)
        # Longitude 0 points down in the north map and up in the south map.
        return self.line0 + s * rho * np.cos(a), self.samp0 + rho * np.sin(a)

    def to_latlon(self, line, samp):
        line, samp = np.asarray(line, float), np.asarray(samp, float)
        if self.kind == "equ":
            return (self.line0 - line) / self.ppd, (self.lon0 + (samp - self.samp0) / self.ppd) % 360.0
        s = 1.0 if self.kind == "north" else -1.0
        dy, dx = s * (line - self.line0), samp - self.samp0
        rho = np.hypot(dx, dy) / (np.degrees(1.0) * self.ppd)
        lat = s * (90.0 - np.degrees(2.0 * np.arctan(rho / 2.0)))
        return lat, (self.lon0 + np.degrees(np.arctan2(dx, dy))) % 360.0


@dataclass
class Product:
    data: np.memmap
    grid: Grid
    missing: float
    label: dict

    def window(self, l0: int, l1: int, s0: int, s1: int) -> np.ndarray:
        """float32 copy of [l0:l1, s0:s1] with missing pixels as NaN; parts off the map are NaN."""
        out = np.full((l1 - l0, s1 - s0), np.nan, np.float32)
        a0, a1 = max(l0, 0), min(l1, self.data.shape[0])
        b0, b1 = max(s0, 0), min(s1, self.data.shape[1])
        if a0 < a1 and b0 < b1:
            w = self.data[a0:a1, b0:b1].astype(np.float32)
            w[(w == np.float32(self.missing)) | (w <= -1e30)] = np.nan
            out[a0 - l0 : a1 - l0, b0 - s0 : b1 - s0] = w
        return out


def read_map(path: Path) -> Product:
    lab = read_label(path)
    im, mp = lab["IMAGE"], lab["IMAGE_MAP_PROJECTION"]
    shape = (int(im["LINES"]), int(im["LINE_SAMPLES"]))
    dtype = _DTYPES[(str(im["SAMPLE_TYPE"]), int(im["SAMPLE_BITS"]))]
    offset = (int(_num(lab["^IMAGE"])) - 1) * int(lab["RECORD_BYTES"])
    data = np.memmap(path, dtype=dtype, mode="r", offset=offset, shape=shape)
    kind = "equ"
    if "STEREO" in str(mp["MAP_PROJECTION_TYPE"]).upper():
        kind = "north" if float(_num(mp["CENTER_LATITUDE"])) > 0 else "south"
    grid = Grid(
        kind,
        float(_num(mp["MAP_RESOLUTION"])),
        float(_num(mp["CENTER_LONGITUDE"])),
        float(mp["LINE_PROJECTION_OFFSET"]),
        float(mp["SAMPLE_PROJECTION_OFFSET"]),
        shape,
    )
    return Product(data, grid, float(_num(im["MISSING_CONSTANT"])), lab)


def read_frame(path: Path) -> tuple[np.ndarray, dict]:
    """One FC L1B IMG as float32 radiance in file line order, plus its label."""
    lab = read_label(path)
    im = lab["IMAGE"]
    dtype = _DTYPES[(str(im["SAMPLE_TYPE"]), int(im["SAMPLE_BITS"]))]
    offset = (int(_num(lab["^IMAGE"])) - 1) * int(lab["RECORD_BYTES"])
    n = int(im["LINES"]), int(im["LINE_SAMPLES"])
    return np.fromfile(path, dtype, n[0] * n[1], offset=offset).reshape(n).astype(np.float32), lab


# --- tables ---------------------------------------------------------------------------------

GEOM_COLS = {
    1: "time", 2: "file", 8: "alt_km", 9: "center_km", 10: "slant_km", 11: "lat_c", 12: "lon_c",
    13: "inc", 14: "emi", 15: "pha", 16: "lat_min", 17: "lat_max", 18: "lon_w", 19: "lon_e",
    20: "sc_lat", 21: "sc_lon", 22: "sun_lat", 23: "sun_lon",
}


def read_geom_index(path: Path, volume: str) -> pd.DataFrame:
    """GEOM_INDEX.TAB with the columns this study uses; rows without a usable distance dropped."""
    names = [c.strip() for c in open(path, encoding="latin-1").readline().split(",")]
    df = pd.read_csv(path, skipinitialspace=True, encoding="latin-1", header=0, names=names, dtype=str)
    # Columns are located by name so that a volume with a different order still reads correctly.
    want = {
        "time": "IMAGE_TIME", "file": "FILE_SPECIFICATION_NAME", "alt_km": "SPACECRAFT_ALTITUDE",
        "center_km": "TARGET_CENTER_DISTANCE", "slant_km": "SLANT_DISTANCE",
        "lat_c": "CENTER_LATITUDE", "lon_c": "CENTER_LONGITUDE", "inc": "INCIDENCE_ANGLE",
        "emi": "EMISSION_ANGLE", "pha": "PHASE_ANGLE", "lat_min": "MINIMUM_LATITUDE",
        "lat_max": "MAXIMUM_LATITUDE", "lon_w": "WESTERNMOST_LONGITUDE", "lon_e": "EASTERNMOST_LONGITUDE",
        "sc_lat": "SUB_SPACECRAFT_LATITUDE", "sc_lon": "SUB_SPACECRAFT_LONGITUDE",
        "sun_lat": "SUB_SOLAR_LATITUDE", "sun_lon": "SUB_SOLAR_LONGITUDE",
    }
    out = pd.DataFrame({k: df[v].str.strip().str.strip('"').str.strip() for k, v in want.items()})
    for c in out.columns.difference(["time", "file"]):
        out[c] = pd.to_numeric(out[c], errors="coerce")
    out["volume"] = volume
    out["product"] = out["file"].str.extract(r"/([^/]+)\.LBL$", expand=False)
    out["filter"] = pd.to_numeric(out["product"].str.extract(r"F(\d)[A-Z]$", expand=False))
    out["path"] = (
        out["file"].str.replace("/DATA/FITS/", "/DATA/IMG/", regex=False).str.replace(".LBL", ".IMG", regex=False)
    ).str.lstrip("/")
    return out[(out["slant_km"] > 0) & out["product"].notna()].reset_index(drop=True)


def read_craters(path: Path | None = None) -> pd.DataFrame:
    """Zeilnhofer & Barlow crater table with lat, lon_e, D_km, depth_km.

    The published header labels the first column "Latitude", but it holds longitude."""
    path = path or next((DATA / "tables").rglob("*.csv"))
    df = pd.read_csv(path, encoding="latin-1")
    out = pd.DataFrame({
        "id": df.filter(regex="(?i)id").iloc[:, 0].astype(str),
        "lon": pd.to_numeric(df.iloc[:, 0], errors="coerce") % 360.0,
        "lat": pd.to_numeric(df.iloc[:, 1], errors="coerce"),
        "D_km": pd.to_numeric(df["Dc_km"], errors="coerce"),
        "depth_km": pd.to_numeric(df["d_km_Mean_Sphere"], errors="coerce"),
    })
    return out.dropna(subset=["lon", "lat", "D_km"]).reset_index(drop=True)


def read_gazetteer(path: Path | None = None) -> pd.DataFrame:
    path = path or DATA / "tables" / "CERES_nomenclature_center_pts.kmz"
    with zipfile.ZipFile(path) as z:
        root = ElementTree.fromstring(z.read(next(n for n in z.namelist() if n.endswith(".kml"))))
    ns = {"k": root.tag[1:].split("}")[0]}
    rows = []
    for pm in root.iterfind(".//k:Placemark", ns):
        d = {e.get("name"): e.text for e in pm.iterfind(".//k:SimpleData", ns)}
        xy = pm.findtext(".//k:coordinates", None, ns)
        if xy:
            lon, lat = (float(v) for v in xy.strip().split(",")[:2])
            rows.append({"name": d.get("name") or pm.findtext("k:name", "", ns), "lat": lat, "lon": lon % 360.0,
                         "diameter_km": float(d.get("diameter") or "nan"), "type": d.get("type")})
    return pd.DataFrame(rows)


def gc_km(lat1, lon1, lat2, lon2):
    """Great-circle distance on the 470 km sphere."""
    p1, p2 = np.radians(lat1), np.radians(lat2)
    h = np.sin((p2 - p1) / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(np.radians(np.asarray(lon2) - lon1) / 2) ** 2
    return 2 * R_KM * np.arcsin(np.sqrt(h))

"""Shared helpers for the Tier A heat explain-away review. Imports the repo's src/ modules read-only."""
from __future__ import annotations

import json
import sys
from functools import lru_cache
from pathlib import Path

REPO = Path.home() / "et-study/ceres-search"
OUT = Path.home() / "et-study/tierA/heat"
sys.path.insert(0, str(REPO / "src"))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

import vir_heat as vh  # noqa: E402
from pds import gc_km  # noqa: E402

PRACTICE = json.loads((REPO / "results/practice/heat.json").read_text())
LO, HI = PRACTICE["threshold_9999_K"], PRACTICE["threshold_99999_K"]
TIERS = REPO / "results/main/candidates/global/tiers_heat.csv"
DOSSIERS = REPO / "data/dossiers/main/global/heat"


@lru_cache(None)
def index() -> pd.DataFrame:
    """Every IR cube of the four volumes (vir_heat.select(True)) indexed by product."""
    return vh.select(True).drop_duplicates("product").set_index("product")


def row(product: str) -> dict:
    return index().loc[product].to_dict() | {"product": product}


_cache: dict[str, dict | None] = {}


def cube(product: str) -> dict | None:
    """vir_heat.residuals for one cube (main rule: no practice blind mask), with the flag map added."""
    if product not in _cache:
        r = row(product)
        c = vh.residuals(r, False)
        if c is not None:
            c["flag"] = vh.flag(c["dt"], LO, HI)
        _cache[product] = c
    return _cache[product]


def tier_a() -> pd.DataFrame:
    t = pd.read_csv(TIERS)
    return t[t["tier"] == "A"].reset_index(drop=True)


def items(cid: str) -> pd.DataFrame:
    return pd.read_csv(DOSSIERS / cid / "items.csv")


def local_time(lon, sun_lon):
    """Local solar time in hours (east longitudes, prograde rotation)."""
    return (12.0 + ((np.asarray(lon) - np.asarray(sun_lon) + 180) % 360 - 180) / 15.0) % 24


def unit(lat, lon):
    la, lo = np.radians(lat), np.radians(lon)
    return np.stack([np.cos(la) * np.cos(lo), np.cos(la) * np.sin(lo), np.sin(la)], -1)


def phase_angle(lat, lon, product: str) -> float:
    """Phase angle at a ground point from the index's sub-solar point and spacecraft position (cube centre time,
    sphere of radius R)."""
    r = row(product)
    p = unit(lat, lon) * vh.R_KM
    sc = unit(r["sc_lat"], r["sc_lon"]) * r["center_km"]
    sun = unit(r["sun_lat"], r["sun_lon"])
    v = sc - p
    return float(np.degrees(np.arccos(np.clip(v @ sun / np.linalg.norm(v), -1, 1))))


def nearest(c: dict, lat: float, lon: float, use_only: bool = True) -> tuple[tuple[int, int], float]:
    """(line, sample) of the pixel centre nearest a ground point and its distance in km."""
    d = gc_km(lat, lon, c["lat"], c["lon"])
    if use_only:
        d = np.where(c["use"], d, np.inf)
    d = np.nan_to_num(d, nan=np.inf)
    k = np.unravel_index(np.argmin(d), d.shape)
    return (int(k[0]), int(k[1])), float(d[k])

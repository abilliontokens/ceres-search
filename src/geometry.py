"""Illumination and viewing angles on a map grid, from the DTM and the geometry index.

The Sun is taken as infinitely far (parallax under 0.001 degree) and the spacecraft sits at the
index's sub-spacecraft point and distance from Ceres' centre. Checked against ISIS phocube.
"""
from __future__ import annotations

import numpy as np

from pds import DATA, R_KM, Grid, read_map


def unit(lat, lon) -> np.ndarray:
    a, b = np.radians(lat), np.radians(lon)
    return np.stack(np.broadcast_arrays(np.cos(a) * np.cos(b), np.cos(a) * np.sin(b), np.sin(a)), -1)


def surface(height_m: np.ndarray, grid: Grid, line0: int, samp0: int) -> tuple[np.ndarray, np.ndarray]:
    """Surface points (km, body-fixed) and unit outward normals for a window of a DTM."""
    n, m = height_m.shape
    lat, lon = grid.to_latlon(np.arange(line0, line0 + n)[:, None], np.arange(samp0, samp0 + m)[None, :])
    p = unit(lat, lon) * (R_KM + height_m[..., None] / 1000.0)
    nrm = np.cross(np.gradient(p, axis=1), np.gradient(p, axis=0))
    nrm /= np.linalg.norm(nrm, axis=-1, keepdims=True)
    flip = np.sign(np.sum(nrm * p, -1, keepdims=True))
    return p.astype(np.float32), (nrm * flip).astype(np.float32)


def region_surface(name: str, l0: int, l1: int, s0: int, s1: int) -> tuple[np.ndarray, np.ndarray]:
    m = read_map(DATA / "maps" / f"{name}.IMG")
    p, n = surface(m.window(l0 - 1, l1 + 1, s0 - 1, s1 + 1), m.grid, l0 - 1, s0 - 1)
    return p[1:-1, 1:-1], n[1:-1, 1:-1]


def angles(p: np.ndarray, nrm: np.ndarray, row: dict) -> dict[str, np.ndarray]:
    """phase, emission/incidence (against the radial direction) and local emission/incidence, degrees."""
    sun = unit(row["sun_lat"], row["sun_lon"]).astype(np.float32)
    sc = (unit(row["sc_lat"], row["sc_lon"]) * row["center_km"]).astype(np.float32)
    v = sc - p
    v /= np.linalg.norm(v, axis=-1, keepdims=True)
    up = p / np.linalg.norm(p, axis=-1, keepdims=True)

    def deg(c):
        return np.degrees(np.arccos(np.clip(c, -1, 1))).astype(np.float32)

    return {"phase": deg(v @ sun), "emission": deg(np.sum(v * up, -1)), "incidence": deg(up @ sun),
            "local_emission": deg(np.sum(v * nrm, -1)), "local_incidence": deg(nrm @ sun)}

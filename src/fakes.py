"""Fake structures rendered into real north-up tiles or frame crops (plan 3.5).

Usage:
    from fakes import fake_combos, render_fake, shadow_length_px, long_side_px

Each fake sits at a random place in the central half of the tile with a random rotation,
both set by `seed`, so the same seed gives the same fake in a mosaic tile and in a frame
crop of it. Each pixel moves towards local level x (1 + contrast) (glint: local x factor) by the
fraction of its area the shape covers (4 x 4 subsamples), so thin rotated shapes stay continuous.
Shadows sweep the footprint (pixels at least half covered) away from the Sun by h / tan(elevation)
and multiply the ground by 0.25. The change is blurred with a Gaussian PSF of sigma 0.6 px;
missing pixels stay missing.
"""
from __future__ import annotations

import hashlib
import math

import numpy as np
from scipy import ndimage

SIGMA_PSF = 0.6
SHADOW_FACTOR = 0.25
STRUCTURE_HEIGHT_M = 35.0  # grid and L-shape
MIN_SUN_EL = 10.0


def shadow_length_px(height_m: float, sun_el_deg: float, m_per_px: float) -> float:
    return height_m / (math.tan(math.radians(sun_el_deg)) * m_per_px)


def fake_combos() -> list[dict]:
    """Every type, size and contrast of plan 3.5. size: long side, diameter, length, n x n, arm."""
    def c(type_, size, contrast, aspect=1.0, width=0):
        return {"type": type_, "size": size, "contrast": contrast, "aspect": aspect, "width": width}

    both = (-0.5, -0.3, -0.15, 0.15, 0.3, 0.5)
    combos = [c("block", s, k, aspect=a) for a in (1.0, 2.0) for s in (2, 3, 4, 6, 8, 12, 16) for k in both]
    combos += [c("pad", s, k) for s in (3, 5, 8, 12) for k in (-0.5, -0.3, 0.3, 0.5)]
    combos += [c("road", length, k, width=w) for w in (1, 2) for length in (20, 60, 150)
               for k in (-0.3, -0.15, 0.15, 0.3)]
    combos += [c("grid", n, k) for n in (3, 5) for k in (-0.5, -0.3, 0.3, 0.5)]
    combos += [c("lshape", arm, k, width=2) for arm in (6, 12) for k in (-0.3, 0.3)]
    combos += [c("glint", 1, k) for k in (3.0, 10.0)]
    return combos


def combo_label(c: dict) -> str:
    if c["type"] == "road":
        return f"road_w{c['width']}_L{c['size']}_{c['contrast']:+.2f}"
    if c["type"] == "glint":
        return f"glint_x{c['contrast']:.0f}"
    return f"{c['type']}_s{c['size']}_a{c['aspect']:g}_{c['contrast']:+.2f}"


def long_side_px(c: dict) -> int:
    return (c["size"] - 1) * 4 + 2 if c["type"] == "grid" else c["size"]


def _rects(c: dict) -> list[tuple[float, float, float, float]]:
    """(u0, u1, v0, v1) rectangles of the footprint in the fake's own frame, centred on 0."""
    s = c["size"]
    if c["type"] == "block":
        w = s / c["aspect"]
        return [(-s / 2, s / 2, -w / 2, w / 2)]
    if c["type"] == "road":
        return [(-s / 2, s / 2, -c["width"] / 2, c["width"] / 2)]
    if c["type"] == "grid":
        lo = -long_side_px(c) / 2
        return [(lo + 4 * i, lo + 4 * i + 2, lo + 4 * j, lo + 4 * j + 2) for i in range(s) for j in range(s)]
    if c["type"] == "lshape":
        return [(-s / 2, -s / 2 + 2, -s / 2, s / 2), (-s / 2, s / 2, -s / 2, -s / 2 + 2)]
    return []


def _footprint(shape, c: dict, cy: float, cx: float, angle: float) -> np.ndarray:
    yy, xx = np.mgrid[0:shape[0], 0:shape[1]]
    dy, dx = yy - cy, xx - cx
    if c["type"] == "pad":
        return dy**2 + dx**2 <= (c["size"] / 2.0) ** 2
    if c["type"] == "glint":
        return (np.abs(dy) < 0.5) & (np.abs(dx) < 0.5)
    u = dx * math.cos(angle) + dy * math.sin(angle)
    v = -dx * math.sin(angle) + dy * math.cos(angle)
    mask = np.zeros(shape, bool)
    for u0, u1, v0, v1 in _rects(c):
        mask |= (u >= u0) & (u < u1) & (v >= v0) & (v < v1)
    return mask


def _coverage(shape, c: dict, cy: float, cx: float, angle: float, n: int = 4) -> np.ndarray:
    """Fraction of each pixel's area inside the footprint, from n x n subsamples."""
    offs = (np.arange(n) + 0.5) / n - 0.5
    return np.mean([_footprint(shape, c, cy - oy, cx - ox, angle) for oy in offs for ox in offs], axis=0)


def _sweep(mask: np.ndarray, length_px: float, sun_az_deg: float) -> np.ndarray:
    """Pixels covered by the footprint swept away from the Sun (north up), minus the footprint."""
    az = math.radians(sun_az_deg)
    dy, dx = math.cos(az), -math.sin(az)
    out = np.zeros_like(mask)
    ys, xs = np.nonzero(mask)
    for k in np.arange(0.5, length_px + 1e-9, 0.5):
        ny = np.rint(ys + dy * k).astype(int)
        nx = np.rint(xs + dx * k).astype(int)
        ok = (ny >= 0) & (ny < mask.shape[0]) & (nx >= 0) & (nx < mask.shape[1])
        out[ny[ok], nx[ok]] = True
    return out & ~mask


def seed_for(tile_id: str, c: dict) -> int:
    return int.from_bytes(hashlib.sha256(f"{tile_id}|{combo_label(c)}".encode()).digest()[:8], "little")


def placement(shape: tuple[int, int], seed: int) -> tuple[float, float, float]:
    """(row, column, rotation in radians) of the fake's centre; a function of the tile shape and seed only."""
    rng = np.random.default_rng(seed)
    h, w = shape
    cy = float(round(h * rng.uniform(0.3, 0.7)))
    cx = float(round(w * rng.uniform(0.3, 0.7)))
    return cy, cx, float(rng.uniform(0, math.pi))


def height_m(c: dict, m_per_px: float) -> float | None:
    """Height of the types that cast a shadow, else None."""
    return {"block": 0.5 * c["size"] * m_per_px, "grid": STRUCTURE_HEIGHT_M,
            "lshape": STRUCTURE_HEIGHT_M}.get(c["type"])


def render_fake(tile: np.ndarray, c: dict, sun_az: float, sun_el: float, m_per_px: float, seed: int = 0) -> np.ndarray:
    """Copy of tile with one fake; position and rotation follow from seed."""
    ok = np.isfinite(tile)
    if not ok.any():
        return tile.copy()
    base = np.where(ok, tile, np.median(tile[ok])).astype(np.float64)
    cy, cx, angle = placement(tile.shape, seed)
    cov = _coverage(tile.shape, c, cy, cx, angle)
    mask = cov >= 0.5
    local = float(np.median(base[max(int(cy) - 24, 0):int(cy) + 24, max(int(cx) - 24, 0):int(cx) + 24]))
    factor = c["contrast"] if c["type"] == "glint" else 1.0 + c["contrast"]
    delta = cov * (local * factor - base)
    height = height_m(c, m_per_px)
    if height:
        length = shadow_length_px(height, max(sun_el, MIN_SUN_EL), m_per_px)
        shade = _sweep(mask, length, sun_az)
        delta[shade] += (1.0 - cov[shade]) * (SHADOW_FACTOR - 1.0) * base[shade]
    out = base + ndimage.gaussian_filter(delta, SIGMA_PSF)
    return np.where(ok, out, np.nan).astype(np.float32)

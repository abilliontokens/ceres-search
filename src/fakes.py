"""Fake structures rendered into real tiles (plan 3.5).

Usage:
    from fakes import fake_combos, render_fake, shadow_length_px

Every modification is added as a delta image blurred with a Gaussian PSF of sigma 0.6 px,
so missing (NaN) pixels in the base tile are preserved. Contrast c means the fake area is
set to local_level * (1 + c); shadows darken by a factor 0.5 over the swept footprint.
Block shadows use height h = 0.5 * long_side * m_per_px and are multiplied by 0.25 (plan
table); grid and L shadows are 35 m high with no 0.25 factor (plan gives no factor there).
"""
from __future__ import annotations

import math

import numpy as np
from scipy import ndimage

SIGMA_PSF = 0.6
SHADOW_DARKEN = 0.5


def shadow_length_px(height_m: float, sun_el_deg: float, m_per_px: float) -> float:
    """Unscaled shadow length in pixels: h / (tan(elevation) * m_per_px)."""
    return float(height_m / (math.tan(math.radians(sun_el_deg)) * m_per_px))


def fake_combos() -> list[dict]:
    combos = []
    for aspect in (1.0, 2.0):
        for size in (2, 3, 4, 6, 8, 12, 16):
            for c in (-0.5, -0.3, -0.15, 0.15, 0.3, 0.5):
                combos.append({"type": "block", "size": size, "aspect": aspect, "contrast": c})
    for size in (3, 5, 8, 12):
        for c in (-0.5, -0.3, 0.3, 0.5):
            combos.append({"type": "pad", "size": size, "aspect": 1.0, "contrast": c})
    for w in (1, 2):
        for length in (20, 60, 150):
            for c in (-0.3, -0.15, 0.15, 0.3):
                combos.append({"type": "road", "size": length, "width": w, "aspect": 1.0, "contrast": c})
    for n in (3, 5):
        for c in (-0.5, -0.3, 0.3, 0.5):
            combos.append({"type": "grid", "size": n, "aspect": 1.0, "contrast": c})
    for arm in (6, 12):
        for c in (-0.3, 0.3):
            combos.append({"type": "lshape", "size": arm, "aspect": 1.0, "contrast": c})
    for f in (3.0, 10.0):
        combos.append({"type": "glint", "size": 1, "aspect": 1.0, "contrast": f})
    return combos


def _shape_mask(shape, combo: dict) -> tuple[np.ndarray, float, bool]:
    """(mask, height_m or 0 handled by caller via shadow info, has_shadow) plus shadow height in m."""
    h, w = shape
    cy, cx = h / 2.0, w / 2.0
    yy, xx = np.mgrid[0:h, 0:w]
    t = combo["type"]
    shadow_h = 0.0
    if t == "block":
        long_side = combo["size"]
        # caller sets height from m_per_px; placeholder returned via key in mask step
        hh = long_side
        ww = max(1, int(round(long_side / combo.get("aspect", 1.0))))
        mask = (np.abs(yy - cy) < hh / 2) & (np.abs(xx - cx) < ww / 2)
        return mask, 0.0, True
    if t == "pad":
        r = combo["size"] / 2.0
        mask = (yy - cy) ** 2 + (xx - cx) ** 2 <= r ** 2
        return mask, 0.0, False
    if t == "road":
        half_len = combo["size"] / 2.0
        half_w = combo.get("width", 1) / 2.0
        mask = (np.abs(xx - cx) <= half_len) & (np.abs(yy - cy) <= half_w)
        return mask, 0.0, False
    if t == "grid":
        n = combo["size"]
        spacing = 4
        extent = (n - 1) * spacing + 2
        mask = np.zeros(shape, bool)
        y0, x0 = cy - extent / 2, cx - extent / 2
        for i in range(n):
            for j in range(n):
                by = int(round(y0 + i * spacing))
                bx = int(round(x0 + j * spacing))
                mask[max(by, 0):by + 2, max(bx, 0):bx + 2] = True
        return mask, 35.0, True
    if t == "lshape":
        arm = combo["size"]
        wd = 2
        mask = np.zeros(shape, bool)
        y0, x0 = int(cy - arm / 2), int(cx - arm / 2)
        mask[y0:y0 + arm, x0:x0 + wd] = True
        mask[y0:y0 + wd, x0:x0 + arm] = True
        return mask, 35.0, True
    if t == "glint":
        mask = np.zeros(shape, bool)
        mask[int(cy), int(cx)] = True
        return mask, 0.0, False
    raise ValueError(f"unknown fake type {t}")


def _shadow_mask(mask: np.ndarray, length_px: float, sun_az_deg: float) -> np.ndarray:
    if length_px <= 0:
        return np.zeros_like(mask)
    az = math.radians(sun_az_deg)
    # away from the Sun: image dx = -sin(az), dy = cos(az) (y down)
    dx, dy = -math.sin(az), math.cos(az)
    out = mask.copy()
    steps = max(1, int(round(length_px)))
    for k in range(1, steps + 1):
        sx, sy = int(round(dx * k)), int(round(dy * k))
        shifted = np.zeros_like(mask)
        ys, xs = np.nonzero(mask)
        ny, nx = ys + sy, xs + sx
        ok = (ny >= 0) & (ny < mask.shape[0]) & (nx >= 0) & (nx < mask.shape[1])
        shifted[ny[ok], nx[ok]] = True
        out |= shifted
    return out & ~mask


def render_fake(tile: np.ndarray, combo: dict, sun_az: float, sun_el: float, m_per_px: float) -> np.ndarray:
    """Return a copy of tile with one fake rendered at the tile centre."""
    base = np.asarray(tile, np.float32)
    ok = np.isfinite(base)
    local = float(np.nanmedian(base)) if ok.any() else 0.0
    if local <= 0:
        local = 1.0
    mask, shadow_h, has_shadow = _shape_mask(base.shape, combo)
    if combo["type"] == "glint":
        target = local * float(combo["contrast"])
    else:
        target = local * (1.0 + float(combo["contrast"]))
    delta = np.where(mask, target - local, 0.0).astype(np.float64)
    if has_shadow:
        if combo["type"] == "block":
            height_m = 0.5 * combo["size"] * m_per_px
            length = 0.25 * shadow_length_px(height_m, sun_el, m_per_px)
        else:
            length = shadow_length_px(shadow_h, sun_el, m_per_px)
        smask = _shadow_mask(mask, length, sun_az)
        delta[smask] = -SHADOW_DARKEN * local
        # where shadow overlaps nothing else this is the total delta; shape pixels keep their own delta
    delta = ndimage.gaussian_filter(delta, SIGMA_PSF, mode="constant")
    out = base.astype(np.float64) + delta
    # preserve missing pixels exactly (delta there is blurred leakage; keep input NaN)
    out = np.where(ok, out, np.nan).astype(np.float32)
    return out


def combo_label(combo: dict) -> str:
    if combo["type"] == "road":
        return f"road_w{combo.get('width',1)}_L{combo['size']}_{combo['contrast']:+.2f}"
    if combo["type"] == "glint":
        return f"glint_x{combo['contrast']:.0f}"
    return f"{combo['type']}_s{combo['size']}_a{combo.get('aspect',1.0):g}_{combo['contrast']:+.2f}"

"""Phase 9 independent check: claim C2 (is Ahuna an inverted copy of Crater B?).

Written from preregistration.md section 11 (C2) only; it does not import or read src/claims.py.
It uses the PDS readers in src/pds.py and the raw HAMO global DTM (plus the Haulani DLR DTM for
the practice stand-in).

Method as written there (draft 0.9, pinned 305963c):
- Crater B is database crater 3153-084; fields from the HAMO DTM; summit = highest finite pixel
  within 8 km of the gazetteer centre (-10.4778, 316.1996), on the HAMO DTM.
- Base plane: robust least-squares plane (3-sigma MAD clipping, 4 iterations) fitted to bilinear
  DTM samples on a 0.2 km grid over +-22 km, using pixels 13-20 km from the summit and > 12 km
  from Crater B. Ahuna field = height above it, 64 x 64 samples, first and last at -+14 km (A2);
  pixels within 0.9 D_B of Crater B set missing.
- Crater field: -(height - robust plane through the 0.6 D to 0.9 D annulus, D the diameter),
  64 x 64 over +-14 km x D / 19 km. Valid only if every native DTM pixel within 0.95 D and every
  64 x 64 sample is finite (before masking). Cavity volume: below the plane within 0.55 D,
  clipped at 0, in m*km^2.
- Neighbour disk (radius 12 km): for Crater B about Ahuna's gazetteer centre; for every control
  at 7.28 km east and 16.47 km south of its centre; excluded from base annulus, cavity volume
  and field. The Ahuna field's 0.9 D_B mask stays for every control comparison.
- S: largest Pearson r over the 720 warps (mirror east-west on/off, rotation 0-355 deg step 5,
  scales 0.8/0.9/1.0/1.1/1.25, crater warped onto Ahuna, scale > 1 enlarges the crater pattern,
  bilinear, all contributing source pixels finite), over >= 500 pixels finite in both.
- Controls: 14 <= D <= 24 km, |lat| <= 60, > 40 km from the gazetteer centre, > 5 km from Crater B.
- p = (1 + controls with S >= S_B) / (1 + N); "unusual" if p <= 0.05.

Commands (server, repo root):
  .venv/bin/python independent/c2.py selftest    # crater vs its own inverted copy; Gaussian noise
  .venv/bin/python independent/c2.py controls    # control set, volumes, S vs the Haulani stand-in
  .venv/bin/python independent/c2.py run --open-main  # after the freeze: S_B, p, 50 random controls too
  .venv/bin/python independent/c2.py compare-fields   # my control fields vs data/claims/c2_control_fields.npz
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import ndimage

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from pds import DATA, R_KM, gc_km, read_craters, read_map  # noqa: E402

OUT = ROOT / "independent" / "results"
N = 64
HALF_KM = 14.0
D_REF = 19.0
ROT = np.arange(0, 360, 5.0)
SCALES = (0.8, 0.9, 1.0, 1.1, 1.25)
MIN_OVERLAP = 500
AHUNA_GAZ = (-10.4778, 316.1996)
CRATER_B_ID = "3153-084"
NB_RADIUS = 12.0  # km
NB_OFFSET = (7.28, -16.47)  # km east, north of each crater centre (Ahuna relative to Crater B)
GRID_STEP = 0.2  # km, plane-fit grid
GRID_HALF = 22.0  # km


class DTM:
    """An equirectangular DTM product; bilinear sampling by lat/lon (longitude wraps)."""

    def __init__(self, name: str):
        self.prod = read_map(DATA / "maps" / name)
        self.g = self.prod.grid
        self.ncol = self.prod.data.shape[1]

    def _window(self, l0, l1, s0, s1):
        """Window with column indices taken modulo the map width (global maps wrap in longitude)."""
        if self.g.kind != "equ" or (0 <= s0 and s1 <= self.ncol):
            return self.prod.window(l0, l1, s0, s1)
        cols = np.arange(s0, s1) % self.ncol
        full = self.prod.window(l0, l1, int(cols.min()), int(cols.max()) + 1)
        return full[:, cols - cols.min()]

    def sample(self, lat, lon):
        line, samp = self.g.to_pix(np.asarray(lat, float), np.asarray(lon, float))
        line, samp = np.asarray(line, float), np.asarray(samp, float)
        if samp.max() - samp.min() > self.ncol / 2:  # straddles the map's longitude seam
            samp = np.where(samp < self.ncol / 2, samp + self.ncol, samp)
        l0, l1 = int(math.floor(line.min())) - 1, int(math.ceil(line.max())) + 2
        s0, s1 = int(math.floor(samp.min())) - 1, int(math.ceil(samp.max())) + 2
        win = self._window(l0, l1, s0, s1)
        coord = np.stack([line - l0, samp - s0])
        val = ndimage.map_coordinates(np.where(np.isfinite(win), win, 0), coord, order=1, mode="nearest")
        wgt = ndimage.map_coordinates(np.isfinite(win).astype(np.float32), coord, order=1, mode="nearest")
        return np.where(wgt > 0.999, val, np.nan)

    def lonlat(self, lat_c, lon_c, X, Y):
        return lat_c + np.degrees(Y / R_KM), lon_c + np.degrees(X / (R_KM * math.cos(math.radians(lat_c))))

    def grid(self, lat_c, lon_c, offs):
        """Sample at local east/north offsets `offs` (km); X east, Y north, first row north."""
        X, Y = np.meshgrid(offs, offs[::-1])
        H = self.sample(*self.lonlat(lat_c, lon_c, X, Y))
        return X, Y, H

    def complete_within(self, lat_c, lon_c, radius_km) -> bool:
        """Every native DTM pixel within radius_km of the centre is finite."""
        line, samp = self.g.to_pix(lat_c, lon_c)
        ppd = self.g.ppd
        km_per_deg = math.radians(1.0) * R_KM
        rl = int(math.ceil(radius_km / km_per_deg * ppd)) + 1
        rs = int(math.ceil(radius_km / (km_per_deg * math.cos(math.radians(lat_c))) * ppd)) + 1
        lc, sc = int(round(float(line))), int(round(float(samp)))
        l0, s0 = lc - rl, sc - rs
        win = self._window(l0, lc + rl + 1, s0, sc + rs + 1)
        yy, xx = np.mgrid[0:win.shape[0], 0:win.shape[1]]
        north = (float(line) - (l0 + yy)) / ppd * km_per_deg
        east = ((s0 + xx) - float(samp)) / ppd * km_per_deg * math.cos(math.radians(lat_c))
        return bool(np.isfinite(win[np.hypot(east, north) <= radius_km]).all())

    def summit_within(self, lat_c, lon_c, radius_km=8.0):
        offs = np.arange(-radius_km, radius_km + 0.05, 0.1)
        X, Y, H = self.grid(lat_c, lon_c, offs)
        i = int(np.nanargmax(np.where(np.hypot(X, Y) <= radius_km, H, -np.inf)))
        a, b = np.unravel_index(i, H.shape)
        lat, lon = self.lonlat(lat_c, lon_c, X[a, b], Y[a, b])
        return float(lat), float(lon), float(H[a, b])


HAMO = "CE_HAMO_G_00N_180E_EQU_DTM.IMG"
HAULANI_DLR = "CE_LAMO_L_HAULANI_EQU_DTM.IMG"


def robust_plane(X, Y, H, mask, rounds=4) -> np.ndarray:
    """Least-squares plane with 3-sigma MAD clipping, iterated 4 times (preregistration 11)."""
    keep = mask & np.isfinite(H)
    coef = np.zeros(3)
    for _ in range(rounds):
        A = np.stack([np.ones(int(keep.sum())), X[keep], Y[keep]], 1)
        coef, *_ = np.linalg.lstsq(A, H[keep], rcond=None)
        res = H - (coef[0] + coef[1] * X + coef[2] * Y)
        med = np.median(res[keep])
        sig = 1.4826 * np.median(np.abs(res[keep] - med))
        new = mask & np.isfinite(H) & (np.abs(res - med) <= 3 * sig)
        if new.sum() < 10 or (new == keep).all():
            break
        keep = new
    return coef


def _field_offsets(half_km):
    # "64 x 64 at centres spanning +-14 km": the first and last sample centres sit at -+half_km
    # (spacing 2 half / 63). Reading it as 64 cells tiling +-half (centres at +-half (1 - 1/64))
    # moves every sample by up to 0.2 km and changes control fields by about 5% rms
    # (independent/README.md, ambiguity A2).
    offs = np.linspace(-half_km, half_km, N)
    return np.meshgrid(offs, offs[::-1])


def crater_field(dtm: DTM, lat_c, lon_c, D):
    """-(height - base plane) on 64 x 64, neighbour disk removed. Returns (field, volume, valid)."""
    offs = np.arange(-GRID_HALF, GRID_HALF + GRID_STEP / 2, GRID_STEP)
    X, Y, H = dtm.grid(lat_c, lon_c, offs)
    R = np.hypot(X, Y)
    nb = np.hypot(X - NB_OFFSET[0], Y - NB_OFFSET[1]) <= NB_RADIUS
    coef = robust_plane(X, Y, H, (R >= 0.6 * D) & (R <= 0.9 * D) & ~nb)
    rel = H - (coef[0] + coef[1] * X + coef[2] * Y)
    cav = (R <= 0.55 * D) & ~nb & np.isfinite(rel)
    vol = float(np.sum(np.maximum(-rel[cav], 0.0)) * GRID_STEP ** 2)
    half = HALF_KM * D / D_REF
    FX, FY = _field_offsets(half)
    FH = dtm.sample(*dtm.lonlat(lat_c, lon_c, FX, FY))
    valid = dtm.complete_within(lat_c, lon_c, 0.95 * D) and bool(np.isfinite(FH).all())
    field = -(FH - (coef[0] + coef[1] * FX + coef[2] * FY))
    field[np.hypot(FX - NB_OFFSET[0], FY - NB_OFFSET[1]) <= NB_RADIUS] = np.nan
    return field, vol, valid


def mountain_field(dtm: DTM, lat_c, lon_c, mask_xy=None, mask_km=0.0, exclude_xy=None):
    """Height above the 13-20 km robust base plane on 64 x 64 over +-14 km.

    exclude_xy: centre of a 12 km disk left out of the base annulus (Crater B for Ahuna).
    mask_xy/mask_km: disk set missing in the field (0.9 D_B around Crater B for Ahuna).
    Volume: above the plane inside the connected > 200 m footprint containing the centre."""
    offs = np.arange(-GRID_HALF, GRID_HALF + GRID_STEP / 2, GRID_STEP)
    X, Y, H = dtm.grid(lat_c, lon_c, offs)
    R = np.hypot(X, Y)
    ann = (R >= 13.0) & (R <= 20.0)
    if exclude_xy is not None:
        ann &= np.hypot(X - exclude_xy[0], Y - exclude_xy[1]) > NB_RADIUS
    coef = robust_plane(X, Y, H, ann)
    rel = H - (coef[0] + coef[1] * X + coef[2] * Y)
    lab, _ = ndimage.label(np.isfinite(rel) & (rel > 200.0))
    centre = lab[lab.shape[0] // 2, lab.shape[1] // 2]
    foot = (lab == centre) if centre else np.zeros_like(lab, bool)
    vol = float(np.sum(np.maximum(rel[foot], 0.0)) * GRID_STEP ** 2)
    FX, FY = _field_offsets(HALF_KM)
    FH = dtm.sample(*dtm.lonlat(lat_c, lon_c, FX, FY))
    field = FH - (coef[0] + coef[1] * FX + coef[2] * FY)
    if mask_xy is not None:
        field[np.hypot(FX - mask_xy[0], FY - mask_xy[1]) <= mask_km] = np.nan
    return field, vol


def local_xy(lat, lon, lat_c, lon_c):
    dlon = (lon - lon_c + 180.0) % 360.0 - 180.0
    return float(math.radians(dlon) * R_KM * math.cos(math.radians(lat_c))), float(math.radians(lat - lat_c) * R_KM)


# ------------------------------------------------------------------ similarity

def _coords(theta_deg, mirror, scale):
    offs = (np.arange(N) + 0.5) / N * 2 - 1
    X, Y = np.meshgrid(offs, -offs)  # x east, y north; first row north
    if mirror:
        X = -X
    t = math.radians(theta_deg)
    u = (math.cos(t) * X + math.sin(t) * Y) / scale
    v = (-math.sin(t) * X + math.cos(t) * Y) / scale
    return np.stack([(1 - v) / 2 * N - 0.5, (1 + u) / 2 * N - 0.5])


TRANSFORMS = [(t, m, s, _coords(t, m, s)) for t in ROT for m in (False, True) for s in SCALES]


def similarity(a, b) -> dict:
    """S: largest Pearson r of field `a` against warped copies of the crater field `b`."""
    okf = np.isfinite(b).astype(np.float32)
    b0 = np.where(np.isfinite(b), b, 0.0)
    a_ok = np.isfinite(a)
    best = {"S": -np.inf}
    for t, m, s, coord in TRANSFORMS:
        w = ndimage.map_coordinates(b0, coord, order=1, mode="constant")
        wm = ndimage.map_coordinates(okf, coord, order=1, mode="constant") > 0.999
        sel = a_ok & wm
        if sel.sum() < MIN_OVERLAP:
            continue
        x = a[sel].astype(float)
        y = w[sel].astype(float)
        x -= x.mean()
        y -= y.mean()
        den = math.sqrt(x @ x * y @ y)
        r = float(x @ y / den) if den > 0 else 0.0
        if r > best["S"]:
            best = {"S": r, "rotation_deg": float(t), "mirror": m, "scale": s, "n_px": int(sel.sum())}
    return best


def control_set(df: pd.DataFrame):
    b = df[df.id == CRATER_B_ID].iloc[0]
    d_ahuna = gc_km(df.lat.to_numpy(), df.lon.to_numpy(), *AHUNA_GAZ)
    d_b = gc_km(df.lat.to_numpy(), df.lon.to_numpy(), b.lat, b.lon)
    sel = (df.D_km >= 14) & (df.D_km <= 24) & (df.lat.abs() <= 60)
    n_size = int(sel.sum())
    sel &= d_b > 5.0
    n_before = int(sel.sum())
    sel &= d_ahuna > 40.0
    return df[sel].reset_index(drop=True), b, n_size, n_before


def _write(name, obj):
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / name).write_text(json.dumps(obj, indent=1, default=float))
    print(json.dumps(obj, indent=1, default=float))


def cmd_selftest(_):
    dtm = DTM(HAMO)
    df = read_craters()
    ctl, b, _, _ = control_set(df)
    row = ctl.iloc[int(np.argmin(np.abs(ctl.D_km - D_REF)))]
    field, vol, valid = crater_field(dtm, row.lat, row.lon, row.D_km)
    # The field already is the inverted height; the same field as the "mountain" must match at r=1.
    self_S = similarity(field, field)
    rng = np.random.default_rng(0)
    white = similarity(rng.standard_normal((N, N)), field)
    smooth = [similarity(ndimage.gaussian_filter(rng.standard_normal((N, N)), 3), field)["S"] for _ in range(20)]
    _write("c2_selftest.json", {
        "crater_id": row.id, "lat": row.lat, "lon": row.lon, "D_km": row.D_km, "valid": valid,
        "crater_b_row": {"id": b.id, "lat": b.lat, "lon": b.lon, "D_km": b.D_km},
        "cavity_volume_m_km2": vol,
        "self_inverted": self_S, "gaussian_white_noise": white,
        "smoothed_noise_20_median_max": [float(np.median(smooth)), float(np.max(smooth))],
        "pass": bool(abs(self_S["S"] - 1.0) <= 0.01 and abs(white["S"]) < 0.2)})


def cmd_controls(_):
    dtm = DTM(HAMO)
    dlr = DTM(HAULANI_DLR)
    summit = dlr.summit_within(5.8, 10.8)
    mtn, mtn_vol = mountain_field(dlr, summit[0], summit[1])
    df = read_craters()
    ctl, b, n_size, n_before = control_set(df)
    rows = []
    for r in ctl.itertuples():
        field, vol, valid = crater_field(dtm, r.lat, r.lon, r.D_km)
        rows.append({"id": r.id, "lat": r.lat, "lon": r.lon, "D_km": r.D_km, "valid": valid,
                     "volume": vol, "S": similarity(mtn, field)["S"] if valid else np.nan})
    tab = pd.DataFrame(rows)
    OUT.mkdir(parents=True, exist_ok=True)
    tab.to_csv(OUT / "c2_controls.csv", index=False)
    committed = json.loads((ROOT / "results" / "practice" / "claims_c2_controls.json").read_text())
    good = tab[tab.valid]
    comm = pd.Series(committed["volumes_m_km2"])
    both = pd.DataFrame({"mine": good.set_index("id").volume, "committed": comm}).dropna()
    _write("c2_controls.json", {
        "n_by_diameter_and_latitude": n_size, "n_before_40km_exclusion": n_before,
        "n_controls": len(tab), "n_valid": int(tab.valid.sum()),
        "committed_n_candidates": committed["n_candidates"], "committed_n_valid": committed["n_valid"],
        "committed_removed_within_40km": committed["n_removed_within_40km_of_ahuna"],
        "valid_ids_only_in_mine": sorted(set(good.id) - set(comm.index)),
        "valid_ids_only_in_committed": sorted(set(comm.index) - set(good.id)),
        "volume_ratio_median": float((both.mine / both.committed).median()),
        "volume_ratio_p16_p84": [float(x) for x in np.nanpercentile(both.mine / both.committed, [16, 84])],
        "stand_in_summit_lat_lon_height": summit, "stand_in_volume_m_km2": mtn_vol,
        "S_percentiles_50_95_100": [float(x) for x in np.percentile(good.S, [50, 95, 100])],
        "committed_S_percentiles_50_95_100": committed["control_S_vs_haulani_mountain_percentiles_50_95_100"]})


def _p(S, T):
    """p = (1 + number of S >= T) / (1 + N) for each threshold T."""
    S = np.sort(np.asarray(S))
    return (1 + len(S) - np.searchsorted(S, T, side="left")) / (1 + len(S))


def cmd_compare_fields(_):
    """Field-by-field check against the committed practice control fields (393, no Crater B).

    Separates field extraction from the similarity code: S of the committed fields is computed
    with this file's similarity() against this file's Haulani stand-in. p disagreement is read as
    max |p_mine(T) - p_committed(T)| over every threshold T at or above the 80th percentile."""
    z = np.load(DATA / "claims" / "c2_control_fields.npz")
    if CRATER_B_ID in z.files:
        raise SystemExit("Crater B field present: closed until the freeze")
    tab = pd.read_csv(OUT / "c2_controls.csv").set_index("id")
    dtm, dlr = DTM(HAMO), DTM(HAULANI_DLR)
    summit = dlr.summit_within(5.8, 10.8)
    mtn, _ = mountain_field(dlr, summit[0], summit[1])
    rows = []
    for k in z.files:
        r = tab.loc[k]
        f, _, _ = crater_field(dtm, r.lat, r.lon, r.D_km)
        g = z[k].astype(float)
        m = np.isfinite(f) & np.isfinite(g)
        rows.append({"id": k, "nan_mismatch_px": int((np.isnan(f) != np.isnan(g)).sum()),
                     "rms_diff_m": float(np.sqrt(np.mean((f - g)[m] ** 2))), "field_std_m": float(g[m].std()),
                     "field_corr": float(np.corrcoef(f[m], g[m])[0, 1]),
                     "S_mine": float(r.S), "S_committed_field": similarity(mtn, g)["S"]})
    d = pd.DataFrame(rows)
    d.to_csv(OUT / "c2_compare_fields.csv", index=False)
    dS = d.S_mine - d.S_committed_field
    T = np.sort(d.S_committed_field)[int(0.8 * len(d)):]
    dp_same = np.abs(_p(d.S_mine, T) - _p(d.S_committed_field, T))
    seam = tab[tab.valid & ~tab.index.isin(z.files)]
    S401 = np.concatenate([d.S_mine, seam.S])
    dp_seam = np.abs(_p(S401, T) - _p(d.S_mine, T))
    _write("c2_compare_fields.json", {
        "n": len(d), "field_corr_min_median": [float(d.field_corr.min()), float(d.field_corr.median())],
        "rms_diff_over_field_std_median_max": [float((d.rms_diff_m / d.field_std_m).median()),
                                               float((d.rms_diff_m / d.field_std_m).max())],
        "nan_mismatch_px_median_max": [float(d.nan_mismatch_px.median()), int(d.nan_mismatch_px.max())],
        "dS_median_abs_p95_abs_max_abs": [float(dS.abs().median()), float(dS.abs().quantile(0.95)), float(dS.abs().max())],
        "S_committed_fields_percentiles_50_95_100": [float(x) for x in np.percentile(d.S_committed_field, [50, 95, 100])],
        "max_abs_dp_same_fields_over_upper_20pct": float(dp_same.max()),
        "seam_craters_valid_only_here": seam.index.tolist(),
        "max_abs_dp_adding_seam_craters_over_upper_20pct": float(dp_seam.max()),
        "pass_p_within_0.02_same_set": bool(dp_same.max() <= 0.02)})


def _require_freeze():
    import subprocess

    tags = subprocess.run(["git", "-C", str(ROOT), "tag", "-l", "prereg-freeze-v1"], capture_output=True, text=True).stdout
    if "prereg-freeze-v1" not in tags:
        raise SystemExit("prereg-freeze-v1 does not exist: the Ahuna box and Crater B stay closed")


def cmd_run(a):
    if not a.open_main:
        raise SystemExit("needs --open-main")
    _require_freeze()
    dtm = DTM(HAMO)
    df = read_craters()
    ctl, b, _, _ = control_set(df)
    summit = dtm.summit_within(*AHUNA_GAZ)
    ahuna_field, ahuna_vol = mountain_field(
        dtm, summit[0], summit[1],
        mask_xy=local_xy(b.lat, b.lon, summit[0], summit[1]), mask_km=0.9 * b.D_km,
        exclude_xy=local_xy(b.lat, b.lon, summit[0], summit[1]))
    b_field, b_vol, _ = crater_field(dtm, b.lat, b.lon, b.D_km)
    s_b = similarity(ahuna_field, b_field)
    dlr = DTM("CE_LAMO_L_AHUNAMONS_EQU_DTM.IMG")
    ds = dlr.summit_within(*AHUNA_GAZ)
    dlr_field, _ = mountain_field(dlr, ds[0], ds[1], mask_xy=local_xy(b.lat, b.lon, ds[0], ds[1]),
                                  mask_km=0.9 * b.D_km, exclude_xy=local_xy(b.lat, b.lon, ds[0], ds[1]))
    dlr_b, _, _ = crater_field(dlr, b.lat, b.lon, b.D_km)
    s_b_dlr = similarity(dlr_field, dlr_b)
    rows = []
    for r in ctl.itertuples():
        field, vol, valid = crater_field(dtm, r.lat, r.lon, r.D_km)
        rows.append({"id": r.id, "valid": valid, "volume": vol,
                     "S": similarity(ahuna_field, field)["S"] if valid else np.nan})
    tab = pd.DataFrame(rows)
    OUT.mkdir(parents=True, exist_ok=True)
    tab.to_csv(OUT / "c2_main_controls.csv", index=False)
    valid = tab[tab.valid].reset_index(drop=True)
    n = len(valid)
    p = (1 + int((valid.S >= s_b["S"]).sum())) / (1 + n)
    rng = np.random.default_rng(0)
    sub = valid.iloc[rng.choice(n, size=min(50, n), replace=False)]
    p50 = (1 + int((sub.S >= s_b["S"]).sum())) / (1 + len(sub))
    smooth = [similarity(ahuna_field, ndimage.gaussian_filter(rng.standard_normal((N, N)), 3))["S"] for _ in range(200)]
    _write("c2_main.json", {
        "crater_b": {"id": b.id, "lat": b.lat, "lon": b.lon, "D_km": b.D_km, "cavity_volume_m_km2": b_vol},
        "hamo_summit_lat_lon_height": summit, "ahuna_volume_m_km2": ahuna_vol,
        "volume_ratio_ahuna_over_crater_b": ahuna_vol / b_vol,
        "crater_b_volume_percentile_among_controls": float((valid.volume <= b_vol).mean() * 100),
        "S_B_hamo": s_b, "S_B_dlr": s_b_dlr, "n_controls": int(n), "p": p,
        "p_from_50_random_controls_seed0": p50, "verdict": "unusual" if p <= 0.05 else "not unusual",
        "smoothed_noise_S_p50_p95_max": [float(x) for x in np.percentile(smooth, [50, 95, 100])]})


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("selftest")
    sub.add_parser("controls")
    sub.add_parser("compare-fields")
    q = sub.add_parser("run")
    q.add_argument("--open-main", action="store_true")
    a = p.parse_args()
    {"selftest": cmd_selftest, "controls": cmd_controls, "run": cmd_run,
     "compare-fields": cmd_compare_fields}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())

"""Per item: where each Tier A spot sits in its flagged cubes, the local geometry, saturated-code neighbours,
the spectrum against a detector ring, and every other processed VIR IR cube over the same ground point.

Outputs (this folder):
  items_cubes.csv   one row per item and flagged spot (hottest pixel of each flagged group)
  coverage.csv      one row per item and covering cube (all 1,537 processed cubes, main and practice)
  fig/cut_<id>.png  dT around the spot in each flagged cube, saturated-code and flagged pixels marked
  fig/spec_<id>.png spot / ring radiance ratio, 1 to 5.1 um, per flagged cube
"""
from __future__ import annotations

import json
import warnings

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from scipy import ndimage  # noqa: E402

from common import DOSSIERS, OUT, cube, gc_km, index, items, local_time, phase_angle, tier_a, unit, vh  # noqa: E402
import spectra  # noqa: E402  (src/ is on the path after common)
from frames import overlaps  # noqa: E402
from pds import read_craters  # noqa: E402

warnings.simplefilter("ignore", RuntimeWarning)
FIG = OUT / "fig"
FIG.mkdir(exist_ok=True)
SUN = spectra.solar()
CRATERS = read_craters()
RING = (3, 6)  # detector-pixel Chebyshev radii of the comparison ring
WINDOWS = {"1.2-2.4": (1.2, 2.4), "3.6-3.8": (3.6, 3.8), "4.0-4.2": (4.0, 4.2), "4.4-4.6": (4.4, 4.6),
           "4.6-4.8": (4.6, 4.8), "4.9-5.0": (4.9, 5.0)}


def ellipsoid_inc(lat, lon, product):
    r = index().loc[product]
    return float(np.degrees(np.arccos(np.clip(unit(lat, lon) @ unit(r["sun_lat"], r["sun_lon"]), -1, 1))))


def crater_context(lat, lon):
    d = gc_km(lat, lon, CRATERS["lat"].to_numpy(), CRATERS["lon"].to_numpy())
    rr = d / (CRATERS["D_km"].to_numpy() / 2)
    inside = np.flatnonzero(rr <= 1.3)
    if not len(inside):
        return {"crater_D_km": np.nan, "r_over_R": np.nan}
    k = inside[np.argmin(CRATERS["D_km"].to_numpy()[inside])]  # smallest crater whose 1.3 R holds the point
    return {"crater_D_km": round(float(CRATERS["D_km"].iloc[k]), 2), "r_over_R": round(float(rr[k]), 2)}


def qube(product):
    lab = spectra.CACHE / product / f"{product}.LBL"
    return vh.read_qube(lab, lab.with_suffix(".QUB"))


def spectrum_check(product, line, samp, c):
    """Spot pixel against a ring of usable, unflagged pixels 3 to 6 detector px away."""
    rad, wl, sun_au = qube(product)
    L, S = np.indices(c["dt"].shape)
    cheb = np.maximum(abs(L - line), abs(S - samp))
    ring = (cheb >= RING[0]) & (cheb <= RING[1]) & c["use"] & ~c["flag"]
    spot = rad[line, samp]
    ref = np.nanmedian(rad[ring], 0)
    ratio = spot / ref
    out = {"ring_px": int(ring.sum())}
    for k, (a, b) in WINDOWS.items():
        w = (wl >= a) & (wl <= b)
        out[f"ratio_{k}"] = round(float(np.nanmedian(ratio[w])), 3)
    win = (wl >= 4.90) & (wl <= 5.00)
    per_band = []
    for j in np.flatnonzero(win):
        band = vh.Band(wl[[j]])
        per_band.append(float(band.temperature(spot[j]) - np.nanmedian(band.temperature(rad[ring][:, j]))))
    per_band = np.array(per_band)
    out |= {"dTb_band_min": round(float(np.nanmin(per_band)), 1), "dTb_band_max": round(float(np.nanmax(per_band)), 1),
            "dTb_band_median": round(float(np.nanmedian(per_band)), 1),
            "bands_dTb_over_10K": int(np.sum(per_band > 10)), "bands_valid": int(np.isfinite(per_band).sum())}
    # two-component fit (reflectance x solar + 0.9 B(T)) over 4.40-5.05 um, as spectra.Model does
    m = spectra.Model(wl, sun_au, SUN)
    j = m.fit(np.stack([spot, ref]))
    t = spectra.T_GRID[j]
    e = m.e[m.win]
    refl = [(np.nansum((y[m.win] - m.b[jj, m.win]) * e) / np.sum(e * e)) for y, jj in zip((spot, ref), j)]
    out |= {"T_fit_spot": float(t[0]), "T_fit_ring": float(t[1]), "dT_fit": float(t[0] - t[1]),
            "R_ratio_fit": round(float(refl[0] / refl[1]), 3)}
    # same detector sample in nearby lines versus same line in nearby samples
    dt = c["dt"]
    col = [dt[line + k, samp] for k in (-4, -3, -2, 2, 3, 4) if 0 <= line + k < dt.shape[0]]
    row = [dt[line, samp + k] for k in (-4, -3, -2, 2, 3, 4) if 0 <= samp + k < dt.shape[1]]
    out |= {"dT_same_sample_lines_pm2to4": round(float(np.nanmean(col)), 2),
            "dT_same_line_samples_pm2to4": round(float(np.nanmean(row)), 2),
            "dT_sample_column_median": round(float(np.nanmedian(np.where(c["use"][:, samp], dt[:, samp], np.nan))), 2)}
    return out, wl, ratio


def spot_rows(cid: str) -> pd.DataFrame:
    """Hottest pixel of each flagged group (items.csv), with the group's pixels from the cube's flag map."""
    return items(cid)


def item_cube_rows(cid, lat, lon):
    rows, specs = [], []
    for it in spot_rows(cid).to_dict("records"):
        p, ln, sm = it["product"], int(it["line"]), int(it["samp"])
        c = cube(p)
        r = index().loc[p]
        lab, _ = ndimage.label(c["flag"], structure=np.ones((3, 3)))
        comp = lab == lab[ln, sm]
        cl, cs = np.nonzero(comp)
        sat = c["sat"]
        sigma = 1.4826 * np.median(np.abs(c["dt"][c["use"]] - np.median(c["dt"][c["use"]])))
        n_spots_cube = int(lab.max())
        rec = {
            "id": cid, "product": p, "phase": c["phase"], "time": r["time"], "lines": c["dt"].shape[0],
            "line": ln, "samp": sm, "dT": round(float(c["dt"][ln, sm]), 2), "T_b": round(float(c["t"][ln, sm]), 1),
            "n_pix": int(comp.sum()), "extent_lines": int(np.ptp(cl) + 1), "extent_samples": int(np.ptp(cs) + 1),
            "cube_sigma_K": round(float(sigma), 2), "dT_over_sigma": round(float(c["dt"][ln, sm] / sigma), 1),
            "cube_spots": n_spots_cube, "cube_flag_px": int(c["flag"].sum()),
            "res_m": round(float(c["res"][ln, sm])), "inc_local": round(float(c["inc"][ln, sm]), 1),
            "inc_ellipsoid": round(ellipsoid_inc(c["lat"][ln, sm], c["lon"][ln, sm], p), 1),
            "emi": round(float(c["emi"][ln, sm]), 1),
            "local_time_h": round(float(local_time(c["lon"][ln, sm], r["sun_lon"])), 2),
            "phase_angle": round(phase_angle(c["lat"][ln, sm], c["lon"][ln, sm], p), 1),
            "share_5um": round(float(c["share"]), 3),
            "sat_in_3x3": int(sat[max(ln - 1, 0):ln + 2, max(sm - 1, 0):sm + 2].sum()),
            "sat_in_5x5": int(sat[max(ln - 2, 0):ln + 3, max(sm - 2, 0):sm + 3].sum()),
            "sat_in_component": int((sat & comp).sum()),
            "edge": bool(sm < 8 or sm > 247 or ln < 2 or ln > c["dt"].shape[0] - 3),
            "fit_a": round(c["a"], 1), "fit_b": round(c["b"], 1),
        }
        sp, wl, ratio = spectrum_check(p, ln, sm, c)
        rec |= sp
        rows.append(rec)
        specs.append((p, wl, ratio, rec))
    return rows, specs


def coverage(cid, lat, lon):
    df = index().reset_index()
    half = 0.5
    wide = half / max(np.cos(np.radians(lat)), 0.05)
    df = df[overlaps(df, (lat - half, lat + half, (lon - wide) % 360, (lon + wide) % 360))]
    flagged = set(spot_rows(cid)["product"])
    out = []
    for r in df.to_dict("records"):
        c = cube(r["product"])
        if c is None:
            continue
        d = np.nan_to_num(gc_km(lat, lon, c["lat"], c["lon"]), nan=np.inf)
        k = np.unravel_index(np.argmin(d), d.shape)
        res_km = float(c["res"][k]) / 1000
        if d[k] > max(res_km, 0.05):  # the point is not inside this cube's pixels
            continue
        near2 = d <= 2 * res_km
        rec = {"id": cid, "product": r["product"], "phase": c["phase"], "practice": bool(r["practice"]),
               "time": r["time"], "date": r["time"][:10], "res_m": round(res_km * 1000), "dist_km": round(float(d[k]), 3),
               "line": int(k[0]), "samp": int(k[1]), "usable": bool(c["use"][k]),
               "inc_local": round(float(c["inc"][k]), 1), "emi": round(float(c["emi"][k]), 1),
               "local_time_h": round(float(local_time(c["lon"][k], r["sun_lon"])), 2),
               "phase_angle": round(phase_angle(lat, lon, r["product"]), 1),
               "dT": round(float(c["dt"][k]), 2) if c["use"][k] else np.nan,
               "T_b": round(float(c["t"][k]), 1) if c["use"][k] else np.nan,
               "dT_max_2px": round(float(np.nanmax(np.where(near2 & c["use"], c["dt"], np.nan))), 2)
               if (near2 & c["use"]).any() else np.nan,
               "flag_within_2px": bool((near2 & c["flag"]).any()),
               "cube_sigma_K": round(float(1.4826 * np.median(np.abs(c["dt"][c["use"]] - np.median(c["dt"][c["use"]])))), 2),
               "in_item": r["product"] in flagged}
        out.append(rec)
    return out


def cut_figure(cid, rows):
    n = len(rows)
    fig, axs = plt.subplots(1, n, figsize=(3.4 * n, 3.6), squeeze=False)
    for ax, rec in zip(axs[0], rows):
        c = cube(rec["product"])
        ln, sm, h = rec["line"], rec["samp"], 8
        l0, l1, s0, s1 = max(ln - h, 0), min(ln + h + 1, c["dt"].shape[0]), max(sm - h, 0), min(sm + h + 1, c["dt"].shape[1])
        im = ax.imshow(c["dt"][l0:l1, s0:s1], vmin=-15, vmax=25, cmap="RdBu_r", origin="upper",
                       extent=(s0 - 0.5, s1 - 0.5, l1 - 0.5, l0 - 0.5))
        fl = np.argwhere(c["flag"][l0:l1, s0:s1])
        ax.plot(fl[:, 1] + s0, fl[:, 0] + l0, "k+", ms=5)
        st = np.argwhere(c["sat"][l0:l1, s0:s1])
        ax.plot(st[:, 1] + s0, st[:, 0] + l0, "gs", ms=4, mfc="none")
        ax.set_title(f"{rec['product'][12:21]} {rec['phase']}\nl{ln} s{sm} dT {rec['dT']} K", fontsize=8)
        ax.set_xlabel("sample")
        ax.set_ylabel("line")
    fig.colorbar(im, ax=axs[0].tolist(), shrink=0.8, label="dT (K)")
    fig.suptitle(f"{cid}: + flagged, green square = code -32767 in 4.90-5.00 um", fontsize=8)
    fig.savefig(FIG / f"cut_{cid}.png", dpi=110)
    plt.close(fig)


def spec_figure(cid, specs):
    fig, ax = plt.subplots(figsize=(6, 3.5))
    for p, wl, ratio, rec in specs:
        pw, pr = spectra.pairs(wl, ratio)
        ax.plot(pw, pr, lw=0.8, label=f"{p[12:21]} l{rec['line']} s{rec['samp']} ({rec['phase']})")
    ax.axhline(1, color="k", lw=0.5)
    ax.set_xlim(1.0, 5.1)
    ax.set_ylim(0.6, 2.0)
    ax.set_xlabel("wavelength (um)")
    ax.set_ylabel("spot / ring radiance")
    ax.legend(fontsize=6)
    ax.set_title(cid, fontsize=8)
    fig.tight_layout()
    fig.savefig(FIG / f"spec_{cid}.png", dpi=110)
    plt.close(fig)


def main():
    t = tier_a()
    all_rows, all_cov = [], []
    for r in t.to_dict("records"):
        cid = r["id"]
        rows, specs = item_cube_rows(cid, r["lat"], r["lon"])
        ctx = json.loads((DOSSIERS / cid / "dossier.json").read_text())["context"]
        cc = crater_context(r["lat"], r["lon"])
        for x in rows:
            x |= {"zone": r["zone"], "lat": r["lat"], "lon": r["lon"], "slope_deg": ctx.get("slope_deg"),
                  "relief_m": ctx.get("relief_m_in_window"), **cc}
        all_rows += rows
        all_cov += coverage(cid, r["lat"], r["lon"])
        cut_figure(cid, rows)
        spec_figure(cid, specs)
        print(cid, len(rows), flush=True)
    pd.DataFrame(all_rows).to_csv(OUT / "items_cubes.csv", index=False)
    pd.DataFrame(all_cov).to_csv(OUT / "coverage.csv", index=False)


if __name__ == "__main__":
    main()

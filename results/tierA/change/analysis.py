"""Explain-away analysis for change_-03.4564_309.1055 (Ahuna box, change stream, Tier A).

Run from the repo root with the repo's environment:
    cd ~/et-study/ceres-search && .venv/bin/python ~/et-study/tierA/change/analysis.py
Reads only (stack cache, projected frames, L1B labels, geometry index, results tables); writes into the folder
of this file:
    frames_geometry.csv      every clear frame <= 200 m/px in the dossier's covering list, with label metadata
                             and Sun / spacecraft directions at the place
    covering_all.csv         every frame of the dossier's covering list (all filters, resolutions) with its
                             before/after/not-comparable reading
    series_f1.csv            the stack.py series at the place, reproduced, plus viewing direction
    crops_series_f1.png      projected frames and change maps (z) at the place
    crater_population.csv    the same measurement at ~220 other small shadowed craters, per frame
    decisive_viewing_direction.png
    rank_factor4.csv         the place against the other craters at 4 x 32 m (HAMO / XMO2 scale), every frame
    pairs_blobs.csv, passing_items.csv   how the July 2016 frames dominate the change detections in the box
"""
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path.home() / "et-study/ceres-search"
sys.path.insert(0, str(REPO / "src"))
os.chdir(REPO)
import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from scipy import ndimage  # noqa: E402

from frames import index as geom_index  # noqa: E402
from isis_map import block_mean  # noqa: E402
from pds import read_label  # noqa: E402
from stack import align, cached_index, change_residual, overlap, sun_azimuth_elev, window  # noqa: E402

OUT = Path(__file__).resolve().parent
DOSSIER = REPO / "data/dossiers/main/ahuna/change/change_-03.4564_309.1055"
LAT, LON = -3.4564, 309.1055
CL, CS = 117, 282                       # grid px (32 m) of the place: stack_change_ahuna.csv line 116.83, samp 282
SPOT = 876                              # key of the place in data/stackcache/ahuna/change_series.csv
EARLY, LATE = "FC21B0070026_16165081900F1C", "FC21B0078824_16212054215F1I"
R_KM = 470.0
NE = ["FC21B0074523_16189221217F1E", "FC21B0074524_16189221437F1E",
      "FC21B0078823_16212053955F1I", "FC21B0078824_16212054215F1I"]    # the four 'after' frames
SE = ["FC21B0069780_16164050303F1C", "FC21B0070027_16165082100F1C",
      "FC21B0074264_16187154728F1E", "FC21B0074265_16187154948F1E"]    # same Sun, viewed from the SE


def unit(lat, lon):
    a, b = np.radians(lat), np.radians(lon)
    return np.array([np.cos(a) * np.cos(b), np.cos(a) * np.sin(b), np.sin(a)])


def view_dir(lat, lon, sc_lat, sc_lon, centre_km):
    """(azimuth clockwise from north, emission on the sphere) of the spacecraft seen from a ground point."""
    p, s = R_KM * unit(lat, lon), centre_km * unit(sc_lat, sc_lon)
    v = (s - p) / np.linalg.norm(s - p)
    n = unit(lat, lon)
    e = np.array([-np.sin(np.radians(lon)), np.cos(np.radians(lon)), 0.0])
    north = np.cross(n, e)
    return float(np.degrees(np.arctan2(v @ e, v @ north)) % 360), float(np.degrees(np.arccos(v @ n)))


def label_meta(product: str) -> dict:
    path = REPO / "data/fc" / f"{product}.IMG"
    if not path.exists():
        return {"on_disk": False}
    lab = read_label(path)
    im = lab["IMAGE"]
    return {"on_disk": True, "camera": lab["INSTRUMENT_ID"], "phase_name": lab["MISSION_PHASE_NAME"],
            "exposure_ms": float(lab["EXPOSURE_DURATION"].value), "compression": im.get("INST_CMPRS_NAME"),
            "compression_ratio": float(getattr(im.get("INST_CMPRS_RATIO"), "value", im.get("INST_CMPRS_RATIO"))),
            "ccd_K": float(lab["DAWN:T_CCD"].value), "product_version": lab["PRODUCT_VERSION_ID"],
            "observation": lab["OBSERVATION_ID"]}


# --- 1. frames and geometry -----------------------------------------------------------------------

def geometry_tables(rows_cached: dict) -> pd.DataFrame:
    G = geom_index().drop_duplicates("product").set_index("product")
    cov = pd.read_csv(DOSSIER / "covering_frames.csv", parse_dates=["time"]).sort_values("time")
    out = []
    for r in cov.to_dict("records"):
        g = G.loc[r["product"]]
        az, el = sun_azimuth_elev(LAT, LON, g.sun_lat, g.sun_lon)
        vaz, vemi = view_dir(LAT, LON, g.sc_lat, g.sc_lon, g.center_km)
        out.append(r | {"sun_az_spot": round(az, 1), "sun_el_spot": round(el, 1), "view_az_spot": round(vaz, 1),
                        "emission_spot": round(vemi, 1), "projected_and_cached": r["product"] in rows_cached})
    df = pd.DataFrame(out)
    clear = df[(df["filter"] == 1) & (df["m_px"] <= 200)].copy()
    meta = pd.DataFrame([{"product": p} | label_meta(p) for p in clear["product"]])
    clear = clear.merge(meta, on="product")
    clear.to_csv(OUT / "frames_geometry.csv", index=False)
    return df


def reading(r: dict, vals4: dict) -> str:
    """How one covering frame bears on the step (before = no darkening at the place, after = darkening)."""
    p = r["product"]
    if p == EARLY:
        return "reference: the early frame of the pair (before state by definition)"
    if p == "FC21B0087045_16299045912F1E":
        return ("not covered: campt puts the place at line 1036 of 1024, just outside the frame "
                "(index footprint box only); the one later frame viewed from the NE")
    if r["filter"] != 1:
        return "not used: colour filter (the change rule and all tests here use the clear filter)"
    if r["m_px"] > 200:
        return f"not comparable: {r['m_px']:.0f} m/px, the place (~100 m) is far below one pixel"
    if r["inc"] > 90 or r["sun_el_spot"] < 0:
        return "not comparable: night side"
    if p in vals4:
        v = vals4[p]
        side = "after-like (dark)" if v["spot_minus_median"] < -0.10 else "before-like (not dark)"
        return (f"{side}: place minus median of other craters {v['spot_minus_median']:+.3f} at 4 x 32 m, "
                f"rank {v['pct_rank']:.1f}% (view az {r['view_az_spot']:.0f}, emission {r['emission_spot']:.0f})")
    if r["volume"].startswith("DWNC6"):
        return (f"not comparable: Sun elevation {r['sun_el_spot']:.0f} deg against 37 deg; the small crater's "
                "shadow that carries the signal is almost gone")
    if not r["projected_and_cached"]:
        return "not measured: not projected / not accepted by registration, or the place is outside its projected window"
    return "not measured: no data at the place in the projected frame (the index footprint box is larger than the frame)"


# --- 2. the series and the crops --------------------------------------------------------------------

def series(rows: dict, f1: list[str]) -> tuple[dict, dict, dict]:
    win = (CL - 64, CL + 64, CS - 64, CS + 64)
    first = window("ahuna", rows[EARLY], *win)
    crops, zmaps, vals = {}, {}, {}
    for p in f1:
        w = window("ahuna", rows[p], *win)
        if p != EARLY:
            w, before, left = align(first, w, 1)
            r, n = change_residual(first, w)
            zmaps[p] = r / np.where(n > 0, n, np.nan)
            vals[p] = float(ndimage.uniform_filter(r[62:67, 62:67], 2)[2, 2])   # stack.confirm_task, k = 2
        crops[p] = w
    return crops, zmaps, vals


def series_figure(rows, f1, crops, zmaps, vals, geo):
    h, ncol = 24, 10
    nr = int(np.ceil(len(f1) / ncol))
    fig, axes = plt.subplots(2 * nr, ncol, figsize=(2 * ncol, 4.3 * nr))
    for i, p in enumerate(f1):
        ax = axes[(i // ncol) * 2, i % ncol]
        a = crops[p]["dn"][64 - h:64 + h, 64 - h:64 + h]
        lo, hi = np.nanpercentile(a, [1, 99])
        ax.imshow(a, cmap="gray", vmin=lo, vmax=hi)
        ax.plot(h, h, "r+", ms=10)
        m = geo.loc[p]
        tag = "EARLY" if p == EARLY else ("LATE" if p == LATE else "")
        ax.set_title(f"{str(rows[p]['time'])[:10]} {p[5:12]} {tag}\nview az {m.view_az_spot:.0f} e {m.emission_spot:.0f} "
                     f"sun el {m.sun_el_spot:.0f}\nv={vals.get(p, 0.0):+.2f}", fontsize=7)
        ax2 = axes[(i // ncol) * 2 + 1, i % ncol]
        if p in zmaps:
            ax2.imshow(zmaps[p][64 - h:64 + h, 64 - h:64 + h], cmap="RdBu_r", vmin=-6, vmax=6)
            ax2.plot(h, h, "k+", ms=10)
        ax2.set_title("z (log ratio / noise) vs early", fontsize=7)
    for ax in axes.ravel():
        ax.set_xticks([]), ax.set_yticks([])
    fig.suptitle("change_-03.4564_309.1055: projected LAMO/XMO1 clear frames, 32 m grid, 1.5 km, north up; + = place; "
                 "v = stack.py value (log ratio to the early frame)", fontsize=9)
    fig.tight_layout()
    fig.savefig(OUT / "crops_series_f1.png", dpi=90)
    plt.close(fig)


# --- 3. other small craters in the same frames ----------------------------------------------------

EW = (-1, 656, 0, 1217)     # union of the early frame's pairs, grid px


def shadow_craters(early_row) -> tuple[np.ndarray, list]:
    dn = window("ahuna", early_row, *EW)["dn"]
    ok = np.isfinite(dn)
    med = ndimage.median_filter(np.where(ok, dn, np.nanmedian(dn)), 25)
    mask = (dn / med < 0.6) & ok
    lab, n = ndimage.label(mask)
    sizes = ndimage.sum(mask, lab, range(1, n + 1))
    cents = ndimage.center_of_mass(mask, lab, range(1, n + 1))
    return dn, [(s, c) for s, c in zip(sizes, cents) if 6 <= s <= 30]


def pair_residual(rows, p):
    a, b = rows[EARLY], rows[p]
    w = overlap(a, b)
    A = window("ahuna", a, *w)
    B, _, _ = align(A, window("ahuna", b, *w), 1)
    r, _ = change_residual(A, B)
    return r, w


def crater_measures(r, w, craters, own_centre, hw=10, rad=5):
    """Per crater: residual cut-out (for stacking), and the most negative 2 x 2 mean within rad px."""
    rf = ndimage.uniform_filter(np.nan_to_num(r, nan=0.0), 2)
    rf = np.where(ndimage.uniform_filter(np.isfinite(r).astype(float), 2) < 0.99, np.nan, rf)
    cut, mins, own_min, own_cut = [], [], np.nan, None
    for _, c in craters:
        y, x = int(round(c[0])) + EW[0] - w[0], int(round(c[1])) + EW[2] - w[2]
        if y - hw < 0 or x - hw < 0 or y + hw + 1 > r.shape[0] or x + hw + 1 > r.shape[1]:
            continue
        cr = r[y - hw:y + hw + 1, x - hw:x + hw + 1]
        if np.isfinite(cr).mean() < 0.95:
            continue
        near = rf[y - rad:y + rad + 1, x - rad:x + rad + 1]
        m = np.nanmin(near) if np.isnan(near).mean() <= 0.05 else np.nan
        if abs(c[0] + EW[0] - own_centre[0]) < 4 and abs(c[1] + EW[2] - own_centre[1]) < 4:
            own_min, own_cut = m, cr
            continue
        cut.append(cr)
        mins.append(m)
    return np.nanmean(cut, 0), np.array(mins), own_min, own_cut


# --- 4. the place against the other craters at 4 x 32 m ------------------------------------------

def rank_factor4(rows, frames, craters) -> pd.DataFrame:
    BW = (0, 164, 0, 304)

    def at4(r):
        if r["factor"] == 4:
            return window("ahuna", r, *BW)
        return {k: block_mean(v, 4) for k, v in window("ahuna", r, 0, BW[1] * 4, 0, BW[3] * 4).items()}

    ref = at4(rows[EARLY])
    tips = {(int((c[0] + EW[0] + 3) // 4), int((c[1] + EW[2] - 2) // 4)) for _, c in craters}
    own = (CL // 4, CS // 4)
    tips.discard(own)
    out = []
    for p in frames:
        if p == EARLY:
            continue
        r = rows[p]
        moved, _, left = align(ref, at4(r), 4)
        if not left <= 0.5:
            continue
        res, noise = change_residual(ref, moved)
        pop = np.array([res[y, x] for y, x in tips if y < res.shape[0] and x < res.shape[1]])
        pop = pop[np.isfinite(pop)]
        v = res[own]
        if not np.isfinite(v) or len(pop) < 30:
            continue
        out.append({"product": p, "time": r["time"], "volume": r["volume"], "value": round(float(v), 3),
                    "noise": round(float(noise[own]), 3), "others_median": round(float(np.median(pop)), 3),
                    "n_others": len(pop), "spot_minus_median": round(float(v - np.median(pop)), 3),
                    "pct_rank": round(float((pop < v).mean() * 100), 1)})
    return pd.DataFrame(out)


# --- 5. the July 2016 frames in the whole box --------------------------------------------------------

def box_tallies(rows, G):
    st = pd.read_csv(REPO / "results/main/stack_change_ahuna.csv")
    pairs = pd.read_csv(REPO / "data/stackcache/ahuna/change_pairs.csv")

    def vaz(product, lat, lon):
        g = G.loc[product]
        return view_dir(lat, lon, g.sc_lat, g.sc_lon, g.center_km)

    passing = st[st["pass_all"]].copy()
    for k in ("early", "late"):
        d = [vaz(p, a, o) for p, a, o in zip(passing[k], passing["lat"], passing["lon"])]
        passing[f"{k}_view_az"] = [round(x[0]) for x in d]
        passing[f"{k}_emission"] = [round(x[1], 1) for x in d]
        passing[f"{k}_date"] = [str(rows[p]["time"])[:10] for p in passing[k]]
    passing.to_csv(OUT / "passing_items.csv", index=False)
    pairs = pairs.dropna(subset=["offset_after_px"])
    pairs = pairs[pairs["valid_px"] > 0].copy()
    pairs["late_date"] = [str(rows[p]["time"])[:10] for p in pairs["late"]]
    pairs["late_in_2016_07_29_30"] = pairs["late_date"].isin(["2016-07-29", "2016-07-30"])
    pairs["blobs_per_100km2"] = pairs["blobs"] / pairs["km2"] * 100
    pairs.to_csv(OUT / "pairs_blobs.csv", index=False)
    return passing, pairs


def main() -> None:
    idx = cached_index("ahuna")
    rows = {r["product"]: r for r in idx[idx["filter"] == 1].to_dict("records")}
    G = geom_index().drop_duplicates("product").set_index("product")
    allcov = geometry_tables(rows)
    geo = allcov.set_index("product")

    # every cached clear frame with data at the place
    cov = []
    for p, r in rows.items():
        f = r["factor"]
        w = window("ahuna", r, CL // f, CL // f + 1, CS // f, CS // f + 1)
        if np.isfinite(w["dn"][0, 0]):
            cov.append(p)
    cov.sort(key=lambda p: rows[p]["time"])
    f1 = [p for p in cov if rows[p]["factor"] == 1]

    crops, zmaps, vals = series(rows, f1)
    ser = pd.read_csv(REPO / "data/stackcache/ahuna/change_series.csv", parse_dates=["time"])
    ser = ser[ser["spot"] == SPOT].copy()
    ser["reproduced"] = ser["product"].map(vals).fillna(0.0)
    for k in ("view_az_spot", "emission_spot", "sun_az_spot", "sun_el_spot"):
        ser[k] = ser["product"].map(geo[k])
    ser.to_csv(OUT / "series_f1.csv", index=False)
    series_figure(rows, f1, crops, zmaps, vals, geo)

    dn, craters = shadow_craters(rows[EARLY])
    own_centre = (114.85, 284.08)          # centroid of the place's own shadow in the early frame (grid px)
    pop_rows, stacks, mins, owns = [], {}, {}, {}
    for p in NE + SE + ["FC21B0062063_16107120255F1B", "FC21B0062337_16108151834F1B", "FC21B0064558_16127125901F1B"]:
        r, w = pair_residual(rows, p)
        stack, m, own_min, own_cut = crater_measures(r, w, craters, own_centre)
        stacks[p], mins[p], owns[p] = stack, m, own_cut
        g = geo.loc[p]
        pop_rows.append({"product": p, "date": str(rows[p]["time"])[:10], "view_az": g.view_az_spot,
                         "emission": g.emission_spot, "sun_el": g.sun_el_spot, "n_craters": int(np.isfinite(m).sum()),
                         "others_median_min": round(float(np.nanmedian(m)), 3),
                         "others_n_le_-0.15": int((m <= -0.15).sum()),
                         "own_crater_min": round(float(own_min), 3) if np.isfinite(own_min) else None,
                         "share_others_le_own": round(float(np.nanmean(m <= own_min)), 3) if np.isfinite(own_min) else None,
                         "stack_value_at_place_offset": round(float(stack[13, 8]), 3),
                         "place_value_stack_py": round(vals[p], 3)})
    pop = pd.DataFrame(pop_rows)
    pop.to_csv(OUT / "crater_population.csv", index=False)
    print(pop.to_string())

    # decisive figure
    hw = 10
    imgs = []
    for _, c in craters:
        y, x = int(round(c[0])), int(round(c[1]))
        cr = dn[max(y - hw, 0):y + hw + 1, max(x - hw, 0):x + hw + 1]
        if cr.shape == (21, 21) and np.isfinite(cr).mean() >= 0.95:
            imgs.append(cr / np.nanmedian(cr))
    y, x = int(round(own_centre[0])) - EW[0], int(round(own_centre[1])) - EW[2]
    own_img = dn[y - hw:y + hw + 1, x - hw:x + hw + 1]
    fig, ax = plt.subplots(2, 4, figsize=(16, 8))
    kw = dict(cmap="RdBu_r", vmin=-0.15, vmax=0.15)
    ax[0, 0].imshow(own_img, cmap="gray")
    ax[0, 0].set_title("the place's crater, early frame\n(32 m px, 670 m square, north up)", fontsize=9)
    ax[0, 1].imshow(np.nanmean([owns[p] for p in NE if owns[p] is not None], 0), **kw)
    ax[0, 1].set_title("its log ratio: mean of the 'after' frames with the crater whole\n(Jul 7, Jul 30; viewed from NE) / early", fontsize=9)
    ax[0, 2].imshow(np.nanmean([owns[p] for p in SE if owns[p] is not None], 0), **kw)
    ax[0, 2].set_title("its log ratio: mean of 4 frames at the same Sun\n(Jun 12 - Jul 5; viewed from SE) / early", fontsize=9)
    ax[1, 0].imshow(np.nanmean(imgs, 0), cmap="gray")
    ax[1, 0].set_title(f"mean of {len(imgs)} other small shadowed craters\n(6-30 px shadows), early frame", fontsize=9)
    ax[1, 1].imshow(np.nanmean([stacks[p] for p in NE], 0), **kw)
    ax[1, 1].set_title("same craters, mean log ratio:\nthe 4 NE-viewed frames / early", fontsize=9)
    im = ax[1, 2].imshow(np.nanmean([stacks[p] for p in SE], 0), **kw)
    ax[1, 2].set_title("same craters, mean log ratio:\nthe 4 SE-viewed frames / early", fontsize=9)
    for a in ax[:, :3].ravel():
        a.plot(hw - 2, hw + 3, "k+", ms=12, mew=2)
        a.set_xticks([]), a.set_yticks([])
    plt.colorbar(im, ax=ax[1, 2], fraction=0.046, label="log ratio")
    aNE = np.concatenate([mins[p] for p in NE])
    aSE = np.concatenate([mins[p] for p in SE])
    bins = np.linspace(-0.5, 0.05, 45)
    ax[0, 3].hist(aSE[np.isfinite(aSE)], bins, alpha=0.6, density=True, label=f"SE-viewed ({np.isfinite(aSE).sum()} crater-frames)")
    ax[0, 3].hist(aNE[np.isfinite(aNE)], bins, alpha=0.6, density=True, label=f"NE-viewed ({np.isfinite(aNE).sum()})")
    for v in pop.loc[pop["product"].isin(NE), "own_crater_min"].dropna():
        ax[0, 3].axvline(v, color="r", lw=1)
    ax[0, 3].set_title("most negative 2x2 log ratio within 5 px of each\nshadow (red lines: the place's crater)", fontsize=9)
    ax[0, 3].legend(fontsize=7)
    sc = ax[1, 3].scatter(ser["time"], ser["value"], c=ser["view_az_spot"], cmap="twilight", vmin=0, vmax=360, s=40, edgecolor="k")
    plt.colorbar(sc, ax=ax[1, 3], label="azimuth to the spacecraft (deg)")
    ax[1, 3].set_title("stack.py series at the place\n(colour = direction it was viewed from)", fontsize=9)
    ax[1, 3].set_ylabel("log ratio to the early frame")
    ax[1, 3].tick_params(axis="x", labelrotation=45, labelsize=7)
    fig.suptitle("change_-03.4564_309.1055: the dark 'after' state is seen only in frames viewed from the NE, and the same "
                 "dark lobe at the SW end of the shadow appears at other small craters in those frames", fontsize=10)
    fig.tight_layout()
    fig.savefig(OUT / "decisive_viewing_direction.png", dpi=90)
    plt.close(fig)

    rk = rank_factor4(rows, [p for p in cov if rows[p]["factor"] in (1, 4)], craters)
    rk = rk.merge(geo[["view_az_spot", "emission_spot", "sun_el_spot", "sun_az_spot"]], left_on="product", right_index=True)
    rk.to_csv(OUT / "rank_factor4.csv", index=False)
    print(rk.to_string())

    vals4 = rk.set_index("product")[["spot_minus_median", "pct_rank"]].to_dict("index")
    allcov["reading"] = [reading(r, vals4) for r in allcov.to_dict("records")]
    allcov.to_csv(OUT / "covering_all.csv", index=False)
    print(allcov["reading"].str.split(":").str[0].value_counts().to_string())

    passing, pairs = box_tallies(rows, G)
    print(passing[["spot", "lat", "lon", "early_date", "late_date", "early_view_az", "late_view_az", "late_emission", "score"]].to_string())
    print(pairs.groupby("late_in_2016_07_29_30")[["blobs", "blobs_per_100km2"]].describe().to_string())


if __name__ == "__main__":
    main()

"""Every main heat spot against every other processed cube that sees the same ground point.

For each of the 1,602 main spots (chance_pairs.main_spots) and each other cube (main or practice-labelled)
whose usable pixel lies within one pixel of the spot: that cube's dT there, whether it has a flagged spot
within the frozen match limit (2 px of the coarser cube), and the geometry of both cubes at the point.
Writes revisit.csv and revisit_summary.json, fig/revisit.png.
"""
from __future__ import annotations

import json

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from scipy.spatial import cKDTree  # noqa: E402

from chance_pairs import main_spots  # noqa: E402
from common import HI, LO, OUT, index, local_time, unit, vh  # noqa: E402

R = vh.R_KM


def geom_at(c, ln, sm, r):
    lat, lon = c["lat"][ln, sm], c["lon"][ln, sm]
    ell = float(np.degrees(np.arccos(np.clip(unit(lat, lon) @ unit(r["sun_lat"], r["sun_lon"]), -1, 1))))
    return {"inc_local": float(c["inc"][ln, sm]), "inc_ell": ell, "emi": float(c["emi"][ln, sm]),
            "lt": float(local_time(lon, r["sun_lon"]))}


def main():
    spots = main_spots()
    xyz = unit(spots["lat"].to_numpy(float), spots["lon"].to_numpy(float)) * R
    res_a = spots["res_m"].to_numpy(float) / 1000
    date_a = pd.to_datetime(spots["time"]).dt.date.astype(str).to_numpy()
    tierA_frames = set()
    t = pd.read_csv(OUT.parent.parent / "ceres-search/results/main/candidates/global/tiers_heat.csv")
    for fr in t.loc[t.tier == "A", "frames"]:
        tierA_frames |= set(fr.split(";"))
    # own geometry of each spot
    own = []
    for s in spots.to_dict("records"):
        c = vh.residuals(index().loc[s["product"]].to_dict() | {"product": s["product"]}, False)
        own.append(geom_at(c, int(s["line"]), int(s["samp"]), index().loc[s["product"]]))
    own = pd.DataFrame(own)
    spot_xyz_by_cube = {p: (np.flatnonzero(spots["product"].to_numpy() == p)) for p in spots["product"].unique()}
    rows = []
    for p, r in index().iterrows():
        c = vh.residuals(r.to_dict() | {"product": p}, False)
        if c is None:
            continue
        use = c["use"]
        li = np.flatnonzero(use.ravel())
        pts = unit(c["lat"].ravel()[li], c["lon"].ravel()[li]) * R
        tree = cKDTree(pts)
        res_b = c["res"].ravel()[li] / 1000
        d, k = tree.query(xyz, distance_upper_bound=float(res_b.max()))
        hit = np.flatnonzero(np.isfinite(d))
        hit = hit[(d[hit] <= res_b[k[hit]]) & (spots["product"].to_numpy()[hit] != p)]
        if not len(hit):
            continue
        flag = vh.flag(c["dt"], LO, HI)
        fl = np.flatnonzero(flag.ravel())
        ftree = cKDTree(unit(c["lat"].ravel()[fl], c["lon"].ravel()[fl]) * R) if len(fl) else None
        own_sp = spot_xyz_by_cube.get(p, np.array([], int))
        stree = cKDTree(xyz[own_sp]) if len(own_sp) else None
        date_b = r["time"][:10]
        for h in hit:
            kk = li[k[h]]
            ln, sm = np.unravel_index(kk, use.shape)
            lim = 2 * max(res_a[h], res_b[k[h]])
            g = geom_at(c, ln, sm, r)
            fl_near = bool(ftree is not None and ftree.query_ball_point(xyz[h], lim))
            sp_near = bool(stree is not None and stree.query_ball_point(xyz[h], lim))
            rows.append({"spot": h, "product_a": spots["product"].iat[h], "phase_a": spots["phase"].iat[h],
                         "date_a": date_a[h], "dT_a": spots["dT"].iat[h], "res_a_m": round(res_a[h] * 1000),
                         "product_b": p, "phase_b": c["phase"], "practice_b": bool(r["practice"]), "date_b": date_b,
                         "same_date": date_b == date_a[h], "res_b_m": round(res_b[k[h]] * 1000),
                         "dT_b": round(float(c["dt"][ln, sm]), 2), "flag_b_within_limit": fl_near,
                         "spot_b_within_limit": sp_near,
                         "inc_local_a": round(own.inc_local.iat[h], 1), "inc_local_b": round(g["inc_local"], 1),
                         "inc_ell_a": round(own.inc_ell.iat[h], 1), "inc_ell_b": round(g["inc_ell"], 1),
                         "lt_a": round(own["lt"].iat[h], 2), "lt_b": round(g["lt"], 2),
                         "emi_a": round(own.emi.iat[h], 1), "emi_b": round(g["emi"], 1),
                         "tierA_pair": spots["product"].iat[h] in tierA_frames and p in tierA_frames and sp_near})
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "revisit.csv", index=False)
    d = df[~df.same_date].copy()
    d["d_inc"] = (d.inc_local_b - d.inc_local_a).abs()
    d["d_lt"] = (d.lt_b - d.lt_a).abs()
    d["similar"] = (d.d_inc <= 5) & (d.d_lt <= 1.0)
    summ = {"spots": len(spots), "spots_seen_by_another_date": int(d.spot.nunique()),
            "pairs_other_date": len(d)}
    for name, sel in {"similar geometry (|d inc_local| <= 5 deg and |d local time| <= 1 h)": d.similar,
                      "different geometry": ~d.similar,
                      "other cube has inc_local < 50 deg": d.inc_local_b < 50,
                      "other cube has inc_local >= 55 deg": d.inc_local_b >= 55}.items():
        x = d[sel]
        summ[name] = {"pairs": len(x), "spots": int(x.spot.nunique()),
                      "repeat_spot_within_limit": int(x.spot_b_within_limit.sum()),
                      "repeat_share": round(float(x.spot_b_within_limit.mean()), 4) if len(x) else None,
                      "dT_b_median": round(float(x.dT_b.median()), 2) if len(x) else None,
                      "dT_b_over_10K_share": round(float((x.dT_b > 10).mean()), 3) if len(x) else None}
    (OUT / "revisit_summary.json").write_text(json.dumps(summ, indent=1))
    print(json.dumps(summ, indent=1))
    fig, axs = plt.subplots(1, 2, figsize=(10, 4))
    for ax, col, lab in ((axs[0], "d_inc", "|local incidence B - A| (deg)"), (axs[1], "d_lt", "|local time B - A| (h)")):
        rep = d[d.spot_b_within_limit]
        ax.scatter(d[col], d.dT_b, s=4, c="0.6", label="other cube, no repeat")
        ax.scatter(rep[col], rep.dT_b, s=10, c="r", label="other cube repeats the flag")
        ax.axhline(LO, color="k", lw=0.6, ls="--")
        ax.set_xlabel(lab)
        ax.set_ylabel("dT in the other cube at the spot (K)")
    axs[0].legend(fontsize=7)
    fig.suptitle("Main heat spots seen by a cube of another date", fontsize=9)
    fig.tight_layout()
    fig.savefig(OUT / "fig/revisit.png", dpi=110)


if __name__ == "__main__":
    main()

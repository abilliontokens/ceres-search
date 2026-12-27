"""Per-item verdict table and the summary numbers quoted in report.md.

Reads items_cubes.csv, coverage.csv, refl_model.csv (this folder) and the frozen repo files; writes
items_verdict.csv, saturation.json, pair_geometry.csv and fig/frozen_vs_refl.png.
"""
from __future__ import annotations

import json

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from common import LO, OUT, REPO, cube, gc_km  # noqa: E402


def line_step_m(p, ln, sm):
    c = cube(p)
    out = []
    for k in (-1, 1):
        if 0 <= ln + k < c["lat"].shape[0]:
            out.append(gc_km(c["lat"][ln, sm], c["lon"][ln, sm], c["lat"][ln + k, sm], c["lon"][ln + k, sm]) * 1000)
    return float(np.nanmean(out))


def main():
    it = pd.read_csv(OUT / "items_cubes.csv")
    cov = pd.read_csv(OUT / "coverage.csv")
    rm = pd.read_csv(OUT / "refl_model.csv")
    it = it.merge(rm[["product", "line", "samp", "dT_refl", "dT_both", "flag_refl", "flag_both",
                      "iof_percentile_at_same_inc"]], on=["product", "line", "samp"])
    it["line_step_m"] = [round(line_step_m(p, l_, s)) for p, l_, s in zip(it["product"], it["line"], it["samp"])]
    it.to_csv(OUT / "items_cubes_full.csv", index=False)

    # geometry of the two flagged dates of each item (hottest spot per cube)
    pg = []
    for cid, g in it.groupby("id", sort=False):
        g = g.sort_values("dT", ascending=False).drop_duplicates("product").sort_values("time")
        a, b = g.iloc[0], g.iloc[1]
        pg.append({"id": cid, "cube_a": a["product"][12:21], "cube_b": b["product"][12:21],
                   "days_apart": (pd.Timestamp(b["time"]) - pd.Timestamp(a["time"])).days,
                   "d_local_time_h": round(abs(a["local_time_h"] - b["local_time_h"]), 2),
                   "d_inc_local": round(abs(a["inc_local"] - b["inc_local"]), 1),
                   "d_inc_ellipsoid": round(abs(a["inc_ellipsoid"] - b["inc_ellipsoid"]), 1),
                   "d_emission": round(abs(a["emi"] - b["emi"]), 1),
                   "d_phase_angle": round(abs(a["phase_angle"] - b["phase_angle"]), 1)})
    pg = pd.DataFrame(pg)
    pg.to_csv(OUT / "pair_geometry.csv", index=False)

    rows = []
    for cid, g in it.groupby("id", sort=False):
        c = cov[(cov.id == cid) & ~cov.in_item]
        other_use = c[c.usable]
        lower = other_use[other_use.inc_local < 55]
        g1 = g.iloc[0]
        cubes = ";".join(sorted({p[12:21] for p in g["product"]}))
        key = (f"dT {g.dT.min():.1f}-{g.dT.max():.1f} K -> {g.dT_refl.min():.1f}-{g.dT_refl.max():.1f} K "
               f"with reflected-light illumination; I/F {g.iof_percentile_at_same_inc.min():.0f}-"
               f"{g.iof_percentile_at_same_inc.max():.0f}th pct at same DTM incidence")
        if len(lower):
            key += (f"; {len(lower)} other cube(s) at DTM inc < 55 deg: dT {lower.dT.min():.1f} to {lower.dT.max():.1f} K, "
                    "not flagged")
        unflagged_other = int((~other_use.flag_within_2px).sum())
        spot_cooler = bool((g["dT_fit"] < 2).any())
        if cid == "heat_-09.5155_010.9885":
            cause = ("DTM local incidence error on a 26.8 deg slope: incidence 64.9 and 70.0 deg (the cut) against "
                     "36-42 deg on the ellipsoid; in 512211954 the spot is no warmer than the pixels around it "
                     "(per-band dT_b -1.3 to -0.9 K)")
            verdict = "probably explained"
            confirm = "a cube at lower incidence over the spot (none usable in the four volumes: 497378151 has 71.5 deg)"
        else:
            cause = ("sunlit terrain brighter and warmer than its DTM incidence predicts (unresolved sun-facing slope, "
                     "or DTM/pointing mismatch), at high DTM incidence (55-70 deg) in the forenoon; repeated because "
                     "both cubes share the geometry")
            if len(lower) and not lower.flag_within_2px.any():
                verdict, confirm = "explained", ""
            else:
                verdict = "probably explained"
                confirm = ("a cube of the same spot at DTM incidence < 50 deg (none among the processed volumes) "
                           "showing no excess")
        rows.append({"id": cid, "zone": g1["zone"], "phase": "/".join(sorted(set(g["phase"]))), "cubes": cubes,
                     "cause": cause, "verdict": verdict, "would_confirm": confirm, "key_number": key,
                     "lookalike_rows": "Thermal-inertia / albedo terrain; Parallax / projection on relief; "
                                       "Registration / projection error",
                     "other_usable_cubes": len(other_use), "other_cubes_unflagged": unflagged_other,
                     "spot_not_warmer_than_ring_in_a_cube": spot_cooler,
                     "slope_deg": g1["slope_deg"], "crater_D_km": g1["crater_D_km"], "r_over_R": g1["r_over_R"],
                     "line_step_m_median": int(g["line_step_m"].median()), "res_m_median": int(g["res_m"].median())})
    v = pd.DataFrame(rows)
    v.to_csv(OUT / "items_verdict.csv", index=False)

    # saturation: where the 228,965 come from
    s = pd.read_csv(REPO / "data/vir/saturated_main.csv")
    sc = pd.read_csv(OUT / "scan_cubes.csv")
    m = sc[~sc.practice]
    sat = {"saturated_daytime_pixels_main": len(s),
           "by_phase": s.phase.value_counts().to_dict(),
           "top_samples": {int(k): int(v_) for k, v_ in s.samp.value_counts().head(8).items()},
           "share_sample_249": round(float((s.samp == 249).mean()), 3),
           "share_sample_108": round(float((s.samp == 108).mean()), 3),
           "practice_cubes_with_sat_array": int(sc[sc.practice].has_sat_array.sum()),
           "practice_cubes": int(sc.practice.sum()),
           "main_flagged_px": int(m.n_flag.sum()), "main_flagged_px_next_to_sat": int(m.n_flag_next_to_sat.sum()),
           "main_usable_px": int(m.n_use.sum()), "main_usable_px_next_to_sat": int(m.n_use_next_to_sat.sum()),
           "tierA_spot_pixels_with_sat_in_3x3": int((it.sat_in_3x3 > 0).sum()),
           "tierA_spot_pixels_with_sat_in_5x5": int((it.sat_in_5x5 > 0).sum()),
           "tierA_spot_pixels": len(it)}
    (OUT / "saturation.json").write_text(json.dumps(sat, indent=1))

    fig, ax = plt.subplots(figsize=(5, 4))
    for ph, g in it.groupby("phase"):
        ax.scatter(g.dT, g.dT_refl, s=18, label=ph)
    ax.axhline(LO, color="k", ls="--", lw=0.7)
    ax.axvline(LO, color="k", ls="--", lw=0.7)
    ax.set_xlabel("dT, frozen model (DTM incidence) (K)")
    ax.set_ylabel("dT, illumination from reflected light (K)")
    ax.set_title("48 Tier A spot pixels; dashed = 17.08 K", fontsize=9)
    ax.legend(fontsize=7)
    fig.tight_layout()
    fig.savefig(OUT / "fig/frozen_vs_refl.png", dpi=110)

    pd.set_option("display.width", 250)
    pd.set_option("display.max_colwidth", 200)
    print(pg.to_string())
    print(v[["id", "phase", "verdict", "key_number", "other_usable_cubes", "other_cubes_unflagged",
             "line_step_m_median", "res_m_median"]].to_string())
    print(json.dumps(sat, indent=1))
    print("ratio 1.2-2.4 > 1 in", int((it["ratio_1.2-2.4"] > 1).sum()), "of", len(it))
    print("all 10 bands > 10 K in", int((it.bands_dTb_over_10K == 10).sum()), "; band spread max",
          float((it.dTb_band_max - it.dTb_band_min).max()))


if __name__ == "__main__":
    main()

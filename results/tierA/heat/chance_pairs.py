"""The frozen chance test for heat repeats, rerun with cube pairs as the unit.

Rebuilds the 1,602 main spots exactly as candidates.py does (load_heat, area_cuts, spots_heat, practice cut),
reproduces chance_repeats (200 trials, same seed, same offsets), and in the same trials also counts
  - distinct cube pairs (two cubes of different dates holding matched spots of one repeat group),
  - distinct date pairs,
  - "cube-pair clusters": repeat groups merged when they share a cube (connected components of cubes).
Writes chance_pairs.json and chance_pairs_trials.csv.
"""
from __future__ import annotations

import itertools
import json

import numpy as np
import pandas as pd
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

from common import OUT
import candidates as cd  # noqa: E402  (src/ on the path through common)


def main_spots() -> pd.DataFrame:
    cf = cd.CutFlow("heat")
    items = cd.load_heat(True, cf)
    items = cd.area_cuts(items, cf, "global", True)
    items = cd.spots_heat(items, cf)
    is_p = items["practice"].astype(bool).to_numpy()
    return items[~is_p].reset_index(drop=True)


def units(df: pd.DataFrame, lat, lon, m) -> dict:
    """Repeat groups and their cube pairs, date pairs and cube clusters for one placement of the spots."""
    i, j = cd.match_pairs(df, m, lat, lon)
    n = len(df)
    g = connected_components(coo_matrix((np.ones(len(i)), (i, j)), shape=(n, n)), directed=False)[1]
    frame = df["frame"].to_numpy()
    date = pd.to_datetime(df["time"]).dt.date.astype(str).to_numpy()
    groups = [u for u in np.unique(g) if (g == u).sum() >= 2 and len(set(date[g == u])) >= 2]
    keep = set(groups)
    cube_pairs, date_pairs = set(), set()
    for a, b in zip(i, j):
        if g[a] in keep and date[a] != date[b]:
            cube_pairs.add(tuple(sorted((frame[a], frame[b]))))
            date_pairs.add(tuple(sorted((date[a], date[b]))))
    # groups sharing a cube are one cluster
    cubes = sorted({c for p in cube_pairs for c in p})
    idx = {c: k for k, c in enumerate(cubes)}
    if cubes:
        e = np.array([(idx[a], idx[b]) for a, b in cube_pairs])
        cc = connected_components(coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])),
                                             shape=(len(cubes), len(cubes))), directed=False)[0]
    else:
        cc = 0
    return {"groups": len(groups), "cube_pairs": len(cube_pairs), "date_pairs": len(date_pairs),
            "cube_clusters": int(cc), "pairs": sorted(cube_pairs)}


def main() -> None:
    df = main_spots()
    m = cd.MATCH["heat"]
    obs = units(df, None, None, m)
    frozen = cd.chance_repeats(df, m, cd.REPEAT["heat"])
    # same trials as chance_repeats (same seed, same draws), counting every unit
    k = np.arange(len(df))
    r_in = 3.0 * float(np.median(cd.limits_km(df, k, k, m)))
    r_out = 10.0 * r_in
    rng = np.random.default_rng(cd.SEED)
    frames, inv = np.unique(df["frame"].to_numpy(), return_inverse=True)
    rows = []
    for t in range(cd.TRIALS):
        dist = np.sqrt(rng.uniform(r_in**2, r_out**2, len(frames)))[inv]
        bearing = rng.uniform(0, 2 * np.pi, len(frames))[inv]
        lat, lon = cd.offset(df["lat"].to_numpy(float), df["lon"].to_numpy(float), dist, bearing)
        u = units(df, lat, lon, m)
        rows.append({"trial": t, **{k_: v for k_, v in u.items() if k_ != "pairs"},
                     "pairs": ";".join("|".join(p) for p in u["pairs"])})
    tr = pd.DataFrame(rows)
    tr.to_csv(OUT / "chance_pairs_trials.csv", index=False)

    def stat(col):
        x = tr[col].to_numpy()
        return {"observed": obs[col], "expected": round(float(x.mean()), 3), "p95": float(np.percentile(x, 95)),
                "max": int(x.max()), "trials_at_or_above_observed": int((x >= obs[col]).sum()),
                "poisson_p_at_least_observed": float(__import__("scipy.stats").stats.poisson.sf(obs[col] - 1, x.mean()))}

    # how clustered the observed groups are
    per_pair = {}
    for a, b in obs["pairs"]:
        per_pair[f"{a}|{b}"] = 0
    out = {
        "spots": len(df), "frozen_chance_repeats_rerun": frozen,
        "offset_km": [round(r_in, 3), round(r_out, 3)], "trials": cd.TRIALS, "seed": cd.SEED,
        "groups": stat("groups"), "cube_pairs": stat("cube_pairs"), "date_pairs": stat("date_pairs"),
        "cube_clusters": stat("cube_clusters"), "observed_cube_pairs": obs["pairs"],
        "trials_with_any_repeat": int((tr["groups"] > 0).sum()),
        "groups_per_cube_pair_in_trials_with_repeats": round(float(tr.loc[tr.cube_pairs > 0, "groups"].sum()
                                                                   / max(tr.loc[tr.cube_pairs > 0, "cube_pairs"].sum(), 1)), 3),
        "groups_per_cube_pair_observed": round(obs["groups"] / max(obs["cube_pairs"], 1), 3),
    }
    (OUT / "chance_pairs.json").write_text(json.dumps(out, indent=1))
    print(json.dumps({k: v for k, v in out.items() if k != "observed_cube_pairs"}, indent=1))
    for p in obs["pairs"]:
        print(p)


if __name__ == "__main__":
    main()

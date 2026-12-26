"""Phase 6: sensitivity re-measured on the main data, under the frozen rules (preregistration.md section 9).

Four measurements, one per command. Each works on the practice set by default and on the main set with
--open-main. Main data is refused unless the freeze tag `prereg-freeze-v1` exists in this repository and is an
ancestor of HEAD (so the rules of the run are the frozen ones, committed at or after the freeze). This file
changes no stream module; it calls them.

lights -- Tier A recall through the FROZEN repeat rule (candidates.light_repeat: matched at the same DTM
    ground point in 2 frames both <= 60 m/px, or 3 frames all <= 150 m/px, every pair matched). The lamps are
    the steady lamps the stream already planted in its own run (lights.plant, at lights.make_planted ground
    points, displaced by each frame's SPICE error); this command only re-reads those detections. It adds what
    the stream's own report does not say: which planted points the frames used for the matching actually
    cover at Tier A geometry, from frame metadata and the DTM night rule only (lights.seeing_frames, no
    pixels), and the recall over those covered points. Section 6.8 of the pre-registration: practice coverage
    is 0, so on practice the frozen rule can find nothing and the relaxed "matched in any two frames" rule is
    the only recall there; the practice run therefore prints both and states that the frozen one is not
    measurable before the freeze.
heat   -- Tier A recall through the MAIN grouping rule: flagged pixels of one cube become one spot
    (candidates.spots_heat), spots of different cubes are one place when they match within 2 VIR px of the
    coarser cube (candidates.MATCH["heat"]) and Tier A needs that place flagged on >= 2 dates. The practice
    measurement (vir_heat.tier_a_heat) planted the spot at the nearest usable pixel of each covering cube and
    counted the pixel itself as the detection, with no grouping; section 6.9 of the pre-registration says the
    main-rule recall is measured in Phase 6. That is this command. It also repeats the exact-points rule from
    the same planted points, so the difference between the two rules is a number, not a guess.
structures -- the recall and limit tables under the frozen candidate rule (both reviewers label a tile
    `artificial-looking`, section 6.5), from the merged review table of each area's own sheets, by fake type
    and long side, with limits from limits.size_limits (section 9: each size is limited by its own fakes).
    The merge (sheets.py merge) already writes per-area tables; this command reads the merged tables, makes
    the three areas one table, checks that every fake carries a label from every reviewer, and checks the
    fake counts against the review-set ladder (sheets.REVIEW_SETS, sheets.LADDER). A short count means
    sheets were left out, so it is an error, not a small denominator.
gamma  -- 200 point sources per amplitude (2 to 8 sigma, 1 sigma apart), each in a fresh realisation of the
    counts: per GRaND row a background drawn around the fitted model with the measured chi^2/dof scatter, plus
    Poisson counts of the source, from an independent seed per fake (master seed recorded). (a) The global
    scan: fakes at random places on the sphere, found when the scan peaks above the frozen threshold within
    20 degrees of the fake, Tier A when also >= 2 sigma in both phases (section 10). (b) The fixed test: fakes
    at the test position (the Ahuna gazetteer centre in the main set, the Haulani centre on practice, as in
    candidates.gamma_practice), found when the score TS there reaches 9.

Every limit uses the one-sided 95% Clopper-Pearson lower bound of the measured recall (limits.py), with frames
and cubes as the trials for lights and heat (lights.cluster_limit) and one fake as one trial for gamma.

Usage (on the server, repo root):
    .venv/bin/python src/phase6.py lights                   # practice: relaxed rule only (see above)
    .venv/bin/python src/phase6.py lights --open-main       # after the lights main run
    .venv/bin/python src/phase6.py heat [--open-main]       # after the heat run (uses data/vir/geo)
    .venv/bin/python src/phase6.py structures --open-main   # after sheets.py merge for the three areas
    .venv/bin/python src/phase6.py gamma --open-main        # after the gamma main run (uses its threshold)

Practice runs write results/practice/phase6_selftest_<item>.json, main runs results/main/phase6_<item>.json
(structures also a .csv beside it). See docs/phase6.md for the order and the expected runtimes.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import ndimage
from scipy.spatial import cKDTree

from frames import AHUNA_LATLON, select_night
from limits import limit, size_limits
from pds import DATA, R_KM, ROOT

FREEZE_TAG = "prereg-freeze-v1"
SEED = 20261226
AREAS = ("ahuna", "occator", "region")
# the practice stand-in for the fixed gamma test at Ahuna: the Haulani gazetteer centre,
# the point candidates.gamma_practice uses
HAULANI_LATLON = (5.76, 10.77)
PRACTICE_REVIEWS = {
    "practice_round1": ("key_round1.csv", {"R1": "practice_r1.csv", "R3": "practice_r3.csv"}),
    "practice_round2": ("key_round2.csv", {"R4": "practice2_r4.csv", "R5": "practice2_r5.csv"}),
}
WIN = 15  # half side of the window a planted heat spot is re-flagged inside


class Refused(RuntimeError):
    """Main data asked for before the freeze."""


def frozen(root: Path = ROOT, tag: str = FREEZE_TAG) -> bool:
    """True when the freeze tag exists in this repository and is an ancestor of HEAD.

    The ancestor condition makes a checkout that holds the tag but runs code from before it count as
    unfrozen: the main runs must use the frozen code (or code amended on top of it), not an old tree."""
    git = ["git", "-C", str(root)]
    tags = subprocess.run(git + ["tag", "-l", tag], capture_output=True, text=True).stdout.strip()
    if tag not in tags.split():
        return False
    return subprocess.run(git + ["merge-base", "--is-ancestor", tag, "HEAD"]).returncode == 0


def guard(open_main: bool, item: str) -> None:
    """Refuse the main set until the freeze exists. Every command calls this before it reads anything, so a
    refusal never depends on how far the main runs have got."""
    if open_main and not frozen():
        raise Refused(f"phase6 {item}: --open-main needs the freeze tag {FREEZE_TAG} in {ROOT} as an ancestor "
                      "of HEAD; the main set is still closed. Run without --open-main for the practice set.")


def set_name(open_main: bool) -> str:
    return "main" if open_main else "practice"


def out_path(open_main: bool, item: str) -> Path:
    p = ROOT / "results" / (f"main/phase6_{item}.json" if open_main else f"practice/phase6_selftest_{item}.json")
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def write(open_main: bool, item: str, out: dict) -> dict:
    out = {"item": item, "set": set_name(open_main), "freeze_tag": FREEZE_TAG if frozen() else None} | out
    p = out_path(open_main, item)
    p.write_text(json.dumps(out, indent=1, default=str) + "\n")
    print("wrote", p.relative_to(ROOT), flush=True)
    return out


# ------------------------------------------------------------------ lights

def planted_detections(records: list[dict], hot: dict) -> pd.DataFrame:
    """Every detection of a planted steady lamp, after the cuts a real source gets (night rule on the DTM,
    detector hot pixels, the shadow ray). The same cuts as the stream's own Tier A table, built here so the
    frozen rule and the relaxed rule can both be run over it."""
    import lights as L
    from candidates import night_rule

    rows = [h | {"camera": r["product"][:3]} for r in records for h in r.get("planted", [])]
    df = pd.DataFrame(rows, columns=["point", "power", "frame", "line", "samp", "res_m", "lat", "lon", "h_m",
                                     "z", "flux", "camera", "sunlit"])
    if not len(df):
        return df
    sun = select_night().set_index("product")[["sun_lat", "sun_lon"]]
    df = df.assign(sun_lat=df["frame"].map(sun.sun_lat), sun_lon=df["frame"].map(sun.sun_lon),
                   on_dtm=np.isfinite(df.lat), emi=0.0, parallax_emi=0.0)  # DTM points: no parallax
    df = df[np.isfinite(df.lat) & night_rule(df.lat, df.lon, df.res_m, df.sun_lat, df.sun_lon)]
    df = df[[not L.near_hot(int(h.line), int(h.samp), hot[h.camera], 1024) for h in df.itertuples()]]
    if len(df):  # the shadow ray, once per frame and point: all powers share the planted pixel
        lit = {k: L.sunlit(h.lat, h.lon, h.h_m, h.sun_lat, h.sun_lon)
               for k, h in {(h.frame, h.point): h for h in df.itertuples()}.items()}
        df = df[[not lit[(h.frame, h.point)] for h in df.itertuples()]]
    return df


def repeated(group: pd.DataFrame, match, frozen_rule: bool) -> bool:
    """One planted point at one power: does the repeat rule find it?

    frozen_rule False is the practice reading ("matched in any two frames", pre-registration section 6.8)."""
    from candidates import light_repeat, match_pairs

    return (light_repeat(group, match) is not None) if frozen_rule else (len(match_pairs(group, match)[0]) > 0)


def lamp_limits(df: pd.DataFrame, points: list[int], clusters: dict[int, tuple], frozen_rule: bool) -> dict:
    """Found points and limits per planted power, over `points` (a subset of one area's planted points).

    Trials follow section 9: points seen by the same set of frames count as one trial (cluster_limit)."""
    import lights as L
    from candidates import MATCH

    m = MATCH["lights"]
    if not points:  # no trial at all: nothing measured, not a recall of zero
        return {str(power): {"points": 0, "found_points": 0, "trial_clusters": 0, "recall": None,
                             "recall_low95": None, "n_max": None, "text": "not measured (no points)"}
                for power in L.POWERS}
    keys: dict[tuple, list[int]] = {}
    for p in points:
        keys.setdefault(clusters.get(int(p), ()), []).append(int(p))
    out = {}
    for power in L.POWERS:
        s = df[(df.power == power) & df.point.isin(points)] if len(df) else df
        found = {int(p) for p, g in (s.groupby("point") if len(s) else []) if repeated(g, m, frozen_rule)}
        f_c = np.array([sum(p in found for p in ps) for ps in keys.values()], float)
        n_c = np.array([len(ps) for ps in keys.values()], float)
        out[str(power)] = L.cluster_limit(f_c, n_c) | {"points": len(points), "found_points": len(found),
                                                       "trial_clusters": len(keys)}
    return out


def lights(open_main: bool, cross_check_stream: bool = True) -> dict:
    """Frozen-rule Tier A recall of the steady lamps, per area and power, over the points the frames cover.

    Coverage comes from frame metadata only: lights.seeing_frames keeps (point, frame) pairs where the frame
    sees the point at night (field of view, sphere incidence and emission, and candidates.night_rule at the
    point), lights.covered then asks for 2 frames <= 60 m/px or 3 <= 150 m/px. No frame pixels are read."""
    guard(open_main, "lights")
    import lights as L
    from candidates import LIGHT_MID_M

    kind = set_name(open_main)
    records = L.load_records(kind)
    used = [r for r in records if not (open_main and r.get("practice"))]
    if not records or not any(r.get("planted") is not None for r in used):
        raise FileNotFoundError(f"data/lights/{kind}: no lamps planted yet; run lights.py run"
                                + (" --open-main" if open_main else "") + " first")
    pts = L.planted_points(open_main)
    if not len(pts):
        raise FileNotFoundError(f"{L.planted_path(open_main)}: the planted lamp list is missing")
    hot = L.hot_pixels(L.load_records("practice"))  # hot pixels come from the practice run only
    df = planted_detections(used, hot)

    frames = L.night(open_main)
    if open_main:
        frames = frames[~frames["practice"]]
    frames = frames[frames["m_px"] <= LIGHT_MID_M].reset_index(drop=True)  # coarser frames never count for Tier A
    seen = L.seeing_frames(frames, pts.lat.to_numpy(float), pts.lon.to_numpy(float))
    # seeing_frames numbers points by their row in pts; covered() wants those rows
    cov = L.covered(seen, len(pts)) if len(seen) else np.zeros(len(pts), bool)
    ids = pts.point.to_numpy(int)
    covered_ids = set(ids[cov].tolist())
    covers = {int(ids[r]): tuple(sorted(set(g["frame"]))) for r, g in seen.groupby("point")}
    # trials for the all-points readings, as in lights.tier_a: points detected in the same set of frames
    # (any resolution) count as one trial. The covered-points reading clusters by the <= 150 m/px covering
    # frames from the metadata above, because those are the frames the frozen rule can use.
    det_covers = {int(p): tuple(sorted(set(g["frame"])))
                  for p, g in (df.groupby("point") if len(df) else [])}

    out = {"rule": ("frozen: same DTM ground point in >= 2 frames both <= 60 m/px or >= 3 frames all <= "
                    "150 m/px, every pair matched (candidates.light_repeat); relaxed: any matched pair"),
           "records": len(records), "records_used": len(used), "frames_for_coverage": len(frames),
           "planted_points": int(len(pts)), "points_detected_any_power": int(df["point"].nunique()) if len(df) else 0,
           "coverage_source": "frame index (field of view, subsolar and spacecraft points, pixel size) plus "
                              "candidates.night_rule on the HAMO DTM; no frame pixels read",
           "areas": {}}
    any_covered = False
    for area, gp in pts.groupby("area"):
        ids = [int(p) for p in gp.point]
        inside = [p for p in ids if p in covered_ids]
        any_covered |= bool(inside)
        out["areas"][area] = {"planted_points": len(ids), "covered_points": len(inside),
                              "covered_share": round(len(inside) / len(ids), 4),
                              "covered_share_low95": limit(len(inside), len(ids))["recall_low95"],
                              "frozen_rule_at_covered_points": lamp_limits(df, inside, covers, True),
                              "frozen_rule_at_all_points": lamp_limits(df, ids, det_covers, True),
                              "relaxed_rule_at_all_points": lamp_limits(df, ids, det_covers, False)}
    out["frozen_rule_measurable"] = any_covered
    if not any_covered:
        out["note"] = ("no planted point is covered by 2 frames <= 60 m/px or 3 frames <= 150 m/px in this set, "
                       "so the frozen Tier A rule cannot find any lamp here and its recall is not a measurement; "
                       "the relaxed numbers are the practice reading (pre-registration section 6.8).")
    if cross_check_stream:  # the relaxed reading over every point must agree with the stream's own table
        from lights import tier_a

        theirs = tier_a(used, hot, open_main)["areas"]
        out["stream_check"] = {}
        for area, gp in pts.groupby("area"):
            mine = out["areas"][area][("frozen_rule_at_all_points" if open_main
                                        else "relaxed_rule_at_all_points")]
            out["stream_check"][area] = {p: [mine[p]["found_points"], theirs[area]["by_power"][p]["tier_a_points"]]
                                         for p in mine}
            out["stream_check"][area]["trial_clusters"] = [mine[str(L.POWERS[0])]["trial_clusters"],
                                                           theirs[area]["by_power"][str(L.POWERS[0])]["trial_clusters"]]
        out["stream_check"]["agree"] = all(v[0] == v[1]
                                           for name, d in out["stream_check"].items() if name != "agree"
                                           for v in d.values())
    return write(open_main, "lights", out)


# ------------------------------------------------------------------ heat

def heat_spot(cube: dict, line: int, samp: int, t_hot: float, fill: float, lo: float, hi: float) -> dict | None:
    """A hot spot of `t_hot` filling a fraction `fill` of the pixel at (line, samp), run through the flag
    rule: the spot the main rule would take from this cube (its hottest pixel), or None.

    The flag rule is vir_heat.flag over a window of 2*WIN+1 px around the planted pixel. A window, not the
    whole cube, because a single planted pixel can only change its own flag and the membership of the flagged
    group it sits in, and the rule needs only that group; a group running past the window still holds the
    planted pixel and its neighbour, so the flag decision is unchanged, though the group's hottest pixel
    could then be read inside instead of outside the window. Flagged groups this wide are the cosmic-ray
    clusters the practice report already counts.
    Fields are those of a vir_heat candidate row, plus `planted_flagged`: the planted pixel itself flagged,
    which is what the practice rule counted as a detection."""
    from vir_heat import flag

    r0, r1 = max(0, line - WIN), min(cube["dt"].shape[0], line + WIN + 1)
    c0, c1 = max(0, samp - WIN), min(cube["dt"].shape[1], samp + WIN + 1)
    dt = cube["dt"][r0:r1, c0:c1].astype(float)
    rad = cube["band"].with_hot_spot(cube["rad"][line, samp], cube["t"][line, samp], t_hot, fill)
    new = cube["band"].temperature(rad) - (cube["t"][line, samp] - cube["dt"][line, samp])
    if not new > lo:
        return None  # the flag rule cannot flag a pixel at or below the lower threshold
    dt[line - r0, samp - c0] = new
    over = flag(dt, lo, hi)
    if not over[line - r0, samp - c0]:
        return None
    lab = ndimage.label(np.nan_to_num(dt, nan=-np.inf) > lo,
                        structure=np.ones((3, 3)))[0]
    mine = lab == lab[line - r0, samp - c0]
    i, j = np.unravel_index(int(np.argmax(np.where(mine, np.nan_to_num(dt, nan=-np.inf), -np.inf))), dt.shape)
    li, si = r0 + int(i), c0 + int(j)
    return {"product": cube["product"], "phase": cube["phase"], "frame": cube["product"],
            "time": cube.get("time", ""), "line": li, "samp": si, "lat": float(cube["lat"][li, si]),
            "lon": float(cube["lon"][li, si]), "dT": float(dt[i, j]), "T_b": float(cube["t"][li, si]),
            "res_m": float(cube["res"][li, si]), "planted": (li, si) == (line, samp),
            "planted_flagged": True}


def heat_grouped(spots: list[dict]) -> bool:
    """The main rule on one planted point: the spots its covering cubes gave are one place when they match
    within 2 VIR px of the coarser cube, and the place reaches Tier A when it was flagged on >= 2 dates."""
    from candidates import MATCH, REPEAT, groups_of

    if len(spots) < 2:
        return False
    df = pd.DataFrame(spots)
    g = groups_of(df, MATCH["heat"])
    return any(REPEAT["heat"](part, MATCH["heat"]) for _, part in df.groupby(g))


def heat(open_main: bool, n_points: int = 4000) -> dict:
    """Main-rule Tier A recall for steady hot spots, per area, temperature and hot area.

    Ground points are drawn exactly as the practice measurement drew them (the same seed, one draw per area in
    the same order), the covering cubes are the same, and each spot again puts all its light into the one
    usable pixel nearest the point (no VIR spatial response is known, section 6.9). Only the reading changes:
    the flagged group becomes a spot at its hottest pixel and the spots must match across cubes as real
    candidates do. Points covered by the same set of cubes count as one trial."""
    guard(open_main, "heat")
    import vir_heat as V
    from lights import AREA_SAMPLES, area_points, cluster_limit

    rows = V.select(open_main).to_dict("records")
    cubes = [c | {"practice": r["practice"]} for r in rows if (c := V.residuals(r, not open_main)) is not None]
    cubes = [c for c in cubes if not (open_main and c["practice"])]
    if not cubes:
        raise FileNotFoundError("data/vir/geo: no cubes readable; run vir_heat.py run"
                                + (" --open-main" if open_main else "") + " first")
    ref = json.loads((ROOT / "results/practice/heat.json").read_text())
    lo, hi = ref["threshold_9999_K"], ref["threshold_99999_K"]
    areas = list(AREA_SAMPLES) if open_main else list(V.PRACTICE_BOXES)
    dates = [str(c.get("time", ""))[:10] for c in cubes]

    trees = []  # per cube: tree of usable pixels, their positions, pixel sizes and ground areas
    for c in cubes:
        idx = np.flatnonzero(c["use"].ravel())
        la, lo_ = np.radians(c["lat"].ravel()[idx]), np.radians(c["lon"].ravel()[idx])
        xyz = np.c_[np.cos(la) * np.cos(lo_), np.cos(la) * np.sin(lo_), np.sin(la)] * R_KM
        res = c["res"].ravel()[idx] / 1000.0
        trees.append((cKDTree(xyz), idx, res, res**2 / np.cos(np.radians(c["emi"].ravel()[idx])) * 1e6))

    rng = np.random.default_rng(SEED)
    out = {"rule": ("main: flagged pixels of one cube to one spot at the hottest pixel, spots matched within "
                    "2 VIR px of the coarser cube, >= 2 dates; exact points: the planted pixel itself flagged in "
                    "cubes of >= 2 dates (the practice reading of vir_heat.tier_a_heat)"),
           "cubes_used": len(cubes), "threshold_9999_K": lo, "threshold_99999_K": hi, "areas": {}}
    for name in areas:
        lat, lon = area_points(name, n_points, rng)
        la, lo_ = np.radians(lat), np.radians(lon)
        pts = np.c_[np.cos(la) * np.cos(lo_), np.cos(la) * np.sin(lo_), np.sin(la)] * R_KM
        hits: list[list[tuple[int, int]]] = [[] for _ in range(len(pts))]
        areas_m2 = []
        for ci, (tree, _, res, area) in enumerate(trees):
            d, k = tree.query(pts, distance_upper_bound=float(res.max()))
            for p in np.flatnonzero(np.isfinite(d)):
                if d[p] <= res[k[p]]:
                    hits[p].append((ci, int(k[p])))
                    areas_m2.append(area[k[p]])
        covered = [p for p, h in enumerate(hits) if len({dates[ci] for ci, _ in h}) >= 2]
        rec = {"points": int(len(pts)), "covered": len(covered),
               "covered_share": round(len(covered) / len(pts), 4)}
        out["areas"][name] = rec
        if not covered:
            continue
        area = float(np.median(areas_m2))
        by_cube: dict[tuple[int, int], list[int]] = {}
        for p in covered:
            for ci, k in hits[p]:
                by_cube.setdefault((ci, k), []).append(p)
        found_main: dict[tuple[int, int], dict[int, list[dict]]] = {}
        found_exact: dict[tuple[int, int], dict[int, set]] = {}
        for (ci, k), here in by_cube.items():
            cube, (_, idx, _, _) = cubes[ci], trees[ci]
            line, samp = np.unravel_index(int(idx[k]), cube["dt"].shape)
            for ti, t_hot in enumerate(V.HOT_K):
                for fj, fill in enumerate(V.FILL):
                    spot = heat_spot(cube, int(line), int(samp), float(t_hot), float(fill), lo, hi)
                    if spot is None:
                        continue
                    for p in here:
                        found_main.setdefault((ti, fj), {}).setdefault(p, []).append(spot)
                        found_exact.setdefault((ti, fj), {}).setdefault(p, set()).add(dates[ci])
        keys: dict[tuple, list[int]] = {}
        for p in covered:
            keys.setdefault(tuple(sorted({ci for ci, _ in hits[p]})), []).append(p)
        rec |= {"trial_clusters": len(keys), "pixel_area_m2": round(area), "by_temperature": {}}
        for ti, t_hot in enumerate(V.HOT_K):
            by_fill = {}
            for fj, fill in enumerate(V.FILL):
                ok = {p for p, spots in found_main.get((ti, fj), {}).items() if heat_grouped(spots)}
                ex = {p for p, d in found_exact.get((ti, fj), {}).items() if len(d) >= 2}
                by_fill[f"{fill * area:.3g} m2"] = {
                    "main_rule": cluster_limit(np.array([sum(p in ok for p in ps) for ps in keys.values()], float),
                                               np.array([len(ps) for ps in keys.values()], float))
                    | {"found_points": len(ok)},
                    "exact_points_rule": cluster_limit(
                        np.array([sum(p in ex for p in ps) for ps in keys.values()], float),
                        np.array([len(ps) for ps in keys.values()], float)) | {"found_points": len(ex)},
                }
            rec["by_temperature"][str(t_hot)] = by_fill
    stored = ROOT / "results" / set_name(open_main) / "heat.json"
    if stored.exists():
        theirs = json.loads(stored.read_text()).get("tier_a", {})
        out["stream_check"] = {a: {"covered": [out["areas"][a]["covered"], t.get("covered")],
                                   "trial_clusters": [out["areas"][a].get("trial_clusters"),
                                                      t.get("trial_clusters")]}
                               for a, t in theirs.items() if a in out["areas"]}
        out["stream_check"]["agree"] = all(v[0] == v[1] for d in out["stream_check"].values()
                                           if isinstance(d, dict) for v in d.values())
    return write(open_main, "heat", out)


# ------------------------------------------------------------------ structures

def expected_ladder(area: str) -> dict[tuple[str, float], int]:
    """Fakes of each type and long side in an area's review set (sheets.LADDER, sheets.REVIEW_SETS).

    Grids are counted by their long side (up to 16 px for 5 x 5), as sheets.recall_table groups them, so type
    and long side, not sheets' size, is the key."""
    from fakes import fake_combos, long_side_px
    from sheets import LADDER, REVIEW_SETS

    n_per, _ = REVIEW_SETS[area]
    want: dict[tuple[str, float], int] = {}
    for t, sizes in LADDER.items():
        for s in sizes:
            combo = next(c for c in fake_combos() if c["type"] == t and c["size"] == s)
            want[(t, float(long_side_px(combo)))] = n_per
    return want


def structure_tables(area: str, merged: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """(recall per type, long side and reviewer; both-reviewer limits per type and size; counts of real tiles)
    from one merged review table, checked first: every fake labelled by every reviewer."""
    from sheets import ART, recall_table

    need = {"blind_id", "kind", "fake_type", "fake_long_side", "class", "reviewer"}
    if not need <= set(merged.columns):
        raise ValueError(f"{area}: the merged table lacks {sorted(need - set(merged.columns))}; "
                         "run sheets.py merge for this area first")
    who = sorted(merged["reviewer"].dropna().unique())
    if len(who) < 2:
        raise ValueError(f"{area}: one reviewer ({who}); the both-reviewer rule needs both")
    dup = int(merged.duplicated(["blind_id", "reviewer"]).sum())
    if dup:
        raise ValueError(f"{area}: {dup} blind IDs labelled twice by one reviewer")
    missing = int(merged["class"].isna().sum())
    if missing:
        raise ValueError(f"{area}: {missing} rows have no class; a reviewer did not label every sheet")
    labelled = merged.groupby("blind_id")["reviewer"].nunique()
    if not (labelled == len(who)).all():
        raise ValueError(f"{area}: {int((labelled != len(who)).sum())} tiles are not labelled by both reviewers")
    art = merged.assign(a=merged["class"].eq(ART)).pivot(index="blind_id", columns="reviewer", values="a")[who]
    key = merged.drop_duplicates("blind_id")
    real = key[key["kind"].eq("real")]
    n_art = art.reindex(real["blind_id"]).sum(axis=1)
    rec, pooled = recall_table(key, art)
    counts = {"tiles": int(len(key)), "real": int(len(real)), "fakes": int(key["kind"].eq("fake").sum()),
              "reviewers": who,
              "candidates_both_reviewers": int(n_art.eq(len(who)).sum()),
              "one_reviewer_only": int(n_art.between(1, len(who) - 1).sum())}
    return rec.assign(area=area), pooled.assign(area=area), counts


def practice_merged() -> dict[str, pd.DataFrame]:
    """The two committed practice rounds, merged in memory as whole reviewer tables (as figures.py does),
    plus the dry-run merged table when the server has it."""
    from sheets import merge_reviews

    out = {}
    d = ROOT / "results/practice/reviews"
    for name, (key_name, files) in PRACTICE_REVIEWS.items():
        key = pd.read_csv(d / key_name, dtype={"blind_id": str})
        revs = {}
        for who, f in files.items():
            df = pd.read_csv(d / f, dtype={"tile_id": str})
            df["tile_id"] = df["tile_id"].str.strip().str.upper()
            revs[who] = df
        out[name] = merge_reviews(key, revs)[0]
    dry = DATA / "review_keys/dryrun_merged.csv"
    if dry.exists():
        out["haulani_dryrun"] = pd.read_csv(dry, dtype={"blind_id": str})
    return out


def structures(open_main: bool, merged: dict[str, Path] | None = None) -> dict:
    """Recall and limits for the fakes inside each area's own sheets, under the both-reviewer rule.

    Contrast is the ladder's +-30%; both signs are one size row, as in sheets.recall_table. Limits hold for
    objects of that type and size in that area's sheets only (section 9)."""
    guard(open_main, "structures")
    if merged:
        tables = {a: pd.read_csv(p, dtype={"blind_id": str}) for a, p in merged.items()}
    elif open_main:
        tables = {a: pd.read_csv(DATA / "review_keys" / f"{a}_merged.csv", dtype={"blind_id": str})
                  for a in AREAS}
    else:
        tables = practice_merged()
    recs, pooled, out = [], [], {"rule": "a fake is found only when every reviewer labels it artificial-looking "
                                  "(both-reviewer rule, section 6.5); detector step none (section 9)",
                                 "areas": {}}
    for area, merged in tables.items():
        rec, pool, counts = structure_tables(area, merged)
        recs.append(rec)
        pooled.append(pool)
        out["areas"][area] = counts
        print(area, counts, flush=True)
        if open_main and area in AREAS:  # a short ladder means sheets were left out of the merge
            want = expected_ladder(area)
            got = {(t, float(s)): n for (t, s), n in
                   merged.drop_duplicates("blind_id").groupby(["fake_type", "fake_long_side"]).size().items()}
            if got != want:
                raise ValueError(f"{area}: the merged table holds fakes {got}, the review set expects {want}")
            out["areas"][area]["ladder_checked"] = True
    recall = pd.concat(recs, ignore_index=True)
    limits_tab = pd.concat(pooled, ignore_index=True)
    csv = out_path(open_main, "structures").with_suffix(".csv")
    limits_tab.to_csv(csv, index=False)
    print("wrote", csv.relative_to(ROOT), flush=True)
    out |= {"limits_csv": str(csv.relative_to(ROOT)), "recall": recall.to_dict("records"),
            "limits_both": limits_tab.to_dict("records")}
    return write(open_main, "structures", out)


# ------------------------------------------------------------------ gamma

GAMMA_SIGMAS = (2, 3, 4, 5, 6, 7, 8)  # fake amplitudes, 1 sigma apart, to show the rise of recall


def dispersion(ph, mu) -> float:
    """chi^2/dof of the background fit on the measured counts, at least 1 (gamma.chi2_dof)."""
    import gamma as G

    return max(1.0, G.chi2_dof(ph.y, mu, ph.X.shape[1]))


def fake_counts(ph, mu, c: float, amp: float, lat: float, lon: float, rng) -> np.ndarray:
    """One fresh realisation of a phase's counts with a point source in it.

    Background per GRaND row: counts drawn around the fitted background mu with variance c * mu (Poisson
    when c = 1, otherwise a gamma-Poisson mixture), so the fakes carry the scatter the measured counts show
    around the model (c = chi^2/dof of the fit). Source per row: Poisson(amp * m * live), m the frozen
    template (gamma.templates), exactly what gamma.add_fake adds."""
    import gamma as G

    lam = mu if c <= 1.0 else rng.gamma(mu / (c - 1.0), c - 1.0)
    m = G.templates(ph, np.array([lat]), np.array([lon]))[:, 0]
    return rng.poisson(lam) + rng.poisson(amp * m * ph.live)


def fake_residuals(phases, betas, disp, mus, amp, lat, lon, rng) -> list[np.ndarray]:
    """Per phase, live * (y - mu_refit) / mu_refit for one fake: the background is refitted on the fake's
    counts as gamma.inject does."""
    import gamma as G

    out = []
    for p, ph in enumerate(phases):
        y = fake_counts(ph, mus[p], disp[p], amp, lat, lon, rng)
        _, mu = G.fit(y, ph.live, ph.X, betas[p])
        out.append(ph.live * (y - mu) / mu)
    return out


def fake_rng(seed: int, kind: int, f: int, i: int) -> np.random.Generator:
    """An independent stream per fake: (master seed, 0 = scan / 1 = fixed point, amplitude, fake index)."""
    return np.random.default_rng([seed, kind, f, i])


def scan_fakes(phases, betas, mus, disp, info, threshold, seed, n=200, step=2.0,
               sigmas=GAMMA_SIGMAS) -> list[dict]:
    """n point sources per amplitude at random places (uniform on the sphere, which the scan grid covers),
    each in a fresh realisation of the counts, through the frozen scan. recovered: the scan's highest peak is
    above `threshold` and within gamma.SEP_DEG of the fake (gamma.inject's rule); tier_a: also >= 2 sigma in
    every phase at that peak. Amplitudes are multiples of the typical (median over the grid) sigma of a."""
    import gamma as G

    lat, lon = G.grid(step)
    info_arr = np.asarray(info)
    total = info_arr.sum(axis=0)
    sigma = float(np.median(1 / np.sqrt(total[total > 0])))
    out = []
    for f in sigmas:
        amp = f * sigma
        V = [np.empty((len(ph.y), n)) for ph in phases]
        pos = np.empty((n, 2))
        for i in range(n):
            rng = fake_rng(seed, 0, f, i)
            pos[i] = np.degrees(np.arcsin(rng.uniform(-1, 1))), rng.uniform(0, 360)
            for p, v in enumerate(fake_residuals(phases, betas, disp, mus, amp, pos[i, 0], pos[i, 1], rng)):
                V[p][:, i] = v
        Ulist = [np.concatenate([G.templates(ph, lat[s:s + G.CHUNK], lon[s:s + G.CHUNK]).T @ V[p]
                                 for s in range(0, len(lat), G.CHUNK)])
                 for p, ph in enumerate(phases)]
        ts, _ = G.to_ts(sum(Ulist), total)
        best = ts.argmax(axis=0)
        cos = np.sum(G.unit(lat[best], lon[best]) * G.unit(pos[:, 0], pos[:, 1]), axis=1)
        err = np.degrees(np.arccos(np.clip(cos, -1, 1)))
        hit = (ts[best, np.arange(n)] > threshold) & (err <= G.SEP_DEG)
        sig_p = [Ulist[p][best, np.arange(n)] / np.sqrt(np.maximum(info_arr[p, best], 1e-12))
                 for p in range(len(phases))]
        hit_a = hit & np.all(np.array(sig_p) >= 2.0, axis=0) if len(phases) > 1 else hit
        out.append({"sigma_units": f, "amplitude_cps_at_385km": round(amp, 5),
                    "recovered": limit(int(hit.sum()), n), "tier_a": limit(int(hit_a.sum()), n)})
        print("scan", f, out[-1]["recovered"]["recall"], out[-1]["tier_a"]["recall"], flush=True)
    return out


def point_fakes(phases, betas, mus, disp, point, seed, n=200, sigmas=GAMMA_SIGMAS) -> list[dict]:
    """n point sources per amplitude at the fixed test position, each in a fresh realisation of the counts;
    found when the score TS at the position reaches 9 (the fixed-test bar). Amplitudes are multiples of the
    sigma of a at that position."""
    import gamma as G

    plat, plon = np.array([point[0]]), np.array([point[1]])
    _, info_point = G.score(phases, mus, [np.zeros((len(ph.y), 1)) for ph in phases], plat, plon)
    total = info_point.sum(axis=0)
    sigma = float(1 / np.sqrt(total[0]))
    out = []
    for f in sigmas:
        amp = f * sigma
        V = [np.empty((len(ph.y), n)) for ph in phases]
        for i in range(n):
            for p, v in enumerate(fake_residuals(phases, betas, disp, mus, amp, point[0], point[1],
                                                 fake_rng(seed, 1, f, i))):
                V[p][:, i] = v
        U, _ = G.score(phases, mus, V, plat, plon)
        ts, a = G.to_ts(U, total)
        hit = ts[0] >= 9.0
        out.append({"sigma_units": f, "amplitude_cps_at_385km": round(amp, 5),
                    "median_fitted_amplitude": round(float(np.median(a[0])), 5),
                    "median_ts": round(float(np.median(ts[0])), 2), "targeted": limit(int(hit.sum()), n)})
        print("point", f, out[-1]["targeted"]["recall"], flush=True)
    return out


def gamma(open_main: bool, n: int = 200) -> dict:
    """Point sources at the fixed test position, against the threshold the run measured (the 99th percentile
    of the shuffle maxima: results/practice/gamma.json for HAMO, results/gamma/main.json for LAMO + XMO1).

    On practice the two halves of HAMO are the two phases, as in gamma.run, so the Tier A fraction means
    >= 2 sigma in both halves."""
    guard(open_main, "gamma")
    import gamma as G

    seed = SEED + 1
    lat, lon = G.grid()
    if open_main:
        thr_file = ROOT / "results/gamma/main.json"
        if not thr_file.exists():
            raise FileNotFoundError(f"{thr_file}: run gamma.py main --open-main first; its threshold is frozen")
        phases, betas, mus, info = G.prepare(["CSL", "CXL"], G.read_epg())
        _, scan_info = G.score(phases, mus, [(ph.live * (ph.y - mu) / mu)[:, None]
                                             for ph, mu in zip(phases, mus)], lat, lon)
        point, name = AHUNA_LATLON, "Ahuna"
    else:
        thr_file = ROOT / "results/practice/gamma.json"
        phases, _, _, info = G.prepare(["CSH"], G.read_epg())
        phases = G.split_halves(phases[0])
        betas, mus, scan_info = [], [], []
        for h in phases:
            b, mu = G.fit(h.y, h.live, h.X)
            betas.append(b)
            mus.append(mu)
            scan_info.append(G.score([h], [mu], [(h.live * (h.y - mu) / mu)[:, None]], lat, lon)[1][0])
        scan_info = np.array(scan_info)
        point, name = HAULANI_LATLON, "Haulani (stand-in for Ahuna)"
    threshold = float(json.loads(thr_file.read_text())["threshold_ts"])
    disp = [dispersion(ph, mu) for ph, mu in zip(phases, mus)]
    _, info_point = G.score(phases, mus, [np.zeros((len(ph.y), 1)) for ph in phases],
                             np.array([point[0]]), np.array([point[1]]))
    out = {"point": {"name": name, "lat": point[0], "lon": point[1]},
           "phases": [ph.name for ph in phases], "rows": [int(len(ph.y)) for ph in phases],
           "threshold_ts": threshold, "threshold_from": str(thr_file.relative_to(ROOT)),
           "typical_sigma_a_cps": round(float(np.median(1 / np.sqrt(scan_info.sum(axis=0)))), 5),
           "sigma_a_at_point_cps": round(float(1 / np.sqrt(info_point.sum())), 5),
           "fakes_per_amplitude": n, "master_seed": seed,
           "seed_rule": "fake i at amplitude f uses numpy default_rng([master_seed, kind, f, i]); kind 0 scan, 1 point",
           "background_dispersion_chi2_dof": [round(c, 4) for c in disp],
           "counts": ("every fake is a fresh realisation: per GRaND row, background drawn around the fitted "
                      "background with variance chi2/dof x mu (gamma-Poisson), plus Poisson(source counts from the "
                      "frozen template); the background is refitted on each fake"),
           "scan": {"positions": "uniform on the sphere", "rule": "highest scan peak above threshold_ts within "
                    "20 deg of the fake; tier_a also >= 2 sigma in every phase there",
                    "fakes": scan_fakes(phases, betas, mus, disp, scan_info, threshold, seed, n=n)},
           "fixed_point": {"rule": "score TS at the fixed position >= 9; amplitudes in units of sigma_a_at_point_cps",
                           "fakes": point_fakes(phases, betas, mus, disp, point, seed, n=n)}}
    return write(open_main, "gamma", out)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("item", choices=["lights", "heat", "structures", "gamma"])
    ap.add_argument("--open-main", action="store_true",
                    help=f"main set; refused unless {FREEZE_TAG} is an ancestor of HEAD")
    ap.add_argument("--fakes", type=int, default=200, help="gamma: fakes per amplitude (frozen value 200)")
    ap.add_argument("--points", type=int, default=4000, help="heat: ground points per area (practice value 4000)")
    ap.add_argument("--merged", action="append", metavar="AREA=PATH",
                    help="structures: merged review table of an area (default data/review_keys/<area>_merged.csv)")
    ap.add_argument("--no-cross-check", action="store_true", help="lights: skip the lights.tier_a comparison")
    a = ap.parse_args(argv)
    try:
        guard(a.open_main, a.item)
        if a.item == "lights":
            lights(a.open_main, not a.no_cross_check)
        elif a.item == "heat":
            heat(a.open_main, a.points)
        elif a.item == "gamma":
            gamma(a.open_main, a.fakes)
        else:
            merged = None
            if a.merged:
                merged = {}
                for spec in a.merged:
                    name, sep, path = spec.partition("=")
                    if not sep or name not in AREAS:
                        ap.error(f"--merged wants AREA=PATH with AREA one of {AREAS}, got {spec}")
                    merged[name] = Path(path)
            structures(a.open_main, merged)
    except Refused as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())

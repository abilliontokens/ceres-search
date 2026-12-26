"""Phase 7 tiers and cut-flows on synthetic items (src/candidates.py)."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import candidates as C  # noqa: E402

M = C.Match(radius_px=4.3, min_det_sep_px=3.0)


def light(frame, lat, lon, line=500, samp=500, practice=False):
    return {"frame": frame, "camera": "FC2", "line": line, "samp": samp, "lat": lat, "lon": lon, "res_m": 100.0,
            "emi": 20.0, "time": "2016-06-01T00:00:00", "practice": practice}


def run(items, tmp_path, verdicts=None, open_main=False):
    cf = C.CutFlow("lights")
    df = pd.DataFrame(items)
    cf.start("synthetic sources", len(df))
    verdicts = verdicts or {}
    cands, stats, practice = C.run_points("lights", df, cf, "global", open_main, M,
                                          lambda s, cid: verdicts.get(cid, {}))
    t = C.finish("lights", [{k: v for k, v in c.items() if k != "_items"} for c in cands], cf, tmp_path)
    return t, pd.read_csv(tmp_path / "cutflow_lights.csv"), stats, practice


def test_repeat_pair_is_tier_a_single_is_b_explained_is_c_and_cutflow_adds_up(tmp_path):
    items = [light("F1", 40.0, 100.0, 100, 100), light("F2", 40.0005, 100.0004, 700, 300),  # 50 m apart
             light("F3", 10.0, 50.0), light("F4", 30.0, 200.0),
             light("F5", -10.4, 316.2)]  # Ahuna: closed in the practice set
    explained_id = C.cand_id("lights", *C.latlon(C.unit(30.0, 200.0)))
    t, cf, stats, _ = run(items, tmp_path, {explained_id: {"lookalike_verdict": "Cosmic-ray hits"}})
    tiers = dict(zip(t["frames"], t["tier"]))
    assert tiers == {"F1;F2": "A", "F3": "B", "F4": "C"}
    assert stats["repeat_groups_observed"] == 1
    assert C.cutflow_consistent(cf)
    blind = cf[cf["step"] == "blind areas"].iloc[0]
    assert (blind["n_in"], blind["removed"], blind["n_out"]) == (5, 1, 4)
    grouped = cf[cf["kind"] == "group"].iloc[0]
    assert (grouped["n_in"], grouped["n_out"]) == (4, 3)
    assert cf.loc[cf["kind"] == "tier", "n_out"].sum() == 3


def test_same_detector_pixel_and_distant_frames_do_not_repeat(tmp_path):
    items = [light("F1", 40.0, 100.0, 512, 512), light("F2", 40.0003, 100.0, 513, 512),  # hot-pixel spot
             light("F3", 20.0, 60.0), light("F4", 20.02, 60.0)]  # 2.2 km apart, limit 0.43 km
    t, cf, stats, _ = run(items, tmp_path)
    assert set(t["tier"]) == {"B"} and len(t) == 4
    assert stats["repeat_groups_observed"] == 0
    assert C.cutflow_consistent(cf)


def test_practice_frames_in_main_run_cannot_reach_tier_a(tmp_path):
    items = [light("P1", 40.0, 100.0, 100, 100, True), light("P2", 40.0, 100.0, 700, 300, True),
             light("F3", 10.0, 50.0)]
    t, cf, _, practice = run(items, tmp_path, open_main=True)
    assert list(t["frames"]) == ["F3"]
    assert [(c["frames"], c["tier"]) for c in practice] == [("P1;P2", "B")]
    assert C.cutflow_consistent(cf)


def test_chance_repeats_match_observed_for_unrelated_frames():
    """Two frames of independent random sources: observed repeats are chance, and the estimate agrees."""
    rng = np.random.default_rng(1)
    n = 400
    lat = rng.uniform(-1, 1, 2 * n)
    lon = 100 + rng.uniform(-1, 1, 2 * n)
    df = pd.DataFrame({"frame": ["A"] * n + ["B"] * n, "lat": lat, "lon": lon, "res_m": 100.0})
    m = C.Match(radius_px=1.0)
    obs = C.count_repeats(df, C.groups_of(df, m), C.REPEAT["lights"])
    exp = C.chance_repeats(df, m, C.REPEAT["lights"], trials=100)["expected"]
    assert obs > 5 and abs(obs - exp) < 4 * np.sqrt(exp)


def frames_table(az, art, heights):
    return pd.DataFrame({"sun_az": az, "artificial": art, "height_m": heights})


def test_structure_tiers():
    full = {"size_px": "6", "adjudicator_class": "artificial-looking"}
    ok = frames_table([90, 140], ["y", "y"], [100.0, 110.0])
    assert C.tier_structure({"seam": "agrees"}, ok, full)[0] == "A"
    assert C.tier_structure({"seam": "agrees"}, frames_table([90, 140], ["y", "n"], [100.0, 110.0]), full)[0] == "B"
    assert C.tier_structure({"seam": "agrees"}, frames_table([90, 100], ["y", "y"], [100.0, 110.0]), full)[0] == "B"
    assert C.tier_structure({"seam": "agrees"}, frames_table([90, 140], ["y", "y"], [100.0, 160.0]), full)[0] == "B"
    assert C.tier_structure({"seam": "agrees"}, ok, full | {"size_px": "2"})[0] == "B"
    assert C.tier_structure({"seam": "agrees"}, ok, full | {"adjudicator_class": "unclear"})[0] == "B"
    assert C.tier_structure({"seam": "agrees"}, ok, full | {"adjudicator_class": "crater"}) == ("C", "adjudicator: crater")
    assert C.tier_structure({"seam": "disagrees"}, ok, full | {"artifact_verdict": "artifact: mosaic seam"})[0] == "C"

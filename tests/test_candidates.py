"""Phase 7 tiers and cut-flows on synthetic items (src/candidates.py)."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import candidates as C  # noqa: E402

M = C.Match(radius_px=4.3, min_det_sep_px=3.0)


def light(frame, lat, lon, line=500, samp=500, practice=False, res=35.0):
    return {"frame": frame, "camera": "FC2", "line": line, "samp": samp, "lat": lat, "lon": lon, "res_m": res,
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


def test_coarse_frames_need_three_matched_frames(tmp_path):
    pair = [light("F1", 40.0, 100.0, 100, 100, res=100.0), light("F2", 40.0005, 100.0004, 700, 300, res=100.0)]
    t, _, stats, _ = run(pair, tmp_path)
    assert list(t["tier"]) == ["B"] and stats["repeat_groups_observed"] == 0
    triple = pair + [light("F3", 40.0, 100.0006, 300, 900, res=140.0)]
    t, _, stats, _ = run(triple, tmp_path)
    assert list(t["tier"]) == ["A"] and t["reason"][0].startswith("same ground point in 3 frames")
    too_coarse = pair + [light("F3", 40.0, 100.0006, 300, 900, res=300.0)]
    assert list(run(too_coarse, tmp_path)[0]["tier"]) == ["B"]


def test_sources_without_a_dtm_point_never_make_tier_a(tmp_path):
    pair = [light("F1", 40.0, 100.0, 100, 100), light("F2", 40.0005, 100.0004, 700, 300)]
    for s in pair:
        s["on_dtm"] = False
    assert list(run(pair, tmp_path)[0]["tier"]) == ["B"]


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
    df = pd.DataFrame({"frame": ["A"] * n + ["B"] * n, "lat": lat, "lon": lon, "res_m": 50.0})
    m = C.Match(radius_px=2.0)
    obs = C.count_repeats(df, C.groups_of(df, m), C.REPEAT["lights"], m)
    exp = C.chance_repeats(df, m, C.REPEAT["lights"], trials=100)["expected"]
    assert obs > 5 and abs(obs - exp) < 4 * np.sqrt(exp)


def frames_table(az, art, heights, m_px=None, visible=None, days=None, residual=None, absence=None):
    n = len(az)
    return pd.DataFrame({"product": [f"F{i}" for i in range(n)],
                         "time": [f"2016-06-{d:02d}" for d in (days or range(1, n + 1))],
                         "m_px": m_px or [35.0] * n, "grid_m": 32.0, "residual_px": residual or [0.2] * n,
                         "spot_inc": 50.0, "valid_frac": 1.0, "sun_az": az, "height_m": heights,
                         "visible": visible or [""] * n, "artificial": art, "absence": absence or [""] * n})


FULL = {"size_px": "6", "adjudicator_class": "artificial-looking"}  # 6 mosaic px = 5.5 px at 35 m/px
SEAM = {"seam": "agrees"}


def test_structure_tiers():
    ok = frames_table([90, 140], ["y", "y"], [100.0, 110.0])
    assert C.tier_structure(SEAM, ok, FULL)[0] == "A"
    assert C.tier_structure(SEAM, frames_table([90, 140], ["y", "n"], [100.0, 110.0]), FULL)[0] == "B"
    assert C.tier_structure(SEAM, frames_table([90, 140], ["y", "y"], [100.0, 200.0]), FULL)[0] == "B"
    assert C.tier_structure(SEAM, ok, FULL | {"size_px": "2"})[0] == "B"
    assert C.tier_structure(SEAM, ok, FULL | {"adjudicator_class": "unclear"})[0] == "B"
    assert C.tier_structure(SEAM, ok, FULL | {"adjudicator_class": "crater"}) == ("C", "adjudicator: crater")
    assert C.tier_structure({"seam": "disagrees"}, ok, FULL | {"artifact_verdict": "artifact: mosaic seam"})[0] == "C"


def other_sun(m_px_other, residual_other=0.2):
    """Two sharp frames on different dates under one Sun, plus an artificial-looking appearance under another."""
    return frames_table([75, 80, 140], ["y", "y", "y"], [100.0, 105.0, 102.0], m_px=[35.0, 35.0, m_px_other],
                        residual=[0.2, 0.2, residual_other])


def test_only_usable_frames_count_for_tier_a():
    tier, why = C.tier_structure(SEAM, other_sun(64.0), FULL)  # 3 px under the other Sun
    assert tier == "B, lighting-limited" and "seen, not counted in 1" in why
    assert C.tier_structure(SEAM, other_sun(38.4), FULL)[0] == "A"  # 5 px
    assert C.tier_structure(SEAM, other_sun(38.4, residual_other=1.5), FULL)[0] == "B, lighting-limited"
    assert C.tier_structure(SEAM, frames_table([75, 80, 140], ["y", "y", ""], [100.0, 105.0, np.nan],
                                               days=[3, 3, 5]), FULL)[0] == "B"  # one date, other Sun usable
    summary = C.lighting_summary(C.lighting(other_sun(64.0), 6.0))
    assert summary["max_az_diff_all"] == 65.0 and summary["max_az_diff_usable"] == 5.0
    assert summary["obj_px_at_max_az_all"][1] == 3.0


def test_absence_counts_only_where_planted_copies_are_found():
    base = dict(az=[75, 80, 140], art=["y", "y", ""], heights=[100.0, 105.0, np.nan], m_px=[35.0, 35.0, 38.4],
                visible=["y", "y", "n"])
    tier, why = C.tier_structure(SEAM, frames_table(**base, absence=["", "", "evidence"]), FULL)
    assert tier == "C" and why.startswith("absent in 1 usable frame")
    tier, why = C.tier_structure(SEAM, frames_table(**base, absence=["", "", "absent but not testable: 12/20"]), FULL)
    assert tier == "B" and "absent but not testable in 1" in why


def absence(noise, at_spot=False, inc=50.0, seed=3):
    rng = np.random.default_rng(seed)
    crop = 100.0 * (1 + rng.normal(0, noise, (C.CROP_PX, C.CROP_PX)))
    c = C.CROP_PX // 2
    if at_spot:
        crop = C.plant(crop, c, c, 5.0, 0.3, 0.0, 80.0, 40.0, 35.0)
    return C.absence_test(crop, np.full(crop.shape, inc), 5.0, 0.3, 0.0, 80.0, 40.0, 35.0, rng)


def test_absence_test_on_synthetic_frames():
    quiet = absence(0.005)
    assert quiet["verdict"] == "evidence" and quiet["found"] == C.ABSENCE_SPOTS
    assert absence(0.60)["verdict"].startswith("absent but not testable")  # copies lost in the noise
    assert absence(0.005, at_spot=True)["verdict"] == "absent but not testable: the filter finds something at the spot"
    assert absence(0.005, inc=80.0)["verdict"] == "absent but not testable: spot incidence or valid pixels"


def test_glint_rule_order_and_bar():
    ok = {"pass_repeat": True, "background_testable": True, "pass_background": True, "pass_detector": True,
          "pass_all": True, "n_point_like": 3, "other_median_z": 0.5, "n_other": 6, "score": 12.0}
    assert C.stack_tier("glints", ok, bar=10.0)[0] == "A"
    assert C.stack_tier("glints", ok, bar=12.0)[0] == "B, as strong as the practice background"
    bright = ok | {"pass_background": False, "pass_all": False, "other_median_z": 5.0}
    assert C.stack_tier("glints", bright, bar=0.0)[0] == "C"
    lone = bright | {"background_testable": False, "n_other": 0}
    assert C.stack_tier("glints", lone, bar=0.0)[0] == "B, not testable"
    once = ok | {"pass_repeat": False, "n_point_like": 1, "pass_all": False}
    assert C.stack_tier("glints", once, bar=0.0)[0] == "B"


def test_scale_background_uses_larger_expectation():
    # 6 background items in 100 km2 / exposure 1000; target 50 km2 / exposure 2000: area gives 3,
    # exposure gives 12, and the Poisson probability must use 12.
    r = C.scale_background(6, 4, 100.0, 50.0, 1000.0, 2000.0)
    assert r["expected_by_area"] == 3.0 and r["expected_by_exposure"] == 12.0
    assert r["expected_background"] == 12.0 and r["poisson_p_at_least"] > 0.99
    r = C.scale_background(6, 4, 100.0, 50.0, None, None)
    assert r["expected_background"] == 3.0 and r["expected_by_exposure"] is None
    zero = C.scale_background(0, 4, 100.0, 50.0, 1000.0, 2000.0)
    assert zero["expected_background"] == 0.0 and zero["poisson_p_at_least"] is None
    assert zero["poisson_p_note"] == "not defined (no practice cases)"
    assert C.scale_background(0, 0, 100.0, 50.0, None, None)["poisson_p_at_least"] is None


def test_gamma_targeted_at_most_tier_b():
    assert C.tier_gamma_targeted({"name": "Ahuna", "ts": 8.9, "passes_ts_9": False}) is None
    tier, _ = C.tier_gamma_targeted({"name": "Ahuna", "ts": 50.0, "passes_ts_9": True})
    assert tier == "B"


def test_radio_vlass_can_reach_tier_a_racsmid_cannot():
    v = {"route": "vlass", "snr": 7.0, "reference_epochs": 2, "reference_max_snr": 1.5}
    assert C.tier_radio(v, {})[0] == "A"
    assert C.tier_radio(v | {"reference_max_snr": 4.0}, {})[0] == "B"
    assert C.tier_radio(v | {"reference_epochs": 0}, {})[0] == "B"
    tier, why = C.tier_radio({"route": "racsmid", "snr": 30.0}, {})
    assert tier == "B" and "limit-only" in why


def test_region_area_keeps_only_ahuna_region():
    df = pd.DataFrame({"lat": [-10.5, -10.5, 5.8], "lon": [316.2, 340.0, 10.8]})  # box, region, Haulani
    out = C.area_cuts(df, C.CutFlow("structures"), "region", open_main=True)
    assert list(out["zone"]) == ["ahuna region"]


WRITER = """
import sys, time
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import candidates as C
for k in range(20):
    for name in sys.argv[3:]:
        C.update_summary(Path(sys.argv[2]), name, {"round": k})
    time.sleep(0.001)
"""


def test_summary_entries_survive_overlapping_runs(tmp_path):
    import json
    import subprocess

    path = tmp_path / "summary.json"
    src = str(Path(C.__file__).parent)
    groups = [["stream0", "stream1", "stream2"], ["stream3", "stream4", "stream5"]]  # two writers at once
    procs = [subprocess.Popen([sys.executable, "-c", WRITER, src, str(path), *g]) for g in groups]
    assert all(p.wait(timeout=120) == 0 for p in procs)
    s = json.loads(path.read_text())
    assert sorted(s) == sum(groups, []) and all(v == {"round": 19} for v in s.values())


def _km_to_deg(km):
    return np.degrees(km / C.R_KM)


def test_place_merge_cluster_and_chain():
    d = _km_to_deg(0.3)
    lat = np.array([4.0, 4.0 + d, 4.0, 4.0])
    lon = np.array([11.0, 11.0, 11.0 + d, 11.0 + _km_to_deg(3.0)])  # 3-item cluster + one 3 km away
    assert len(np.unique(C.merge_places(lat, lon))) == 2
    step = _km_to_deg(0.9)  # chain: each link 0.9 km, ends 3.6 km apart
    assert len(np.unique(C.merge_places(np.zeros(5), 20.0 + step * np.arange(5)))) == 1


def test_independent_pairs_counts_disjoint_dates():
    same = "FC21B0062828_16112173245F1B;FC21B0065292_16132183219F1B"
    swapped = "FC21B0065293_16132183439F1B;FC21B0062828_16112173245F1B"
    other = "FC21B0057347_16049043527F1C;FC21B0053969_16029033309F1E"
    assert C.independent_pairs([same, swapped]) == 1
    assert C.independent_pairs([same, swapped, other]) == 2

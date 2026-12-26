"""Phase 6 (pre-registration section 9): the freeze guard, the frozen light rule, the main heat grouping
rule, the both-reviewer structure tables and the gamma fixed-point fakes."""
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import phase6  # noqa: E402
from phase6 import Refused, frozen, guard, heat_grouped, heat_spot  # noqa: E402


def test_main_is_refused_until_the_freeze_tag_exists(monkeypatch):
    monkeypatch.setattr(phase6, "frozen", lambda: False)
    for call in (phase6.lights, phase6.heat, phase6.structures, phase6.gamma):
        with pytest.raises(Refused):
            call(True)


def test_practice_is_not_refused():
    guard(False, "lights")  # must not raise


def test_refusal_happens_before_any_data_is_read(monkeypatch, capsys):
    monkeypatch.setattr(phase6, "frozen", lambda: False)
    for item in ("lights", "heat", "structures", "gamma"):
        assert phase6.main([item, "--open-main"]) == 2
    assert capsys.readouterr().err.count("refused") == 4


def test_frozen_needs_the_tag_in_that_repository(tmp_path):
    subprocess.run(["git", "-C", str(tmp_path), "init", "-q"], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "-c", "user.email=a@b.c", "-c", "user.name=a",
                    "commit", "-q", "--allow-empty", "-m", "x"], check=True)
    assert not frozen(tmp_path)
    subprocess.run(["git", "-C", str(tmp_path), "tag", phase6.FREEZE_TAG], check=True)
    assert frozen(tmp_path)


# ------------------------------------------------------------------ lights

def _det(point, frame, lat, lon, res, power=1000, line=100):
    return {"point": point, "power": power, "frame": frame, "line": line, "samp": 100, "res_m": res,
            "lat": lat, "lon": lon, "h_m": 0.0, "z": 9.0, "flux": 1.0, "camera": "FC2",
            "on_dtm": True, "emi": 0.0, "parallax_emi": 0.0}


def test_frozen_rule_needs_two_fine_or_three_mid_frames():
    from candidates import MATCH, light_repeat

    m = MATCH["lights"]
    fine = pd.DataFrame([_det(0, "a", 0.0, 0.0, 35.0), _det(0, "b", 0.0, 0.001, 35.0, line=200)])
    mid_two = pd.DataFrame([_det(0, "a", 0.0, 0.0, 120.0), _det(0, "b", 0.0, 0.001, 120.0, line=200)])
    mid_three = pd.concat([mid_two, pd.DataFrame([_det(0, "c", 0.0005, 0.0005, 120.0, line=300)])],
                          ignore_index=True)
    coarse = pd.DataFrame([_det(0, "a", 0.0, 0.0, 400.0), _det(0, "b", 0.0, 0.001, 400.0, line=200),
                           _det(0, "c", 0.0005, 0.0005, 400.0, line=300)])
    far = pd.DataFrame([_det(0, "a", 0.0, 0.0, 35.0), _det(0, "b", 1.0, 1.0, 35.0, line=200)])
    assert phase6.repeated(fine, m, True) and phase6.repeated(mid_three, m, True)
    assert not phase6.repeated(mid_two, m, True)       # two 120 m/px frames are not enough
    assert not phase6.repeated(coarse, m, True)        # frames coarser than 150 m/px never count
    assert not phase6.repeated(far, m, True)           # not the same ground point
    assert light_repeat(mid_two, m) is None           # the rule phase6 calls, not a copy of it
    assert phase6.repeated(mid_two, m, False)          # the relaxed practice reading does take that pair


def test_lamp_limits_counts_found_points_and_clusters():
    df = pd.DataFrame([_det(0, "a", 0.0, 0.0, 35.0), _det(0, "b", 0.0, 0.001, 35.0, line=200),
                       _det(1, "a", 5.0, 5.0, 35.0)])
    out = phase6.lamp_limits(df, [0, 1], {0: ("a", "b"), 1: ("a",)}, True)
    assert out["1000"]["found_points"] == 1 and out["1000"]["points"] == 2
    assert out["1000"]["trial_clusters"] == 2          # one trial per set of covering frames
    assert out["1"]["found_points"] == 0 and out["1"]["text"] == "not limited"
    empty = phase6.lamp_limits(df, [], {}, True)        # no covered point: not measured, not recall 0
    assert empty["1000"]["points"] == 0 and empty["1000"]["recall"] is None


# ------------------------------------------------------------------ heat

def _spot(product, time, lat, lon, res):
    return {"product": product, "frame": product, "time": time, "lat": lat, "lon": lon, "res_m": res,
            "line": 10, "samp": 10, "dT": 30.0, "T_b": 200.0, "phase": "LAMO"}


def test_main_heat_rule_groups_spots_within_two_vir_pixels():
    close = [_spot("c1", "2016-01-01", 0.0, 0.0, 370.0), _spot("c2", "2016-02-01", 0.004, 0.0, 370.0)]
    same_day = [_spot("c1", "2016-01-01", 0.0, 0.0, 370.0), _spot("c2", "2016-01-01", 0.004, 0.0, 370.0)]
    assert heat_grouped(close)        # 0.004 deg is 33 m on Ceres, well inside 2 VIR px of 370 m
    assert not heat_grouped(same_day)  # one date, so no Tier A repeat
    # 2 VIR px at 100 m/px is 200 m, 0.024 deg on Ceres; 0.03 deg (250 m) must not match
    inside = [_spot("c1", "2016-01-01", 0.0, 0.0, 100.0), _spot("c2", "2016-02-01", 0.02, 0.0, 100.0)]
    outside = [_spot("c1", "2016-01-01", 0.0, 0.0, 100.0), _spot("c2", "2016-02-01", 0.03, 0.0, 100.0)]
    assert heat_grouped(inside)
    assert not heat_grouped(outside)


def test_planted_heat_spot_reaches_the_flag_rule():
    pytest.importorskip("fcntl")
    from vir_heat import Band

    band = Band(np.linspace(4.905, 4.999, 11))
    rng = np.random.default_rng(1)
    shape = (41, 41)
    t = 200.0 + rng.normal(0, 0.2, shape)
    cube = {"dt": t - 200.0, "t": t, "rad": 0.9 * band.radiance(t), "lat": np.zeros(shape),
            "lon": np.zeros(shape), "res": np.full(shape, 370.0), "band": band,
            "product": "V", "phase": "LAMO", "time": "2016-01-01T00:00:00"}
    cube["lat"][20, 20], cube["lon"][20, 20] = 1.0, 2.0
    big = heat_spot(cube, 20, 20, 1000.0, 1e-1, 2.0, 2.5)   # a tenth of the pixel at 1000 K
    assert big is not None and (big["line"], big["samp"]) == (20, 20) and big["lat"] == 1.0
    assert heat_spot(cube, 20, 20, 300.0, 1e-6, 2.0, 2.5) is None  # far too little light to move dT


# ------------------------------------------------------------------ structures

def _merged():
    rows = []
    for bid, kind, t, size, a, b in (("F1", "fake", "block", 12.0, "artificial-looking", "artificial-looking"),
                                     ("F2", "fake", "block", 12.0, "artificial-looking", "boulder or block"),
                                     ("F3", "fake", "pad", 8.0, "dark deposit", "dark deposit"),
                                     ("R1", "real", np.nan, np.nan, "artificial-looking", "artificial-looking"),
                                     ("R2", "real", np.nan, np.nan, "crater", "artificial-looking")):
        for who, cls in (("A", a), ("B", b)):
            rows.append({"blind_id": bid, "kind": kind, "fake_type": t, "fake_long_side": size,
                         "class": cls, "reviewer": who})
    return pd.DataFrame(rows)


def test_structure_tables_use_both_reviewers():
    rec, pooled, counts = phase6.structure_tables("x", _merged())
    both = rec[(rec["reviewer"] == "both") & (rec["fake_type"] == "block")].iloc[0]
    assert (both["found"], both["planted"]) == (1, 2)   # one reviewer saying so is not a find
    assert set(pooled["fake_type"]) == {"block", "pad"}
    assert counts["candidates_both_reviewers"] == 1 and counts["one_reviewer_only"] == 1

def test_structure_tables_reject_an_unfinished_review():
    bad = _merged()
    bad.loc[0, "class"] = None
    with pytest.raises(ValueError, match="no class"):
        phase6.structure_tables("x", bad)
    one = _merged()
    one = one[one["reviewer"] == "A"]
    with pytest.raises(ValueError, match="one reviewer"):
        phase6.structure_tables("x", one)
    missing = _merged().iloc[:-1]
    with pytest.raises(ValueError, match="both reviewers"):
        phase6.structure_tables("x", missing)


# ------------------------------------------------------------------ gamma

def _orbit(n=4000, seed=1):
    import gamma as G

    rng = np.random.default_rng(seed)
    t = np.arange(n) * 180.0
    u = 2 * np.pi * t / 19600.0
    trip = 115.0 + rng.normal(0, 1, n)
    live = np.full(n, 180.0)
    df = pd.DataFrame({"ET_MID": t, "LIVE_TIME": live, "TRIPLES_RATE": trip,
                       "LAT": np.degrees(np.arcsin(np.sin(u))),
                       "LON": (np.degrees(np.arctan2(0 * u, np.cos(u))) - 360.0 * t / 32667.0 + 180) % 360 - 180,
                       "DIST": 855.0 + 10 * np.sin(2 * u), "counts": rng.poisson(live * 40.0 * trip / 115.0),
                       "INSTR_CONFIG": 4, "DIR_U": 0.0, "DIR_V": 0.0, "DIR_W": 1.0})
    return G.make_phase("T", df)


def test_fake_counts_are_fresh_realisations_with_the_measured_scatter():
    ph = _orbit()
    mu = np.full(len(ph.y), 7200.0)
    a = phase6.fake_counts(ph, mu, 1.5, 0.0, 0.0, 0.0, phase6.fake_rng(1, 0, 3, 0))
    b = phase6.fake_counts(ph, mu, 1.5, 0.0, 0.0, 0.0, phase6.fake_rng(1, 0, 3, 1))
    again = phase6.fake_counts(ph, mu, 1.5, 0.0, 0.0, 0.0, phase6.fake_rng(1, 0, 3, 0))
    assert (a == again).all() and (a != b).any()   # one seed per fake: reproducible, and fakes differ
    assert abs(np.var(a - mu) / mu.mean() - 1.5) < 0.1   # variance chi2/dof x mu, not the bare Poisson mu


def test_point_fakes_recall_rises_with_counting_noise():
    import gamma as G

    ph = _orbit()
    beta, mu = G.fit(ph.y, ph.live, ph.X)
    rows = phase6.point_fakes([ph], [beta], [mu], [1.0], (23.0, 141.0), 5, n=40, sigmas=(1, 3, 8))
    rec = [r["targeted"]["recall"] for r in rows]
    assert rec[0] < 0.2                  # 1 sigma rarely reaches TS 9
    assert 0.2 < rec[1] < 0.8            # 3 sigma: about half, set by the counting noise, not a 0/1 step
    assert rec[2] == 1.0
    assert rows[1]["targeted"]["planted"] == 40 and rows[1]["targeted"]["recall_low95"] < rec[1]


def test_scan_fakes_find_strong_sources_at_random_places():
    import gamma as G

    ph = _orbit()
    beta, mu = G.fit(ph.y, ph.live, ph.X)
    lat, lon = G.grid(4.0)
    _, info = G.score([ph], [mu], [(ph.live * (ph.y - mu) / mu)[:, None]], lat, lon)
    rows = phase6.scan_fakes([ph], [beta], [mu], [1.0], info, 9.0, 5, n=8, step=4.0, sigmas=(10,))
    assert rows[0]["recovered"]["recall"] == 1.0 and rows[0]["tier_a"]["planted"] == 8

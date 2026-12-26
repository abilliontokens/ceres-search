"""Synthetic-stack tests for src/stack.py: planted change and glint recovered, hot pixel rejected."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import stack  # noqa: E402


def stack_of(n=12, shape=(80, 80), seed=1):
    """n frames of the same terrain under slowly changing geometry, 1% noise."""
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:shape[0], 0:shape[1]]
    albedo = 100.0 + 20 * np.sin(xx / 9.0) + 15 * np.cos(yy / 11.0)
    out = []
    for i in range(n):
        inc, emi, pha = 40.0 + 0.5 * i, 10.0 + 0.3 * i, 35.0 + 0.6 * i
        mu0, mu = np.cos(np.radians(inc)), np.cos(np.radians(emi))
        dn = albedo * mu0 / (mu0 + mu) * np.exp(-0.01 * pha) * (1 + rng.normal(0, 0.01, shape))
        f = {"dn": dn, "incidence": inc, "emission": emi, "phase": pha, "local_incidence": inc, "local_emission": emi}
        out.append({k: np.broadcast_to(v, shape).astype(np.float32).copy() for k, v in f.items()})
    return out


def near(hits, line, samp, tol=2):
    return any(abs(c["line"] - line) <= tol and abs(c["samp"] - samp) <= tol for c in hits)


def test_planted_change_recovered_and_unchanged_pair_is_quiet():
    frames = stack_of()
    quiet = stack.change_map(frames[0], frames[6])
    assert not stack.blobs(np.abs(quiet) >= stack.CHANGE_Z, quiet)
    late = frames[6] | {"dn": stack.inject_blob(frames[6]["dn"], (40, 40), 6, 0.30)}
    z = stack.change_map(frames[0], late)
    assert near(stack.blobs(np.abs(z) >= stack.CHANGE_Z, z), 40, 40)


def test_planted_glint_recovered_in_stack_and_passes_raw_rule():
    frames = stack_of()
    frames[5] = frames[5] | {"dn": stack.inject_glint(frames[5]["dn"], (30, 50), 3.0)}
    found = stack.glint_stack(frames)
    assert near(found[5], 30, 50)
    assert sum(len(f) for i, f in enumerate(found) if i != 5) == 0
    assert stack.raw_check(frames[5]["dn"], 30, 50) is not None


def test_single_hot_pixel_rejected_by_raw_rule():
    img = stack_of(1)[0]["dn"]
    img[30, 50] *= 10
    assert stack.raw_check(img, 30, 50) is None


def test_dark_or_flat_spot_is_no_raw_source_and_does_not_crash():
    img = stack_of(1)[0]["dn"]
    img[25:36, 45:56] = 0.0
    assert stack.raw_check(img, 30, 50) is None


def test_step_verdict_needs_one_step_in_time():
    # early frame at t=10, late frame at t=20
    assert stack.step_verdict([5, 12], [18, 25], 10, 20) == "confirmed"
    assert stack.step_verdict([], [18, 25], 10, 20) == "one side only"
    assert stack.step_verdict([], [5, 25], 10, 20) == "refuted"      # the early frame is the odd one
    assert stack.step_verdict([5, 25], [], 10, 20) == "refuted"      # the late frame is the odd one
    assert stack.step_verdict([5, 18], [12, 25], 10, 20) == "refuted"  # back and forth


def series(values, days, incidence):
    return pd.DataFrame({"time": pd.Timestamp("2016-01-01") + pd.to_timedelta(days, unit="D"), "value": values, "sigma": 0.05,
                         "local_incidence": incidence, "local_emission": 10.0, "sun_azimuth": 90.0})


def test_step_test_accepts_a_step_and_rejects_drift_overlap_and_thin_cover():
    early, late = pd.Timestamp("2016-01-11"), pd.Timestamp("2016-02-20")
    days = [0, 10, 50, 60]
    ok = stack.step_test(series([0.0, 0.01, 0.31, 0.29], days, 45.0), early, late, 1.0)
    assert ok[:2] == (True, True) and abs(ok[2] - 5.9) < 0.01
    assert stack.step_test(series([0.0, 0.3, 0.31, 0.1], days, 45.0), early, late, 1.0)[:2] == (True, False)
    assert stack.step_test(series([0.0, 0.01, -0.31, -0.29], days, 45.0), early, late, 1.0)[:2] == (True, False)  # wrong sign
    assert stack.step_test(series([0.0, 0.31, 0.29], days[1:], 45.0), early, late, 1.0)[:2] == (False, False)  # one date before


def test_relief_rho_flags_a_series_that_follows_the_sun():
    days, inc = list(range(8)), [40, 47, 41, 46, 42, 45, 43, 44]
    assert stack.relief_rho(series([-0.01 * i for i in inc], days, inc)) > 0.99
    assert stack.relief_rho(series([0, 0.01, 0.02, 0.01, 0.3, 0.31, 0.3, 0.32], days, inc)) < 0.6


def test_other_excess_tells_a_bright_spot_from_plain_ground():
    dn = stack_of(1, (32, 32))[0]["dn"]
    assert abs(stack.other_excess({"dn": dn}, 4)) < 2.0
    dn[15:18, 15:18] *= 1.5
    assert stack.other_excess({"dn": dn}, 4) > 5.0


def test_blobs_of_one_place_are_merged():
    row = {"npix": 5, "factor": 1, "early": "a", "late": "b"}
    hits = pd.DataFrame([row | {"line": 10.0, "samp": 10.0, "peak_z": 7.0}, row | {"line": 11.0, "samp": 11.0, "peak_z": 9.0},
                         row | {"line": 10.0, "samp": 10.0, "peak_z": -7.0}, row | {"line": 50.0, "samp": 10.0, "peak_z": 7.0}])
    got = stack.merge_places(hits)
    assert sorted(zip(got["peak_z"], got["n_pairs"])) == [(-7.0, 1), (7.0, 1), (9.0, 2)]


def test_shadow_height_and_consistency():
    # A 202 m block at 35 m/px under a 30 degree Sun casts a 10 px shadow (plan verification).
    assert abs(stack.shadow_height(10, 35.0, 30.0) - 202.07) < 1.0
    assert stack.heights_consistent([200.0, 230.0, 190.0])
    assert not stack.heights_consistent([200.0, 400.0])


def test_sun_azimuth_cardinals():
    assert abs(stack.sun_azimuth_elev(0, 0, 0, 90)[0] - 90) < 1e-6    # Sun to the east
    assert abs(stack.sun_azimuth_elev(0, 0, 0, -90)[0] - 270) < 1e-6  # Sun to the west
    assert abs(stack.sun_azimuth_elev(0, 0, 0, 0)[1] - 90) < 1e-6     # overhead


def test_pair_selection_rules():
    t0 = pd.Timestamp("2016-01-01")
    rows = [{"product": f"P{i}", "filter": 1, "time": t0 + pd.Timedelta(days=days), "inc": inc, "emi": 10, "pha": 35,
             "m_px": m, "residual_px": 0.2, "sun_lat": 0.0, "sun_lon": sun_lon}
            for i, (days, inc, m, sun_lon) in enumerate([(0, 40, 35, 359), (10, 40, 35, 359), (40, 45, 35, 1),
                                                         (50, 70, 35, 359), (60, 40, 150, 359), (70, 40, 35, 4)])]
    got = {(a["product"], b["product"]) for a, b in stack.eligible_pairs(pd.DataFrame(rows), lambda a, b: True)}
    assert ("P0", "P2") in got
    assert ("P0", "P1") not in got   # too soon
    assert ("P0", "P3") not in got   # incidence differs by more than 10 degrees
    assert ("P0", "P4") not in got   # resolution ratio over 1.3
    assert ("P0", "P5") not in got   # Sun direction differs by 5 degrees


def test_colour_distance_flags_odd_spectrum():
    rng = np.random.default_rng(3)
    meds = {f: 100.0 * (1 + rng.normal(0, 0.01, (60, 60))) for f in (2, 3, 4, 5, 6, 7, 8)}
    meds[6][30:33, 30:33] *= 1.3
    d = stack.colour_distances(meds)
    assert d[30:33, 30:33].min() > np.percentile(d, 99.5)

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
             "m_px": m, "residual_px": 0.2}
            for i, (days, inc, m) in enumerate([(0, 40, 35), (10, 40, 35), (40, 45, 35), (50, 70, 35), (60, 40, 150)])]
    got = {(a["product"], b["product"]) for a, b in stack.eligible_pairs(pd.DataFrame(rows))}
    assert ("P0", "P2") in got
    assert ("P0", "P1") not in got   # too soon
    assert ("P0", "P3") not in got   # incidence differs by more than 10 degrees
    assert ("P0", "P4") not in got   # resolution ratio over 1.3


def test_colour_distance_flags_odd_spectrum():
    rng = np.random.default_rng(3)
    meds = {f: 100.0 * (1 + rng.normal(0, 0.01, (60, 60))) for f in (2, 3, 4, 5, 6, 7, 8)}
    meds[6][30:33, 30:33] *= 1.3
    d = stack.colour_distances(meds)
    assert d[30:33, 30:33].min() > np.percentile(d, 99.5)

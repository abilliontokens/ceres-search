"""Synthetic-stack tests for src/stack.py: planted change and glint recovered, hot pixel rejected."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import stack  # noqa: E402


def frame(dn, inc=40.0, emi=10.0, pha=35.0):
    shape = dn.shape
    return {"dn": dn.astype(np.float32),
            "incidence": np.full(shape, inc, np.float32),
            "emission": np.full(shape, emi, np.float32),
            "phase": np.full(shape, pha, np.float32),
            "local_incidence": np.full(shape, 45.0, np.float32),
            "local_emission": np.full(shape, 12.0, np.float32)}


def base_stack(n=12, shape=(80, 80), seed=1):
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:shape[0], 0:shape[1]]
    terrain = 100.0 + 20 * np.sin(xx / 9.0) + 15 * np.cos(yy / 11.0)
    frames = []
    for i in range(n):
        scale = 1.0 + 0.02 * i                     # slow photometric drift
        dn = terrain * scale * (1 + rng.normal(0, 0.01, shape))
        frames.append(frame(dn, inc=40 + i, emi=10 + 0.5 * i, pha=35 + 0.7 * i))
    return frames


def test_planted_change_recovered():
    frames = base_stack()
    late = dict(frames[-1])
    late["dn"] = stack.inject_blob(frames[-1]["dn"], (40, 40), 6, 0.30)
    z, _ = stack.change_map(frames[0], late)
    hits = stack.blobs(np.abs(z) >= stack.CHANGE_Z, z, 0, 0)
    assert any(abs(c["line"] - 40) <= 2 and abs(c["samp"] - 40) <= 2 for c in hits), hits


def test_no_change_on_identical_pair_after_normalisation():
    frames = base_stack()
    z, _ = stack.change_map(frames[0], frames[6])
    assert len(stack.blobs(np.abs(z) >= stack.CHANGE_Z, z, 0, 0)) == 0


def test_planted_glint_recovered():
    frames = base_stack()
    frames[5] = dict(frames[5])
    frames[5]["dn"] = stack.inject_glint(frames[5]["dn"], (30, 50), 10.0)
    hits = stack.glint_stack(frames)[5]
    assert any(abs(c["line"] - 30) <= 3 and abs(c["samp"] - 50) <= 3 for c in hits), hits


def test_single_hot_pixel_rejected():
    frames = base_stack()
    hot = frames[5]["dn"].copy()
    hot[30, 50] = np.nanmedian(hot) * 50
    frames[5] = dict(frames[5]); frames[5]["dn"] = hot
    assert not stack.cosmic_ray_ok(hot[28:33, 48:53])
    hits = stack.glint_stack(frames)[5]
    assert not any(abs(c["line"] - 30) <= 3 and abs(c["samp"] - 50) <= 3 for c in hits), hits


def test_cosmic_ray_rule_accepts_gaussian_sigma_0p6():
    yy, xx = np.mgrid[0:5, 0:5]
    patch = 100 + 500 * np.exp(-((yy - 2) ** 2 + (xx - 2) ** 2) / (2 * 0.6 ** 2))
    assert stack.cosmic_ray_ok(patch)


def test_shadow_height_and_consistency():
    # 202 m block at 35 m/px under a 30 deg sun casts a 10 px shadow (plan verification)
    assert abs(stack.shadow_height(10, 35.0, 30.0) - 202.07) < 1.0
    assert stack.heights_consistent([200.0, 230.0, 190.0])
    assert not stack.heights_consistent([200.0, 400.0])


def test_sun_azimuth_cardinals():
    assert abs(stack.sun_azimuth_elev(0, 0, 0, 90)[0] - 90) < 1e-6    # sun to the east
    assert abs(stack.sun_azimuth_elev(0, 0, 0, -90)[0] - 270) < 1e-6   # sun to the west
    assert abs(stack.sun_azimuth_elev(0, 0, 0, 0)[1] - 90) < 1e-6      # overhead at noon


def test_pair_selection_rules():
    t0 = pd.Timestamp("2016-01-01")
    rows = []
    for i, (days, inc, m) in enumerate([(0, 40, 35), (10, 40, 35), (40, 45, 35),
                                        (50, 70, 35), (60, 40, 150)]):
        rows.append({"product": f"P{i}", "filter": "F1", "time": t0 + pd.Timedelta(days=days),
                     "inc": inc, "emi": 10, "pha": 35, "m_px": m, "residual_px": 0.2})
    pairs = stack.eligible_pairs(pd.DataFrame(rows))
    got = {(a["product"], b["product"]) for a, b in pairs}
    assert ("P0", "P2") in got          # 40 days, geometry fine
    assert ("P0", "P1") not in got      # too soon
    assert ("P0", "P3") not in got      # incidence differs by more than 10 deg
    assert ("P0", "P4") not in got      # resolution ratio over 1.3


def test_colour_distance_flags_odd_spectrum():
    rng = np.random.default_rng(3)
    n = 60
    meds = {f: 100.0 * (1 + rng.normal(0, 0.01, (n, n))) for f in ["F2", "F3", "F4", "F5", "F6", "F7", "F8"]}
    meds["F3"] = 100.0 * (1 + rng.normal(0, 0.01, (n, n)))
    meds["F6"][30:33, 30:33] *= 2.0
    d = stack.colour_distances(meds)
    assert np.nanmedian(d[30:33, 30:33]) > 10 * np.nanmedian(d)

"""Plan 3.10: a planted gamma-ray point source is recovered at its place and strength."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import gamma


def _orbit(n=4000, seed=1):
    """A polar orbit at 855 km from the centre over a turning body, Poisson background."""
    rng = np.random.default_rng(seed)
    t = np.arange(n) * 180.0
    u = 2 * np.pi * t / 19600.0
    lat = np.degrees(np.arcsin(np.sin(u)))
    lon = np.degrees(np.arctan2(np.sin(u) * 0.0, np.cos(u))) - 360.0 * t / 32667.0
    trip = 115.0 + rng.normal(0, 1, n)
    live = np.full(n, 180.0)
    df = pd.DataFrame({"ET_MID": t, "LIVE_TIME": live, "TRIPLES_RATE": trip, "LAT": lat,
                       "LON": (lon + 180) % 360 - 180, "DIST": 855.0 + 10 * np.sin(2 * u),
                       "counts": rng.poisson(live * 40.0 * trip / 115.0), "INSTR_CONFIG": 4, "DIR_U": 0.0, "DIR_V": 0.0, "DIR_W": 1.0})
    return gamma.make_phase("T", df)


def test_planted_source_is_recovered_at_its_place():
    ph = _orbit()
    rng = np.random.default_rng(2)
    place, amp = (23.0, 141.0), 4.0
    ph.y = gamma.add_fake(ph, amp, *place, rng).astype(float)
    beta, mu = gamma.fit(ph.y, ph.live, ph.X)
    lat, lon = gamma.grid(4.0)
    U, info = gamma.score([ph], [mu], [(ph.live * (ph.y - mu) / mu)[:, None]], lat, lon)
    ts, a = gamma.to_ts(U, info.sum(axis=0))
    i = int(ts[:, 0].argmax())
    off = np.degrees(np.arccos(np.clip(gamma.unit(lat[i], lon[i]) @ gamma.unit(*place), -1, 1)))
    assert off < 6.0
    assert ts[i, 0] > 100
    t, a_exact, sigma = gamma.exact_ts([ph], *place)
    assert abs(a_exact - amp) < 4 * sigma and sigma < 0.3 * amp
    assert t > 100

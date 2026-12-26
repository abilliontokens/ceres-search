import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
pytest.importorskip("fcntl")
from vir_heat import Band, fit_residual, flag  # noqa: E402

BAND = Band(np.linspace(4.905, 4.999, 11))


def test_planck_inversion_round_trip():
    t = np.array([150.0, 200.0, 235.3, 300.0, 600.0])
    assert np.allclose(BAND.temperature(0.9 * BAND.radiance(t)), t, atol=0.02)


def test_known_fake_hot_spot_is_recovered():
    rng = np.random.default_rng(1)
    inc = rng.uniform(0, 70, (53, 256))
    truth = 150 + 90 * np.cos(np.radians(inc)) ** 0.25 + rng.normal(0, 0.5, inc.shape)
    rad = 0.9 * BAND.radiance(truth)
    # 0.1% of one pixel at 600 K
    rad[20, 100] = BAND.with_hot_spot(rad[20, 100], truth[20, 100], 600.0, 1e-3)
    t = BAND.temperature(rad)
    dt = fit_residual(t.ravel(), np.cos(np.radians(inc)).ravel())[0].reshape(inc.shape)
    found = np.argwhere(flag(dt, 2.0, 2.5))
    assert found.tolist() == [[20, 100]]

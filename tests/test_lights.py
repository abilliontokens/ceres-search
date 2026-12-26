import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from lights import detect, lamp_radiance, psf  # noqa: E402


def frame(seed=0):
    img = np.random.default_rng(seed).normal(0.0, 1.0, (64, 64)).astype(np.float32)
    return img, np.ones(img.shape, bool)


def test_cosmic_ray_rejected_and_gaussian_accepted():
    img, mask = frame()
    img[20, 20] += 100.0  # single hot pixel
    img += 100.0 * psf(img.shape, 44.0, 40.0)  # PSF-shaped source, sigma 0.6 px
    found = [(s["line"], s["samp"]) for s in detect(img, mask, 1.0)]
    assert found == [(44, 40)]


def test_lamp_radiance_matches_the_hand_value():
    # 10 kW into 2 pi sr seen with a 35 m pixel: 1e4 / (2 pi) / 35**2 W m-2 sr-1 (clear filter).
    assert np.isclose(lamp_radiance(1e4, 35.0, 1), 1.2992, rtol=1e-3)
    assert np.isclose(lamp_radiance(1e4, 35.0, 3), 1.2992 / 44.0, rtol=1e-3)

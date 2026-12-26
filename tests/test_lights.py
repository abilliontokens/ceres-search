import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from lights import detect, lamp_radiance, psf, track_kernel  # noqa: E402


def frame(seed=0):
    img = np.random.default_rng(seed).normal(0.0, 1.0, (64, 64)).astype(np.float32)
    return img, np.ones(img.shape, bool)


def test_cosmic_ray_rejected_and_gaussian_accepted():
    img, mask = frame()
    img[20, 20] += 100.0  # single hot pixel
    img += 100.0 * psf(img.shape, 44.0, 40.0)  # PSF-shaped source, sigma 0.6 px
    found = [(s["line"], s["samp"]) for s in detect(img, mask, 1.0)]
    assert found == [(44, 40)]


def test_smeared_frame_keeps_the_streak_and_drops_compact_hits():
    img, mask = frame()
    img[20, 20] += 200.0  # single hot pixel
    img += 200.0 * psf(img.shape, 44.0, 20.0)  # compact spot: cannot be a lamp on moving ground
    smear = (6.0, 10.0)
    k = track_kernel(smear)
    h = len(k) // 2
    img[30 - h : 30 + h + 1, 44 - h : 44 + h + 1] += 200.0 * k
    found = detect(img, mask, 1.0, smear=smear)
    assert [(s["line"], s["samp"]) for s in found] == [(30, 44)]
    assert np.isclose(found[0]["flux"], 200.0, rtol=0.2)


def test_lamp_radiance_matches_the_hand_value():
    # 10 kW into 2 pi sr seen with a 35 m pixel: 1e4 / (2 pi) / 35**2 W m-2 sr-1, spread over the filter's nm.
    assert np.isclose(lamp_radiance(1e4, 35.0, 1), 1.2992 / 371.0, rtol=1e-3)
    assert np.isclose(lamp_radiance(1e4, 35.0, 3), 1.2992 / 44.0, rtol=1e-3)

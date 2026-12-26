import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from lights import (BAND_NM, DTM, PSF_SIGMA, clustered_limit, detect, lamp_radiance, on_dtm, psf, sunlit,  # noqa: E402
                    track_kernel, unit)

needs_dtm = pytest.mark.skipif(not DTM.exists(), reason="HAMO DTM not downloaded")


def test_fakes_of_one_frame_count_as_one_cluster():
    frames = np.repeat(np.arange(10), 10)
    # whole frames found or missed: ten fakes per frame carry the information of about one
    together = clustered_limit(frames < 5, frames)
    assert together["planted"] <= 12 and together["found"] == together["planted"] // 2
    # half of every frame found: frames agree, so all 100 fakes count
    spread = clustered_limit(np.tile(np.arange(10) % 2 == 0, 10), frames)
    assert spread["planted"] == 100 and spread["found"] == 50


@needs_dtm
def test_ground_point_on_the_dtm_moves_along_the_line_of_sight():
    radii = np.array([482.0, 482.0, 446.0])
    lat, lon = 10.0, 30.0
    # straight overhead: the terrain point keeps its latitude and longitude
    la, lo, h = on_dtm(unit(lat, lon) * 900.0, radii, lat, lon)
    assert abs(la - lat) < 0.01 and abs(lo - lon) < 0.01 and np.isfinite(h)
    # seen obliquely from the east: terrain below the ellipsoid lies further from the spacecraft (west)
    sc = unit(lat, lon + 60.0) * 900.0
    la2, lo2, h2 = on_dtm(sc, radii, lat, lon)
    r_ell = 1 / np.sqrt(((unit(lat, lon) / radii) ** 2).sum())
    assert (lo2 - lon) * np.sign(470.0 + h2 / 1000 - r_ell) > 0


@needs_dtm
def test_sunlit_follows_the_sun():
    la, lo, h = on_dtm(unit(0.0, 100.0) * 900.0, np.array([482.0, 482.0, 446.0]), 0.0, 100.0)
    assert sunlit(la, lo, h, 0.0, 100.0)  # Sun overhead
    assert not sunlit(la, lo, h, 0.0, 280.0)  # Sun on the far side


def frame(seed=0):
    img = np.random.default_rng(seed).normal(0.0, 1.0, (64, 64)).astype(np.float32)
    return img, np.ones(img.shape, bool)


def test_cosmic_ray_rejected_and_gaussian_accepted():
    img, mask = frame()
    img[20, 20] += 100.0  # single hot pixel
    img += 100.0 * psf(img.shape, 44.0, 40.0, 0.6)  # PSF-shaped source, sigma 0.6 px (plan verification)
    found = [(s["line"], s["samp"]) for s in detect(img, mask, 1.0)]
    assert found == [(44, 40)]


def test_clear_filter_lamp_centred_on_a_pixel_is_a_source():
    # The camera's own F1 PSF is sharper than the plan's 0.6 px; a lamp centred on a pixel must still pass the
    # 70%-of-3x3 rule, or every centred real lamp would be thrown away as a cosmic ray.
    img, mask = frame(1)
    img += 200.0 * psf(img.shape, 30.0, 30.0, PSF_SIGMA[1])
    assert [(s["line"], s["samp"]) for s in detect(img, mask, 1.0, psf_sigma=PSF_SIGMA[1])] == [(30, 30)]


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


def test_lamp_radiance_is_the_power_one_pixel_collects():
    # A lamp of intensity P/(2 pi) at slant distance d puts irradiance P/(2 pi)/d^2 on the camera. A pixel of
    # solid angle IFOV^2 holding the whole lamp must report a radiance that, times its solid angle and the
    # filter width, gives that irradiance back. The pixel size is slant distance x IFOV (no cos(emission)).
    p, d_m, ifov = 1e4, 540.116e3, 93.3e-6
    for filt in (1, 3):
        rad = lamp_radiance(p, d_m * ifov, filt)
        assert np.isclose(rad * BAND_NM[filt] * ifov**2, p / (2 * np.pi) / d_m**2, rtol=1e-9)
    # the hand value: 10 kW, 35 m pixel, clear filter
    assert np.isclose(lamp_radiance(1e4, 35.0, 1), 1.2992 / 371.0, rtol=1e-3)

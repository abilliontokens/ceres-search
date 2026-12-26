"""Plan 3.11: thermal model, transmitter limit, and a planted source measured in a synthetic image."""
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
from astropy.io import fits
from astropy.wcs import WCS

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import radio


def test_thermal_model():
    assert abs(radio.thermal_mjy(1.96, 1655.5) - 0.122) < 0.001


def test_eirp():
    assert abs(radio.eirp_w(3.55, 1.25, 288e6) / 1.28e4 - 1) < 0.01


def test_planted_source_is_measured_at_the_predicted_place():
    header = fits.Header({"CTYPE1": "RA---SIN", "CTYPE2": "DEC--SIN", "CRVAL1": 10.0, "CRVAL2": -20.0,
                          "CRPIX1": 301.0, "CRPIX2": 301.0, "CDELT1": -2.5 / 3600, "CDELT2": 2.5 / 3600,
                          "BMAJ": 15 / 3600, "BMIN": 15 / 3600})
    rng = np.random.default_rng(3)
    image = rng.normal(0, 0.2e-3, (600, 600))
    ra, dec = 10.02, -19.99
    x, y = WCS(header).world_to_pixel_values(ra, dec)
    yy, xx = np.mgrid[:600, :600]
    sigma = 15 / 2.5 / 2.355
    image += 3e-3 * np.exp(-((xx - x) ** 2 + (yy - y) ** 2) / (2 * sigma ** 2))
    row = SimpleNamespace(ra=ra, dec=dec, ra_start=ra - 0.001, dec_start=dec, ra_end=ra + 0.001, dec_end=dec,
                          motion_arcsec=7.0)
    out = radio.measure_image(header, image, row)
    assert out["status"] == "used"
    assert abs(out["peak_mjy"] - 3.0) < 0.6 and out["offset_arcsec"] < 8
    assert out["snr"] > 10

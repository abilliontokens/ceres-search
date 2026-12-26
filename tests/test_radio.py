"""Plan 3.11: thermal model, transmitter limit, and a planted source measured in a synthetic image."""
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
from astropy.io import fits
from astropy.wcs import WCS

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import diskguard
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


class FakeCasda:
    """Serves 0.25 deg images centred on the place named in access_url ("ra dec flux_jy")."""

    def stage_data(self, table):
        return [table["access_url"][0]]

    def cutout(self, table, coordinates, radius):
        return self.stage_data(table)

    def download_files(self, urls, savedir):
        ra, dec, flux = map(float, urls[0].split())
        header = fits.Header({"CTYPE1": "RA---SIN", "CTYPE2": "DEC--SIN", "CRVAL1": ra, "CRVAL2": dec,
                              "CRPIX1": 181.0, "CRPIX2": 181.0, "CDELT1": -5 / 3600, "CDELT2": 5 / 3600,
                              "BMAJ": 15 / 3600, "BMIN": 15 / 3600})
        image = np.random.default_rng(1).normal(0, 0.2e-3, (361, 361))
        image[180, 180] += flux
        path = Path(savedir) / "image.fits"
        fits.writeto(path, image, header, overwrite=True)
        return [str(path)]


@pytest.mark.parametrize("planet_flux_jy, limit_written", [(0.02, True), (0.0, False)])
def test_ceres_image_limit_needs_the_planet_gate(tmp_path, monkeypatch, planet_flux_jy, limit_written):
    rows = []
    for i, (target, flux) in enumerate([("Saturn", planet_flux_jy)] * 2 + [("Mars", planet_flux_jy)] * 2
                                       + [("Ceres", 0.0)]):
        ra = 10.0 + i
        rows.append({"target": target, "sbid": i + 1, "field": "VAST_0000+00", "freq_mhz": 887.5,
                     "bandwidth_mhz": 288.0, "mid_utc": "2024-01-01", "ra": ra, "dec": 0.0, "ra_start": ra,
                     "dec_start": 0.0, "ra_end": ra, "dec_end": 0.0, "delta_au": 2.0, "motion_arcsec": 0.0,
                     "s_ra": ra, "s_dec": 0.0, "sep_deg": 0.05,
                     "access_url": f"{ra} 0.0 {flux}", "obs_publisher_did": "x"})
    pd.DataFrame(rows).to_csv(tmp_path / "snaps.csv", index=False)
    pd.DataFrame(columns=["target", "sbid", "field"]).to_csv(tmp_path / "placebos.csv", index=False)
    for name, value in [("RESULTS", tmp_path), ("DATA", tmp_path), ("SNAPSHOTS", tmp_path / "snaps.csv"),
                        ("PLACEBOS", tmp_path / "placebos.csv"), ("casda_session", FakeCasda),
                        ("observations", lambda: pd.DataFrame(columns=["s_ra", "s_dec", "sbid"], dtype=float)),
                        ("sensitivity", lambda *a: 1.0)]:
        monkeypatch.setattr(radio, name, value)
    monkeypatch.setattr(diskguard, "ensure_room", lambda n: None)
    radio.measure(open_main=True)
    out = pd.read_csv(tmp_path / "radio_images.csv")
    assert ("Ceres" in set(out.target)) == limit_written
    if limit_written:
        assert out[out.target == "Ceres"].image_eirp_lim_w.iloc[0] > 0

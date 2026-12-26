"""Synthetic tests for src/spectra.py: thermal removal, band depths, spike masking, spot against ring, flags."""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
pytest.importorskip("fcntl")
import spectra as sp  # noqa: E402
from vir_heat import planck  # noqa: E402

WL = np.linspace(1.021, 5.097, 432)
SUN = np.pi * planck(WL, 5772.0) * (6.957e8 / 1.495978707e11) ** 2  # W m-2 um-1 at 1 AU
DEG_KM = sp.R_KM * np.pi / 180


def reflectance(depth31=0.0):
    """Flat 0.04 with a box absorption of the given depth from 3.00 to 3.13 um."""
    r = np.full(WL.shape, 0.04)
    r[(WL >= 3.00) & (WL <= 3.13)] *= 1 - depth31
    return r


def test_thermal_removal_recovers_reflectance_and_temperature():
    sun_au, t = 2.9, 221.3
    m = sp.Model(WL, sun_au, SUN)
    rad = reflectance(0.1) * m.e + 0.9 * planck(WL, t)
    iof, temp, share = m.iof(rad[None], np.ones(1))
    assert abs(temp[0] - t) <= 0.25
    sel = WL <= 4.25
    assert np.allclose(iof[0, sel], reflectance(0.1)[sel], rtol=0.01)
    # Thermal share is small below 3.2 um and large at 3.95 um at this temperature.
    assert share[0, sp.SHARE_UM.index(3.06)] < 0.02 < 0.1 < share[0, sp.SHARE_UM.index(3.95)]


def test_band_depth_reads_only_the_planted_band():
    bd = sp.band_depths(WL, reflectance(0.1))
    assert abs(bd["3.1"] - 0.1) < 0.005
    assert all(abs(bd[k]) < 0.005 for k in ("2.7", "3.4", "3.95"))


def test_single_element_spike_is_masked_but_a_scene_edge_is_not():
    rng = np.random.default_rng(3)
    albedo = np.where(np.arange(40) < 20, 1.0, 2.0)[None, :, None]
    rad = (reflectance() * 10)[None, None, :] * albedo * (1 + 0.005 * rng.standard_normal((20, 40, 432)))
    rad[5, 10, 417] *= 20  # sample 108 at 4.965 um reads like this in about half the cubes
    found = np.argwhere(sp.spikes(rad.astype(np.float32)))
    assert found.tolist() == [[5, 10, 417]]


def test_glitch_block_is_masked_but_albedo_and_band_changes_are_not():
    rng = np.random.default_rng(4)
    iof = np.tile(reflectance(0.08), (500, 1)) * (1 + 0.01 * rng.standard_normal((500, WL.size)))
    iof[:50] *= 1.3  # brighter terrain
    iof[50:100, (WL >= 3.00) & (WL <= 3.13)] *= 0.95  # 5% deeper 3.1 um band
    glitch = (WL >= 3.39) & (WL <= 3.56)
    iof[200, glitch] = -0.7  # readout glitch seen in LAMO cubes
    out = sp.outliers(WL, iof)
    assert out[200, glitch].all()
    assert out.sum() == glitch.sum()


def synthetic_cube(plant_xy=None, plant_radius=0.0, depth31=0.0, seed=1):
    """60 x 60 pixels 100 m apart around (10 N, 20 E) with 1% noise per pixel; optionally a spot with a weaker
    3.1 um band (depth31 is the extra depth subtracted inside the spot)."""
    rng = np.random.default_rng(seed)
    x, y = np.meshgrid(np.arange(60) * 0.1 - 3, np.arange(60) * 0.1 - 3)
    x, y = x.ravel(), y.ravel()
    lat = 10 + y / DEG_KM
    lon = 20 + x / (DEG_KM * np.cos(np.radians(10)))
    iof = np.tile(reflectance(0.08), (x.size, 1)) * (1 + 0.01 * rng.standard_normal((x.size, WL.size)))
    if plant_xy is not None:
        inside = np.hypot(x - plant_xy[0], y - plant_xy[1]) <= plant_radius
        band = (WL >= 3.00) & (WL <= 3.13)
        iof[np.ix_(inside, band)] *= (1 - 0.08 + depth31) / (1 - 0.08)
    n = x.size
    return {"product": "synthetic", "phase": "LAMO", "wl": WL, "iof": iof.astype(np.float32),
            "t": np.full(n, 220.0), "masked": np.zeros((n, WL.size), bool), "lat": lat, "lon": lon,
            "inc": np.full(n, 30.0), "size": {"ifov_m": 100.0, "sample_step_m": 100.0, "line_step_m": 100.0}}


def test_planted_weaker_band_is_measured_against_the_ring():
    c = synthetic_cube(plant_xy=(0.0, 0.0), plant_radius=0.35, depth31=0.04)
    rec = sp.compare(c, 10.0, 20.0, 0.35, (1.0, 2.5), np.random.default_rng(0))
    assert rec["status"] == "ok" and 30 <= rec["spot_px"] <= 45
    assert abs(rec["band_depth"]["3.1"]["diff"] + 0.04) < 0.01
    assert rec["band_depth"]["3.1"]["z"] < -8
    assert abs(rec["band_depth"]["2.7"]["z"]) < 4


def test_plain_spot_is_not_unusual():
    c = synthetic_cube()
    rec = sp.compare(c, 10.0, 20.0, 0.35, (1.0, 2.5), np.random.default_rng(0))
    assert rec["status"] == "ok"
    assert all(abs(rec["band_depth"][k]["z"]) < 4 for k in sp.BANDS)
    assert rec["shape_rms_z"] < 1.5 and abs(rec["z_level"]) < 4


def test_flags_use_the_matching_phase_and_size_class():
    ref = {"thresholds": {"LAMO": {"bd_diff_per_K": {"3.95": 0.002}, "by_size_class": {"4-7": {
        "spots": 2000, "few_spots": False, "abs_z_level": {"99.9": 4.0}, "shape_rms_z": {"99.9": 2.0},
        "masked_fraction_spot": {"99.9": 0.05}}}}}}
    rec = {"phase": "LAMO", "size_class": "4-7", "z_level": -5.0, "shape_rms_z": 1.0, "dT_K": -10.0,
           "masked_fraction_spot": 0.01, "flag_calibrated": True, "band_depth": {"3.95": {"diff": 0.01}}}
    out = sp.flags(rec, ref)
    assert out["flag"] and out["flag_level"] and not out["flag_shape"] and not out["flag_masked"]
    assert out["band_depth"]["3.95"]["diff_minus_temperature_trend"] == pytest.approx(0.03)
    masked = sp.flags(rec | {"z_level": 0.0, "masked_fraction_spot": 0.2}, ref)
    assert masked["flag"] and masked["flag_masked"] and not masked["flag_level"]
    assert "flag_note" not in out
    assert "extrapolated" in sp.flags(rec | {"flag_calibrated": False}, ref)["flag_note"]
    assert sp.flags(rec | {"size_class": "64+"}, ref)["flag"] is None


def test_custom_ring_or_large_radius_is_marked_uncalibrated():
    c = synthetic_cube()
    run = lambda r, ring: sp.compare(c, 10.0, 20.0, r, ring, np.random.default_rng(0))  # noqa: E731
    assert run(0.2, None)["flag_calibrated"]
    assert not run(0.2, (1.0, 2.5))["flag_calibrated"]
    assert not run(0.5, None)["flag_calibrated"]

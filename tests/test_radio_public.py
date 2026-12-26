"""VLASS route: flux-scale-corrected limits, the planet gate, and Horizons TLIST order."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import radio_public as rp

AU_M = 1.495978707e11


def test_limit_divides_by_quick_look_flux_scale():
    out = rp.vlass_limit(1.80307, 0.152, 2072)
    assert out["s_lim_raw_mjy"] == 0.76
    assert abs(out["s_lim_mjy"] - 0.76 / 0.85) < 0.001
    thermal = rp.thermal_mjy(1.80307, 3000.0)
    assert abs(out["s_tx_lim_mjy"] - (0.76 / 0.85 - thermal)) < 0.001
    eirp = 4 * np.pi * (1.80307 * AU_M) ** 2 * (0.76 / 0.85 - thermal) * 1e-29 * 2072e6
    assert abs(out["eirp_lim_w"] / eirp - 1) < 0.005


def test_limit_is_zero_when_thermal_glow_exceeds_it():
    out = rp.vlass_limit(1.0, 0.01, 2000)
    assert out["s_tx_lim_mjy"] == 0 and out["eirp_lim_w"] == 0


def _controls(saturn_snr, mars_snr):
    rows = [{"target": t, "status": "used", "snr": s, "expected_snr": e, "chance_5sigma": 0.0}
            for t, snrs in (("Saturn", saturn_snr), ("Mars", mars_snr)) for s, e in zip(snrs, (90, 40))]
    rows.append({"target": "Vesta", "status": "used", "snr": 2.0, "expected_snr": 0.5, "chance_5sigma": 0.0})
    return pd.DataFrame(rows)


def test_gate_needs_three_of_four_bright_planet_snapshots():
    assert rp.gate_report(_controls((40, 12), (30, 3)))
    assert not rp.gate_report(_controls((40, 4), (30, 3)))


def test_exact_maps_sorted_horizons_rows_back_to_request_order(monkeypatch):
    def fake(command, TLIST, TLIST_TYPE, **kw):
        jd = sorted(float(t) for t in TLIST.strip("'").split())
        return pd.DataFrame({"jd": jd, "ra": [10 * j % 360 for j in jd], "dec": [0.0] * len(jd), "delta_au": [1.0] * len(jd)})

    monkeypatch.setattr(rp, "horizons", fake)
    jd = np.array([2460000.3, 2460000.1, 2460000.2, 2460000.1])
    out = rp.exact("1;", jd)
    assert np.allclose(out.jd, jd)
    assert np.allclose(out.ra, 10 * jd % 360)

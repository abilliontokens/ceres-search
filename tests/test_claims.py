"""Claim-test checks on synthetic data: .venv/bin/python -m pytest -q tests/test_claims.py"""
import sys
from pathlib import Path

import numpy as np
from scipy import ndimage

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import claims  # noqa: E402
from pds import Grid, Product  # noqa: E402


def _case(z, **kw):
    mid = claims.SYN_N // 2
    near = np.full(z.shape, -np.inf)
    near[mid - 32:mid + 32, mid - 32:mid + 32] = z[mid - 32:mid + 32, mid - 32:mid + 32]
    summit = np.unravel_index(int(np.argmax(near)), z.shape)
    return claims.analyse_heightfield(z, claims.SYN_STEP, claims.SYN_STEP, summit, n_starts=6, **kw)


def test_c1_flags_a_pyramid_on_a_tilted_base_and_not_a_dome():
    rng = np.random.default_rng(3)
    X, Y = claims._frame_xy()
    tilt = 90.0 * X - 60.0 * Y  # ellipsoid-like regional slope, m per km
    noise = 20.0 * rng.standard_normal(X.shape)
    pyramid, _ = claims.synth_pyramid(rng)
    dome, _ = claims.synth_dome(rng, "plain")
    assert _case(pyramid + tilt + noise)["pyramid_like"]
    assert not _case(dome + tilt + noise)["pyramid_like"]


def _crater_and_mountain():
    """A lopsided mountain, and a DTM holding its inverted copy as a 19 km crater at lat 0, lon 10."""
    ppd = 60.0
    grid = Grid("equ", ppd, 10.0, 200.0, 200.0, (401, 401))
    km = np.radians(1.0) * 470.0 / ppd
    rows, cols = np.indices(grid.shape)
    X, Y = (cols - 200) * km, (200 - rows) * km

    def shape(x, y):
        r = np.hypot(x / 7.0, y / 4.5)
        return 4000 * np.clip(1 - r ** 2, 0, None) + 1500 * np.exp(-((x - 4) ** 2 + (y - 2) ** 2) / 8)

    prod = Product((-shape(X, Y)).astype(np.float32), grid, -32768.0, {})
    ax = np.linspace(-14, 14, 64)
    x, y = np.meshgrid(ax, ax[::-1])
    return prod, shape(x, y).astype(np.float32)


def test_c2_crater_against_its_own_inverted_copy_and_against_noise():
    prod, mountain = _crater_and_mountain()
    field, volume = claims.crater_field(prod, 0.0, 10.0, 19.0)
    s, _ = claims.similarity(mountain, field)
    assert abs(s - 1.0) < 0.01 and volume > 0
    noise = np.random.default_rng(0).standard_normal((64, 64)).astype(np.float32)
    assert abs(claims.similarity(mountain, noise)[0]) < 0.2


def test_c2_finds_a_mirrored_rotated_copy():
    _, mountain = _crater_and_mountain()
    turned = np.rot90(mountain[:, ::-1])
    s, cfg = claims.similarity(mountain, turned)
    assert s > 0.99 and cfg["mirror"] and cfg["rotation_deg"] in (90, 270) and cfg["scale"] == 1.0


def test_edge_directions_of_a_rotated_square_are_map_angles():
    y, x = np.mgrid[-60:61, -60:61]
    y = -y  # north up
    th = np.radians(25.0)
    u, v = x * np.cos(th) + y * np.sin(th), -x * np.sin(th) + y * np.cos(th)
    img = ndimage.gaussian_filter(((np.abs(u) < 30) & (np.abs(v) < 30)).astype(float), 1.0)
    found = claims.edge_directions(img)
    assert claims.matched_directions([25.0, 115.0], found) == [25.0, 115.0]


def test_d2_percentile_and_distinct_sun_azimuths():
    assert claims.d2_percentile(5.0, [1, 2, 3, 4]) == 100.0
    assert claims.d2_percentile(2.5, [1, 2, 3, 4]) == 50.0
    assert claims.distinct_azimuth_count([355.0, 5.0, 100.0, 110.0, 200.0]) == 3

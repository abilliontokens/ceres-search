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
    field, volume = claims.crater_field(prod, 0.0, 10.0, 19.0, neighbour=(7.0, -16.0, 12.0))
    ax = np.linspace(-14, 14, 64)
    x, y = np.meshgrid(ax, ax[::-1])  # y north, as in the fields
    masked_mountain = mountain.copy()
    masked_mountain[np.hypot(x + 7.0, y - 16.0) <= 0.9 * 19.0] = np.nan
    s, _ = claims.similarity(masked_mountain, field)
    assert abs(s - 1.0) < 0.01 and volume > 0
    noise = np.random.default_rng(0).standard_normal((64, 64)).astype(np.float32)
    assert abs(claims.similarity(masked_mountain, noise)[0]) < 0.2


def test_c2_finds_a_mirrored_rotated_copy():
    _, mountain = _crater_and_mountain()
    turned = np.rot90(mountain[:, ::-1])
    s, cfg = claims.similarity(mountain, turned)
    assert s > 0.99 and cfg["mirror"] and cfg["rotation_deg"] in (90, 270) and cfg["scale"] == 1.0


def test_c2_reads_a_global_dtm_across_the_0_360_edge():
    """A crater (and a mountain) straddling lon 0 gives the same field as the same shape moved to lon 180."""
    ppd, n = 60.0, 21600
    grid = Grid("equ", ppd, 180.0, 200.0, n / 2, (401, n))  # global map, lon 180 at column 10800
    km = np.radians(1.0) * 470.0 / ppd
    rows, cols = np.indices((401, 600))
    X, Y = (cols - 300) * km, (200 - rows) * km
    bowl = (-2000 * np.clip(1 - np.hypot(X, Y) ** 2 / 9.5 ** 2, 0, None)
            + 300 * np.exp(-((X - 3) ** 2 + Y ** 2) / 6) + 15 * X)  # lopsided and tilted
    at_180 = np.zeros((401, n), np.float32)
    at_180[:, n // 2 - 300:n // 2 + 300] = bowl
    at_0 = np.roll(at_180, n // 2, axis=1)  # columns 21300..21599 and 0..299
    phantom = (7.0, -16.0, 12.0)
    f0, v0 = claims.crater_field(Product(at_0, grid, -32768.0, {}), 0.0, 0.0, 19.0, neighbour=phantom)
    f180, v180 = claims.crater_field(Product(at_180, grid, -32768.0, {}), 0.0, 180.0, 19.0, neighbour=phantom)
    assert f0 is not None and np.isfinite(f0).sum() > 2000
    assert np.allclose(f0, f180, atol=1e-2, equal_nan=True) and abs(v0 - v180) < 1e-4 * v180
    m0, i0 = claims.mountain_field(Product(-at_0, grid, -32768.0, {}), 0.0, 0.0)
    m180, i180 = claims.mountain_field(Product(-at_180, grid, -32768.0, {}), 0.0, 180.0)
    assert np.isfinite(m0).all() and np.allclose(m0, m180, atol=1e-2)
    assert abs(i0["volume_m_km2"] - i180["volume_m_km2"]) < 1e-4 * i180["volume_m_km2"]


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


def test_three_way_verdict_and_edge_width():
    assert claims.c1_verdict(True, 0.0) == "pyramid-like"
    assert claims.c1_verdict(False, 0.92) == "dome-like"
    assert claims.c1_verdict(False, 0.5) == "inconclusive"
    assert claims.combined_verdict("dome-like", "dome-like") == "dome-like"
    assert claims.combined_verdict("dome-like", "pyramid-like") == "inconclusive"
    assert claims.width_at([0.0, 0.25, 0.5], [1.0, 1.0, 0.0], 0.5) == 0.375
    assert claims.width_at([0.0, 0.25], [0.4, 0.0], 0.9) == 0.0
    assert claims.width_at([0.0, 0.25], [1.0, 1.0], 0.9) is None


def test_roughness_ignores_relief_wider_than_the_filter():
    X, Y = claims._frame_xy()
    noise = 50.0 * np.random.default_rng(1).standard_normal(X.shape)
    mask = claims._annulus(X, Y)
    plain = claims.highpass_rms(noise, mask, claims.SYN_STEP)
    with_relief = claims.highpass_rms(noise + 20 * X + 300 * np.sin(X / 8), mask, claims.SYN_STEP)
    assert abs(plain - 50) < 5 and abs(with_relief / plain - 1) < 0.1


def test_chance_control_needs_the_square_to_beat_random_spots():
    az = {f: a for f, a in enumerate([0.0, 60.0, 120.0, 180.0])}
    rare = {f: {0: 1} | {i: 0 for i in range(1, 100)} for f in az}
    res = claims.chance_test(rare, az)
    assert res["persists"] and res["n_distinct_sun_azimuths_showing"] == 4 and res["p_chance"] == 0.01
    common = {f: {i: 1 for i in range(100)} for f in az}
    assert not claims.chance_test(common, az)["persists"]


def test_out_of_family_shapes_are_descriptive_cases():
    rng = np.random.default_rng(7)
    for kind in ("pit", "lobe", "eroded_pyramid"):
        z, meta = claims.synth_oof(rng, kind)
        assert z.shape == (claims.SYN_N, claims.SYN_N) and np.isfinite(z).all() and meta["kind"] == kind

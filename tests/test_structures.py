"""Verification tests for the structure search (plan Verification: tiles, fakes, D2)."""
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from detect import d2_score  # noqa: E402
from fakes import render_fake, shadow_length_px  # noqa: E402
from pds import Grid, Product  # noqa: E402
from tiles import estimate_sun, get_tile  # noqa: E402


def _equ_product(data):
    ppd = 100.0
    grid = Grid("equ", ppd, 180.0, data.shape[0] / 2, data.shape[1] / 2, data.shape)
    return Product(data, grid, 0.0, {})


def test_true_scale_square_at_lat50():
    # 10 x 10 true px on the ground at latitude 50 is 10 lines x 10/cos(50) samples in the mosaic
    data = np.full((12000, 36000), 10.0, np.float32)
    prod = _equ_product(data)
    lat, lon = 50.0, 100.0
    line, samp = (int(round(float(v))) for v in prod.grid.to_pix(lat, lon))
    half = int(round(5 / math.cos(math.radians(lat))))
    data[line - 5:line + 5, samp - half:samp + half] = 100.0
    tile = get_tile({"source": "global_equ", "lat_c": lat, "lon_c": lon}, {"global_equ": (prod, None)})
    ys, xs = np.nonzero(tile > 55)
    assert tile.shape == (256, 256)
    assert abs((ys.max() - ys.min() + 1) - 10) <= 1
    assert abs((xs.max() - xs.min() + 1) - 10) <= 1


def test_polar_tile_is_true_scale_away_from_the_pole():
    # A map pixel at latitude 62 of a stereographic map that is true scale at the pole covers 1 / k of its
    # nominal ground size, k = 2 / (1 + sin 62) = 1.062, so a disk 100 true px across is 100 k map px.
    lat, lon = 62.0, 30.0
    grid = Grid("north", 10.0, 0.0, 500.0, 500.0, (1000, 1000))
    k = 2.0 / (1.0 + math.sin(math.radians(lat)))
    line, samp = (float(v) for v in grid.to_pix(lat, lon))
    yy, xx = np.mgrid[0:1000, 0:1000]
    data = np.where(np.hypot(yy - line, xx - samp) <= 50.0 * k, 100.0, 10.0).astype(np.float32)
    prod = Product(data, grid, 0.0, {})
    tile = get_tile({"source": "global_north", "lat_c": lat, "lon_c": lon}, {"global_north": (prod, None)})
    width = int((tile[128] > 55).sum())
    height = int((tile[:, 128] > 55).sum())
    assert abs(width - 100) <= 2 and abs(height - 100) <= 2


def test_block_shadow():
    assert abs(shadow_length_px(202.0, 30.0, 35.0) - 10.0) < 0.05
    # 12 px block at 35 m/px is 210 m high: under a 30 degree Sun in the north the dark run south of
    # it is about 10 px and keeps a quarter of the ground brightness
    tile = np.full((128, 128), 100.0, np.float32)
    combo = {"type": "block", "size": 12, "aspect": 1.0, "contrast": 0.3, "width": 0}
    fake = render_fake(tile, combo, sun_az=0.0, sun_el=30.0, m_per_px=35.0, seed=1)
    dark, bright = fake < 40, fake > 115
    assert abs(fake[dark].min() - 25.0) < 2
    assert np.nonzero(dark)[0].mean() > np.nonzero(bright)[0].mean() + 5
    assert abs((np.nonzero(dark)[0].max() - np.nonzero(bright)[0].max()) - 10) <= 2


def test_shadow_points_away_from_the_sun():
    # Sun azimuth is clockwise from north, tiles are north up and east right.
    combo = {"type": "block", "size": 12, "aspect": 1.0, "contrast": 0.3, "width": 0}
    for az, (dy, dx) in ((90.0, (0, -1)), (225.0, (-1, 1)), (0.0, (1, 0))):
        tile = np.full((128, 128), 100.0, np.float32)
        fake = render_fake(tile, combo, sun_az=az, sun_el=30.0, m_per_px=35.0, seed=5)
        dark, bright = np.argwhere(fake < 40).mean(0), np.argwhere(fake > 115).mean(0)
        step = dark - bright
        assert step @ np.array([dy, dx], float) > 0.8 * np.hypot(*step) * np.hypot(dy, dx)


def test_thin_rotated_road_has_no_gaps():
    # A 1 px road at an oblique angle must darken every point along its axis, not break into dashes.
    from scipy import ndimage

    from fakes import placement

    combo = {"type": "road", "size": 60, "aspect": 1.0, "contrast": -0.3, "width": 1}
    for seed in range(6):
        tile = np.full((128, 128), 100.0, np.float32)
        fake = render_fake(tile, combo, sun_az=90.0, sun_el=30.0, m_per_px=35.0, seed=seed)
        cy, cx, angle = placement(tile.shape, seed)
        t = np.arange(-25.0, 25.01, 0.25)
        along = ndimage.map_coordinates(fake, [cy + t * math.sin(angle), cx + t * math.cos(angle)], order=1)
        dark = 100.0 - along
        assert dark.min() > 0.6 * dark.max()


def test_sun_direction_recovered():
    # a cone lit from the east: bright east flank, dark west flank
    yy, xx = np.mgrid[-64:64, -64:64]
    dtm = np.maximum(0, 40 - np.hypot(yy, xx)) * 35.0 * 0.4
    gy, gx = np.gradient(dtm, 35.0)
    az, el = math.radians(90.0), math.radians(30.0)
    shade = (-gx * math.cos(el) * math.sin(az) + gy * math.cos(el) * math.cos(az) + math.sin(el)) / np.sqrt(1 + gx**2 + gy**2)
    got_az, _, corr = estimate_sun((100 * shade).astype(np.float32), dtm.astype(np.float32), 128 * 35.0)
    assert abs((got_az - 90 + 180) % 360 - 180) <= 10
    assert corr > 0.8


def test_d2_rectangle_beats_noise():
    rng = np.random.default_rng(0)
    noise = [d2_score(rng.normal(100, 5, (128, 128)).astype(np.float32), sun_az=135.0) for _ in range(100)]
    rect = rng.normal(100, 5, (128, 128)).astype(np.float32)
    rect[60:69, 30:95] = 160.0  # a 9 x 65 px rectangle: two long parallel edges
    assert d2_score(rect, sun_az=135.0) > np.quantile(noise, 0.99)


def test_fake_keeps_missing_pixels():
    tile = np.full((64, 64), 100.0, np.float32)
    tile[:30, :] = np.nan
    combo = {"type": "grid", "size": 5, "aspect": 1.0, "contrast": 0.5, "width": 0}
    out = render_fake(tile, combo, sun_az=90.0, sun_el=30.0, m_per_px=35.0, seed=3)
    assert np.array_equal(np.isnan(out), np.isnan(tile))


def test_merge_rejects_invented_ids():
    import pandas as pd
    import pytest

    from sheets import merge_reviews

    key = pd.DataFrame({"blind_id": ["AAAAAA", "BBBBBB"], "kind": "real", "pick": "random", "fake_type": None})
    rev = pd.DataFrame({"tile_id": ["AAAAAA", "BBBBBB"], "class": "crater", "confidence": 2, "note": ""})
    merge_reviews(key, {"honest": rev})
    with pytest.raises(ValueError, match="1 IDs not on the sheets"):
        merge_reviews(key, {"invented": rev.assign(tile_id=["AAAAAA", "ZZZZZZ"])})


def test_misread_ids_are_repaired_only_when_unambiguous():
    import pandas as pd
    import pytest

    from sheets import fix_ids, merge_reviews

    assert fix_ids(pd.Series(["AAAAAX"]), {"AAAAAA"})[1] == {"AAAAAX": "AAAAAA"}
    assert fix_ids(pd.Series(["ABDCEF"]), {"ABCDEF"})[1] == {"ABDCEF": "ABCDEF"}  # neighbours swapped
    assert fix_ids(pd.Series(["CBADEF"]), {"ABCDEF"})[1] == {}  # two separate errors
    assert fix_ids(pd.Series(["AAAAAX"]), {"AAAAAA", "AAAAAB"})[1] == {}  # two possible tiles
    assert fix_ids(pd.Series(["AAAAAX", "AAAAAY"]), {"AAAAAA"})[1] == {}  # two rows for one tile
    names = [f"{a}{b}{a}{b}{a}{b}" for a in "ABCDEFGHJK" for b in "MNPQRSTUVW"]
    key = pd.DataFrame({"blind_id": names, "kind": "real", "pick": "random", "fake_type": None})
    rev = pd.DataFrame({"tile_id": names, "class": "crater", "confidence": 2, "note": ""})

    def misread(n):
        return rev.assign(tile_id=[x[:-1] + "9" if i < n else x for i, x in enumerate(names)])

    assert merge_reviews(key, {"r": misread(1)})[1]["reviewers"]["r"]["ids_corrected"] == {names[0][:-1] + "9": names[0]}
    with pytest.raises(ValueError, match="misread"):
        merge_reviews(key, {"r": misread(3)})

"""Verification tests for plan 3.2-3.6 slices (tiles, fakes, D2)."""
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from detect import d2_score  # noqa: E402
from fakes import fake_combos, render_fake, shadow_length_px  # noqa: E402
from tiles import _resample_width  # noqa: E402


def test_true_scale_square_at_lat50():
    # a 10 x 10 px square in true-scale space, drawn into equirectangular space at lat 50,
    # must come back out of the width resampler as 10 x 10 +- 1 px
    lat = 50.0
    true_w = 80
    square = np.zeros((80, true_w), float)
    square[35:45, 35:45] = 1.0  # 10 x 10 true px
    eq_w = int(round(true_w / math.cos(math.radians(lat))))
    eq = np.zeros((80, eq_w), float)
    eq[35:45, int(round(35 / math.cos(math.radians(lat)))): int(round(35 / math.cos(math.radians(lat)))) + int(round(10 / math.cos(math.radians(lat))))] = 1.0
    out = _resample_width(eq.astype(np.float32), true_w)
    ys, xs = np.nonzero(out > 0.5)
    h = ys.max() - ys.min() + 1
    w = xs.max() - xs.min() + 1
    assert abs(h - 10) <= 1
    assert abs(w - 10) <= 1


def test_block_shadow_length():
    # 202 m block, 30 deg sun, 35 m/px: shadow = 202 / tan(30) / 35 = 10 px
    assert abs(shadow_length_px(202.0, 30.0, 35.0) - 10.0) < 0.2
    # and it appears in a rendered block (at the plan's 0.25 factor, ~2-3 px darkened run)
    tile = np.full((64, 64), 100.0, np.float32)
    combo = {"type": "block", "size": 16, "aspect": 1.0, "contrast": 0.3}
    fake = render_fake(tile, combo, sun_az=0.0, sun_el=30.0, m_per_px=35.0)  # sun north -> shadow south
    centre_col = fake[:, 32]
    dark = np.nonzero((centre_col < 95) & (centre_col > 10))[0]
    assert len(dark) > 0


def test_d2_rectangle_beats_noise():
    rng = np.random.default_rng(0)
    noise_tiles = [rng.normal(100, 5, (128, 128)).astype(np.float32) for _ in range(60)]
    noise_scores = [d2_score(t, sun_az=135.0, sun_el=45.0) for t in noise_tiles]
    rect_tile = rng.normal(100, 5, (128, 128)).astype(np.float32)
    rect_tile[44:84, 44:84] = 160.0  # axis-aligned rectangle with sharp right angles
    rect_score = d2_score(rect_tile, sun_az=135.0, sun_el=45.0)
    assert rect_score > np.quantile(noise_scores, 0.99)


def test_fakes_preserve_missing_and_combos():
    tile = np.full((64, 64), 100.0, np.float32)
    tile[:8, :] = np.nan
    combos = fake_combos()
    assert len(combos) == 138
    for combo in combos[::37]:
        out = render_fake(tile, combo, sun_az=90.0, sun_el=30.0, m_per_px=35.0)
        assert np.isnan(out[:8, :]).all()
        assert np.isfinite(out[8:, :]).all()

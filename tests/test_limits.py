"""Limits when nothing is found: checked against the binomial tail and closed forms."""
import sys
from pathlib import Path

import pytest
from scipy.stats import binom

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from limits import limit, size_limits, recall_low  # noqa: E402


@pytest.mark.parametrize("found,planted", [(3, 16), (15, 16), (49, 80), (1, 30)])
def test_lower_bound_is_where_the_result_becomes_unlikely(found, planted):
    p = recall_low(found, planted)
    assert binom.sf(found - 1, planted, p) == pytest.approx(0.05, abs=1e-6)


def test_all_found_has_a_closed_form():
    assert recall_low(6, 6) == pytest.approx(0.05 ** (1 / 6))


def test_limits_and_not_limited():
    pads = limit(3, 16)
    assert pads["n_max"] is None and pads["text"] == "not limited" and pads["n_max_point"] == 16.0
    assert limit(0, 30)["text"] == "not limited"
    blocks = limit(15, 16)
    assert blocks["n_max"] > blocks["n_max_point"] > 3.0
    with pytest.raises(ValueError):
        limit(0, 0)


def test_large_fakes_cannot_carry_a_small_size():
    out = {r["size"]: r for r in size_limits([(12, 6, 6), (4, 0, 6), (8, 5, 6)])}
    assert out[4]["text"] == "not limited" and out[4]["this_size_or_larger"] == "not limited"
    assert out[4]["ladder_average"] != "not limited"  # the trap: 11 of 18 pooled would give a limit
    assert out[8]["this_size_or_larger"] == out[8]["text"] == limit(5, 6)["text"]
    assert out[12]["this_size_or_larger"] == limit(6, 6)["text"]
    # A dip at a larger size weakens the claim for everything below it.
    dip = {r["size"]: r for r in size_limits([(8, 10, 10), (12, 5, 10)])}
    assert dip[8]["this_size_or_larger"] == limit(5, 10)["text"]

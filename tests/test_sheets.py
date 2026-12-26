"""Review sets: fake ladder, separation of a fake from its untouched tile, reviewer merge."""
import random
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from fakes import long_side_px  # noqa: E402
from sheets import (LADDER, _fake_plan, clopper_pearson, ladder_combos, merge_reviews,  # noqa: E402
                    separate_twins)


def test_ladder_has_30_per_type_spread_evenly_over_sizes_at_30_percent():
    rows = [{"tile_id": f"t{i}"} for i in range(784)]
    plan = _fake_plan(rows, 150, ladder_combos(), np.random.default_rng(0))
    assert len({r["tile_id"] for r, _ in plan}) == 150  # distinct host tiles
    by_type = Counter(c["type"] for _, c in plan)
    assert by_type == {t: 30 for t in LADDER}
    for t, sizes in LADDER.items():
        combos = [c for _, c in plan if c["type"] == t]
        assert {abs(c["contrast"]) for c in combos} == {0.3}
        assert {c["contrast"] for c in combos} == {-0.3, 0.3}
        per_size = Counter(c["size"] for c in combos)
        assert set(per_size) == set(sizes)
        assert max(per_size.values()) - min(per_size.values()) <= 1
    assert {long_side_px(c) for _, c in plan if c["type"] == "block"} == {4, 6, 8, 12, 16}


def test_fake_and_its_untouched_tile_never_share_or_neighbour_a_sheet():
    items = [{"tile_id": f"t{i}", "kind": "real"} for i in range(784)]
    items += [{"tile_id": f"t{i}", "kind": "fake"} for i in range(0, 750, 5)]
    rng = random.Random(1)
    rng.shuffle(items)
    out = separate_twins(items, 8, rng)
    assert sorted(map(str, out), key=str) == sorted(map(str, items), key=str)
    sheets = {}
    for pos, it in enumerate(out):
        sheets.setdefault(it["tile_id"], []).append(pos // 8)
    gaps = [abs(a - b) for s in sheets.values() if len(s) == 2 for a, b in [s]]
    assert len(gaps) == 150 and min(gaps) >= 2


def test_clopper_pearson_known_values():
    assert clopper_pearson(0, 10)[0] == 0.0
    assert abs(clopper_pearson(0, 10)[1] - 0.3085) < 1e-3
    lo, hi = clopper_pearson(5, 10)
    assert abs(lo - 0.1871) < 1e-3 and abs(hi - 0.8129) < 1e-3
    assert clopper_pearson(10, 10)[1] == 1.0


def test_merge_candidates_need_both_reviewers_and_recall_has_intervals():
    key = pd.DataFrame({
        "blind_id": ["AAAAAA", "BBBBBB", "CCCCCC", "DDDDDD", "EEEEEE", "FFFFFF"],
        "sheet": ["s1"] * 6, "tile_id": ["t1", "t2", "t3", "t1", "t2", "t4"],
        "kind": ["real", "real", "real", "fake", "fake", "fake"],
        "fake_type": [None, None, None, "block", "block", "pad"],
        "fake_long_side": [None, None, None, 8, 8, 5]})
    a = ["artificial-looking", "artificial-looking", "crater", "artificial-looking", "artificial-looking", "crater"]
    b = ["artificial-looking", "unclear", "crater", "artificial-looking", "crater", "crater"]

    def rev(classes):
        return pd.DataFrame({"tile_id": key["blind_id"], "class": classes, "confidence": 2, "note": ""})

    long, s = merge_reviews(key, {"A": rev(a), "B": rev(b)})
    assert len(long) == 12
    assert s["structure_candidates"]["n"] == 1
    assert s["structure_candidates"]["tiles"][0]["tile_id"] == "t1"
    assert s["one_reviewer_only"]["n"] == 1
    assert s["one_reviewer_only"]["tiles"][0]["artificial_by"] == "A"
    rec = pd.DataFrame(s["fake_recall"]).set_index(["fake_type", "long_side_px", "reviewer"])
    assert rec.loc[("block", 8, "A"), "found"] == 2 and rec.loc[("block", 8, "B"), "found"] == 1
    assert rec.loc[("block", 8, "both"), "found"] == 1 and rec.loc[("block", 8, "both"), "n"] == 2
    assert rec.loc[("pad", 5, "both"), "recall"] == 0.0
    lo, hi = rec.loc[("block", 8, "B"), ["ci95_lo", "ci95_hi"]]
    assert 0.0 < lo < 0.5 < hi < 1.0

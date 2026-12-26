"""Review sets: fake ladder, separation of a fake from its untouched tile, reviewer merge."""
import random
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from fakes import long_side_px  # noqa: E402
from limits import recall_low  # noqa: E402
from sheets import LADDER, N_COMBOS, ladder_plan, merge_reviews, separate_twins  # noqa: E402


def test_ladder_has_the_same_count_per_type_and_size_split_evenly_in_sign():
    rows = [{"tile_id": f"t{i}"} for i in range(784)]
    for n_per_combo in (10, 4):
        plan = ladder_plan(rows, n_per_combo, np.random.default_rng(0))
        assert N_COMBOS == 16 and len(plan) == 16 * n_per_combo
        assert len({r["tile_id"] for r, _ in plan}) == len(plan)  # distinct host tiles
        per = Counter((c["type"], c["size"]) for _, c in plan)
        assert per == {(t, s): n_per_combo for t, sizes in LADDER.items() for s in sizes}
        signs = Counter((c["type"], c["size"], c["contrast"]) for _, c in plan)
        assert set(signs.values()) == {n_per_combo // 2} and {c["contrast"] for _, c in plan} == {-0.3, 0.3}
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


def test_merge_limits_come_from_limits_py():
    key = pd.DataFrame({"blind_id": [f"{a}{a}{a}{b}{b}{b}" for a in "ABCD" for b in "MNPQ"], "sheet": "s1",
                        "tile_id": [f"t{i}" for i in range(16)], "kind": "fake", "fake_type": "block",
                        "fake_long_side": [4] * 8 + [12] * 8})
    # both reviewers find 2 of the 8 small and all 8 large blocks
    classes = ["artificial-looking" if (i < 2 or i >= 8) else "crater" for i in range(16)]
    rev = pd.DataFrame({"tile_id": key["blind_id"], "class": classes, "confidence": 2, "note": ""})
    _, s = merge_reviews(key, {"A": rev, "B": rev})
    lim = pd.DataFrame(s["limits_both"]).set_index("size")
    assert lim.loc[4, "found"] == 2 and lim.loc[4, "planted"] == 8
    assert lim.loc[4, "recall_low95"] == round(recall_low(2, 8), 4)
    # the small size is limited by its own fakes, not by the easy large ones
    assert lim.loc[4, "this_size_or_larger"] == lim.loc[4, "text"]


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
    assert rec.loc[("block", 8, "both"), "found"] == 1 and rec.loc[("block", 8, "both"), "planted"] == 2
    assert rec.loc[("pad", 5, "both"), "recall"] == 0.0
    assert rec.loc[("block", 8, "B"), "recall_low95"] == round(recall_low(1, 2), 4)


def test_a_batch_with_an_invented_id_is_void_and_can_be_redone():
    import pytest

    ids = [f"{a}{b}{a}{b}{a}{b}" for a in "ABCDEF" for b in "MNPQRSTUVW"]  # 60 IDs, 30 per sheet
    key = pd.DataFrame({"blind_id": ids, "sheet": ["s1"] * 30 + ["s2"] * 30, "tile_id": [f"t{i}" for i in range(60)],
                        "kind": "real", "fake_type": None, "fake_long_side": None})

    def batch(rows):
        return pd.DataFrame({"tile_id": rows, "class": "crater", "confidence": 2, "note": ""})

    good = ("b1", batch(ids[:30]))
    bad = ("b2", batch(ids[30:59] + ["ZZZZZZ"]))  # one invented ID: the whole batch is void
    with pytest.raises(ValueError, match="b2") as err:
        merge_reviews(key, {"A": [good, bad], "B": batch(ids)})
    assert "s2" in str(err.value) and "b1" not in str(err.value)
    redo = ("b3", batch(ids[30:]))
    long, s = merge_reviews(key, {"A": [good, bad, redo], "B": batch(ids)})
    assert len(long) == 120 and long["class"].notna().all()
    assert s["A"]["batches"]["b2"].startswith("void") and s["A"]["batches"]["b1"].startswith("ok")
    # a slip is still repaired inside its batch
    slip = ids[59][:-1] + "9"
    _, s = merge_reviews(key, {"A": [good, ("b4", batch(ids[30:59] + [slip]))], "B": batch(ids)})
    assert s["A"]["ids_corrected"] == {slip: ids[59]}


def test_a_batch_over_12_sheets_is_refused():
    import pytest

    ids = [f"{a}{b}{c}" for a in "ABCDEFGH" for b in "MNPQRST" for c in "2345"][:104]  # 13 sheets of 8
    assert len(set(ids)) == 104
    key = pd.DataFrame({"blind_id": ids, "sheet": [f"s{i // 8 + 1}" for i in range(104)],
                        "tile_id": [f"t{i}" for i in range(104)], "kind": "real",
                        "fake_type": None, "fake_long_side": None})

    def batch(rows):
        return pd.DataFrame({"tile_id": rows, "class": "crater", "confidence": 2, "note": ""})

    small_b = [("b1", batch(ids[:96])), ("b2", batch(ids[96:]))]
    with pytest.raises(ValueError, match="12-sheet"):
        merge_reviews(key, {"A": [("big", batch(ids))], "B": small_b})
    long, s = merge_reviews(key, {"A": [("a1", batch(ids[:96])), ("a2", batch(ids[96:]))], "B": small_b})
    assert len(long) == 208 and s["A"]["batches"]["a1"].startswith("ok: 96 IDs on 12 sheets")

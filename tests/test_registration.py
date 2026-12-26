"""Which registrations are accepted (isis_map.verdict, isis_map.recheck)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import isis_map  # noqa: E402


def test_a_far_but_good_match_passes_and_a_near_but_bad_one_fails():
    assert isis_map.verdict((-1.8, -15.0), 0.0, 0.82) == "ok"  # XMO6, steady pointing offset
    assert isis_map.verdict((6.0, 7.7), 0.0, 0.07).startswith("no match")
    assert isis_map.verdict((0.0, 0.0), 0.0, float("nan")).startswith("no match")
    assert isis_map.verdict((150.0, 0.0), 0.0, 0.9).startswith("shift over")
    assert isis_map.verdict((1.0, 0.0), 1.4, 0.9) == "residual over 1 px"


def test_recheck_redoes_drops_and_keeps(tmp_path, monkeypatch):
    monkeypatch.setattr(isis_map, "DATA", tmp_path)
    folder = tmp_path / "proj" / "ahuna"
    folder.mkdir(parents=True)
    row = {"product": "P", "status": "shift over 12 px", "dl": -1.8, "ds": -15.0, "residual_px": 0.0, "corr": 0.82}
    assert isis_map.recheck(row, "ahuna") is None  # passes now, but was never saved
    (folder / "P.npz").touch()
    assert isis_map.recheck(row, "ahuna")["status"] == "ok"
    bad = isis_map.recheck(row | {"status": "ok", "corr": 0.07}, "ahuna")
    assert bad["status"].startswith("no match") and not (folder / "P.npz").exists()
    empty = {"product": "Q", "status": "no overlap with the grid", "corr": float("nan")}
    assert isis_map.recheck(empty, "ahuna") == empty

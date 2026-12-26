"""Review operations: batches of at most 5 sheets, reviewer session checks, the status board.

The session fixtures are trimmed copies of three real dry-run reviewer session files (the
reviewers of history://DryRun): ReviewA7 silently fell back from claude-opus-5-5 to
muse-ember-1.1, ReviewA3 had its images omitted by the provider, ReviewS3 is a clean
claude-sonnet-5-6 run whose CSVs came back in its reply. The board tests run on the committed
practice round 1 (key plus reviewers R1 and R3, results/practice/reviews/).
"""
import json
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import review_ops as ops  # noqa: E402
from sheets import fix_ids, merge_reviews  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
FIX = ROOT / "tests" / "fixtures"
REVIEWS = ROOT / "results" / "practice" / "reviews"
RUBRIC = "C:/ET_Study/ceres-search/docs/review_rubric.md"


# ---------------------------------------------------------------- batches and task text

def test_batches_hold_at_most_five_sheets_and_cover_both_slots_evenly():
    for n, n_batches in [(118, 24), (214, 43), (58, 12), (20, 4), (1, 1), (5, 1)]:
        chunks = ops.split_batches(ops.sheet_names(n))
        assert len(chunks) == n_batches and sum(map(len, chunks)) == n
        assert {len(c) for c in chunks} <= {4, 5} or n < 5
        assert [s for c in chunks for s in c] == ops.sheet_names(n)  # contiguous, in order
    man = ops.plan_batches("ahuna", ops.sheet_names(118), 8)
    by_slot = {slot: [b for b in man["batches"] if b["slot"] == slot] for slot in ops.SLOTS}
    assert [b["sheets"] for b in by_slot["A"]] == [b["sheets"] for b in by_slot["B"]]  # same chunks
    assert len({b["folder"] for b in man["batches"]}) == len(man["batches"])  # one folder per launch
    assert len({b["agent"] for b in man["batches"]}) == len(man["batches"])
    assert {b["model"] for b in by_slot["A"]} == {"css/claude-opus-5-5"}
    assert {b["model"] for b in by_slot["B"]} == {"muse-code/muse-ember-1.1"}
    assert {b["agent_type"] for b in by_slot["A"]} == {"task"}
    assert {b["agent_type"] for b in by_slot["B"]} == {"sonic"}


def test_reviewer_task_text_is_the_dry_run_contract_with_its_own_folder():
    man = ops.plan_batches("dryrun", ops.sheet_names(20), 8)
    write_ctx, reply_ctx = ops.context_text(man, False), ops.context_text(man, True)
    for ctx in (write_ctx, reply_ctx):
        assert ctx.startswith("# Goal\nYou are an independent image reviewer.")
        assert f"Read ONLY these: the rubric `{RUBRIC}`" in ctx
        assert "open at most the five images of ONE sheet" in ctx
        assert "If a read result says an image was omitted" in ctx
        assert "Never write a row for an ID you have not seen" in ctx
        assert "review_keys" not in ctx and "data/scores" not in ctx  # reviewers stay blind
    assert "Do not use bash, ssh, git, eval, web search or subagents." in write_ctx
    assert "header `tile_id,class,confidence,note`" in write_ctx
    assert "You cannot write files. Your final reply IS the output" in reply_ctx
    a1 = man["batches"][0]
    text = ops.task_text(man, a1)
    assert "Sheets sheet001" in text and f"data/review_ops/dryrun/batches/{a1['batch']}" in text
    assert "8 rows each" in text
    wave = ops.next_wave(man, None, 4)
    assert len(wave) == 4 and {b["agent_type"] for b in wave} == {"task"}
    payload = ops.wave_payload(man, wave)
    assert payload["context"] == write_ctx
    assert [t["name"] for t in payload["tasks"]] == [b["agent"] for b in wave]
    for b in wave:
        b["launched"] = True
    assert ops.next_wave(man, None, 4) == [] or ops.next_wave(man, None, 4)[0]["slot"] == "B"


# ---------------------------------------------------------------- session checks

def test_checker_catches_the_dry_run_fallback_session():
    rep = ops.check_session(FIX / "dryrun_ReviewA7.jsonl",
                            expect="css/claude-opus-5-5", rubric=RUBRIC)
    assert not rep["ok"] and "fallback" in rep["flags"] and "wrong_model" in rep["flags"]
    fb = rep["fallbacks"][0]
    assert fb["to"] == "muse-code/muse-ember-1.1" and fb["from"].startswith("css/claude-opus-5-5")
    assert "ECONNRESET" in fb["reason"]
    assert set(rep["models_used"]) == {"css/claude-opus-5-5", "muse-code/muse-ember-1.1"}
    assert sum(rep["request_errors"].values()) >= 1
    assert rep["images_read"] >= 15 and rep["ended"]


def test_checker_catches_omitted_images_and_passes_a_clean_session(tmp_path):
    a3 = ops.check_session(FIX / "dryrun_ReviewA3.jsonl",
                           expect="css/claude-opus-5-5", rubric=RUBRIC)
    assert "image_self_report" in a3["flags"] and a3["omission_self_reports"]
    assert set(a3["models_used"]) == {"css/claude-opus-5-5"}

    s3 = ops.check_session(FIX / "dryrun_ReviewS3.jsonl",
                           expect="anthropic/claude-sonnet-5-6", mode="reply", rubric=RUBRIC)
    assert s3["ok"], s3["flags"]
    assert set(s3["models_used"]) == {"anthropic/claude-sonnet-5-6"}
    written = ops.save_reply(FIX / "dryrun_ReviewS3.jsonl", tmp_path)
    assert written == ["sheet013.csv", "sheet014.csv", "sheet015.csv"]
    for name in written:
        df = pd.read_csv(tmp_path / name, dtype={"tile_id": str})
        assert len(df) == 8 and df["tile_id"].str.len().eq(6).all()


def test_checker_catches_the_provider_image_limit_notice_quoted_by_the_reviewer():
    """The notice itself is never stored (omp clamps images only in the outgoing request); the
    reviewer's own thinking quoting it is what the session file keeps (dry run ReviewA2: a
    10-sheet batch, sheet011 to sheet020, aborted after sheet013)."""
    a2 = ops.check_session(FIX / "dryrun_ReviewA2.jsonl", expect="css/claude-opus-5-5", rubric=RUBRIC)
    assert a2["image_notices"] == {"[1 image omitted: provider image limit]": 1}
    assert {"image_notice", "image_self_report", "rule_breach", "no_final_reply"} <= set(a2["flags"])
    assert a2["worst_open_before_write"] > ops.IMAGES_PER_SHEET
    assert set(a2["models_used"]) == {"css/claude-opus-5-5"} and "fallback" not in a2["flags"]


def _session(path, agent, model, calls, final="wrote the CSVs; no image was omitted"):
    """A minimal omp session file: model set, task, the given tool calls, a final reply."""
    provider, name = model.split("/", 1)
    recs = [{"type": "session", "id": "x", "timestamp": "2026-12-26T00:00:00Z"},
            {"type": "model_change", "model": model, "role": f"subagent:{agent}",
             "resolvedModelIsFallback": False},
            {"type": "message", "timestamp": "2026-12-26T00:00:01Z",
             "message": {"role": "user", "content": [{"type": "text", "text": "label the sheets"}]}}]
    for tool, arg_path in calls:
        recs.append({"type": "message", "timestamp": "2026-12-26T00:00:02Z",
                     "message": {"role": "assistant", "provider": provider, "model": name,
                                 "stopReason": "toolUse",
                                 "content": [{"type": "toolCall", "id": "t", "name": tool,
                                              "arguments": {"path": arg_path}}]}})
    recs.append({"type": "message", "timestamp": "2026-12-26T00:00:03Z",
                 "message": {"role": "assistant", "provider": provider, "model": name,
                             "stopReason": "stop",
                             "content": [{"type": "text", "text": final}]}})
    recs.append({"type": "custom", "customType": "session_exit", "data": {"reason": "dispose"}})
    path.write_text("\n".join(json.dumps(r) for r in recs), encoding="utf-8")


def _sheet_calls(stem, folder="D:/x/batches/b1"):
    imgs = [f"D:/x/sheets/{stem}.png"] + [f"D:/x/sheets/{stem}_q{i}.png" for i in range(1, 5)]
    return [("read", p) for p in imgs] + [("write", f"{folder}/{stem}.csv")]


def test_checker_flags_rows_written_before_the_images_and_other_files(tmp_path):
    good = tmp_path / "Good.jsonl"
    _session(good, "Good", "css/claude-opus-5-5",
             [("read", RUBRIC)] + _sheet_calls("sheet001") + _sheet_calls("sheet002"))
    rep = ops.check_session(good, expect="css/claude-opus-5-5", rubric=RUBRIC)
    assert rep["ok"], rep

    bad = tmp_path / "Bad.jsonl"
    calls = ([("read", RUBRIC), ("write", "D:/x/batches/b1/sheet001.csv")]  # written unseen
             + _sheet_calls("sheet001")[:10] + [("read", "D:/x/data/review_keys/ahuna.csv")]
             + _sheet_calls("sheet002") + _sheet_calls("sheet003")[:5])  # next sheet opened early
    _session(bad, "Bad", "css/claude-opus-5-5", calls,
             final="sheet003 images were omitted, so I guessed")
    rep = ops.check_session(bad, expect="css/claude-opus-5-5", rubric=RUBRIC)
    assert "rule_breach" in rep["flags"] and "image_self_report" in rep["flags"]
    assert any("0 of its 5 images" in x for x in rep["rule_breaches"])
    assert any("review_keys" in x for x in rep["rule_breaches"])


def test_session_lookup_by_agent_name_and_dotted_child(tmp_path):
    _session(tmp_path / "Parent.RevAhunaA001.jsonl", "RevAhunaA001", "css/claude-opus-5-5", [])
    assert ops.session_for_agent("RevAhunaA001", tmp_path).name == "Parent.RevAhunaA001.jsonl"
    assert ops.session_for_agent("RevAhunaA002", tmp_path) is None


# ---------------------------------------------------------------- board

def _reviewer_rows(table: str, key: pd.DataFrame) -> pd.DataFrame:
    """A practice reviewer's rows indexed by the true blind ID; tile_id keeps what was written.

    The practice reviewers misread a few IDs by one character; the board must repair them."""
    rows = pd.read_csv(REVIEWS / table, dtype={"tile_id": str})
    true_id, _ = fix_ids(rows["tile_id"], set(key["blind_id"]))
    return rows.set_index(true_id.rename("true_id"))


def _practice_board(tmp_path, monkeypatch):
    """Practice round 1 as batches: R1 in slot A, R3 in slot B, 15 sheets of 16 tiles."""
    monkeypatch.setattr(ops, "OPS_ROOT", tmp_path / "review_ops")
    key = pd.read_csv(REVIEWS / "key_round1.csv", dtype={"blind_id": str})
    sheets = sorted(key["sheet"].unique())
    man = ops.plan_batches("practice", sheets, 16)
    reviewers = {"A": _reviewer_rows("practice_r1.csv", key),
                 "B": _reviewer_rows("practice_r3.csv", key)}
    sessions = tmp_path / "sessions"
    sessions.mkdir()
    slot_stem = {}
    for b in man["batches"]:
        folder = ops.batch_folder("practice", b)
        folder.mkdir(parents=True)
        calls = [("read", RUBRIC)]
        for sheet in b["sheets"]:
            stem = sheet.replace(".png", "")
            rows = reviewers[b["slot"]].loc[key.loc[key["sheet"] == sheet, "blind_id"]].reset_index(drop=True)
            assert len(rows) == 16
            rows.to_csv(folder / f"{stem}.csv", index=False)
            slot_stem[(b["slot"], stem)] = rows
            calls += _sheet_calls(stem, folder=str(folder).replace("\\", "/"))
        _session(sessions / f"{b['agent']}.jsonl", b["agent"], b["model"], calls)
        b["launched"] = True
    return man, sessions, key


def test_board_accepts_practice_round_one_and_feeds_the_merge(tmp_path, monkeypatch):
    man, sessions, key = _practice_board(tmp_path, monkeypatch)
    report = ops.board(man, sessions, key)
    s = report["summary"]
    assert s["batches_by_status"] == {"done": 6}
    assert any(r["ids_repaired"] for r in report["batches"])  # one-slip misreads repaired, not void
    assert s["sheets_done_both_slots"] == 15 and not s["slot_model_conflicts"]
    assert s["models_per_sheet"]["sheet001.png"] == {
        "A": "css/claude-opus-5-5", "B": "muse-code/muse-ember-1.1"}
    assert report["merge_reviews"].startswith("A=") and ",B=" in report["merge_reviews"]
    assert len(ops.models_table(report)) == 30  # one row per sheet and slot: 15 x 2

    reviews = {}
    for r in report["batches"]:
        per_file, _ = ops.read_batch_rows(ops.ops_dir("practice") / r["folder"])
        reviews.setdefault(r["slot"], []).append(
            (r["batch"], pd.concat(per_file.values(), ignore_index=True)))
    long, summary = merge_reviews(key, reviews)
    assert summary["A"]["labelled"] == summary["B"]["labelled"] == 240
    assert len(long) == 480


def test_board_voids_an_invented_id_flags_a_missing_sheet_and_plans_redos(tmp_path, monkeypatch):
    man, sessions, key = _practice_board(tmp_path, monkeypatch)
    a1, b2 = man["batches"][0], [b for b in man["batches"] if b["slot"] == "B"][1]
    f = ops.batch_folder("practice", a1) / "sheet001.csv"
    df = pd.read_csv(f, dtype={"tile_id": str})
    df.loc[0, "tile_id"] = "ZZZZZZ"  # invented: on no sheet, one slip from nothing
    df.to_csv(f, index=False)
    (ops.batch_folder("practice", b2) / "sheet010.csv").unlink()

    report = ops.board(man, sessions, key)
    status = {r["batch"]: r["status"] for r in report["batches"]}
    assert status[a1["batch"]] == "void" and status[b2["batch"]] == "incomplete"
    assert report["summary"]["sheets_done_both_slots"] == 5
    assert report["merge_reviews"] is None

    redos = ops.add_redos(man, report)
    assert {r["redo_of"] for r in redos} == {a1["batch"], b2["batch"]}
    models = {r["redo_of"]: r["model"] for r in redos}
    assert models[a1["batch"]] == "anthropic/claude-sonnet-5-6"  # void -> replacement model
    assert models[b2["batch"]] == "muse-code/muse-ember-1.1"    # unfinished -> its own model again
    assert {r["agent"] for r in redos}.isdisjoint({b["agent"] for b in man["batches"] if b not in redos})
    after = ops.board(man, sessions, key)
    assert {r["batch"]: r["status"] for r in after["batches"]}[a1["batch"]] == "superseded"


def test_redo_never_puts_the_same_model_in_both_slots(tmp_path, monkeypatch):
    monkeypatch.setattr(ops, "OPS_ROOT", tmp_path / "review_ops")
    key = pd.read_csv(REVIEWS / "key_round1.csv", dtype={"blind_id": str})
    key = key[key["sheet"].isin(ops.sheet_names(5))].reset_index(drop=True)
    man = ops.plan_batches("practice", ops.sheet_names(5), 16, models={"A": ops.REDO_MODEL})
    sessions = tmp_path / "sessions"
    sessions.mkdir()
    for b, table in zip(man["batches"], ["practice_r1.csv", "practice_r3.csv"]):
        folder = ops.batch_folder("practice", b)
        folder.mkdir(parents=True)
        rows = _reviewer_rows(table, key)
        calls = [("read", RUBRIC)]
        for sheet in b["sheets"]:
            stem = sheet.replace(".png", "")
            part = rows.loc[key.loc[key["sheet"] == sheet, "blind_id"]].reset_index(drop=True)
            if b["slot"] == "B" and sheet == "sheet001.png":
                part.loc[0, "tile_id"] = "ZZZZZZ"  # slot B goes void
            part.to_csv(folder / f"{stem}.csv", index=False)
            calls += _sheet_calls(stem)
        _session(sessions / f"{b['agent']}.jsonl", b["agent"], b["model"], calls)
        b["launched"] = True

    report = ops.board(man, sessions, key)
    assert {r["slot"]: r["status"] for r in report["batches"]} == {"A": "done", "B": "void"}
    # The void batch would normally be redone by anthropic/claude-sonnet-5-6, but slot A already
    # ran that model on these sheets, so the redo falls back to slot B's own model.
    assert [r["model"] for r in ops.add_redos(man, report)] == ["muse-code/muse-ember-1.1"]
    with pytest.raises(ValueError, match="same model in both slots"):
        ops.add_redos(man, report, model="anthropic/claude-sonnet-5-6")


def test_board_marks_rows_without_a_session_file_as_unchecked(tmp_path, monkeypatch):
    man, sessions, key = _practice_board(tmp_path, monkeypatch)
    (sessions / f"{man['batches'][0]['agent']}.jsonl").unlink()
    report = ops.board(man, sessions, key)
    first = report["batches"][0]
    assert first["status"] == "unchecked" and first["models_used"] == {}

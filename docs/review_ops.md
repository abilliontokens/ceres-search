# Review operations: running the blind sheet review (Phase 7)

Every contact sheet is labelled twice, once per reviewer slot. Slot A runs on
`css/claude-opus-5-5` (omp agent type `task`), slot B on `muse-code/muse-ember-1.1` (agent
type `sonic`); a void batch is redone on `anthropic/claude-sonnet-5-6` (agent type
`reviewer`), which is also the adjudicator's model (`preregistration.md` 6.5). No sheet may
have the same model in both slots. A structure candidate needs both slots to say
`artificial-looking`, so the sheet review itself needs no adjudicator.

Sheet counts from `sheets.py plan` (`preregistration.md`, opening notes): Ahuna box 118
sheets of 8 tiles (two panels), Ahuna region 214 sheets of 16 tiles, Occator box 58 sheets
of 8 tiles. At most 5 sheets per agent launch (5 images per sheet: the sheet and its four
quarters, so at most 25 images per launch):

| Set | Sheets | Tiles per sheet | Batches per slot | Launches, both slots |
|---|---|---|---|---|
| Ahuna box | 118 | 8 | 24 | 48 |
| Ahuna region | 214 | 16 | 43 | 86 |
| Occator box | 58 | 8 | 12 | 24 |
| Total | 390 | | 79 | 158, plus redos |

Why the care: the end-to-end dry run needed 15 launches, 4 killed batches and 1 void batch
for 20 sheets (`results/practice/dryrun.json`, key `glitches`). Batches of 12 sheets made a
provider drop images and the reviewer then wrote rows for pictures it had not seen; one
reviewer fell back to another model without saying so; one invented ID in 160 rows voided a
whole reviewer's 20 sheets because one merge folder then held many launches. So: one launch
is one batch in its own folder, and the model that really ran each batch is read from that
agent's session file before any row is merged. All of this is `src/review_ops.py`; the
reviewer still sees only the sheets and `docs/review_rubric.md`.

## One set, step by step

Run the sets one at a time (Ahuna box first). Everything below is after the freeze tag
`prereg-freeze-v1`; before it, only practice sets may be built. Python runs on the server
(`ubuntu-shared:~/et-study/ceres-search`, `.venv/bin/python`); the reviewers run on the PC.

1. **Build the sheets** (server):
   `python src/sheets.py review --area ahuna --open-main`
   This writes `review/sheets/ahuna/` and the key `data/review_keys/ahuna.csv`. The key stays
   on the server; never copy it next to the sheets or into a reviewer's reach.
2. **Plan the batches** (server):
   `python src/review_ops.py plan --set ahuna --sheet-dir review/sheets/ahuna --per-sheet 8`
   (region: `--per-sheet 16`.) This writes `data/review_ops/ahuna/manifest.json`: for each
   slot the same chunks of at most 5 sheets, one batch per launch, with a batch id
   (`ahuna-A007`), an agent name (`RevAhunaA007`), the model and agent type, and its own
   output folder `data/review_ops/ahuna/batches/ahuna-A007`.
3. **Copy the images to the PC** so the reviewers can open them with the read tool:
   `scp -r ubuntu-shared:~/et-study/ceres-search/review/sheets/ahuna C:/ET_Study/ceres-search/review/sheets/`
4. **Print one launch wave** (server):
   `python src/review_ops.py launch --set ahuna --wave 4 --out data/review_ops/ahuna/wave.json`
   then copy `wave.json` to the PC. It holds one `task` tool call: a shared contract (only
   the rubric and the sheet images; at most one sheet's five images open before that sheet's
   CSV; never a row for an ID not seen) plus one task per batch, naming its sheets and its
   own output folder. `launch` marks those batches as launched, so run it once per wave.
   Waves of 4 launches worked in the dry run; a wave never mixes agent types, because the
   read-only `reviewer` type gets a different output rule (its CSVs come back in its reply).
5. **Run the wave** with the `task` tool on the PC, exactly as printed, and let it finish.
   Do not relaunch a batch under the same agent name: a stuck or killed batch is a redo
   (step 8), which gets a fresh agent name.
6. **Bring the evidence back** (PC to server): the batch folders the agents wrote, and each
   agent's session file. The session file of a reviewer named `RevAhunaA007` is
   `RevAhunaA007.jsonl` (a grandchild keeps its full dotted name, e.g.
   `DryRun.ReviewA7.jsonl`) somewhere under `C:/Users/james/.omp/agent/sessions/`. Find the
   file whose name ends with the agent name and `.jsonl`, then:
   `scp -r C:/ET_Study/ceres-search/data/review_ops/ahuna/batches ubuntu-shared:~/et-study/ceres-search/data/review_ops/ahuna/`
   `scp <session files> ubuntu-shared:~/et-study/ceres-search/data/review_ops/ahuna/sessions/`
   Keep one session file per agent name in `sessions/`; the board refuses two. A
   `<name>.jsonl.tombstone` left by a killed run is ignored when a live file of that name
   exists, but there should never be one: killed batches are redone under new names.
   For a `reviewer`-type batch (no write tool) there is no folder on the PC; write its CSVs
   from the session file instead (server):
   `python src/review_ops.py save-reply --set ahuna --batch ahuna-A007-r1`
7. **Read the board** (server):
   `python src/review_ops.py board --set ahuna --key data/review_keys/ahuna.csv`
   It prints the state of every batch, the sheets done per slot, any slot-model conflicts,
   and writes `data/review_ops/ahuna/board.json` plus `models.csv` (reviewer, sheet, model,
   agent: who labelled each accepted sheet). States:
   - `pending` / `launched`: not run yet, or run but nothing copied back yet.
   - `unchecked`: CSVs are in, but no session file, so the model is unproved. Copy it over.
   - `done`: session check clean, and every printed ID of its sheets labelled exactly once.
   - `incomplete`: the run ended early (a sheet's CSV or some IDs are missing).
   - `void`: an invented or repeated ID (after the same one-slip repair the merge uses).
     Only this batch is lost; the slot's other batches stand.
   - `redo`: the session check failed (see below).
   - `superseded`: a redo batch has replaced it.
8. **Plan the redos** (server):
   `python src/review_ops.py redo --set ahuna --key data/review_keys/ahuna.csv`
   A void batch is redone on `anthropic/claude-sonnet-5-6`; any other redo runs on the model
   named for its slot (the point is that model did not run, or did not finish). `--model`
   forces a model. A redo that would give a sheet the same model in both slots falls back
   to the slot's own model, or is refused if the clash comes from `--model`. Then back to
   step 4: `launch` picks up the new batches first (they carry `-r1`, `-r2`, ... ids and
   matching agent names).
9. **Merge when the board says every sheet is done in both slots with no conflict.** The
   board prints the exact command, in this shape (server):
   `python src/sheets.py merge --key data/review_keys/ahuna.csv --reviews A=.../batches/ahuna-A001+...,B=...`
   The merge re-checks every batch (at most 5 sheets per folder, no invented IDs, every
   printed ID once) and writes the fake recall and the limits to `results/review/`.
   `data/review_ops/ahuna/models.csv` is the record of which model labelled which sheet;
   copy it beside the merge output when the results are committed.

## What the session check proves, and what it cannot

`python src/review_ops.py check-session <file>.jsonl --expect <model>` reads one session
file and reports the models set for the agent, the models that actually wrote replies,
request errors, tool calls, images opened, and flags. Any flag sends the batch back:

| Flag | Meaning |
|---|---|
| `fallback` | a `model_change` record with role `fallback`: the harness switched model mid-run |
| `wrong_model` | a reply was written by a model other than the one named for the slot |
| `no_reply` / `no_final_reply` | the agent never answered, or never finished normally |
| `image_notice` | an "[n image(s) omitted: ...]" notice appears in text given to the reviewer |
| `image_self_report` | the reviewer's own text says images were omitted |
| `rule_breach` | a CSV written before its sheet's five images were opened; more than one sheet's images open before a write; a file opened or written that is not the rubric, a sheet image or a sheet CSV |
| `not_ended` | no `session_exit`: still running, or killed |

One limit to keep in mind: a dropped image is **not** written into the session file. omp
replaces an over-budget image only in the request it sends the provider
(`provider-image-budget.ts`: the text `[image omitted: provider image limit]` or `[n images
omitted: provider image limit]`); the stored tool result still holds the image, and no
`inputTransformations` entry records the drop (the dry-run files list only dropped thinking
blocks there). The notice therefore reaches the session file only when the reviewer quotes it in
its own thinking or text, and that is where the checker looks (`image_notice`), together with
the reviewer saying in its own words that images were missing (`image_self_report`) and the
calls breaking the one-sheet-at-a-time rule (`rule_breach`). The real guard is the batch size:
at most 5 sheets, 5 images at a time, which is the size at which the dry run's clean reviewers
(for example the claude-sonnet-5-6 runs) saw every image. The checker is tested against four
trimmed dry-run session files in `tests/fixtures/` (image data, signatures and long tool output
cut; every record the checker reads kept):

| Fixture | What happened in the dry run | Flags raised |
|---|---|---|
| ReviewA7 | silently fell back from claude-opus-5-5 to muse-ember-1.1 after ECONNRESET | `fallback`, `wrong_model` |
| ReviewA2 | 10-sheet batch; images dropped, reviewer quoted `[1 image omitted: provider image limit]`, up to 35 images open before a write, aborted | `image_notice`, `image_self_report`, `rule_breach`, `no_final_reply` |
| ReviewA3 | images omitted, reviewer noticed and restarted sheets | `image_self_report` |
| ReviewS3 | clean claude-sonnet-5-6 `reviewer` run, CSVs in its reply | none (passes) |

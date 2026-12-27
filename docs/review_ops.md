# Review operations: running the blind sheet review (Phase 7)

Every contact sheet is labelled twice, once per reviewer slot. Slot A runs on
`css/claude-opus-5-5` (omp agent type `task`), slot B on `muse-code/muse-ember-1.1` (agent
type `sonic`); a void batch is redone on `anthropic/claude-sonnet-5-6` (agent type
`reviewer`), which is also the adjudicator's model (`preregistration.md` 6.5). No sheet may
have the same model in both slots. A structure candidate needs both slots to say
`artificial-looking`, so the sheet review itself needs no adjudicator.

Sheet counts from `sheets.py plan` (`preregistration.md`, opening notes): Ahuna box 118
sheets of 8 tiles (two panels), Ahuna region 214 sheets of 16 tiles, Occator box 58 sheets
of 8 tiles. A launch opens no more images than omp lets the model keep in one request (next
section): five sheets and their quarters per launch on both slots (each slot is chunked by
its own model's K, which is 30 for both):

| Set | Sheets | Tiles per sheet | Launches, slot A | Launches, slot B | Launches, both slots |
|---|---|---|---|---|---|
| Ahuna box | 118 | 8 | 24 | 24 | 48 |
| Ahuna region | 214 | 16 | 43 | 43 | 86 |
| Occator box | 58 | 8 | 12 | 12 | 24 |
| Total | 390 | | 79 | 79 | 158, plus redos |

Why the care: the end-to-end dry run needed 15 launches, 4 killed batches and 1 void batch
for 20 sheets (`results/practice/dryrun.json`, key `glitches`). Batches of several sheets
made omp drop images and the reviewer then wrote rows for pictures it had not seen; one
reviewer fell back to another model without saying so; one invented ID in 160 rows voided a
whole reviewer's 20 sheets because one merge folder then held many launches. So: one launch
is one batch in its own folder, within the image budget, and the model that really ran each
batch is read from that agent's session file before any row is merged. All of this is
`src/review_ops.py`; the reviewer still sees only the sheets and `docs/review_rubric.md`.

## Image budget: K and M

omp, not the provider, decides how many images a request carries. Read on 2026-12-26 from
the installed omp 19.8.14 (`C:/Users/james/AppData/Local/Tern/omp/bin/omp.exe`, first on
PATH; the bundled `packages/coding-agent/src/session/provider-image-budget.ts`): before every
request omp counts the images in every user, developer and tool-result message of the whole
conversation, and if the count is over the model's budget it replaces the oldest with
`[image omitted: provider image limit]` until it fits (dropping in steps of 25% of the
budget); at or under the budget (`if (u <= a) return o;`) nothing is touched. The budget is
`imageCountBudget` of the model in `~/.omp/agent/models.yml`, else the provider's catalog
rule `image-count-budget`, else a floor of **5** (`var Ee = 5` in the binary;
`DEFAULT_PROVIDER_IMAGE_BUDGET = 5` in `packages/snapcompact/src/snapcompact.ts`). The older
npm copy (`~/.bun/install/global/node_modules/@oh-my-pi`, 18.8.7) has the same floor:
`snapcompact/src/snapcompact.ts` lines 543-556 and `pi-coding-agent/src/session/provider-image-budget.ts`
line 136 (`totalImages - providerImageBudget(model.provider)`).

| Model | Budget (images per request) | Why | K (image reads per launch) | Sheets per launch | M (sheets with quarters) |
|---|---|---|---|---|---|
| `css/claude-opus-5-5` (slot A) | 64 | `imageCountBudget: 64` in `~/.omp/agent/models.yml`, set 2026-12-26 from the probe below | 30 | 5 | 5 |
| `muse-code/muse-ember-1.1` (slot B) | 32 | `imageCountBudget: 32` under `muse-code.modelOverrides` in `~/.omp/agent/models.yml`, set 2026-12-26 from the probe below | 30 | 5 | 5 |
| `anthropic/claude-sonnet-5-6` (redo, adjudicator) | 90 (600 on the official endpoint) | anthropic rule `image-count-budget 90` | 30 | 5 | 5 |

There is also a byte budget, but only on official endpoints (Anthropic: 120,000,000 base64
characters), far above a review launch. Rules (`max_image_reads`, `sheets_per_launch`,
`quarter_sheets` in `src/review_ops.py`):
- K = min(budget, 5 sheets x 5 images + 5 re-opens): never above the budget, so omp never has
  an image to drop. Both slots and the redo model get K = 30: five full sheets plus five
  re-opens. A model with no known budget (omp's floor 5) would get K = 5: one sheet and its
  four quarters, nothing to spare for a re-open.
- A launch holds as many sheets as fit with all their quarters inside K, chunked per slot by
  that slot's model: five sheets for A and B (the last chunks hold four when the count does
  not divide by five).
- M = how many of the launch's sheets may have their quarters opened within K.
- Both numbers are written into every reviewer's task as a hard rule ("Hard image cap for
  this launch: K = 30 image reads in total (re-opens included); M = 5 ..."), and the session
  check counts the images actually given and flags a launch over K (`too_many_images`).

Both slot budgets are the user's `~/.omp/agent/models.yml` (the model entry wins over the
catalog; muse-code is a built-in provider, so its entry is a `modelOverrides` entry with no
baseUrl or key). Backups: `models.yml.bak-20261226` (before css) and
`models.yml.bak-20261226-muse` (before muse-code). If either changes, change `IMAGE_BUDGETS`
in `src/review_ops.py` to match before planning. omp resolves them: `omp --mode rpc --model
<model>`, commands `get_state` and `get_available_models`, report `imageCountBudget: 64` for
css/claude-opus-5-5 and `imageCountBudget: 32` for muse-code/muse-ember-1.1.

### Gateway image probe (2026-12-26)

Throwaway requests sent straight to each provider endpoint, not through omp: N different
64 x 64 random-noise PNGs plus the prompt "How many images are attached to this message?
Reply with only the number.", N stepped 5, 10, 20, 40, 80, 120, stopping at the first error
or wrong count. Input tokens grew by about 12 (css) and 11 (muse-code) per image at every N,
so every image sent was delivered; the wrong counts are the model's own miscounts.

| Model (wire) | N = 5 | 10 | 20 | 40 | 80 | 120 | Largest N with a right count | Budget set |
|---|---|---|---|---|---|---|---|---|
| `css/claude-opus-5-5` (anthropic-messages, the css gateway) | 5 | 10 | 20 | 40 | 80 | 118 | 80 | 64 (80 less 20%) |
| `muse-code/muse-ember-1.1` (openai-responses, api.meta.ai) | 5 | 10 | 20 | 40 | 83 | not sent | 40 | 32 (40 less 20%; approved and set later on 2026-12-26) |

Cells are the counts the model replied.

Every request returned HTTP 200. On css the first N = 80 try with `max_tokens` 64 came back
with no text (the gateway's adaptive thinking used the whole allowance); the ladder was rerun
from N = 5 with `max_tokens` 4096 and is the row above.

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
   slot its own chunks of sheets sized by its K (five sheets for slots A and B), one batch per
   launch, with a batch id (`ahuna-A007`), an agent name (`RevAhunaA007`), the model and agent
   type, its K (`max_image_reads`) and M (`quarter_sheets`), and its own output folder
   `data/review_ops/ahuna/batches/ahuna-A007`.
3. **Copy the images to the PC** so the reviewers can open them with the read tool:
   `scp -r ubuntu-shared:~/et-study/ceres-search/review/sheets/ahuna C:/ET_Study/ceres-search/review/sheets/`
4. **Print one launch wave** (server):
   `python src/review_ops.py launch --set ahuna --wave 4 --out data/review_ops/ahuna/wave.json`
   then copy `wave.json` to the PC. It holds one `task` tool call: a shared contract (only
   the rubric and the sheet images; the hard image cap; at most one sheet's five images open
   before that sheet's CSV; never a row for an ID not seen) plus one task per batch, naming
   its sheet, its K and M, and its own output folder. `launch` marks those batches as
   launched, so run it once per wave. Waves of 4 launches worked in the dry run; a wave never
   mixes agent types, because the read-only `reviewer` type gets a different output rule (its
   CSVs come back in its reply).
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

## Running the reviewers on the server (used from 2026-12-26 23:40)

The PC ran out of memory during the region set (another job) and could not start agents, so
the rest of the region set and the whole Occator set ran on the server. Same contract text,
same models and image budgets; the checker and the board are unchanged.

- **omp:** a private omp 19.8.14 in `~/omp-ceres/bin/omp` (the system `/usr/local/bin/omp`
  is left alone), agent dir `~/omp-ceres/agent` with the PC's `config.yml` and `models.yml`
  (the image budgets) and the PC's credentials (`omp auth export | omp auth import -`).
- **Nothing but the contract reaches a reviewer:** `~/omp-ceres/review-overlay.yml` turns off
  the advisor, memory, autolearn, TTSR, hindsight and goal. A top-level `omp -p` run otherwise
  gets the advisor, which injects other models' comments into the session. PC subagents never
  get it. The first server runs (23:40-23:52) had it on. Every batch from them either failed
  its check or is listed in `data/review_ops/<set>/rejected.txt` and was redone.
- **One wave:** `bash ops/server_review.sh data/review_ops/<set>/<wave>.json [parallel]` gives
  each batch the wave's contract and task on stdin to `omp -p` on its slot's model (`task` →
  css Opus, `sonic` → Muse Ember, both with read and write; `reviewer` → Sonnet 5.6, read
  only). It runs from `ops/pcroot`, where `C:/ET_Study/ceres-search` is a symlink to the
  clone, so the task's PC paths resolve and the checker's path matching (rubric, batch folder)
  works as for PC runs. It keeps the session as `sessions/<agent>.jsonl`.
- **A whole set:** `bash ops/review_cycle.sh <set> [rounds]` loops board → redo → launch →
  run → `save-reply` until the board prints its merge line. Slot A redos run on Sonnet 5.6 by
  operator order; slot B redos run on their own model (a void one on the replacement model).
  It skips CSV rebuilds for batches in `rejected.txt`. When the same batch kept failing on
  Muse, the operator forced a model that differs from the other slot's model for those
  sheets (`redo --model`); the merge notes in `results/review/` list these cases.
- **Rejecting a batch:** move its folder to `batches_rejected/` and add a `batch reason` line
  to `rejected.txt`. The board then reads it as `incomplete`, and `redo` picks it up.
- **Board crash on a CSV:** an unquoted comma in a class or note breaks the board's CSV
  reader. Reject that batch the same way.

## What the session check proves, and what it cannot

`python src/review_ops.py check-session <file>.jsonl --expect <model>` reads one session
file and reports the models set for the agent, the models that actually wrote replies,
request errors, tool calls, images opened, images given against K, and flags. Any flag sends
the batch back:

| Flag | Meaning |
|---|---|
| `fallback` | a `model_change` record with role `fallback`: the harness switched model mid-run |
| `wrong_model` | a reply was written by a model other than the one named for the slot |
| `no_reply` / `no_final_reply` | the agent never answered, or never finished normally |
| `too_many_images` | more image blocks in the user and tool-result messages than K of the expected model (without `--expect`, of the model the session was started on): past the budget omp dropped images, whether or not anyone noticed |
| `image_notice` | an "[n image(s) omitted: ...]" notice appears in text given to the reviewer |
| `image_self_report` | the reviewer's own text says images were omitted |
| `rule_breach` | a CSV written before its sheet's five images were opened; more than one sheet's images open before a write; a file opened or written that is not the rubric, a sheet image or a sheet CSV |
| `not_ended` | no `session_exit`: still running, or killed |

A dropped image is **not** written into the session file. omp replaces an over-budget image
only in the request it sends the provider (`provider-image-budget.ts`: the text `[image
omitted: provider image limit]`); the stored tool result still holds the image, and no
`inputTransformations` entry records the drop (the dry-run files list only dropped thinking
blocks there). So prevention comes first (K in the task text), and the count of image tool
results is the proof: a session at or under K cannot have lost an image to the budget. The
notice itself reaches the session file only when the reviewer quotes it in its own thinking
or text (`image_notice`), together with the reviewer saying in its own words that images were
missing (`image_self_report`) and the calls breaking the one-sheet-at-a-time rule
(`rule_breach`). The checker is tested against four trimmed dry-run session files in
`tests/fixtures/` (image data, signatures and long tool output cut; every record the checker
reads kept, image blocks included):

| Fixture | What happened in the dry run (budget then 5) | Images given (K now) | Flags raised now |
|---|---|---|---|
| ReviewA7 | silently fell back from claude-opus-5-5 to muse-ember-1.1 after ECONNRESET | 15 (30) | `fallback`, `wrong_model` |
| ReviewA2 | 10-sheet batch; images dropped, reviewer quoted `[1 image omitted: provider image limit]`, up to 35 images open before a write, aborted | 237 (30) | `too_many_images`, `image_notice`, `image_self_report`, `rule_breach`, `no_final_reply` |
| ReviewA3 | images omitted, reviewer noticed and restarted sheets | 52 (30) | `too_many_images`, `image_self_report` |
| ReviewS3 | clean claude-sonnet-5-6 `reviewer` run, 3 sheets, CSVs in its reply | 15 (30) | none (passes) |

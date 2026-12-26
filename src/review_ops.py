"""Blind-review operations (plan Phase 7): reviewer batches, session checks, status board.

The review sets hold about 390 contact sheets (Ahuna box 118, Ahuna region 214, Occator box
58 sheets; `sheets.py plan`), each labelled twice, once per reviewer slot. The Phase 3 dry run
showed four ways this goes wrong (`results/practice/dryrun.json`, key "glitches"):

- every agent launch on slot A or B that opened more than 5 images had images dropped: omp
  then sent at most 5 images per request to these two models (see "Image budget" below), kept
  the newest 5 and replaced older ones, and reviewers then wrote rows for pictures they could
  no longer see;
- a reviewer silently fell back to another model, so sheets were labelled by a model nobody
  named for that slot (and possibly by the same model in both slots);
- one invented ID voided every sheet of a reviewer, because one merge folder then held many
  launches;
- 20 sheets took 15 agent launches, 4 killed batches and 1 void batch.

So every agent launch is one batch in its own merge folder, holding no more images than the
model's per-request budget lets it keep, and the model that actually ran it is read from the
agent's session file before its rows are merged. The operator steps are in `docs/review_ops.md`.

Image budget (read 2026-12-26 from the installed omp 19.8.14,
`C:/Users/james/AppData/Local/Tern/omp/bin/omp.exe`, first on PATH; source file
`packages/coding-agent/src/session/provider-image-budget.ts`, function
`clampProviderContextImages`): before every request omp counts the images in all user,
developer and tool-result messages of the conversation and, when the count exceeds the model's
budget (`if (u <= a) return o;`), drops the oldest down to it (in steps of 25% of the budget).
The budget is `model.imageCountBudget` from models.yml, else the catalog rule
`image-count-budget` of the provider, else the floor 5 (`var Ee = 5`; source
`packages/snapcompact/src/snapcompact.ts`, `DEFAULT_PROVIDER_IMAGE_BUDGET = 5`). anthropic
gets 90 (600 on the official endpoint). css claude-opus-5-5 gets 64 and muse-code
muse-ember-1.1 gets 32 from `imageCountBudget` in `~/.omp/agent/models.yml`, added 2026-12-26
after probing each gateway (css: 80 images counted right, 120 miscounted; muse-code: 40 right,
80 miscounted; each budget is the largest right N less a 20% margin; `docs/review_ops.md`).
The byte budget applies only to official
endpoints (Anthropic: 120,000,000 base64 characters), far above a review launch. The older
npm install (`~/.bun/install/global/node_modules/@oh-my-pi`, 18.8.7) has the same 5 floor
(snapcompact.ts lines 543-556; provider-image-budget.ts line 136). So a reviewer launch may
read at most K images in total (re-opens included) and open the four quarters of at most M
sheets (`max_image_reads`, `quarter_sheets`); at or under the budget nothing is ever dropped.

Usage (on the server; the PC has no Python, and the reviewers run on the PC):
    python src/review_ops.py plan --set ahuna --sheet-dir review/sheets/ahuna --per-sheet 8
    python src/review_ops.py launch --set ahuna --wave 4      # JSON for one task-tool wave
    python src/review_ops.py check-session DryRun.ReviewA7.jsonl --expect css/claude-opus-5-5
    python src/review_ops.py save-reply --set ahuna --batch ahuna-A007 --session <jsonl>
    python src/review_ops.py board --set ahuna --key data/review_keys/ahuna.csv
    python src/review_ops.py redo --set ahuna --key data/review_keys/ahuna.csv

Session files: an omp `task` child named X leaves `X.jsonl` in
`C:/Users/james/.omp/agent/sessions/**/` (grandchildren keep their full dotted name, e.g.
`DryRun.ReviewA7.jsonl`). A `model_change` record with role "fallback" marks a silent switch of
model; an assistant record's own provider/model fields say who wrote each reply. Provider image
omission is NOT written to the session file: omp replaces an over-budget image only in the
request it sends (the text "[image omitted: provider image limit]"), and no
inputTransformations entry records it. What the file does keep is every image tool result, so
the checker counts them: a launch over K is flagged even when nobody noticed a drop. Beyond that
an omission can be seen only when the model quotes the notice or reports it in its own thinking
or text (dry run ReviewA2, ReviewA3), or when the calls themselves break the review rule (a CSV
written before its images were opened, or images of the next sheet opened before the current
CSV).

Reviewer agents never see the key, so the batch folders live under `data/review_ops/<set>/`
next to the manifest, and the reviewer task text names each batch's own folder.
"""
from __future__ import annotations

import argparse
import json
import math
import re
from collections import Counter
from pathlib import Path

import pandas as pd

from pds import DATA, ROOT
from sheets import MAX_BATCH_SHEETS, fix_ids

OPS_ROOT = DATA / "review_ops"
PC_ROOT = "C:/ET_Study/ceres-search"
SLOTS = ("A", "B")
# Models named in preregistration.md 6.5 (A css/claude-opus-5-5, B muse-code/muse-ember-1.1;
# a void batch is redone by, and adjudication runs on, anthropic/claude-sonnet-5-6).
SLOT_MODELS = {"A": "css/claude-opus-5-5", "B": "muse-code/muse-ember-1.1"}
REDO_MODEL = "anthropic/claude-sonnet-5-6"
# omp agent type that runs on each model (dry-run launches, history://DryRun): task -> css
# claude-opus-?, sonic -> muse-code/muse-ember-1.1, reviewer -> anthropic/claude-sonnet-5-6.
AGENT_TYPES = {"css/claude-opus-5-5": "task", "muse-code/muse-ember-1.1": "sonic",
               "anthropic/claude-sonnet-5-6": "reviewer"}
REPLY_TYPES = {"reviewer"}  # no write tool: their CSV comes back in the final reply
IMAGES_PER_SHEET = 5  # the sheet plus its four quarters
# Most images omp lets one request to the model carry (see "Image budget" in the docstring);
# a model with no budget known here gets omp's floor.
IMAGE_BUDGETS = {"css/claude-opus-5-5": 64, "muse-code/muse-ember-1.1": 32,
                 "anthropic/claude-sonnet-5-6": 90}
OMP_IMAGE_FLOOR = 5
SPARE_READS = 5  # re-opens allowed on top of 5 full sheets, when the budget has room
SOLVER_NOTE = "labelling by a fixed rubric; no design choices"
# Batch states that ask for another launch, and the ones the merge can use.
RELAUNCH = ("redo", "void", "incomplete")
DONE = ("done",)

NOTICE = re.compile(r"\[\d*\s*images? omitted[^\]]*\]", re.I)
NOT_SEEN = re.compile(r"image(s)? (were|was|are|is|got|kept|had been) omitted|omit(?:ted|s)\b", re.I)
NEGATED = re.compile(r"\b(no|none|not|never|n't|if|whether)\b", re.I)
SHEET_PNG = re.compile(r"(sheet\d{3})(?:_q[1-4])?\.png", re.I)
SHEET_CSV = re.compile(r"(sheet\d{3})\.csv$", re.I)
CSV_HEADER = "tile_id,class,confidence,note"


# ---------------------------------------------------------------- batches

def sheet_names(n: int) -> list[str]:
    return [f"sheet{i + 1:03d}.png" for i in range(n)]


def sheet_dir_names(folder) -> list[str]:
    """Sheets in a sheets folder (the quarters _q1.._q4 belong to their sheet)."""
    names = {f"{m.group(1)}.png" for p in Path(folder).glob("sheet*.png") if (m := SHEET_PNG.match(p.name))}
    return sorted(names)


def split_batches(sheets: list[str], max_sheets: int = MAX_BATCH_SHEETS) -> list[list[str]]:
    """Contiguous chunks of at most max_sheets sheets, sizes differing by at most one."""
    n = len(sheets)
    if not n:
        return []
    k = math.ceil(n / max_sheets)
    base, extra = divmod(n, k)
    out, at = [], 0
    for i in range(k):
        m = base + (1 if i < extra else 0)
        out.append(list(sheets[at:at + m]))
        at += m
    return out


def max_image_reads(model: str) -> int:
    """K: image reads one launch on `model` may make in total, re-opens included.

    Never above the model's per-request budget, so omp never has an image to drop; capped at
    5 full sheets plus SPARE_READS re-opens where the budget is larger."""
    return min(IMAGE_BUDGETS.get(model, OMP_IMAGE_FLOOR), MAX_BATCH_SHEETS * IMAGES_PER_SHEET + SPARE_READS)


def sheets_per_launch(model: str) -> int:
    """Most sheets one launch on `model` holds with every sheet's four quarters inside K."""
    return max(1, min(MAX_BATCH_SHEETS, max_image_reads(model) // IMAGES_PER_SHEET))


def quarter_sheets(model: str, n_sheets: int) -> int:
    """M: sheets of an n-sheet launch that may have their four quarters opened within K."""
    return max(0, min(n_sheets, (max_image_reads(model) - n_sheets) // (IMAGES_PER_SHEET - 1)))


def agent_prefix(set_name: str) -> str:
    """Agent names start with Rev<Set>; keep them short, alphabetical and unlike other agents'."""
    return "Rev" + re.sub(r"[^A-Za-z0-9]", "", set_name).title()


def batch_id(set_name: str, slot: str, n: int) -> str:
    return f"{set_name}-{slot}{n:03d}"


def agent_name(set_name: str, slot: str, n: int, retry: int = 0) -> str:
    return f"{agent_prefix(set_name)}{slot}{n:03d}" + (f"r{retry}" if retry else "")


def new_batch(set_name: str, slot: str, n: int, sheets: list[str], model: str,
              retry: int = 0, redo_of: str | None = None) -> dict:
    bid = batch_id(set_name, slot, n) + (f"-r{retry}" if retry else "")
    if len(sheets) > sheets_per_launch(model):
        raise ValueError(f"{bid}: {len(sheets)} sheets is more than one launch on {model} can "
                         f"open with quarters ({sheets_per_launch(model)}; at most "
                         f"{max_image_reads(model)} image reads)")
    return {"batch": bid, "set": set_name, "slot": slot, "sheets": list(sheets),
            "model": model, "agent_type": AGENT_TYPES[model],
            "agent": agent_name(set_name, slot, n, retry), "folder": f"batches/{bid}",
            "max_image_reads": max_image_reads(model),
            "quarter_sheets": quarter_sheets(model, len(sheets)),
            "redo_of": redo_of, "launched": False}


def plan_batches(set_name: str, sheets: list[str], per_sheet: int,
                 models: dict | None = None, pc_root: str = PC_ROOT) -> dict:
    """Deterministic manifest: each slot's sheets in chunks its own model can open, one folder
    per launch.

    A chunk holds as many sheets as the slot's model can open with their quarters within K:
    five for css (budget 64) and muse-code (budget 32) alike, both with K = 30."""
    models = {**SLOT_MODELS, **(models or {})}
    for m in models.values():
        if m not in AGENT_TYPES or m not in IMAGE_BUDGETS:
            raise ValueError(f"no agent type or image budget for model {m}; known: {sorted(AGENT_TYPES)}")
    sizes = {slot: sheets_per_launch(models[slot]) for slot in SLOTS}
    chunks = {slot: split_batches(list(sheets), sizes[slot]) for slot in SLOTS}
    batches = [new_batch(set_name, slot, i + 1, chunk, models[slot])
               for slot in SLOTS for i, chunk in enumerate(chunks[slot])]
    return {"set": set_name, "per_sheet": per_sheet, "pc_root": pc_root,
            "sheet_dir": f"{pc_root}/review/sheets/{set_name}",
            "rubric": f"{pc_root}/docs/review_rubric.md",
            "ops_dir": f"{pc_root}/data/review_ops/{set_name}",
            "sheets": list(sheets),
            "batches_per_slot": {slot: len(c) for slot, c in chunks.items()},
            "max_batch_sheets": sizes, "batches": batches}


def ops_dir(set_name: str) -> Path:
    return OPS_ROOT / set_name


def manifest_path(set_name: str) -> Path:
    return ops_dir(set_name) / "manifest.json"


def load_manifest(set_name: str) -> dict:
    p = manifest_path(set_name)
    if not p.exists():
        raise SystemExit(f"no manifest at {p}; run: python src/review_ops.py plan --set {set_name} ...")
    return json.loads(p.read_text(encoding="utf-8"))


def save_manifest(man: dict) -> Path:
    p = manifest_path(man["set"])
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(man, indent=1), encoding="utf-8")
    return p


def batch_folder(set_name: str, b: dict) -> Path:
    return ops_dir(set_name) / b["folder"]


def pc_batch_folder(man: dict, b: dict) -> str:
    return f"{man['ops_dir']}/{b['folder']}"


# ---------------------------------------------------------------- reviewer task text
#
# Verbatim from the dry-run launches (the `task` calls in DryRun.jsonl, reviewed in
# history://DryRun). Call 2 added the image-limit rule after the first call's reviewers had
# images dropped; call 4 is the same text for the read-only `reviewer` agent type, whose CSV
# comes back in its final reply. This template changes the output folder (each launch now
# writes its own merge folder) and adds the hard cap on image reads per launch (K) and on sheets
# whose quarters may be opened (M), stated with numbers in each task.

GOAL = ("You are an independent image reviewer. You label surface image tiles on contact sheets, "
        "following a written rubric. You work alone and see only the rubric and the sheet images.")

IMAGE_CAP = ("- Hard image cap: your task states K, the most images you may open in this whole "
             "launch (every read of a sheet or a quarter counts, re-opens included), and M, the "
             "most sheets whose four quarters you may open. Never go over either; count your "
             "image reads as you go. If you reach K before a sheet is done, stop, give no rows "
             "for that sheet, and report it.")


def context_text(man: dict, reply: bool) -> str:
    lines = [
        "# Goal",
        GOAL,
        "",
        "# Contract",
        f"- Read ONLY these: the rubric `{man['rubric']}`, and the sheet images named in your task "
        f"(each `sheetNNN.png` plus its four quarters `sheetNNN_q1.png` .. `sheetNNN_q4.png` in "
        f"`{man['sheet_dir']}/`). Open them with the read tool (it shows images).",
    ]
    if reply:
        lines += [
            "- Do not read, list or search any other file, folder, URL, agent, transcript, history "
            "or message. Do not use bash, ssh, git, web search or any other tool besides read. "
            "Do not message other agents.",
            IMAGE_CAP,
            "- Image limit: open at most the five images of ONE sheet before writing down that "
            "sheet's labels, and never open images of the next sheet before the current sheet's "
            "labels are written in your notes. If a read result says an image was omitted or you "
            "cannot actually see it, do not label from memory or guess: re-open that one image "
            "alone if K allows; otherwise, or if it still does not show, give no rows for that "
            "sheet and report it.",
            "- Work on one sheet at a time, in order: open the sheet, then its four quarters (for "
            "at most M sheets), label every ID on it as the rubric says, then go to the next sheet.",
            f"- You cannot write files. Your final reply IS the output: for each sheet a line "
            f"`=== sheetNNN.csv` followed by the CSV, header `{CSV_HEADER}`, one row per ID printed "
            f"on that sheet ({man['per_sheet']} IDs per sheet), IDs copied exactly from the image. "
            "Never write a row for an ID you have not seen. After the CSVs, list any ID or image "
            "you could not read.",
        ]
    else:
        lines += [
            "- Do not read, list or search any other file, folder, URL, agent, transcript, history "
            "or message. Do not use bash, ssh, git, eval, web search or subagents. Do not message "
            "other agents.",
            IMAGE_CAP,
            "- Image limit: open at most the five images of ONE sheet before writing that sheet's "
            "CSV, and never open images of the next sheet before the current CSV is written. If a "
            "read result says an image was omitted or you cannot actually see it, do not label from "
            "memory or guess: re-open that one image alone if K allows; otherwise, or if it still "
            "does not show, write nothing for that sheet and report it.",
            "- Work on one sheet at a time, in order: open the sheet, then its four quarters (for "
            "at most M sheets), label every ID on it as the rubric says, write that sheet's CSV "
            "with the write tool, then go to the next sheet.",
            f"- Output: one CSV per sheet, `<your output folder>/sheetNNN.csv`, header "
            f"`{CSV_HEADER}`, one row per ID printed on that sheet ({man['per_sheet']} IDs per "
            "sheet), IDs copied exactly from the image. Never write a row for an ID you have not "
            "seen; if an ID is unreadable, say so in your final reply instead of guessing.",
            "- Final reply: the files you wrote, the number of rows in each, and any ID or image "
            "you could not read.",
        ]
    return "\n".join(lines)


def cap_text(b: dict) -> str:
    """The batch's K and M as the hard rule the reviewer reads."""
    return (f"Hard image cap for this launch: K = {b['max_image_reads']} image reads in total "
            f"(re-opens included); M = {b['quarter_sheets']}: open the four quarters of at most "
            f"{b['quarter_sheets']} sheet(s).")


def task_text(man: dict, b: dict) -> str:
    stems = [s.replace(".png", "") for s in b["sheets"]]
    csvs = ", ".join(f"{s}.csv" for s in stems)
    if b["agent_type"] in REPLY_TYPES:
        words = {1: "One", 2: "Two", 3: "Three", 4: "Four", 5: "Five"}.get(len(stems), str(len(stems)))
        return ("# Target\nSheets " + ", ".join(stems) + ".\n\n"
                "# Change\nFollow the shared contract exactly. " + cap_text(b) + "\n\n"
                f"# Acceptance\n{words} CSV blocks, {man['per_sheet']} rows each.")
    return ("# Target\nSheets " + ", ".join(stems) + " (and their quarters). Output folder: "
            f"{pc_batch_folder(man, b)}\n\n"
            "# Change\nFollow the shared contract exactly: rubric first, then each sheet in order, "
            "one CSV per sheet. " + cap_text(b) + "\n\n"
            f"# Acceptance\n{csvs} in the output folder, {man['per_sheet']} rows each.")


def wave_payload(man: dict, batches: list[dict]) -> dict:
    """One `task` call: a shared contract, then one task per batch. One wave holds one agent type."""
    types = {b["agent_type"] for b in batches}
    if len(types) != 1:
        raise ValueError(f"one wave is one agent type (the contract text differs); got {sorted(types)}")
    reply = batches[0]["agent_type"] in REPLY_TYPES
    return {"context": context_text(man, reply),
            "tasks": [{"name": b["agent"], "agent": b["agent_type"], "solutionSpace": SOLVER_NOTE,
                       "effort": "med", "task": task_text(man, b)} for b in batches]}


def next_wave(man: dict, statuses: dict[str, str] | None, size: int = 4) -> list[dict]:
    """Pending batches not yet launched, in manifest order, all of one agent type."""
    waiting = [b for b in man["batches"] if not b["launched"]
               and (statuses or {}).get(b["batch"], "pending") in ("pending", "launched")]
    if not waiting:
        return []
    kind = waiting[0]["agent_type"]
    return [b for b in waiting if b["agent_type"] == kind][:size]


# ---------------------------------------------------------------- session checks

def model_id(provider, model) -> str:
    if not model:
        return ""
    return model if not provider or str(model).startswith(str(provider) + "/") else f"{provider}/{model}"


def _strings(value):
    """Every string under a parsed session record."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for v in value.values():
            yield from _strings(v)
    elif isinstance(value, list):
        for v in value:
            yield from _strings(v)


def _read_lines(path) -> list[str]:
    p = Path(path)
    return [ln for ln in p.read_text(encoding="utf-8", errors="replace").splitlines() if ln.strip()]


def session_for_agent(agent: str, where) -> Path | None:
    """The session file of one agent: `<agent>.jsonl` or a grandchild `Parent.<agent>.jsonl`."""
    folder = Path(where)
    hits = sorted(p for p in folder.rglob("*.jsonl")
                  if p.name == f"{agent}.jsonl" or p.name.endswith(f".{agent}.jsonl"))
    live = [p for p in hits if not Path(f"{p}.tombstone").exists()]
    pool = live or hits
    if len(pool) > 1:
        raise ValueError(f"{agent}: {len(pool)} session files under {folder} "
                         f"({[str(p) for p in pool]}); keep one per agent")
    return pool[0] if pool else None


def check_session(path, expect: str | None = None, mode: str = "write",
                  rubric: str = "docs/review_rubric.md", max_open: int = IMAGES_PER_SHEET,
                  max_images: int | None = None) -> dict:
    """What an omp reviewer session file proves: its models, image trouble, broken rules.

    `expect` is the model named for the batch's slot. Flags (each one sends the batch back):
    fallback (a model_change with role "fallback"), wrong_model (any reply written by another
    model than `expect`), no_final_reply (the session never answered normally), too_many_images
    (more images given to the reviewer than `max_images`, by default K of `expect` or of the
    model the session was started on: past the provider budget omp drops the oldest images
    without a trace in the file), image_notice (an "[n image(s) omitted: ...]" notice in text
    the reviewer was given), image_self_report (the reviewer's own text says images were
    omitted), rule_breach (a CSV written before its sheet's images were opened, more than one
    sheet's images open before a write, or a file opened or written that is not the rubric, a
    sheet image or a sheet CSV), not_ended (no session_exit: still running or killed).
    """
    p = Path(path)
    lines = _read_lines(p)
    configured: list[dict] = []
    fallbacks: list[dict] = []
    models: Counter = Counter()
    errors: Counter = Counter()
    tools: Counter = Counter()
    final_reply = ""
    notices: Counter = Counter()
    self_reports: list[str] = []
    breaches: list[str] = []
    images_read = 0
    image_paths: Counter = Counter()
    open_since_write, worst_open = 0, 0
    open_images: set[str] = set()
    ended = False
    task_text_seen = ""
    images_given = 0  # image blocks in user, developer and tool-result messages, as omp counts

    def note_omitted(text: str, mine: bool) -> None:
        for m in NOTICE.finditer(text):
            if m.group(0) not in task_text_seen:  # the task text itself quotes the rule
                notices[m.group(0)] += 1
        if mine:
            for m in NOT_SEEN.finditer(text):
                boundary = max(text.rfind(c, 0, m.start()) for c in ".:;\n")
                before = text[max(boundary + 1, m.start() - 40):m.start()]
                if NEGATED.search(before):
                    continue
                self_reports.append(" ".join(text[max(0, m.start() - 90):m.end() + 30].split()))

    for ln in lines:
        try:
            rec = json.loads(ln)
        except json.JSONDecodeError:
            continue
        kind = rec.get("type")
        if kind == "model_change":
            configured.append({"model": rec.get("model"), "role": rec.get("role"),
                               "fallback": bool(rec.get("resolvedModelIsFallback"))})
            fb = rec.get("fallback")
            if rec.get("role") == "fallback" or rec.get("resolvedModelIsFallback") or fb:
                fallbacks.append({"to": rec.get("model"), **(fb or {})})
            continue
        if kind == "custom" and rec.get("customType") == "session_exit":
            ended = True
            continue
        if kind != "message":
            continue
        msg = rec.get("message") or {}
        role = msg.get("role")
        content = msg.get("content")
        if role != "assistant" and isinstance(content, list):
            images_given += sum(1 for part in content if isinstance(part, dict) and part.get("type") == "image")
        if role == "user":
            task_text_seen = "\n".join(_strings(content))
            continue
        if role == "assistant":
            mid = model_id(msg.get("provider"), msg.get("model"))
            if msg.get("stopReason") == "error":
                errors[msg.get("errorMessage") or "request error"] += 1
            elif mid:
                models[mid] += 1
            if not isinstance(content, list):
                continue
            for part in content:
                if not isinstance(part, dict):
                    continue
                if part.get("type") in ("thinking", "text"):
                    text = part.get("thinking") or part.get("text") or ""
                    note_omitted(text, mine=True)
                    if msg.get("stopReason") == "stop" and part.get("type") == "text":
                        final_reply = text
                elif part.get("type") == "toolCall":
                    name = part.get("name") or ""
                    args = part.get("arguments") or {}
                    tools[name] += 1
                    arg_path = args.get("path") or ""
                    if name == "read":
                        m = SHEET_PNG.search(arg_path)
                        if m:
                            images_read += 1
                            image_paths[arg_path] += 1
                            open_since_write += 1
                            open_images.add(arg_path)
                            worst_open = max(worst_open, open_since_write)
                            if mode == "write" and open_since_write > max_open:
                                breaches.append(f"{open_since_write} images open before a CSV write "
                                                f"(at most {max_open})")
                        elif not arg_path.replace("\\", "/").endswith(rubric.replace("\\", "/")):
                            breaches.append(f"opened something else: {arg_path}")
                    elif name in ("write", "edit"):
                        target = arg_path or args.get("input") or ""
                        m = SHEET_CSV.search(target)
                        if not m and target:
                            breaches.append(f"wrote something else: {target[:80]}")
                        if m and name == "write":
                            want_open = {q for q in open_images if SHEET_PNG.search(q)
                                         and SHEET_PNG.search(q).group(1).lower() == m.group(1).lower()}
                            if len(want_open) < max_open:
                                breaches.append(f"{m.group(1)}.csv written with only "
                                                f"{len(want_open)} of its {max_open} images opened")
                            open_since_write = 0
                            open_images = set()
            continue
        # tool results and anything else given to the reviewer
        for text in _strings(content):
            note_omitted(text, mine=False)

    other_tools = {t: n for t, n in tools.items() if t not in ("read", "write", "edit")}
    set_for = [c["model"] for c in configured if (c.get("role") or "").startswith("subagent:")]
    if max_images is None:
        started = expect or next(iter(set_for), None) or next((c["model"] for c in configured), None)
        max_images = max_image_reads(started) if started else OMP_IMAGE_FLOOR
    flags = []
    if fallbacks:
        flags.append("fallback")
    if expect:
        extra = [m for m in models if m != expect]
        if extra or any(set_for) and set_for[0] != expect:
            flags.append("wrong_model")
    if not models:
        flags.append("no_reply")
    if not final_reply:
        flags.append("no_final_reply")
    if images_given > max_images:
        flags.append("too_many_images")
    if notices:
        flags.append("image_notice")
    if self_reports:
        flags.append("image_self_report")
    if breaches or other_tools:
        flags.append("rule_breach")
    if not ended:
        flags.append("not_ended")
    return {"session": str(p), "agent": p.stem, "expect": expect,
            "configured_models": configured, "fallbacks": fallbacks,
            "models_used": dict(models), "request_errors": dict(errors),
            "tools": dict(tools), "other_tools": other_tools,
            "images_read": images_read, "images_reread": sorted(s for s, n in image_paths.items() if n > 1),
            "images_given": images_given, "max_images": max_images,
            "worst_open_before_write": worst_open, "image_notices": dict(notices),
            "omission_self_reports": sorted(set(self_reports)),
            "rule_breaches": sorted(set(breaches)), "ended": ended,
            "final_reply": final_reply, "flags": flags, "ok": not flags}


def reply_csvs(final_reply: str) -> dict[str, str]:
    """`=== sheetNNN.csv` blocks of a read-only reviewer's reply -> file name: CSV text."""
    out = {}
    parts = re.split(r"(?m)^=== (sheet\d{3}\.csv)\s*$", final_reply)
    for name, body in zip(parts[1::2], parts[2::2]):
        rows = []
        for line in body.strip("\n").splitlines():
            if line.startswith("```"):
                if rows:
                    break
                continue
            if not line.strip():  # a blank line ends the block
                break
            rows.append(line)
        if rows and rows[0].strip() == CSV_HEADER:
            out[name] = "\n".join(rows) + "\n"
    return out


def save_reply(session, folder) -> list[str]:
    check = check_session(session, mode="reply")
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    written = []
    for name, text in sorted(reply_csvs(check["final_reply"]).items()):
        (folder / name).write_text(text, encoding="utf-8", newline="\n")
        written.append(name)
    return written


# ---------------------------------------------------------------- board

def read_batch_rows(folder) -> tuple[dict[str, pd.DataFrame], list[str]]:
    """CSV files of one merge folder -> (sheet file -> rows), names that are no sheet file."""
    folder = Path(folder)
    out, odd = {}, []
    if folder.is_dir():
        for f in sorted(folder.glob("*.csv")):
            if SHEET_CSV.match(f.name):
                df = pd.read_csv(f, dtype={"tile_id": str})
                df["tile_id"] = df["tile_id"].astype(str).str.strip().str.upper()
                out[f.name] = df
            else:
                odd.append(f.name)
    return out, odd


def check_rows(b: dict, per_file: dict, odd: list[str], key: pd.DataFrame | None,
               per_sheet: int) -> tuple[str, str, dict]:
    """One batch's rows -> (status, reason, repairs). The void rule is sheets.py's."""
    want_files = {s.replace(".png", ".csv") for s in b["sheets"]}
    repair: dict = {}
    sheets = dict(per_file)
    if not sheets and not odd:
        return "pending", "no CSV yet", repair
    if key is not None:
        sheet_of = dict(zip(key["blind_id"].astype(str), key["sheet"]))
        wanted = {i for i, s in sheet_of.items() if s in set(b["sheets"])}
        missing_files, invented, repeated = sorted(want_files - set(sheets)), [], 0
        seen: set[str] = set()
        for fname, df in sorted(sheets.items()):
            ids, fixed = fix_ids(df["tile_id"], wanted)
            repair |= fixed
            invented += sorted(set(ids) - wanted)
            repeated += int(ids.duplicated().sum()) + len(set(ids) & seen)
            seen |= set(ids)
        missing = wanted - seen
        if invented or repeated or odd:
            return ("void", f"{len(invented)} invented IDs {invented[:5]}, {repeated} repeated"
                            + (f", files that are no sheet {odd}" if odd else ""), repair)
        if missing_files or missing:
            return ("incomplete", f"no CSV for {missing_files}; {len(missing)} of {len(wanted)} "
                                  f"IDs still missing", repair)
        return "done", f"all {len(wanted)} IDs, {len(repair)} misread repaired", repair
    for fname, df in sheets.items():
        if len(df) != per_sheet:
            return "incomplete", f"{fname} has {len(df)} rows, want {per_sheet} (no key given)", repair
    if odd:
        return "void", f"files that are no sheet {odd} (no key given)", repair
    missing_files = sorted(want_files - set(sheets))
    if missing_files:
        return "incomplete", f"no CSV for {missing_files} (no key given)", repair
    return "done", f"{len(sheets)} CSVs of {per_sheet} rows (no key: IDs not checked)", repair


def board(man: dict, sessions, key: pd.DataFrame | None = None) -> dict:
    """Status of every batch, the model per sheet, slot conflicts and the merge command."""
    rows = []
    models_by_sheet: dict[str, dict[str, str]] = {}
    superseded_by = {b["redo_of"]: b["batch"] for b in man["batches"] if b.get("redo_of")}
    for b in man["batches"]:
        folder = batch_folder(man["set"], b)
        per_file, odd = read_batch_rows(folder)
        sess = session_for_agent(b["agent"], sessions) if sessions else None
        check = None
        if sess is not None:
            check = check_session(sess, expect=b["model"],
                                  mode="reply" if b["agent_type"] in REPLY_TYPES else "write",
                                  rubric=man["rubric"])
        status, reason, repairs = check_rows(b, per_file, odd, key, man["per_sheet"])
        if sess is None:
            if status == "pending":
                status = "launched" if b["launched"] else "pending"
                reason = "launched, no session file yet" if b["launched"] else "not launched"
            elif b["launched"]:
                status = "unchecked"
                reason = "CSVs are in, but no session file was copied over, so the model is unproved"
        elif not check["ok"]:
            status = "redo"
            reason = "session check: " + ", ".join(check["flags"])
            if check["fallbacks"]:
                reason += f" (fell back to {[f['to'] for f in check['fallbacks']]})"
            if check["omission_self_reports"]:
                reason += f"; reviewer says: {check['omission_self_reports'][0]}"
        elif status == "pending":  # a one-sheet batch whose only CSV never came back
            status, reason = "incomplete", "the session ended cleanly, but no CSV came back"
        if b["batch"] in superseded_by and status in RELAUNCH + ("pending", "launched", "unchecked"):
            status = "superseded"
            reason = f"replaced by {superseded_by[b['batch']]}"
        if status == "done":
            models_by_sheet.update({s: {**models_by_sheet.get(s, {}), b["slot"]: b["model"]}
                                    for s in b["sheets"]})
        rows.append({"batch": b["batch"], "slot": b["slot"], "sheets": b["sheets"],
                     "agent": b["agent"], "agent_type": b["agent_type"], "model_named": b["model"],
                     "folder": b["folder"], "session": str(sess) if sess else "",
                     "models_used": (check or {}).get("models_used", {}),
                     "fallbacks": (check or {}).get("fallbacks", []),
                     "flags": (check or {}).get("flags", []),
                     "images_read": (check or {}).get("images_read"),
                     "images_given": (check or {}).get("images_given"),
                     "ids_repaired": repairs, "status": status, "reason": reason})
    conflicts = [s for s, m in sorted(models_by_sheet.items())
                 if len(m) == 2 and len(set(m.values())) == 1]
    both_slots = [s for s, m in models_by_sheet.items() if len(m) == 2]
    summary = {
        "set": man["set"], "sheets": len(man["sheets"]), "batches": len(rows),
        "launches_made": sum(1 for b in man["batches"] if b["launched"]),
        "batches_by_status": dict(Counter(r["status"] for r in rows)),
        "sheets_done_per_slot": {slot: sum(1 for m in models_by_sheet.values() if slot in m)
                                 for slot in SLOTS},
        "sheets_done_both_slots": len(both_slots), "slot_model_conflicts": conflicts,
        "models_per_sheet": {s: models_by_sheet[s] for s in sorted(models_by_sheet)},
    }
    done_folders = {slot: [r["folder"] for r in rows if r["slot"] == slot and r["status"] == "done"]
                    for slot in SLOTS}
    return {"summary": summary, "batches": rows,
            "merge_reviews": ",".join(f"{slot}=" + "+".join(
                str(ops_dir(man["set"]) / f) for f in done_folders[slot]) for slot in SLOTS)
            if len(both_slots) == len(man["sheets"]) and not conflicts else None}


def models_table(report: dict) -> pd.DataFrame:
    """reviewer,sheet,model,agent for every accepted sheet (the dry run's models.csv shape)."""
    out = []
    for r in report["batches"]:
        if r["status"] != "done":
            continue
        for model in sorted(set(r["models_used"]) or {r["model_named"].split("/", 1)[-1]}):
            for s in r["sheets"]:
                out.append({"reviewer": r["slot"], "sheet": s, "model": model.split("/", 1)[-1],
                            "agent": f"{r['agent']} {r['agent_type']}"})
    return pd.DataFrame(out, columns=["reviewer", "sheet", "model", "agent"]).drop_duplicates()


def add_redos(man: dict, report: dict, model: str | None = None,
              only: list[str] | None = None) -> list[dict]:
    """New batches for everything the board says must run again.

    Model rule: a void batch is redone by the named replacement model, any other redo by the
    model named for its slot (the point of those redos is that the named model did not run, or
    did not finish). `--model` overrides both. No sheet may end with the same model in both
    slots: a redo that would clash with an accepted or already planned run of the other slot
    falls back to the slot's own model, or is refused when the clash comes from `--model`.
    """
    status = {r["batch"]: r["status"] for r in report["batches"]}
    by_batch = {b["batch"]: b for b in man["batches"]}
    used: dict[tuple[str, str], str] = {}
    for r in report["batches"]:
        if r["status"] == "done":
            for s in r["sheets"]:
                used[(r["slot"], s)] = r["model_named"]
    for b in man["batches"]:
        if status.get(b["batch"]) in ("pending", "launched", "unchecked"):
            for s in b["sheets"]:
                used.setdefault((b["slot"], s), b["model"])
    out = []
    for r in report["batches"]:
        if r["status"] not in RELAUNCH or (only and r["batch"] not in only):
            continue
        b = by_batch[r["batch"]]
        root = batch_id(man["set"], b["slot"], _batch_no(b))
        retry = sum(1 for x in man["batches"] if x["batch"] == root or x["batch"].startswith(root + "-r"))
        want_model = model or (REDO_MODEL if r["status"] == "void" else SLOT_MODELS[b["slot"]])
        other = "B" if b["slot"] == "A" else "A"
        clash = [s for s in b["sheets"] if used.get((other, s)) == want_model]
        if clash:
            if model:
                raise ValueError(f"{r['batch']}: redo on {model} would give sheets {clash} the same "
                                 f"model in both slots")
            want_model = SLOT_MODELS[b["slot"]]
            clash = [s for s in b["sheets"] if used.get((other, s)) == want_model]
            if clash:
                raise ValueError(f"{r['batch']}: slot {other} already ran {want_model} on {clash}; "
                                 f"pick a model with --model")
        nb = new_batch(man["set"], b["slot"], _batch_no(b), b["sheets"], want_model,
                       retry=retry, redo_of=b["batch"])
        for s in b["sheets"]:
            used[(b["slot"], s)] = want_model
        man["batches"].append(nb)
        out.append(nb)
    return out


def _batch_no(b: dict) -> int:
    m = re.search(r"[AB](\d{3})", b["batch"])
    return int(m.group(1)) if m else 0


# ---------------------------------------------------------------- command line

def _key(path):
    return pd.read_csv(path, dtype={"blind_id": str}) if path else None


def _print_board(man: dict, report: dict) -> None:
    s = report["summary"]
    print(f"set {s['set']}: {s['sheets']} sheets, {s['batches']} batches, "
          f"{s['launches_made']} launches made")
    print("batch status:", s["batches_by_status"])
    print(f"sheets done: A {s['sheets_done_per_slot']['A']}, B {s['sheets_done_per_slot']['B']}, "
          f"both {s['sheets_done_both_slots']} of {s['sheets']}")
    if s["slot_model_conflicts"]:
        print("same model in both slots:", s["slot_model_conflicts"])
    for r in report["batches"]:
        if r["status"] not in DONE + ("superseded",):
            print(f"  {r['batch']:<22} {r['status']:<11} {r['reason']}")
    if report["merge_reviews"]:
        print("merge:", f"python src/sheets.py merge --key data/review_keys/{s['set']}.csv "
                        f"--reviews {report['merge_reviews']}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["plan", "launch", "board", "redo", "check-session", "save-reply"])
    ap.add_argument("path", nargs="?", type=Path, help="check-session / save-reply: a session file")
    ap.add_argument("--set", help="review set name (ahuna, region, occator, haulani_2panel, ...)")
    ap.add_argument("--sheet-dir", type=Path, help="plan: folder holding the sheet PNGs")
    ap.add_argument("--sheets", type=int, help="plan: number of sheets, when the images are not built yet")
    ap.add_argument("--per-sheet", type=int, help="plan: tiles per sheet (8 two-panel, 16 one-panel)")
    ap.add_argument("--key", type=Path, help="board/redo: the set's key (data/review_keys/<set>.csv)")
    ap.add_argument("--sessions", type=Path, help="folder holding the copied session files")
    ap.add_argument("--wave", type=int, default=4, help="launch: batches per task call")
    ap.add_argument("--batch", action="append", help="launch/redo/save-reply: only these batches")
    ap.add_argument("--model", help="redo: force this model")
    ap.add_argument("--expect", help="check-session: the model named for the slot")
    ap.add_argument("--mode", choices=["write", "reply"], default="write")
    ap.add_argument("--out", type=Path, help="launch: write the task call JSON here")
    a = ap.parse_args()

    if a.cmd == "check-session":
        rep = check_session(a.path, expect=a.expect, mode=a.mode)
        print(json.dumps({k: v for k, v in rep.items() if k != "final_reply"}, indent=1))
        return
    if not a.set:
        raise SystemExit("--set is needed for this command")

    if a.cmd == "plan":
        if a.sheet_dir:
            names = sheet_dir_names(a.sheet_dir)
        elif a.sheets:
            names = sheet_names(a.sheets)
        else:
            raise SystemExit("plan needs --sheet-dir or --sheets N")
        man = plan_batches(a.set, names, a.per_sheet or 8)
        p = save_manifest(man)
        print(f"{a.set}: {len(names)} sheets; batches per slot "
              + ", ".join(f"{s} {man['batches_per_slot'][s]} of at most {man['max_batch_sheets'][s]} sheet(s)"
                          for s in SLOTS)
              + f"; {len(man['batches'])} launches planned -> {p}")
        return

    man = load_manifest(a.set)
    sessions = a.sessions or (ops_dir(a.set) / "sessions")
    if a.cmd == "save-reply":
        b = next((x for x in man["batches"] if x["batch"] == (a.batch or [""])[0]), None)
        if b is None:
            raise SystemExit(f"save-reply needs --batch, one of {[x['batch'] for x in man['batches']]}")
        sess = a.path or session_for_agent(b["agent"], sessions)
        if sess is None:
            raise SystemExit(f"no session file for {b['agent']} under {sessions}")
        print("wrote", save_reply(sess, batch_folder(a.set, b)))
        return

    report = board(man, sessions, _key(a.key))
    if a.cmd == "redo":
        new = add_redos(man, report, model=a.model, only=a.batch)
        save_manifest(man)
        print(f"redos added: {[b['batch'] + ' (' + b['model'] + ')' for b in new]}")
        report = board(man, sessions, _key(a.key))
    if a.cmd in ("board", "redo"):
        out = ops_dir(a.set)
        out.mkdir(parents=True, exist_ok=True)
        (out / "board.json").write_text(json.dumps(report, indent=1, default=str), encoding="utf-8")
        models_table(report).to_csv(out / "models.csv", index=False)
        _print_board(man, report)
        return
    if a.cmd == "launch":
        if a.batch:
            wave = [b for b in man["batches"] if b["batch"] in a.batch]
        else:
            statuses = {r["batch"]: r["status"] for r in report["batches"]}
            wave = next_wave(man, statuses, a.wave)
        if not wave:
            raise SystemExit("nothing to launch: every planned batch is launched already; "
                             "run board and redo first")
        payload = wave_payload(man, wave)
        for b in wave:
            b["launched"] = True
        save_manifest(man)
        text = json.dumps(payload, indent=1)
        if a.out:
            a.out.write_text(text, encoding="utf-8")
            print(f"{len(wave)} batches ({wave[0]['agent_type']}) -> {a.out}: "
                  + ", ".join(b["agent"] for b in wave))
        else:
            print(text)
        return


if __name__ == "__main__":
    main()

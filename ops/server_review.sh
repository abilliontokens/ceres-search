#!/usr/bin/env bash
# Run one review wave (the JSON printed by `review_ops.py launch --out`) on the server with a
# private omp 19.8.14 (~/omp-ceres/bin/omp, agent dir ~/omp-ceres/agent: config.yml, models.yml
# with the image budgets, credentials imported by `omp auth export | omp auth import -`).
# Added 2026-12-26 when the PC ran out of memory and could not start reviewer agents.
#
# Per batch: the wave's shared contract + the batch task, unchanged, sent on stdin to `omp -p`
# on the model named for the batch's agent type. omp runs in ops/pcroot, where the relative
# path C:/ET_Study/ceres-search is a symlink to this clone, so the PC paths in the task text
# (rubric, sheets, batch folders) resolve here and the session check sees the same paths it
# sees for PC runs (it matches the rubric and the batch folder by their PC paths).
# ~/omp-ceres/review-overlay.yml turns off the advisor (it injects other models' reviews into a
# top-level session; PC subagents never get it), memory, autolearn, TTSR, hindsight and goal, so
# nothing but the contract, the rubric and the sheets reaches a reviewer. Runs made before the
# overlay (2026-12-26 23:40-23:52) were rejected or redone.
# task -> css/claude-opus-5-5, sonic -> muse-code/muse-ember-1.1 (both may write their CSVs);
# reviewer -> anthropic/claude-sonnet-5-6 with read only (CSVs come back in the reply; then run
# `review_ops.py save-reply`). The session file is kept as
# data/review_ops/<set>/sessions/<agent>.jsonl, where `board` looks for it.
#
# usage: bash ops/server_review.sh data/review_ops/region/waveS3.json [max_parallel]
set -u
WAVE=$1; PAR=${2:-5}
ROOT=$(cd "$(dirname "$0")/.." && pwd)
cd "$ROOT"
export PI_CODING_AGENT_DIR=$HOME/omp-ceres/agent
OMP=$HOME/omp-ceres/bin/omp
SET=$(basename "$(dirname "$WAVE")")
SESS=data/review_ops/$SET/sessions
RAW=data/review_ops/$SET/sessions_raw
LOG=data/review_ops/$SET/server_logs
mkdir -p "$SESS" "$RAW" "$LOG"
[ -L "$ROOT/ops/pcroot/C:/ET_Study/ceres-search" ] || { mkdir -p "$ROOT/ops/pcroot/C:/ET_Study"; ln -sfn "$ROOT" "$ROOT/ops/pcroot/C:/ET_Study/ceres-search"; }
CTX=$(jq -r .context "$WAVE")
n=$(jq '.tasks | length' "$WAVE")

run_one() {
  local i=$1 name agent model tools dir prompt
  name=$(jq -r ".tasks[$i].name" "$WAVE")
  agent=$(jq -r ".tasks[$i].agent // \"task\"" "$WAVE")
  case "$agent" in
    task) model=css/claude-opus-5-5; tools=read,write ;;
    sonic) model=muse-code/muse-ember-1.1; tools=read,write ;;
    reviewer) model=anthropic/claude-sonnet-5-6; tools=read ;;
    *) echo "$name: unknown agent type $agent" >&2; return 1 ;;
  esac
  if [ -e "$SESS/$name.jsonl" ]; then echo "$name: session exists, refusing to rerun under the same name" >&2; return 1; fi
  dir=$RAW/$name; mkdir -p "$dir"
  prompt=$(printf '%s\n\n%s\n' "$CTX" "$(jq -r ".tasks[$i].task" "$WAVE")")
  printf '%s' "$prompt" | (cd "$ROOT/ops/pcroot" && timeout 1800 "$OMP" -p --model "$model" --tools "$tools" \
      --session-dir "$ROOT/$dir" --config "$HOME/omp-ceres/review-overlay.yml" \
      --no-extensions --no-skills --no-rules --no-lsp --no-title) \
      > "$LOG/$name.out" 2> "$LOG/$name.err"
  local rc=$?
  local f; f=$(ls -t "$dir"/*.jsonl 2>/dev/null | head -1)
  if [ -n "$f" ]; then cp "$f" "$SESS/$name.jsonl"; fi
  echo "$name ($agent, $model): exit $rc, session ${f:+saved}${f:-MISSING}"
}

for ((i = 0; i < n; i++)); do
  run_one "$i" &
  while [ "$(jobs -rp | wc -l)" -ge "$PAR" ]; do wait -n; done
done
wait

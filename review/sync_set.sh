#!/usr/bin/env bash
# Operator helper (PC): copy ended reviewer sessions + batch folders of one review set to the
# server, write CSVs for reply-mode (Sonnet reviewer) batches, print the board.
# Batches named in data/review_ops/<set>/rejected.txt (one "batch reason" per line) never get
# their CSVs rebuilt, so the board reads them as incomplete and `redo` picks them up.
# usage: bash review/sync_set.sh region Region
set -u
SET=$1; PFX=$2
S="C:/Users/james/.omp/agent/sessions/--D--ET Plans--/2026-12-26T07-32-13-903Z_01a2b143-b3cf-7342-a035-9ef62ce4730e"
cd "$S" || exit 1
files=$(grep -l session_exit Rev${PFX}*.jsonl)
ssh ubuntu-shared "mkdir -p ~/et-study/ceres-search/data/review_ops/$SET/sessions ~/et-study/ceres-search/data/review_ops/$SET/batches"
tar cf - $files | ssh ubuntu-shared "cd ~/et-study/ceres-search/data/review_ops/$SET/sessions && tar xf -"
if [ -d "C:/ET_Study/ceres-search/data/review_ops/$SET/batches" ]; then
  (cd "C:/ET_Study/ceres-search/data/review_ops/$SET" && tar cf - batches) | ssh ubuntu-shared "cd ~/et-study/ceres-search/data/review_ops/$SET && tar xf -"
fi
ssh ubuntu-shared "cd ~/et-study/ceres-search && P=.venv/bin/python
for b in \$(jq -r '.batches[] | select(.agent_type==\"reviewer\" and .launched) | .batch+\" \"+.agent' data/review_ops/$SET/manifest.json | while read b a; do
    [ -f data/review_ops/$SET/sessions/\$a.jsonl ] && grep -q session_exit data/review_ops/$SET/sessions/\$a.jsonl && [ ! -d data/review_ops/$SET/batches/\$b ] && ! grep -q \"^\$b \" data/review_ops/$SET/rejected.txt 2>/dev/null && echo \$b; done); do
  \$P src/review_ops.py save-reply --set $SET --batch \$b 2>&1 | tail -1
done
\$P src/review_ops.py board --set $SET --key data/review_keys/$SET.csv 2>&1 | grep -vE '  (pending|launched|unchecked|superseded) ' | grep -v '^merge:' | head -40
\$P src/review_ops.py board --set $SET --key data/review_keys/$SET.csv 2>&1 | grep -c '^merge:' | sed 's/^/merge line present: /'"

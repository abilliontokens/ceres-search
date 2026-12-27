#!/usr/bin/env bash
# Drive one review set on the server until the board prints its merge line (or MAX_ROUNDS).
# Each round: board; redo every batch the board sends back (slot A on anthropic/claude-sonnet-5-6
# by operator order of 2026-12-26: failed css Opus reviewers are redone on Sonnet 5.6; slot B on
# its own model, a void B batch on the replacement model by review_ops' rule); launch the waves;
# run them with ops/server_review.sh; write reply-mode CSVs with save-reply (except batches
# listed in data/review_ops/<set>/rejected.txt).
# usage: bash ops/review_cycle.sh region [max_rounds]
set -u
SET=$1; MAX_ROUNDS=${2:-6}
cd "$(dirname "$0")/.."
P=.venv/bin/python
KEY=data/review_keys/$SET.csv
D=data/review_ops/$SET
for ((round = 1; round <= MAX_ROUNDS; round++)); do
  out=$($P src/review_ops.py board --set "$SET" --key "$KEY" 2>&1) || { echo "board failed:"; echo "$out" | tail -3; exit 2; }
  echo "== round $round $(date +%H:%M) $(echo "$out" | grep '^sheets done')"
  if echo "$out" | grep -q '^merge:'; then echo "merge line present"; exit 0; fi
  A=$(jq -r '.batches[] | select(.slot=="A" and (.status=="redo" or .status=="void" or .status=="incomplete")) | "--batch " + .batch' "$D/board.json")
  B=$(jq -r '.batches[] | select(.slot=="B" and (.status=="redo" or .status=="void" or .status=="incomplete")) | "--batch " + .batch' "$D/board.json")
  [ -n "$A" ] && $P src/review_ops.py redo --set "$SET" --key "$KEY" --model anthropic/claude-sonnet-5-6 $A 2>&1 | grep -E "redos added|refused"
  [ -n "$B" ] && $P src/review_ops.py redo --set "$SET" --key "$KEY" $B 2>&1 | grep -E "redos added|refused"
  waves=()
  for i in $(seq 1 30); do
    w=$D/wave_c${round}_$i.json
    $P src/review_ops.py launch --set "$SET" --wave 5 --out "$w" 2>&1 | grep -q "nothing to launch" && break
    waves+=("$w")
  done
  [ ${#waves[@]} -eq 0 ] && { echo "nothing to launch; stopping"; echo "$out" | grep -vE '  (superseded|done) '; exit 1; }
  for w in "${waves[@]}"; do bash ops/server_review.sh "$w" 5 & done
  wait
  for w in "${waves[@]}"; do
    jq -r '.tasks[] | select(.agent=="reviewer") | .name' "$w" | while read -r a; do
      b=$(jq -r --arg a "$a" '.batches[] | select(.agent==$a) | .batch' "$D/manifest.json")
      grep -q "^$b " "$D/rejected.txt" 2>/dev/null || [ -d "$D/batches/$b" ] || \
        $P src/review_ops.py save-reply --set "$SET" --batch "$b" 2>&1 | tail -1 | sed "s/^/$b /"
    done
  done
done
$P src/review_ops.py board --set "$SET" --key "$KEY" 2>&1 | grep -vE '  (superseded|done) '

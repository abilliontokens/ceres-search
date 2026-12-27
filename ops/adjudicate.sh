#!/usr/bin/env bash
# Adjudicator for structure candidates (preregistration 6.5: third agent, third model,
# anthropic/claude-sonnet-5-6, a different agent from any replacement reviewer).
# For each real tile both review slots labelled artificial-looking: cut that one tile out of its
# contact sheet (the same pixels the reviewers saw, 2x like the quarter sheets), give the
# adjudicator only the rubric and that image, and record its rubric class in
# data/review_ops/<set>/adjudication.csv (blind_id,class) for `candidates.py --adjudication`.
# Runs with the private server omp and the review overlay (no advisor, memory or autolearn).
# usage: bash ops/adjudicate.sh region
set -eu
SET=$1
cd "$(dirname "$0")/.."
ROOT=$(pwd)
D=data/review_ops/$SET
ADJ=$D/adjudication
mkdir -p "$ADJ"
.venv/bin/python - "$SET" "$ADJ" <<'EOF'
import sys
from pathlib import Path
import pandas as pd
from PIL import Image
set_name, out = sys.argv[1], Path(sys.argv[2])
m = pd.read_csv(f"data/review_keys/{set_name}_merged.csv", dtype={"blind_id": str})
key = pd.read_csv(f"data/review_keys/{set_name}.csv", dtype={"blind_id": str})
art = m[(m.kind != "fake") & (m["class"] == "artificial-looking")]
both = art.groupby("blind_id").reviewer.nunique()
ids = sorted(both[both == 2].index)
two = set_name != "region"  # region sheets are one-panel, 16 per sheet
per, cols, npan = (8, 2, 2) if two else (16, 4, 1)
for bid in ids:
    sheet = key.loc[key.blind_id == bid, "sheet"].iloc[0]
    j = sorted(key.loc[key.sheet == sheet, "blind_id"]).index(bid)
    r, c = divmod(j, cols)
    im = Image.open(f"review/sheets/{set_name}/{sheet}")
    box = (c * npan * 256, r * 256, (c + 1) * npan * 256, (r + 1) * 256)
    im.crop(box).resize((npan * 512, 512), Image.BICUBIC).save(out / f"tile_{bid}.png")
    print(bid, sheet, j, box)
EOF
export PI_CODING_AGENT_DIR=$HOME/omp-ceres/agent
echo "blind_id,class" > "$D/adjudication.csv"
for img in "$ADJ"/tile_*.png; do
  bid=$(basename "$img" .png); bid=${bid#tile_}
  cat > "$ADJ/prompt_$bid.txt" <<EOF
You are the adjudicator in a blind image review. You see one surface image tile (one or two
pictures of the same ground, each labelled with the tile ID $bid) and label it with the review
rubric, exactly as the reviewers did. Nothing else is known to you or relevant.

1. Read the rubric: $ROOT/docs/review_rubric.md
2. Open the tile: $ROOT/$img
3. Reply with exactly one CSV line and nothing else, in the rubric's format:
$bid,<class>,<confidence 1-3>,<short note>
Quote the class if it contains commas. Open no other file.
EOF
  (cd "$ROOT" && timeout 900 "$HOME/omp-ceres/bin/omp" -p --model anthropic/claude-sonnet-5-6 --tools read \
     --session-dir "$ROOT/$ADJ/sessions" --config "$HOME/omp-ceres/review-overlay.yml" \
     --no-extensions --no-skills --no-rules --no-lsp --no-title < "$ADJ/prompt_$bid.txt") > "$ADJ/reply_$bid.txt" 2> "$ADJ/err_$bid.txt"
  line=$(grep -E "^\"?$bid" "$ADJ/reply_$bid.txt" | tail -1)
  echo "$bid reply: $line"
  cls=$(.venv/bin/python -c "import csv,sys; r=next(csv.reader([sys.argv[1]])); print(r[1] if len(r)>1 else '')" "$line")
  .venv/bin/python -c "import csv,sys; csv.writer(sys.stdout).writerow(sys.argv[1:])" "$bid" "$cls" >> "$D/adjudication.csv"
done
cat "$D/adjudication.csv"

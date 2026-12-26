#!/usr/bin/env bash
# Phase 5 main runs, in order, through src/jobs.sh. See docs/runbook_phase5.md.
#
#   src/run_phase5.sh            start (and watch; resumable)
#   src/run_phase5.sh status     print the step table and what is done/failed
#   src/run_phase5.sh graph      print the dependency graph and launch waves; runs nothing, opens nothing
#
# It refuses unless the tag prereg-freeze-v1 exists and the code under src/ is exactly the
# code of that tag (no edited, staged or extra files except __pycache__). It launches at most
# 2 jobs at once, waits while MemAvailable < 8 GB, and runs a step only when every step it
# waits for has passed its check. A waits-for entry written '?step' is optional: it only has to
# have finished, passed or not: passed, failed on both attempts, or blocked for good because a
# step it needs failed on both attempts (used for the radio routes, which can fail without a
# CASDA login or a remote service). It never stops a job. Re-running it skips the
# steps already passed (markers in logs/phase5/*.ok) and retries the rest, so a job killed for
# using too much RAM restarts under its cap. A live cs-<step> session with that name is taken
# as this step already running and is waited on, not relaunched.
#
# Start it detached (it watches for hours):
#   tmux new-session -d -s phase5 'cd ~/et-study/ceres-search && src/run_phase5.sh >> logs/phase5.log 2>&1'
# then fill the free time with src/jobs.sh status and logs/phase5.log.
set -u
cd "$(dirname "$0")/.."
P=.venv/bin/python
TAG=prereg-freeze-v1
S=logs/phase5
mkdir -p "$S"

usage() { sed -n '2,21p' "$0" | sed 's/^# //'; }

gate() {
  local why=0
  git rev-parse -q --verify "refs/tags/$TAG^{commit}" >/dev/null 2>&1 || {
    echo "refusing: git tag $TAG does not exist; the rules are not frozen yet" >&2; return 1; }
  local d
  for d in "git diff --quiet $TAG -- src/" "git diff --cached --quiet $TAG -- src/"; do
    $d >/dev/null 2>&1 || { echo "refusing: src/ differs from $TAG (edited or staged):" >&2
      git diff --name-only "$TAG" -- src/; git diff --cached --name-only "$TAG" -- src/; why=1; break; }
  done
  read -r tree_files work_files < <(
    { git ls-tree -r --name-only "$TAG" src/ | wc -l; find src -type f ! -name '*.pyc' ! -path '*/__pycache__/*' | wc -l; } | tr '\n' ' ')
  [ "$tree_files" = "$work_files" ] || {
    echo "refusing: src/ holds files that $TAG does not ($work_files in the tree, $tree_files in the tag):" >&2
    comm -13 <(git ls-tree -r --name-only "$TAG" src/ | sort) \
             <(find src -type f ! -name '*.pyc' ! -path '*/__pycache__/*' | sort); why=1; }
  [ "$why" = 0 ] || return 1
  local f miss=0
  for f in data/proj/ahuna/index.csv data/proj/occator/index.csv \
           results/practice/stack_colour_thresholds.json results/practice/stack_bars.json \
           results/practice/heat.json results/practice/gamma.json results/practice/claims_c2_controls.json \
           data/claims/c2_control_fields.npz data/scores/practice.csv \
           data/manifests/frames.csv; do
    [ -f "$f" ] || { echo "refusing: input missing: $f" >&2; miss=1; }
  done
  return $miss
}

declare -A MEM DEP CMD CHK
def() { MEM[$1]=$2; DEP[$1]=$3; CMD[$1]=$4; CHK[$1]=$5; STEPS+=("$1"); }
STEPS=()
N="nice -n 15 env OMP_NUM_THREADS=1"
# Tests on the exact tagged code, before anything is unsealed.
def p5tests  4G -          "$N $P -m pytest -q"                                                   'true'
# Claims (5B, 5C): no main-run dependency. c1/c2 read the DTMs, c3 the Occator projections.
def c1       8G p5tests    "$N $P src/claims.py c1 --open-main"                                   'fresh results/claims/c1.json; jkey verdict results/claims/c1.json'
def c2       8G p5tests    "$N $P src/claims.py c2 --open-main"                                   'fresh results/claims/c2.json; jkey verdict results/claims/c2.json; jkey p_value results/claims/c2.json'
def domes    8G p5tests    "$N $P src/claims.py domes --open-main"                                'fresh results/claims/domes.json; jkey domes results/claims/domes.json'
def c3       8G p5tests    "$N $P src/claims.py c3 --open-main"                                   'fresh results/claims/c3.json; jkey verdict results/claims/c3.json'
# Frame stacks (5B Ahuna, 5C Occator): cache first, then the searches.
def stcache  8G p5tests    "$N $P src/stack.py cache --area ahuna --open-main"                    '[ -d data/stackcache/ahuna ]'
def stchange 8G stcache    "$N $P src/stack.py change --area ahuna --open-main"                   'fresh results/main/stack_change_ahuna.csv; fresh results/main/stack_change_ahuna_cutflow.json'
def stglint  8G stchange   "$N $P src/stack.py glint --area ahuna --open-main"                    'fresh results/main/stack_glint_ahuna.csv; fresh results/main/stack_glint_ahuna_cutflow.json'
def stcolour 8G stglint    "$N $P src/stack.py colour --area ahuna --open-main"                   'fresh results/main/stack_colour_ahuna.csv'
def stcacheo 8G p5tests    "$N $P src/stack.py cache --area occator --open-main"                  '[ -d data/stackcache/occator ]'
def stchangeo 8G stcacheo  "$N $P src/stack.py change --area occator --open-main"                 'fresh results/main/stack_change_occator.csv; fresh results/main/stack_change_occator_cutflow.json'
def stglinto 8G stchangeo  "$N $P src/stack.py glint --area occator --open-main"                  'fresh results/main/stack_glint_occator.csv; fresh results/main/stack_glint_occator_cutflow.json'
# Review sheets (5B, 5C) are built now; the blind review itself is Phase 7 (people, not this script).
def shahuna  6G p5tests    "$N $P src/sheets.py review --area ahuna --open-main"                  'fresh data/review_keys/ahuna.csv; [ "$(ls review/sheets/ahuna/*.png | wc -l)" -eq 118 ]'
def shregion 6G p5tests    "$N $P src/sheets.py review --area region --open-main"                 'fresh data/review_keys/region.csv; [ "$(ls review/sheets/region/*.png | wc -l)" -eq 214 ]'
def shocc    6G p5tests    "$N $P src/sheets.py review --area occator --open-main"                'fresh data/review_keys/occator.csv; [ "$(ls review/sheets/occator/*.png | wc -l)" -eq 58 ]'
# Power (5D lights, 5E heat, 5F gamma).
def lightsmain 8G p5tests  "$N $P src/lights.py run --open-main"                                  'fresh results/main/lights.json; fresh data/lights/candidates_main.csv'
def heatmain 8G p5tests    "$N $P src/vir_heat.py run --open-main"                                'fresh results/main/heat.json; fresh results/main/heat_ahuna_dT.csv'
def gammamain 4G p5tests   "nice -n 15 env OMP_NUM_THREADS=4 $P src/gamma.py main --open-main"   'fresh results/gamma/main.json; jkey ahuna results/gamma/main.json; jkey threshold_ts results/gamma/main.json'
# Radio (5G): the search is re-run first (no unsealing), then the three Ceres routes.
def rsearch  2G p5tests    "$N $P src/radio.py search"                                            'fresh results/radio_snapshots.csv'
def rcat     2G rsearch    "$N $P src/radio.py catalogue --open-main"                             'fresh results/radio_ceres_catalogue.csv; fresh results/radio_catalogue_completeness.json'
def rvsearch 2G p5tests    "$N $P src/radio_public.py vlass-search"                               'fresh results/radio_vlass_snapshots.csv'
def rvmeasure 2G rvsearch  "$N $P src/radio_public.py vlass-measure --open-main"                  'fresh results/radio_vlass_measured.csv; grep -q "^Ceres," results/radio_vlass_measured.csv'
def rtable   2G p5tests    "curl -L --fail -C - -o /tmp/racs_mid_td.fits https://data.csiro.au/dap/ws/v2/collections/60982/data/67386675" '[ -s /tmp/racs_mid_td.fits ]'
def rracsmid 2G rtable     "$N $P src/radio_public.py racsmid --table /tmp/racs_mid_td.fits --open-main" 'fresh results/radio_racsmid_all.csv; grep -qi ceres results/radio_racsmid_all.csv'
# Candidates and cut-flows (Phase 7 tables for the machine streams). candidates.py merges each stream
# into summary.json under a lock (4f1ca40, bd2dbca), so any streams, of one area or not, may overlap:
# each step waits only for the run that writes its own input. caradio waits for all three Ceres radio
# routes to finish, pass or fail: rcat (catalogue), rvmeasure (VLASS), rracsmid (RACS-mid1); a failed
# route is simply absent from its inputs.
def calights 6G lightsmain "$N $P src/candidates.py lights --area global --open-main"             'cchk global lights'
def caheat   6G heatmain   "$N $P src/candidates.py heat --area global --open-main"               'cchk global heat'
def cagamma  6G gammamain  "$N $P src/candidates.py gamma --area global --open-main"              'cchk global gamma'
def caradio  6G ?rcat,?rvmeasure,?rracsmid "$N $P src/candidates.py radio --area global --open-main" 'cchk global radio && rchk'
def cachange 6G stchange   "$N $P src/candidates.py change --area ahuna --open-main"              'cchk ahuna change'
def caglint  6G stglint    "$N $P src/candidates.py glints --area ahuna --open-main"              'cchk ahuna glints'
def cacolour 6G stcolour   "$N $P src/candidates.py colour --area ahuna --open-main"              'cchk ahuna colour'
def cachangeo 6G stchangeo "$N $P src/candidates.py change --area occator --open-main"            'cchk occator change'
def caglinto 6G stglinto   "$N $P src/candidates.py glints --area occator --open-main"            'cchk occator glints'

fresh() { [ -s "$1" ] && [ "$(stat -c %Y "$1")" -ge "${STAMP:-0}" ]; }
jkey() { $P -c "import json,sys; d=json.load(open(sys.argv[2])); assert sys.argv[1] in d, list(d)" "$1" "$2"; }
cchk() { local a=$1 s=$2
  fresh "results/main/candidates/$a/tiers_$s.csv" && fresh "results/main/candidates/$a/cutflow_$s.csv" &&
  ! grep -A3 -E "\"$s\": *\{$" "results/main/candidates/$a/summary.json" | grep -q '"status"'; }
# Radio tiers: the cut-flow's "inputs present" must name every Ceres route file that exists, and at least one.
rchk() { local cf=results/main/candidates/global/cutflow_radio.csv f n=0
  for f in radio_images.csv radio_ceres_catalogue.csv radio_vlass_measured.csv radio_racsmid_all.csv; do
    [ -f "results/$f" ] || continue
    grep -q "$f" "$cf" || { echo "cutflow_radio.csv does not name results/$f" >&2; return 1; }; n=$((n + 1))
  done
  [ "$n" -gt 0 ] || { echo "no radio route produced a Ceres file" >&2; return 1; }
  echo "radio tiers built from $n route file(s):"; grep -oE 'radio_[a-z_]+\.csv' "$cf" | sort -u; }
export STAMP; export -f fresh jkey cchk rchk 2>/dev/null || true

tries_of() { cat "$S/$1.tries" 2>/dev/null || echo 0; }
# dead: failed on both attempts, or one of its hard waits-for is dead, so it can never run
dead() { local d; { [ -f "$S/$1.failed" ] && [ "$(tries_of "$1")" -ge 2 ]; } && return 0
  [ "${DEP[$1]}" = - ] && return 1
  for d in ${DEP[$1]//,/ }; do [ "${d#\?}" = "$d" ] && dead "$d" && return 0; done; return 1; }
# a waits-for list is met when every hard step passed and every '?step' passed or is dead
deps_ok() { local d; [ "$1" = - ] && return 0
  for d in ${1//,/ }; do
    if [ "${d#\?}" != "$d" ]; then d=${d#\?}; done_ok "$d" || dead "$d" || return 1
    else done_ok "$d" || return 1; fi
  done; }
graph() {
  declare -A wave; local s d w changed=1
  for s in "${STEPS[@]}"; do wave[$s]=0; done
  while [ "$changed" = 1 ]; do changed=0
    for s in "${STEPS[@]}"; do [ "${DEP[$s]}" = - ] && continue
      for d in ${DEP[$s]//,/ }; do d=${d#\?}; w=$(( ${wave[$d]} + 1 ))
        [ "$w" -gt "${wave[$s]}" ] && { wave[$s]=$w; changed=1; }; done; done; done
  echo "# step  mem  waits-for ('?' = optional: passed, failed twice, or blocked by a failure)  command"
  local max=0; for s in "${STEPS[@]}"; do [ "${wave[$s]}" -gt "$max" ] && max=${wave[$s]}; done
  for w in $(seq 0 "$max"); do echo "wave $w"
    for s in "${STEPS[@]}"; do [ "${wave[$s]}" = "$w" ] &&
      printf '  %-10s %-3s <- %-28s %s\n' "$s" "${MEM[$s]}" "${DEP[$s]}" "${CMD[$s]#"$N "}"; done; done
  echo "${#STEPS[@]} steps; at most 2 run at once; a later wave starts as soon as its own waits-for are met"
}

done_ok() { [ -f "$S/$1.ok" ]; }
is_running() { tmux has-session -t "cs-$1" 2>/dev/null; }
status() {
  for s in "${STEPS[@]}"; do
    local st=waiting; done_ok "$s" && st=done; is_running "$s" && st=running
    [ "$st" = waiting ] && { [ -f "$S/$s.failed" ] && st=failed; dead "$s" && st=dead; }
    printf '%-10s %-8s mem %-3s waits-for %-28s %s\n' "$s" "$st" "${MEM[$s]}" "${DEP[$s]}" "${CMD[$s]}"
  done
}

exit_code() { tail -n "+$(($2 + 1))" "logs/$1.console" 2>/dev/null | grep -oE '^exit=-?[0-9]+' | tail -1 | cut -d= -f2; }

launch() { local s=$1
  local lc=0; [ -f "logs/$s.console" ] && lc=$(wc -l < "logs/$s.console"); echo "$lc" > "$S/$s.line"
  date +%s > "$S/$s.start"; rm -f "$S/$s.failed"; echo $(( $(tries_of "$s") + 1 )) > "$S/$s.tries"
  echo "[$(date '+%F %T')] launch $s (mem ${MEM[$s]}) :: ${CMD[$s]}"
  bash src/jobs.sh run "$s" "${MEM[$s]}" -- ${CMD[$s]}
}
finish() { local s=$1
  local line=0 start=0; [ -f "$S/$s.line" ] && line=$(cat "$S/$s.line"); [ -f "$S/$s.start" ] && start=$(cat "$S/$s.start")
  local ec; ec=$(exit_code "$s" "$line")
  local mins=$(( ($(date +%s) - start) / 60 ))
  if [ -z "$ec" ]; then echo "[$(date '+%F %T')] $s died without an exit code (out of memory?) -> will be retried"; touch "$S/$s.failed"; return; fi
  if [ "$ec" != 0 ]; then echo "[$(date '+%F %T')] $s FAILED exit=$ec after ${mins} min -> see logs/$s.console"; touch "$S/$s.failed"; return; fi
  STAMP=$start
  if bash -c "${CHK[$s]}"; then
    touch "$S/$s.ok"; echo "[$(date '+%F %T')] $s done (${mins} min) and passed its check"
  else
    echo "[$(date '+%F %T')] $s exited 0 but FAILED its check: ${CHK[$s]}"; touch "$S/$s.failed"
  fi
}
mem_ok() { awk '/MemAvailable/{exit !($2 >= 8*1024*1024)}' /proc/meminfo; }

run() {
  gate || exit 1
  exec 9>"$S/lock"; flock -n 9 || { echo "refusing: another run_phase5.sh is already watching" >&2; exit 1; }
  echo "tag $TAG = $(git rev-parse --short "$TAG^{commit}"); other jobs on this machine:"
  tmux ls 2>/dev/null | grep -E '^(pn-|uf-)' || echo "  none of the other projects (pn-/uf-)"
  $P src/diskguard.py --report
  local again=1 tries=0
  while [ "$again" = 1 ]; do
    again=0; tries=$((tries + 1))
    while :; do
      # close out anything that stopped running
      for s in "${STEPS[@]}"; do done_ok "$s" && continue; [ -f "$S/$s.start" ] || continue
        is_running "$s" || finish "$s"; done
      # ready steps whose waits-for are met, in list order
      local n=0 s; for s in "${STEPS[@]}"; do is_running "$s" && n=$((n + 1)); done
      for s in "${STEPS[@]}"; do
        done_ok "$s" && continue; [ -f "$S/$s.failed" ] && continue; is_running "$s" && continue
        deps_ok "${DEP[$s]}" || continue
        [ "$n" -lt 2 ] || break
        while ! mem_ok; do echo "[$(date '+%F %T')] MemAvailable under 8 GB; waiting"; sleep 60; done
        launch "$s"; n=$((n + 1))
      done
      local left=0; for s in "${STEPS[@]}"; do done_ok "$s" || left=$((left + 1)); done
      [ "$left" = 0 ] && { echo "PHASE 5 PASS COMPLETE"; break 2; }
      local any=0; for s in "${STEPS[@]}"; do is_running "$s" && any=1; done
      [ "$any" = 0 ] && break
      sleep 30
    done
    # anything left is blocked by a failure: retry it once (jobs are resumable), then give up loudly
    local left=0 s; for s in "${STEPS[@]}"; do done_ok "$s" || left=$((left + 1)); done
    [ "$left" = 0 ] && break
    [ "$tries" -ge 2 ] && { echo "PHASE 5 INCOMPLETE after $tries passes; unfinished steps:"; status | grep -v ' done '; exit 2; }
    echo "pass $tries ended with $left unfinished steps; retrying (see logs/<step>.console for the first failure)"
    for s in "${STEPS[@]}"; do [ -f "$S/$s.failed" ] && { rm -f "$S/$s.failed" "$S/$s.start"; }; done
    again=1
  done
  echo "Done. Copy results/claims, results/main, results/gamma and results/radio* back to the PC and commit them."
}

case "${1:-run}" in
  run) run ;;
  status) gate || exit 1; status ;;
  graph) graph ;;
  *) usage ;;
esac

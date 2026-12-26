#!/usr/bin/env bash
# Start, stop and inspect the long-running Ceres search jobs on the server.
#
# Every job runs in its own tmux session named cs-<job> AND inside its own systemd scope
# (cs-<job>-<time>.scope) with a hard memory cap. If a job outgrows its cap the kernel kills that
# job only. Every job is resumable, so stop/start loses at most the units in flight.
#
#   src/jobs.sh start fetch|isis|features|inject|vir|gamma|radio
#   src/jobs.sh stop  <job>|all
#   src/jobs.sh run   <name> <mem> -- <command...>   # any ad-hoc heavy job, e.g. 6G
#   src/jobs.sh status
#
# Caps (MemoryMax per job) are below; swap use per job is limited to CS_SWAP_MAX (default 1G).
set -u
cd "$(dirname "$0")/.."
PY=.venv/bin/python
NICE="nice -n 15 ionice -c3"
mkdir -p logs

cmd_for() {
  case "$1" in
    fetch)    echo "$NICE $PY src/fetch.py all" ;;
    isis)     echo "$NICE $PY src/isis_map.py --area ahuna --workers ${CS_WORKERS:-4}" ;;
    features) echo "$NICE $PY src/run_structures.py score --area all" ;;
    inject)   echo "$NICE $PY src/run_structures.py inject --area all --workers ${CS_WORKERS:-4}" ;;
    vir)      echo "$NICE $PY src/vir_heat.py all --workers ${CS_WORKERS:-4}" ;;
    gamma)    echo "$NICE $PY src/gamma.py main --open-main" ;;
    radio)    echo "$NICE $PY src/radio.py measure --open-main" ;;
    *) echo "unknown job $1" >&2; return 1 ;;
  esac
}

mem_for() {
  case "$1" in
    isis) echo 6G ;;
    features|inject) echo 12G ;;
    vir) echo 8G ;;
    gamma) echo 4G ;;
    *) echo 2G ;;
  esac
}

# Launch "$3" in tmux session cs-$1 inside a transient systemd scope capped at $2 of RAM.
launch() {
  local name=$1 mem=$2 cmd=$3
  if tmux has-session -t "cs-$name" 2>/dev/null; then echo "cs-$name already running"; return; fi
  local scope="sudo -n systemd-run --scope --quiet --unit=cs-$name-$(date +%s)"
  scope+=" -p MemoryMax=$mem -p MemorySwapMax=${CS_SWAP_MAX:-1G}"
  scope+=" --uid=$(id -u) --gid=$(id -g) --working-directory=$PWD"
  scope+=" --setenv=HOME=$HOME --setenv=PATH=$PATH"
  tmux new-session -d -s "cs-$name" "$scope bash -c $(printf %q "$cmd; echo exit=\$?") >> logs/$name.console 2>&1"
  echo "started cs-$name (MemoryMax=$mem)"
}

case "${1:-status}" in
  start)
    cmd=$(cmd_for "${2:?job}") || exit 1
    launch "$2" "$(mem_for "$2")" "$cmd" ;;
  run)
    name=${2:?name}; mem=${3:?mem}; shift 3; [ "${1:-}" = "--" ] && shift
    launch "$name" "$mem" "$*" ;;
  stop)
    for j in $(if [ "${2:?job}" = all ]; then tmux ls -F '#S' 2>/dev/null | sed -n 's/^cs-//p'; else echo "$2"; fi); do
      # Kill the session's process tree by walking from the pane pid.
      pane=$(tmux list-panes -t "cs-$j" -F '#{pane_pid}' 2>/dev/null) || { echo "cs-$j not running"; continue; }
      pkill -TERM -g "$(ps -o pgid= -p "$pane" | tr -d ' ')" 2>/dev/null
      tmux kill-session -t "cs-$j" 2>/dev/null
      echo "stopped cs-$j"
    done ;;
  status)
    tmux ls 2>/dev/null | grep '^cs-' || echo "no cs- sessions"
    systemctl list-units --type=scope --state=active --plain --no-legend 'cs-*' 2>/dev/null | while read -r unit _; do
      echo "$unit memory $(systemctl show -p MemoryCurrent --value "$unit" | numfmt --to=iec) of $(systemctl show -p MemoryMax --value "$unit" | numfmt --to=iec)"
    done
    free -g | sed -n 1,3p
    for d in data/fc data/vir results; do
      echo "$d files: $(find "$d" -type f 2>/dev/null | wc -l)"
    done
    $PY src/diskguard.py --report
    for f in logs/*.console; do
      [ -f "$f" ] && { echo "== $f"; tail -n 2 "$f"; }
    done ;;
esac

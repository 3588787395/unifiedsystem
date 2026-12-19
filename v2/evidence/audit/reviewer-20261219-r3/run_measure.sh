#!/bin/bash
# reviewer read-only measurement runner: records command, cwd, timestamp, exit code, raw output.
# Usage: run_measure.sh <logfile> -- <command...>
set +e
LOGDIR="$(cd "$(dirname "$0")" && pwd)"
LOG="$LOGDIR/$1"
shift
[[ "$1" == "--" ]] && shift
{
  echo "=== reviewer measurement log ==="
  echo "cwd: $PWD"
  echo "timestamp: $(date -Iseconds)"
  echo "command: $*"
  echo "--- raw output begin ---"
  "$@"
  RC=$?
  echo "--- raw output end ---"
  echo "exit_code: $RC"
} > "$LOG" 2>&1

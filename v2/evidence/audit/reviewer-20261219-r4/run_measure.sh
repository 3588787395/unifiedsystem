#!/usr/bin/env bash
# usage: run_measure.sh <log> -- <command...>
set -u
LOG="$1"; shift; shift
{
  echo "=== reviewer measurement log ==="
  echo "cwd: $(pwd)"
  echo "timestamp: $(date -Iseconds)"
  echo "command: $*"
  echo "--- raw output begin ---"
  "$@"
  echo "--- raw output end ---"
  echo "exit_code: $?"
} > "$LOG" 2>&1

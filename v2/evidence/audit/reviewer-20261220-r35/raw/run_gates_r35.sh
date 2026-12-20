#!/usr/bin/env bash
# Independent R35 audit gate runner. Records rc + raw output per gate.
set -u
ROOT="/home/user/Doubao/chats/38461119290187010/unifiedsystem"
RAW="$ROOT/v2/evidence/audit/reviewer-20261220-r35/raw"
BASE="v2/evidence/r24/base-lock-before-r24.json"
mkdir -p "$RAW"
cd "$ROOT"

run() {
  local name="$1"; shift
  { echo "== gate: $name =="; echo "== cmd: $* =="; echo "== time: $(date -Iseconds) =="; } > "$RAW/$name.log"
  "$@" >> "$RAW/$name.log" 2>&1
  local rc=$?
  echo "$name rc=$rc" >> "$RAW/$name.log"
  echo "$rc" > "$RAW/$name.rc"
  echo "$name rc=$rc"
}

run targeted-r34   python3 -m pytest -q v2/tests/test_r34_self_hardening.py
run independence-policy python3 -m pytest -q v2/tests/test_independence_policy.py
run unittest       python3 -X utf8 -m unittest discover -s v2/tests -q
run layers        python3 -X utf8 v2/tools/test_layers_report.py --json
run first-gate     python3 -X utf8 v2/tools/test_first_gate.py check
run lock-status    env V2_BASELINE_LOCK=$BASE python3 -X utf8 v2/tools/lock.py verify
run lock-no-baseline env -u V2_BASELINE_LOCK python3 -X utf8 v2/tools/lock.py verify
run independence  python3 -X utf8 v2/tools/independence_check.py
run ci-r1r7       python3 -X utf8 v2/tools/ci_r1_r7.py
run ext-vectors   python3 -X utf8 v2/evidence/p2-e/external-ref/verify_external_vectors.py --no-write
run cli-verify    python3 -X utf8 v2/cli.py verify
run bootstrap     python3 -X utf8 v2/tools/bootstrap_probe.py
run oracle        python3 -X utf8 v2/tools/independent_oracle.py
run t28           python3 -X utf8 v2/tools/t28_behavior_compare.py
run stage3        python3 -X utf8 v2/tools/stage3_live_deploy.py
run stage4        python3 -X utf8 v2/tools/stage4_independent.py
echo "ALL GATES DONE"

#!/usr/bin/env bash
set -u
cd "$(dirname "$0")/../../.."
export V2_BASELINE_LOCK=v2/evidence/r24/base-lock-before-r24.json
echo "== git HEAD =="; git log -1 --oneline
echo "== lock verify =="; python3 -X utf8 v2/tools/lock.py verify; echo "lock_rc=$?"
echo "== unittest =="; python3 -X utf8 -m unittest discover -s v2/tests -q; echo "unittest_rc=$?"
echo "== layers =="; python3 -X utf8 v2/tools/test_layers_report.py --json; echo "layers_rc=$?"
echo "== independence check =="; python3 -X utf8 v2/tools/independence_check.py; echo "independence_rc=$?"
echo "== external ref verifier (expected WAITING_EXTERNAL_INPUT) =="; python3 -X utf8 v2/evidence/p2-e/external-ref/verify_external_vectors.py --no-write; echo "external_ref_rc=$?"
echo "== V10 probe =="; python3 -X utf8 v2/tools/v10_latency_probe.py; echo "v10_rc=$?"
echo "== full pytest (about 3 min) =="; (cd v2 && python3 -m pytest -q tests); echo "pytest_rc=$?"

#!/usr/bin/env bash
# Independent clean-clone reproduce.sh rerun (env -i), normalized compare to baseline.
set -u
SRC="/home/user/Doubao/chats/38461119290187010/unifiedsystem"
RAW="$SRC/v2/evidence/audit/reviewer-20261220-r34/raw"
CLONE="/tmp/r34_clone_audit"
rm -rf "$CLONE"
git clone -q "$SRC" "$CLONE"
cd "$CLONE"
git checkout -q ea2645d05697a25c4f49913d95d44f8734e3a117
echo "== clone HEAD =="; git rev-parse HEAD

ENV=(env -i PATH=/opt/python3.12/bin:/usr/local/bin:/usr/bin:/bin HOME=/tmp/r34home PYTHONUSERBASE=/home/user/.local LANG=C.UTF-8)
"${ENV[@]}" python3 v2/hooks/install.py

# Run reproduce.sh under clean env; capture raw.
{ echo "== reproduce.sh raw $(date -Iseconds) =="; "${ENV[@]}" bash v2/evidence/stable-review/reproduce.sh 2>&1; echo "reproduce_rc=$?"; } > "$RAW/reproduce-cleanclone.log" 2>&1
echo "reproduce rc=$?"

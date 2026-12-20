#!/usr/bin/env bash
# Independent clean-clone reproduce.sh rerun (env -i) at tag 53b3e57, normalized compare to baseline.
set -u
SRC="/home/user/Doubao/chats/38461119290187010/unifiedsystem"
RAW="$SRC/v2/evidence/audit/reviewer-20261220-r35/raw"
CLONE="/tmp/r35_clone_audit"
rm -rf "$CLONE"
git clone -q "$SRC" "$CLONE"
cd "$CLONE"
git checkout -q 53b3e571d8c8396f902dcbd903d6b858347d5086
echo "== clone HEAD =="; git rev-parse HEAD

ENV=(env -i PATH=/opt/python3.12/bin:/usr/local/bin:/usr/bin:/bin HOME=/tmp/r35home PYTHONUSERBASE=/home/user/.local LANG=C.UTF-8)
"${ENV[@]}" python3 v2/hooks/install.py

{ echo "== reproduce.sh raw $(date -Iseconds) =="; "${ENV[@]}" bash v2/evidence/stable-review/reproduce.sh 2>&1; echo "reproduce_rc=$?"; } > "$RAW/reproduce-cleanclone.log" 2>&1
echo "reproduce rc=$?"

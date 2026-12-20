#!/usr/bin/env python3
"""Independent D2 probe (not the committed test): unknown/non-str/empty backpressure keys rejected
atomically; target snapshot_state unchanged; omitted-key old snapshot restores equal."""
import copy
import sys
sys.path.insert(0, "/home/user/Doubao/chats/38461119290187010/unifiedsystem")
from v2.runtime.backpressure import BackpressureBus

def make():
    b = BackpressureBus()
    b.declare({"name": "s", "capacity": 2, "pendingCapacity": 1})
    b.subscribe("worker", "s")
    b.publish("s", {"i": 0})
    return b

good = make()
state = good.snapshot_state()

dst = make()
dst.subscribe("old", "s")
before = dst.snapshot_state()

bad_keys = ["ghost", 1, None, ""]
rejected = []
for k in bad_keys:
    bad = copy.deepcopy(state)
    bad["backpressure"][k] = 1
    try:
        dst.restore_state(bad)
        rejected.append((k, "NO-RAISE"))
    except (TypeError, ValueError):
        rejected.append((k, "rejected"))
    # target must be unchanged after rejection
    if dst.snapshot_state() != before:
        rejected.append((k, "MUTATED"))

# legal snapshot omitting backpressure key -> restore equal to source
legal = copy.deepcopy(state)
legal.pop("backpressure", None)
dst.restore_state(legal)
legal_ok = dst.snapshot_state() == state

print("rejected:", rejected)
print("legal_omitted_key_restore_equal:", legal_ok)
assert all(v == "rejected" for _, v in rejected), rejected
assert legal_ok
print("PROBE_D2_PASS")

"""P2：S4/V6 版本迁移可逐步执行、可回放、拒绝缺步骤/环/降级。"""
from __future__ import annotations

import pytest

from v2.core.six_slot import SixSlotState
from v2.core.snapshot_codec import (
    StateCodecError, decode_state, encode_state, restore_with_migrations,
)


def _state(value=1, *, version="1.0"):
    st = SixSlotState({"L": {}, "E": {}, "C": {}, "B": {"v": value}, "S": {}, "V": {}})
    return encode_state(st)


def test_multi_step_migration_runs_in_order_and_is_replayable():
    calls = []

    def v1_to_v2(state):
        calls.append("1->2")
        return SixSlotState({"L": {}, "E": {}, "C": {}, "B": {"v": state["B"]["v"] + 1}, "S": {}, "V": {}})

    def v2_to_v3(state):
        calls.append("2->3")
        out = dict(state.raw_slots())
        out["B"] = {"v": state["B"]["v"] * 10, "migrated": True}
        return encode_state(SixSlotState(out))

    migrations = {
        "1.0": {"to": "2.0", "fn": v1_to_v2},
        "2.0": ("3.0", v2_to_v3),
    }
    got = restore_with_migrations(_state(2, version="1.0"), "1.0", "3.0", migrations)
    assert calls == ["1->2", "2->3"]
    assert got["B"] == {"v": 30, "migrated": True}
    # 回放：同样输入再次执行结果 byte 一致
    again = restore_with_migrations(_state(2, version="1.0"), "1.0", "3.0", migrations)
    assert encode_state(again) == encode_state(got)


def test_current_version_skips_migrations_and_rejects_downgrade():
    called = []
    st = restore_with_migrations(_state(7, version="2.0"), "2.0", "2.0",
                                 {"2.0": lambda s: called.append(1)})
    assert st["B"] == {"v": 7} and called == []
    with pytest.raises(StateCodecError, match="高于当前"):
        restore_with_migrations(_state(7), "3.0", "2.0", {})


def test_missing_intermediate_step_cycle_and_no_progress_rejected():
    with pytest.raises(StateCodecError, match="缺少版本迁移"):
        restore_with_migrations(_state(), "1.0", "3.0",
                                {"1.0": ("2.0", lambda s: s)},)
    cyc = {"1.0": ("2.0", lambda s: s), "2.0": ("1.0", lambda s: s)}
    with pytest.raises(StateCodecError, match="环"):
        restore_with_migrations(_state(), "1.0", "3.0", cyc)
    with pytest.raises(StateCodecError, match="未推进"):
        restore_with_migrations(_state(), "1.0", "2.0", {"1.0": ("1.0", lambda s: s)})


def test_legacy_callable_migrates_directly_and_bad_entry_rejected():
    got = restore_with_migrations(_state(5), "1.0", "2.0",
                                  {"1.0": lambda s: encode_state(SixSlotState(
                                      {"L": {}, "E": {}, "C": {}, "B": {"v": 50}, "S": {}, "V": {}}))})
    assert got["B"] == {"v": 50}
    with pytest.raises(StateCodecError):
        restore_with_migrations(_state(), "1.0", "2.0", {"1.0": {"to": "2.0", "fn": 123}})
    with pytest.raises(StateCodecError):
        restore_with_migrations(_state(), "x", "2.0", {})

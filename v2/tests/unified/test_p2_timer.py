"""P2：唯一定时器 T1–T7 补充：按 (body_id,kind) cancel/update 原子性与先续订再发布。"""
from __future__ import annotations

from v2.engine.timer import TimerHeap


def test_cancel_only_target_body_and_kind():
    t = TimerHeap()
    assert t.register("a", "x", 1.0, float("inf"), now=0.0)
    assert t.register("a", "y", 2.0, float("inf"), now=0.0)
    assert t.register("b", "x", 3.0, float("inf"), now=0.0)
    assert t.cancel("a", "x") == 1
    assert t.size() == 2
    assert t.cancel("a", "x") == 0
    assert t.cancel("a", None) == 1
    assert t.size() == 1
    body_id, kind, *_ = t.pop_min()
    assert (body_id, kind) == ("b", "x")


def test_update_is_atomic_and_rejects_invalid_without_mutating():
    t = TimerHeap()
    assert t.register("a", "x", 1.0, float("inf"), now=100.0)
    before = sorted(t._heap)
    assert t.update("a", "x", interval=-1, now=100.0) is False
    assert t.update("a", "x", end_time=90.0, now=100.0) is False
    assert t.update("missing", "x", interval=2.0, now=100.0) is False
    assert sorted(t._heap) == before
    assert t.update("a", "x", interval=5.0, now=100.0) is True
    entries = [x for x in t._heap if x[2] == "a" and x[3] == "x"]
    assert len(entries) == 1 and entries[0][0] == 105.0 and entries[0][4] == 5.0


def test_renew_before_publish_and_no_wait_or_next_trigger():
    t = TimerHeap()
    assert t.register("a", "x", 2.0, 106.0, now=100.0)
    ev = t.step(102.0)
    assert ev is not None and ev["body_id"] == "a" and ev["kind"] == "x"
    # 先续订：下一次触发 102+2=104 <= 106 已在堆中
    entries = [x for x in t._heap if x[2] == "a" and x[3] == "x"]
    assert len(entries) == 1 and entries[0][0] == 104.0
    assert "next_trigger" not in ev
    assert t.step(103.0) is None
    ev2 = t.step(104.0)
    assert ev2 is not None
    entries = [x for x in t._heap if x[2] == "a" and x[3] == "x"]
    assert len(entries) == 1 and entries[0][0] == 106.0
    ev3 = t.step(106.0)
    assert ev3 is not None
    assert [x for x in t._heap if x[2] == "a" and x[3] == "x"] == [], "next=108>end=106 不再续订"
    assert t.step(108.0) is None


def test_timer_heap_snapshot_explicitly_rejected():
    t = TimerHeap()
    try:
        t.snapshot_state()
    except RuntimeError as exc:
        assert "不快照" in str(exc)
    else:
        raise AssertionError("T7 定时器堆不得快照")

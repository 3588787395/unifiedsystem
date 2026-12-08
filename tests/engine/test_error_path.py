# -*- coding: utf-8 -*-
"""M7 错误路径：单一故障隔离 / 三连败隔离 / 下游缺省 / 健康面板 / 隔离恢复 / 超时计量 + 未声明抛错·隔离停发反例族。"""
import json

import pytest

from conftest import CounterBody, std_streams

from engine.body import Body
from engine.bus import EventBus, StreamSpec
from engine.core import Engine
from engine.envelope import new_event
from engine.store import StateStore
from engine.time_source import BacktestClock
from engine.trace import TraceRecorder

RAISE_FAULT = {"demo.mapper": {"type": "raise", "message": "boom"}}
SLEEP_FAULT = {"demo.mapper": {"type": "sleep", "seconds": 0.05, "deadline_ms": 30}}


def parts_dict(system):
    return {pid: system.store.get(pid) for pid in system.store.ids()}


def test_m7_e1_single_failure_isolated(make_workbench):
    """【错误路径｜M7-E1｜正｜R-F01-261、R-F02-378】单次注入失败：故障体状态不变、输出事件数==0，其余体 digest 与对照完全一致。"""
    faulty = make_workbench(faults=RAISE_FAULT)
    control = make_workbench()
    faulty.pump()
    control.pump()
    guarded = faulty.engine.body_table["demo.mapper"]
    assert type(guarded).__name__ == "GuardedBody", "声明故障体被 GuardedBody 包裹"
    assert type(guarded.inner).__name__ == "DemoMapper"
    assert faulty.store.get("demo.mapper") == b'{"processed":0}', "故障体状态不变（初始态）"
    calls = faulty.engine.trace_sink.calls.get("demo.mapper") or []
    assert calls and calls[-1]["outputs"] == 0, "输出事件数==0"
    entry = faulty.ledger.entry("demo.mapper")
    assert entry["status"] == "failed" and entry["failures"] == 1
    assert "注入异常: boom" in entry["last_error"]
    diff = {pid for pid in faulty.store.ids()
            if parts_dict(faulty).get(pid) != parts_dict(control).get(pid)}
    assert diff == {"demo.mapper"}, "仅故障体偏离；其余体（含下游，其首次投递在下一帧）与对照完全一致"


def test_m7_e2_three_consecutive_failures_quarantined(make_workbench):
    """【错误路径｜M7-E2｜正｜R-F01-261、R-F01-267、R-F02-181】连续三次失败：failures 1→2→3 后隔离，第 4 次失败数冻结为 3。"""
    system = make_workbench(faults=RAISE_FAULT)
    seen = []
    for _ in range(4):
        system.pump()
        entry = system.ledger.entry("demo.mapper")
        seen.append((entry["status"], entry["failures"]))
    assert seen == [("failed", 1), ("failed", 2), ("quarantined", 3), ("quarantined", 3)], \
        "三次连败后隔离，此后失败数冻结（隔离后不再计失败）"


def test_m7_e3_producer_fault_downstream_starved(make_workbench):
    """【错误路径｜M7-E3｜正｜R-F02-405、R-F01-261】生产者故障：下游保持旧状态（缺省不崩溃），引擎主循环继续步进。"""
    faulty = make_workbench(faults=RAISE_FAULT)
    control = make_workbench()
    for _ in range(2):
        faulty.pump()
        control.pump()
    assert faulty.store.get("demo.sink") == b'{"count":0,"sum":0}', "下游保持初始状态（缺省分支）"
    assert json.loads(control.store.get("demo.sink"))["count"] > 0, "对照下游正常推进"
    assert len(faulty.engine.trace_sink.frames) == 2, "引擎主循环未中断"
    assert all(f["iteration"] == i + 1 for i, f in enumerate(faulty.engine.trace_sink.frames))


def test_m7_e4_health_panel_statuses(make_workbench):
    """【错误路径｜M7-E4｜正｜R-F01-267、R-F01-264】健康面板：逐帧状态 failed/failed/quarantined，仅故障体入账。"""
    system = make_workbench(faults=RAISE_FAULT)
    for _ in range(5):
        system.pump()
    summary = system.ledger.summary()
    assert set(summary) == {"demo.mapper"}, "账本仅登记故障体，健康体不入账"
    entry = system.ledger.entry("demo.mapper")
    assert entry["status"] == "quarantined" and entry["failures"] == 3
    assert "boom" in entry["last_error"]


def test_m7_e5_clear_faults_resume(make_workbench):
    """【错误路径｜M7-E5｜正｜R-F01-261、R-F01-145】隔离恢复：clear_faults 重挂载后 fn 恢复执行、状态恢复推进、账本清零。"""
    system = make_workbench(faults=RAISE_FAULT)
    for _ in range(3):
        system.pump()
    assert system.ledger.entry("demo.mapper")["status"] == "quarantined"
    system.clear_faults()
    mounted = system.engine.body_table["demo.mapper"]
    assert type(mounted).__name__ == "DemoMapper", "重挂载后恢复原统一体（不再包裹）"
    system.pump()
    after = system.store.get("demo.mapper")
    assert json.loads(after)["processed"] == 1, "重挂载后 fn 恢复执行（新装配首帧消化 1 条注入事件）"
    assert len(system.engine.trace_sink.frames) == 1, "重挂载后主循环继续步进"
    entry = system.ledger.entry("demo.mapper")
    assert not entry or entry.get("failures", 0) == 0, "账本清零"


def test_m7_a1_undeclared_fault_propagates(make_bare):
    """【错误路径｜M7-A1｜反｜R-F01-261】未声明故障体抛错：异常按引擎默认语义上抛，不进入 GuardedBody 隔离。"""
    class RaisingBody(Body):
        def __init__(self):
            super().__init__("plain.raiser", ["demo.in"], ["demo.out"], {"n": 0},
                             self._run, label="未声明故障体")

        def _run(self, state, events):
            raise RuntimeError("boom-xyz")

    rig = make_bare([RaisingBody()], streams=std_streams(metrics=False))
    engine = rig["engine"]
    engine.submit("demo.in", new_event("Evt", "demo.in", "s", {}))
    with pytest.raises(RuntimeError, match="boom-xyz"):
        engine.iterate()


def test_m7_a2_timeout_measured_after_completion(make_workbench):
    """【错误路径｜M7-A2｜反｜R-F01-261、R-F02-271】超时计量：deadline 在体完成后计量并标记超时（不杀死执行）。

    判定注记：设计文本「状态仍按已产出提交」与 R-F01-261/R4 溯源冲突——实现按 R 锚：超时后状态不变、
    输出丢弃（fault.py R4 语义）。本测试按 R 锚断言，冲突记入判定表。
    """
    system = make_workbench(faults=SLEEP_FAULT)
    system.pump()
    entry = system.ledger.entry("demo.mapper")
    assert entry["status"] == "failed" and entry["failures"] == 1
    assert "超时" in entry["last_error"] and "> 30.0ms" in entry["last_error"], "超时标记精确"
    calls = system.engine.trace_sink.calls.get("demo.mapper") or []
    assert calls and calls[-1]["ms"] >= 30.0, "calls.ms 记录实际耗时（> deadline）"
    assert calls[-1]["outputs"] == 0, "超时输出被丢弃"
    assert system.store.get("demo.mapper") == b'{"processed":0}', "状态不变（R4：超时不提交已产出状态）"
    assert system.store.get("demo.sink") == b'{"count":0,"sum":0}', "下游不收超时产出"


def test_m7_a3_quarantined_stops_producing(make_workbench):
    """【错误路径｜M7-A3｜反｜R-F01-261、R-F02-405】隔离体不再收发生效：持续来事件但产出恒 0，下游无该体新事件。"""
    system = make_workbench(faults=RAISE_FAULT)
    for _ in range(3):
        system.pump()
    assert system.ledger.entry("demo.mapper")["status"] == "quarantined"
    pushed_at_quarantine = system.engine.bus.stream("demo.out").stats()["pushed"]
    for _ in range(2):
        system.pump()
    stream = system.engine.bus.stream("demo.out")
    assert stream.stats()["pushed"] == pushed_at_quarantine, "隔离后下游无该体新事件"
    assert system.store.get("demo.mapper") == b'{"processed":0}', "隔离后状态冻结"
    assert system.ledger.entry("demo.mapper")["failures"] == 3, "失败数冻结不越界"
    calls = system.engine.trace_sink.calls.get("demo.mapper") or []
    assert calls and all(c["outputs"] == 0 for c in calls), "隔离期产出恒 0"

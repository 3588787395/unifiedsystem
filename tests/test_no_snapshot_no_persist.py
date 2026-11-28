# -*- coding: utf-8 -*-
"""v3-6 P0-3 任务 2.5/2.9：snapshot/persist=off 的存储、落盘、恢复与计划面。

M5（snapshot=off，编译期置空 snapshot_parts）：
  - store.ids 不含该体（引擎 _snapshot 零写入）；
  - execution-plan 的 snapshot_slots 编译期剔除该体槽位；
  - 恢复后该体不参与快照——restore_snapshots 显式给出 not_in_snapshot 提示，
    状态保持初值（不再静默跳过）。
M10（persist=off，落盘剔除）：
  - 不落盘：persist_snapshots 跳过该体、分片文件不存在；
  - 内存快照保留（store.ids 仍含该体——M10≠M5，只关落盘不关快照）；
  - 恢复后同样进入 not_in_snapshot 提示、状态保持初值。
对照面：snapshot/persist 缺省开的体全链路正常（落盘/恢复/槽位保留）。
"""

from __future__ import annotations

import copy
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import run
from config.generate import generate_artifact
from engine.time_source import BacktestClock


def _stream(name, schema, semantics="Snapshot", capacity=8):
    return {
        "name": name,
        "schema": list(schema),
        "key": "subject",
        "order": "FIFO",
        "buffer": "Bounded",
        "semantics": semantics,
        "capacity": capacity,
    }


def _dsl(sink_modules=None, sink_state=None):
    """双体数据面 + System 挂载必需系统流；sink 可声明模块开关与状态槽。"""
    dsl = {
        "version": "v1",
        "name": "no_snapshot_no_persist",
        "streams": [
            _stream("demo.in", ["demo.in"]),
            _stream("demo.out", ["demo.mapped"]),
            _stream("timer.ticks", ["timer.tick"], capacity=64),
            _stream("ctl", ["ctrl.timer.register", "ctrl.graph.switch"],
                    semantics="Command", capacity=32),
        ],
        "bodies": [
            {"id": "src", "type": "demo_mapper",
             "subscribe": ["demo.in"], "produce": ["demo.out"]},
            {"id": "sink", "type": "demo_sink",
             "subscribe": ["demo.out"], "produce": []},
        ],
    }
    if sink_modules is not None:
        dsl["bodies"][1]["modules"] = dict(sink_modules)
    if sink_state is not None:
        dsl["bodies"][1]["state"] = copy.deepcopy(sink_state)
    return dsl


def make_system(dsl):
    return run.System(
        interval=0.02,
        dsl=copy.deepcopy(dsl),
        clock=BacktestClock(0.0),
        advance_step=1.2,
    )


def _plan_snapshot_slot_ids(dsl):
    artifact = generate_artifact(dsl, "execution-plan")
    text = "\n".join(
        line for line in artifact["text"].splitlines() if not line.startswith(("#", "//"))
    )
    plan = json.loads(text)
    return {str(item["id"]) for item in plan.get("snapshot_slots", [])}


class SnapshotOffTests(unittest.TestCase):
    """M5：snapshot=off → 不入存储、计划槽位剔除、恢复提示且状态保持初值。"""

    def test_snapshot_off_excluded_from_store_and_plan_slots(self):
        dsl = _dsl(
            sink_modules={"snapshot": False},
            sink_state={"schema": {"count": "int"}},
        )
        system = make_system(dsl)
        system.pump()
        self.assertNotIn("sink", system.store.ids(),
                         "M5=off 引擎 _snapshot 零写入")
        self.assertIn("src", system.store.ids())
        slot_ids = _plan_snapshot_slot_ids(dsl)
        self.assertNotIn("sink", slot_ids,
                         "M5=off execution-plan 槽位编译期剔除")
        self.assertIn("src", slot_ids)

    def test_snapshot_off_restore_notice_and_initial_state(self):
        dsl = _dsl(
            sink_modules={"snapshot": False},
            sink_state={"schema": {"count": "int"}},
        )
        original = make_system(dsl)
        for _ in range(3):
            original.pump()  # 帧间流水：src 先消费，产出下一帧才投递到 sink
        self.assertEqual(2, original.engine.body_table["sink"].state["count"])
        with tempfile.TemporaryDirectory() as tmp:
            original.persist_snapshots(tmp)
            fresh = make_system(dsl)
            restored = fresh.restore_snapshots(tmp)
        notices = {item["id"] for item in restored["not_in_snapshot"]}
        self.assertIn("sink", notices,
                      "恢复显式提示不参与快照的体")
        self.assertNotIn("src", notices)
        sink = fresh.engine.body_table["sink"]
        self.assertEqual(0, sink.state["count"],
                         "M5=off 恢复后状态为初值")
        self.assertEqual(3, fresh.engine.body_table["src"].state["processed"],
                         "开态体照常恢复")
        note = next(item for item in restored["not_in_snapshot"]
                    if item["id"] == "sink")
        self.assertIn("初值", note["note"])


class PersistOffTests(unittest.TestCase):
    """M10：persist=off → 不落盘（内存快照保留）、恢复提示且状态保持初值。"""

    def test_persist_off_skips_disk_keeps_memory_snapshot(self):
        dsl = _dsl(sink_modules={"persist": False})
        system = make_system(dsl)
        system.pump()
        self.assertIn("sink", system.store.ids(),
                      "M10≠M5：内存快照保留（只关落盘）")
        with tempfile.TemporaryDirectory() as tmp:
            result = system.persist_snapshots(tmp)
            persisted = {record["body_id"] for record in result["records"]}
            self.assertNotIn("sink", persisted)
            self.assertIn("src", persisted)
            self.assertFalse(
                os.path.isfile(os.path.join(tmp, "parts", "sink.json")),
                "M10=off 分片文件不落盘")
            self.assertTrue(
                os.path.isfile(os.path.join(tmp, "parts", "src.json")))

    def test_persist_off_restore_notice_and_initial_state(self):
        dsl = _dsl(sink_modules={"persist": False})
        original = make_system(dsl)
        for _ in range(3):
            original.pump()
        self.assertEqual(2, original.engine.body_table["sink"].state["count"])
        with tempfile.TemporaryDirectory() as tmp:
            original.persist_snapshots(tmp)
            fresh = make_system(dsl)
            restored = fresh.restore_snapshots(tmp)
        notices = {item["id"] for item in restored["not_in_snapshot"]}
        self.assertIn("sink", notices,
                      "persist=off 未落盘，恢复显式提示")
        self.assertEqual(0, fresh.engine.body_table["sink"].state["count"],
                         "M10=off 恢复后状态为初值")
        self.assertEqual(3, fresh.engine.body_table["src"].state["processed"])


class CombinedOffTests(unittest.TestCase):
    """snapshot+persist 双关：双面效果叠加（存储剔除 + 落盘跳过）。"""

    def test_snapshot_and_persist_off_combined(self):
        dsl = _dsl(
            sink_modules={"snapshot": False, "persist": False},
            sink_state={"schema": {"count": "int"}},
        )
        system = make_system(dsl)
        system.pump()
        self.assertNotIn("sink", system.store.ids(),
                         "snapshot=off 主导：不进存储")
        self.assertEqual({"sink"}, system._persist_skip_ids(),
                         "persist=off 主导：落盘剔除集")
        with tempfile.TemporaryDirectory() as tmp:
            result = system.persist_snapshots(tmp)
            persisted = {record["body_id"] for record in result["records"]}
            self.assertNotIn("sink", persisted)
            self.assertFalse(
                os.path.isfile(os.path.join(tmp, "parts", "sink.json")))
        slot_ids = _plan_snapshot_slot_ids(dsl)
        self.assertNotIn("sink", slot_ids)


class BaselineOnTests(unittest.TestCase):
    """对照面：双开关缺省开的体全链路正常（存储/落盘/恢复/计划槽位）。"""

    def test_default_on_full_roundtrip(self):
        dsl = _dsl()
        original = make_system(dsl)
        for _ in range(3):
            original.pump()
        self.assertIn("sink", original.store.ids())
        self.assertEqual(set(), original._persist_skip_ids())
        with tempfile.TemporaryDirectory() as tmp:
            original.persist_snapshots(tmp)
            fresh = make_system(dsl)
            restored = fresh.restore_snapshots(tmp)
            self.assertTrue(
                os.path.isfile(os.path.join(tmp, "parts", "sink.json")))
            self.assertEqual(
                2, fresh.engine.body_table["sink"].state["count"],
                "开态体恢复后状态回放")
            # 任务 6（R1 单一数据通道）：装配侧基础设施体 sys.monitor/replay
            # 快照部件为空（聚合态不落盘，随 sys.metrics 通道每帧重建），
            # 恒出现在恢复提示列表；业务体（src/sink）全开，不占提示条目
            # （replay 为数据管线体，数据域 id 无 sys. 前缀——spec.md:120）。
            # 任务 12（P1-12 AI 面板）增补 ai_gateway：AI 工具网关体快照部件
            # 同空投递（state 含墙钟 last_at，MonitorBody 先例），入提示列表。
            notices = restored["not_in_snapshot"]
            self.assertEqual(
                {"sys.monitor", "replay", "ai_gateway"},
                {item["id"] for item in notices},
                "全开图恢复提示仅剩基础设施体")
            for item in notices:
                self.assertEqual(
                    "该体不参与快照，恢复后状态为初值", item["note"])
        slot_ids = _plan_snapshot_slot_ids(dsl)
        self.assertIn("sink", slot_ids)
        self.assertIn("src", slot_ids)


if __name__ == "__main__":
    unittest.main()

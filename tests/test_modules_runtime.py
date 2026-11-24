# -*- coding: utf-8 -*-
"""v3-6 P0-3 任务 2.2–2.5/2.8/2.10：M1–M11 运行期真实生效（doc B §3.2）。

零成本 = 编译期不生成，非运行期 if：每个模块键的关闭在 compile_graph/
run.System 装配期消解为空表/空包装，测试断言「关闭后的运行期可观测量」：
  M1 subscribe=off → 订阅表零条目（engine.subscription_table 不含该体）；
  M2 produce=off → 产出/出类清空 + _produce_off 包装：下游 0 事件、状态演化保留；
  M3 timers=off → 定时注册清空（timer_registrations/timer_specs）、堆不含该体；
  M4 children=off → 合法化：编译产无子体叶子体（子体数 0，非复合实例）；
  M5 snapshot=off → snapshot_parts 空、store.ids 不含该体；
  M6 migration=off 与迁移声明互斥 → ConfigError（含体 id）；
  M7 observe=off → sys.metrics 无该体条目（source==<id> 计 0）；on → 计 >0；
  M8 view=off → view.changed 零产出（change_stream 置空、包装滤除）；
  M9 ui=off → headless-script 产物保留该体（体级声明，ui 包目标另行）；
  M10 persist=off → 不落盘（分片文件缺失）但内存快照保留；
  M11 control=off → 不接线 sys.control（订阅摘除）。
"""

from __future__ import annotations

import copy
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
from config.graph import ConfigError, compile_graph
from engine.envelope import new_event
from engine.time_source import BacktestClock
from sdk.composite import CompositeBody


def _stream(name, schema, buffer="Bounded", semantics="Snapshot", capacity=8):
    return {
        "name": name,
        "schema": list(schema),
        "key": "subject",
        "order": "FIFO",
        "buffer": buffer,
        "semantics": semantics,
        "capacity": capacity,
    }


def _metrics_stream():
    return _stream("sys.metrics", ["Mtr"], buffer="Latest",
                   semantics="Command", capacity=64)


def _control_stream():
    return _stream("sys.control", ["sys.control"], buffer="Latest",
                   semantics="Command", capacity=64)


def _system_streams():
    """System 挂载必需系统流：TimerControlBody 订阅 ctl、产出 timer.ticks。"""
    return [
        _stream("timer.ticks", ["timer.tick"], capacity=64),
        _stream("ctl", ["ctrl.timer.register", "ctrl.graph.switch"],
                semantics="Command", capacity=32),
    ]


def _base_dsl():
    """最小双体数据面：src（mapper）demo.in→demo.out，sink 订阅 demo.out。"""
    return {
        "version": "v1",
        "name": "modules_runtime",
        "streams": [
            _stream("demo.in", ["demo.in"]),
            _stream("demo.out", ["demo.mapped", "view.changed"]),
            *_system_streams(),
        ],
        "bodies": [
            {"id": "src", "type": "demo_mapper",
             "subscribe": ["demo.in"], "produce": ["demo.out"]},
            {"id": "sink", "type": "demo_sink",
             "subscribe": ["demo.out"], "produce": []},
        ],
    }


def _composite_dsl(modules=None, with_timers=True):
    """复合体图：comp 内含 mapper 子体；timers 声明 interval=9999（注册可观、
    测试期内不触发，避免复合体定时触发路径与本文件断言耦合）。"""
    dsl = {
        "version": "v1",
        "name": "modules_runtime_comp",
        "streams": [
            _stream("demo.in", ["demo.in"]),
            _stream("demo.out", ["demo.mapped"]),
            _stream("timer.ticks", ["timer.tick", "demo.scan"]),
            _stream("ctl", ["ctrl.timer.register", "ctrl.graph.switch"],
                    semantics="Command", capacity=32),
        ],
        "bodies": [
            {
                "id": "comp",
                "type": "composite",
                "children": [
                    {"id": "comp.src", "type": "demo_mapper",
                     "subscribe": ["demo.in"], "produce": ["demo.out"]},
                ],
            },
        ],
    }
    if with_timers:
        dsl["bodies"][0]["timers"] = [{"kind": "demo.scan", "interval": 9999.0}]
    if modules is not None:
        dsl["bodies"][0]["modules"] = dict(modules)
    return dsl


def _view_dsl(modules=None):
    """界面体图：view 订阅 ui.command 产出 demo.out（view.changed）。"""
    dsl = {
        "version": "v1",
        "name": "modules_runtime_view",
        "streams": [
            _stream("ui.command", ["view.layout", "view.deck", "view.reset"]),
            _stream("demo.out", ["view.changed"]),
            *_system_streams(),
        ],
        "bodies": [
            {
                "id": "view",
                "type": "view",
                "params": {"command_stream": "ui.command",
                           "change_stream": "demo.out"},
            },
        ],
    }
    if modules is not None:
        dsl["bodies"][0]["modules"] = dict(modules)
    return dsl


def make_system(dsl):
    return run.System(
        interval=0.02,
        dsl=copy.deepcopy(dsl),
        clock=BacktestClock(0.0),
        advance_step=1.2,
    )


class M1SubscribeOffTests(unittest.TestCase):
    """M1：subscribe=off → 订阅清空 + 订阅表零条目。"""

    def test_subscribe_off_clears_subscribe_and_table_entries(self):
        dsl = _base_dsl()
        dsl["bodies"][1]["modules"] = {"subscribe": False}
        system = make_system(dsl)
        sink = system.engine.body_table["sink"]
        src = system.engine.body_table["src"]
        self.assertEqual([], sink.subscribe, "M1=off 订阅清空")
        self.assertNotIn("sink", system.engine.subscription_table["demo.out"],
                         "M1=off 不占订阅表条目")
        self.assertIn("src", system.engine.subscription_table["demo.in"],
                      "M1 缺省开体照常入表")


class M2ProduceOffTests(unittest.TestCase):
    """M2：produce=off → 产出/出类清空 + _produce_off 包装：下游 0 事件、状态演化保留。"""

    def test_produce_off_clears_produce_and_wraps_fn(self):
        dsl = _base_dsl()
        dsl["bodies"][0]["modules"] = {"produce": False}
        system = make_system(dsl)
        src = system.engine.body_table["src"]
        self.assertEqual([], src.produce)
        self.assertEqual([], src.out_kinds)
        self.assertEqual("_produce_off", src.fn.__name__, "编译期包装，非运行期 if")
        state, outs = src.fn({"processed": 0}, [new_event("Evt", "demo.in", "a", {"n": 1})])
        self.assertEqual(1, state["processed"], "状态演化保留")
        self.assertEqual([], outs, "产出事件被包装丢弃")

    def test_produce_off_downstream_receives_zero_events(self):
        dsl = _base_dsl()
        dsl["bodies"][0]["modules"] = {"produce": False}
        system = make_system(dsl)
        system.pump()
        self.assertEqual(0, system.bus.stream("demo.out").stats()["pushed"],
                         "M2=off 下游流 0 事件")
        self.assertEqual(1, system.engine.body_table["src"].state["processed"],
                         "状态演化保留（包装只丢输出，不丢演化）")
        self.assertEqual(0, system.engine.body_table["sink"].state["count"],
                         "下游 sink 未收到任何事件")


class M3TimersOffTests(unittest.TestCase):
    """M3：timers=off → 注册清空（两条路径）+ 堆不含该体；on → 堆注册可观。"""

    def test_timers_off_strips_registrations_and_heap_excludes(self):
        dsl = _composite_dsl(modules={"timers": False}, with_timers=True)
        system = make_system(dsl)
        comp = system.engine.body_table["comp"]
        self.assertEqual([], comp.timers, "M3=off 节点 timers 声明编译期剔除")
        self.assertEqual([], comp.timer_registrations())
        self.assertEqual([], comp.timer_specs)
        entries = [e for e in system.timer.entries() if str(e.get("body")) == "comp"]
        self.assertEqual([], entries, "M3=off 不占定时器堆")

    def test_timers_on_registers_heap_entries(self):
        dsl = _composite_dsl(modules={"timers": True}, with_timers=True)
        system = make_system(dsl)
        comp = system.engine.body_table["comp"]
        self.assertTrue(comp.timer_registrations(), "M3=on 注册非空")
        self.assertEqual(1, len(comp.timers))
        entries = [e for e in system.timer.entries() if str(e.get("body")) == "comp"]
        self.assertEqual(1, len(entries), "M3=on 占定时器堆一条")
        self.assertEqual("comp::demo.scan", entries[0].get("kind"),
                         "复合体定时按体代理注册（<体 id>::<kind>）")


class M4ChildrenOffTests(unittest.TestCase):
    """M4：children=off → 合法化（不再 ConfigError）：编译产无子体叶子体。"""

    def test_children_off_compiles_leaf_with_zero_children(self):
        dsl = _composite_dsl(modules={"children": False})
        system = make_system(dsl)
        comp = system.engine.body_table["comp"]
        self.assertNotIsInstance(comp, CompositeBody, "M4=off 不构造复合实例")
        self.assertEqual([], getattr(comp, "children", None) or [],
                         "子体数 0")
        self.assertEqual("composite", getattr(comp, "dsl_type", ""),
                         "dsl_type 保留 composite（设计器镜像来源）")
        self.assertEqual({"children": False}, comp.modules)

    def test_children_on_keeps_composite_children(self):
        dsl = _composite_dsl(modules={"children": True})
        system = make_system(dsl)
        comp = system.engine.body_table["comp"]
        self.assertIsInstance(comp, CompositeBody)
        self.assertEqual(1, len(comp.children), "M4 缺省开子体保留")


class M5SnapshotOffTests(unittest.TestCase):
    """M5：snapshot=off → snapshot_parts 空、store.ids 不含该体。"""

    def test_snapshot_off_empty_parts_and_store_exclusion(self):
        dsl = _base_dsl()
        dsl["bodies"][1]["state"] = {"schema": {"count": "int"}}
        dsl["bodies"][1]["modules"] = {"snapshot": False}
        system = make_system(dsl)
        sink = system.engine.body_table["sink"]
        self.assertEqual({}, sink.snapshot_parts(sink.state),
                         "M5=off 快照分片编译期置空")
        system.pump()
        self.assertNotIn("sink", system.store.ids(),
                         "M5=off 不进状态存储")
        self.assertIn("src", system.store.ids(), "缺省开体照常入存储")


class M6MigrationOffTests(unittest.TestCase):
    """M6：migration=off 与迁移声明互斥 → ConfigError（含体 id）；仅 version 合法。"""

    def test_migration_off_with_decl_raises_config_error(self):
        dsl = _base_dsl()
        dsl["bodies"][1]["state"] = {
            "version": "1.0.0",
            "migration": [{"from": "0.9.0", "to": "1.0.0"}],
        }
        dsl["bodies"][1]["modules"] = {"migration": False}
        with self.assertRaises(ConfigError) as ctx:
            compile_graph(dsl)
        message = str(ctx.exception)
        self.assertIn("sink", message, "ConfigError 必含体 id")
        self.assertIn("migration=off 与迁移声明互斥", message)

    def test_migration_off_with_version_only_is_legal(self):
        dsl = _base_dsl()
        dsl["bodies"][1]["state"] = {"version": "1.0.0"}
        dsl["bodies"][1]["modules"] = {"migration": False}
        compiled = compile_graph(dsl)
        self.assertIn("sink", [body.id for body in compiled.bodies])


class M7ObserveTests(unittest.TestCase):
    """M7：observe=off → sys.metrics 无该体条目；on → 每拍一条 MetricEvent（source=体 id）。"""

    def test_observe_off_zero_metrics_entries(self):
        dsl = _base_dsl()
        dsl["streams"].append(_metrics_stream())
        dsl["bodies"][0]["modules"] = {"observe": False}
        dsl["bodies"][1]["modules"] = {"observe": True}
        system = make_system(dsl)
        src = system.engine.body_table["src"]
        self.assertNotIn("sys.metrics", src.produce, "M7=off 不接线 sys.metrics")
        self.assertNotIn("Mtr", getattr(src, "out_kinds", None) or [])
        self.assertNotEqual("_observe", src.fn.__name__, "M7=off 编译期不包装")
        # 任务 6（R1）：引擎级指标（source="engine"）恒发布，sys.metrics 流推送
        # 计数不再为 0；M7=off 的体级可观测量改为——直调 fn 不产 Mtr 事件。
        state, outs = src.fn({"processed": 0}, [])
        self.assertEqual(
            [], [event for event in outs if event.kind == "Mtr"],
            "M7=off sys.metrics 中 source==src 的条目计 0",
        )
        system.pump()
        self.assertNotIn(
            "src", system.monitor_body.state.get("bodies") or {},
            "M7=off 聚合体体级槽无 src 条目",
        )

    def test_observe_on_emits_metric_with_source(self):
        dsl = _base_dsl()
        dsl["streams"].append(_metrics_stream())
        dsl["bodies"][0]["modules"] = {"observe": True}
        system = make_system(dsl)
        src = system.engine.body_table["src"]
        self.assertIn("sys.metrics", src.produce)
        self.assertIn("Mtr", src.out_kinds)
        self.assertEqual("_observe", src.fn.__name__, "编译期包装，非运行期 if")
        state, outs = src.fn({"processed": 0}, [])
        metric = outs[-1]
        self.assertEqual("Mtr", metric.kind)
        self.assertEqual("src", metric.subject)
        self.assertEqual("src", metric.payload["source"])
        system.pump()
        self.assertGreater(
            system.bus.stream("sys.metrics").stats()["pushed"], 0,
            "M7=on sys.metrics 中 source==src 的条目计 >0")


class M8ViewOffTests(unittest.TestCase):
    """M8：view=off → view.changed 零产出（change_stream 置空 + 包装滤除）。"""

    def test_view_off_strips_change_stream_and_outputs(self):
        dsl = _view_dsl(modules={"view": False})
        system = make_system(dsl)
        view = system.engine.body_table["view"]
        self.assertEqual("", view.change_stream, "M8=off change_stream 置空")
        self.assertNotIn("demo.out", view.produce, "产出摘除")
        self.assertNotIn("view.changed", getattr(view, "out_kinds", None) or [])
        system.submit_event("ui.command", "view.deck", "view", {"mode": "rows"})
        system.step()
        self.assertEqual(0, system.bus.stream("demo.out").stats()["pushed"],
                         "M8=off 渲染快照事件零产出")
        self.assertEqual(1, view.state["revisions"],
                         "视图状态照常入账（只关产出，不关状态）")

    def test_view_on_emits_view_changed(self):
        dsl = _view_dsl(modules={"view": True})
        system = make_system(dsl)
        system.submit_event("ui.command", "view.deck", "view", {"mode": "rows"})
        system.step()
        self.assertGreater(
            system.bus.stream("demo.out").stats()["pushed"], 0,
            "M8 缺省开：view.changed 照常产出")


class M9UiOffTests(unittest.TestCase):
    """M9：ui=off → 体级声明合法 + headless-script 产物保留该体（ui 包目标另行）。"""

    def test_ui_off_headless_script_retains_body(self):
        dsl = _base_dsl()
        dsl["bodies"][1]["modules"] = {"ui": False}
        system = make_system(dsl)
        sink = system.engine.body_table["sink"]
        self.assertFalse(sink.modules["ui"])
        artifact = generate_artifact(dsl, "headless-script")
        self.assertIn("sink", artifact["text"],
                      "M9=off 的体保留在无 UI 单文件脚本（headless 部署不剔除体）")
        self.assertEqual("headless-script", artifact["target"])


class M10PersistOffTests(unittest.TestCase):
    """M10：persist=off → 不落盘（分片文件缺失）但内存快照保留。"""

    def test_persist_off_skips_disk_keeps_store(self):
        dsl = _base_dsl()
        dsl["bodies"][1]["modules"] = {"persist": False}
        system = make_system(dsl)
        system.pump()
        self.assertEqual({"sink"}, system._persist_skip_ids(),
                         "M10 剔除集精确为 persist=off 体")
        self.assertIn("sink", system.store.ids(),
                      "M10≠M5：内存快照保留（只关落盘）")
        with tempfile.TemporaryDirectory() as tmp:
            result = system.persist_snapshots(tmp)
            persisted = {record["body_id"] for record in result["records"]}
            self.assertNotIn("sink", persisted, "M10=off 不落盘")
            self.assertIn("src", persisted, "缺省开体照常落盘")
            self.assertFalse(
                os.path.isfile(os.path.join(tmp, "parts", "sink.json")),
                "关闭体的分片文件不存在")
            self.assertTrue(
                os.path.isfile(os.path.join(tmp, "parts", "src.json")),
                "开态体的分片文件存在")


class M11ControlWiringTests(unittest.TestCase):
    """M11：control=off → 不接线 sys.control；缺省开体照常接线。"""

    def test_control_off_unwires_sys_control(self):
        dsl = _base_dsl()
        dsl["streams"].append(_control_stream())
        dsl["bodies"][1]["modules"] = {"control": False}
        system = make_system(dsl)
        sink = system.engine.body_table["sink"]
        src = system.engine.body_table["src"]
        self.assertNotIn("sys.control", sink.subscribe,
                         "M11=off 不接受 Control 事件")
        self.assertIn("sys.control", src.subscribe,
                      "缺省开体照常接线 sys.control")


if __name__ == "__main__":
    unittest.main()

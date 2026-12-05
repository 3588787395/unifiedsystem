# -*- coding: utf-8 -*-
"""任务 8（P8/H24）：Dashboard/Log/DynamicGraph 三视图体实例化。

doc A §7.1-§7.3（docs/deepseek_txt_20261123_361760.txt :238-271）三枚 view 类型
体实例入 BUSINESS_DSL（TYPE_FACTORIES 不动、115 计数不变）：
  §7.1 指标看板（:242-247）——订阅 MetricEvent/PoolEvent/FillEvent → 产
       RenderSnapshotEvent；:249「看板不直接读引擎内部，不另建数据通道」；
  §7.2 审计日志（:253-258）——订阅任意审计相关流 → 产 LogRecordEvent；
  §7.3 行情动态图（:264-269）——订阅 FieldEvent/AttentionEvent/PoolEvent/
       TimerEvent → 产 RenderSnapshotEvent；:271「动态图不随机动画。它消费
       真实事件，纯视觉状态不影响回测。」——无事件输入状态不变。

判据 1-5（.trae/specs/close-audit-warnings-v3-7/tasks.md :109-113）：
  1) DSL 三枚 view 体逐字段与 doc A §7.1-7.3 一致；
  2) 事件注入 → 角色字面产出；无事件输入 → 状态原对象返回（doc A:271 逐字）；
  3) M8（modules.view）体级关闭 → change_stream 置空、快照部件往返一致；
  4) 删除检验：摘除三体与 view.render 后旧口径（91 体）复原、图可编译；
  5) UI 三面板数据源来自体输出（string-level：观测面不再直读 /api/telemetry）。
"""

import copy
import functools
import json
import os
import re
import unittest

from bodies.view import VIEW_ROLE_KINDS, ViewBody
from config.business_graph import BUSINESS_DSL
from config.catalog import CARDS
from config.graph import TYPE_FACTORIES, compile_graph
from engine.envelope import new_event
from engine.store import StateStore
from engine.time_source import BacktestClock
from run import System
from runtime.streams import XProcBus

OPS_JS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "ui", "ops.js")

_VIEW_BODY_IDS = ("view.dashboard", "view.log", "view.dynamic_graph")


def _dsl_with_module(body_ids, module, value=False):
    """体级模块开关：深拷贝 DSL 后给指定体节点加 modules={module: value}。"""
    dsl = copy.deepcopy(BUSINESS_DSL)
    wanted = set(body_ids)
    for node in dsl["bodies"]:
        if str(node.get("id")) in wanted:
            node["modules"] = dict(node.get("modules") or {})
            node["modules"][module] = value
    return dsl


class ViewBodiesDslContractTests(unittest.TestCase):
    """判据 1：DSL 三枚 view 体与 doc A §7.1-§7.3 逐字段一致。"""

    def _node(self, body_id):
        node = next(
            (n for n in BUSINESS_DSL["bodies"] if str(n.get("id")) == body_id), None
        )
        self.assertIsNotNone(node, body_id)
        return node

    def test_dashboard_body_matches_doc_a_7_1(self):
        """§7.1（:242-247）：看板订阅 Metric/Pool/Fill，产 RenderSnapshotEvent。"""
        node = self._node("view.dashboard")
        self.assertEqual("view", node["type"])
        self.assertEqual("指标看板", node["label"])
        # doc A :243-244 MetricEvent→sys.metrics（引擎级 Mtr）、PoolEvent→
        # pool.snapshot、FillEvent→fill.report（其余「...」由布局配置静态承接）
        self.assertEqual(
            ["sys.metrics", "pool.snapshot", "fill.report"], node["subscribe"]
        )
        self.assertEqual(["view.render"], node["produce"])
        self.assertEqual("dashboard", node["params"]["view_role"])
        self.assertEqual("RenderSnapshotEvent", VIEW_ROLE_KINDS["dashboard"])

    def test_log_body_matches_doc_a_7_2(self):
        """§7.2（:253-258）：日志订阅审计流（order.audit，DSL 唯一审计流），产 LogRecordEvent。"""
        node = self._node("view.log")
        self.assertEqual("view", node["type"])
        self.assertEqual("审计日志", node["label"])
        self.assertEqual(["order.audit"], node["subscribe"])
        self.assertEqual(["view.render"], node["produce"])
        self.assertEqual("log", node["params"]["view_role"])
        self.assertEqual(200, node["params"]["rotation"])
        self.assertEqual("LogRecordEvent", VIEW_ROLE_KINDS["log"])

    def test_dynamic_graph_body_matches_doc_a_7_3(self):
        """§7.3（:264-269）：动态图订阅 Field/Attention/Pool/Timer，产 RenderSnapshotEvent。"""
        node = self._node("view.dynamic_graph")
        self.assertEqual("view", node["type"])
        self.assertEqual("行情动态图", node["label"])
        # doc A :265-267 FieldEvent→field.update、AttentionEvent→signal.ranking
        # （:267 全文唯一注意力条目，映射最近注意力分配流——披露于审计报告）、
        # PoolEvent→pool.snapshot、TimerEvent→timer.ticks（ports 限定 subject）
        self.assertEqual(
            ["field.update", "signal.ranking", "pool.snapshot", "timer.ticks"],
            node["subscribe"],
        )
        self.assertEqual(["view.render"], node["produce"])
        self.assertEqual("dynamic_graph", node["params"]["view_role"])
        self.assertEqual(
            {"in": {"timer.ticks": {"subjects": ["view.dynamic_graph"]}}},
            node.get("ports"),
        )
        self.assertEqual("RenderSnapshotEvent", VIEW_ROLE_KINDS["dynamic_graph"])

    def test_view_render_stream_spec(self):
        """view.render 流契约：双 kind schema、subject 键、Latest 缓冲、Snapshot 语义。"""
        spec = next(
            s for s in BUSINESS_DSL["streams"] if s["name"] == "view.render"
        )
        self.assertEqual(
            {"RenderSnapshotEvent", "LogRecordEvent"}, set(spec["schema"])
        )
        self.assertEqual("subject", spec["key"])
        self.assertEqual("FIFO", spec["order"])
        self.assertEqual("Latest", spec["buffer"])
        self.assertEqual("Snapshot", spec["semantics"])
        self.assertEqual(64, spec["capacity"])

    def test_type_factories_untouched_115(self):
        """判据 1 边界：TYPE_FACTORIES 不动、115 计数不变（§4-3 裁决）。"""
        self.assertEqual(115, len(TYPE_FACTORIES))
        self.assertIn("view", TYPE_FACTORIES)
        self.assertNotIn("dashboard", TYPE_FACTORIES)
        self.assertNotIn("log", TYPE_FACTORIES)
        self.assertNotIn("dynamic_graph", TYPE_FACTORIES)

    def test_compiled_bodies_and_cards_count_94(self):
        """编译产物：94 体；目录 94 卡（三视图体列 metrics、角色 view）。"""
        compiled = compile_graph(BUSINESS_DSL, expand=False, eliminate_pure=True)
        self.assertEqual(94, len(list(compiled.bodies)))
        self.assertEqual(94, len(CARDS))
        by_id = {card["id"]: card for card in CARDS}
        for body_id in _VIEW_BODY_IDS:
            self.assertIn(body_id, by_id)
            self.assertEqual("metrics", by_id[body_id]["column"])
            self.assertEqual("view", by_id[body_id]["role"])
        self.assertEqual(["view.render"], list(
            {s.name for s in compiled.streams} & {"view.render"}
        ))


class ViewBodiesBehaviorTests(unittest.TestCase):
    """判据 2：事件注入 → 角色字面产出；无事件输入 → 状态不变（doc A:271）。"""

    def _system(self):
        return System(
            clock=BacktestClock(0.0), advance_step=1.2, dsl=BUSINESS_DSL
        )

    def test_metric_frames_drive_dashboard_render_snapshot(self):
        """指标事件帧 → DashboardBody 产 RenderSnapshotEvent（指标快照入账）。"""
        system = self._system()
        for _ in range(3):
            system.pump()
        dash = system.engine.body_table["view.dashboard"]
        self.assertGreater(dash.state["revisions"], 0)
        # 引擎级 Mtr（kind=Mtr、subject=engine）按 kind|subject 键入账
        self.assertIn("Mtr|engine", dash.state["metric_snapshot"])
        renders = [
            event
            for event in system.bus.peek("view.render")
            if event.kind == "RenderSnapshotEvent" and event.subject == "view.dashboard"
        ]
        self.assertGreater(len(renders), 0)
        payload = renders[-1].payload
        self.assertEqual(payload["revisions"], dash.state["revisions"])
        self.assertIn("metric_snapshot", payload)
        self.assertIn("layout_config", payload)

    def test_audit_event_drives_log_record_event(self):
        """审计事件 → LogBody 产 LogRecordEvent（日志缓冲入账）。"""
        system = self._system()
        result = system.submit_event(
            "order.audit", "order.audit", subject="risk.gate", payload={"rule": "t"}
        )
        self.assertTrue(result["ok"])
        system.pump()
        log = system.engine.body_table["view.log"]
        self.assertEqual(1, log.state["revisions"])
        self.assertEqual(1, len(log.state["log_buffer"]))
        row = log.state["log_buffer"][0]
        self.assertEqual("order.audit", row["kind"])
        self.assertEqual("risk.gate", row["subject"])
        records = [
            event
            for event in system.bus.peek("view.render")
            if event.kind == "LogRecordEvent" and event.subject == "view.log"
        ]
        self.assertGreater(len(records), 0)
        payload = records[-1].payload
        self.assertEqual(1, payload["revisions"])
        self.assertEqual(1, len(payload["records"]))
        self.assertEqual(1, payload["buffer_size"])

    def test_field_and_timer_events_drive_dynamic_graph_snapshot(self):
        """Field/Timer 事件 → DynamicGraphBody 更新视觉状态并产快照。"""
        system = self._system()
        result = system.submit_event(
            "field.update", "field.update", subject="factor.momentum",
            payload={"value": 1.5},
        )
        self.assertTrue(result["ok"])
        for _ in range(3):
            system.pump()
        graph_body = system.engine.body_table["view.dynamic_graph"]
        self.assertGreater(graph_body.state["revisions"], 0)
        self.assertGreater(graph_body.state["animation_state"]["frames"], 0)
        # 真实事件入账：field.update 粒子 + timer/pool 主体（不随机动画）
        self.assertIn("factor.momentum", graph_body.state["particle_positions"])
        self.assertTrue(graph_body.state["particle_positions"])
        renders = [
            event
            for event in system.bus.peek("view.render")
            if event.kind == "RenderSnapshotEvent"
            and event.subject == "view.dynamic_graph"
        ]
        self.assertGreater(len(renders), 0)
        payload = renders[-1].payload
        self.assertEqual(payload["revisions"], graph_body.state["revisions"])
        self.assertIn("particle_positions", payload)
        self.assertIn("animation_state", payload)

    def test_no_input_state_unchanged_doc_a_271(self):
        """doc A:271 逐字断言：无事件输入时状态原对象返回（三角色一致）。"""
        for role in ("dashboard", "log", "dynamic_graph"):
            body = ViewBody(
                "t.view", command_stream="t.in", change_stream="t.out",
                view_role=role,
            )
            state, out = body.fn(body.state, [])
            self.assertIs(state, body.state, role)  # 不动、不复制
            self.assertEqual([], out, role)  # 不产出：不随机动画

    def test_body_level_metrics_not_ingested(self):
        """体级 Mtr（payload.source≠engine）不入看板账——恢复重放确定性口径。"""
        body = ViewBody(
            "t.dash", command_stream="t.in", change_stream="t.out",
            view_role="dashboard",
        )
        body.state, _ = body.fn(body.state, [
            new_event("Evt", "Mtr", "data.market_source", {
                "source": "data.market_source", "bars": 32,
            }, {"origin": "test"}, ts=1.0),
        ])
        self.assertEqual({}, body.state["metric_snapshot"])
        self.assertEqual(0, body.state["revisions"])


class ModuleSwitchViewTests(unittest.TestCase):
    """判据 3：M8（modules.view）体级关闭 → change_stream 置空、快照部件往返一致。"""

    def test_m8_off_single_body_only(self):
        """逐体生效：仅关 view.log → log 的 change_stream 置空、其余两体不变。"""
        dsl = _dsl_with_module(["view.log"], "view", False)
        compiled = compile_graph(dsl, expand=False, eliminate_pure=True)
        log = next(b for b in compiled.bodies if b.id == "view.log")
        self.assertEqual("", log.change_stream)
        self.assertEqual([], log.produce)
        dash = next(b for b in compiled.bodies if b.id == "view.dashboard")
        graph_body = next(b for b in compiled.bodies if b.id == "view.dynamic_graph")
        self.assertEqual("view.render", dash.change_stream)
        self.assertEqual(["view.render"], dash.produce)
        self.assertEqual("view.render", graph_body.change_stream)
        self.assertEqual(["view.render"], graph_body.produce)

    def test_m8_off_all_three_change_streams_closed(self):
        """三体同关：change_stream 全置空、produce 摘除 view.render。"""
        dsl = _dsl_with_module(list(_VIEW_BODY_IDS), "view", False)
        compiled = compile_graph(dsl, expand=False, eliminate_pure=True)
        for body_id in _VIEW_BODY_IDS:
            body = next(b for b in compiled.bodies if b.id == body_id)
            self.assertEqual("", body.change_stream, body_id)
            self.assertNotIn("view.render", body.produce, body_id)

    def test_m8_off_emits_nothing_to_view_render(self):
        """M8 关后跑帧：view.render 无新推送（渲染快照事件零产出）。"""
        dsl = _dsl_with_module(list(_VIEW_BODY_IDS), "view", False)
        system = System(clock=BacktestClock(0.0), advance_step=1.2, dsl=dsl)
        render = system.bus.stream("view.render")  # 无产者流仍声明（M8 只关产边）
        before = render.stats()["pushed"]
        for _ in range(4):
            system.pump()
        self.assertEqual(before, render.stats()["pushed"])
        self.assertEqual([], system.bus.peek("view.render"))

    def test_m8_off_snapshot_parts_roundtrip(self):
        """快照部件往返一致：三体部件入 store 读回字节相等（M8 关不关快照）。"""
        dsl = _dsl_with_module(list(_VIEW_BODY_IDS), "view", False)
        compiled = compile_graph(dsl, expand=False, eliminate_pure=True)
        store = StateStore()
        for body_id in _VIEW_BODY_IDS:
            body = next(b for b in compiled.bodies if b.id == body_id)
            parts = body.snapshot_parts(body.state)
            self.assertTrue(parts, body_id)
            for part_id, data in parts.items():
                store.put(part_id, data)
        for body_id in _VIEW_BODY_IDS:
            body = next(b for b in compiled.bodies if b.id == body_id)
            self.assertEqual(
                body.serialize(body.state), store.get(body_id), body_id
            )
            # JSON 可序列化（落盘恢复通道）
            json.loads(body.serialize(body.state))


class DeletionAndUiSourceTests(unittest.TestCase):
    """判据 4/5：删除检验（旧口径复原）；UI 三面板数据源来自体输出。"""

    def test_deletion_restores_legacy_counts(self):
        """删除检验：摘三体＋view.render → 91 体、流复原，图可编译。"""
        dsl = copy.deepcopy(BUSINESS_DSL)
        dsl["bodies"] = [
            node for node in dsl["bodies"]
            if str(node.get("id")) not in _VIEW_BODY_IDS
        ]
        dsl["streams"] = [
            spec for spec in dsl["streams"] if spec["name"] != "view.render"
        ]
        compiled = compile_graph(dsl, expand=False, eliminate_pure=True)
        self.assertEqual(91, len(list(compiled.bodies)))
        # 91 体口径：DSL 99 流＋builtin sys.metrics＝编译 100
        self.assertEqual(100, len([s.name for s in compiled.streams]))
        system = System(clock=BacktestClock(0.0), advance_step=1.2, dsl=dsl)
        for _ in range(2):
            system.pump()
        self.assertEqual(2, system.engine.iteration)

    def test_ui_observe_face_consumes_body_view_output(self):
        """判据 5（string-level）：观测面三面板不再直读 /api/telemetry 拼装。

        三面板：画布叠加轮询（dsObserveTick）、底部观测页签单次拉取
        （dsBottomObserveRun）、底部观测汇总（dsBottomObserveSummaryHtml）；
        辅以三视图体检测（dsObserveViewBodies）。按函数体逐一断言（页签
        分段边界不影响：三面板与定时器堆等其他页签同段不同函数）。
        """
        with open(OPS_JS, encoding="utf-8") as handle:
            text = handle.read()

        def fn_body(header):
            start = text.index(header)
            match = re.search(r"\n  (?:/\*|//|async function |function )",
                              text[start + 10:])
            end = start + 10 + match.start() if match else len(text)
            return text[start:end]

        tick = fn_body("async function dsObserveTick() {")
        run = fn_body("async function dsBottomObserveRun() {")
        summary = fn_body("function dsBottomObserveSummaryHtml(lag, graph, status) {")
        views = fn_body("function dsObserveViewBodies(graph) {")
        # 三面板数据源改体的视图事件输出通道：lag＋graph＋status 三接口（任务 10
        # P10/H26：第三接口 /api/status——status.render 渲染快照外露面），不再拼装 telemetry
        for face in (tick, run, summary):
            self.assertNotIn('getJSON("/api/telemetry")', face)
        self.assertIn('getJSON("/api/lag")', tick)
        self.assertIn('getJSON("/api/graph")', tick)
        self.assertIn('getJSON("/api/status")', tick)  # 任务 10：渲染快照源
        self.assertIn('getJSON("/api/lag")', run)
        self.assertIn('getJSON("/api/graph")', run)
        self.assertIn('getJSON("/api/status")', run)  # 任务 10：渲染快照源
        # 流速=graph.streams[].pushed 每流推送计数差分（体输出计数单一通道）
        self.assertIn("graph.streams", tick)
        self.assertIn("pushed", tick)
        # M8 开关逐体检测：bodies[].produce 含 view.render
        self.assertIn('"view.render"', views)
        self.assertIn("dsObserveViewBodies(graph)", summary)
        # 底部观测汇总签名：三源（lag, graph, status）；tick 联动同签名（任务 10）
        self.assertIn("dsBottomObserveSummaryHtml(lag, graph, status)", tick)
        # timer 页等只读旁路保留（观测面之外不受影响）
        self.assertIn("/api/telemetry", text)

    def test_ui_app_js_frozen_reference_intact(self):
        """app.js 冻结参照：观测面改动不触碰 ui/app.js（§3-4 冻结，string-level）。"""
        app_path = os.path.join(os.path.dirname(OPS_JS), "app.js")
        with open(app_path, encoding="utf-8") as handle:
            text = handle.read()
        # 冻结面不消费 view.render（旧面板保留，不接新视图事件流）
        self.assertNotIn("view.render", text)


class ViewDeterminismRegressionTests(unittest.TestCase):
    """判据 2 确定性回归：恢复重放与 XProcBus(loopback) 对三视图体逐字节一致。"""

    def test_restore_replay_view_bodies_identical(self):
        """10＋落盘恢复 10 vs 直跑 20：三视图体部件字节相等（store digest 一致）。"""
        straight = System(
            clock=BacktestClock(0.0), advance_step=1.2, dsl=BUSINESS_DSL
        )
        for _ in range(20):
            straight.pump()
        saver = System(
            clock=BacktestClock(0.0), advance_step=1.2, dsl=BUSINESS_DSL
        )
        for _ in range(10):
            saver.pump()
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            snap = os.path.join(tmp, "snap")
            saver.persist_snapshots(snap)
            restored = System(
                clock=BacktestClock(0.0), advance_step=1.2, dsl=BUSINESS_DSL
            )
            restored.restore_snapshots(snap)
            for _ in range(10):
                restored.pump()
            self.assertEqual(
                straight.store.digest(), restored.store.digest()
            )
            for body_id in _VIEW_BODY_IDS:
                self.assertEqual(
                    straight.store.get(body_id), restored.store.get(body_id),
                    body_id,
                )

    def test_xproc_loopback_digest_identical_with_view_bodies(self):
        """XProcBus(loopback) 8 泵与 EventBus digest 一致（水位白名单回归锁）。"""
        baseline = System(
            clock=BacktestClock(0.0), advance_step=1.2, dsl=BUSINESS_DSL
        )
        looped = System(
            clock=BacktestClock(0.0), advance_step=1.2, dsl=BUSINESS_DSL,
            bus_class=functools.partial(XProcBus, loopback=True),
        )
        for _ in range(8):
            baseline.pump()
            looped.pump()
        self.assertEqual(baseline.store.digest(), looped.store.digest())


if __name__ == "__main__":
    unittest.main()

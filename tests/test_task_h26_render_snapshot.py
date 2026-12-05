# -*- coding: utf-8 -*-
"""任务 10（P10/H26/A-18 doc A:187）：字面 RenderSnapshot(Event) 事件 kind。

A-18 原文（audit :40）：「§4「界面层只是 RenderSnapshotEvent 的消费端」 | ❌ 无
RenderSnapshotEvent；浏览器直接 DOM 渲染内存模型 | ❌」。两半字面：
  · RenderSnapshot——renderer 产出（doc A:187「renderer ──RenderSnapshot───▶
    界面层（外部物化）」箭头字面；任务 10 落，替换旧 kind render.snapshot 不
    并存死成员）；载荷＝快照摘要八键（doc A:119「渲染快照（卡片、连线、面板、
    覆盖层）」对齐：卡片=bodies、连线=streams、面板=issues/compiled/
    planned_streams、覆盖层=selection），全部 state 派生、无墙钟。
  · RenderSnapshotEvent——T8 三视图体已落（bodies/view.py VIEW_ROLE_KINDS：
    dashboard/dynamic_graph→RenderSnapshotEvent、log→LogRecordEvent；引擎零涉，
    kind 是流载荷数据）。

外露口径（spec §4-2 终局裁定）：并入 GET /api/status 既有 status_view 聚合的
render 段（无新通道/新路由；MonitorBody sys.metrics 兜底案不启用）；观测页签
第三接口消费（doc A:288「观测 = renderer 统一体订阅运行事件，产出渲染快照」
语义落点；ui/ops.js dsBottomObserveRun/SummaryHtml 三接口化）。

判据 1-5（.trae/specs/close-audit-warnings-v3-7/tasks.md:132-144）：
  1) 运行含模型变更的帧 → 总线出现 kind 字面 RenderSnapshot（renderer）与
     RenderSnapshotEvent（视图体）事件，载荷含快照摘要（八键）；
  2) 所选外露路径暴露最新渲染快照（status_view render 段），浏览器侧消费渲染
     （ops.js string-level 绑定：第三接口 getJSON("/api/status")＋渲染快照格）；
  3) 引擎 diff 零：``git diff HEAD -- engine/ | grep -c '^@@'`` → 0——本文件以
     注释载判据（测试环境不跑 git），git diff 由 lead/审计发审时复核；可执行
     替代面＝engine/ 全目录 "RenderSnapshot" 字面零出现（体层字面不进引擎）；
  4) 无第二通道复核：外露仅经既有只读端点 /api/status（禁新路由）；
  5) 快照事件确定性：同输入两次运行的载荷逐事件逐字段一致（八键全 state
     派生、无墙钟；事件信封 ts 不属载荷）。
"""

import glob
import json
import os
import unittest

from bodies.view import VIEW_ROLE_KINDS
from config.business_graph import BUSINESS_DSL
from config.designer import template_dsl
from config.graph import DESIGNER_BUS_STREAM, DESIGNER_KINDS
from engine.time_source import BacktestClock
from run import DESIGNER_VIEW_IDS, System

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OPS_JS = os.path.join(REPO_ROOT, "ui", "ops.js")
RUN_PY = os.path.join(REPO_ROOT, "run.py")
ENGINE_DIR = os.path.join(REPO_ROOT, "engine")

_DEMO_TEXT = json.dumps(template_dsl("demo"), ensure_ascii=False)

# 载荷八键（doc A:119 对齐；与 run.py status_view render 段、RendererBody 产段同构）
_SUMMARY_KEYS = {
    "version", "rev", "bodies", "streams",
    "selection", "issues", "compiled", "planned_streams",
}


def _capture_events(system, action):
    """wrap DESIGNER_BUS_STREAM.drain 捕获全部事件信封（同轮排空口径）。"""
    stream = system.bus.stream(DESIGNER_BUS_STREAM)
    real_drain = stream.drain
    captured = []

    def counting(*args, **kwargs):
        batch = real_drain(*args, **kwargs)
        captured.extend(batch)
        return batch

    stream.drain = counting
    try:
        result = action()
    finally:
        stream.drain = real_drain
    return captured, result


def _set_model(system, reason="h26"):
    return system.designer_event("set_model", {"text": _DEMO_TEXT, "reason": reason})


class LiteralRenderSnapshotTests(unittest.TestCase):
    """判据 1（两字面并锁）：设计器链 renderer→RenderSnapshot；引擎帧视图体→
    RenderSnapshotEvent；载荷含快照摘要（八键）。"""

    def _system(self):
        return System(clock=BacktestClock(0.0), advance_step=1.2, dsl=BUSINESS_DSL)

    def test_designer_chain_emits_literal_RenderSnapshot(self):
        """set_model 链（含模型变更）→ 总线字面 RenderSnapshot（双物化 2 枚）。"""
        system = self._system()
        events, resp = _capture_events(system, lambda: _set_model(system))
        self.assertTrue(resp["ok"])
        snaps = [e for e in events if e.kind == "RenderSnapshot"]
        self.assertEqual(2, len(snaps))  # round3 model.changed＋round4 编译终态
        self.assertEqual([], [e for e in events if e.kind == "render.snapshot"])
        self.assertIn("RenderSnapshot", DESIGNER_KINDS)
        self.assertNotIn("render.snapshot", DESIGNER_KINDS)  # 不并存死成员
        self.assertEqual(14, len(DESIGNER_KINDS))

    def test_payload_carries_snapshot_summary_eight_keys(self):
        """载荷快照摘要八键齐（doc A:119）；版本推进语义内含差异。"""
        system = self._system()
        events, _ = _capture_events(system, lambda: _set_model(system))
        snaps = [dict(e.payload) for e in events if e.kind == "RenderSnapshot"]
        self.assertEqual(2, len(snaps))
        for payload in snaps:
            self.assertEqual(_SUMMARY_KEYS, set(payload), payload)
        first, second = snaps
        self.assertEqual(1, first["version"])  # round3 物化：编译终态未至
        self.assertFalse(first["compiled"])
        self.assertEqual(2, second["version"])  # round4 物化：编译终态
        self.assertTrue(second["compiled"])
        demo = template_dsl("demo")
        self.assertEqual(len(demo["bodies"]), second["bodies"])  # 卡片
        self.assertGreater(second["bodies"], 0)
        self.assertEqual(len(demo["streams"]), second["streams"])  # 连线
        self.assertGreater(second["streams"], 0)
        self.assertGreaterEqual(second["planned_streams"], 1)  # demo 编译计划流

    def test_engine_frames_emit_RenderSnapshotEvent(self):
        """引擎帧（视图体）→ view.render 流字面 RenderSnapshotEvent（T8 系统级）。"""
        system = self._system()
        for _ in range(3):
            system.pump()
        events = system.bus.stream("view.render").peek()
        kinds = {e.kind for e in events}
        self.assertIn("RenderSnapshotEvent", kinds)
        # 体层字面复断（引擎零涉；T8 VIEW_ROLE_KINDS 不动）
        self.assertEqual("RenderSnapshotEvent", VIEW_ROLE_KINDS["dashboard"])
        self.assertEqual("RenderSnapshotEvent", VIEW_ROLE_KINDS["dynamic_graph"])
        self.assertEqual("LogRecordEvent", VIEW_ROLE_KINDS["log"])


class StatusExposureTests(unittest.TestCase):
    """判据 2：外露＝/api/status 既有 status_view 聚合 render 段（最新渲染快照）
    ＋ ops.js 观测页签 string-level 消费。"""

    def _system(self):
        return System(clock=BacktestClock(0.0), advance_step=1.2, dsl=BUSINESS_DSL)

    def test_status_view_render_section(self):
        """status_view render 段：八键＋state/text；set_model 后暴露最新渲染。"""
        system = self._system()
        resp = _set_model(system)
        self.assertTrue(resp["ok"])
        status = system.status_view()
        self.assertIn("render", status)
        render = status["render"]
        self.assertEqual(_SUMMARY_KEYS | {"state", "text"}, set(render))
        self.assertEqual(2, render["version"])  # 最新渲染（双物化末位）
        self.assertEqual("ok", render["state"])
        self.assertIn("渲染 v2", render["text"])
        self.assertGreater(render["bodies"], 0)
        self.assertGreater(render["streams"], 0)
        self.assertTrue(render["compiled"])
        self.assertGreaterEqual(render["planned_streams"], 1)

    def test_status_view_render_idle_before_any_model(self):
        """未提交模型：render 段零值降级（idle/未渲染），不炸不缺键。"""
        system = self._system()
        render = system.status_view()["render"]
        self.assertEqual(0, render["version"])
        self.assertEqual("idle", render["state"])
        self.assertEqual("未渲染", render["text"])
        self.assertFalse(render["compiled"])

    def test_ops_js_observes_render_section(self):
        """ops.js string-level：观测页签第三接口＋render 段消费＋渲染快照格。"""
        with open(OPS_JS, encoding="utf-8") as handle:
            ops = handle.read()
        self.assertIn('getJSON("/api/status")', ops)
        self.assertIn(
            'const fetched = await Promise.all([getJSON("/api/lag"), '
            'getJSON("/api/graph"), getJSON("/api/status")]);',
            ops)
        self.assertIn(
            "dsBottomObserveSummaryHtml(fetched[0], fetched[1], fetched[2])", ops)
        self.assertIn("status.render", ops)
        self.assertIn("<b>渲染快照</b>", ops)
        self.assertIn("RenderSnapshot v", ops)


class LiteralZeroInEngineTests(unittest.TestCase):  # 组名避开「class ＋引擎类名」前缀（test_m0 全仓单引擎类计数锁）
    """判据 3：引擎零 diff。git 判据（``git diff HEAD -- engine/ | grep -c '^@@'``
    → 0）以注释载于本模块 docstring，由 lead/审计发审时复核；可执行替代面＝
    engine/ 全目录 "RenderSnapshot" 字面零出现（体层字面不进引擎源码）。"""

    def test_engine_source_has_no_literal(self):
        """engine/**\/*.py 全目录：RenderSnapshot 字面零出现（引擎零涉文件级）。"""
        paths = sorted(
            p for p in glob.iglob(
                os.path.join(ENGINE_DIR, "**", "*.py"), recursive=True)
            if os.path.isfile(p))
        self.assertTrue(paths)
        for path in paths:
            with open(path, encoding="utf-8") as handle:
                self.assertNotIn("RenderSnapshot", handle.read(), path)


class SingleChannelTests(unittest.TestCase):
    """判据 4：无第二通道——外露仅经既有只读端点 /api/status（禁新路由）。"""

    def test_exposure_via_existing_status_route_only(self):
        """run.py：既有 /api/status 路由未动；无 render 专属新路由字面。"""
        with open(RUN_PY, encoding="utf-8") as handle:
            run_src = handle.read()
        self.assertIn('elif path == "/api/status" and method == "GET"', run_src)
        self.assertNotIn("/api/designer/render-snapshot", run_src)
        self.assertNotIn("/api/status/render", run_src)

    def test_ops_js_no_new_endpoint(self):
        """ops.js：渲染快照消费唯一通道＝/api/status（无新端点字面）。"""
        with open(OPS_JS, encoding="utf-8") as handle:
            ops = handle.read()
        self.assertNotIn("/api/designer/render-snapshot", ops)
        self.assertNotIn("/api/status/render", ops)

    def test_designer_view_ids_unchanged(self):
        """只读视图路由白名单不变（任务 9 面，本任务零扩）。"""
        self.assertEqual(
            frozenset({"timer_view", "snapshot_diff_view",
                       "refactor_log_view", "console_view"}),
            DESIGNER_VIEW_IDS)


class DeterminismTests(unittest.TestCase):
    """判据 5：同输入两次运行的 RenderSnapshot 载荷逐事件逐字段一致。"""

    def test_same_input_two_runs_payload_equal(self):
        """两独立 System 同事件序 → 载荷列表 deepEqual（八键无墙钟）。"""
        payloads = []
        for _ in range(2):
            system = System(clock=BacktestClock(0.0), advance_step=1.2,
                            dsl=BUSINESS_DSL)
            events, resp = _capture_events(system, lambda: _set_model(system))
            self.assertTrue(resp["ok"])
            payloads.append(
                [dict(e.payload) for e in events if e.kind == "RenderSnapshot"])
        self.assertEqual(2, len(payloads[0]))
        self.assertEqual(2, len(payloads[1]))
        self.assertEqual(payloads[0], payloads[1])  # 逐事件逐字段
        # 确定性内含版本推进语义：v1 编译未至、v2 编译终态
        self.assertFalse(payloads[0][0]["compiled"])
        self.assertTrue(payloads[0][1]["compiled"])


if __name__ == "__main__":
    unittest.main()

"""任务 17 缺口 6：五段收/路/调/算/发可推导数据渲染（S3/②VU-03/①S0·S3，VU-01 四区之五段区）。

设计停点裁决 (a)（2026-11-19 18:59，tasks.md :64）：缺口 6 裁实现不降级两段——
五段收/路/调/算/发按可推导数据渲染（收=输入按 kind/subject 分类；路=绑定表命中
本层 vs 子体；调=子体调用列表（叶子「无子体」）；算=函数列表接缺口 3 通道＋
E 槽 transition/S 槽累加；发=产出事件列表＋背压状态），每段耗时仅算段可测
（Σ函数耗时——fn 调用计时 engine/core.py:211-213），其余段「—」注
「段边界无引擎通道」（engine/core.py:146 单 fn 调用）；业务五段流程区五小格
当前段随迭代高亮粒子流（复用缺口 15 flash 模式）＋BodyInspector 五段逐段追踪。

- run.py 面：_receive_classify（trace 事件环一次性体×kind/subject 分类）＋
  _five_segment_view（五段可推导视图：收分类/路 routed·unmatched·routes()/调
  child_view/算 fn 名＋Σ最近 10 次 fn 调用耗时＋E 槽 transition/S 槽累加/发
  latest·recent outputs＋产出流 bus backpressure）；_body_view 增 "five" 键
  （bodies[].five 与 cards[].five 同源唯一产物）。
- ui 面：cardHTML 五段流程区（.card-five 五小格箭头横排，当前段＝该体最近调用
  迭代 % 5 高亮＋粒子流；迭代推进闪一次——复用缺口 15 flash 模式
  remove→reflow→add）；BodyInspector 五段逐段追踪（fiveTrackHTML：段表
  段/可推导数据/耗时——仅算段数值、其余「—（段边界无引擎通道）」＋最近 10 次
  逐段展开表）。
- engine/sdk/formulas 零改动（本文件只读引擎旁路数据）。
"""

from __future__ import annotations

import copy
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import run  # noqa: E402
from config.business_graph import BUSINESS_DSL  # noqa: E402
from config.demo_graph import DEMO_DSL  # noqa: E402
from engine.time_source import BacktestClock  # noqa: E402

APP = (ROOT / "ui" / "app.js").read_text(encoding="utf-8")
CSS = (ROOT / "ui" / "style.css").read_text(encoding="utf-8")


def make_business_system():
    """业务图＋回测钟（确定性：无实时等待，帧帧推进）。"""
    return run.System(
        interval=0.02,
        dsl=copy.deepcopy(BUSINESS_DSL),
        clock=BacktestClock(0.0),
        advance_step=1.2,
    )


def five_of(graph, body_id):
    return next(body["five"] for body in graph["bodies"] if body["id"] == body_id)


class FiveViewTests(unittest.TestCase):
    """run.py 五段视图：叶子/复合语义、收段分类、仅算段计时、发段背压、卡片同源。"""

    @classmethod
    def setUpClass(cls):
        cls.system = make_business_system()
        for _ in range(12):
            cls.system.pump()
        cls.graph = cls.system.graph()

    def test_leaf_and_composite_route_semantics(self):
        """路=绑定表命中本层 vs 子体；调=子体调用列表（叶子「无子体」）。"""
        bodies = {body["id"]: body for body in self.graph["bodies"]}
        leaves = [body for body in bodies.values() if body["five"]["dispatch"]["leaf"]]
        composites = [body for body in bodies.values() if not body["five"]["dispatch"]["leaf"]]
        self.assertTrue(leaves, "业务图必有叶子体")
        self.assertTrue(composites, "业务图必有复合体（market.hotspot）")
        for body in leaves:
            five = body["five"]
            self.assertEqual(five["route"]["kind"], "leaf")
            self.assertTrue(five["route"]["local"])  # 叶子本层直收（无路由表）
            self.assertIsNone(five["dispatch"]["children"])  # ui 面渲染「无子体」
        for body in composites:
            five = body["five"]
            self.assertEqual(five["route"]["kind"], "composite")
            self.assertIsInstance(five["route"]["routed"], int)  # 子体命中累计
            self.assertIsInstance(five["route"]["unmatched"], int)
            for row in five["route"]["children"]:
                self.assertIn("child", row)
                self.assertIsInstance(row["count"], int)
            self.assertTrue(five["dispatch"]["children"])  # 调段子体调用列表
            for child in five["dispatch"]["children"]:
                self.assertIn("id", child)
                self.assertIn("label", child)
                self.assertIn("routes", child)

    def test_receive_classify_by_kind_and_subject(self):
        """收=输入按 kind/subject 分类（事件环近窗）＋最近调用 received→inputs。"""
        five = five_of(self.graph, "clock.calendar")  # 定时→时钟→日历链路（回测钟必达）
        receive = five["receive"]
        self.assertGreater(receive["iteration"], 0)  # 最近调用迭代
        self.assertTrue(receive["by_kind"], "日历体收段应有 kind 分类")
        self.assertTrue(receive["by_subject"], "日历体收段应有 subject 分类")
        for count in receive["by_kind"].values():
            self.assertIsInstance(count, int)
            self.assertGreater(count, 0)
        for count in receive["by_subject"].values():
            self.assertGreater(count, 0)
        self.assertIsInstance(receive["latest_received"], int)  # 过滤前
        self.assertIsInstance(receive["latest_inputs"], int)  # 实际传入
        self.assertGreaterEqual(receive["latest_received"], receive["latest_inputs"])

    def test_compute_is_only_timed_segment(self):
        """每段耗时仅算段可测（Σ函数耗时＝fn 调用计时）；其余段无计时字段。"""
        five = five_of(self.graph, "clock.calendar")
        compute = five["compute"]
        self.assertTrue(compute["fn"])  # 算段显函数名
        self.assertGreaterEqual(compute["compute_ms"], 0.0)  # Σ最近 10 次 fn 调用耗时
        self.assertLessEqual(compute["recent_calls"], 10)  # 环深=trace max_calls
        for segment in ("receive", "route", "dispatch", "emit"):
            payload = five[segment]
            self.assertNotIn("ms", payload)  # 段边界无引擎通道——其余段不标耗时
            self.assertNotIn("compute_ms", payload)
            self.assertNotIn("elapsed", payload)

    def test_emit_outputs_and_backpressure(self):
        """发=产出事件数＋产出流背压（bus stats：每条产出流 backpressure 计数）。"""
        bodies = {body["id"]: body for body in self.graph["bodies"]}
        emitted = [
            body for body in bodies.values()
            if body["five"]["emit"]["latest_outputs"] is not None
        ]
        self.assertTrue(emitted, "12 帧后必有产出体")
        for body in emitted:
            emit = body["five"]["emit"]
            self.assertIsInstance(emit["latest_outputs"], int)
            self.assertGreaterEqual(emit["recent_outputs"], emit["latest_outputs"])
            self.assertEqual(emit["produce"], body["produce"])  # 产出流声明一致
            self.assertEqual(len(emit["backpressure"]), len(body["produce"]))
            for row in emit["backpressure"]:
                self.assertIn(row["stream"], body["produce"])  # 每条产出流一项
                self.assertIsInstance(row["backpressure"], int)

    def test_cards_mirror_bodies_five(self):
        """cards[].five 与 bodies[].five 同源唯一产物（VU-02 六槽同源先例）。"""
        bodies = {body["id"]: body for body in self.graph["bodies"]}
        mirrored = 0
        for card in self.graph["cards"]:
            body = bodies.get(card["id"])
            if body is None:
                self.assertIsNone(card["five"])  # 未激活卡无五段数据（占位渲染）
                continue
            self.assertEqual(card["five"], body["five"])
            mirrored += 1
        self.assertTrue(mirrored)

    def test_five_rebuilt_after_dsl_switch(self):
        """图切换重挂后五段视图结构完整（_mount 不留陈旧引用）。"""
        system = make_business_system()
        for _ in range(4):
            system.pump()
        system.switch_dsl("demo")
        graph = system.graph()
        actives = [body for body in graph["bodies"]]
        self.assertTrue(actives)
        for body in actives:
            five = body["five"]
            self.assertIn("receive", five)
            self.assertIn("route", five)
            self.assertIn("dispatch", five)
            self.assertIn("compute", five)
            self.assertIn("emit", five)


class DemoFiveTests(unittest.TestCase):
    """demo 图快速回归：五段视图最小语义（不依赖业务链路）。"""

    def test_demo_pump_produces_five(self):
        system = run.System(
            interval=0.02,
            dsl=copy.deepcopy(DEMO_DSL),
            clock=BacktestClock(0.0),
            advance_step=1.2,
        )
        system.pump()
        bodies = system.graph()["bodies"]
        self.assertTrue(bodies)
        five = bodies[0]["five"]
        self.assertEqual(five["dispatch"]["leaf"], True)
        self.assertEqual(five["route"]["kind"], "leaf")
        self.assertIsInstance(five["compute"]["compute_ms"], float)


class CardFiveUiTests(unittest.TestCase):
    """ui/app.js：卡片五段流程区五小格＋当前段高亮粒子流＋迭代推进闪烁。"""

    def test_cardhtml_has_five_region(self):
        head = APP.index("function cardHTML")
        tail = APP.index("function renderColumns")
        slice_ = APP[head:tail]
        self.assertIn('card-five', slice_)  # 五段流程区（四区之下部五段）
        # 缺口 5 后调用带第二参 card.families（算段 [A]-[D] 标签；tests/test_m17_gap5_famtags.py 锁全串）
        self.assertIn("fiveCellsHTML(card.five, card.families)", slice_)
        self.assertIn("段边界无引擎通道——仅算段耗时可测", slice_)

    def test_five_cells_html_segments(self):
        head = APP.index("function fiveCellsHTML")
        tail = APP.index("function cardHTML")
        slice_ = APP[head:tail]
        for key in ("收", "路", "调", "算", "发"):
            self.assertIn('"' + key + '"', slice_)  # 五小格
        self.assertIn("cf-on", slice_)  # 当前段高亮
        self.assertIn("% 5", slice_)  # 当前段＝最近调用迭代 % 5（推进节拍）
        self.assertIn("cf-flow", slice_)  # 粒子流
        self.assertIn("cf-arrow", slice_)  # 箭头连接
        self.assertIn("无子体", slice_)  # 调段叶子文案（S3 L210-216）
        self.assertIn("本层直收", slice_)  # 路段叶子文案
        self.assertIn("by_kind", slice_)  # 收段 kind/subject 分类
        self.assertIn("compute_ms", slice_)  # 算段耗时（仅此段）
        self.assertIn("backpressure", slice_)  # 发段背压
        self.assertIn("cf-none", slice_)  # 未激活占位（S0 四区占位）
        self.assertIn("—", slice_)

    def test_flash_reuses_gap15_pattern(self):
        head = APP.index("function renderColumns")
        tail = APP.index("window.drainGraphDirty")
        slice_ = APP[head:tail]
        self.assertIn("fiveIter", slice_)  # 各体五段迭代记忆
        self.assertIn('card.five.receive.iteration', slice_)  # 迭代检出
        self.assertIn("flash", slice_)  # 复用缺口 15 flash 模式
        self.assertIn("void el.getBoundingClientRect()", slice_)  # remove→reflow→add
        self.assertIn("620", slice_)  # 与缺口 15 同节拍

    def test_inspector_five_track_section(self):
        head = APP.index("function fiveTrackHTML")
        tail = APP.index("function renderInspector")
        slice_ = APP[head:tail]
        self.assertIn("五段逐段追踪", slice_)  # O 类（map L218-229）
        self.assertIn("未激活——无五段数据", slice_)  # 关态诚实文案
        self.assertIn("kind：", slice_)  # 收段分类结果
        self.assertIn("subject：", slice_)  # 按 kind/subject 分组
        self.assertIn("本层 vs 子体", slice_)  # 路段路由表命中
        self.assertIn("E 槽 transition", slice_)  # 算段可推导槽变更
        self.assertIn("S 槽累加", slice_)
        self.assertIn("FunctionTracer（缺口 3 通道）", slice_)  # 函数列表接缺口 3
        self.assertIn("背压", slice_)  # 发段背压状态
        self.assertIn("最近 10 次逐段展开", slice_)  # 最近 10 次调用逐段展开
        self.assertIn("received→inputs", slice_)  # 收列（过滤前→实际传入）
        self.assertIn("—（段边界无引擎通道）", slice_)  # 其余段耗时诚实标「—」
        self.assertIn("仅算段耗时可测", slice_)

    def test_renderinspector_hooks_five_track(self):
        head = APP.index("function renderInspector")
        tail = APP.index("function applySelection")
        slice_ = APP[head:tail]
        self.assertIn("fiveTrackHTML(body, calls)", slice_)  # O 类逐段追踪挂接


class FiveCssTests(unittest.TestCase):
    """ui/style.css：五段流程区样式（小格/高亮/粒子流/闪烁/追踪表）。"""

    def test_card_five_styles(self):
        self.assertIn(".card-five", CSS)
        self.assertIn(".cf-cell", CSS)
        self.assertIn(".cf-cell.cf-on", CSS)  # 当前段高亮
        self.assertIn(".cf-flow", CSS)  # 粒子流
        self.assertIn("cf-particle", CSS)  # 粒子关键帧
        self.assertIn(".cf-arrow", CSS)
        self.assertIn(".cf-cell.cf-none", CSS)  # 占位灰格
        self.assertIn(".card-five.flash .cf-cell.cf-on", CSS)  # 迭代推进闪烁
        self.assertIn("cf-pulse", CSS)  # 闪烁关键帧（缺口 15 flash 模式复用）

    def test_inspector_five_table_styles(self):
        self.assertIn(".ins-table.ins-five", CSS)  # 五段逐段追踪表


class ZeroModificationTests(unittest.TestCase):
    """engine/sdk/formulas 零改动：五段数据全部来自引擎既有旁路（trace/bus/视图）。"""

    def test_run_reads_no_new_engine_surface(self):
        """run.py 五段实现不 import 新引擎面（只复用 trace 快照/CompositeBody/bus stats）。"""
        run_source = (ROOT / "run.py").read_text(encoding="utf-8")
        head = run_source.index("def _five_segment_view")
        tail = run_source.index("def _body_view")
        slice_ = run_source[head:tail]
        for forbidden in ("settrace", "setprofile", "monkeypatch", "inspect.stack"):
            self.assertNotIn(forbidden, slice_)
        self.assertIn("six_slot_view", slice_)  # S 槽累加复用缺口 1 同源视图


if __name__ == "__main__":
    unittest.main()

"""任务 18 单元 2：跳转族（①S2 槽间跳转、①S8/②VU-08 B 槽绑定表＋预展开固定跳转表、
「路」段最近 10 次路由——规范 docs/deepseek_text_20261111_31e20d.txt L363-374）。

- S8 U 类：SixSlotViewer B 槽展开显示绑定表完整内容（dispatch 规则全量：
  child ← kinds/subjects，省略＝全部）＋构造期展开后的固定跳转表（19.11 预展开
  expanded_children sdk/composite.py:242 → child_view 查表视图；叶子诚实标注）。
- S8 O 类：BodyInspector「路」段最近 10 次路由——输入事件 → 命中的绑定条目
  （kind 反查 dispatch 规则；查不到＝定时/代理通道）→ 子体（telemetry.recent_routes
  全局 20 条，按 parent 过滤）。
- S2：槽间跳转——展开头部 ◀/▶ 沿 view.order（＝SLOT_ORDER）循环切槽，
  data-slot-nav 委托后重取 /api/slotlog。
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
from engine.time_source import BacktestClock  # noqa: E402

APP = (ROOT / "ui" / "app.js").read_text(encoding="utf-8")
CSS = (ROOT / "ui" / "style.css").read_text(encoding="utf-8")


def make_system():
    return run.System(
        interval=0.02,
        dsl=copy.deepcopy(BUSINESS_DSL),
        clock=BacktestClock(0.0),
        advance_step=1.2,
    )


class BackendChannelTests(unittest.TestCase):
    """复合体通道：dispatch 规则/children 查表行/recent_routes 全局环形在既有产物中。"""

    def test_composite_view_channels(self):
        system = make_system()
        for _ in range(60):
            system.pump()
        graph = system.graph()
        composites = [
            body for body in graph["bodies"]
            if body["dispatch"]
        ]
        self.assertTrue(composites, "业务图应有携带 dispatch 规则的复合体")
        parent = composites[0]
        for rule in parent["dispatch"]:
            self.assertIn("child", rule)
            self.assertIn("kinds", rule)
            self.assertIn("subjects", rule)
        if parent["children"]:
            row = parent["children"][0]
            for field in ("id", "label", "subscribe", "produce", "state_bytes", "routes"):
                self.assertIn(field, row)

    def test_telemetry_recent_routes_ring(self):
        system = make_system()
        for _ in range(60):
            system.pump()
        telemetry = system.telemetry()
        recent = telemetry["recent_routes"]
        self.assertLessEqual(len(recent), 20)
        for row in recent:
            self.assertIn("parent", row)
            self.assertIn("child", row)
            self.assertIn("kind", row)


class UiContractTests(unittest.TestCase):
    """S2 槽间跳转＋S8/VU-08 B 槽绑定表与预展开跳转表＋路 段命中条目。"""

    def test_slot_jump_nav(self):
        for needle in ("slotNeighborKey", 'data-slot-nav="-1"', 'data-slot-nav="1"'):
            self.assertIn(needle, APP)
        self.assertIn('nav.dataset.slotNav', APP)
        self.assertIn('state.slotOpen = next;', APP)
        self.assertIn("槽间跳转（S2）：上一槽", APP)
        self.assertIn("槽间跳转（S2）：下一槽", APP)

    def test_b_slot_bindings_and_jump_table(self):
        self.assertIn("slotBindingsHTML(body)", APP)
        self.assertIn("绑定表完整内容", APP)
        self.assertIn("预展开固定跳转表", APP)
        self.assertIn("19.11 构造期展开——运行时查表视图", APP)
        # 叶子诚实标注（禁桩）
        self.assertIn("叶子统一体：无绑定表/预展开跳转表", APP)
        # 规则渲染：省略＝全部
        self.assertIn('? "全部"', APP)

    def test_route_segment_recent_ten(self):
        self.assertIn("最近 10 次路由（输入事件 → 命中绑定条目 → 子体）", APP)
        self.assertIn("recentRoutes.slice(-10)", APP)
        self.assertIn("定时/代理通道（不经 dispatch 规则表）", APP)
        self.assertIn("rt-entry", APP)

    def test_css_selectors(self):
        for selector in (".ss-nav", ".ss-bind", ".ss-jump-row", ".ss-jump-route", ".rt-entry"):
            self.assertIn(selector + " {", CSS, selector)


if __name__ == "__main__":
    unittest.main()

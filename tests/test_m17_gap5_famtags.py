"""任务 17 缺口 5：算段函数标签 [A]-[D] 按本卡调用集族形态着色（⑤ 17 代表行/② VU-13）。

裁决（tasks.md :64，2026-11-20 父代理层 1 验后派单）：随缺口 3 通道——
run.py _FnSampler 扩展调用栈归因：bind_bodies 登记统一体 fn 帧 code → body id
（engine.body_table 含守卫包装体；复合子体 .children 递归），profile 回调从
formulas.* 帧沿 FN_TRACE_MAX_BACK 帧回溯最近统一体 fn 帧，按体×族累计调用数
（body_family＝body id → {族字母: 调用数}）；bodies[].families＝cards[].families
同源（_body_view/_mount 装配后绑定；关态恒 {} 零标签零开销——demo 图无
formulas.* 调用诚实空）。body_codes 绑定属装配面：set_fn_trace(False) 清
body_family 采样数据但绑定存活，重开即归因。

- ui 面：fnTagsHTML（卡片算段格 fiveCellsHTML 第二参与追踪算段行 segRow extra、
  「算段函数标签（本卡调用集族形态）」独立行共用）——[A]-[D] 与 FunctionTracer
  族签同色板（.cf-tag.fam-A..D＝.ft-family.fam-A..D 同色）；FunctionTracer 行头
  体归因标签（ft-bodies「体 N」/「体 —」）＋快照行 snap.body 体名。
- ⑤ 17 代表行/② VU-13 随本缺口翻 ✅（族标签着色＋体归因落地）。
- engine/sdk/formulas 零改动（bind_bodies 只读 getattr 反射 fn.__code__）。
"""

from __future__ import annotations

import copy
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import run  # noqa: E402
from config.business_graph import BUSINESS_DSL  # noqa: E402
from config.demo_graph import DEMO_DSL  # noqa: E402
from engine.time_source import BacktestClock  # noqa: E402
from formulas import family_a, family_c  # noqa: E402

APP = (ROOT / "ui" / "app.js").read_text(encoding="utf-8")
CSS = (ROOT / "ui" / "style.css").read_text(encoding="utf-8")
RUN = (ROOT / "run.py").read_text(encoding="utf-8")
ENGINE_CORE = (ROOT / "engine" / "core.py").read_text(encoding="utf-8")
SDK_COMPOSITE = (ROOT / "sdk" / "composite.py").read_text(encoding="utf-8")


def drive_sampled(sampler, thunk):
    """在采样器 profile 回调下执行 thunk（镜像 pump 的装/卸纪律，异常不泄漏）。"""
    sys.setprofile(sampler.profile)
    try:
        thunk()
    finally:
        sys.setprofile(None)


def make_business_system(pumps: int = 12, trace: bool = True):
    system = run.System(
        interval=0.02,
        dsl=copy.deepcopy(BUSINESS_DSL),
        clock=BacktestClock(0.0),
        advance_step=1.2,
    )
    if trace:
        system.set_fn_trace(True)
    for _ in range(pumps):
        system.pump()
    return system


def body_of(graph, body_id):
    return next(body for body in graph["bodies"] if body["id"] == body_id)


class SamplerAttributionTests(unittest.TestCase):
    """_FnSampler 直驱：调用栈归因（bind_bodies 登记＋FN_TRACE_MAX_BACK 回溯）。"""

    def test_bind_and_attribute_family_a(self):
        sampler = run._FnSampler()
        fake = SimpleNamespace(id="fake.body", fn=lambda state, events: family_a.mean([1.0, 2.0, 3.0]))
        sampler.bind_bodies([fake])
        drive_sampled(sampler, lambda: fake.fn(None, []))
        fams = sampler.body_family["fake.body"]
        self.assertEqual(list(fams.keys()), ["A"])  # 族归因唯一键 A
        self.assertGreaterEqual(fams["A"], 1)  # mean＋族内辅助并入族计数
        record = next(row for row in sampler.view() if row["key"] == "formulas.family_a.mean")
        self.assertEqual(record["bodies"], {"fake.body": 1})  # mean 本体恰一次
        self.assertEqual(record["recent"][-1]["body"], "fake.body")
        # 体×族聚合＝各记录同族体计数之和（两口径一致）
        total = sum(row["bodies"].get("fake.body", 0) for row in sampler.view() if row["family"] == "A")
        self.assertEqual(fams["A"], total)

    def test_unattributed_when_no_binding(self):
        sampler = run._FnSampler()
        drive_sampled(sampler, lambda: family_c.cross_rank([3.0, 1.0, 2.0]))
        self.assertEqual(sampler.body_family, {})
        record = next(row for row in sampler.view() if row["key"] == "formulas.family_c.cross_rank")
        self.assertEqual(record["bodies"], {})
        self.assertIsNone(record["recent"][-1]["body"])

    def test_body_codes_survive_reset(self):
        """set_fn_trace(False)→reset 清采样数据、绑定存活——重开即归因。"""
        sampler = run._FnSampler()
        fake = SimpleNamespace(id="fake.body", fn=lambda state, events: family_a.mean([1.0, 2.0]))
        sampler.bind_bodies([fake])
        drive_sampled(sampler, lambda: fake.fn(None, []))
        sampler.reset()
        self.assertEqual(sampler.body_family, {})
        self.assertEqual(sampler.funcs, {})
        self.assertIn(id(fake.fn.__code__), sampler.body_codes)  # 绑定面不清
        drive_sampled(sampler, lambda: fake.fn(None, []))
        fams = sampler.body_family["fake.body"]
        self.assertEqual(list(fams.keys()), ["A"])
        self.assertGreaterEqual(fams["A"], 1)

    def test_composite_children_recursive_nearest_frame(self):
        """复合体递归登记子体；归因取最近统一体帧（子体先于父体命中）。"""
        sampler = run._FnSampler()

        def child_fn(state, events):
            return family_c.cross_zscore([1.0, 2.0, 3.0])

        def comp_fn(state, events):
            return child_fn(state, events)

        child = SimpleNamespace(id="comp.child", fn=child_fn)
        composite = SimpleNamespace(id="comp.body", fn=comp_fn, children=[child])
        sampler.bind_bodies([composite])
        self.assertIn(id(comp_fn.__code__), sampler.body_codes)
        self.assertEqual(sampler.body_codes[id(child_fn.__code__)], "comp.child")
        drive_sampled(sampler, lambda: comp_fn(None, []))
        fams = sampler.body_family["comp.child"]  # 最近帧＝子体（非父体）
        self.assertEqual(list(fams.keys()), ["C"])
        self.assertGreaterEqual(fams["C"], 1)
        self.assertNotIn("comp.body", sampler.body_family)  # 父体帧在子体之外，未执行

    def test_max_back_bound_honest_none(self):
        """回溯超 FN_TRACE_MAX_BACK 帧未命中统一体帧——诚实无归因。"""

        def _deep_call(depth):
            if depth <= 0:
                return family_a.mean([1.0, 2.0])
            return _deep_call(depth - 1)

        deep = run.FN_TRACE_MAX_BACK + 3

        def deep_fn(state, events):
            return _deep_call(deep)

        sampler = run._FnSampler()
        sampler.bind_bodies([SimpleNamespace(id="deep.body", fn=deep_fn)])
        drive_sampled(sampler, lambda: deep_fn(None, []))
        self.assertEqual(sampler.body_family, {})  # 体帧在界外——None
        record = next(row for row in sampler.view() if row["key"] == "formulas.family_a.mean")
        self.assertEqual(record["bodies"], {})


class BusinessChainTests(unittest.TestCase):
    """业务图真实链路（定时→日历→会话→行情→因子）：体×族归因＋同源镜像。"""

    def test_business_pump_attributes_families(self):
        system = make_business_system(pumps=12)
        g = system.graph()
        momentum = body_of(g, "factor.momentum")
        volatility = body_of(g, "factor.volatility")
        self.assertGreater(momentum["families"].get("B", 0), 0)
        self.assertGreater(volatility["families"].get("B", 0), 0)
        letters = set()
        for body in g["bodies"]:
            letters.update(body["families"])
        self.assertTrue(letters.issubset({"A", "B", "C", "D"}))

    def test_cards_mirror_body_families_and_five_intact(self):
        system = make_business_system(pumps=12)
        g = system.graph()
        by_id = {body["id"]: body for body in g["bodies"]}
        for card in g["cards"]:
            runtime = by_id.get(card["id"])
            if runtime is None:
                self.assertEqual(card["families"], {})
                continue
            self.assertEqual(card["families"], runtime["families"])  # 同源
        momentum = by_id["factor.momentum"]
        self.assertIsNotNone(momentum["five"])  # 缺口 6 形状不因加键改变
        self.assertTrue(momentum["five"]["compute"]["fn"])

    def test_fntrace_funcs_carry_bodies(self):
        system = make_business_system(pumps=12)
        g = system.graph()
        funcs = g["fntrace"]["funcs"]
        self.assertTrue(funcs)
        for row in funcs:
            self.assertTrue(row["bodies"], row["key"])  # 业务链全归因
            for snap in row["recent"]:
                if snap.get("body") is not None:
                    self.assertIn(snap["body"], row["bodies"])

    def test_trace_off_families_empty_binding_passive(self):
        """关态：families 恒 {}、零采样零标签；绑定登记仍在（装配面被动，无开销）。"""
        system = make_business_system(pumps=12, trace=False)
        g = system.graph()
        self.assertFalse(g["fntrace"]["enabled"])
        self.assertEqual(g["fntrace"]["funcs"], [])
        for body in g["bodies"]:
            self.assertEqual(body["families"], {})
        for card in g["cards"]:
            self.assertEqual(card["families"], {})
        self.assertTrue(system.fn_sampler.body_codes)  # 绑定面登记但零采样

    def test_toggle_off_clears_reenable_keeps_binding(self):
        system = run.System(
            interval=0.02,
            dsl=copy.deepcopy(BUSINESS_DSL),
            clock=BacktestClock(0.0),
            advance_step=1.2,
        )
        system.set_fn_trace(True)
        for _ in range(6):
            system.pump()
        system.set_fn_trace(False)
        self.assertEqual(body_of(system.graph(), "factor.momentum")["families"], {})
        system.set_fn_trace(True)
        for _ in range(6):
            system.pump()
        self.assertGreater(body_of(system.graph(), "factor.momentum")["families"].get("B", 0), 0)

    def test_demo_no_formulas_honest_empty(self):
        """demo 图无 formulas.* 调用——开启通道也诚实空标签（不造数据）。"""
        system = run.System(
            interval=0.02,
            dsl=copy.deepcopy(DEMO_DSL),
            clock=BacktestClock(0.0),
            advance_step=1.2,
        )
        system.set_fn_trace(True)
        for _ in range(8):
            system.pump()
        g = system.graph()
        for body in g["bodies"]:
            self.assertEqual(body["families"], {})


class CardUiTests(unittest.TestCase):
    """卡片算段标签＋追踪算段行＋FunctionTracer 体归因（ui/app.js 源锚）。"""

    def test_fn_tags_helper_and_card_wiring(self):
        self.assertIn("function fnTagsHTML(families)", APP)
        self.assertIn("cf-tag fam-", APP)  # 标签类名拼接（fam-A..D 动态族别）
        self.assertIn("fiveCellsHTML(card.five, card.families)", APP)  # 卡片算段格挂标签
        self.assertIn('class="cf-tags"', APP)
        self.assertIn("缺口 5：随缺口 3 通道采样归因", APP)

    def test_five_cells_arithmetic_extra(self):
        start = APP.index("function fiveCellsHTML(five, families)")
        window = APP[start:start + 2600]
        self.assertIn('extra: fnTagsHTML(families)', window)
        self.assertIn('(cell.extra || "")', window)  # 算段格标签原样注入（不入 esc）

    def test_five_track_arithmetic_row_and_families_line(self):
        start = APP.index("function fiveTrackHTML(body, calls)")
        window = APP[start:start + 4200]
        self.assertIn('segRow("算", computeText, fmtNum(Number(compute.compute_ms || 0)) + "ms",', window)
        self.assertIn("fnTagsHTML(body.families)", window)  # 算段行标签
        self.assertIn("算段函数标签（本卡调用集族形态）", window)  # 独立行
        self.assertIn("未采样——「调试视图」开启（缺口 3 通道门控）后", window)  # 关态诚实文案

    def test_ft_row_body_attribution(self):
        start = APP.index("function renderFunctionTracer()")
        window = APP[start:start + 3600]
        self.assertIn('class="ft-bodies"', window)  # 行头体归因标签
        self.assertIn("缺口 5 调用栈归因", window)
        self.assertIn("体 —", window)  # 未归因诚实占位
        self.assertIn('snap.body ? " · 体 "', window)  # 快照行体名


class CssTests(unittest.TestCase):
    """[A]-[D] 标签色板（与 FunctionTracer 族签同色）＋体归因标签样式。"""

    def test_fam_tag_palette_matches_ft_family(self):
        for letter, color in (("A", "#7fb7f7"), ("B", "#6fd394"), ("C", "#e8b04b"), ("D", "#d87ab3")):
            self.assertIn(".cf-tag.fam-%s {" % letter, CSS)
            self.assertIn("color: %s;" % color, CSS)  # 与 .ft-family.fam-* 同色板
        self.assertIn(".cf-tags {", CSS)
        self.assertIn(".ft-bodies {", CSS)
        self.assertIn(".ft-bodies.none {", CSS)

    def test_gap6_blocks_untouched(self):
        """缺口 6 五段样式仍在（cf-cell/cf-flow/ins-five 不因缺口 5 改动）。"""
        self.assertIn(".cf-cell {", CSS)
        self.assertIn(".cf-cell.cf-on .cf-flow {", CSS)
        self.assertIn(".ins-table.ins-five td:first-child {", CSS)


class ZeroModificationTests(unittest.TestCase):
    """归因只读反射：engine/sdk/formulas 零改动（bind_bodies 不进三方源）。"""

    def test_attribution_lives_only_in_run_and_ui(self):
        for source in (ENGINE_CORE, SDK_COMPOSITE):
            self.assertNotIn("bind_bodies", source)
            self.assertNotIn("body_codes", source)
        sampler_slice = RUN[RUN.index("class _FnSampler"):RUN.index("class System")]
        self.assertNotIn("settrace", sampler_slice)  # 只循缺口 3 setprofile 纪律
        self.assertIn("getattr(body, \"fn\", None)", sampler_slice)  # 只读反射
        self.assertIn("getattr(body, \"children\", ())", sampler_slice)


if __name__ == "__main__":
    unittest.main()

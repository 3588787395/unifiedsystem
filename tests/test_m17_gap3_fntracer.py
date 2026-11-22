"""任务 17 缺口 3：fn 调用窗口 formulas.* 采样器＋FunctionTracer 面板（F 类，VU-14/15/16）。

设计停点裁决 (a)（2026-11-19 18:59，tasks.md :64）：run.py sys.setprofile 采样器
（缺口 13 debug-views 开关门控，生产关态零开销，CPython 专属性循缺口 12
getallocatedblocks 先例）记 fn 调用窗口内 formulas.* 调用全字段（函数名/族别/形态/
计数/最近 N 次参数 f_locals 有界快照/返回值/耗时）＋FunctionTracer 面板（按族别/
函数名筛选），formulas 包零改动。

- 采样面：run.py _FnSampler.profile——只记 ``formulas.*`` 模块函数（frame.f_globals
  ``__name__`` 前缀过滤），每函数记 key/module/name/family/form（族别＝形态＝
  family_a/b/c/d 尾字母）/count/total_ns/last_ns/recent（最近 FN_TRACE_RECENT 次
  f_locals 有界快照 FN_TRACE_MAX_VARS 变量×FN_TRACE_VAR_CHARS 字符＋返回值
  FN_TRACE_RET_CHARS 截断）/last_ret；view() 总耗时降序、深拷贝。
- 门控面：System.fn_trace_enabled 默认 False（生产关态零开销——pump 只查一个布尔，
  sys.setprofile 从不安装）；set_fn_trace 开/关（关＝清零）；pump() 在
  engine.iterate() 前装、finally 卸（异常不泄漏 profiler）；/api/fntrace POST 路由
  联动 initDebugViews 的 syncFnTrace（缺口 13 开关的服务端半）。
- 数据面：graph() "fntrace" 键＝{enabled, funcs}（关态空表）；业务图真实链路
  （定时→日历→会话→行情→因子）在回测钟下 pump 即命中 formulas（family_b 滚动口径
  先行）。
- ui 面：FunctionTracer 面板（panel-fntrace，SixSlotViewer 与 SnapshotViewer 之间）；
  族别 chips（全部/A/B/C/D）＋函数名过滤框（静态壳元素，重渲染不重建——焦点不中断）；
  关态诚实空文案＋off tag。
- formulas 包零改动（本文件同时机核 formulas/ 源不含采样器痕迹）。
"""

from __future__ import annotations

import copy
import sys
import unittest
from pathlib import Path
from unittest import mock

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
HTML = (ROOT / "ui" / "index.html").read_text(encoding="utf-8")
RUN = (ROOT / "run.py").read_text(encoding="utf-8")


def drive_sampled(sampler, thunk):
    """在采样器 profile 回调下执行 thunk（镜像 pump 的装/卸纪律，异常不泄漏）。"""
    sys.setprofile(sampler.profile)
    try:
        thunk()
    finally:
        sys.setprofile(None)


def record_of(sampler, key):
    return next(row for row in sampler.view() if row["key"] == key)


class SamplerUnitTests(unittest.TestCase):
    """_FnSampler 直驱：真 formulas 调用的全字段采样（CPython sys.setprofile）。"""

    def test_records_formulas_call_fields(self):
        sampler = run._FnSampler()
        drive_sampled(sampler, lambda: family_a.mean([1.0, 2.0, 3.0, 4.0]))
        row = record_of(sampler, "formulas.family_a.mean")  # 内部辅助函数同族并入，不锁总数
        self.assertEqual(row["module"], "formulas.family_a")
        self.assertEqual(row["name"], "mean")
        self.assertEqual(row["family"], "A")
        self.assertEqual(row["form"], "A")  # 族别＝形态（family_a 尾字母）
        self.assertEqual(row["count"], 1)
        self.assertGreater(row["total_ns"], 0)
        self.assertEqual(row["last_ns"], row["total_ns"])
        self.assertEqual(row["count"], len(row["recent"]))
        snap = row["recent"][0]
        self.assertIn("values", snap["locals"])  # f_locals 有界快照（call 期＝已绑定参数）
        self.assertLessEqual(len(snap["locals"]), run.FN_TRACE_MAX_VARS)
        self.assertLessEqual(
            max(len(text) for text in snap["locals"].values()),
            run.FN_TRACE_VAR_CHARS,
        )
        self.assertGreater(snap["ns"], 0)
        self.assertIn("2.5", str(snap["ret"]))
        self.assertLessEqual(len(row["last_ret"]), run.FN_TRACE_RET_CHARS)

    def test_families_and_forms_reflect_module(self):
        sampler = run._FnSampler()
        drive_sampled(
            sampler,
            lambda: family_c.cross_zscore([1.0, 2.0, 3.0]),
        )
        rows = sampler.view()
        self.assertTrue(rows)
        for row in rows:  # 横截面调用链（含同族内部辅助）族别全 C
            self.assertEqual(row["family"], "C")
            self.assertEqual(row["form"], row["family"])
        self.assertIn("formulas.family_c.cross_zscore", {row["key"] for row in rows})

    def test_ignores_non_formulas_modules(self):
        sampler = run._FnSampler()

        def local_helper(values):
            return sum(values)  # 测试模块函数＋内置：都不得入采样

        drive_sampled(sampler, lambda: local_helper([1, 2]))
        self.assertEqual(sampler.view(), [])
        self.assertFalse(sampler.funcs)

    def test_recent_window_bounded(self):
        sampler = run._FnSampler()
        drive_sampled(
            sampler,
            lambda: [family_a.clip(value, -1.0, 1.0) for value in range(run.FN_TRACE_RECENT + 2)],
        )
        row = record_of(sampler, "formulas.family_a.clip")
        self.assertEqual(row["count"], run.FN_TRACE_RECENT + 2)
        self.assertEqual(len(row["recent"]), run.FN_TRACE_RECENT)
        self.assertGreater(row["total_ns"], row["last_ns"])

    def test_view_sorted_by_total_and_copied(self):
        sampler = run._FnSampler()
        drive_sampled(
            sampler,
            lambda: (family_a.mean([1.0, 2.0]), family_a.rsi(list(range(1, 60)), 14)),
        )
        rows = sampler.view()
        keys = {row["key"] for row in rows}
        self.assertIn("formulas.family_a.mean", keys)
        self.assertIn("formulas.family_a.rsi", keys)
        self.assertEqual(
            [row["total_ns"] for row in rows],
            sorted((row["total_ns"] for row in rows), reverse=True),
        )
        rows[0]["count"] = 999  # view() 深拷贝：改行不影响采样器本体
        rows[0]["recent"].clear()
        self.assertNotEqual(record_of(sampler, rows[0]["key"])["count"], 999)
        self.assertTrue(record_of(sampler, rows[0]["key"])["recent"])

    def test_reset_clears_records(self):
        sampler = run._FnSampler()
        drive_sampled(sampler, lambda: family_a.mean([1.0]))
        self.assertTrue(sampler.funcs)
        sampler.reset()
        self.assertEqual(sampler.view(), [])
        self.assertEqual(sampler._starts, {})
        self.assertEqual(sampler._keys, {})


class SystemGateTests(unittest.TestCase):
    """System 门控：生产关态零开销＋pump 装/卸纪律（DEMO 图，快）。"""

    def make_system(self):
        return run.System(
            interval=0.02,
            dsl=copy.deepcopy(DEMO_DSL),
            clock=BacktestClock(0.0),
            advance_step=1.2,
        )

    def test_default_off_is_zero_overhead(self):
        system = self.make_system()
        self.assertFalse(system.fn_trace_enabled)
        trace = system.graph()["fntrace"]
        self.assertFalse(trace["enabled"])
        self.assertEqual(trace["funcs"], [])
        with mock.patch.object(run.sys, "setprofile") as spy:
            system.pump()  # 关态泵进：setprofile 从不被调用（零开销承诺）
            spy.assert_not_called()
        self.assertIsNone(sys.getprofile())
        self.assertFalse(system.graph()["fntrace"]["enabled"])

    def test_toggle_on_and_off_resets(self):
        system = self.make_system()
        result = system.set_fn_trace(True)
        self.assertEqual(result, {"ok": True, "enabled": True})
        self.assertTrue(system.graph()["fntrace"]["enabled"])
        result = system.set_fn_trace(False)
        self.assertEqual(result, {"ok": True, "enabled": False})
        trace = system.graph()["fntrace"]
        self.assertFalse(trace["enabled"])
        self.assertEqual(trace["funcs"], [])

    def test_pump_installs_and_uninstalls_profiler(self):
        system = self.make_system()
        system.set_fn_trace(True)
        with mock.patch.object(run.sys, "setprofile") as spy:
            system.pump()
        self.assertEqual(spy.call_count, 2)  # 装＋finally 卸（异常也不泄漏）
        self.assertIsNone(sys.getprofile())
        system.set_fn_trace(False)

    def test_sampler_resets_on_remount_keeps_flag(self):
        system = self.make_system()
        system.set_fn_trace(True)
        system.pump()
        system.switch_dsl("demo")  # _mount 重挂：采样器清零、门控标志保留
        trace = system.graph()["fntrace"]
        self.assertTrue(trace["enabled"])
        self.assertEqual(trace["funcs"], [])
        system.set_fn_trace(False)


class BusinessEndToEndTests(unittest.TestCase):
    """业务图真实链路：定时→日历→会话→行情→因子→formulas.* 全字段入样。"""

    def test_business_pump_records_formulas_calls(self):
        system = run.System(
            interval=0.02,
            dsl=copy.deepcopy(BUSINESS_DSL),
            clock=BacktestClock(0.0),
            advance_step=1.2,
        )
        system.set_fn_trace(True)
        for _ in range(10):
            system.pump()
        trace = system.graph()["fntrace"]
        self.assertTrue(trace["enabled"])
        funcs = trace["funcs"]
        self.assertTrue(funcs, "回测钟 10 帧后业务链路应命中 formulas.*")
        families = set()
        for row in funcs:
            self.assertTrue(row["key"].startswith("formulas."), row["key"])
            self.assertIn(row["family"], "ABCD")
            self.assertEqual(row["form"], row["family"])
            self.assertGreaterEqual(row["count"], 1)
            self.assertGreater(row["total_ns"], 0)
            self.assertLessEqual(len(row["recent"]), run.FN_TRACE_RECENT)
            snap = row["recent"][-1]
            self.assertGreater(snap["ns"], 0)
            self.assertIsNotNone(snap["ret"])
            families.add(row["family"])
        self.assertIn("B", families)  # 因子滚动口径（family_b.rolling_*）先行动
        before = record_of(system.fn_sampler, "formulas.family_b.rolling_roc")["count"]
        for _ in range(10):
            system.pump()
        after = record_of(system.fn_sampler, "formulas.family_b.rolling_roc")["count"]
        self.assertGreater(after, before)  # 采样器跨帧持续累计
        self.assertIsNone(sys.getprofile())  # 每帧 finally 卸载，线程 profile 干净
        system.set_fn_trace(False)
        self.assertEqual(system.graph()["fntrace"]["funcs"], [])


class FormulasZeroModificationTests(unittest.TestCase):
    """formulas 包零改动机核：采样器痕迹不得进入函数库源。"""

    def test_formulas_sources_free_of_sampler(self):
        formulas_dir = ROOT / "formulas"
        sources = sorted(formulas_dir.glob("*.py"))
        self.assertTrue(sources)
        for path in sources:
            text = path.read_text(encoding="utf-8")
            for marker in ("setprofile", "fn_trace", "fntrace", "_FnSampler"):
                self.assertNotIn(marker, text, "%s 不应含采样器痕迹 %s" % (path.name, marker))

    def test_sampler_uses_reflection_only(self):
        # 采样只读 frame/code 反射：_FnSampler 不 import formulas（无耦合）
        for line in RUN.splitlines():
            if "_FnSampler" in line and "import" in line and "#" not in line:
                self.fail("采样器不得 import formulas: %s" % line.strip())


class ServerSurfaceTests(unittest.TestCase):
    """HTTP/数据通道表面：/api/fntrace 路由＋graph fntrace 键＋常量契约。"""

    def test_fntrace_route_wired(self):
        self.assertIn('path == "/api/fntrace"', RUN)
        self.assertIn("system.set_fn_trace(payload.get(\"enabled\", False))", RUN)

    def test_graph_key_shape(self):
        system = run.System(
            interval=0.02,
            dsl=copy.deepcopy(DEMO_DSL),
            clock=BacktestClock(0.0),
            advance_step=1.2,
        )
        trace = system.graph()["fntrace"]
        self.assertEqual(sorted(trace), ["enabled", "funcs"])
        self.assertIsInstance(trace["enabled"], bool)
        self.assertIsInstance(trace["funcs"], list)

    def test_trace_constants_contract(self):
        self.assertEqual(run.FN_TRACE_RECENT, 5)
        self.assertEqual(run.FN_TRACE_MAX_VARS, 8)
        self.assertEqual(run.FN_TRACE_VAR_CHARS, 48)
        self.assertEqual(run.FN_TRACE_RET_CHARS, 64)
        self.assertEqual(run.FN_TRACE_MAX_FUNCS, 200)


class FunctionTracerUiTests(unittest.TestCase):
    """FunctionTracer 面板：HTML 壳＋渲染/筛选＋调试开关联动＋CSS。"""

    def test_html_panel_shell(self):
        self.assertIn('id="panel-fntrace"', HTML)
        self.assertIn('id="tag-fntrace"', HTML)
        for anchor in (
            "fntrace-hint",
            "fntrace-filters",
            "fntrace-family-chips",
            "fntrace-query",
            "fntrace-list",
            "fntrace-count",
        ):
            self.assertIn('id="%s"' % anchor, HTML)
        six = HTML.index('id="panel-sixslots"')
        fn = HTML.index('id="panel-fntrace"')
        snap = HTML.index("SnapshotViewer", fn)  # 面板顺序：SixSlot → FunctionTracer → Snapshot
        self.assertLess(six, fn)
        self.assertLess(fn, snap)
        self.assertIn("缺口 3", HTML)

    def test_appjs_render_and_pollgraph_hook(self):
        self.assertIn("function renderFunctionTracer()", APP)
        poll = APP[APP.index("async function pollGraph"): APP.index("async function pollTelemetry")]
        self.assertIn("renderFunctionTracer();", poll)
        self.assertIn("state.graph.fntrace", APP)
        self.assertIn("生产关态零开销", APP)  # 关态诚实文案
        self.assertIn("fn 调用窗口内 formulas.* 采样", APP)
        self.assertIn('$("tag-fntrace").textContent = "off"', APP)

    def test_appjs_filters_and_delegation(self):
        self.assertIn("function fnFamilyChipsHTML(", APP)
        self.assertIn('["ALL", "全部"]', APP)
        self.assertIn('["D", "族 D"]', APP)
        self.assertIn('data-fn-family="', APP)  # chips data 属性（拼接生成，锚片段）
        self.assertIn('event.target.id !== "fntrace-query"', APP)
        self.assertIn("state.fnQuery = event.target.value", APP)
        self.assertIn('closest("[data-fn-family]")', APP)
        self.assertIn("state.fnFamily = chip.dataset.fnFamily", APP)
        self.assertIn("function fmtNs(", APP)
        # 过滤框为静态壳元素：渲染路径不重建 #fntrace-query（焦点/输入法不中断）
        render = APP[
            APP.index("function renderFunctionTracer()"): APP.index("function applySelection()")
        ]
        self.assertNotIn('id="fntrace-query"', render)

    def test_appjs_debug_views_syncs_sampler(self):
        self.assertIn('postJSON("/api/fntrace", { enabled: on })', APP)
        init = APP[APP.index("(function initDebugViews()"): APP.index("document.addEventListener(\"click\", function (event) {\n  const closer")]
        self.assertIn("syncFnTrace(state.debugViews);", init)
        self.assertEqual(init.count("syncFnTrace(state.debugViews);"), 2)  # 初始＋切换

    def test_css_fn_panel_styles(self):
        for selector in (
            ".ft-hint",
            ".ft-filters",
            ".ft-list",
            ".ft-row",
            ".ft-head",
            ".ft-family",
            ".ft-family.fam-A",
            ".ft-family.fam-B",
            ".ft-family.fam-C",
            ".ft-family.fam-D",
            ".ft-name",
            ".ft-snap",
            ".ft-count",
        ):
            self.assertIn(selector, CSS)
        self.assertIn("缺口 3", CSS)


if __name__ == "__main__":
    unittest.main()

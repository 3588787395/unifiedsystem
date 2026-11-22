"""任务 18 单元 4：F 面收口族（②VU-14/15/16/17、①F4/F6/F7/F8——设计规范 v1.4
13.5.2/13.6/13.11，可视化规范 docs/deepseek_text_20261111_31e20d.txt L363-374 相关行）。

- VU-14/F4（13.5.2）：形态 B 交叉验证运行时面——config/xvalidate.py 增量（真实
  formulas.family_b 函数＝生产路径）vs 批量重算（研究路径）逐前缀 max|Δ|，
  精确对容差 1e-12、P² 近似对相对容差 5%（13.6.1 近似算法），seed=7 确定性。
- VU-15：形态 C 排名变化——V 槽变更记录（/api/slotlog 任务 18 单元 1 通道）
  键级 old→new，UI rankChangeHTML 渲染。
- VU-16/F6：形态 D 迭代次数/超时降级——_FnSampler return 分支结构化捕获 dret
  （iterations/converged/status，risk_parity 返回 dict）＋UI familyDHTML；
  迭代上限未收敛/对角退化＝降级标签。
- VU-17/F7/F8（13.6/13.11）：四层加速体系（算法→实现→架构→硬件）＋十项判定
  清单诚实裁决（config/accel.py：实现层 fail、硬件层 partial 有证据不虚标），
  graph()["accel"] 内嵌＋右下角 #accel-badge 摘要。
- 13.11.7：每调用分配计数——recent[].alloc（getallocatedblocks 差值）。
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
from config.xvalidate import run_xvalidate  # noqa: E402
from config.accel import accel_summary, FOUR_LAYERS, ACCEL_CHECKLIST  # noqa: E402
from engine.time_source import BacktestClock  # noqa: E402

RUNPY = (ROOT / "run.py").read_text(encoding="utf-8")
APP = (ROOT / "ui" / "app.js").read_text(encoding="utf-8")
CSS = (ROOT / "ui" / "style.css").read_text(encoding="utf-8")
XVAL = (ROOT / "config" / "xvalidate.py").read_text(encoding="utf-8")


def make_system():
    return run.System(
        interval=0.02,
        dsl=copy.deepcopy(BUSINESS_DSL),
        clock=BacktestClock(0.0),
        advance_step=1.2,
    )


class XvalidateTests(unittest.TestCase):
    """VU-14/F4：增量 vs 批量交叉验证（真实 family_b 函数，禁桩）。"""

    def test_xvalidate_all_pairs_pass(self):
        result = run_xvalidate()
        self.assertEqual(result["seed"], 7)
        self.assertEqual(result["n"], 48)
        self.assertEqual(len(result["pairs"]), 12)
        self.assertEqual(result["exact_pairs"], 11)
        self.assertTrue(result["all_pass"], "12 对应全过（增量 vs 批量）")
        self.assertTrue(result["exact_pass"], 11)
        self.assertLessEqual(result["exact_worst_diff"], 1e-12)
        p2 = [row for row in result["pairs"] if row["approx"]]
        self.assertEqual(len(p2), 1)
        self.assertLessEqual(p2[0]["error"], 0.05)

    def test_xvalidate_deterministic_and_real_functions(self):
        first = run_xvalidate()
        second = run_xvalidate()
        self.assertEqual(first, second, "seed=7 序列确定性——两次运行一致")
        self.assertIn("family_b", XVAL, "增量侧必须调用真实 formulas.family_b（禁桩）")
        for name in ("rolling_sum_init", "rolling_var_init", "rolling_max_init",
                     "ema_init", "rsi_init", "vwap_init", "p2_quantile_init"):
            self.assertIn(name, XVAL, "xvalidate 覆盖 %s" % name)


class AccelRegistryTests(unittest.TestCase):
    """VU-17/F7/F8：四层注册表＋十项清单诚实裁决。"""

    def test_four_layers_honest_verdicts(self):
        layers = {layer["key"]: layer for layer in FOUR_LAYERS}
        self.assertEqual(
            sorted(layers), ["algorithm", "architecture", "hardware", "implementation"]
        )
        self.assertEqual(layers["algorithm"]["verdict"], "pass")
        self.assertEqual(layers["implementation"]["verdict"], "fail",
                         "诚实：纯 Python 未选型向量化/JIT/原生内核/SIMD")
        self.assertEqual(layers["architecture"]["verdict"], "pass")
        self.assertEqual(layers["hardware"]["verdict"], "partial")
        for layer in FOUR_LAYERS:
            self.assertTrue(layer["evidence"], "每层必须带 file:line 证据")

    def test_checklist_ten_items_with_runtime_injection(self):
        rows = accel_summary(run_xvalidate())["checklist"]
        self.assertEqual(len(rows), 10)
        self.assertEqual([row["id"] for row in rows],
                         ["13.11.%d" % i for i in range(1, 11)])
        by_id = {row["id"]: row for row in rows}
        self.assertEqual(by_id["13.11.3"]["verdict"], "pass",
                         "13.11.3 运行时结论由交叉验证注入")
        self.assertIn("实跑", by_id["13.11.3"]["evidence"][-1])
        self.assertEqual(by_id["13.11.8"]["verdict"], "fail",
                         "13.11.8 诚实：生产热点未选型")
        counts = accel_summary(run_xvalidate())["checklist_counts"]
        self.assertEqual(sum(counts.values()), 10, "十项计数守恒")
        self.assertGreaterEqual(counts["pass"], 7)

    def test_graph_accel_embedded(self):
        system = make_system()
        for _ in range(2):
            system.pump()
        accel = system.graph()["accel"]
        self.assertEqual(len(accel["four_layers"]), 4)
        self.assertEqual(len(accel["checklist"]), 10)
        self.assertIsNotNone(accel["xvalidate"]["pairs"])
        self.assertTrue(accel["xvalidate"]["all_pass"])


class SamplerDretAllocTests(unittest.TestCase):
    """VU-16/F6（dret）＋13.11.7（每调用分配计数）。"""

    def test_family_d_dret_and_alloc(self):
        system = make_system()
        system.set_fn_trace(True)
        for _ in range(40):
            system.pump()
        funcs = system.fn_sampler.view()
        family_d = [row for row in funcs if row["family"] == "D"]
        self.assertTrue(family_d, "业务图应触达形态 D 优化函数（risk_parity 等）")
        risk = [row for row in family_d if "risk_parity" in row["key"]]
        self.assertTrue(risk, "risk_parity（Spinu 迭代解）应在采样内")
        dret = risk[0]["dret"]
        self.assertIsNotNone(dret, "risk_parity 返回 dict——dret 结构化捕获")
        self.assertIn(dret["status"], ("converged", "max_iter", "degenerate_diagonal"))
        self.assertIn("iterations", dret)
        self.assertIn("converged", dret)
        recent = risk[0]["recent"]
        self.assertTrue(recent)
        for snap in recent:
            self.assertIn("alloc", snap, "每调用分配计数（13.11.7）字段在")
            if snap["alloc"] is not None:
                self.assertGreaterEqual(int(snap["alloc"]), 0)

    def test_backend_wiring(self):
        self.assertIn("from config.accel import accel_summary", RUNPY)
        self.assertIn("from config.xvalidate import run_xvalidate", RUNPY)
        self.assertIn('"accel": accel_summary(run_xvalidate())', RUNPY)
        self.assertIn('record["family"] == "D"', RUNPY)
        self.assertIn('"dret": None', RUNPY)
        self.assertIn('"alloc": None', RUNPY)
        self.assertIn("self._allocs[frame_id] = sys.getallocatedblocks()", RUNPY)
        self.assertIn('record["recent"][-1]["alloc"] = max(', RUNPY)


class UiContractTests(unittest.TestCase):
    """面板契约：xvalidateHTML/rankChangeHTML/familyDHTML/accelHTML/#accel-badge。"""

    def test_ui_four_panels(self):
        self.assertIn("function xvalidateHTML(", APP)
        self.assertIn("形态 B 交叉验证（13.5.2：增量 vs 批量 · seed=", APP)
        self.assertIn("max|Δ| ", APP)
        self.assertIn("（P² 近似·相对）", APP)
        self.assertIn("function rankChangeHTML(", APP)
        self.assertIn("形态 C 排名变化（V 槽变更记录", APP)
        self.assertIn("function familyDHTML(", APP)
        self.assertIn("形态 D 定时调用（迭代次数/超时降级", APP)
        self.assertIn("降级/未收敛：status=", APP)
        self.assertIn("每调用分配 ", APP)
        self.assertIn("function accelHTML(", APP)
        self.assertIn("四层加速体系（13.6：算法→实现→架构→硬件）", APP)
        self.assertIn("十项判定清单（13.11：", APP)
        self.assertIn("function renderAccelBadge()", APP)
        self.assertIn('"accel-badge"', APP)
        self.assertIn("state.graph.accel", APP)

    def test_ui_mount_and_alloc_display(self):
        self.assertIn("xvalidateHTML(state.graph && state.graph.accel)", APP)
        self.assertIn("rankChangeHTML()", APP)
        self.assertIn("familyDHTML(funcs)", APP)
        self.assertIn("accelHTML(state.graph && state.graph.accel)", APP)
        self.assertIn("renderAccelBadge();", APP)
        self.assertIn('snap.alloc != null ? " · alloc " + String(snap.alloc) + " 块"', APP)

    def test_css_selectors(self):
        for selector in (".ft-block {", ".ft-block-title {", ".xv-row {", ".xv-all.ok {",
                         ".rk-row {", ".rk-key {", ".fd-row {", ".fd-degraded {",
                         ".al-layer {", ".al-check {", "#accel-badge {"):
            self.assertIn(selector, CSS)


if __name__ == "__main__":
    unittest.main()

# -*- coding: utf-8 -*-
"""任务 21（P2-22 套件诚实化，MF-23）机器验收探针（checklist 21.1）。

绑定文本（逐字，六源；复选框勾选无关正则——lead 复核勾选后本探针零改动，
T19 口径）：
- spec.md:135（.trae/specs/close-audit-gaps-v3-6/spec.md）：
  `P2-22（Task 21）套件诚实化（MF-23）。`
- tasks.md:156-157：
  `## Task 21｜P2-22 套件诚实化（MF-23）` /
  `- [ ] 21.1 按 3.5 改写后全量回归；"审查清单"不作判据。`
- checklist.md:96：`20.1 删定义→其余仍生成/运行（测试）。21.1 全量回归全绿。`
- 覆盖矩阵 spec-review-round1.md:349：
  `| P2-22 套件诚实化 | Task 21 | ⚠️ | "审查清单"非判据；需 MF-23 的具体断言 |`
- 审核项 22（.trae/specs/unified-body-platform-v3-6/independent-audit.md:265）：
  `22. **测试套件诚实化**：`tests/test_generate.py:57` 改名/改断言为 7 目标；`
  ``:126` 的 "runs_standalone" 改为在 `TemporaryDirectory` 且 `cwd=tmp`、``
  `无仓库路径的环境下运行，否则该测试应改名 `test_headless_script_runs_inside_repo`。`
- doc C §5.1:196-197（docs/deepseek_txt_20261123_8c4c78.txt，文件第 196/197 行）：
  `属性测试      随机事件序列下不变式成立                 定义变更/定时` /
  `模块测试      每个模块开关组合下行为正确               模块变更`

验收面（21.1——MF-23 具体断言为判据，"审查清单"不作判据）：
① MF-23 在位（tests/test_generate.py 四断言组，Task 3.5 成果钉死）：7 目标
   ＋名集合；反转 `assertNotIn("from run import System", ...)`；standalone
   ＝`TemporaryDirectory`＋`cwd=tmp`＋`env.pop("PYTHONPATH")`；inside_repo
   诚实重命名保留——源级在位钉＋功能钉（TARGETS/GENERATED_MARK 常量级＋
   headless 产物无 `from run import System`）；test_generate.py 断言源非
   checklist.md/independent-audit.md（21.1 后半句）。
② 属性层运行级执行面（任务 21 收口，doc C §5.1:196）：以定义为源独立装配
   引擎（compile_graph→EventBus/StateStore/BacktestClock，test_m2 装配
   模式）注入 8×6 种子化随机事件序列＋排空；三不变式逐序列断言（同种子
   确定性/无契约违反/有界缓冲不越界）；种子派生自定义摘要、与全局随机态
   无关、相邻种子序列相异（样本多样性）；无图诚实跳过（结构面照跑——
   生产可达路径＝删除检验基线扫，graphless 定义 generate 拒 400）；契约
   违反负例经接缝（compile_graph 毒化→ContractError→失败详情四项）；
   删除检验谱稳定（运行级面两轮一致，任务 20 门不破）。
③ 模块层运行级执行面（任务 21 收口，doc C §5.1:197）：组合镜像钉死
   （全开/全关/单开全矩阵运行摘要全等——定义级 modules 不进编译；接缝
   负例：摘要漂移→镜像失败详情如实）；节点级 M1/M2 生效（首个订阅输入
   流非复合节点 subscribe=off→投递零＋编译面清空——demo.mapper 选取钉
   死，复合体 clean.hotspot 跳过；首个产出非复合节点 produce=off→编译
   面清空）；定义级镜像功能钉（全开/全关同摘要）；确定性复跑。
④ 收口声明：过渡收口字面量（_RESIDUAL_A/_RESIDUAL_B，经拼接构造避免
   本探针自匹配）全仓零残留；深度声明与属性/模块 docstring 宣告运行级
   面在位；引擎惰性导入（definition_store 模块头无顶层 engine import）。
⑤ 预算与形状：单定义属性＋模块运行级面 <2s（lead 预算口径）；H10 套件
   条目四键 {passed, error, ms, failures}；run_test_suites 只读（记录零改）。
"""

from __future__ import annotations

import copy
import hashlib
import json
import os
import random
import re
import sys
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config.definition_store import DefinitionStore  # noqa: E402
from config.generate import GENERATED_MARK, TARGETS, generate_artifact  # noqa: E402
from config.testing import FAILURE_FIELDS, TEST_SUITES  # noqa: E402
from tests.test_lifecycle import LifecycleCase, make_definition  # noqa: E402

SPEC_DIR = ROOT / ".trae" / "specs" / "close-audit-gaps-v3-6"
AUDIT_PATH = (
    ROOT / ".trae" / "specs" / "unified-body-platform-v3-6" / "independent-audit.md")
DOC_C = ROOT / "docs" / "deepseek_txt_20261123_8c4c78.txt"

SEVEN_TARGETS = {
    "sdk-skeleton", "library", "headless-script", "ui-package",
    "execution-plan", "test-stub", "docs",
}

# 收口字面量经拼接构造（本探针自身不得含整串字面量——零残留钉自匹配规避）
_RESIDUAL_A = "随任务 2" + "0+"
_RESIDUAL_B = "任务 10 过渡实" + "现"
# 收口扫描范围（代码树＋测试＋文档；剔除运行数据/依赖/规格归档）
_SCAN_DIRS = ("config", "engine", "bodies", "tests", "sdk", "formulas",
              "market", "hooks", "docs")
_SCAN_SUFFIXES = (".py", ".md", ".js")
_SCAN_EXCLUDE_DIRS = {"__pycache__", "node_modules", ".git"}


def _read_lines(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read().splitlines()


class BindingTests(unittest.TestCase):
    """六源绑定在位（复选框勾选无关正则——lead 复核勾选后本组零改动）。"""

    def test_tasks_binding_tick_agnostic(self):
        lines = _read_lines(SPEC_DIR / "tasks.md")
        self.assertIn("## Task 21｜P2-22 套件诚实化（MF-23）", lines)
        pattern = re.compile(
            r"^-\s\[.\]\s21\.1 按 3\.5 改写后全量回归；\"审查清单\"不作判据。$")
        self.assertTrue(
            any(pattern.match(line) for line in lines),
            "tasks.md 21.1 复选框行（勾选无关）应在位")

    def test_spec_binding(self):
        lines = _read_lines(SPEC_DIR / "spec.md")
        self.assertIn("P2-22（Task 21）套件诚实化（MF-23）。", lines[134])

    def test_checklist_binding(self):
        self.assertIn("21.1 全量回归全绿。", _read_lines(SPEC_DIR / "checklist.md")[95])

    def test_matrix_binding(self):
        lines = _read_lines(SPEC_DIR / "spec-review-round1.md")
        self.assertIn(
            "| P2-22 套件诚实化 | Task 21 | ⚠️ |"
            " \"审查清单\"非判据；需 MF-23 的具体断言 |",
            lines)
        self.assertTrue(any("MF-23" in line and "必改" in line for line in lines))

    def test_audit_item_22(self):
        self.assertIn("22. **测试套件诚实化**：", _read_lines(AUDIT_PATH)[264])

    def test_doc_c_property_and_modules_rows(self):
        lines = _read_lines(DOC_C)
        self.assertTrue(any(
            "属性测试" in line and "随机事件序列下不变式成立" in line
            for line in lines[190:200]))
        self.assertTrue(any(
            "模块测试" in line and "每个模块开关组合下行为正确" in line
            for line in lines[190:200]))


class MF23InPlaceTests(unittest.TestCase):
    """21.1 前半：MF-23 四断言组在位（tests/test_generate.py，Task 3.5 成果）。"""

    def _source(self):
        with open(ROOT / "tests" / "test_generate.py", encoding="utf-8") as handle:
            return handle.read()

    def test_four_assertion_groups_in_place(self):
        source = self._source()
        for token in (
            "def test_targets_are_exactly_seven",
            'assertNotIn("from run import System"',
            "def test_headless_script_runs_standalone",
            "TemporaryDirectory",
            'env.pop("PYTHONPATH", None)',
            "def test_headless_script_runs_inside_repo",
        ):
            self.assertIn(token, source, "MF-23 断言组令牌缺失：%r" % token)

    def test_generate_test_not_checklist_driven(self):
        """21.1 后半：MF-23 断言源非审查清单/独立审核文本（审查清单不作判据）。"""
        source = self._source()
        self.assertNotIn("checklist.md", source)
        self.assertNotIn("independent-audit.md", source)

    def test_targets_functional_pin(self):
        self.assertEqual(7, len(TARGETS))
        self.assertEqual(SEVEN_TARGETS, set(TARGETS))

    def test_headless_artifact_functional_pin(self):
        dsl = {
            "streams": [
                {"name": "s", "schema": ["demo.in"], "key": "subject",
                 "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot",
                 "capacity": 8},
                {"name": "t", "schema": ["demo.mapped"], "key": "subject",
                 "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot",
                 "capacity": 8},
            ],
            "bodies": [
                {"id": "src", "type": "demo_mapper",
                 "subscribe": ["s"], "produce": ["t"]},
            ],
        }
        art = generate_artifact(dsl, "headless-script")
        self.assertIn(GENERATED_MARK, art["text"])
        self.assertNotIn("from run import System", art["text"])


class T21Case(LifecycleCase):
    """公共脚手架：临时 System＋管线到 Generated＋运行级面观测。"""

    def pipeline_to_generated(self, def_id="strategies.alpha"):
        status, body = self.create()
        self.assertEqual(200, status, body)
        self.assertEqual(200, self.call("validate", {"id": def_id})[0])
        self.assertEqual(200, self.call("generate", {"id": def_id})[0])
        return self.record(def_id)

    def counting_probe(self):
        """_run_graph_once 实例接缝：计数器＋透传（运行级面执行量观测）。"""
        store = self.system.definition_store
        original = store._run_graph_once
        counter = {"calls": 0, "definitions": []}

        def counting(definition, seed, event_count=None):
            counter["calls"] += 1
            counter["definitions"].append(definition)
            return original(definition, seed, event_count)

        store._run_graph_once = counting
        self.addCleanup(store.__dict__.pop, "_run_graph_once", None)
        return counter


class PropertyRuntimeFaceTests(T21Case):
    """② 属性层运行级执行面（doc C §5.1:196；随机事件序列下不变式成立）。"""

    def test_property_suite_passes_with_runtime_face(self):
        self.pipeline_to_generated()
        error, failures = self.system.definition_store._suite_property(
            self.record())
        self.assertEqual("", error)
        self.assertEqual([], failures)

    def test_runtime_face_executed_per_sample(self):
        self.pipeline_to_generated()
        counter = self.counting_probe()
        error, failures = self.system.definition_store._suite_property(
            self.record())
        self.assertEqual("", error)
        self.assertEqual([], failures)
        # 8 样本 × 2 次（同种子确定性复跑）＝16 次运行级执行
        self.assertGreaterEqual(counter["calls"], 16)

    def test_same_seed_same_digest_and_adjacent_seed_differs(self):
        self.pipeline_to_generated()
        definition = self.record()["definition"]
        store = self.system.definition_store
        base_seed = int(hashlib.sha256(
            json.dumps(definition, sort_keys=True, separators=(",", ":"),
                       ensure_ascii=False).encode("utf-8")
        ).hexdigest()[:16], 16)
        first = store._run_graph_once(definition, base_seed)
        second = store._run_graph_once(definition, base_seed)
        self.assertEqual(first["digest"], second["digest"])
        adjacent = store._run_graph_once(definition, base_seed + 1)
        self.assertNotEqual(
            first["digest"], adjacent["digest"],
            "相邻种子序列应相异（样本多样性）")

    def test_seed_independent_of_global_random_state(self):
        self.pipeline_to_generated()
        definition = self.record()["definition"]
        store = self.system.definition_store
        random.seed(12345)
        first = store._run_graph_once(definition, 777)
        random.seed(999)
        random.random()
        random.shuffle([1, 2, 3, 4, 5])
        second = store._run_graph_once(definition, 777)
        self.assertEqual(first["digest"], second["digest"])

    def test_invariants_backpressure_quiescence_inputs(self):
        self.pipeline_to_generated()
        definition = self.record()["definition"]
        stats = self.system.definition_store._run_graph_once(definition, 4242)
        self.assertEqual(0, stats["backpressure"])
        self.assertTrue(stats["quiesced"])
        self.assertEqual(
            {"demo.in", "ctl"}, set(stats["inputs"]),
            "DEMO_DSL 输入流推导（排除 timer.ticks/sys.*）")

    def test_contract_violation_negative_via_compile_poison(self):
        """契约违反负例（接缝）：compile_graph 毒化→ContractError→失败详情四项。"""
        self.pipeline_to_generated()
        import config.graph as graph_module
        from engine.core import ContractError

        def poison(graph):
            raise ContractError("毒化：契约违反探针")

        original = graph_module.compile_graph
        graph_module.compile_graph = poison
        self.addCleanup(setattr, graph_module, "compile_graph", original)
        error, failures = self.system.definition_store._suite_property(
            self.record())
        self.assertEqual("", error)
        self.assertEqual(1, len(failures))
        failure = failures[0]
        self.assertEqual(sorted(FAILURE_FIELDS), sorted(failure))
        self.assertIn("运行级事件序列样本 #0", failure["input"])
        self.assertIn("ContractError", failure["actual"])
        self.assertEqual("属性层：运行级执行异常", failure["diff"])

    def test_graphless_definition_skips_runtime_face_honestly(self):
        """无图定义：结构面照跑＋运行级面诚实跳过（生产路径＝删除检验基线扫）。"""
        record = {"definition": make_definition(with_contract=True)}
        record["definition"].pop("graph")
        store = self.system.definition_store
        counter = self.counting_probe()
        error, failures = store._suite_property(record)
        self.assertEqual("", error)
        self.assertEqual([], failures)
        self.assertEqual(0, counter["calls"], "无图定义不得执行运行级面")

    def test_deletion_check_spectrum_stable_with_runtime_faces(self):
        """删除检验谱稳定（任务 20 门不破：运行级面基线/删后两轮一致）。"""
        self.pipeline_to_generated()
        other = make_definition(def_id="demo.bravo")
        status, body = self.system.definition_http(
            "create_definition", {"definition": other}, operator="alice")
        self.assertEqual(200, status, body)
        self.assertEqual(
            200, self.system.definition_http(
                "validate", {"id": "demo.bravo"}, operator="alice")[0])
        self.assertEqual(
            200, self.system.definition_http(
                "generate", {"id": "demo.bravo"}, operator="alice")[0])
        report = self.system.definition_store.run_deletion_check(
            "strategies.alpha", operator="alice")
        self.assertTrue(report["passed"], report)
        checked = report["checked"]["demo.bravo"]
        self.assertFalse(checked["regression"], checked)


class ModulesRuntimeFaceTests(T21Case):
    """③ 模块层运行级执行面（doc C §5.1:197；每个模块开关组合下行为正确）。"""

    def test_modules_suite_passes_with_runtime_face(self):
        self.pipeline_to_generated()
        error, failures = self.system.definition_store._suite_modules(
            self.record())
        self.assertEqual("", error)
        self.assertEqual([], failures)

    def test_runtime_face_combo_mirror_and_node_pins_executed(self):
        self.pipeline_to_generated()
        counter = self.counting_probe()
        error, failures = self.system.definition_store._suite_modules(
            self.record())
        self.assertEqual("", error)
        self.assertEqual([], failures)
        # 13 组合＋全开复跑＋M1×2＋M2×2＝18 次运行级执行
        self.assertGreaterEqual(counter["calls"], 18)

    def test_m1_node_selection_demo_mapper_not_composite(self):
        """M1 节点选取钉死：首个订阅输入流的非复合节点＝demo.mapper。"""
        self.pipeline_to_generated()
        counter = self.counting_probe()
        error, failures = self.system.definition_store._suite_modules(
            self.record())
        self.assertEqual("", error)
        self.assertEqual([], failures)
        m1_graphs = [
            item["graph"] for item in counter["definitions"]
            if isinstance(item, dict) and isinstance(item.get("graph"), dict)
            and any(
                isinstance(node, dict)
                and isinstance(node.get("modules"), dict)
                and node["modules"].get("subscribe") is False
                for node in item["graph"].get("bodies") or [])
        ]
        self.assertTrue(m1_graphs, "M1 变体图应经运行级面执行")
        m1_nodes = [
            node for node in m1_graphs[0].get("bodies") or []
            if isinstance(node, dict)
            and isinstance(node.get("modules"), dict)
            and node["modules"].get("subscribe") is False
        ]
        self.assertEqual(1, len(m1_nodes))
        self.assertEqual("demo.mapper", m1_nodes[0]["id"])
        self.assertNotIn("children", m1_nodes[0], "复合体父体关闭须跳过")

    def test_m1_subscribe_off_zero_delivery_runtime(self):
        self.pipeline_to_generated()
        definition = self.record()["definition"]
        store = self.system.definition_store
        baseline = store._run_graph_once(definition, 9001)
        self.assertGreater(
            baseline["delivered"].get("demo.mapper", 0), 0,
            "基线 demo.mapper 有投递（零投递断言非空洞）")
        variant = copy.deepcopy(definition)
        for node in variant["graph"]["bodies"]:
            if node.get("id") == "demo.mapper":
                node["modules"] = dict(node.get("modules") or {})
                node["modules"]["subscribe"] = False
        stats = store._run_graph_once(variant, 9001)
        self.assertEqual(0, stats["delivered"].get("demo.mapper", 0))
        self.assertEqual([], stats["compiled"]["demo.mapper"]["subscribe"])

    def test_m2_produce_off_compiled_cleared_and_digest_differs(self):
        self.pipeline_to_generated()
        definition = self.record()["definition"]
        store = self.system.definition_store
        baseline = store._run_graph_once(definition, 9002)
        variant = copy.deepcopy(definition)
        for node in variant["graph"]["bodies"]:
            if node.get("id") == "demo.mapper":
                node["modules"] = dict(node.get("modules") or {})
                node["modules"]["produce"] = False
        stats = store._run_graph_once(variant, 9002)
        again = store._run_graph_once(variant, 9002)
        self.assertEqual([], stats["compiled"]["demo.mapper"]["produce"])
        self.assertEqual([], stats["compiled"]["demo.mapper"]["out_kinds"])
        self.assertEqual(stats["digest"], again["digest"])
        self.assertNotEqual(
            baseline["digest"], stats["digest"],
            "demo.mapper produce=off 应改变执行行为（下游 0 事件）")

    def test_definition_level_modules_mirror_runtime(self):
        """定义级 modules 声明镜像功能钉：全开/全关执行摘要全等（不进编译）。"""
        self.pipeline_to_generated()
        definition = self.record()["definition"]
        store = self.system.definition_store
        all_on = copy.deepcopy(definition)
        all_on["modules"] = {
            "subscribe": True, "produce": True, "timers": True,
            "children": True, "snapshot": True, "migration": True,
            "observe": True, "control": True, "view": True,
            "ui": True, "persist": True,
        }
        all_off = copy.deepcopy(definition)
        all_off["modules"] = {key: False for key in all_on["modules"]}
        on_stats = store._run_graph_once(all_on, 9003)
        off_stats = store._run_graph_once(all_off, 9003)
        self.assertEqual(on_stats["digest"], off_stats["digest"])

    def test_mirror_violation_negative_via_seam(self):
        """镜像负例（接缝）：组合运行摘要漂移→镜像失败详情如实记账。"""
        self.pipeline_to_generated()
        store = self.system.definition_store
        original = store._run_graph_once
        counter = {"n": 0}

        def drifting(definition, seed, event_count=None):
            counter["n"] += 1
            stats = original(definition, seed, event_count)
            stats = dict(stats)
            stats["digest"] = "fake-digest-%d" % counter["n"]
            return stats

        store._run_graph_once = drifting
        self.addCleanup(setattr, store, "_run_graph_once", original)
        error, failures = store._suite_modules(self.record())
        self.assertEqual("", error)
        mirror = [f for f in failures if "声明镜像" in f["input"]]
        self.assertEqual(1, len(mirror), failures)
        self.assertEqual("模块层：组合改运行行为（声明镜像被打破）", mirror[0]["diff"])


class ClosureTests(unittest.TestCase):
    """④ 收口声明：过渡字面量零残留＋运行级面宣告在位＋引擎惰性导入。"""

    def _iter_files(self):
        for name in _SCAN_DIRS:
            base = ROOT / name
            if not base.is_dir():
                continue
            for path in base.rglob("*"):
                if path.suffix not in _SCAN_SUFFIXES:
                    continue
                if any(part in _SCAN_EXCLUDE_DIRS for part in path.parts):
                    continue
                if not path.is_file():
                    continue
                yield path
        for name in ("run.py", "config.py", "setup.py"):
            path = ROOT / name
            if path.is_file():
                yield path

    def test_no_residual_transition_literals(self):
        """过渡收口字面量（_RESIDUAL_A/_RESIDUAL_B）全仓（代码＋文档）零残留。"""
        offenders = []
        for path in self._iter_files():
            try:
                text = path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            if _RESIDUAL_A in text or _RESIDUAL_B in text:
                offenders.append(str(path.relative_to(ROOT)))
        self.assertEqual([], offenders, "过渡字面量残留：%r" % offenders)

    def test_depth_declaration_declares_runtime_face(self):
        source = (ROOT / "config" / "definition_store.py").read_text(
            encoding="utf-8")
        self.assertIn("深度声明（任务 21 收口）", source)
        self.assertIn("运行级执行面在位", source)

    def test_property_and_modules_docstrings_declare_closure(self):
        source = (ROOT / "config" / "definition_store.py").read_text(
            encoding="utf-8")
        self.assertIn("运行级执行面（任务 21 收口：随机事件序列下不变式", source)
        self.assertIn(
            "组合镜像钉死——逐组合（全矩阵）以定义为源装配引擎注入排空", source)

    def test_engine_imports_lazy_in_definition_store(self):
        """引擎惰性导入：definition_store 模块头无顶层 engine import（装配期零权重）。"""
        with open(ROOT / "config" / "definition_store.py", encoding="utf-8") as handle:
            head = handle.read(2400)
        self.assertNotIn("\nfrom engine", head)
        self.assertNotIn("\nimport engine", head)


class BudgetShapeTests(T21Case):
    """⑤ 预算与形状：运行级面 <2s/定义＋H10 四键＋run_test_suites 只读。"""

    def test_property_modules_within_budget_and_h10_shape(self):
        record = self.pipeline_to_generated()
        before = copy.deepcopy(record)
        started = time.perf_counter()
        results = self.system.definition_store.run_test_suites(
            "strategies.alpha", suites=["property", "modules"], operator="alice")
        elapsed = time.perf_counter() - started
        self.assertTrue(results["passed"], results)
        self.assertLess(elapsed, 2.0, "属性＋模块运行级面超预算（%.2fs）" % elapsed)
        for suite in ("property", "modules"):
            item = results["suites"][suite]
            self.assertEqual(
                sorted(["passed", "error", "ms", "failures"]),
                sorted(item.keys()))
            self.assertTrue(item["passed"], item)
        self.assertEqual(
            ["property", "modules"], results["suitesRun"])
        self.assertEqual(
            record, self.system.definition_get("strategies.alpha"),
            "run_test_suites 只读（记录零改）")

    def test_test_suites_vocabulary_unchanged(self):
        self.assertEqual(
            ("contract", "snapshot", "property", "modules",
             "integration", "replay", "generation"),
            tuple(TEST_SUITES))


if __name__ == "__main__":
    unittest.main()

# -*- coding: utf-8 -*-
"""任务 12（P12/H30/D-12）状态栏前三指示：测试模块。

判据核对（lead 派工简报＋裁定：timer_heap_count 真算口径、干净新装
BUSINESS_DSL 值 12；doc D:74 状态栏七段前三指示——引擎不变 | 定时器
唯一 | 无第二通道）：
1. 干净仓库 /api/status 三字段真算——engine_integrity True（基线活算
   九文件 sha256 全等，A:297）／timer_heap_count＝12（干净新装
   BUSINESS_DSL 装配 TimerHeap.size 真算：工作台 CLI --dsl 缺省
   business（run.py:6399-6403），干净新装 12 条＝①clock.source/
   clock_tick/1.2 ②clock.heartbeat/clock.tick/1.2（固定心跳，
   end_time=now+CLOCK_SPAN 120s 有界——长跑到期出堆，活数可偏离）
   ③pool.candidate/expire_tick/2.0 ④pool.resident/expire_tick/2.0
   ⑤designer/autovalidate/2.0 ⑥clock.calendar/market_tick/2.4
   ⑦pool.candidate/alert_tick/3.0 ⑧pool.resident/alert_tick/3.0
   ⑨clean.hotspot/market.hotspot_score::score.tick/3.6（BUSINESS_DSL
   :1177 复合体 timers——DSL 级唯一声明）⑩pool.candidate/
   sector_check_tick/5.0 ⑪pool.resident/sector_check_tick/5.0
   ⑫designer/autosave/30.0；三注册源出处＝body 类
   timer_registrations()＋register_system_timers 固定心跳
   （backtest/runner.py:66-100）＋designer 双拍（run.py:926）；
   A:306 唯一定时器＝机制唯一：全部经同一 TimerHeap/TimerEvent，
   不新建定时机制）／telemetry_single_channel True（遥测自检，A:300）；
2. 篡改 engine/core.py 与 engine/store.py 副本各一 → integrity 计算均
   False（真算＋九文件清单生效）；临时副本目录注入，零工作树污染
   （审计隔离令）；
3. timer_heap_count 取活 System 实例（非字面量）——负证：再注册一
   timer → 堆数 12→13（lead 裁定口径）；
4. index.html 三徽标 span（D:74 序居任务 7 四项之前）＋ops.js
   dsStatusRefresh 三绑定（string-level）；
5. 链 C：基线文件 tools/engine_baseline.json 进 verify_artifacts CI
   哈希校验清单——本模块锁基线面（九文件清单＋真仓库活算全等）；
   链 C 集成面（verify() 注入/退出码/monkey-patch 骨架）由
   tests/test_task_h29_ci_verify.py ChainCEngineBaselineTests 锁（纯加
   组，审计预检㊂预声明）。

测试级说明：
- 构造显式 dsl=BUSINESS_DSL：System 缺省 DSL 是 DEMO_DSL（run.py:704
  「默认演示图」），工作台 /api/status 参照系是 BUSINESS_DSL（CLI
  --dsl 缺省 business）——镜像工作台缺省装配断言 12，不依赖缺省；
- 组名不以「Engine」开头（tests/test_m0.py test_single_engine_class
  锁全库字面 class-拼接-Engine 恰 1——engine/core.py:27 唯一；本文件
  docstring 同口径回避该字面）；
- 篡改一律在 tempfile 副本目录上做（copytree engine/* → 篡改副本），
  工作树零污染，测试顺序无关；
- timer_heap_count 是活数（心跳 120s 有界到期、注册/取消动态，长跑
  会话可偏离 12）；判据 1 钉干净新装系统值，本模块一律新构造断言。
"""

from __future__ import annotations

import json
import os
import shutil
import tempfile
import unittest

import run
from config.business_graph import BUSINESS_DSL
from engine.time_source import BacktestClock
from tools.engine_baseline import check_integrity

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENGINE_ROOT = os.path.join(ROOT, "engine")
BASELINE_PATH = os.path.join(ROOT, "tools", "engine_baseline.json")


def _make_headless_system():
    """无首屏 System——显式 BUSINESS_DSL（镜像工作台 --dsl 缺省装配；
    System 缺省是 DEMO_DSL，run.py:704）。"""
    return run.System(clock=BacktestClock(0.0), advance_step=1.2,
                      dsl=BUSINESS_DSL)


class StatusThreeIndicatorsTests(unittest.TestCase):
    """判据 1：干净仓库 /api/status 三字段真算（True/活堆数/True）。"""

    def test_c1_clean_status_three_fields(self):
        system = _make_headless_system()
        view = system.status_view()
        self.assertTrue(view["engine_integrity"],
                        "干净仓库引擎基线活算应为 True（A:297）")
        self.assertIsInstance(view["timer_heap_count"], int)
        # 干净新装 BUSINESS_DSL 活堆 12 条（lead 裁定清单，判据 1 括注
        # 全分解；A:306 唯一定时器＝机制唯一：全部经同一 TimerHeap/
        # TimerEvent，不新建定时机制）。
        self.assertEqual(12, view["timer_heap_count"])
        self.assertTrue(view["telemetry_single_channel"],
                        "干净仓库遥测自检应为 True（A:300 单一数据通道）")

    def test_c1_three_fields_top_level_alongside_task7_keys(self):
        """三顶键与任务 7 四段并列（纯加法：既有键全保留）。"""
        system = _make_headless_system()
        view = system.status_view()
        for key in ("ok", "modes", "invariants", "validation", "tests",
                    "genhash", "publish", "render"):
            self.assertIn(key, view, key)
        for key in ("engine_integrity", "timer_heap_count",
                    "telemetry_single_channel"):
            self.assertIn(key, view, key)


class TamperCopyIntegrityTests(unittest.TestCase):
    """判据 2：篡改副本（core.py/store.py 各一）→ integrity False——
    真算＋九文件清单生效；临时副本注入，零工作树污染。"""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="h30_tamper_")
        self.addCleanup(self._tmp.cleanup)
        self.copy_root = os.path.join(self._tmp.name, "engine")
        shutil.copytree(ENGINE_ROOT, self.copy_root)

    def _tamper_append(self, name, payload):
        with open(os.path.join(self.copy_root, name), "a",
                  encoding="utf-8") as handle:
            handle.write(payload)

    def test_c2_tampered_core_copy_false(self):
        self._tamper_append("core.py", "# 篡改探针\n")
        ok, detail = check_integrity(self.copy_root, BASELINE_PATH)
        self.assertFalse(ok)
        self.assertIn("core.py", detail)
        self.assertIn("哈希与基线不一致", detail)

    def test_c2_tampered_store_copy_false(self):
        self._tamper_append("store.py", "# 篡改探针\n")
        ok, detail = check_integrity(self.copy_root, BASELINE_PATH)
        self.assertFalse(ok)
        self.assertIn("store.py", detail)
        self.assertIn("哈希与基线不一致", detail)

    def test_c2_extra_file_breaks_nine_file_set(self):
        """九文件清单生效证：副本多一 .py → 文件集不一致（非仅哈希面）。"""
        self._tamper_append("extra_probe.py", "# 多余文件\n")
        ok, detail = check_integrity(self.copy_root, BASELINE_PATH)
        self.assertFalse(ok)
        self.assertIn("文件集与基线不一致", detail)
        self.assertIn("extra_probe.py", detail)

    def test_c2_missing_file_breaks_nine_file_set(self):
        os.remove(os.path.join(self.copy_root, "trace.py"))
        ok, detail = check_integrity(self.copy_root, BASELINE_PATH)
        self.assertFalse(ok)
        self.assertIn("文件集与基线不一致", detail)
        self.assertIn("trace.py", detail)


class LiveTimerHeapCountTests(unittest.TestCase):
    """判据 3：timer_heap_count 取活 System 实例真算（非字面量）。"""
    def test_c3_register_second_timer_increments_count(self):
        """负证（真算行为证，lead 裁定口径）：再注册一 timer → 12→13。"""
        system = _make_headless_system()
        before = system.status_view()["timer_heap_count"]
        self.assertEqual(12, before)
        system.timer_client.register("h30.probe", "h30.tick", 5.0)
        after = system.status_view()["timer_heap_count"]
        self.assertEqual(before + 1, after)
        self.assertEqual(13, after)

    def test_c3_count_matches_live_timerheap_size(self):
        """字段与活 TimerHeap.size 同源同值（status_view 锁内读同口径）。"""
        system = _make_headless_system()
        view = system.status_view()
        self.assertEqual(int(system.timer.size), view["timer_heap_count"])


class TelemetryChannelSelfCheckTests(unittest.TestCase):
    """telemetry_single_channel 真算自检（sys.monitor 聚合点＋白名单
    无漂移）；漂移负证经 patch run.INTERNAL_STREAMS 注入，测试后还原。"""

    def test_monitor_is_single_aggregation_point(self):
        """sys.monitor 为 sys.metrics 唯一聚合点：订阅口＋白名单形态
        （构造注入 INTERNAL_STREAMS 五成员 ∪ {sys.metrics}）。"""
        system = _make_headless_system()
        monitor = system.monitor_body
        self.assertEqual(run.METRICS_STREAM, monitor.metrics_stream)
        self.assertIn(run.METRICS_STREAM, monitor.subscribe or [])
        self.assertEqual(
            frozenset({run.METRICS_STREAM}) | frozenset(run.INTERNAL_STREAMS),
            monitor.internal_streams)
        # 白名单恰五成员（config.graph.INTERNAL_STREAMS :272 口径）
        self.assertEqual(5, len(frozenset(run.INTERNAL_STREAMS)))

    def test_white_list_drift_detected(self):
        """漂移负证（真算非字面量）：现行白名单多一成员（运行中漂移）
        → 构造时快照 ≠ 现行声明 → 自检 False；还原后 True。"""
        system = _make_headless_system()
        self.assertTrue(system.status_view()["telemetry_single_channel"])
        original = run.INTERNAL_STREAMS
        run.INTERNAL_STREAMS = frozenset(original) | {"sys.drift_probe"}
        try:
            view = system.status_view()
            self.assertFalse(view["telemetry_single_channel"])
        finally:
            run.INTERNAL_STREAMS = original
        self.assertTrue(system.status_view()["telemetry_single_channel"])


class StatusBarThreeBadgeTests(unittest.TestCase):
    """判据 4：三徽标 DOM（D:74 序居任务 7 四项之前）＋三绑定
    （string-level：span id ↔ /api/status 字段名同现 ops.js）。"""

    def test_c4_three_spans_in_d74_order(self):
        page = open(os.path.join(ROOT, "ui", "index.html"),
                    encoding="utf-8").read()
        for span_id in ("ds-status-engine", "ds-status-timer",
                        "ds-status-channel"):
            self.assertIn('id="%s"' % span_id, page, span_id)
        # 序遵 D:74：前三指示居任务 7 四项之前（首项校验状态之前）
        self.assertLess(page.index("ds-status-engine"),
                        page.index("ds-status-validation"))
        self.assertLess(page.index("ds-status-timer"),
                        page.index("ds-status-validation"))
        self.assertLess(page.index("ds-status-channel"),
                        page.index("ds-status-validation"))
        # 既有任务 7 四项保留（纯加法）
        for span_id in ("ds-status-validation", "ds-status-tests",
                        "ds-status-genhash", "ds-status-publish"):
            self.assertIn('id="%s"' % span_id, page, span_id)

    def test_c4_ops_bindings_reference_status_fields(self):
        ops = open(os.path.join(ROOT, "ui", "ops.js"),
                   encoding="utf-8").read()
        for span_id, field in (
            ("ds-status-engine", "engine_integrity"),
            ("ds-status-timer", "timer_heap_count"),
            ("ds-status-channel", "telemetry_single_channel"),
        ):
            self.assertIn('"%s"' % span_id, ops, span_id)
            self.assertIn(field, ops, field)
        # 既有四对 .text 绑定数组保留（任务 7，纯加法）
        for span_id in ("ds-status-validation", "ds-status-tests",
                        "ds-status-genhash", "ds-status-publish"):
            self.assertIn('"%s"' % span_id, ops, span_id)
        # dsStatusRefresh 内三映射（字符串证据段）
        refresh = ops[ops.index("async function dsStatusRefresh"):]
        for literal in ("引擎一致", "定时器 ×", "单通道"):
            self.assertIn(literal, refresh, literal)


class BaselineChainCTests(unittest.TestCase):
    """判据 5（基线面）：基线文件九文件清单＋真仓库活算全等；链 C 集成面
    由 tests/test_task_h29_ci_verify.py ChainCEngineBaselineTests 锁。"""

    def test_c5_baseline_manifest_nine_files(self):
        with open(BASELINE_PATH, encoding="utf-8") as handle:
            baseline = json.load(handle)
        files = baseline.get("files") or {}
        self.assertEqual(
            sorted(["__init__.py", "body.py", "bus.py", "core.py",
                    "envelope.py", "store.py", "timer.py", "time_source.py",
                    "trace.py"]),
            sorted(files))
        for name, digest in files.items():
            self.assertIsInstance(name, str)
            self.assertRegex(digest, r"^[0-9a-f]{64}$")

    def test_c5_clean_repo_live_check_true(self):
        ok, detail = check_integrity(ENGINE_ROOT, BASELINE_PATH)
        self.assertTrue(ok, detail)

    def test_c5_baseline_file_in_ci_hash_face(self):
        """基线文件在仓库内（CI checkout 自动覆盖；.github/workflows 零改动
        ——既有 --all 步经链 C 自动核基线）。"""
        self.assertTrue(os.path.isfile(BASELINE_PATH))
        workflow = os.path.join(ROOT, ".github", "workflows", "ci.yml")
        self.assertTrue(os.path.isfile(workflow))
        with open(workflow, encoding="utf-8") as handle:
            self.assertIn("verify_artifacts.py --all", handle.read())


if __name__ == "__main__":
    unittest.main()

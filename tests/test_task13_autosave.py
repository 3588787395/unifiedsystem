# -*- coding: utf-8 -*-
"""任务 13（P1-13 草稿持久化 MF-7）回归测试。

覆盖面（tasks.md 13.1-13.2 / checklist 86-87 / spec-review-round1 MF-7）：

① 受控钟单元（BacktestClock 显式 advance 按 worker 节奏步进泵帧，零真睡
    眠——timer.ticks 有界流对一次性跳变按背压拒收，与生产恒步泵帧不符）：
    autosave 拍驱动草稿落盘（内容逐键：schema/text/rev/saved_rev/seq/view/
    selection/ts）；无拍不写（未跨 30s 引擎秒草稿不存在）；空设计不写（首
    次 set_model 前无可落内容）；变更即写（空闲拍不空转重写、改动后一拍内
    落定）；写盘不对齐 saved_rev（dirty 语义＝发布收口 designer_mark_saved）；
    无泵不落盘（无后台 autosave 线程/定时器机制）；timer_log 含
    designer.autosave 的 register（装配期）/publish（拍后）；/api/graph
    designer.timer 30.0/2.0 字面（checklist 86 curl 口径）＋堆唯一
    （heap_size==entries 数）；源扫描无 threading.Timer/sched/setInterval
    第二机制；
② 启动恢复单元：草稿在→set_model 正规链回填（render 即返草稿设计）＋
   rev/saved_rev（dirty 跨重启保留）/selection 恢复；恢复后无改动拍不重写；
   无草稿零副作用；损坏/schema 不识别/文本不合法打印告警跳过且不阻塞后续
   写盘（下拍自愈）；
②b 断开兜底复泵单元（设计模式 pause=true 断开后拍停摆——worker 既有
   暂停唤醒内检查「暂停 ∧ 草稿未收口 ∧ 客户端 DRAFT_RESUME_GRACE 无
   请求」）：断开→复泵→拍补写；已连接（活跃戳新鲜）/设计器无未落盘内容/
   已落盘（本质＝上次载荷）/本就运行均不复泵；
③ 实时 e2e（真实 run.py 子进程＋Playwright Chromium）：服务端播种→开页进
   设计→画布右键建体（rev++）→关页断开→强轮询草稿 ≤30s 实秒落盘（记录
   实测间隔；轮询条件携带内容防陈旧快照）→重载页面 DOM 卡片在→硬杀服务
   （崩溃）→同端口重启→就绪轮询→开页 DOM 卡片仍在（草稿恢复经正规链）→
   清 localStorage 重载仍恢复（localStorage 非模型真相——本任务零 UI 改动、
   未新增 localStorage 副本）。
"""

from __future__ import annotations

import faulthandler
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import run  # noqa: E402
from engine.time_source import BacktestClock, LiveClock  # noqa: E402


def _http_json(url, payload=None, timeout=15, method=None):
    """轻量 JSON 请求：无 payload 且无 method 为 GET，否则按 method（缺省 POST）。"""
    if payload is None and method is None:
        request = urllib.request.Request(url, method="GET")
    else:
        request = urllib.request.Request(
            url,
            data=json.dumps(payload or {}, ensure_ascii=False).encode("utf-8"),
            method=(method or ("POST" if payload is not None else "GET")))
        request.add_header("Content-Type", "application/json; charset=utf-8")
    with urllib.request.urlopen(request, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _advance_like_worker(system, engine_seconds, step=2.0):
    """按 worker 节奏以 ≤2.0 引擎秒/帧步进推进受控钟并逐帧泵帧（零真睡眠）。

    timer.ticks 为有界流（容量 64）：一次性跳变 30s 会把同帧全部到期拍事件
    一次性提交，末段事件按背压拒收（含 autosave 拍）——生产 worker 恒以
    interval≈0.15s 实秒步进泵帧，单帧到期事件个位数、无突发。步进推进与
    生产节奏等价，拍事件随弹随投递。
    """
    remaining = float(engine_seconds)
    while remaining > 1e-9:
        now_step = min(step, remaining)
        system.clock.advance(now_step)
        system.pump()
        remaining -= now_step


# ---------------------------------------------------------------------------
# ① 受控钟单元：autosave 拍驱动落盘
# ---------------------------------------------------------------------------

class Task13AutosaveUnitTests(unittest.TestCase):
    """BacktestClock 显式 advance 跨拍（30s 引擎秒＝autosave 首拍点）。"""

    SEED = {
        "version": "v1",
        "name": "任务13单测设计",
        "streams": [
            {"name": "demo.in", "schema": ["demo.in"], "key": "subject",
             "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot",
             "capacity": 64},
        ],
        "bodies": [
            {"id": "t13.node", "type": "entity", "label": "探针体",
             "subscribe": [], "produce": []},
        ],
    }

    @classmethod
    def setUpClass(cls):
        # 共享系统仅做只读断言（graph/源扫描），同样落临时目录防仓库写入
        cls._tmp = tempfile.TemporaryDirectory()
        cls.system = run.System(0.15, clock=BacktestClock(0.0),
                                artifacts_dir=cls._tmp.name)

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def _system(self, artifacts_dir):
        return run.System(0.15, clock=BacktestClock(0.0),
                          artifacts_dir=artifacts_dir)

    def _seed(self, system, model=None):
        result = system.designer_event(
            "set_model",
            {"text": json.dumps(model or self.SEED, ensure_ascii=False),
             "reason": "单测播种"})
        self.assertTrue(result["ok"], result)
        return result

    def _cross_beat(self, system, engine_seconds=30.1):
        """受控钟跨拍：按 worker 节奏步进推进（零真睡眠）。"""
        _advance_like_worker(system, engine_seconds)

    def test_graph_designer_timer_literal(self):
        """checklist 86 curl 口径：designer 卡 timer 30.0/2.0 且 kind=autosave。"""
        graph = self.system.graph()
        bodies = {item["id"]: item for item in graph["bodies"]}
        timer = bodies["designer"]["timer"]
        self.assertIsNotNone(timer, "designer 体卡须带定时器字段")
        self.assertEqual("autosave", timer["kind"])
        entries = {row["kind"]: row for row in timer["entries"]}
        self.assertEqual({"autosave", "autovalidate"}, set(entries))
        self.assertEqual(30.0, entries["autosave"]["interval"])
        self.assertEqual(2.0, entries["autovalidate"]["interval"])

    def test_beat_writes_draft_content(self):
        """13.2：autosave 拍落草稿；内容逐键；写盘不对齐 saved_rev。"""
        with tempfile.TemporaryDirectory() as tmp:
            system = self._system(tmp)
            self._seed(system)
            # 未跨拍：泵帧无 autosave 拍 → 无草稿（TimerEvent 驱动，非每帧写）
            system.pump()
            system.pump()
            self.assertFalse(os.path.exists(system.draft_path),
                             "无 autosave 拍不落盘")
            self._cross_beat(system)
            self.assertTrue(os.path.exists(system.draft_path), "跨拍后草稿落盘")
            with open(system.draft_path, "r", encoding="utf-8") as handle:
                draft = json.load(handle)
            self.assertEqual(1, draft["schema"])
            self.assertIn("t13.node", draft["text"])
            self.assertEqual(1, draft["rev"])
            self.assertEqual(0, draft["saved_rev"],
                             "草稿写盘不对齐 saved_rev（dirty 语义＝发布收口）")
            self.assertGreaterEqual(draft["seq"], 1)
            self.assertEqual({}, draft["view"])
            self.assertEqual([], draft["selection"])
            self.assertIsInstance(draft["ts"], float)
            render = system.designer_render()
            self.assertGreaterEqual(render["beats"]["autosave"], 1)
            self.assertTrue(render["dirty"], "rev≠saved_rev：写盘不等于保存")
            self.assertEqual("", system.draft_error)

    def test_no_beat_no_write(self):
        """拍边界：29.9s 未到期不写，跨过 30.0 首拍点即写。"""
        with tempfile.TemporaryDirectory() as tmp:
            system = self._system(tmp)
            self._seed(system)
            self._cross_beat(system, 29.9)
            self.assertFalse(os.path.exists(system.draft_path),
                             "29.9s 未到 autosave 首拍点（30.0）不落盘")
            self._cross_beat(system, 0.2)
            self.assertTrue(os.path.exists(system.draft_path),
                            "跨过 30.0 拍点即落盘")

    def test_empty_design_beat_skips_write(self):
        """空设计（首次 set_model 前 text 空）跨拍不落盘——无可落内容。"""
        with tempfile.TemporaryDirectory() as tmp:
            system = self._system(tmp)
            self._cross_beat(system)
            render = system.designer_render()
            self.assertGreaterEqual(render["beats"]["autosave"], 1)
            self.assertFalse(os.path.exists(system.draft_path),
                             "空设计拍不写文件")

    def test_change_only_no_rewrite_on_idle_beat(self):
        """写盘条件＝仅变更时：空闲拍不空转重写（ts 不变证未写）。"""
        with tempfile.TemporaryDirectory() as tmp:
            system = self._system(tmp)
            self._seed(system)
            self._cross_beat(system)
            with open(system.draft_path, "r", encoding="utf-8") as handle:
                first = json.load(handle)
            self._cross_beat(system)
            with open(system.draft_path, "r", encoding="utf-8") as handle:
                second = json.load(handle)
            self.assertEqual(first, second, "空闲拍（无变更）不重写草稿")
            self.assertGreaterEqual(
                system.designer_render()["beats"]["autosave"], 2,
                "拍在走（写盘条件不影响节拍本身）")
            # 改动（selection 变化属本质载荷）→ 下一拍落定
            result = system.designer_event("select", {"ids": ["t13.node"]})
            self.assertTrue(result["ok"], result)
            self._cross_beat(system)
            with open(system.draft_path, "r", encoding="utf-8") as handle:
                third = json.load(handle)
            self.assertEqual(["t13.node"], third["selection"])
            self.assertNotEqual(first["ts"], third["ts"], "变更后拍内重写")

    def test_publish_closure_reflects_in_draft(self):
        """发布收口（designer_mark_saved）后下一拍草稿带 saved_rev=rev。"""
        with tempfile.TemporaryDirectory() as tmp:
            system = self._system(tmp)
            self._seed(system)
            self._cross_beat(system)
            with open(system.draft_path, "r", encoding="utf-8") as handle:
                first = json.load(handle)
            self.assertEqual(0, first["saved_rev"])
            system.designer_mark_saved()
            self._cross_beat(system)
            with open(system.draft_path, "r", encoding="utf-8") as handle:
                second = json.load(handle)
            self.assertEqual(1, second["saved_rev"], "收口口径随拍入盘")

    def test_no_background_autosave_mechanism(self):
        """无泵不落盘：LiveClock 挂机 1s 无草稿（无后台线程/定时器写盘）。"""
        with tempfile.TemporaryDirectory() as tmp:
            system = run.System(0.15, clock=LiveClock(), artifacts_dir=tmp)
            self._seed(system)
            time.sleep(1.0)
            self.assertFalse(os.path.exists(system.draft_path),
                             "无泵帧即无 autosave 拍——落盘只在 TimerEvent 拍后")

    def test_timer_log_designer_autosave_and_unique_heap(self):
        """timer_log 含 designer.autosave register（装配期）/publish（拍后）；
        堆唯一。trace 定时器台账环形 200 上限——register 在重泵前断言。"""
        with tempfile.TemporaryDirectory() as tmp:
            system = self._system(tmp)
            self._seed(system)
            # 装配期 register（此时台账仅挂载动作，无淘汰）
            log = system.trace.timer_log()
            registers = [row for row in log
                         if row["action"] == "register"
                         and row["body_id"] == "designer"]
            self.assertTrue(
                any(row["kind"] == "autosave" for row in registers),
                "timer_log 须含 designer.autosave register")
            self.assertTrue(
                any(row["kind"] == "autovalidate" for row in registers),
                "timer_log 须含 designer.autovalidate register")
            self._cross_beat(system)
            log = system.trace.timer_log()
            publishes = [row for row in log
                         if row["action"] == "publish"
                         and row["body_id"] == "designer"
                         and row["kind"] == "autosave"]
            self.assertTrue(publishes,
                            "timer_log 须含 designer.autosave publish（拍已过）")
            timers = system.telemetry()["timers"]
            entries = {(row["body"], row["kind"]): row
                       for row in timers["entries"]}
            self.assertEqual(30.0, entries[("designer", "autosave")]["interval"])
            self.assertEqual(
                2.0, entries[("designer", "autovalidate")]["interval"])
            self.assertEqual(
                len(timers["entries"]), timers["heap_size"],
                "堆唯一：heap_size==entries 数（无第二堆）")

    def test_source_scan_no_second_timer_mechanism(self):
        """源扫描：autosave 无 threading.Timer/sched/setInterval 第二机制。"""
        run_src = (ROOT / "run.py").read_text(encoding="utf-8")
        designer_src = (ROOT / "bodies" / "designer.py").read_text(encoding="utf-8")
        for src in (run_src, designer_src):
            self.assertNotIn("threading.Timer", src)
            self.assertNotIn("sched.scheduler", src)
            self.assertNotIn("import sched", src)
            self.assertNotIn("setInterval", src)
        # 落盘唯一挂钩在 pump 泵帧内；恢复引导在 main() 启动序列
        self.assertEqual(1, run_src.count("self._autosave_draft_tick()"))
        self.assertEqual(1, run_src.count("system.designer_draft_bootstrap()"))
        self.assertEqual(1, run_src.count("DESIGNER_DRAFT_SCHEMA = 1"))


# ---------------------------------------------------------------------------
# ② 启动恢复单元：designer_draft_bootstrap
# ---------------------------------------------------------------------------

class Task13RecoveryUnitTests(unittest.TestCase):
    """启动引导：草稿→正规链回填；无草稿零副作用；损坏告警跳过不阻塞。"""

    SEED = Task13AutosaveUnitTests.SEED

    def test_bootstrap_restores_draft_via_formal_chain(self):
        with tempfile.TemporaryDirectory() as tmp:
            first = run.System(0.15, clock=BacktestClock(0.0), artifacts_dir=tmp)
            first.designer_event(
                "set_model",
                {"text": json.dumps(self.SEED, ensure_ascii=False),
                 "reason": "恢复单测播种"})
            first.designer_event("select", {"ids": ["t13.node"]})
            _advance_like_worker(first, 30.1)
            draft_path = first.draft_path
            self.assertTrue(os.path.exists(draft_path))

            second = run.System(0.15, clock=BacktestClock(0.0), artifacts_dir=tmp)
            self.assertEqual(draft_path, second.draft_path)
            result = second.designer_draft_bootstrap()
            self.assertTrue(result["ok"], result)
            self.assertTrue(result["recovered"], result)
            render = second.designer_render()
            ids = {item.get("id")
                   for item in (render.get("model") or {}).get("bodies") or []}
            self.assertIn("t13.node", ids, "恢复后 render 即返草稿设计")
            self.assertEqual(["t13.node"], render["selection"],
                             "selection 经 select 正规链回填（渲染镜像同步）")
            self.assertEqual(1, render["rev"])
            designer_state = second._designer_body_state("designer") or {}
            self.assertEqual(0, designer_state.get("saved_rev"),
                             "saved_rev 原样恢复不对齐")
            self.assertTrue(render["dirty"], "dirty 语义跨重启保留")
            # 恢复即同步比对基准：无改动拍不重写（仅变更时写口径）
            with open(draft_path, "r", encoding="utf-8") as handle:
                before = json.load(handle)
            _advance_like_worker(second, 30.1)
            with open(draft_path, "r", encoding="utf-8") as handle:
                after = json.load(handle)
            self.assertEqual(before, after, "恢复后无改动拍不重写草稿")

    def test_bootstrap_no_draft_zero_side_effect(self):
        with tempfile.TemporaryDirectory() as tmp:
            system = run.System(0.15, clock=BacktestClock(0.0), artifacts_dir=tmp)
            result = system.designer_draft_bootstrap()
            self.assertTrue(result["ok"], result)
            self.assertFalse(result["recovered"], result)
            self.assertEqual("no-draft", result["reason"])
            render = system.designer_render()
            self.assertFalse(render.get("model"), "无草稿零副作用：不播种")
            self.assertEqual(0, render["rev"])
            self.assertFalse(os.path.exists(system.draft_path))

    def test_bootstrap_corrupt_draft_skips_then_self_heals(self):
        with tempfile.TemporaryDirectory() as tmp:
            system = run.System(0.15, clock=BacktestClock(0.0), artifacts_dir=tmp)
            os.makedirs(os.path.dirname(system.draft_path), exist_ok=True)
            with open(system.draft_path, "w", encoding="utf-8") as handle:
                handle.write("{not-json")
            result = system.designer_draft_bootstrap()
            self.assertFalse(result["ok"], result)
            self.assertFalse(result["recovered"], result)
            self.assertEqual("unreadable", result["reason"])
            self.assertFalse(system.designer_render().get("model"),
                             "损坏草稿不回填")
            # 不阻塞后续：改动后下一拍以当前态重写覆盖（自愈）
            system.designer_event(
                "set_model",
                {"text": json.dumps(self.SEED, ensure_ascii=False),
                 "reason": "损坏后重播种"})
            _advance_like_worker(system, 30.1)
            with open(system.draft_path, "r", encoding="utf-8") as handle:
                draft = json.load(handle)
            self.assertIn("t13.node", draft["text"], "损坏文件被当前态覆盖")

    def test_bootstrap_bad_text_skips(self):
        with tempfile.TemporaryDirectory() as tmp:
            system = run.System(0.15, clock=BacktestClock(0.0), artifacts_dir=tmp)
            os.makedirs(os.path.dirname(system.draft_path), exist_ok=True)
            with open(system.draft_path, "w", encoding="utf-8") as handle:
                json.dump({"schema": 1, "text": "{bad", "rev": 3,
                           "saved_rev": 2}, handle)
            result = system.designer_draft_bootstrap()
            self.assertFalse(result["recovered"], result)
            self.assertEqual("text", result["reason"])
            self.assertFalse(system.designer_render().get("model"))

    def test_bootstrap_unknown_schema_skips(self):
        with tempfile.TemporaryDirectory() as tmp:
            system = run.System(0.15, clock=BacktestClock(0.0), artifacts_dir=tmp)
            os.makedirs(os.path.dirname(system.draft_path), exist_ok=True)
            with open(system.draft_path, "w", encoding="utf-8") as handle:
                json.dump({"schema": 99, "text": "{}"}, handle)
            result = system.designer_draft_bootstrap()
            self.assertFalse(result["recovered"], result)
            self.assertEqual("schema", result["reason"])
            self.assertFalse(system.designer_render().get("model"))


# ---------------------------------------------------------------------------
# ②b 断开兜底复泵（MF-7：设计模式 pause=true，断开后拍停摆——worker 唤醒内
#     检查「暂停 ∧ 草稿未收口 ∧ 客户端 DRAFT_RESUME_GRACE 无请求」）
# ---------------------------------------------------------------------------

class Task13DisconnectResumeUnitTests(unittest.TestCase):
    """auto_resume_for_pending_draft：断开→复泵→拍补写；已连接/无待补不扰。"""

    SEED = {
        "version": "v1", "name": "任务13断开兜底", "streams": [], "bodies": [
            {"id": "t13.disc", "type": "entity", "label": "断开探针",
             "subscribe": [], "produce": []},
        ],
    }

    def _system(self, artifacts_dir):
        return run.System(0.15, clock=BacktestClock(0.0),
                          artifacts_dir=artifacts_dir)

    def _seed(self, system):
        result = system.designer_event(
            "set_model",
            {"text": json.dumps(self.SEED, ensure_ascii=False),
             "reason": "断开兜底播种"})
        self.assertTrue(result["ok"], result)

    def _stale(self, system, seconds=1.0):
        """模拟客户端已断开：最近活跃戳早于宽限窗。"""
        system._client_seen_at = (time.time() - run.DRAFT_RESUME_GRACE
                                  - seconds)

    def test_disconnect_pending_draft_resumes_and_lands(self):
        with tempfile.TemporaryDirectory() as tmp:
            system = self._system(tmp)
            self._seed(system)  # 有未落盘内容（拍未跨）
            system.paused = True  # 设计模式暂停（ui/ops.js MODES.design.pause）
            self._stale(system)
            self.assertTrue(system.auto_resume_for_pending_draft())
            self.assertFalse(system.paused)  # 复泵
            _advance_like_worker(system, 30.1)  # 复泵后拍补写
            with open(system.draft_path, encoding="utf-8") as handle:
                draft = json.load(handle)
            self.assertIn("t13.disc", str(draft.get("text")))
            self.assertEqual(1, draft.get("schema"))

    def test_connected_client_keeps_pause(self):
        with tempfile.TemporaryDirectory() as tmp:
            system = self._system(tmp)
            self._seed(system)
            system.paused = True
            system.note_client_seen()  # 浏览器遥测轮询档（0.6s/2s）：在线
            self.assertFalse(system.auto_resume_for_pending_draft())
            self.assertTrue(system.paused)

    def test_clean_designer_stays_paused(self):
        with tempfile.TemporaryDirectory() as tmp:
            system = self._system(tmp)  # 设计器空：无未落盘内容
            system.paused = True  # 显式暂停
            self._stale(system)
            self.assertFalse(system.auto_resume_for_pending_draft())
            self.assertTrue(system.paused)

    def test_landed_draft_not_pending(self):
        with tempfile.TemporaryDirectory() as tmp:
            system = self._system(tmp)
            self._seed(system)
            _advance_like_worker(system, 30.1)  # 拍已落盘：本质＝上次载荷
            system.paused = True
            self._stale(system)
            self.assertFalse(system.auto_resume_for_pending_draft())
            self.assertTrue(system.paused)

    def test_running_system_no_op(self):
        with tempfile.TemporaryDirectory() as tmp:
            system = self._system(tmp)
            self._seed(system)
            system.paused = False  # 本就运行：无暂停可解
            self._stale(system)
            self.assertFalse(system.auto_resume_for_pending_draft())
            self.assertFalse(system.paused)


# ---------------------------------------------------------------------------
# ③ 实时 e2e：断开→≤30s 落草稿；崩溃→重启恢复（真实 run.py 子进程）
# ---------------------------------------------------------------------------

class Task13HeadlessTests(unittest.TestCase):
    """13.2 验收：真实服务器＋Chromium——断开落草稿与崩溃恢复（DOM 断言）。"""

    SEED_TEXT = json.dumps({
        "version": "v1",
        "name": "任务13验收设计",
        "streams": [
            {"name": "demo.in", "schema": ["demo.in"], "key": "subject",
             "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot",
             "capacity": 64},
            {"name": "demo.out", "schema": ["demo.mapped"], "key": "subject",
             "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot",
             "capacity": 64},
            {"name": "ctl", "schema": ["ctrl.timer.register",
                                       "ctrl.graph.switch"],
             "key": "subject", "order": "FIFO", "buffer": "Bounded",
             "semantics": "Command", "capacity": 32},
        ],
        "bodies": [],
    }, ensure_ascii=False)

    @classmethod
    def setUpClass(cls):
        faulthandler.dump_traceback_later(600, exit=True)
        cls.draft_path = ROOT / "artifacts" / "drafts" / "designer.json"
        cls._clean_draft()
        cls._log = tempfile.NamedTemporaryFile(
            prefix="task13_server_", suffix=".log", delete=False)
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            cls.port = probe.getsockname()[1]
        cls.base = "http://127.0.0.1:%d" % cls.port
        cls.server = cls._boot_server()
        cls._wait_ready(cls.server)
        try:
            from playwright.sync_api import sync_playwright
        except ImportError as exc:
            cls._stop_server()
            raise AssertionError("playwright 缺失（pip install playwright）：%s" % exc)
        cls.pw = sync_playwright().start()
        try:
            cls.browser = cls.pw.chromium.launch()
        except Exception as exc:  # noqa: BLE001 —— 浏览器缺失给出安装指引
            cls._stop_server()
            raise AssertionError(
                "chromium 缺失（python -m playwright install chromium）：%s" % exc)

    @classmethod
    def tearDownClass(cls):
        faulthandler.cancel_dump_traceback_later()
        if getattr(cls, "browser", None):
            cls.browser.close()
        if getattr(cls, "pw", None):
            cls.pw.stop()
        cls._stop_server()
        if getattr(cls, "_log", None):
            cls._log.close()
            try:
                os.unlink(cls._log.name)
            except OSError:
                pass
        cls._clean_draft()

    @classmethod
    def _clean_draft(cls):
        """清理仓库草稿（setUp 前置保证确定性轮询；收尾清运行残留）。"""
        for path in (cls.draft_path, Path(str(cls.draft_path) + ".tmp")):
            try:
                path.unlink()
            except FileNotFoundError:
                pass

    @classmethod
    def _boot_server(cls):
        return subprocess.Popen(
            [sys.executable, "run.py", "--port", str(cls.port)],
            cwd=str(ROOT), stdout=cls._log, stderr=subprocess.STDOUT,
            env=dict(os.environ, PYTHONUTF8="1"))

    @classmethod
    def _wait_ready(cls, server, timeout=90):
        deadline = time.time() + timeout
        while True:
            if server.poll() is not None:
                raise AssertionError("服务进程提前退出：%s" % cls._read_log())
            try:
                _http_json(cls.base + "/api/graph", timeout=2)
                return
            except Exception:  # noqa: BLE001 —— 未就绪继续等
                if time.time() > deadline:
                    raise AssertionError(
                        "服务 %ds 未就绪：%s" % (timeout, cls._read_log()))
                time.sleep(0.5)

    @classmethod
    def _stop_server(cls):
        server = getattr(cls, "server", None)
        if server is not None and server.poll() is None:
            server.terminate()
            try:
                server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait(timeout=10)

    @classmethod
    def _read_log(cls):
        try:
            with open(cls._log.name, "rb") as handle:
                handle.seek(0, os.SEEK_END)
                size = handle.tell()
                handle.seek(max(0, size - 4000))
                return handle.read().decode("utf-8", "replace")
        except OSError:
            return ""

    def _enter_design(self, page, expect=None):
        page.click('#mode-bar [data-mode="design"]')
        page.wait_for_function(
            """(expectText) => {
                const el = document.getElementById("design-json");
                if (!el) return false;
                const value = el.value || "";
                if (expectText) return value.indexOf(expectText) >= 0;
                return value.length > 10;
            }""", arg=expect, timeout=30000)

    def test_disconnect_autosave_then_crash_recovery(self):
        base = self.base
        # 服务端播种验收基座（test_task8_inspector 先例：三流含 ctl）
        seed = _http_json(base + "/api/designer/event", {
            "kind": "set_model",
            "payload": {"text": self.SEED_TEXT, "reason": "验收播种（任务 13）"}})
        self.assertTrue(seed.get("ok"), seed)

        page = self.browser.new_page()
        page.goto(base + "/")
        self._enter_design(page, expect="任务13验收设计")
        # 资源目录就绪门（task8 先例：目录未载入时右键选型器静默不开）
        page.wait_for_function(
            """() => !!document.querySelector(
                '#ds-lib-types .ds-lib-item[data-type="demo_mapper"]')""",
            timeout=30000)
        # 画布右键 → 新建统一体 → demo_mapper（自适应落点：小地图实时矩形）
        point = page.evaluate(
            """() => {
                const cv = document.querySelector('#designer .ds-canvas');
                const mini = document.getElementById('ds-minimap');
                const cr = cv.getBoundingClientRect();
                if (!mini) return {x: 60, y: Math.round(cr.height / 2)};
                const mr = mini.getBoundingClientRect();
                return {
                    x: Math.max(60, Math.round(mr.left - cr.left) - 30),
                    y: Math.max(60, Math.round(mr.top - cr.top) - 30),
                };
            }""")
        canvas = page.locator("#designer .ds-canvas")
        canvas.click(button="right", position=point)
        page.click('#ds-menu [data-ds-new="body"]')
        page.wait_for_selector(
            '#ds-lib-menu [data-lib-menu-type="demo_mapper"]', timeout=15000)
        page.click('#ds-lib-menu [data-lib-menu-type="demo_mapper"]')
        page.wait_for_selector('.ds-card[data-id="demo_mapper.1"]', timeout=15000)
        page.wait_for_function(
            """() => {
                const el = document.getElementById("design-json");
                return !!el && el.value.indexOf('"demo_mapper.1"') >= 0;
            }""", timeout=20000)
        # 13.2 验收：断开（关页）→ 计时
        disconnect_at = time.time()
        page.close()

        # ≤30s 实秒自动落草稿（强轮询携带内容条件——防陈旧快照/task8 先例）
        deadline = time.time() + 40.0
        found = None
        while time.time() < deadline:
            if self.draft_path.exists():
                try:
                    found = json.loads(
                        self.draft_path.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    found = None
                if (found
                        and '"demo_mapper.1"' in str(found.get("text") or "")):
                    break
                found = None
            time.sleep(0.2)
        measured = time.time() - disconnect_at
        self.assertIsNotNone(
            found, "断开后 40s 内草稿未含新体（autosave 拍未落盘）")
        self.assertIsInstance(found.get("ts"), float)
        print("TASK13_MEASURED_DISCONNECT_TO_DRAFT=%.2fs" % measured)
        self.assertLessEqual(
            measured, 31.0,
            "验收上界：断开→落草稿 ≤30s 实秒（+1s 写盘余量）；实测 %.2fs"
            % measured)

        # 重载页面：DOM 卡片在（服务器态即真相）
        page2 = self.browser.new_page()
        page2.goto(base + "/")
        self._enter_design(page2, expect="demo_mapper.1")
        page2.wait_for_selector('.ds-card[data-id="demo_mapper.1"]',
                                timeout=15000)
        page2.close()

        # 崩溃：硬杀服务 → 同端口重启 → 就绪轮询（草稿恢复在启动序列执行）
        crashed = self.server
        crashed.kill()
        crashed.wait(timeout=10)
        type(self).server = self._boot_server()
        self._wait_ready(type(self).server)

        # 恢复后开页：DOM 卡片仍在（草稿经正规链回填）
        page3 = self.browser.new_page()
        page3.goto(base + "/")
        self._enter_design(page3, expect="demo_mapper.1")
        page3.wait_for_selector('.ds-card[data-id="demo_mapper.1"]',
                                timeout=15000)
        # 清 localStorage 重载仍恢复（localStorage 非模型真相；未新增副本）
        page3.evaluate("() => window.localStorage.clear()")
        page3.reload()
        self._enter_design(page3, expect="demo_mapper.1")
        page3.wait_for_selector('.ds-card[data-id="demo_mapper.1"]',
                                timeout=15000)
        page3.close()


if __name__ == "__main__":
    unittest.main()

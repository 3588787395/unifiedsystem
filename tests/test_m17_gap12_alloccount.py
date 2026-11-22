# -*- coding: utf-8 -*-
"""任务 17 缺口 12：EngineLoop 热点路径分配计数列（③ N4；② VU-17 部分）。

数据链（run.py 可改、engine/sdk 零改动）：
- System.pump 在 engine.iterate 前后取 sys.getallocatedblocks() 差值＝本帧热点路径
  净新增内存块数，回填 frame["alloc"] 并记入 self.hot_allocs 环形缓冲（maxlen 200，
  _mount 随 trace 同生命周期清零，防跨代 iteration 撞键）；
- System.telemetry 把 hot_allocs 按 iteration 叠加进 trace.snapshot() 的帧深拷贝
  （trace.record_frame 存浅拷贝副本，本体永远无 alloc 键——引擎零改动）；
- EngineLoop 行 renderFrames 显示「分配=N」（ui/app.js），无该键的帧（xproc 遥测）
  回退「—」（?? 空值合并：0 照常显示为 0）。

矩阵：③ N4 行（热点路径分配计数）❌→✅；② VU-17 分配计数半 ✅（四层/十项仍缺口 3/6）。
"""

import unittest
from pathlib import Path

from config.business_graph import BUSINESS_DSL
from engine.time_source import BacktestClock
from run import System

ROOT = Path(__file__).resolve().parents[1]


def make_system() -> System:
    """确定性业务图系统：BacktestClock + 1.2 步长（A6-2 验收通道）。"""
    return System(clock=BacktestClock(0.0), advance_step=1.2, dsl=BUSINESS_DSL)


class Gap12DataContractTests(unittest.TestCase):
    """pump/telemetry 数据契约：每帧 alloc 为非负 int 且逐帧在位。"""

    def test_pump_frame_carries_alloc(self):
        """pump 返回帧携带 alloc（非负 int，Python 运行时净新增块数口径）。"""
        system = make_system()
        frame = system.pump()
        self.assertIn("alloc", frame)
        self.assertIsInstance(frame["alloc"], int)
        self.assertGreaterEqual(frame["alloc"], 0)

    def test_telemetry_frames_carry_alloc(self):
        """telemetry 帧快照逐帧叠加 alloc（/api/telemetry → EngineLoop 行数据源）。"""
        system = make_system()
        for _ in range(3):
            system.pump()
        frames = system.telemetry()["frames"]
        self.assertEqual(len(frames), 3)
        for frame in frames:
            self.assertIn("alloc", frame)
            self.assertIsInstance(frame["alloc"], int)
            self.assertGreaterEqual(frame["alloc"], 0)

    def test_hot_allocs_ring_matches_last_frame(self):
        """环形缓冲与最新帧对齐（iteration/alloc 双键一致）。"""
        system = make_system()
        for _ in range(3):
            system.pump()
        self.assertEqual(len(system.hot_allocs), 3)
        last = list(system.hot_allocs)[-1]
        frame = system.telemetry()["frames"][-1]
        self.assertEqual(last["iteration"], frame["iteration"])
        self.assertEqual(last["alloc"], frame["alloc"])

    def test_hot_allocs_cleared_on_remount(self):
        """重挂（_mount）随 trace 同生命周期清零，避免跨代 iteration 撞键叠加旧值。"""
        system = make_system()
        system.pump()
        self.assertEqual(len(system.hot_allocs), 1)
        system._mount(system.dsl, system.clock, system.advance_step)
        self.assertEqual(len(system.hot_allocs), 0)


class Gap12PurityTests(unittest.TestCase):
    """纯度：trace 本体与回放归档不携带 alloc（引擎零改动、归档模式恒定）。"""

    def test_trace_frames_have_no_alloc(self):
        """trace.record_frame 存浅拷贝副本且先于回填——trace 帧永无 alloc 键。"""
        system = make_system()
        system.pump()
        frames = system.trace.snapshot()["frames"]
        self.assertTrue(frames)
        for frame in frames:
            self.assertNotIn("alloc", frame)

    def test_replay_archive_schema_unchanged(self):
        """回放归档帧键恒为固定元组＋ts＋流计数（无 alloc，归档模式零漂移）。

        业务图 data.market_source 第 3 帧 index 过 1，4 帧 pumping 确定性产生回放日
        （_archive_replay 仅在 index>0 时归档）。
        """
        system = make_system()
        for _ in range(4):
            system.pump()
        self.assertTrue(system.replay_days)
        keys = set(system.replay_days[0]["frames"][0])
        for key in (
            "iteration", "events_in", "deliveries", "fn_ms",
            "snapshot_bytes", "backpressure", "timer_fired",
            "graph_version", "ts",
        ):
            self.assertIn(key, keys)
        self.assertNotIn("alloc", keys)


class Gap12StructuralTests(unittest.TestCase):
    """结构锚：run.py 计量链与 app.js EngineLoop 列在位。"""

    def test_run_py_measurement_chain(self):
        """pump 计量＋环形缓冲＋telemetry 叠加三段源结构。"""
        src = (ROOT / "run.py").read_text(encoding="utf-8")
        self.assertIn("before_blocks = sys.getallocatedblocks()", src)
        self.assertIn(
            'frame["alloc"] = max(0, sys.getallocatedblocks() - before_blocks)', src
        )
        self.assertIn("self.hot_allocs: deque = deque(maxlen=200)", src)
        self.assertIn(
            'hot_alloc = {int(item["iteration"]): int(item["alloc"])'
            " for item in self.hot_allocs}",
            src,
        )
        self.assertIn(
            'alloc = hot_alloc.get(int(frame.get("iteration", -1)))', src
        )

    def test_app_js_engine_loop_column(self):
        """EngineLoop 行「分配=」列在快照列后、背压列前；xproc 帧回退「—」。

        ?? 空值合并：alloc=0 照常显示（0 是有意义的计数），无键（xproc 遥测）才回退。
        缺口 9 端口匹配列（portCompileMatchText）同排保留。
        """
        src = (ROOT / "ui" / "app.js").read_text(encoding="utf-8")
        self.assertIn(
            '" fn=" + frame.fn_ms + "ms 快照=" + frame.snapshot_bytes'
            ' + "B 分配=" + (frame.alloc ?? "—") +',
            src,
        )
        self.assertIn('" 背压=" + frame.backpressure + " 定时=" + frame.timer_fired +', src)
        self.assertIn("portCompileMatchText()", src)


if __name__ == "__main__":
    unittest.main()

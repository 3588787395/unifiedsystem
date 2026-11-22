"""任务 18 单元 1：槽变更追踪通道（③ U2/U3/U4、① S2/S21 变更来源与最近 10 次变更）。

通道设计（run.py，engine/sdk/formulas/bodies 零改动）：
- ``System._track_slots``（pump 内、fn_trace_enabled 门控）：每帧对比各体
  ``six_slot_view(body.state)`` 与上一帧基线 ``_slot_prev``，变化的槽落
  ``slotlog[body_id][slot_key]`` deque(maxlen=10) 环形记录。
- 每条记录：iter/ts/body_id/slot＋来源归因（fn 算段函数名/ran 本帧运行/kinds
  本帧事件 kind 计数/timer 本帧定时发布/prims 原语级 formulas.* 调用增量——
  ``_FnSampler`` per 函数 ``bodies`` 计数帧前后差，③ U3 原语级变更归因）
  ＋old/new 摘要与字节＋键级增/删/改 ``_slot_key_diff``（每槽至多 6 条）。
- ``System.slotlog_view(body_id)`` → GET /api/slotlog?body=…（graph() 保持轻载不内嵌）。
- ui：SixSlotViewer 槽格 ``data-slot`` 点击展开（slotExpandHTML/slotRecordHTML/
  fetchSlotlog），展开记忆 ``state.slotOpen`` 随轮询刷新；关态诚实空文案。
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
RUN = (ROOT / "run.py").read_text(encoding="utf-8")


def make_system(dsl=None):
    return run.System(
        interval=0.02,
        dsl=copy.deepcopy(dsl or DEMO_DSL),
        clock=BacktestClock(0.0),
        advance_step=1.2,
    )


def flatten_records(system):
    return [
        (body_id, slot_key, rec)
        for body_id, slots in system.slotlog.items()
        for slot_key, queue in slots.items()
        for rec in queue
    ]


class SlotlogBackendTests(unittest.TestCase):
    def test_off_by_default_zero_channel(self):
        system = make_system()
        for _ in range(4):
            system.pump()
        # 门控关（fn_trace_enabled=False）：通道零记录、视图空（生产关态零开销）
        self.assertEqual(system.slotlog, {})
        view = system.slotlog_view("anything")
        self.assertEqual(view["slots"], {})
        self.assertFalse(view["enabled"])
        self.assertEqual(view["version"], "v1")
        self.assertEqual(view["max"], 10)

    def test_records_carry_full_contract(self):
        system = make_system()
        system.set_fn_trace(True)
        for _ in range(6):
            system.pump()
        self.assertTrue(system.slotlog, "开态泵进后应有槽变更记录")
        seen = 0
        for body_id, slot_key, rec in flatten_records(system):
            seen += 1
            for field in (
                "iter", "ts", "body_id", "slot", "fn", "ran", "timer",
                "kinds", "prims", "old_bytes", "new_bytes",
                "old_summary", "new_summary", "keys",
            ):
                self.assertIn(field, rec, "记录缺字段 %s" % field)
            self.assertEqual(rec["slot"], slot_key)
            self.assertEqual(rec["body_id"], body_id)
            self.assertIsInstance(rec["prims"], dict)
            self.assertIsInstance(rec["kinds"], dict)
            self.assertIsInstance(rec["keys"], list)
            self.assertIsInstance(rec["iter"], int)
            self.assertGreater(rec["ts"], 0.0)
            # 变更判定同源：摘要或字节必有差
            self.assertTrue(
                rec["old_summary"] != rec["new_summary"]
                or rec["old_bytes"] != rec["new_bytes"]
            )
        self.assertGreater(seen, 0)

    def test_ring_bounded_and_view_ordering(self):
        system = make_system()
        system.set_fn_trace(True)
        for _ in range(30):
            system.pump()
        # 环形 10 条上界（30 帧 > 10）
        for body_id, slots in system.slotlog.items():
            for queue in slots.values():
                self.assertLessEqual(len(queue), 10)
        first_body = sorted(system.slotlog)[0]
        view = system.slotlog_view(first_body)
        self.assertEqual(view["body_id"], first_body)
        self.assertTrue(view["enabled"])
        for records in view["slots"].values():
            self.assertLessEqual(len(records), 10)
            iters = [r["iter"] for r in records]
            self.assertEqual(iters, sorted(iters, reverse=True), "视图应新→旧排序")
        # 未跟踪体：空视图但契约字段齐全
        empty = system.slotlog_view("__no_such_body__")
        self.assertEqual(empty["slots"], {})

    def test_source_attribution_primitive_and_fn(self):
        # 业务图回测钟 240 帧：portfolio.optimizer 周期优化（optimize_period 20）→
        # cov_shrinkage/risk_parity 实调落 L 槽变更记录——原语级归因真命中（禁桩）
        system = make_system(BUSINESS_DSL)
        system.set_fn_trace(True)
        for _ in range(240):
            system.pump()
        records = flatten_records(system)
        self.assertTrue(records, "业务图 240 帧应有槽变更记录")
        prim_hits = [rec for _, _, rec in records if rec["prims"]]
        self.assertTrue(prim_hits, "③ U3：应存在原语级变更归因（prims 非空）")
        named_prims = set()
        for rec in prim_hits:
            for name, count in rec["prims"].items():
                self.assertFalse(name.startswith("<"), "原语名应为具名函数，非 Python 内部帧")
                self.assertGreaterEqual(int(count), 1)
                named_prims.add(name)
        self.assertTrue(named_prims & {"risk_parity", "cov_shrinkage"},
                        "portfolio.optimizer 周期优化原语应命中: %s" % sorted(named_prims))
        ran_hits = [rec for _, _, rec in records if rec["ran"] and rec["fn"]]
        self.assertTrue(ran_hits, "来源 fn 归因应命中（变更体本帧运行）")
        kinds_hits = [rec for _, _, rec in records if rec["kinds"]]
        self.assertTrue(kinds_hits, "来源事件 kind 归因应命中")

    def test_key_diff_ops(self):
        old = {"entries": [
            {"key": "buf", "summary": "[1, 2]", "bytes": 10},
            {"key": "ema", "summary": "0.5", "bytes": 4},
        ]}
        new = {"entries": [
            {"key": "buf", "summary": "[1, 2, 3]", "bytes": 12},
            {"key": "win", "summary": "3", "bytes": 2},
        ]}
        diff = run.System._slot_key_diff(old, new)
        ops = {row["key"]: row["op"] for row in diff}
        self.assertEqual(ops, {"buf": "改", "ema": "删", "win": "增"})
        for row in diff:
            self.assertIn("old", row)
            self.assertIn("new", row)
            self.assertIn("old_bytes", row)
            self.assertIn("new_bytes", row)

    def test_api_route_registered(self):
        self.assertIn('"/api/slotlog"', RUN)
        self.assertIn("system.slotlog_view(body_id)", RUN)
        self.assertIn("_track_slots", RUN)


class SlotlogUiTests(unittest.TestCase):
    def test_click_expand_wired(self):
        for needle in (
            'data-slot="',
            "slotExpandHTML",
            "slotRecordHTML",
            "fetchSlotlog",
            "/api/slotlog?body=",
            "state.slotOpen",
        ):
            self.assertIn(needle, APP)

    def test_expand_shows_records_and_sources(self):
        # ③ U2：schema/值/字节/最近 10 次变更；③ U3：来源原语；S2：来源段＋时间戳
        for needle in (
            "变更记录",
            "槽 schema",
            "来源：算段",
            "原语：",
            "事件：",
            "· 定时",
        ):
            self.assertIn(needle, APP)
        self.assertIn('closest("[data-slot]")', APP)
        self.assertIn("slotOpen && state.selectedBody", APP)  # 展开中随轮询刷新

    def test_styles_and_honest_off_state(self):
        for needle in (".sl-row", ".sl-key", "sl-op-增", "sl-op-删", "sl-op-改", ".ss-expand"):
            self.assertIn(needle, CSS)
        self.assertIn("本槽尚无变更记录", APP)  # 关态/无变更诚实空文案
        self.assertIn("采样关闭", APP)


if __name__ == "__main__":
    unittest.main()

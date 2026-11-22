"""任务 20（F-OBS-06）：滞后/跳过只读观测通道——run.py lag_view()＋GET /api/lag。

数据链（run.py 可改，engine/sdk/formulas/bodies 零改动）：
- 定时器触发延迟：trace 事件环 cat=Tmr 记录（record.ts=envelope ts=触发时刻、
  envelope.payload.next_ts=到期时刻，TimerEvent 由 engine/core.py _tick 构造）
  → lag＝ts−next_ts，事件时间域；
- 池生命周期转换延迟：池 recent_transitions 台账（sdk/pool.py:664）逐实体相邻
  转换 → dwell＝相邻 ts 差；timer 驱动滞后＝所在阶段驻留−宽限
  （admit/reside/exit 到期基＝阶段进入时刻 stage_ts——_apply 每次转换重置
  stage_ts（sdk/pool.py:376），Candidate/Admitted/Leaving 无重置 stage_ts 的
  自环；expire 到期基＝入池 entered_ts——新建/重入/链入路径 entered_ts=now
  与入池转换同刻（sdk/pool.py:302-312/265-273），Resident 自环 update/sector
  只动 stage_ts 不动 entered_ts）；
- 订阅过滤跳过计数：trace 调用环 record_call 双计数（received=过滤前、
  inputs=过滤后，engine/core.py _trace_call received=len(events)）
  → Σ(received−inputs)，每体最近 10 次调用窗口。

语义锚（独立于实现的界）：
- demo 池唯一命令源是 submit（bodies/pool_demo.py op="submit"）——
  admit/reside/expire/exit 全部由 expire_tick 驱动；
- 背压表每泵全弹到期项 → 定时器 lag∈[0, advance_step)；
- tick 节拍 expire_interval=2.0 ＋泵量化 advance_step=1.2
  → 池 timer 驱动转换 lag∈[0, expire_interval+advance_step)；
- 双池各自订阅 timer.ticks 仅收自身 subject（sdk/pool.py 过滤白名单）
  → 双池互滤必现跳过。

GET /api/lag 数据源；graph()/telemetry() 保持轻载不内嵌；
事件计数/顺序零影响（bench 91 体/99 流/复跑事件一致锚不动）。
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
from config.demo_graph import DEMO_DSL  # noqa: E402
from engine.time_source import BacktestClock  # noqa: E402

RUN = (ROOT / "run.py").read_text(encoding="utf-8")

ADVANCE_STEP = 1.2
EXPIRE_INTERVAL = 2.0
PUMPS = 40


def make_system():
    return run.System(
        interval=0.02,
        dsl=copy.deepcopy(DEMO_DSL),
        clock=BacktestClock(0.0),
        advance_step=ADVANCE_STEP,
    )


def timer_lags_from_trace(system):
    """从 trace 事件环独立重算定时器滞后（kind, lag）序列。"""
    lags = []
    for record in list(system.trace.events):
        if record.get("cat") != "Tmr":
            continue
        envelope = record.get("envelope") or {}
        next_ts = (envelope.get("payload") or {}).get("next_ts")
        if next_ts is None:
            continue
        lags.append(
            (str(record.get("kind") or ""), float(record.get("ts") or 0.0) - float(next_ts))
        )
    return lags


GRACE_ATTR_BY_PHASE = {
    "Candidate": "admit_grace",
    "Admitted": "reside_grace",
    "Resident": "expire_seconds",
    "Leaving": "leave_grace",
}


def pool_pairs_from_ledger(system):
    """逐池按台账独立复算 dwell/lag（聚合等价性校验用，与 lag_view 同式）。"""
    out = {}
    for body_id, body in system.engine.body_table.items():
        if not hasattr(body, "recent_transitions"):
            continue
        graces = {
            phase: float(getattr(body, attr))
            for phase, attr in GRACE_ATTR_BY_PHASE.items()
            if getattr(body, attr, None) is not None
        }
        by_entity = {}
        for item in body.recent_transitions():
            by_entity.setdefault(str(item.get("id")), []).append(item)
        dwells, lags, triggers = [], [], set()
        for entity_id, rows in by_entity.items():
            rows.sort(key=lambda row: float(row.get("ts") or 0.0))
            entered_ts = None
            stage_entry = None
            prev_ts = None
            for cur in rows:
                ts = float(cur.get("ts") or 0.0)
                from_phase = str(cur.get("from") or "")
                to_phase = str(cur.get("to") or "")
                trigger = str(cur.get("trigger") or "")
                if from_phase == "":
                    entered_ts = ts
                lag = None
                if (
                    trigger == "expire"
                    and from_phase == "Resident"
                    and entered_ts is not None
                ):
                    lag = ts - (entered_ts + graces.get("Resident", 0.0))
                elif (
                    trigger in ("admit", "reside", "exit")
                    and stage_entry is not None
                    and from_phase in graces
                ):
                    lag = ts - (stage_entry + graces[from_phase])
                if from_phase != to_phase:
                    stage_entry = ts
                if prev_ts is not None:
                    dwells.append(ts - prev_ts)
                if lag is not None:
                    lags.append(lag)
                    triggers.add(trigger)
                prev_ts = ts
        out[str(body_id)] = {
            "graces": graces,
            "dwells": dwells,
            "lags": lags,
            "lag_triggers": triggers,
        }
    return out


class TimerTriggerLagTests(unittest.TestCase):
    def setUp(self):
        self.system = make_system()
        for _ in range(PUMPS):
            self.system.pump()
        self.view = self.system.lag_view()

    def test_derivation_matches_trace_exactly(self):
        lag = self.view["timer_trigger_lag"]
        values = [value for _, value in timer_lags_from_trace(self.system)]
        self.assertGreater(len(values), 0, "泵进后 trace 近窗应有 Tmr 事件")
        self.assertEqual(lag["count"], len(values))
        self.assertEqual(lag["max"], max(values))
        self.assertEqual(lag["mean"], sum(values) / len(values))
        self.assertEqual(lag["last"], values[-1])

    def test_bounds_backtest_quantization(self):
        # 背压表每泵全弹到期项：lag=now−next_ts∈[0, advance_step)
        values = [value for _, value in timer_lags_from_trace(self.system)]
        for value in values:
            self.assertGreaterEqual(value, 0.0, "触发不早于到期")
            self.assertLess(value, ADVANCE_STEP + 1e-9, "每泵全弹：滞后不超过一个泵步")

    def test_by_kind_and_samples(self):
        lag = self.view["timer_trigger_lag"]
        self.assertTrue(lag["by_kind"], "应存在按 kind 分组")
        self.assertEqual(
            sum(stats["count"] for stats in lag["by_kind"].values()), lag["count"]
        )
        for stats in lag["by_kind"].values():
            self.assertGreater(stats["count"], 0)
            self.assertIsNotNone(stats["max"])
            self.assertIsNotNone(stats["mean"])
        self.assertLessEqual(len(lag["samples"]), 8)
        for sample in lag["samples"]:
            self.assertIn("kind", sample)
            self.assertIn("subject", sample)
            self.assertIn("ts", sample)
            self.assertIn("lag", sample)


class PoolTransitionLagTests(unittest.TestCase):
    def setUp(self):
        self.system = make_system()
        for _ in range(PUMPS):
            self.system.pump()
        self.view = self.system.lag_view()

    def test_pools_present_with_transitions(self):
        pools = self.view["pool_transition_lag"]["pools"]
        self.assertGreaterEqual(len(pools), 2, "demo 图应有候选池与驻留池")
        self.assertTrue(
            [row for row in pools if row["transitions"] > 0],
            "泵进后应有池产生生命周期转换",
        )
        totals = self.view["pool_transition_lag"]
        self.assertEqual(
            totals["total_transitions"], sum(row["transitions"] for row in pools)
        )
        self.assertEqual(
            totals["total_pairs"], sum(row["dwell"]["count"] for row in pools)
        )

    def test_dwell_and_lag_recompute_exact(self):
        recomputed = pool_pairs_from_ledger(self.system)
        for row in self.view["pool_transition_lag"]["pools"]:
            mirror = recomputed[row["pool"]]
            self.assertEqual(row["graces"], mirror["graces"])
            self.assertEqual(row["dwell"]["count"], len(mirror["dwells"]))
            if mirror["dwells"]:
                self.assertEqual(row["dwell"]["max"], max(mirror["dwells"]))
                self.assertEqual(row["dwell"]["last"], mirror["dwells"][-1])
                self.assertEqual(
                    row["dwell"]["mean"], sum(mirror["dwells"]) / len(mirror["dwells"])
                )
            else:
                self.assertIsNone(row["dwell"]["max"])
            self.assertEqual(row["timer_lag"]["count"], len(mirror["lags"]))
            if mirror["lags"]:
                self.assertEqual(row["timer_lag"]["max"], max(mirror["lags"]))
                self.assertEqual(row["timer_lag"]["last"], mirror["lags"][-1])
                self.assertEqual(
                    row["timer_lag"]["mean"], sum(mirror["lags"]) / len(mirror["lags"])
                )
            else:
                self.assertIsNone(row["timer_lag"]["max"])

    def test_timer_driven_lag_bounds(self):
        # demo 池唯一命令源是 submit——admit/reside/expire/exit 全部 expire_tick 驱动：
        # lag∈[0, expire_interval+advance_step)（tick 节拍＋泵量化），不早于宽限到期
        checked = 0
        triggers_seen = set()
        for row in self.view["pool_transition_lag"]["pools"]:
            for pair in row["pairs"]:
                self.assertGreaterEqual(pair["dwell"], 0.0, "相邻转换 ts 差非负")
                if pair["lag"] is None:
                    continue
                checked += 1
                triggers_seen.add(pair["trigger"])
                self.assertGreaterEqual(
                    pair["lag"], -1e-9, "tick 驱动转换不早于宽限到期: %s" % pair
                )
                self.assertLess(
                    pair["lag"],
                    EXPIRE_INTERVAL + ADVANCE_STEP + 1e-9,
                    "tick 节拍＋泵量化上界: %s" % pair,
                )
        self.assertGreater(checked, 0, "应有可算滞后样本")
        self.assertTrue(
            triggers_seen & {"admit", "reside", "expire", "exit"},
            "滞后样本应含 tick 驱动转换: %s" % triggers_seen,
        )

    def test_view_contract_windows_labeled(self):
        view = self.view
        self.assertEqual(view["version"], "v1")
        self.assertIn("事件时间域", view["domain"])
        for key in ("timer", "pool", "skips"):
            self.assertIn(key, view["windows"])
            self.assertTrue(str(view["windows"][key]).strip())


class FilterSkipTests(unittest.TestCase):
    def setUp(self):
        self.system = make_system()
        for _ in range(PUMPS):
            self.system.pump()
        self.view = self.system.lag_view()

    def test_skips_recompute_exact(self):
        skips = self.view["filter_skips"]
        self.assertGreater(skips["bodies_with_skips"], 0, "双池互滤 timer.ticks 应产生跳过")
        self.assertGreater(skips["total_skipped"], 0)
        total = 0
        with_skips = 0
        for row in skips["bodies"]:
            queue = list(self.system.trace.calls.get(row["body"]) or [])
            self.assertGreater(len(queue), 0)
            self.assertEqual(row["window_calls"], len(queue))
            self.assertLessEqual(row["window_calls"], 10, "调用环每体至多 10 次")
            received = sum(int(item.get("received") or 0) for item in queue)
            delivered = sum(int(item.get("inputs") or 0) for item in queue)
            self.assertEqual(row["received"], received)
            self.assertEqual(row["delivered"], delivered)
            self.assertEqual(row["skipped"], received - delivered)
            self.assertLessEqual(row["skipped"], row["received"])
            latest = queue[-1]
            self.assertEqual(row["latest"]["received"], int(latest.get("received") or 0))
            self.assertEqual(row["latest"]["delivered"], int(latest.get("inputs") or 0))
            self.assertEqual(
                row["latest"]["skipped"],
                int(latest.get("received") or 0) - int(latest.get("inputs") or 0),
            )
            total += row["skipped"]
            with_skips += 1 if row["skipped"] > 0 else 0
        self.assertEqual(skips["total_skipped"], total)
        self.assertEqual(skips["bodies_with_skips"], with_skips)

    def test_pools_skip_foreign_timer_ticks(self):
        # 池订阅 timer.ticks 仅收自身 subject（sdk/pool.py 过滤白名单）——
        # 双池各自注册 expire/alert/sector 三定时器，互滤必现跳过
        by_body = {row["body"]: row for row in self.view["filter_skips"]["bodies"]}
        self.assertIn("pool.candidate", by_body)
        self.assertIn("pool.resident", by_body)
        self.assertGreater(by_body["pool.candidate"]["skipped"], 0)
        self.assertGreater(by_body["pool.resident"]["skipped"], 0)


class ChannelLocationTests(unittest.TestCase):
    """通道定位：run.py 落地（视图＋路由），引擎/池源码零改动。"""

    def test_route_and_method_wired(self):
        for needle in (
            "def lag_view",
            '"/api/lag"',
            "任务 20（F-OBS-06）",
        ):
            self.assertIn(needle, RUN)

    def test_channel_confined_to_run_py(self):
        for rel in (
            "engine/core.py",
            "engine/trace.py",
            "engine/bus.py",
            "engine/envelope.py",
            "engine/timer.py",
            "sdk/pool.py",
        ):
            text = (ROOT / rel).read_text(encoding="utf-8")
            self.assertNotIn("lag_view", text, "%s 不应含 lag_view" % rel)


class DeterminismGuardTests(unittest.TestCase):
    def test_observation_reads_do_not_perturb_pipeline(self):
        system_a = make_system()
        system_b = make_system()
        for _ in range(30):
            system_a.pump()
            system_b.pump()

        def pushed(system):
            return sum(
                system.bus.stream(name).stats()["pushed"] for name in system.bus.streams()
            )

        self.assertEqual(pushed(system_a), pushed(system_b), "复跑事件计数一致（确定性锚）")
        self.assertEqual(system_a.engine.iteration, system_b.engine.iteration)
        before = pushed(system_a)
        system_a.lag_view()
        self.assertEqual(pushed(system_a), before, "只读观测不改变事件面")
        for _ in range(5):
            system_a.pump()
            system_b.pump()
        self.assertEqual(
            pushed(system_a), pushed(system_b), "观测后继续泵进两系统事件计数仍一致"
        )


if __name__ == "__main__":
    unittest.main()

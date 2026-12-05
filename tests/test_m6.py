"""A6-2/A6-4/A6-5/A6-7：S22 持久化与监控 + S23 流实现可替换/双进程分区/失败隔离 + S24 风控审计链与 I 类部署容器。

- 落盘→恢复→重放与不中断直跑逐字节一致（digest + 逐 body 字节 + 事件序列）
- telemetry 四监控指标（queue_level/timer_heap/recursion_depth/snapshot_tree）
- 落盘记录（路径/大小/耗时）与恢复入口错误语义
- E1：TransportStream 与基类逐字段等价；XProcBus(loopback) 整系统
  12 泵 digest/事件/帧签名与 EventBus 一致
- E2：双进程 24 帧锁步，分区遥测合并、跨进程流 pushed/received>0、
  meta.via=xproc、两次运行 (A,B) 摘要对相等、停机无残留进程
- E3：raise/sleep 故障三次失败隔离（粘性），健康统一体照常运行，
  graph 卡片携带 partition/health，注入/清除走重挂语义
- S24：风控拦截审计链四节点（①订单→②规则命中→③拦截→④告警）齐全有序，
  放行链①+②'、回撤链①②④（边缘触发），审计环≤200、徽章计数与拦截数一致、
  无闸门拒绝注入、trace 与 UI 标记齐备且 ops.js 不被触碰
- S24 I 类部署容器模板：双进程边界 + CrossProcess 跨进程端口（══╳══）、
  E-PORT-17 边界联动（去 processes 报错×2）、实例化过 linter 且经治具运行
- T6-R15 装配路径回归：真实分区表+2 路由通过 validate（L105 空目标分区
  守卫、L116 无 DSL 生产者流 timer.ticks 豁免），System.start_xproc 与
  POST /api/xproc 启停往返，xproc 模式四端点 400（R5/R8/R9）

恢复约定（实现文档）：恢复目标是与落盘时同参数新建的 System；统一体集合以
meta.bodies 校验（dsl_name 仅作记录，工作台可外部改名）；/api/timer/* 人工
定时突变不在恢复范围。事件序列比较以 seq >= 落盘 next_seq 过滤——trace 为
有界环形缓冲且不随快照恢复，恢复运行只含自身泵程的记录。
"""

from __future__ import annotations

import functools
import json
import os
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

from bodies.business import RiskDrawdownBody
from config.business_graph import BUSINESS_DSL
from config.graph import INTERNAL_STREAMS, compile_graph
from config.linter import lint_graph
from config.patterns import build_category
from engine.bus import (
    BUFFER_BOUNDED,
    BUFFER_LATEST,
    EventBus,
    ORDER_FIFO,
    SEM_SNAPSHOT,
    StreamQueue,
    StreamSpec,
)
from engine.core import Engine
from engine.envelope import new_event
from engine.store import StateStore
from engine.time_source import BacktestClock
from engine.trace import TraceRecorder
from run import (
    DESIGNER_BODY_IDS,
    PLATFORM_MOUNT_BODY_IDS,
    System,
    WorkbenchHandler,
)
from runtime.partition import PARTITION_OF, DualProcessSystem, validate_partition_table
from runtime.streams import MemoryLink, TransportStream, XProcBus
from sdk.container import ConfigError


def make_system() -> System:
    """确定性业务图系统：BacktestClock + 1.2 步长（A6-2 验收通道）。"""
    return System(clock=BacktestClock(0.0), advance_step=1.2, dsl=BUSINESS_DSL)


def frame_signature(frame: dict) -> tuple:
    """帧行为签名（剔除 fn_ms/backpressure 等环境噪声字段）。"""
    return (
        int(frame["events_in"]),
        int(frame["deliveries"]),
        int(frame["timer_fired"]),
        int(frame["snapshot_bytes"]),
    )


def event_signature(record: dict) -> tuple:
    """事件终态签名（trace 记录按事件 id 原地更新，取最终 status/bodies）。"""
    return (
        record["seq"],
        record["ts"],
        record["cat"],
        record["kind"],
        record["subject"],
        record["stream"],
        record["status"],
        tuple(record["bodies"]),
    )


class PersistSnapshotTests(unittest.TestCase):
    """S22 落盘：分片字节、在途事件、meta 与遥测落盘记录。"""

    def test_persist_writes_parts_and_telemetry_records(self):
        """落盘四物齐全：parts 原字节、inflight 在途、meta 进度、遥测记录。"""
        with tempfile.TemporaryDirectory() as tmp:
            snap = os.path.join(tmp, "snap")
            system = make_system()
            for _ in range(6):
                system.pump()
            result = system.persist_snapshots(snap)
            self.assertEqual(result["iteration"], 6)
            self.assertEqual(result["dir"], snap)
            records = {item["body_id"]: item for item in result["records"]}
            self.assertEqual(sorted(records), sorted(system.store.ids()))
            for body_id, record in records.items():
                self.assertEqual(
                    record["bytes"], len(system.store.get(body_id) or b"")
                )
                self.assertGreaterEqual(record["ms"], 0.0)
                with open(record["path"], "rb") as fh:
                    self.assertEqual(fh.read(), system.store.get(body_id))
            self.assertTrue(os.path.isfile(os.path.join(snap, "meta.json")))
            with open(os.path.join(snap, "meta.json"), encoding="utf-8") as fh:
                meta = json.load(fh)
            self.assertEqual(meta["iteration"], 6)
            self.assertEqual(meta["next_seq"], system.engine.next_seq)
            self.assertEqual(meta["now"], system.clock.now())
            self.assertEqual(
                # 任务 4（4.4）适配：meta.bodies 口径 = 可互通体集——生命周期三
                # 装配体（registry/gate/audit）不进统一体集合（headless 生成模板
                # 不装配三体且 restore 严格校验体集合相等），其余体表逐 id 相等。
                # 任务 5（P0-1）适配：设计器六体同理不入集合（六体只驻工作台
                # 装配；状态分片仍随 parts 透传）。
                # 任务 12（P1-12＋12.7）适配：装配挂载的平台引擎体（generator）
                # 同口径不入集合（PLATFORM_MOUNT_BODY_IDS——headless 模板体集
                # 不含；分片仍随 parts 透传）。
                sorted(meta["bodies"]),
                sorted(
                    body_id
                    for body_id in system.engine.body_table
                    if body_id not in system._lifecycle_body_ids
                    and body_id not in DESIGNER_BODY_IDS
                    and body_id not in PLATFORM_MOUNT_BODY_IDS
                ),
            )
            self.assertTrue(os.path.isfile(os.path.join(snap, "inflight.json")))
            with open(os.path.join(snap, "inflight.json"), encoding="utf-8") as fh:
                inflight = json.load(fh)
            self.assertGreater(sum(len(v) for v in inflight.values()), 0)
            # R2：落盘记录 = telemetry.persist 的最近一次
            self.assertEqual(system.telemetry()["persist"], result)

    def test_persist_directory_override(self):
        """目录参数覆盖默认 artifacts/snapshots，且可从该目录恢复续跑。"""
        with tempfile.TemporaryDirectory() as tmp:
            custom = os.path.join(tmp, "custom")
            system = make_system()
            system.pump()
            result = system.persist_snapshots(custom)
            self.assertEqual(result["dir"], custom)
            self.assertTrue(os.path.isfile(os.path.join(custom, "meta.json")))
            self.assertTrue(os.path.isfile(os.path.join(custom, "inflight.json")))
            self.assertTrue(os.path.isdir(os.path.join(custom, "parts")))
            other = make_system()
            restored = other.restore_snapshots(custom)
            self.assertEqual(restored["iteration"], 1)
            other.pump()
            self.assertEqual(other.engine.iteration, 2)


class RestoreReplayTests(unittest.TestCase):
    """A6-2 恢复重放：与不中断直跑逐字节一致（字节证 + 序列证）。"""

    def test_restore_replay_byte_identical(self):
        """40 泵直跑 vs 20 泵+落盘+恢复+20 泵：digest 与逐 body 字节一致。"""
        total, split = 40, 20
        with tempfile.TemporaryDirectory() as tmp:
            snap = os.path.join(tmp, "snap")
            straight = make_system()
            for _ in range(total):
                straight.pump()
            digest_expected = straight.store.digest()
            parts_expected = {
                body_id: straight.store.get(body_id)
                for body_id in straight.store.ids()
            }
            saver = make_system()
            for _ in range(split):
                saver.pump()
            persist = saver.persist_snapshots(snap)
            self.assertEqual(persist["iteration"], split)
            resumed = make_system()
            restored = resumed.restore_snapshots(snap)
            self.assertEqual(restored["iteration"], split)
            # 恢复检查点：恢复后立即摘要 == 落盘时摘要
            self.assertEqual(restored["digest"], saver.store.digest())
            for _ in range(total - split):
                resumed.pump()
            self.assertEqual(
                sorted(resumed.store.ids()), sorted(straight.store.ids())
            )
            self.assertEqual(resumed.store.digest(), digest_expected)
            for body_id, data in parts_expected.items():
                self.assertEqual(resumed.store.get(body_id), data, body_id)

    def test_restore_replay_same_event_sequence(self):
        """断点后帧签名序列与事件终态序列（seq >= 断点 next_seq）一致。

        trace 环形缓冲有界（400 事件），20/10 泵窗口保持在界内；
        "queued" 提交侧顺序在恢复路径不同（按流批量重推），故以
        seq 过滤后的终态记录比较（status 已收敛为投递/处理结果）。
        """
        total, split = 20, 10
        with tempfile.TemporaryDirectory() as tmp:
            snap = os.path.join(tmp, "snap")
            straight = make_system()
            frames_straight = [straight.pump() for _ in range(total)]
            saver = make_system()
            for _ in range(split):
                saver.pump()
            saver.persist_snapshots(snap)
            with open(os.path.join(snap, "meta.json"), encoding="utf-8") as fh:
                next_seq_at_split = json.load(fh)["next_seq"]
            resumed = make_system()
            resumed.restore_snapshots(snap)
            frames_resumed = [resumed.pump() for _ in range(total - split)]
            self.assertEqual(
                [frame_signature(item) for item in frames_straight[split:]],
                [frame_signature(item) for item in frames_resumed],
            )
            self.assertEqual(
                [
                    event_signature(item)
                    for item in straight.trace.events
                    if item["seq"] >= next_seq_at_split
                ],
                [
                    event_signature(item)
                    for item in resumed.trace.events
                    if item["seq"] >= next_seq_at_split
                ],
            )

    def test_restore_missing_dir_raises(self):
        """恢复目录缺失 meta.json：FileNotFoundError。"""
        with tempfile.TemporaryDirectory() as tmp:
            system = make_system()
            system.pump()
            with self.assertRaises(FileNotFoundError):
                system.restore_snapshots(os.path.join(tmp, "missing"))

    def test_restore_dsl_mismatch_raises(self):
        """统一体集合与快照不符（业务图快照恢复到演示图）：ValueError。"""
        with tempfile.TemporaryDirectory() as tmp:
            snap = os.path.join(tmp, "snap")
            saver = make_system()
            saver.pump()
            saver.persist_snapshots(snap)
            demo = System()  # 默认演示图：统一体集合与业务图不同
            with self.assertRaises(ValueError):
                demo.restore_snapshots(snap)


class MonitorMetricsTests(unittest.TestCase):
    """A6-5 四监控指标：queue_level/timer_heap/recursion_depth/snapshot_tree。"""

    def test_monitor_four_metrics_in_telemetry(self):
        """四指标为非负 int 且与既有通道交叉核对；递归深度含复合体 ≥ 2。"""
        system = make_system()
        for _ in range(6):
            system.pump()
        telemetry = system.telemetry()
        monitor = telemetry["monitor"]
        for key in (
            "queue_level",
            "timer_heap",
            "recursion_depth",
            "snapshot_tree",
            "snapshot_bytes",
        ):
            self.assertIn(key, monitor)
            self.assertIsInstance(monitor[key], int)
            self.assertGreaterEqual(monitor[key], 0)
        # 口径（任务 8/P8-H24 修订）：queue_level 为 Mtr 载荷水位表深度和＋
        # sys.metrics 推导项（S22 帧快照口径）。三视图体消费 sys.metrics 的
        # 投递发生在帧尾 _flush_metrics——晚于同帧 Mtr 载荷水位表发布时点，
        # 其 view.render（Latest 渲染快照流）产出构成帧尾滞后批次；bus 帧末
        # 全流深度和比载荷口径恰多出该批。跨检：总量差==view.render 两面
        # 深度差（其余任何流深度不一致都会破坏等式，逐值强度不变）。
        bus_rows = {item["stream"]: item for item in system.bus.watermarks()}
        pay_rows = {item["stream"]: item for item in telemetry["watermarks"]}
        self.assertEqual(
            sum(int(item["depth"]) for item in bus_rows.values())
            - monitor["queue_level"],
            int(bus_rows["view.render"]["depth"])
            - int(pay_rows["view.render"]["depth"]),
        )
        self.assertEqual(
            monitor["timer_heap"], system.timer.snapshot_now()["heap_size"]
        )
        self.assertEqual(monitor["snapshot_tree"], len(system.store.ids()))
        self.assertGreaterEqual(monitor["recursion_depth"], 2)  # 热点复合体
        self.assertIn("persist", telemetry)
        self.assertEqual(telemetry["persist"], {})


class RuntimeStreamParityTests(unittest.TestCase):
    """E1：第二流实现与基类逐字段等价（TransportStream 单元 + loopback 整系统）。"""

    def _pair(self, buffer: str, capacity: int):
        spec = StreamSpec(
            name="t.cross",
            schema=frozenset({"t.cross"}),
            key="subject",
            order=ORDER_FIFO,
            buffer=buffer,
            semantics=SEM_SNAPSHOT,
            capacity=capacity,
        )
        base = StreamQueue(spec)
        transport = TransportStream(spec, loop_link=MemoryLink())
        return base, transport

    def test_transport_stream_parity(self):
        """Bounded/Latest 两态下 push/drain/统计逐字段等价，仅多 relayed/received。"""
        base, transport = self._pair(BUFFER_BOUNDED, 4)
        events = [
            new_event("Evt", "bar", "600000.SH", payload={"i": i}, seq=i)
            for i in range(6)
        ]
        for event in events:
            self.assertEqual(base.push(event), transport.push(event))
        transport.pump()
        base_stats, trans_stats = base.stats(), transport.stats()
        for key in (
            "stream",
            "depth",
            "capacity",
            "buffer",
            "order",
            "semantics",
            "pushed",
            "backpressure",
            "dropped",
            "watermark",
        ):
            self.assertEqual(trans_stats[key], base_stats[key], key)
        self.assertEqual(trans_stats["relayed"], 0)  # loopback 无外送链路
        self.assertEqual(trans_stats["received"], 4)  # 泵入 4 条（容量截断）
        self.assertEqual(
            [event.seq for event in base.drain(10)],
            [event.seq for event in transport.drain(10)],
        )
        # Latest：满则丢旧，两侧 dropped 与水位一致
        base, transport = self._pair(BUFFER_LATEST, 2)
        for i in range(4):
            event = new_event("Evt", "bar", "600000.SH", payload={"i": i}, seq=i)
            self.assertEqual(base.push(event), transport.push(event))
        transport.pump()
        base_stats, trans_stats = base.stats(), transport.stats()
        for key in (
            "depth",
            "pushed",
            "backpressure",
            "dropped",
            "watermark",
        ):
            self.assertEqual(trans_stats[key], base_stats[key], key)
        self.assertEqual(
            [event.seq for event in base.drain(10)],
            [event.seq for event in transport.drain(10)],
        )

    def test_xproc_bus_digest_identical(self):
        """E1：XProcBus(loopback) 12 泵与 EventBus digest/事件/帧签名一致。"""
        baseline = System(
            clock=BacktestClock(0.0),
            advance_step=1.2,
            dsl=BUSINESS_DSL,
        )
        looped = System(
            clock=BacktestClock(0.0),
            advance_step=1.2,
            dsl=BUSINESS_DSL,
            bus_class=functools.partial(XProcBus, loopback=True),
        )
        self.assertIsInstance(looped.bus, XProcBus)
        for _ in range(12):
            baseline.pump()
            looped.pump()
        self.assertEqual(baseline.store.digest(), looped.store.digest())
        self.assertEqual(
            [event_signature(item) for item in baseline.trace.snapshot()["events"]],
            [event_signature(item) for item in looped.trace.snapshot()["events"]],
        )
        self.assertEqual(
            [frame_signature(item) for item in baseline.trace.snapshot()["frames"]],
            [frame_signature(item) for item in looped.trace.snapshot()["frames"]],
        )
        self.assertEqual(
            baseline.telemetry()["monitor"], looped.telemetry()["monitor"]
        )
        base_rows = {row["stream"]: row for row in baseline.telemetry()["watermarks"]}
        loop_rows = {row["stream"]: row for row in looped.telemetry()["watermarks"]}
        self.assertEqual(sorted(base_rows), sorted(loop_rows))
        for name, row in base_rows.items():
            loop_row = loop_rows[name]
            for key in (
                "depth",
                "capacity",
                "buffer",
                "order",
                "semantics",
                "pushed",
                "backpressure",
                "dropped",
                "watermark",
            ):
                self.assertEqual(loop_row[key], row[key], "%s.%s" % (name, key))
            self.assertIn("relayed", loop_row)
            self.assertIn("received", loop_row)


class DualProcessPartitionTests(unittest.TestCase):
    """E2：双进程物理分区 24 帧锁步与确定性。"""

    def _run_lockstep(self) -> tuple[str, str, dict]:
        """一次双进程 24 帧锁步，返回 (A摘要, B摘要, 合并遥测)。"""
        orch = DualProcessSystem(
            BUSINESS_DSL, advance_step=1.2, interval=0.15, dsl_name="business"
        )
        try:
            telemetry = orch.step_once()  # 首帧即建立合并快照
            for _ in range(23):
                telemetry = orch.step_once()
        finally:
            orch.stop()
        return (
            telemetry["xproc"]["processes"]["proc_a"]["digest"],
            telemetry["xproc"]["processes"]["proc_b"]["digest"],
            telemetry,
        )

    def test_dual_process_end_to_end(self):
        """24 帧锁步：分区推进一致、跨进程流双向计数、meta.via 标记、停机干净。"""
        digest_a, digest_b, telemetry = self._run_lockstep()
        part_a = telemetry["xproc"]["processes"]["proc_a"]
        part_b = telemetry["xproc"]["processes"]["proc_b"]
        # 锁步与合并（R1/R6：合并摘要取 B）
        self.assertEqual(telemetry["iteration"], 24)
        self.assertEqual(part_a["iteration"], 24)
        self.assertEqual(part_b["iteration"], 24)
        self.assertEqual(telemetry["digest"], digest_b)
        self.assertTrue(digest_a)
        self.assertTrue(digest_b)
        self.assertEqual(telemetry["processes"], 2)
        self.assertEqual(
            telemetry["xproc"]["cross_streams"],
            ["data.corporate_action", "field.update", "market.bar.clean",
             "pool.command", "signal.ranking"],
        )
        # 跨进程流：A 出站 pushed>0，B 入站 received>0（R2 两端裁决）
        self.assertGreater(part_a["cross"]["market.bar.clean"]["pushed"], 0)
        self.assertGreater(part_a["cross"]["pool.command"]["pushed"], 0)
        self.assertGreater(part_a["cross"]["data.corporate_action"]["pushed"], 0)
        self.assertGreater(part_b["cross"]["market.bar.clean"]["received"], 0)
        self.assertGreater(part_b["cross"]["pool.command"]["received"], 0)
        self.assertGreater(part_b["cross"]["data.corporate_action"]["received"], 0)
        # B 侧事件携带 meta.via=xproc 跨进程标记
        via_events = [
            item
            for item in telemetry["events"]
            if (item.get("envelope") or {}).get("meta", {}).get("via") == "xproc"
        ]
        self.assertGreater(len(via_events), 0)
        # 确定性：两次运行 (A, B) 摘要对相等
        digest_a2, digest_b2, _ = self._run_lockstep()
        self.assertEqual((digest_a, digest_b), (digest_a2, digest_b2))

    def test_dual_process_teardown(self):
        """停机后两个子进程全部退出，无残留。"""
        orch = DualProcessSystem(
            BUSINESS_DSL, advance_step=1.2, interval=0.15, dsl_name="business"
        )
        orch.step_once()
        result = orch.stop()
        self.assertEqual(result, {"ok": True, "active": False})
        for name, process in orch.processes.items():
            self.assertFalse(process.is_alive(), name)


class FaultIsolationTests(unittest.TestCase):
    """E3：故障注入三次失败隔离（粘性），健康统一体照常运行。"""

    def test_fault_isolation_raise(self):
        """raise 故障：3 次失败转隔离且粘性，健康对照照常运行。"""
        system = System(
            clock=BacktestClock(0.0),
            advance_step=1.2,
            dsl=BUSINESS_DSL,
            faults={"factor.momentum": {"type": "raise", "message": "boom"}},
        )
        for _ in range(16):
            system.pump()
        entry = system.ledger.entry("factor.momentum")
        self.assertEqual(entry["status"], "quarantined")
        self.assertEqual(entry["failures"], 3)  # 隔离后计数粘性
        self.assertEqual(entry["last_error"], "注入异常: boom")
        healthy = system.ledger.entry("factor.volatility")
        self.assertEqual(healthy["status"], "healthy")
        self.assertEqual(healthy["failures"], 0)
        self.assertGreater(
            len(system.trace.snapshot()["calls"].get("factor.volatility") or []), 0
        )
        self.assertTrue(system.store.digest())

    def test_fault_timeout_quarantine(self):
        """sleep 故障：墙钟超限计入失败，3 次后隔离；健康对照不受影响。"""
        system = System(
            clock=BacktestClock(0.0),
            advance_step=1.2,
            dsl=BUSINESS_DSL,
            faults={
                "factor.volatility": {
                    "type": "sleep",
                    "seconds": 0.05,
                    "deadline_ms": 10.0,
                }
            },
        )
        for _ in range(24):
            system.pump()
        entry = system.ledger.entry("factor.volatility")
        self.assertEqual(entry["status"], "quarantined")
        self.assertEqual(entry["failures"], 3)
        self.assertIn("超时", entry["last_error"])
        self.assertEqual(system.ledger.entry("factor.momentum")["status"], "healthy")
        self.assertTrue(system.store.digest())

    def test_graph_partition_health_and_fault_api(self):
        """graph 卡片携带 partition/health；注入/清除故障走重挂语义。"""
        system = make_system()
        graph = system.graph()
        self.assertIn("partitions", graph)
        self.assertEqual(
            sorted(graph["partitions"]["table"]), ["proc_a", "proc_b"]
        )
        self.assertEqual(len(graph["partitions"]["routes"]), 5)
        by_id = {card["id"]: card for card in graph["cards"]}
        self.assertEqual(by_id["factor.momentum"]["partition"], "proc_a")
        self.assertEqual(by_id["exec.matcher"]["partition"], "proc_b")
        self.assertEqual(by_id["factor.momentum"]["health"]["status"], "healthy")
        self.assertEqual(system.telemetry()["health"], {})
        # 注入 → 泵程 → 台账遥测可见；清除 → 台账随重挂清零
        result = system.inject_fault(
            {"body_id": "factor.momentum", "type": "raise", "message": "x"}
        )
        self.assertTrue(result["ok"])
        self.assertIn("factor.momentum", system.faults)
        for _ in range(16):
            system.pump()
        self.assertEqual(
            system.telemetry()["health"]["factor.momentum"]["status"],
            "quarantined",
        )
        cleared = system.clear_faults()
        self.assertEqual(cleared["cleared"], 1)
        self.assertEqual(system.faults, {})
        self.assertEqual(system.telemetry()["health"], {})


class AuditChainTests(unittest.TestCase):
    """S24 风控审计链（A6-4）：四节点齐全有序、放行/回撤链、审计环与注入语义。"""

    def _inject_blocked(self, system: System) -> dict:
        """注入一条超限单并推进一帧，返回注入结果。"""
        result = system.inject_order()
        self.assertTrue(result["ok"])
        self.assertGreater(result["weight"], result["limit"])
        system.pump()
        return result

    def _chain_records(self, records: list, chain: int) -> list:
        return [rec for rec in records if rec["chain"] == chain]

    def test_blocked_chain_four_nodes_in_order(self):
        """拦截链四节点齐全且顺序正确：①订单→②规则命中→③拦截→④告警。"""
        system = make_system()
        result = self._inject_blocked(system)
        ring = system.engine.body_table["risk.gate"].audit_records()
        entry = next(rec for rec in ring if rec["event_id"] == result["event_id"])
        self.assertEqual(entry["node"], 1)
        self.assertEqual(entry["body_id"], "workbench.inject")
        records = self._chain_records(ring, entry["chain"])
        self.assertEqual([rec["node"] for rec in records], [1, 2, 3, 4])
        self.assertEqual(
            [rec["action"] for rec in records],
            ["order", "rule_hit", "block", "alert"],
        )
        self.assertEqual(
            [rec["kind"] for rec in records],
            ["portfolio.target", "risk.rule_hit", "risk.block", "risk.alert"],
        )
        self.assertEqual({rec["rule"] for rec in records}, {"max_weight"})
        self.assertEqual({rec["entity_id"] for rec in records}, {result["entity_id"]})
        self.assertEqual([rec["body_id"] for rec in records][1:], ["risk.gate"] * 3)
        ts_list = [rec["ts"] for rec in records]
        self.assertEqual(ts_list, sorted(ts_list))
        for rec in records:
            self.assertTrue(rec["event_id"])
            self.assertTrue(rec["detail"])
        audit = system.telemetry()["audit"]
        self.assertEqual(
            {rec["node"] for rec in audit["records"] if rec["chain"] == entry["chain"]},
            {1, 2, 3, 4},
        )
        self.assertEqual(audit["blocked"], 1)
        self.assertEqual(audit["alerts"], 0)
        self.assertEqual(system.engine.body_table["risk.gate"].stats()["blocked"], 1)

    def test_pass_chain_records_and_blocked_zero(self):
        """放行链：节点①订单+②'放行，无③④；默认运行零拦截。"""
        system = make_system()
        for _ in range(120):
            system.pump()
        gate = system.engine.body_table["risk.gate"]
        self.assertGreater(gate.stats()["approved"], 0)
        self.assertEqual(gate.stats()["blocked"], 0)
        ring = gate.audit_records()
        passed = [rec for rec in ring if rec["action"] == "pass"]
        self.assertTrue(passed)
        first = passed[0]
        self.assertEqual(first["node"], 2)
        self.assertEqual(first["kind"], "order.risk_ok")
        self.assertEqual(first["rule"], "max_weight")
        records = self._chain_records(ring, first["chain"])
        self.assertEqual([rec["node"] for rec in records], [1, 2])
        self.assertEqual([rec["action"] for rec in records], ["order", "pass"])
        self.assertEqual(
            [rec["kind"] for rec in records], ["portfolio.target", "order.risk_ok"]
        )
        self.assertFalse(
            [rec for rec in ring if rec["action"] in ("rule_hit", "block", "alert")]
        )
        audit = system.telemetry()["audit"]
        self.assertEqual(audit["blocked"], 0)
        self.assertEqual(audit["alerts"], 0)

    def test_drawdown_chain_nodes_without_block(self):
        """回撤链：①仓位→②命中→④告警（边缘触发，无③拦截节点）。"""
        body = RiskDrawdownBody(limit=100.0)
        event = new_event(
            "Evt",
            "position.update",
            "600000.SH",
            {"id": "600000.SH", "signed_qty": 30, "price": 10.0},
            {"body": "exec.settlement"},
            ts=1.0,
        )
        state, out = body.fn(dict(body.state), [event])
        self.assertEqual(
            sorted(env.kind for env in out), ["risk.alert", "risk.rule_hit"]
        )
        records = body.audit_records()
        self.assertEqual([rec["node"] for rec in records], [1, 2, 4])
        self.assertEqual(
            [rec["action"] for rec in records], ["order", "rule_hit", "alert"]
        )
        self.assertEqual(
            [rec["kind"] for rec in records],
            ["position.update", "risk.rule_hit", "risk.alert"],
        )
        self.assertEqual({rec["rule"] for rec in records}, {"exposure_limit"})
        self.assertEqual(records[0]["body_id"], "exec.settlement")
        self.assertEqual(state["alerts"], 1)
        self.assertTrue(state["breached"])
        follow = new_event(
            "Evt",
            "position.update",
            "600000.SH",
            {"id": "600000.SH", "signed_qty": 5, "price": 10.0},
            {"body": "exec.settlement"},
            ts=2.0,
        )
        state2, out2 = body.fn(state, [follow])
        self.assertEqual(out2, [])
        self.assertEqual(state2["alerts"], 1)
        self.assertEqual(len(body.audit_records()), 3)

    def test_inject_rejected_without_gate(self):
        """无风控闸门的图（演示图）拒绝超限注入，审计段为空。"""
        system = System(clock=BacktestClock(0.0), advance_step=1.2)
        self.assertEqual(system.dsl_name, "demo")
        result = system.inject_order()
        self.assertFalse(result["ok"])
        self.assertIn("风控闸门", result["error"])
        system.pump()
        self.assertEqual(
            system.telemetry()["audit"],
            {"records": [], "blocked": 0, "alerts": 0},
        )

    def test_audit_ring_capacity_and_badge_counts(self):
        """审计环容量 200：旧链淘汰，徽章计数（blocked）与拦截数一致。"""
        system = make_system()
        for _ in range(60):
            result = system.inject_order()
            self.assertTrue(result["ok"])
            system.pump()
        gate = system.engine.body_table["risk.gate"]
        ring = gate.audit_records()
        self.assertEqual(len(ring), 200)
        self.assertGreater(ring[0]["chain"], 1)
        audit = system.telemetry()["audit"]
        self.assertEqual(len(audit["records"]), 200)
        self.assertEqual(audit["blocked"], 60)
        self.assertEqual(gate.stats()["blocked"], 60)

    def test_inject_chain_visible_in_trace(self):
        """拦截链四事件经 trace 可见：subject/来源与注入结果一致。"""
        system = make_system()
        result = self._inject_blocked(system)
        events = system.trace.snapshot()["events"]
        by_kind = {}
        for record in events:
            by_kind.setdefault(record["kind"], []).append(record)
        for kind in ("portfolio.target", "risk.rule_hit", "risk.block", "risk.alert"):
            self.assertIn(kind, by_kind)
        self.assertEqual(by_kind["risk.block"][0]["subject"], result["entity_id"])
        meta = (by_kind["portfolio.target"][0].get("envelope") or {}).get("meta") or {}
        self.assertEqual(meta.get("body"), "workbench.inject")

    def test_audit_ui_markers_and_ops_untouched(self):
        """审计 UI 标记齐备（app/index/style），ops.js 未被触碰。"""
        root = Path(__file__).resolve().parent.parent
        app_text = (root / "ui" / "app.js").read_text(encoding="utf-8")
        index_text = (root / "ui" / "index.html").read_text(encoding="utf-8")
        style_text = (root / "ui" / "style.css").read_text(encoding="utf-8")
        ops_text = (root / "ui" / "ops.js").read_text(encoding="utf-8")
        for marker in (
            "renderAudit",
            "triggerAuditMotion",
            "CHAIN_KIND_LABELS",
            "col-audit-badge",
            "audit-panel",
            "btn-inject-risk",
            "inject_order",
            "audit-flight",
        ):
            self.assertIn(marker, app_text)
        for marker in (
            "btn-inject-risk",
            "audit-panel",
            "audit-f-entity",
            "audit-f-rule",
            "audit-f-time",
            "audit-records",
            "audit-summary",
        ):
            self.assertIn(marker, index_text)
        for marker in (
            "col-audit-badge",
            "card-audit-flash",
            "ev-chain",
            "audit-row",
            "audit-node",
            "audit-particle",
        ):
            self.assertIn(marker, style_text)
        # 任务 11（P1-11 H19:308）后 ops.js 增审计页签（GET /api/audit 时间线），
        # 原「ops.js 全文无 audit」禁令按意图收窄：m6 审计动画族仍只归 app.js。
        for marker in (
            "renderAudit",
            "triggerAuditMotion",
            "CHAIN_KIND_LABELS",
            "audit-flight",
            "btn-inject-risk",
        ):
            self.assertNotIn(marker, ops_text)
        # H19 审计类目数据面（任务 11）：底部审计页签拉 /api/audit（体尾缓存出口）
        self.assertIn('"/api/audit?limit=100"', ops_text)


class IClassTemplateTests(unittest.TestCase):
    """S24 I 类部署容器模板（A6-7）：进程边界、══╳══ 端口、E-PORT-17 联动与运行。"""

    def test_i_template_declares_process_boundary(self):
        """I 模板声明双进程边界与 CrossProcess 跨进程端口（══╳══）。"""
        dsl = build_category("I")
        self.assertEqual(dsl["processes"], [{"id": "proc_a"}, {"id": "proc_b"}])
        bodies = {body["id"]: body for body in dsl["bodies"]}
        self.assertEqual(bodies["i.deploy"].get("process"), "proc_a")
        self.assertEqual(bodies["i.map"].get("process"), "proc_b")
        self.assertEqual(bodies["i.sink"].get("process"), "proc_b")
        self.assertEqual(
            bodies["i.deploy"]["ports"]["out"]["i.cross"]["family"], "CrossProcess"
        )
        self.assertEqual(
            bodies["i.map"]["ports"]["in"]["i.cross"]["family"], "CrossProcess"
        )
        self.assertEqual(
            {stream["name"] for stream in dsl["streams"]},
            {"i.in", "i.cross", "i.out"},
        )

    def test_i_template_lints_and_runs(self):
        """模板实例化通过 linter（仅 L7 悬空警告）且经治具可运行（跨界流贯通）。"""
        dsl = build_category("I")
        report = lint_graph(compile_graph(dsl), dsl=dsl)
        self.assertEqual(report["summary"]["errors"], 0)
        self.assertEqual(report["summary"]["warnings"], 1)
        self.assertEqual(report["summary"]["rules"], 33)  # v4.0 规则 4.4 追加
        self.assertEqual([item["rule"] for item in report["issues"]], ["L7"])
        compiled = compile_graph(dsl)
        # 任务 6（R1）：compile_graph 尾部为未声明 DSL 缺省补注册内部指标流
        # （sys.metrics），编译流集剔除内部流后与模板声明一致。
        self.assertEqual(
            {spec.name for spec in compiled.streams if spec.name not in INTERNAL_STREAMS},
            {"i.in", "i.cross", "i.out"},
        )
        bus = EventBus()
        for spec in compiled.streams:
            bus.add_stream(spec)
        trace = TraceRecorder()
        engine = Engine(
            compiled.bodies,
            bus,
            StateStore(),
            trace_sink=trace,
            clock=BacktestClock(0.0),
        )
        self.assertEqual(sorted(engine.body_table), ["i.deploy", "i.map", "i.sink"])
        self.assertTrue(
            engine.submit(
                "i.in",
                new_event(
                    "Evt",
                    "i.in",
                    "600000.SH",
                    {"n": 3, "subject": "600000.SH"},
                    ts=0.0,
                ),
            )
        )
        for _ in range(2):
            engine.clock.advance(1.0)
            engine.iterate()
        events = trace.snapshot()["events"]
        self.assertEqual(
            [record["kind"] for record in events],
            ["i.in", "i.in", "demo.mapped"],
        )

    def test_i_boundary_required_by_eport17(self):
        """去掉 processes 边界 → E-PORT-17×2；完整模板不触发（══╳══ 联动）。"""
        dsl = build_category("I")
        baseline = lint_graph(compile_graph(dsl), dsl=dsl)
        self.assertEqual(baseline["summary"]["errors"], 0)
        self.assertNotIn(
            "E-PORT-17", [item["rule"] for item in baseline["issues"]]
        )
        broken = build_category("I")
        broken["processes"] = []
        report = lint_graph(compile_graph(broken), dsl=broken)
        self.assertEqual(report["summary"]["errors"], 2)
        rules = [item["rule"] for item in report["issues"]]
        self.assertEqual(rules, ["E-PORT-17", "E-PORT-17", "L7"])
        for item in report["issues"]:
            if item["rule"] == "E-PORT-17":
                self.assertEqual(item["stream"], "i.cross")
                self.assertIn(item["body"], ("i.deploy", "i.map"))

    def test_i_process_partition_contract(self):
        """I 模板跨界结构被 S23 分区机制识别：成员须入表、跨界流须声明路由。

        T6-R15 修复后语义：路由目标分区以进程名对表键判定（空目标分区被
        拒绝）；无 DSL 生产者的引擎所属流不经跨分区管道、不要求路由声明；
        有生产者的跨界流（i.cross）缺路由仍拒绝。此处覆盖两条契约负路径。
        """
        compiled = compile_graph(build_category("I"))
        table = {"proc_a": ["i.deploy"], "proc_b": ["i.map", "i.sink"]}
        with self.assertRaises(ConfigError) as ctx:
            validate_partition_table(compiled, table, [])
        self.assertIn("跨分区流未声明", str(ctx.exception))
        self.assertIn("i.cross", str(ctx.exception))
        with self.assertRaises(ConfigError) as ctx:
            validate_partition_table(
                compiled, {"proc_a": ["i.deploy"], "proc_b": ["i.map"]}, []
            )
        self.assertIn("统一体未分配分区", str(ctx.exception))
        self.assertIn("i.sink", str(ctx.exception))


class XProcAssemblyRegressionTests(unittest.TestCase):
    """T6-R15 装配路径回归：System.start_xproc / POST /api/xproc 走真实分区表。

    直构测试不经过 validate_partition_table（唯一调用点是 System.start_xproc），
    故此处覆盖：真实 PARTITION_TABLE+XPROC_ROUTES 的校验正路径、L105 空目标
    分区守卫、L116 无 DSL 生产者流（timer.ticks）豁免前提、HTTP 往返与
    xproc 模式四端点 400 拒绝（R5/R8/R9）。
    """

    @staticmethod
    def _get(port, path):
        request = urllib.request.Request(
            "http://127.0.0.1:%d%s" % (port, path),
            headers={"Connection": "close"},
        )
        with urllib.request.urlopen(request, timeout=10) as response:
            return response.status, json.loads(response.read().decode("utf-8"))

    @staticmethod
    def _post(port, path, payload):
        data = json.dumps(payload).encode("utf-8")
        request = urllib.request.Request(
            "http://127.0.0.1:%d%s" % (port, path),
            data=data,
            headers={"Connection": "close", "Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                return response.status, json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    def test_validate_real_table_routes_and_guards(self):
        """L105+L116：真实图默认表+2 路由过 validate；timer.ticks 豁免前提成立；空目标分区仍拒绝。"""
        compiled = compile_graph(BUSINESS_DSL, expand=False, eliminate_pure=True)
        # timer.ticks：引擎所属流（E-PORT-13 禁止统一体产出）→ 无 DSL 生产者，
        # 消费方跨 proc_a/proc_b，由各分区引擎本地产出，不经跨分区管道
        tick_producers = [b.id for b in compiled.bodies if "timer.ticks" in (b.produce or [])]
        self.assertEqual([], tick_producers)
        tick_consumers = {b.id for b in compiled.bodies if "timer.ticks" in (b.subscribe or [])}
        self.assertEqual(
            {"clock.heartbeat", "clock.calendar", "clock.source", "clean.hotspot",
             "pool.candidate", "pool.resident", "view.dynamic_graph"},
            tick_consumers,
        )
        self.assertEqual(
            {"proc_a", "proc_b"}, {PARTITION_OF[body_id] for body_id in tick_consumers}
        )
        # 装配正路径：与 run.py System.start_xproc 同参编译 + 默认表/路由通过
        validate_partition_table(compiled)
        # L105 守卫：路由目标分区为空 → 拒绝
        i_compiled = compile_graph(build_category("I"))
        with self.assertRaises(ConfigError) as ctx:
            validate_partition_table(
                i_compiled,
                {"proc_a": ["i.deploy"], "proc_b": []},
                [{"stream": "i.cross", "from": "proc_a", "to": "proc_b", "mode": "tee"}],
            )
        self.assertIn("跨进程流目标分区为空", str(ctx.exception))
        self.assertIn("i.cross", str(ctx.exception))

    def test_start_xproc_assembly_starts_steps_and_stops(self):
        """装配路径：真实表 start_xproc 成功、双分区推进、跨进程流建立、停机干净。"""
        system = make_system()
        self.assertIsNone(system.xproc)
        result = system.start_xproc()
        self.assertEqual({"ok": True, "active": True}, result)
        xproc = system.xproc
        self.assertIsNotNone(xproc)
        self.assertTrue(xproc.active)
        self.assertEqual(sorted(xproc.processes), ["proc_a", "proc_b"])
        # 后台帧循环自动推进：等待首帧合并遥测
        deadline = time.monotonic() + 10.0
        telemetry: dict = {}
        while time.monotonic() < deadline:
            telemetry = xproc.telemetry()
            if telemetry.get("iteration"):
                break
            time.sleep(0.05)
        self.assertGreaterEqual(telemetry.get("iteration", 0), 1)
        self.assertEqual(2, telemetry["processes"])
        self.assertEqual(
            ["data.corporate_action", "field.update", "market.bar.clean",
             "pool.command", "signal.ranking"],
            telemetry["xproc"]["cross_streams"],
        )
        part_a = telemetry["xproc"]["processes"]["proc_a"]
        part_b = telemetry["xproc"]["processes"]["proc_b"]
        self.assertGreaterEqual(part_a["iteration"], 1)
        self.assertEqual(part_a["iteration"], part_b["iteration"])
        self.assertEqual(telemetry["digest"], part_b["digest"])  # R6：合并摘要取 B
        # 停机干净：stop_xproc 返回 ok、句柄移除、子进程全部退出
        stop = system.stop_xproc()
        self.assertEqual({"ok": True, "active": False}, stop)
        self.assertIsNone(system.xproc)
        self.assertFalse(xproc.active)
        for name, process in xproc.processes.items():
            self.assertFalse(process.is_alive(), name)

    def test_xproc_http_roundtrip_with_quarantine_guards(self):
        """HTTP 往返：GET/POST /api/xproc 200 启停；xproc 模式四端点 400（R5/R8/R9）。"""
        system = make_system()
        server = ThreadingHTTPServer(("127.0.0.1", 0), WorkbenchHandler)
        server.system = system
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            status, state = self._get(port, "/api/xproc")
            self.assertEqual(200, status)
            self.assertFalse(state["active"])
            self.assertEqual([], state["processes"])
            status, result = self._post(port, "/api/xproc", {"action": "start"})
            self.assertEqual(200, status)
            self.assertEqual({"ok": True, "active": True}, result)
            status, state = self._get(port, "/api/xproc")
            self.assertEqual(200, status)
            self.assertTrue(state["active"])
            self.assertEqual(["proc_a", "proc_b"], state["processes"])
            # xproc 模式四端点拒绝（守卫在请求体解析前返回）
            for path in ("/api/persist", "/api/restore", "/api/fault", "/api/inject_order"):
                status, body = self._post(port, path, {})
                self.assertEqual(400, status, path)
                self.assertEqual({"error": "xproc 模式不支持"}, body, path)
            status, result = self._post(port, "/api/xproc", {"action": "stop"})
            self.assertEqual(200, status)
            self.assertEqual({"ok": True, "active": False}, result)
            status, state = self._get(port, "/api/xproc")
            self.assertEqual(200, status)
            self.assertFalse(state["active"])
            self.assertEqual([], state["processes"])
        finally:
            if system.xproc is not None:
                system.stop_xproc()
            server.shutdown()
            server.server_close()
            thread.join(timeout=3)


if __name__ == "__main__":
    unittest.main()

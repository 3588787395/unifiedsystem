"""双进程物理分区（E2）：分区表、装配校验、合并遥测与帧推进节奏器。

- 分区表（R7）：91 个统一体固定分给两个进程，运行时为常量；
- 跨进程流（R2）：只有声明过的流可以跨进程（market.bar.clean 的
  tee、pool.command 的 outbound）；装配期校验拒绝未声明的跨界，
  A 出站容量由 A 裁决（拒收即不外送），B 到达容量由 B 裁决（队列
  满拒收并计背压）；
- 节奏器（R1/Q8）：DualProcessSystem 只做步进/遥测/停机与只读
  合并，不进入任何分区的引擎；两个子进程各自持有独立的引擎、
  订阅表、定时器堆与快照，互不共享；
- 序号与摘要（R6）：各分区事件 seq 独立编号，合并遥测的 iteration
  取较大值、digest 取 B（下游分区）为准。
"""

from __future__ import annotations

import copy
import functools
import multiprocessing as mp
import threading
import time

from engine.bus import BUFFER_BOUNDED
from engine.time_source import BacktestClock
from runtime.streams import PipeLink, XProcBus
from sdk.container import ConfigError

PARTITION_TABLE: dict[str, list[str]] = {
    "proc_a": [
        "clock.heartbeat",
        "clock.calendar",
        "clock.source",
        "data.market_source",
        "data.fundamental_source",
        "data.alt_source",
        "data.macro_source",
        "data.corporate_action_source",
        "data.index_constituent_source",
        "data.snapshotter",
        "data.bar_router",
        "clean.deduplicator",
        "clean.time_aligner",
        "clean.bar_validator",
        "clean.missing_value",
        "clean.outlier_detector",
        "clean.lookahead_checker",
        "clean.survivorship_adjuster",
        "clean.field_normalizer",
        "clean.bar_adjuster",
        "clean.hotspot",
        "factor.turnover",
        "factor.combiner",
        "factor.liquidity",
        "feature.event",
        "feature.ml_inference",
        "factor.momentum",
        "factor.volatility",
        "factor.ic_tracker",
        "factor.normalizer",
        "signal.threshold",
        "signal.ranking",
        "signal.timing",
        "signal.event_driven",
        "signal.mean_reversion",
        "signal.smoother",
        "signal.conflict_resolver",
        "signal.decay",
        "portfolio.strategy_allocator",
        "risk.volatility_targeting",
        "risk.circuit_breaker",
        "risk.budget_allocator",
    ],
    "proc_b": [
        "pool.candidate",
        "pool.resident",
        "portfolio.weights",
        "portfolio.optimizer",
        "portfolio.constraint_handler",
        "portfolio.rebalance_scheduler",
        "portfolio.cash_manager",
        "portfolio.target_position",
        "risk.concentration_limit",
        "risk.industry_limit",
        "risk.liquidity",
        "risk.correlation",
        "risk.compliance_check",
        "risk.stress_test",
        "risk.gate",
        "risk.drawdown",
        "risk.drawdown_ctrl",
        "order.intent_gen",
        "order.splitter",
        "order.state_tracker",
        "order.retrier",
        "order.amender",
        "order.prioritizer",
        "order.algo_selector",
        "order.auditor",
        "order.router",
        "exec.matcher",
        "exec.fill_handler",
        "exec.vwap",
        "exec.twap",
        "exec.pov",
        "exec.iceberg",
        "exec.smart_router",
        "exec.slippage",
        "exec.analyzer",
        "exec.cost_model",
        "position.margin",
        "position.reconciler",
        "position.corporate_action",
        "position.multi_account",
        "perf.attribution",
        "perf.tca",
        "perf.monitor",
        "perf.health",
        "perf.exporter",
        "position.book",
        "position.attribution",
        "metrics.performance",
        "metrics.report",
        # 任务 8（P8-H24）：doc A §7.1-§7.3 三视图体归下游分区（pool/exec/order
        # 数据源就近；view.render 三体同产流无消费者，同分区避免跨分区声明）。
        "view.dashboard",
        "view.log",
        "view.dynamic_graph",
    ],
}

XPROC_ROUTES: list[dict] = [
    {
        "stream": "market.bar.clean",
        "from": "proc_a",
        "to": "proc_b",
        "mode": "tee",
    },
    {
        "stream": "data.corporate_action",
        "from": "proc_a",
        "to": "proc_b",
        "mode": "tee",
    },
    {
        "stream": "signal.ranking",
        "from": "proc_a",
        "to": "proc_b",
        "mode": "tee",
    },
    {
        "stream": "field.update",
        "from": "proc_a",
        "to": "proc_b",
        "mode": "tee",
    },
    {
        "stream": "pool.command",
        "from": "proc_a",
        "to": "proc_b",
        "mode": "outbound",
    },
]

PARTITION_OF: dict[str, str] = {
    body_id: proc for proc, ids in PARTITION_TABLE.items() for body_id in ids
}

_CROSS_STREAMS = {route["stream"] for route in XPROC_ROUTES}


def validate_partition_table(compiled, table=None, routes=None) -> None:
    """装配期校验：编译图与分区表/跨进程流声明一致，否则抛 ConfigError。"""
    table = PARTITION_TABLE if table is None else table
    routes = XPROC_ROUTES if routes is None else routes
    member: dict[str, str] = {}
    for proc, ids in table.items():
        for body_id in ids:
            if body_id in member:
                raise ConfigError(
                    "统一体 %s 同时属于多个分区: %s / %s" % (body_id, member[body_id], proc)
                )
            member[body_id] = proc
    specs = {spec.name: spec for spec in compiled.streams}
    route_by_name: dict[str, dict] = {}
    for route in routes:
        name = route["stream"]
        if name in route_by_name:
            raise ConfigError("跨进程流重复声明: %s" % name)
        if name not in specs:
            raise ConfigError("跨进程流不存在于编译图: %s" % name)
        if route["from"] not in table or route["to"] not in table:
            raise ConfigError("跨进程流分区未在分区表: %s" % name)
        if route["from"] == route["to"]:
            raise ConfigError("跨进程流两端同分区: %s" % name)
        if specs[name].buffer != BUFFER_BOUNDED:
            raise ConfigError("跨进程流必须为 Bounded 缓冲（R2）: %s" % name)
        if not table[route["to"]]:
            raise ConfigError("跨进程流目标分区为空: %s" % name)
        route_by_name[name] = route
    bodies = list(compiled.bodies)
    for body in bodies:
        if body.id not in member:
            raise ConfigError("统一体未分配分区: %s" % body.id)
    for name, spec in specs.items():
        producers = [body.id for body in bodies if name in (body.produce or [])]
        consumers = [body.id for body in bodies if name in (body.subscribe or [])]
        procs = {member[body_id] for body_id in producers + consumers}
        if producers and len(procs) > 1:  # 无 DSL 生产者的流（如引擎所属 timer.ticks，各子进程引擎本地产出，E-PORT-13 禁止统一体产出）不经跨分区管道，不要求路由声明
            route = route_by_name.get(name)
            if route is None:
                raise ConfigError("跨分区流未声明: %s" % name)
            for body_id in producers:
                if member[body_id] != route["from"]:
                    raise ConfigError(
                        "跨进程流 %s 生产方 %s 不在 from 分区 %s" % (name, body_id, route["from"])
                    )
            for body_id in consumers:
                if member[body_id] not in (route["from"], route["to"]):
                    raise ConfigError(
                        "跨进程流 %s 消费方 %s 越界" % (name, body_id)
                    )
            if route["mode"] == "outbound" and any(
                member[body_id] == route["from"] for body_id in consumers
            ):
                raise ConfigError("outbound 跨进程流不允许 from 侧消费: %s" % name)
            if not any(member[body_id] == route["to"] for body_id in consumers):
                raise ConfigError("跨进程流缺少 to 侧消费方: %s" % name)


def _partition_summary(t: dict) -> dict:
    """单分区遥测摘要（合并遥测 xproc.processes 条目用）。"""
    watermarks = list(t.get("watermarks") or [])
    return {
        "process": str(t.get("process", "")),
        "iteration": int(t.get("iteration", 0)),
        "digest": str(t.get("digest", "")),
        "now": float(t.get("now", 0.0)),
        "backpressure": int(t.get("backpressure", 0)),
        "monitor": dict(t.get("monitor") or {}),
        "watermarks": watermarks,
        "health": dict(t.get("health") or {}),
        "cross": {
            row["stream"]: row
            for row in watermarks
            if row.get("stream") in _CROSS_STREAMS
        },
    }


def merge_telemetry(ta: dict, tb: dict, orch) -> dict:
    """合并双分区遥测（只读）：基座取 B（下游分区，R6），再叠加汇总。"""
    merged = copy.deepcopy(tb)
    monitor_a = ta.get("monitor") or {}
    monitor_b = tb.get("monitor") or {}
    merged["iteration"] = max(int(ta.get("iteration", 0)), int(tb.get("iteration", 0)))
    merged["paused"] = bool(getattr(orch, "paused", False))
    merged["interval"] = float(getattr(orch, "interval", 0.15))
    merged["backpressure"] = int(ta.get("backpressure", 0)) + int(tb.get("backpressure", 0))
    merged["store_bytes"] = int(ta.get("store_bytes", 0)) + int(tb.get("store_bytes", 0))
    merged["monitor"] = {
        "queue_level": int(monitor_a.get("queue_level", 0)) + int(monitor_b.get("queue_level", 0)),
        "timer_heap": int(monitor_a.get("timer_heap", 0)) + int(monitor_b.get("timer_heap", 0)),
        "recursion_depth": max(
            int(monitor_a.get("recursion_depth", 0)), int(monitor_b.get("recursion_depth", 0))
        ),
        "snapshot_tree": int(monitor_a.get("snapshot_tree", 0)) + int(monitor_b.get("snapshot_tree", 0)),
        "snapshot_bytes": int(monitor_a.get("snapshot_bytes", 0)) + int(monitor_b.get("snapshot_bytes", 0)),
    }
    merged["health"] = {**(ta.get("health") or {}), **(tb.get("health") or {})}
    merged["processes"] = 2
    merged["xproc"] = {
        "cross_streams": sorted(_CROSS_STREAMS),
        "processes": {
            "proc_a": _partition_summary(ta),
            "proc_b": _partition_summary(tb),
        },
    }
    return merged


class DualProcessSystem:
    """双进程帧推进节奏器（R1）：只负责步进/遥测/停机与只读合并。

    编排器不进入任何分区的引擎：不读取、不修改事件流、定时器堆或
    快照树；跨分区数据只能经 XPROC_ROUTES 声明的跨进程流（R2/R7）。
    帧次序固定：先 A 后 B（步进），遥测分别拉取后合并（R6：序号各
    分区独立，合并遥测的 digest 取 B 分区）。
    """

    def __init__(self, dsl, faults=None, advance_step=1.2, interval=0.15,
                 dsl_name="business"):
        self.lock = threading.RLock()
        self.dsl = copy.deepcopy(dsl)
        self.faults = dict(faults) if faults else {}
        self.advance_step = float(advance_step)
        self.interval = float(interval)
        self.dsl_name = str(dsl_name)
        self.paused = False
        self.active = False
        self.latest_error = ""
        self._snapshot: dict = {}
        self._stop = threading.Event()
        self._thread = None
        self.ctx = mp.get_context("spawn")
        self.processes: dict[str, mp.Process] = {}
        self._control: dict[str, object] = {}
        self._build()

    def _build(self) -> None:
        """建管道、起子进程并等就绪握手（异常向上传播由调用方降级）。"""
        links_a: dict[str, dict] = {}
        links_b: dict[str, dict] = {}
        handoff: list = []
        for route in XPROC_ROUTES:
            name = route["stream"]
            recv_conn, send_conn = self.ctx.Pipe(duplex=False)
            links_a[name] = {"role": "send", "conn": send_conn}
            links_b[name] = {"role": "recv", "conn": recv_conn, "from_proc": "proc_a"}
            handoff.extend([recv_conn, send_conn])
        for proc, body_ids in PARTITION_TABLE.items():
            parent_conn, child_conn = self.ctx.Pipe(duplex=True)
            self._control[proc] = parent_conn
            handoff.append(child_conn)
            cfg = {
                "name": proc,
                "body_ids": list(body_ids),
                "dsl": self.dsl,
                "faults": dict(self.faults),
                "step": self.advance_step,
                "dsl_name": self.dsl_name,
                "links": links_a if proc == "proc_a" else links_b,
                "control": child_conn,
            }
            self.processes[proc] = self.ctx.Process(
                target=_partition_main, args=(cfg,), daemon=True
            )
            self.processes[proc].start()
        # 父进程让渡移交端点：此后 EOF 由子进程间管道语义保证
        for conn in handoff:
            try:
                conn.close()
            except OSError:
                pass
        for proc in ("proc_a", "proc_b"):
            try:
                message = self._control[proc].recv()
            except (EOFError, OSError) as exc:
                raise RuntimeError("分区 %s 启动失败: %s" % (proc, exc)) from exc
            if message != "ready":
                raise RuntimeError("分区 %s 握手失败: %r" % (proc, message))
        self.active = True

    def step_once(self) -> dict:
        """单帧步进：先 A 后 B，随后拉取双方遥测并合并（R1/R6）。"""
        if not self.active:
            raise RuntimeError("双进程模式未启动")
        self._control["proc_a"].send("step")
        ack_a = self._control["proc_a"].recv()
        self._control["proc_b"].send("step")
        ack_b = self._control["proc_b"].recv()
        if ack_a != "ok" or ack_b != "ok":
            raise RuntimeError("分区步进异常: %r / %r" % (ack_a, ack_b))
        self._refresh()
        return self.telemetry()

    def _refresh(self) -> None:
        """拉取双方遥测并合并写入最近快照（锁内替换，不阻塞节奏器）。"""
        self._control["proc_a"].send("telemetry")
        ta = self._control["proc_a"].recv()
        self._control["proc_b"].send("telemetry")
        tb = self._control["proc_b"].recv()
        if not isinstance(ta, dict) or not isinstance(tb, dict):
            raise RuntimeError("分区遥测异常: %r / %r" % (ta, tb))
        merged = merge_telemetry(ta, tb, self)
        with self.lock:
            self._snapshot = merged

    def start(self) -> dict:
        """后台线程按 interval 帧推进（暂停时停步进，退出置 latest_error）。"""
        if self.active and self._thread is not None and self._thread.is_alive():
            return {"ok": True, "active": True, "already": True}
        self._stop.clear()
        self.paused = False
        self.latest_error = ""

        def _loop() -> None:
            while not self._stop.is_set():
                if not self.paused:
                    try:
                        self.step_once()
                    except Exception as exc:  # 帧循环异常即停（保守降级）
                        self.latest_error = str(exc)
                        break
                time.sleep(self.interval)

        self._thread = threading.Thread(target=_loop, name="xproc-frame-loop", daemon=True)
        self._thread.start()
        return {"ok": True, "active": True}

    def stop(self) -> dict:
        """停机：停帧线程 → 双向 shutdown → join（超时 terminate 兜底）。"""
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=10.0)
            self._thread = None
        for conn in self._control.values():
            try:
                conn.send("shutdown")
            except (BrokenPipeError, OSError):
                pass
        for process in self.processes.values():
            process.join(timeout=5.0)
            if process.is_alive():
                process.terminate()
                process.join(timeout=5.0)
        for conn in self._control.values():
            try:
                conn.close()
            except OSError:
                pass
        self._control = {}
        with self.lock:
            self.active = False
        return {"ok": True, "active": False}

    def telemetry(self) -> dict:
        """最近一次合并遥测（只读深拷贝，R10 不阻塞节奏器）。"""
        with self.lock:
            return copy.deepcopy(self._snapshot or {})


def _partition_main(cfg) -> None:
    """子进程入口：装配单分区引擎，按控制命令步进/上报/停机。"""
    import run as run_module  # 延迟导入：避免 run ↔ runtime.partition 循环

    dsl = copy.deepcopy(cfg["dsl"])
    keep = set(cfg["body_ids"])
    dsl["bodies"] = [node for node in dsl.get("bodies") or [] if node.get("id") in keep]
    system = run_module.System(
        clock=BacktestClock(0.0),
        advance_step=float(cfg.get("step", 1.2)),
        dsl=dsl,
        faults=cfg.get("faults") or None,
        bus_class=functools.partial(XProcBus, loopback=False),
    )
    system.dsl_name = str(cfg.get("dsl_name", "business"))
    control = cfg["control"]
    try:
        for name, link in (cfg.get("links") or {}).items():
            stream = system.bus.stream(name)
            if link["role"] == "send":
                stream.send_link = PipeLink(link["conn"])
            else:
                stream.recv_link = PipeLink(link["conn"])
                if link.get("from_proc"):
                    stream.mark_from = str(link["from_proc"])
        control.send("ready")
        while True:
            try:
                cmd = control.recv()
            except (EOFError, OSError):
                break
            if cmd == "shutdown":
                break
            if cmd == "step":
                system.pump()
                control.send("ok")
            elif cmd == "telemetry":
                tel = system.telemetry()
                tel["process"] = str(cfg["name"])
                control.send(tel)
    finally:
        system.bus.close()
        try:
            control.close()
        except OSError:
            pass

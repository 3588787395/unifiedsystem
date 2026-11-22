"""业务回测运行器：装配、逐帧推进、指标摘要、快照保存与恢复。

只依赖 Python 标准库；所有时间来自 BacktestClock，不使用墙钟或随机数。
"""

from __future__ import annotations

import argparse
import copy
import json

from config.business_graph import BUSINESS_DSL
from config.graph import compile_graph
from config.real_graph import (
    DEFAULT_END,
    DEFAULT_START,
    DEFAULT_SYMBOLS,
    build_real_dsl,
    default_tdx_dir,
)
from market.tdx import load_tdx_bars
from engine.bus import EventBus
from engine.core import Engine
from engine.envelope import event_from_dict, event_to_dict
from engine.store import StateStore
from engine.time_source import BacktestClock
from engine.trace import TraceRecorder
from sdk.timer_client import TimerClient, TimerControlBody

CLOCK_BODY = "clock.heartbeat"
CLOCK_KIND = "clock.tick"
CLOCK_INTERVAL = 1.2
CLOCK_SPAN = 120.0
DEFAULT_STEP = 1.2
DEFAULT_SEED = 7
# 真实回测：一个交易日占 20 个引擎帧（24.0 / 1.2），让整条流水线当日结算
REAL_DAY_INTERVAL = 24.0


class BacktestSystem:
    """回测装配结果：引擎、总线、存储、时钟与定时客户端。"""

    def __init__(self, compiled, bus, store, clock, engine, trace, timer_client, control):
        self.compiled = compiled
        self.bus = bus
        self.store = store
        self.clock = clock
        self.engine = engine
        self.trace = trace
        self.timer_client = timer_client
        self.control = control

    def body(self, body_id):
        return self.engine.body_table.get(body_id)

    def iterate(self, step=None) -> dict:
        if step is not None:
            self.clock.advance(step)
        return self.engine.iterate()

    @property
    def timer(self):
        return self.engine.timer


def register_system_timers(timer_client, bodies, clock, clock_span=CLOCK_SPAN) -> int:
    """按统一体声明注册定时，并为心跳时钟体补一条固定节拍。

    run.py 的 System 与本模块共用此函数，保证只有一套注册逻辑。
    """
    registered = 0
    has_clock = False
    for body in bodies:
        if body.id == CLOCK_BODY:
            has_clock = True
        regs = list(body.timer_registrations()) if hasattr(body, "timer_registrations") else []
        if not regs:
            for spec in getattr(body, "timer_specs", []) or []:
                regs.append(
                    {
                        "body_id": body.id,
                        "kind": spec.get("kind"),
                        "interval": spec.get("interval", 1.0),
                        "end_time": spec.get("end_time"),
                    }
                )
        for reg in regs:
            timer_client.register(
                reg["body_id"],
                reg["kind"],
                reg["interval"],
                reg.get("end_time"),
            )
            registered += 1
    if has_clock:
        timer_client.register(
            CLOCK_BODY, CLOCK_KIND, CLOCK_INTERVAL, float(clock.now()) + float(clock_span)
        )
        registered += 1
    return registered


def _clone_dsl(dsl, seed, csv_path=None):
    """深拷贝 DSL 并注入行情源 seed / CSV 路径，避免污染共享常量。"""
    data = copy.deepcopy(dsl)
    for node in data.get("bodies") or []:
        if str(node.get("id")) == "data.market_source":
            params = node.setdefault("params", {})
            params["seed"] = int(seed)
            if csv_path:
                params["csv_path"] = str(csv_path)
            else:
                params.pop("csv_path", None)
    return data


def build_system(dsl=BUSINESS_DSL, seed=DEFAULT_SEED, clock_step=DEFAULT_STEP,
                 clock=None, register_timers=True, csv_path=None,
                 clock_span=None) -> BacktestSystem:
    """编译业务图并装配引擎；可指定时钟（用于快照恢复）与 CSV 行情源。"""
    data = _clone_dsl(dsl, seed, csv_path=csv_path)
    compiled = compile_graph(data, expand=False, eliminate_pure=False)
    bus = EventBus()
    for spec in compiled.streams:
        bus.add_stream(spec)
    store = StateStore()
    trace = TraceRecorder(max_events=40000, max_frames=200, max_timers=200, max_calls=10)
    clock = clock if clock is not None else BacktestClock(0.0)
    client = TimerClient()
    control = TimerControlBody(client)
    engine = Engine(
        compiled.bodies + [control],
        bus,
        store,
        trace_sink=trace,
        clock=clock,
    )
    client.bind(engine.timer)
    if register_timers:
        register_system_timers(
            client,
            engine.body_table.values(),
            clock,
            clock_span=float(clock_span if clock_span is not None else CLOCK_SPAN),
        )
    system = BacktestSystem(compiled, bus, store, clock, engine, trace, client, control)
    system.clock_step = float(clock_step)
    return system


def _event_counts(system) -> dict:
    """按事件 kind 统计出现过的信封数量，确定性排序。"""
    counts: dict[str, int] = {}
    for record in system.trace.snapshot()["events"]:
        kind = str(record.get("kind") or "")
        counts[kind] = counts.get(kind, 0) + 1
    return {key: counts[key] for key in sorted(counts)}


def _pool_summary(body) -> dict:
    """池摘要裁剪为回测关注字段。"""
    if body is None or not hasattr(body, "pool_summary"):
        return {}
    summary = body.pool_summary()
    return {
        "count": int(summary.get("count", 0)),
        "capacity": int(summary.get("capacity", 0)),
        "fill": round(float(summary.get("fill", 0.0)), 4),
        "stage_counts": dict(summary.get("stage_counts") or {}),
        "throughput": dict(summary.get("throughput") or {}),
    }


def summarize(system, iterations=None) -> dict:
    """把系统状态压缩为回测报告。"""
    events = _event_counts(system)
    matcher = system.body("exec.matcher")
    ledger = system.body("position.book")
    perf = system.body("metrics.performance")
    calls = system.trace.snapshot()["calls"]
    bars = 0
    data_source = {}
    source = system.body("data.market_source")
    if source is not None and hasattr(source, "stats"):
        data_source = dict(source.stats())
        bars = int(data_source.get("bars", 0))
    else:
        bars = int(events.get("market.bar", 0))
    fills = int(matcher.stats().get("fills", 0)) if matcher is not None else 0
    equity_curve = []
    if perf is not None and hasattr(perf, "stats"):
        stats = perf.stats()
        metrics = {
            "equity": round(float(stats.get("equity", 0.0)), 6),
            "net_return": round(float(stats.get("net_return", 0.0)), 8),
            "max_drawdown": round(float(stats.get("max_drawdown", 0.0)), 8),
            "turnover": round(float(stats.get("turnover", 0.0)), 6),
            "points": int(stats.get("points", 0)),
        }
        equity_curve = [
            round(float(item), 4) for item in (perf.state.get("equity_curve") or [])
        ]
    else:
        metrics = {}
    pools = {
        "candidate": _pool_summary(system.body("pool.candidate")),
        "resident": _pool_summary(system.body("pool.resident")),
    }
    positions = {}
    if ledger is not None and hasattr(ledger, "stats"):
        ledger_stats = ledger.stats()
        positions = {
            "count": int(ledger_stats.get("positions", 0)),
            "cash": round(float(ledger_stats.get("cash", 0.0)), 6),
            "equity": round(float(ledger_stats.get("equity", 0.0)), 6),
            "realized": round(float(ledger_stats.get("realized", 0.0)), 6),
        }
    tail = []
    for record in system.trace.snapshot()["events"][-16:]:
        tail.append(
            {
                "seq": int(record.get("seq", 0)),
                "ts": round(float(record.get("ts", 0.0)), 4),
                "cat": str(record.get("cat", "")),
                "kind": str(record.get("kind", "")),
                "subject": str(record.get("subject", "")),
                "status": str(record.get("status", "")),
                "stream": record.get("stream"),
            }
        )
    return {
        "digest": system.store.digest(),
        "iterations": int(system.engine.iteration if iterations is None else iterations),
        "events": events,
        "bars": bars,
        "data_source": data_source,
        "fills": fills,
        "metrics": metrics,
        "equity_curve": equity_curve,
        "equity_dates": list(perf.state.get("curve_dates") or []) if perf is not None else [],
        "pools": pools,
        "positions": positions,
        "trace_tail": tail,
    }


def _run_frames(system, iterations, step) -> None:
    for _ in range(int(iterations)):
        system.iterate(step)


def run_backtest(iterations=120, seed=DEFAULT_SEED,
                 dsl=BUSINESS_DSL, clock_step=DEFAULT_STEP, csv_path=None,
                 clock_span=None) -> dict:
    """从零跑 iterations 帧并返回确定性回测报告。"""
    system = build_system(
        dsl=dsl,
        seed=seed,
        clock_step=clock_step,
        csv_path=csv_path,
        clock_span=clock_span,
    )
    _run_frames(system, iterations, clock_step)
    return summarize(system, iterations=iterations)


def run_real_backtest(tdx_dir=None, symbols=None, start=None, end=None,
                      fast=5, slow=20, min_spread=0.0, iterations=0,
                      notional=1000000.0, cash=1000000.0, clock_step=DEFAULT_STEP,
                      save_path=None, day_interval=None) -> dict:
    """用通达信本地日线跑双均线真实回测；帧数缺省=交易日数×每日帧数。"""
    tdx_dir = str(tdx_dir or default_tdx_dir())
    symbols = list(symbols or DEFAULT_SYMBOLS)
    start = str(start or DEFAULT_START)
    end = str(end or DEFAULT_END)
    probe = load_tdx_bars(tdx_dir, symbols, start, end)
    meta = probe["meta"]
    if meta["missing"]:
        raise ValueError(
            "通达信缺少日线文件: %s（目录 %s）" % (",".join(meta["missing"]), meta["tdx_dir"])
        )
    if not meta["days"]:
        raise ValueError("区间无交易日: %s..%s" % (start, end))
    day_interval = float(
        day_interval if day_interval is not None else REAL_DAY_INTERVAL
    )
    frames_per_day = max(1, int(round(day_interval / float(clock_step))))
    frames = int(iterations or meta["days"] * frames_per_day)
    if not iterations:
        # 最后一个交易日的 session 事件在收尾帧才发布，多跑一天让
        # 行情→…→净值 的整条流水线在跑完前结算，保证区间末日计入回测
        frames += frames_per_day
    dsl = build_real_dsl(
        tdx_dir=tdx_dir,
        symbols=symbols,
        start=start,
        end=end,
        fast=int(fast),
        slow=int(slow),
        min_spread=float(min_spread),
        notional=float(notional),
        cash=float(cash),
        loop_groups=False,
        day_interval=day_interval,
    )
    result = run_backtest(
        iterations=frames,
        dsl=dsl,
        clock_step=clock_step,
        clock_span=(frames + 2) * float(clock_step),
    )
    result["strategy"] = {
        "name": "dual_ma",
        "fast": int(fast),
        "slow": int(slow),
        "min_spread": float(min_spread),
        "notional": float(notional),
        "cash": float(cash),
    }
    result["frames_per_day"] = frames_per_day
    result["trading_days"] = int(meta["days"])
    result["data_source"] = dict(result.get("data_source") or meta)
    if save_path:
        with open(str(save_path), "w", encoding="utf-8") as handle:
            json.dump(result, handle, ensure_ascii=False, indent=2, sort_keys=True)
    return result


def snapshot_system(system) -> dict:
    """保存快照：状态字节、图版本、定时条目、时钟、事件序号与在途队列。"""
    queues = {}
    for name in system.bus.streams():
        pending = list(getattr(system.bus.stream(name), "_queue", []) or [])
        if pending:
            queues[name] = [event_to_dict(event) for event in pending]
    return {
        "version": system.engine.graph_version,
        "store": {
            body_id: system.store.get(body_id)
            for body_id in system.store.ids()
            if system.store.get(body_id) is not None
        },
        "timers": system.timer.entries(),
        "queues": queues,
        "now": float(system.clock.now()),
        "seq": int(system.engine.next_seq),
        "iteration": int(system.engine.iteration),
        "digest": system.store.digest(),
        "clock_step": float(getattr(system, "clock_step", DEFAULT_STEP)),
    }


def _apply_state(body, data) -> None:
    if data is None:
        return
    body.state = json.loads(bytes(data).decode("utf-8"))


def restore_system(snapshot, dsl=BUSINESS_DSL, seed=DEFAULT_SEED,
                   csv_path=None) -> BacktestSystem:
    """从快照重建系统并继续跑；先校验快照字节的 digest 与保存时一致。"""
    step = float(snapshot.get("clock_step", DEFAULT_STEP))
    clock = BacktestClock(float(snapshot["now"]))
    system = build_system(
        dsl=dsl, seed=seed, clock_step=step, clock=clock,
        register_timers=False, csv_path=csv_path,
    )
    store = snapshot.get("store") or {}
    for body_id, body in system.engine.body_table.items():
        if body_id in store:
            _apply_state(body, store[body_id])
    # 定时条目按 (next, seq) 顺序重建，next_ts 精确还原
    for entry in sorted(snapshot.get("timers") or [], key=lambda item: (item["next"], item["seq"])):
        next_ts = float(entry["next"])
        interval = float(entry["interval"])
        system.timer.register(
            entry["body"],
            entry["kind"],
            interval,
            entry.get("end_time"),
            now=next_ts - interval,
        )
    system.engine.iteration = int(snapshot.get("iteration", 0))
    system.engine.next_seq = int(snapshot.get("seq", 0))
    system.engine.graph_version = str(snapshot.get("version", "v1"))
    # 在途队列按原流重放，保证续跑时下一帧投递集合与中断前一致
    for stream_name, records in (snapshot.get("queues") or {}).items():
        for record in records:
            system.engine.submit(stream_name, event_from_dict(record))
    # 首帧校验：恢复并无损序列化后，digest 必须与保存时一致
    for body in system.engine.body_table.values():
        for part_id, data in body.snapshot_parts(body.state).items():
            system.store.put(part_id, data)
    if system.store.digest() != snapshot.get("digest"):
        raise ValueError(
            "快照恢复校验失败: %s != %s"
            % (system.store.digest(), snapshot.get("digest"))
        )
    return system


def check_restore(iterations=120, seed=DEFAULT_SEED, dsl=BUSINESS_DSL,
                  clock_step=DEFAULT_STEP, csv_path=None) -> dict:
    """G5：中途存快照 → 恢复 → 续跑，与不中断跑的 digest 比较。"""
    split = max(1, int(iterations) // 2)
    interrupted = build_system(
        dsl=dsl, seed=seed, clock_step=clock_step, csv_path=csv_path
    )
    _run_frames(interrupted, split, clock_step)
    snapshot = snapshot_system(interrupted)
    resumed = restore_system(snapshot, dsl=dsl, seed=seed, csv_path=csv_path)
    _run_frames(resumed, int(iterations) - split, clock_step)
    resumed_digest = resumed.store.digest()
    straight = run_backtest(
        iterations=iterations, seed=seed, dsl=dsl,
        clock_step=clock_step, csv_path=csv_path,
    )
    return {
        "ok": resumed_digest == straight["digest"],
        "iterations": int(iterations),
        "split": split,
        "resumed_digest": resumed_digest,
        "straight_digest": straight["digest"],
        "snapshot_digest": snapshot["digest"],
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="业务回测运行器")
    parser.add_argument("--data", choices=("synthetic", "tdx", "csv"), default="synthetic",
                        help="行情来源：synthetic 测试基线 / tdx 通达信本地日线 / csv 文件")
    parser.add_argument("--iterations", type=int, default=0,
                        help="迭代帧数；0 表示 synthetic 用 120、通达信按实际交易日")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED, help="合成行情种子，默认 7")
    parser.add_argument("--step", type=float, default=DEFAULT_STEP, help="每帧推进秒，默认 1.2")
    parser.add_argument("--restore-check", action="store_true", help="执行快照恢复一致性检查")
    parser.add_argument("--csv", default=None, help="行情 CSV 路径（等价 --data csv）")
    parser.add_argument("--tdx-dir", default=None, help="通达信 vipdoc 目录")
    parser.add_argument("--symbols", default=None, help="标的列表，逗号分隔，如 600000.SH,600036.SH")
    parser.add_argument("--start", default=None, help="开始日期 YYYY-MM-DD")
    parser.add_argument("--end", default=None, help="结束日期 YYYY-MM-DD")
    parser.add_argument("--fast", type=int, default=5, help="双均线快线周期，默认 5")
    parser.add_argument("--slow", type=int, default=20, help="双均线慢线周期，默认 20")
    parser.add_argument("--min-spread", type=float, default=0.0, help="金叉最小均线偏离，默认 0")
    parser.add_argument("--notional", type=float, default=1000000.0, help="满仓名义金额，默认 100 万")
    parser.add_argument("--cash", type=float, default=1000000.0, help="初始资金，默认 100 万")
    parser.add_argument("--save", default=None, help="把回测结果 JSON 保存到指定路径")
    args = parser.parse_args(argv)

    if args.restore_check:
        result = check_restore(
            args.iterations or 120, args.seed, BUSINESS_DSL, args.step, args.csv
        )
        print("[回测] 快照恢复检查 ok=%s 帧=%d 分割=%d" % (
            result["ok"], result["iterations"], result["split"],
        ))
        print("  快照 digest=%s" % result["snapshot_digest"])
        print("  恢复续跑 digest=%s" % result["resumed_digest"])
        print("  连续运行 digest=%s" % result["straight_digest"])
        return 0 if result["ok"] else 1

    if args.data == "tdx" or args.tdx_dir:
        symbols = [item.strip() for item in (args.symbols or "").split(",") if item.strip()]
        result = run_real_backtest(
            tdx_dir=args.tdx_dir,
            symbols=symbols or None,
            start=args.start,
            end=args.end,
            fast=args.fast,
            slow=args.slow,
            min_spread=args.min_spread,
            iterations=args.iterations,
            notional=args.notional,
            cash=args.cash,
            clock_step=args.step,
            save_path=args.save,
        )
        source = result.get("data_source") or {}
        metrics = result.get("metrics") or {}
        strategy = result.get("strategy") or {}
        print("[回测] 数据来源=%s（%s）" % (
            source.get("label", ""), source.get("tdx_dir", ""),
        ))
        print("  标的=%s" % "、".join(source.get("symbols") or []))
        print("  区间=%s .. %s 交易日=%d Bar=%d（缺失=%d）" % (
            source.get("start", ""), source.get("end", ""),
            int(source.get("days", 0)), int(result.get("bars", 0)),
            len(source.get("missing") or []),
        ))
        print("  策略=%s fast=%d slow=%d min_spread=%.4f 帧=%d 成交=%d" % (
            strategy.get("name", ""), int(strategy.get("fast", 0)),
            int(strategy.get("slow", 0)), float(strategy.get("min_spread", 0.0)),
            int(result.get("iterations", 0)), int(result.get("fills", 0)),
        ))
        print("  初始资金=%.2f 期末净值=%.2f 收益率=%.4f%% 最大回撤=%.4f%% 换手=%.4f 净值点=%d" % (
            float(strategy.get("cash", 0.0)),
            float(metrics.get("equity", 0.0)),
            float(metrics.get("net_return", 0.0)) * 100.0,
            float(metrics.get("max_drawdown", 0.0)) * 100.0,
            float(metrics.get("turnover", 0.0)),
            int(metrics.get("points", 0)),
        ))
        print("  持仓=%s" % json.dumps(result.get("positions") or {}, sort_keys=True, ensure_ascii=False))
        print("digest=%s" % result["digest"])
        if args.save:
            print("  结果已保存: %s" % args.save)
        return 0

    frames = args.iterations or 120
    result = run_backtest(frames, args.seed, BUSINESS_DSL, args.step, args.csv)
    metrics = result["metrics"]
    print("[回测] 帧=%d 种子=%d Bar=%d 成交=%d" % (
        result["iterations"], args.seed, result["bars"], result["fills"],
    ))
    print("[回测] 净值=%.6f 收益率=%.6f 最大回撤=%.6f 换手=%.6f 点数=%d" % (
        metrics.get("equity", 0.0),
        metrics.get("net_return", 0.0),
        metrics.get("max_drawdown", 0.0),
        metrics.get("turnover", 0.0),
        metrics.get("points", 0),
    ))
    for name in ("candidate", "resident"):
        pool = result["pools"].get(name) or {}
        print("[回测] 池 %s 实体=%d/%d 阶段=%s" % (
            name,
            pool.get("count", 0),
            pool.get("capacity", 0),
            json.dumps(pool.get("stage_counts") or {}, sort_keys=True, ensure_ascii=False),
        ))
    print("[回测] 事件 kind=%s" % json.dumps(result["events"], sort_keys=True, ensure_ascii=False))
    print("digest=%s" % result["digest"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

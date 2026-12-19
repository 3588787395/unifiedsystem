"""资源线 · 业务算子库（SDK 半外置，v9.0 §2）。

这里的每个函数都是 **OperatorResource 的 body**：小、确定、可测、无 IO 之外的副作用。
配置只通过 fnRef 引用它们（v9.0 §3.3 R1：配置只引用资源，不内联实现）。

签名固定（v21.0 R2）：fn(body, event, engine) -> (state, [out_event])
  - 只改自己的 state、只产出事件（效果 = StateUpdate + EventProduce）
  - 不调用其他统一体、不直接改别人的 state

阶段 1 的三个资源：
  sdk.source.tick_bars  定时源：TimerEvent 驱动，产出 BarEvent（合成行情，确定性）
  sdk.factor.ma20       纯算子：订阅 BarEvent，维护 20 根窗口，产出 FactorEvent
  sdk.sink.factor_file  纯汇：订阅 FactorEvent，落盘 + 计数

阶段 2 的池角色资源（ST2「2.3 signal_pool：内聚子体、生命周期、
PoolCommand/PoolEvent、折叠展开」；语义 S6/S7/S10/S13）：
  sdk.pool.signal       池复合统一体：内聚子体内聚持有条目，生命周期
                        候选→入池→停留→到期→离开，定时驱动到期
  sdk.pool.timed_delay  内聚子体内的延迟单元（PoolCommand 的 settle 通道：
                        命令不立刻改变池，要等下一条定时边界才生效）
  sdk.pool.drain        池的展开态汇（折叠↔展开行为等价的观测端，S10）

阶段 2 的延迟反馈环资源（ST2「2.3 delay_feedback：延迟统一体（覆盖：反馈环打断、
定时驱动出队）」；语义 S2/S5/S13；场景 SC4「信号→执行→绩效→延迟→信号，无死锁」）：
  sdk.factor.signal    信号源：自己的 TimerEvent → SignalEvent（S2：不到时无事件）
  sdk.exec.order       执行：SignalEvent → OrderEvent
  sdk.factor.perf      绩效：OrderEvent → PerformanceEvent
  sdk.delay.feedback   显式延迟统一体：PerformanceEvent 只进 state 延迟队列，不就地回吐；
                       自己的 TimerEvent 驱动出队 → FeedbackEvent。它**不返回
                       next_trigger、不参与续订**（S13：续订与发布由引擎唯一
                       定时器负责，E7/E8）；队列为空时定时器照常空转。
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable

from ..core.hash import canonical

BARS_STREAM = "market.bars"
FACTOR_STREAM = "factor.ma20"
POOL_COMMAND_STREAM = "pool.signals.commands"
POOL_STREAM = "pool.signals"
POOL_DRAIN_STREAM = "pool.signals.drain"
WINDOW = 20

# ---- 落点锚定（F5 修复）----
# 相对落点按**仓库根**解析，不按进程 CWD：否则 `cwd=v2` 时 "v2/artifacts/factor_ma20.jsonl"
# 会被拼成 `v2/v2/artifacts/factor_ma20.jsonl`（raw/22 实测的双前缀空文件）。
_REPO_ROOT = Path(__file__).resolve().parents[2]  # v2/resources/operators.py → 仓库根


def _anchor_out_path(path: str | Path) -> Path:
    """绝对路径原样返回；相对路径锚定到仓库根。"""
    probe = Path(path)
    return probe if probe.is_absolute() else (_REPO_ROOT / probe)

# ---- 延迟反馈环（ST2 delay_feedback / SC4）----
SIGNAL_STREAM = "factor.signal"
ORDER_STREAM = "exec.order"
PERF_STREAM = "factor.perf"
FEEDBACK_STREAM = "feedback.signal"
# 阶段名与 ST2 L186「信号→执行→绩效→延迟→信号」逐字对应
PHASE_SIGNAL = "信号"
PHASE_EXEC = "执行"
PHASE_PERF = "绩效"
PHASE_DELAY = "延迟"
PHASES: tuple[str, ...] = (PHASE_SIGNAL, PHASE_EXEC, PHASE_PERF, PHASE_DELAY)

# 池生命周期（ST2 L185 SC3）：阶段名一一对应文档里的五个词，顺序即状态机顺序
STAGE_CANDIDATE = "候选"
STAGE_POOLED = "入池"
STAGE_STAY = "停留"
STAGE_EXPIRED = "到期"
STAGE_LEFT = "离开"
STAGES: tuple[str, ...] = (STAGE_CANDIDATE, STAGE_POOLED, STAGE_STAY, STAGE_EXPIRED, STAGE_LEFT)
# 离开原因：到期（正常） / 降合（解耦成两条命令，S10）
LEAVE_EXPIRED = "expired"
LEAVE_RAISED = "raised"

# ---- 物化器（ST2 materializer：delta→snapshot、快照重放、无 UI 可跑）----
DELTA_STREAM = "entity.deltas"
ENTITY_SNAPSHOT_STREAM = "entity.snapshots"
# delta 的三种 op：改余额/数量（upsert）、只改标签（touch）、删实体（remove）
DELTA_OPS: tuple[str, ...] = ("upsert", "touch", "remove")
# 物化器 state 的固定键集合（形状是常量：快照恢复后字节比对才不会因为键集合不同而假失败）
STATE_KEYS: tuple[str, ...] = ("store", "applied", "emitted", "skipped", "last_seq")

# ------------------------------------------------------------------ 定时源
def make_tick_source(base: float = 100.0, drift: float = 0.35, wave: float = 2.4, symbol: str = "SH000001") -> Callable[..., Any]:
    """价格序列是纯函数：p(n) = base + drift*n + wave*sin(n/3)。

    不依赖时钟、不依赖随机数 → 同一个 n 永远同一个价 → 回放/重放字节一致。
    """

    def price(n: int) -> float:
        import math

        return round(base + drift * n + wave * math.sin(n / 3.0), 6)

    def fn(body: Any, event: dict[str, Any], engine: Any) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        state = getattr(body, "state", None)
        if not isinstance(state, dict):
            state = {"cursor": 0, "emitted": 0, "skipped": 0}
        if event.get("kind") == "TimerEvent":
            # 只响应自己的定时器：总线上所有统一体的 TimerEvent 都会到达订阅者，
            # 由统一体在 fn 内判断（v0.7 §3.7 激活与计算分离：激活≠计算）
            owner = event.get("payload", {}).get("body_id")
            if owner != body.id:
                state["skipped"] = int(state.get("skipped", 0)) + 1
                return state, []
            n = int(state.get("cursor", 0))
            state["cursor"] = n + 1
            state["emitted"] = int(state.get("emitted", 0)) + 1
            bar = {"symbol": symbol, "seq": n, "price": price(n), "ts": n * 1000}
            return state, [{"stream": BARS_STREAM, "kind": "BarEvent", "payload": bar}]
        return state, []

    return fn


# ------------------------------------------------------------------ 算子
def make_ma20() -> Callable[..., Any]:
    """窗口长度固定 20：不满不产出（激活 ≠ 计算，v0.7 F-OP-25）。"""

    def fn(body: Any, event: dict[str, Any], engine: Any) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        state = getattr(body, "state", None)
        if not isinstance(state, dict):
            state = {"window": [], "last": None, "count": 0}
        if event.get("kind") != "BarEvent":
            return state, []
        payload = event.get("payload", {})
        window = list(state.get("window", []))
        window.append(float(payload.get("price", 0.0)))
        if len(window) > WINDOW:
            window = window[-WINDOW:]
        state["window"] = window
        state["count"] = int(state.get("count", 0)) + 1
        if len(window) < WINDOW:
            return state, []  # 窗口未满：激活了，但不算
        ma = round(sum(window) / WINDOW, 6)
        state["last"] = ma
        return state, [
            {
                "stream": FACTOR_STREAM,
                "kind": "FactorEvent",
                "payload": {"symbol": payload.get("symbol"), "seq": payload.get("seq"), "ma20": ma, "fill": len(window)},
            }
        ]

    return fn


# ------------------------------------------------------------------ 汇
def make_factor_sink(out_path: str | Path) -> Callable[..., Any]:
    """纯汇：订阅即消费，落盘用确定性 JSONL（回放比对字节一致）。"""
    target = Path(out_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("", encoding="utf-8")

    def fn(body: Any, event: dict[str, Any], engine: Any) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        state = getattr(body, "state", None)
        if not isinstance(state, dict):
            state = {"written": 0, "last": None}
        if event.get("kind") != "FactorEvent":
            return state, []
        payload = event.get("payload", {})
        rec = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        with target.open("a", encoding="utf-8") as handle:
            handle.write(rec + "\n")
        state["written"] = int(state.get("written", 0)) + 1
        state["last"] = payload
        return state, []

    return fn


# ------------------------------------------------------------------ 池角色（S6/S7/S10）
def make_pool(capacity: int = 4, stay: int = 3) -> Callable[..., Any]:
    """池角色复合统一体：内聚子体 + 生命周期 + PoolCommand/PoolEvent + 定时驱动到期。

    依据：
      ST2 L160 / SC3 L185：signal_pool 覆盖「内聚子体、生命周期、PoolCommand/PoolEvent、
        折叠展开」；场景「池生命周期：候选→入池→停留→到期→离开」。
      S6「内聚子体：复合统一体内部直接访问」：延迟单元与汇都在本统一体的 `children` 里，
        由**同一个 fn** 直接读写它们的 state —— 不经过事件流，引擎不认识它们、
        不给它们投递、不替它们排定时。
      S7「池角色：生命周期+PoolCommand+PoolEvent+定时」：四要素各有真实通道 ——
        生命周期 = 每条目的 `stage`；PoolCommand = `pool.signals.commands` 上的 Command 信封；
        PoolEvent = 本 fn 产出的池事件；定时 = 本体的 `expire_scan` 定时器
        （命令的延迟生效由内聚延迟单元在同一个定时边界上放行）。
      S10「折叠/展开：内聚↔解耦语义等价」：同一输入下两种模式产出的 (kind, payload)
        逐字节一致。展开态不是第二套逻辑 —— 降合 raise 把池里的条目变成经延迟单元
        排队的 insert_item / evict_item 命令，命令与到期走**同一段**
        apply_commands / lifecycle，池里只有一条离开路径。
      S13「唯一定时器：先续订再发布」：本 fn 只消费 TimerEvent，从不返回 next_trigger。

    时钟：本体的 `tick` 是整数拍，只在自己的 TimerEvent 上 +1（别人的 TimerEvent 只登记
    skipped）。延迟单元的 `due` 也用同一个整数拍表示，避免浮点触发时刻混进业务状态，
    保证「同输入重放 → 字节一致」（S8）。

    签名固定（v21.0 R2）：fn(body, event, engine) -> (state, [out_event])。
    """
    cap = max(1, int(capacity))
    life = max(1, int(stay))
    delay_key = "pool.command.feed.state"
    drain_key = "pool.drain.state"
    # 内聚版直接持有这两个内核的实例；解耦版的 make_timed_delay / make_drain 用的是同一类（S10）
    _delay = _DelayKernel(cap, 1)
    _drain = _DrainKernel()

    def blank() -> dict[str, Any]:
        return {
            "tick": 0,
            "items": [],
            "candidates": [],
            "pending": [],
            "raise_queue": [],
            "stage_ct": {s: 0 for s in STAGES},
            "commands": [],
            "events": [],
            "settles": 0,
            "skipped": 0,
            "relayed": 0,
            # 内聚子体的 state：由本 fn 直接持有与读写（S6）
            "children": {delay_key: _delay.blank(), drain_key: _drain.blank()},
        }

    def ev(**payload: Any) -> dict[str, Any]:
        return {"stream": POOL_STREAM, "kind": "PoolEvent", "payload": payload}

    def snapshot(pool: dict[str, Any], t: int) -> list[dict[str, Any]]:
        """内聚汇：走与解耦版 pool.drain 同一个内核（S10 比对基准一致）。"""
        return [_drain.snapshot(pool["items"], pool["children"][drain_key], t, cap)]

    def lifecycle(pool: dict[str, Any]) -> list[dict[str, Any]]:
        """候选→入池→停留→到期→离开（SC3）。只在定时边界调用。

        激活 ≠ 计算（v0.7 F-OP-25）：入池与到期都发生在时钟上，不在事件到达那一刻。
        每个阶段转移恰好一条 PoolEvent，payload.stage 就是转移后的阶段。
        """
        out: list[dict[str, Any]] = []
        t = int(pool["tick"])
        candidates = pool["candidates"]
        items = pool["items"]
        # 1) 候选 → 入池（池满则留在候选区等下一拍：不丢弃、不超容量）
        #    pool["fresh_upto"] = 本拍 settle 新放行的条目数；这些候选要留到下一边界入池，
        #    所以本拍只能处理**它之前**就已经在候选区的那些（下标 < fresh_upto）。
        fresh_upto = int(pool.pop("fresh_upto", len(candidates)))
        while fresh_upto > 0 and len(items) < cap:
            fresh_upto -= 1
            raw = candidates.pop(0)
            born = t + int(raw.get("aging", 0))
            item = {"key": str(raw.get("key", "")), "score": int(raw.get("score", 0)), "stage": STAGE_POOLED, "born": born}
            items.append(item)
            pool["stage_ct"][STAGE_POOLED] += 1
            out.append(ev(op="enter", key=item["key"], score=item["score"], stage=item["stage"], tick=t))
        # 2) 入池 → 停留（在池里活过一拍）
        for item in items:
            if item["stage"] == STAGE_POOLED and t - int(item["born"]) >= 1:
                item["stage"] = STAGE_STAY
                pool["stage_ct"][STAGE_STAY] += 1
                out.append(ev(op="stay", key=item["key"], score=item["score"], stage=item["stage"], tick=t, born=int(item["born"])))
        # 3) 停留 → 到期：自然停留满 stay 拍，或收到经延迟单元放行的 evict 请求
        leaving: list[dict[str, Any]] = []
        for item in items:
            if item["stage"] != STAGE_STAY:
                continue
            natural = t - int(item["born"]) >= life
            if natural:
                item["stage"] = STAGE_EXPIRED
                pool["stage_ct"][STAGE_EXPIRED] += 1
                item["leave_reason"] = LEAVE_EXPIRED
                out.append(ev(op="expire", key=item["key"], score=item["score"], stage=item["stage"], tick=t, born=int(item["born"])))
                leaving.append(item)
        # 4) 到期 → 离开（同一次扫描里离开，不留已完成物）
        for item in leaving:
            item["stage"] = STAGE_LEFT
            pool["stage_ct"][STAGE_LEFT] += 1
            out.append(ev(op="leave", key=item["key"], score=item["score"], stage=item["stage"], tick=t, born=int(item["born"]), reason=str(item.get("leave_reason", LEAVE_EXPIRED))))
        pool["items"] = [i for i in items if i["stage"] != STAGE_LEFT]
        return out

    def apply_commands(pool: dict[str, Any], t: int) -> list[dict[str, Any]]:
        """命令 → 效果。命令只能改 candidates 或给条目登记 evict 请求，不能直接踢 items。"""
        out: list[dict[str, Any]] = []
        pending, pool["pending"] = pool["pending"], []
        for cmd in pending:
            op = str(cmd.get("op", ""))
            key = str(cmd.get("key", ""))
            if op == "insert_item":
                pool["candidates"].append({"key": key, "score": int(cmd.get("score", 0)), "lift": bool(cmd.get("lift"))})
                pool["stage_ct"][STAGE_CANDIDATE] += 1
                out.append(ev(op="candidate", key=key, stage=STAGE_CANDIDATE, tick=t, lifted=bool(cmd.get("lift"))))
            elif op == "reenter_item":
                # 升降对：条目短途重入（抬升/回填）。它照常走候选→入池→停留→到期→离开，
                # 只是把 born 往后挪 stay 拍，于是它能被展开态观察到、又不会永远占据容量。
                pool["candidates"].append({"key": key, "score": int(cmd.get("score", 0)), "lift": True, "aging": int(cmd.get("aging", 0))})
                pool["stage_ct"][STAGE_CANDIDATE] += 1
                out.append(ev(op="candidate", key=key, stage=STAGE_CANDIDATE, tick=t, lifted=True))
            elif op == "evict_item":
                # 降合的单条命令形式：把条目送出池。仍然只经 lifecycle 的到期/离开两步，
                # 不在这里直接删 items —— 所以「命令离开」与「到期离开」走同一段代码。
                item = next((i for i in pool["items"] if i["key"] == key), None)
                if item is None:
                    continue
                item["born"] = min(int(item["born"]), t - life)
                out.append(ev(op="evict_request", key=key, stage=str(item["stage"]), tick=t, requested_by=str(cmd.get("by", "command"))))
            elif op == "raise_pool":
                raised = [dict(i) for i in pool["items"]]
                pool["items"] = []
                pool["raise_queue"].extend({"key": i["key"], "score": int(i["score"])} for i in raised)
                out.append(ev(op="raise", tick=t, raised=len(raised)))
        return out

    def settle(pool: dict[str, Any], t: int) -> list[dict[str, Any]]:
        """定时边界上的 settle：延迟单元到期 → 效果（显式延迟，K4）。

        settle 命令与降合 raise 排出的 insert/evict 对都只在这里生效 ——
        「命令不立刻改变池」是池角色的反馈环打断点。
        """
        delay = pool["children"][delay_key]
        # 走与解耦版 pool.command.feed 同一个内核：到期放行 + 队列状态一致（S10）
        before = len(pool["candidates"])
        due = _delay.release(delay, t)
        # 到期命令先进 pending，再交给 apply_commands —— 名字必须在 key 为空时也可读
        pool["pending"].extend({"op": d["op"], "key": d.get("key", ""), "score": d.get("score", 0), "by": d.get("by", "")} for d in due)
        while pool["raise_queue"]:
            head = pool["raise_queue"].pop(0)
            pool["pending"].append({"op": "reenter_item", "key": head["key"], "score": head["score"], "lift": True, "aging": 0})
            delay["accepted"] = int(delay.get("accepted", 0)) + 1
            pool["relayed"] = int(pool.get("relayed", 0)) + 1
        # settle 边界只放行命令，**不**在同一拍里推进 lifecycle：
        # 否则命令产生的候选会被本拍立刻收进池，「候选」这一阶段就不存在了（SC3 五个阶段都要看得见）。
        # fresh_upto 把「本拍新产生的候选」划出来，交给下一次 lifecycle 处理。
        out = apply_commands(pool, t)
        # fresh_upto = 放行**前**就已在候选区的条数：本拍 lifecycle 只处理这一段，
        # 本拍新放行的候选留到下一边界（SC3 五阶段都可观测）
        pool["fresh_upto"] = before
        return out

    def fn(body: Any, event: dict[str, Any], engine: Any) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        state = getattr(body, "state", None)
        if not isinstance(state, dict) or "stage_ct" not in state:
            state = blank()
        kind = event.get("kind")
        payload = event.get("payload") or {}
        tick = int(state["tick"])
        out: list[dict[str, Any]] = []

        if kind == "PoolCommand":
            state["commands"].append({"op": str(payload.get("op", "")), "key": str(payload.get("key", "")), "settle": bool(payload.get("settle"))})
            if payload.get("settle"):
                delay = state["children"][delay_key]
                _delay.step(delay, {"op": str(payload.get("op", "")), "key": str(payload.get("key", "")), "score": int(payload.get("score", 0)), "by": "command"}, tick)
            else:
                state["pending"].append(dict(payload))
                out.extend(apply_commands(state, tick))
        elif kind == "TimerEvent":
            if payload.get("body_id") != body.id:
                state["skipped"] = int(state.get("skipped", 0)) + 1
                return state, []  # 别人的 TimerEvent：激活了，但不算
            state["tick"] = tick = tick + 1
            if payload.get("kind") == "settle":
                state["settles"] = int(state.get("settles", 0)) + 1
                out.extend(settle(state, tick))
            else:
                # 内聚版的唯一节律来源是 expire_scan，它必须在同一次扫描里做两件事（S13）：
                #   1) 先按 due 放行到期的延迟条目（否则延迟队列永远不放行 —— K4 的打断点失效）
                #   2) 再推进 lifecycle（SC3 五阶段）
                # 顺序不能反：本拍放行的命令产生的候选，留到**下一次**边界才入池，
                # 这样「候选」阶段始终可被观测到（第一轮修过的时序约束）。
                out.extend(settle(state, tick))
                out.extend(lifecycle(state))
        elif kind == "BarEvent":
            # 行情到达只登记候选；入池等下一条定时边界
            key = str(payload.get("symbol", "?"))
            state["candidates"].append({"key": key, "score": int(float(payload.get("price", 0.0)) * 100)})
            state["stage_ct"][STAGE_CANDIDATE] += 1
            out.append(ev(op="candidate", key=key, stage=STAGE_CANDIDATE, tick=tick, lifted=False))
        else:
            return state, []

        if out:
            out.extend(snapshot(state, tick))
            state["events"].extend({"op": e["payload"].get("op"), "key": e["payload"].get("key")} for e in out if e["kind"] == "PoolEvent")
        return state, out

    return fn


# ------------------------------------------------------------------ 池的子体（可独立运行）
# 内聚版（signal_pool）与解耦版（提升为顶层统一体）走的是**同一份内核**：
# 下面两个 make_* 把内核包装成独立的 fn，内聚版则由 make_pool 在 children 里直接调用内核。
# 因此「折叠↔展开等价」不是靠两套代码碰巧一致，而是同一段代码的两个调用点（S10）。
class _DelayKernel:
    """延迟单元内核：PoolCommand 入队（due = tick + lag），定时边界放行到期命令。"""

    def __init__(self, cap: int, lag: int) -> None:
        self.cap = max(1, int(cap))
        self.lag = max(1, int(lag))

    def blank(self) -> dict[str, Any]:
        return {"queued": [], "accepted": 0, "released": 0}

    def step(self, delay: dict[str, Any], cmd: dict[str, Any], tick: int) -> None:
        queued = delay.setdefault("queued", [])
        if len(queued) >= self.cap:
            delay["overflow"] = int(delay.get("overflow", 0)) + 1
            return
        queued.append({"op": str(cmd.get("op", "")), "key": str(cmd.get("key", "")), "score": int(cmd.get("score", 0)), "due": int(tick) + self.lag, "by": str(cmd.get("by", "command"))})
        delay["accepted"] = int(delay.get("accepted", 0)) + 1

    def release(self, delay: dict[str, Any], tick: int) -> list[dict[str, Any]]:
        queued = delay.setdefault("queued", [])
        due = [d for d in queued if int(d["due"]) <= tick]
        delay["queued"] = [d for d in queued if int(d["due"]) > tick]
        delay["released"] = int(delay.get("released", 0)) + len(due)
        return due


class _DrainKernel:
    """汇内核：把池事件收成计数，产出展开态快照（S10 的观测基准）。"""

    def blank(self) -> dict[str, Any]:
        return {"snapshots": 0}

    def snapshot(self, items: list[dict[str, Any]], drain: dict[str, Any], t: int, cap: int) -> dict[str, Any]:
        drain["snapshots"] = int(drain.get("snapshots", 0)) + 1
        return {
            "stream": POOL_DRAIN_STREAM,
            "kind": "PoolEvent",
            "payload": {"op": "snapshot", "tick": t, "size": len(items), "capacity": cap, "keys": [i["key"] for i in items], "stages": [i["stage"] for i in items]},
        }

    def panel(self, items: list[dict[str, Any]], drain: dict[str, Any], cap: int) -> tuple[dict[str, Any], dict[str, Any]]:
        """视图面板（不推进 snapshots 计数）：与 snapshot 同一份口径的只读摘要。

        仪表盘是**旁路消费者**：它读池的投影不会改变池侧任何计数，
        否则「删视图 / 装视图」会让 drain 的 snapshots 计数分叉，
        L357「差异只在是否编译进视图统一体」就不成立。
        """
        payload = {"size": len(items), "capacity": cap, "keys": [i["key"] for i in items], "stages": [i["stage"] for i in items]}
        return payload, dict(drain)


def make_timed_delay(capacity: int = 4, settle: int = 1) -> Callable[..., Any]:
    """延迟单元独立成形（展开态用）：只做「命令入队 → 定时边界放行 → 产出命令」。

    它**不持有池**；内聚版里同一套内核由 make_pool 直接调用。
    """
    kernel = _DelayKernel(capacity, settle)

    def fn(body: Any, event: dict[str, Any], engine: Any) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        state = getattr(body, "state", None)
        if not isinstance(state, dict) or "queued" not in state:
            state = kernel.blank()
            state["tick"] = 0
            state["skipped"] = 0
        kind = event.get("kind")
        payload = event.get("payload") or {}
        if kind == "PoolCommand":
            kernel.step(state, payload, int(state["tick"]))
            return state, []
        if kind != "TimerEvent":
            return state, []
        if payload.get("body_id") != body.id:
            state["skipped"] = int(state.get("skipped", 0)) + 1
            return state, []
        state["tick"] = int(state["tick"]) + 1
        out: list[dict[str, Any]] = []
        for cmd in kernel.release(state, int(state["tick"])):
            out.append({"stream": POOL_COMMAND_STREAM, "kind": "PoolCommand", "payload": {"op": cmd["op"], "key": cmd["key"], "score": cmd["score"], "settle": False, "by": cmd.get("by", "")}})
        return state, out

    return fn


def make_drain(capacity: int = 4) -> Callable[..., Any]:
    """汇独立成形（展开态用）：订阅 PoolEvent，收成计数，产出展开态快照。它**不持有池**。"""
    cap = max(1, int(capacity))
    kernel = _DrainKernel()

    def fn(body: Any, event: dict[str, Any], engine: Any) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        state = getattr(body, "state", None)
        if not isinstance(state, dict) or "snapshots" not in state:
            state = kernel.blank()
            state["items"] = []
            state["stage_ct"] = {s: 0 for s in STAGES}
        payload = event.get("payload") or {}
        if event.get("kind") == "PoolEvent":
            op = payload.get("op")
            stage = payload.get("stage")
            if stage in state["stage_ct"]:
                state["stage_ct"][stage] = int(state["stage_ct"][stage]) + 1
            if op == "enter":
                state["items"].append({"key": payload.get("key"), "stage": stage})
            elif op == "stay":
                for item in state["items"]:
                    if item["key"] == payload.get("key"):
                        item["stage"] = stage
            elif op == "leave":
                state["items"] = [i for i in state["items"] if i["key"] != payload.get("key")]
        return state, [kernel.snapshot(state["items"], state, int(payload.get("tick", 0) or state["snapshots"]), cap)]

    return fn



# ------------------------------------------------------------------ 延迟反馈环（S2/S5/S13 · SC4）
def make_signal_source(angle: float = 0.9, gain: float = 0.5, arm_at: int = 2) -> Callable[..., Any]:
    """信号源：自己的 TimerEvent 到了才产出一条 SignalEvent（S2：不到时无事件）。

    闭环：产出的信号里带 `closed_from` —— 凡由 FeedbackEvent（延迟回吐）触发的信号，
    信号源把它标成「闭环信号」，执行端据此走**负反馈**（反向下单并把增益打折）。
    这样「信号→执行→绩效→延迟→信号」的环会衰减收敛，而不会正反馈发散（不死锁）。

    价格与信号都由整数拍纯函数算出，不依赖时钟与随机数 → 重放字节一致。
    """

    ang = float(angle)
    loop_gain = float(gain)
    arm = max(0, int(arm_at))

    def fn(body: Any, event: dict[str, Any], engine: Any) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        state = getattr(body, "state", None)
        if not isinstance(state, dict):
            state = {"tick": 0, "emitted": 0, "skipped": 0, "closed": 0, "last_signal": 0.0, "pending_feedback": []}
        kind = event.get("kind")
        payload = event.get("payload") or {}

        if kind == "FeedbackEvent":
            # 延迟回吐到达：只登记，不立刻产出 —— 出队/产出都在自己的定时节律上（S2）
            state["pending_feedback"] = list(state.get("pending_feedback", [])) + [dict(payload)]
            state["closed"] = int(state.get("closed", 0)) + 1
            return state, []

        if kind != "TimerEvent":
            return state, []
        if payload.get("body_id") != body.id:
            state["skipped"] = int(state.get("skipped", 0)) + 1
            return state, []  # 别人的 TimerEvent：激活了，但不算（激活 ≠ 计算）

        import math

        n = int(state.get("tick", 0))
        state["tick"] = n + 1
        if n < arm:
            return state, []  # 未到发射拍：定时器照常续订，但一条事件都不产（S2）

        feedback = state.get("pending_feedback") or []
        state["pending_feedback"] = []
        closed_from = [int(f.get("perf_id", -1)) for f in feedback]
        # 开环信号 + 闭环反馈项。负反馈：用反馈绩效的**归一化比例**作阻尼，
        # 而不是把绩效原值相加 —— 绩效本身与仓位成正比，原值相加会让环自行放大。
        base = math.sin(ang * n)
        state["last_base"] = round(base, 6)
        value = base
        if feedback:
            perf_ratio = math.fsum(float(f.get("perf_ratio", 0.0)) for f in feedback)
            value = base * (1.0 - loop_gain) + loop_gain * (base - perf_ratio)
        value = round(max(-1.0, min(1.0, value)), 6)
        symbol = str(body.definition.get("contract", {}).get("fnRef", "")) if hasattr(body, "definition") else ""
        seq = int(state.get("emitted", 0))
        state["emitted"] = seq + 1
        state["last_signal"] = value
        return state, [
            {
                "stream": SIGNAL_STREAM,
                "kind": "SignalEvent",
                "payload": {
                    "signal_id": f"sig-{n}",
                    "tick": n,
                    "phase": PHASE_SIGNAL,
                    "value": value,
                    "base": round(base, 6),
                    "closed_from": closed_from,
                    "loop": bool(closed_from),
                    "symbol": symbol,
                },
            }
        ]

    return fn


def make_exec() -> Callable[..., Any]:
    """执行：SignalEvent → OrderEvent。闭环信号反向下单（负反馈），开环信号顺势下单。"""

    def fn(body: Any, event: dict[str, Any], engine: Any) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        state = getattr(body, "state", None)
        if not isinstance(state, dict):
            state = {"orders": 0, "skipped": 0, "position": 0.0}
        if event.get("kind") != "SignalEvent":
            state["skipped"] = int(state.get("skipped", 0)) + 1
            return state, []
        payload = event.get("payload") or {}
        value = float(payload.get("value", 0.0))
        side = -1 if bool(payload.get("loop")) else 1
        qty = round(value * side * 10.0, 6)
        if qty == 0.0:
            # 零仓位不下单：避免「零单 → 零绩效 → 零反馈」的伪环被当成真实反馈
            return state, []
        seq = int(state.get("orders", 0))
        state["orders"] = seq + 1
        state["position"] = round(float(state.get("position", 0.0)) + qty, 6)
        return state, [
            {
                "stream": ORDER_STREAM,
                "kind": "OrderEvent",
                "payload": {
                    "order_id": f"ord-{seq}",
                    "signal_id": payload.get("signal_id"),
                    "phase": PHASE_EXEC,
                    "side": "buy" if qty > 0 else "sell",
                    "qty": qty,
                    "position": state["position"],
                    "loop": bool(payload.get("loop")),
                },
            }
        ]

    return fn


def make_perf() -> Callable[..., Any]:
    """绩效：OrderEvent → PerformanceEvent。绩效只由成交价与持仓决定（纯函数，确定性）。"""

    def fn(body: Any, event: dict[str, Any], engine: Any) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        state = getattr(body, "state", None)
        if not isinstance(state, dict):
            state = {"perf_id": 0, "cum": 0.0, "skipped": 0, "last": None}
        if event.get("kind") not in ("OrderEvent", "FactorEvent"):
            state["skipped"] = int(state.get("skipped", 0)) + 1
            return state, []
        if event.get("kind") == "FactorEvent":
            return state, []
        payload = event.get("payload") or {}
        qty = float(payload.get("qty", 0.0))
        # 绩效 = 本单对组合的边际贡献（漂移 0.35/拍），确定性：同输入同输出
        perf = round(qty * 0.35, 6)
        # perf_ratio：归一化绩效（perf / |qty| 的参考尺度），供反馈环当阻尼用 ——
        # 绝对值随仓位缩放，比例不随仓位缩放，环才不会自激发散。
        perf_ratio = round(perf / (abs(qty) * 3.5) if qty else 0.0, 6)
        seq = int(state.get("perf_id", 0))
        state["perf_id"] = seq + 1
        state["cum"] = round(float(state.get("cum", 0.0)) + perf, 6)
        state["last"] = perf
        return state, [
            {
                "stream": PERF_STREAM,
                "kind": "PerformanceEvent",
                "payload": {
                    "perf_id": seq,
                    "order_id": payload.get("order_id"),
                    "phase": PHASE_PERF,
                    "perf": perf,
                    "perf_ratio": perf_ratio,
                    "cum": state["cum"],
                    "loop": bool(payload.get("loop")),
                },
            }
        ]

    return fn


def make_delay(delay: int = 2, capacity: int = 8) -> Callable[..., Any]:
    """显式延迟统一体（ST2 2.3 delay_feedback；S5 反馈环打断；S2 定时驱动出队）。

    为什么需要它（S5 / R9 / 约束总表 U11）：执行端若直接订阅绩效流，绩效又派生自执行端的
    产出，就形成「双向订阅」的无延迟环 —— 同一次投递里上下游互相触发，栈会一直不空。
    延迟统一体把环**在结构上**打断：绩效只进 `state.delay_queue`（入队），回吐只发生在
    **本统一体自己的定时器边界**（出队），两个方向上物理上不在同一次事件投递里。

    定时器语义（S13 / E7 / E8 / U6）：
      - 定时器的续订与 TimerEvent 发布全部由引擎唯一定时器负责，本 fn **从不返回
        next_trigger**，也不读写引擎的定时器堆 —— 统一体不参与续订。
      - fn 只做两件事：入队（收到绩效）与出队（收到自己的 TimerEvent）。
      - 队列为空时定时器照常空转，不产出任何事件（S2「不到时无事件」的另一面）。

    不死锁（SC4）的三条结构保证：
      1. 环上有一条显式延迟边（本统一体），下游不会在同一个批次里被上游反复激活；
      2. 出队只在定时边界发生，事件不会在同一次投递里无限回流；
      3. 队列容量有上界（背压 block），拥塞时只反压、不丢弃、不等待。
    """

    lag = max(1, int(delay))
    cap = max(1, int(capacity))

    def fn(body: Any, event: dict[str, Any], engine: Any) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        state = getattr(body, "state", None)
        if not isinstance(state, dict):
            state = {"tick": 0, "delay_queue": [], "enqueued": 0, "dequeued": 0, "skipped": 0, "max_depth": 0, "overflow": 0}
        kind = event.get("kind")
        payload = event.get("payload") or {}

        if kind == "PerformanceEvent":
            # 入队：不就地回吐，也不调用别人（U4：fn 只改自己的 state、只产出事件）
            queue = list(state.get("delay_queue", []))
            if len(queue) >= cap:
                # 容量上界：不丢弃、不阻塞引擎 —— 记录溢出，由背压信号在流层反压上游（S9）
                state["overflow"] = int(state.get("overflow", 0)) + 1
                return state, []
            tick = int(state.get("tick", 0))
            queue.append({"perf_id": payload.get("perf_id"), "perf": float(payload.get("perf", 0.0)), "perf_ratio": float(payload.get("perf_ratio", 0.0)), "due": tick + lag, "loop": bool(payload.get("loop"))})
            state["delay_queue"] = queue
            state["enqueued"] = int(state.get("enqueued", 0)) + 1
            state["max_depth"] = max(int(state.get("max_depth", 0)), len(queue))
            return state, []

        if kind != "TimerEvent":
            return state, []
        if payload.get("body_id") != body.id:
            state["skipped"] = int(state.get("skipped", 0)) + 1
            return state, []  # 别人的 TimerEvent：激活了，但不算

        # 出队：定时边界上放行所有 due <= tick 的绩效（S2：到时才出队）
        tick = int(state.get("tick", 0)) + 1
        state["tick"] = tick
        queue = list(state.get("delay_queue", []))
        due = [item for item in queue if int(item.get("due", 0)) <= tick]
        if not due:
            return state, []  # 队列空 / 未到时：定时器空转，零事件
        state["delay_queue"] = [item for item in queue if int(item.get("due", 0)) > tick]
        state["dequeued"] = int(state.get("dequeued", 0)) + len(due)
        out: list[dict[str, Any]] = []
        for item in due:
            out.append(
                {
                    "stream": FEEDBACK_STREAM,
                    "kind": "FeedbackEvent",
                    "payload": {
                        "perf_id": item.get("perf_id"),
                        "perf": item.get("perf"),
                        "perf_ratio": item.get("perf_ratio"),
                        "phase": PHASE_DELAY,
                        "released_tick": tick,
                        "queued_at": int(item.get("due", 0)) - lag,
                        "lag": lag,
                    },
                }
            )
        return state, out

    return fn


# ------------------------------------------------------------------ 物化（ST2 2.3 materializer）
# 建立时间（器械时钟的起点）：delta 流的建模方式是"器械时钟 → 生成 → 物化"，
# 生成器与物化器**不直连**，增量只经流到达物化器（否则物化器看见的是函数调用，不是流）。
DELTA_ORIGIN = 20260101
DEFAULT_ENTITIES = ("A", "B", "C")


def delta_at(n: int) -> dict[str, Any]:
    """第 n 条 delta 的确定性内容（纯函数：不读时钟、不用随机数）。

    实体取 `entity` 字段的字典序第 n % len 个；余额/数量是 n 的整数线性函数，
    标签每 7 条轮换一次 —— 全整数，手算零容差。
    """
    key = DEFAULT_ENTITIES[n % len(DEFAULT_ENTITIES)]
    op = DELTA_OPS[n % len(DELTA_OPS)]
    return {"entity": key, "op": op, "delta": {"balance": 7 * n - 3, "qty": 2 * n + 1, "tag": f"t{n % 7}"}}


def make_delta_source(symbol: str = "SH000001") -> Callable[..., Any]:
    """增量生成器：自己的 TimerEvent → EntityDelta（S2/S13：定时器是唯一节律来源）。

    循环口径抄 sdk.source.tick_bars：只认 body_id 是自己的 TimerEvent，别人的只登记 skipped，
    cursor 是整数序号，delta 由 `delta_at(cursor)` 现算 —— 重放同一段事件得到同一串 delta。
    """

    def fn(body: Any, event: dict[str, Any], engine: Any) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        state = getattr(body, "state", None)
        if not isinstance(state, dict):
            state = {"cursor": 0, "emitted": 0, "skipped": 0}
        if event.get("kind") != "TimerEvent":
            state["skipped"] = int(state.get("skipped", 0)) + 1
            return state, []
        if (event.get("payload") or {}).get("body_id") != body.id:
            state["skipped"] = int(state.get("skipped", 0)) + 1
            return state, []
        n = int(state.get("cursor", 0))
        state["cursor"] = n + 1
        state["emitted"] = int(state.get("emitted", 0)) + 1
        return state, [{"stream": DELTA_STREAM, "kind": "EntityDelta", "payload": {"seq": n, "symbol": symbol, **delta_at(n)}}]

    return fn


def store_init() -> dict[str, Any]:
    """EntityStore 的空表：只含原始量，不含任何派生量（派生量在物化时才算）。

    契约（本资源的**唯一**实体状态定义，测试按同一份定义手算，不复制实现逻辑）：
      seq       已应用的 delta 条数
      entities  实体键按**字典序**排列；每体只保留最近一次 delta 给出的
                balance（整数余额）、qty（整数累计量）、last_tag（字符串标签）
    派生量（不落 store，只落快照）：
      total_balance = Σ balance
      total_qty     = Σ qty
      mean_balance  = total_balance // n        （n>0，地板除）
      handover      = Σ balance*qty             （整数乘法求和）
    """
    return {"seq": 0, "entities": []}


def _store_apply(store: dict[str, Any], payload: dict[str, Any], op: str | None) -> dict[str, Any]:
    """把一条 delta 作用到 store 上，返回**新的** store（不改入参：回放时同一份 store 可反复用）。"""
    seq = int(store.get("seq", 0)) + 1
    entities = [dict(e) for e in store.get("entities", [])]
    key = str(payload.get("entity", ""))
    delta = payload.get("delta") or {}
    if op == "remove":
        entities = [e for e in entities if e.get("key") != key]
    else:
        idx = next((i for i, e in enumerate(entities) if e.get("key") == key), None)
        if idx is None:
            entities.append({"key": key, "balance": 0, "qty": 0, "last_tag": ""})
            idx = len(entities) - 1
        entity = entities[idx]
        if op == "upsert":
            entity["balance"] = int(entity["balance"]) + int(delta.get("balance", 0))
            entity["qty"] = int(entity["qty"]) + int(delta.get("qty", 0))
            entity["last_tag"] = str(delta.get("tag", entity["last_tag"]))
        elif op == "touch":
            entity["last_tag"] = str(delta.get("tag", entity["last_tag"]))
        # 未知 op（含 command 信封）：只推进 seq —— 物化器不认识的信封不改变实体
    entities.sort(key=lambda e: str(e.get("key", "")))
    return {"seq": seq, "entities": entities}


def _materialize(store: dict[str, Any]) -> dict[str, Any]:
    """store（原始量）→ 快照内容（原始量 + 派生量）。纯函数：同 store 同快照。"""
    entities = [dict(e) for e in store.get("entities", [])]
    balances = [int(e["balance"]) for e in entities]
    qtys = [int(e["qty"]) for e in entities]
    total_balance = sum(balances)
    total_qty = sum(qtys)
    return {
        "schema": "entity.snapshot",
        "version": "1.0.0",
        "seq": int(store.get("seq", 0)),
        "count": len(entities),
        "total_balance": total_balance,
        "total_qty": total_qty,
        "mean_balance": total_balance // len(entities) if entities else 0,
        "handover": sum(b * q for b, q in zip(balances, qtys)),
        "entities": entities,
    }


def make_materializer(snapshot_every: int = 1, include_meta: bool = False) -> Callable[..., Any]:
    """统一体物化器（ST2 2.3 materializer：delta→snapshot、快照重放、无 UI 可跑）。

    一段 delta 流在什么时候变成"一个状态"？三件事各自可验：
      1. delta→snapshot：每条 delta 作用到 EntityStore 后，产出**全量快照**
         （`_materialize`，派生量由原始量现算，不增量维护 —— 增量维护一旦漏一次，
         快照就永久偏，且偏差不可观测）。
      2. 快照重放（S8 / T4）：`fn` 的全部业务信息都在 `state.store` 里，
         `restore(store)` 换个 store 继续推进，与从零重放**字节一致**。
         本 fn **不读时钟、不用随机数、不把已产出快照放进 state**
         —— 任何一条都会让"恢复后再跑"与"一口气跑到"分叉。
      3. 无 UI 可跑：fn 只碰 body.state 与入参事件，不 import 终端、不渲染、
         不 print，`engine=None` 也照常工作（ST2「无 UI 可跑」的判据是可执行，不是可显示）。

    形态：F28（state16 + subscribe8 + produce4）：只有收到 delta 才推进，
    没有定时器就没有"空转产出"，没有 children 就没有内聚体。
    背压：流契约 capacity 上界 + `backpressure: block`（S9），fn 内不做丢弃。

    include_meta=True 时在事件信封的 payload 外层加 `meta`（版本/模式），
    用于证明"快照内容与其载体信封的剥离"：内容哈希不受信封影响。
    """
    every = max(1, int(snapshot_every))
    with_meta = bool(include_meta)

    def _fresh() -> dict[str, Any]:
        """空 state：**每次进入都写全 5 个字段**，不靠"上一轮已经建过"的隐含状态。

        为什么每次赋全：引擎快照恢复后 state 可能就是上一次的字典，也可能被换成别的；
        "字段缺了靠 setdefault 补"会让同一段事件在两条路径上得到**键集合不同**的 state，
        字节比对就会因为无关的键而失败。state 的形状必须是常量。
        """
        return {"store": store_init(), "applied": 0, "emitted": 0, "skipped": 0, "last_seq": -1}

    def _read(body: Any) -> dict[str, Any]:
        state = getattr(body, "state", None)
        return state if isinstance(state, dict) and set(state) == set(STATE_KEYS) else _fresh()

    def fn(body: Any, event: dict[str, Any], engine: Any) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        state = _read(body)
        kind = event.get("kind")
        if kind == "EntitySnapshot":
            # 快照回灌：用快照里的原始量重置 store，再从下一条 delta 继续（不是从派生量反推）
            snapshot = event.get("payload") or {}
            state["store"] = {"seq": int(snapshot.get("seq", 0)), "entities": [dict(e) for e in snapshot.get("entities") or []]}
            state["applied"] = int(snapshot.get("seq", 0))
            return state, []
        if kind != "EntityDelta":
            state["skipped"] = int(state.get("skipped", 0)) + 1
            return state, []

        payload = event.get("payload") or {}
        op = event.get("op") or payload.get("op")
        store = _store_apply(state.get("store") or store_init(), payload, None if op is None else str(op))
        state["store"] = store
        state["applied"] = int(store["seq"])
        if op is not None:
            # op 的来源与上面第 884 行保持同一口径：信封顶层或 payload 内均可
            # （EntityDelta 契约未把 op 规定为信封顶层字段；只认顶层会让 last_seq 永远停在 -1）
            state["last_seq"] = int(payload.get("seq", store["seq"] - 1))
        if int(store["seq"]) % every != 0:
            return state, []  # 每 every 条才物化一次：物化是计算，节律由 delta 决定（激活 ≠ 计算）

        snapshot = _materialize(store)
        n = int(state.get("emitted", 0))
        state["emitted"] = n + 1
        out_payload: dict[str, Any] = dict(snapshot)
        if with_meta:
            out_payload = {**snapshot, "meta": {"body": str(getattr(body, "id", "")), "version": str(getattr(body, "version", "1.0.0")), "mode": "delta→snapshot"}}
        return state, [{"stream": ENTITY_SNAPSHOT_STREAM, "kind": "EntitySnapshot", "payload": out_payload}]

    return fn


# ------------------------------------------------------------------ 记录汇
# 记录汇的**全部**业务信息就是"收到的那串事件载荷"，没有别的状态：
# 这样"快照 + 事件重放"比对的落点是记录汇自己重新收到的载荷串，
# 而不是测试另外攒的一副本（否则比对的是测试的手艺，不是系统的回放能力）。
RECORDER_FRAME = {"schema": "entity.snapshot", "version": "1.0.0"}


def make_recorder(kind_filter: str | None = None) -> Callable[..., Any]:
    """纯汇：订阅快照流，把每条快照的**规范字节**记进 state（不落盘、不打印、不渲染）。"""

    wanted = kind_filter

    def fn(body: Any, event: dict[str, Any], engine: Any) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        state = getattr(body, "state", None)
        if not isinstance(state, dict):
            state = {**RECORDER_FRAME, "frames": [], "written": 0, "skipped": 0}
        if wanted is not None and event.get("kind") != wanted:
            state["skipped"] = int(state.get("skipped", 0)) + 1
            return state, []
        frames = list(state.get("frames", []))
        frames.append(canonical(event.get("payload") or {}).decode("utf-8"))
        state["frames"] = frames
        state["written"] = int(state.get("written", 0)) + 1
        return state, []

    return fn


# ------------------------------------------------------------------ 视图统一体（ST2 2.3 dashboard_view）
# 文档原文（docs/deepseek_txt_20261211_dccfef.txt）：
#   L163 「6. dashboard_view：视图统一体（覆盖：多流订阅、跨统一体事件流、UI 包可跑）」
#   L357 「│ UI/无UI  │ 同源执行计划；差异只在是否编译进视图统一体 │」
#   L48  「A3  统一体是唯一节点类型；算子/池/视图/源/设计/编译/校验是角色描述。」
#   L190 「SC8  删除检验：删视图/删延迟/删池，其余仍编译运行」
# 三项职责在这里各有一个**判据**（不是形容词）：
#   1. 多流订阅  = 本体 subscribe 上 ≥2 条流，且 fn 按流名分派（不看事件顺序也只看流的身份）
#   2. 跨统一体事件流 = 帧的每一格都带 `source`（产出者 id）与 `stream`（流名）—— 视图自己不造数
#   3. UI 包可跑 = fn 无人分支：同一份 state 既用于出帧（有 UI 的消费者读它），
#                  也用于无 UI 时的自描述（state 本身就是视图内容）。fn 内不 import 终端、
#                  不渲染、不 print、不读时钟 —— engine=None 与 engine 有值得到同一序列。
VIEW_STREAM = "dashboard.frames"
VIEW_PADS = ("ma20", "pool", "entity", "signal", "perf", "feedback", "order")


def view_ledger() -> dict[str, Any]:
    """视图 state 的空值：形状是常量（快照恢复后字节比对不因键集合不同而假失败）。

    `ledger` 是**视图自述的账本**：每条见过的流 → 条数 + 最后一条信��的规范字节。
    它是"跨统一体事件流"的落点：视图不存业务量，存的是"我看见了谁的什么"。
    """
    return {"ledger": {}, "frames": 0, "seen": 0, "skipped": 0, "pads": {}, "last_frame": None}


def make_dashboard_view(ma_window: int = 20, capacity: int = 4) -> Callable[..., Any]:
    """视图统一体（ST2 dashboard_view）：多流订阅 + 跨统一体事件流 + UI 包可跑。

    帧 = `RenderFrame`（沿用 v2/config/events/render_frame.yaml 的既有种类，
    画布 side 已按 add/update/remove 消费它），载荷 `pads` 按 PADS 顺序给出视图格：
        ma20    ← factor.ma20      （factor_calc 产出）
        pool    ← pool.signals.drain（signal_pool 的展开态观测端产出）
        entity  ← entity.snapshots （materializer 产出）
        signal  ← factor.signal    （src.signal 产出）
        order   ← exec.order       （exec.order 产出）
        perf    ← factor.perf      （factor.perf 产出）
        feedback← feedback.signal  （delay_feedback 产出）
    每一格 = {seen, source, payload}：source 是引擎信封里的产出者 id，payload 是**未改写的**
    原始载荷（视图不计算、不聚合、不派生 —— A3「视图」是角色描述，不是第二套业务逻辑）。

    UI/无 UI 同源（L357）：fn **没有** ui 分支。
      - 有 UI：终端/画布读 `dashboard.frames` 上的 RenderFrame；fn 额外在自己的 state 上
        记 `last_frame`，但**不据此改变产出**。
      - 无 UI：本体不注册、不产出 —— 其余统一体的事件序列完全不变（测试按两侧 sha256 证明）。
      - state 的形状在两种模式下相同（view_ledger 固定键），因此快照可以互通。

    形态：F28（state16 + subscribe8 + produce4）。推导见 body.yaml。
    背压：drop（视图是旁路观测端，丢帧不能让上游拥塞 —— 与 meta.render.frames 的契约一致）。
    """
    window = max(1, int(ma_window))
    cap = max(1, int(capacity))
    drain_kernel = _DrainKernel()

    def _fresh() -> dict[str, Any]:
        state = view_ledger()
        pad_sources = {"ma20": "factor_calc", "pool": "signal_pool", "entity": "materializer",
                       "signal": "src.signal", "perf": "factor.perf", "feedback": "delay_feedback", "order": "exec.order"}
        state["pads"] = {name: {"seen": 0, "source": pad_sources.get(name, ""), "payload": None} for name in VIEW_PADS}
        return state

    def _read(body: Any) -> dict[str, Any]:
        """取本体的 state 并补齐缺键。

        早先版本要求 `set(state) == set(view_ledger())` 完全相等才复用，否则整体重建 ——
        这会在任何缺键的 state 上把**已有内容丢掉**（快照恢复、手工构造的 body、版本迁移
        后新增字段，都会命中）。正确做法是就地补齐：已有的键一律保留，只填缺失的。
        """
        state = getattr(body, "state", None)
        if not isinstance(state, dict):
            return _fresh()
        fresh = _fresh()
        for key, value in fresh.items():
            state.setdefault(key, value)
        pads = state.get("pads")
        if not isinstance(pads, dict):
            state["pads"] = fresh["pads"]
        else:
            for name, cell in fresh["pads"].items():
                pads.setdefault(name, dict(cell))
        if not isinstance(state.get("ledger"), dict):
            state["ledger"] = {}
        return state

    def _frame(state: dict[str, Any], stream_name: str) -> dict[str, Any]:
        state["frames"] = int(state.get("frames", 0)) + 1
        payload = {"op": "dashboard", "frame": int(state["frames"]), "pads": {k: dict(v) for k, v in state["pads"].items()}}
        state["last_frame"] = payload
        return {"stream": VIEW_STREAM, "kind": "RenderFrame", "payload": payload}

    def fn(body: Any, event: dict[str, Any], engine: Any) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        # 无 ui 分支：这里既不看 body.ui，也不看 engine 是否存在（engine 可能为 None）
        state = _read(body)
        kind = event.get("kind")
        stream_name = str(event.get("stream") or "")
        payload = event.get("payload") or {}
        # 产出者 = 信封的 `subject`（v2/engine/envelope.py L27：Envelope(subject=...)，engine.py L75
        # 里 subject 就是产出者 body_id）。其余键名只是让 fn 也能被手工构造成的事件驱动（测试/探针）。
        source = str(event.get("subject") or event.get("producer") or event.get("from") or "")
        if not source and isinstance(payload, dict):
            source = str(payload.get("body_id") or payload.get("body") or "")
        _stream_sources = {"factor.ma20": "factor_calc", "pool.signals.drain": "signal_pool", "entity.snapshots": "materializer", "factor.signal": "src.signal", "exec.order": "exec.order", "factor.perf": "factor.perf", "feedback.signal": "delay_feedback"}
        if not source:
            source = _stream_sources.get(stream_name, "")

        pad = _pad_for(kind, stream_name)
        if pad is None:
            state["skipped"] = int(state.get("skipped", 0)) + 1
            return state, []  # 激活了，但不算（激活 ≠ 计算）
        state["seen"] = int(state.get("seen", 0)) + 1

        cell = {"seen": int(state["pads"][pad]["seen"]) + 1, "source": source, "payload": payload}
        state["pads"][pad] = cell
        # 账本：按流名记条数与最后一条载荷的规范字节 —— "跨统一体事件流"的可核对落点
        ledger = dict(state["ledger"])
        entry = dict(ledger.get(canonical_stream(kind, stream_name)) or {"count": 0, "last": ""})
        entry["count"] = int(entry["count"]) + 1
        entry["last"] = canonical(payload).decode("utf-8")
        ledger[canonical_stream(kind, stream_name)] = entry
        state["ledger"] = ledger

        # 池格：若载荷是**原始队列**（items），补一份只读摘要 panel；
        # 若上游已给展开态快照（pool.drain 产出 op/size/keys/stages），原样采用、不再加键。
        # 这条分支不是在「算」：panel 来自 drain_kernel.panel 的只读摘要，不推进池侧任何计数。
        if pad == "pool" and isinstance(payload.get("items"), list):
            panel, _drain = drain_kernel.panel(list(payload["items"]), {}, cap)
            cell["payload"] = {**payload, "panel": panel}
            state["pads"][pad] = cell
        return state, [_frame(state, canonical_stream(kind, stream_name))]

    return fn


# 引擎**不把流名放进信封**（v2/engine/envelope.py 的 8 字段里没有 stream；engine.py L63
# 的 `for stream_name, event in batch` 拿到了流名，但只把 event 传给 fn，见 L68）。
# 算子因此只能按 kind 归类账本。KIND_STREAM 是**静态契约映射**（v2/config/streams/*.yaml
# 里的 kind ↔ 唯一承载流），不是运行期猜测：
#   - 每个 kind 在契约里只由一条流承载（deliveries 实测：EntitySnapshot 只在 entity.snapshots，
#     OrderEvent 只在 exec.order，……），唯一的多对一是 PoolEvent（pool.signals 与
#     pool.signals.drain 都承载它），两条流的格都是 pool，故归到 POOL_DRAIN_STREAM 不失真。
# 若信封将来带 stream 字段，本函数优先用它（stream_name 非空分支），无需改算子。
KIND_STREAM: dict[str, str] = {
    "FactorEvent": FACTOR_STREAM,
    "PoolEvent": POOL_DRAIN_STREAM,
    "EntitySnapshot": ENTITY_SNAPSHOT_STREAM,
    "SignalEvent": SIGNAL_STREAM,
    "OrderEvent": ORDER_STREAM,
    "PerformanceEvent": PERF_STREAM,
    "FeedbackEvent": FEEDBACK_STREAM,
}


def canonical_stream(kind: Any, stream_name: str) -> str:
    """件事件归到哪条流的账上：信封里有 stream 就用它，否则按 kind 查契约表。"""
    if stream_name:
        return stream_name
    return KIND_STREAM.get(str(kind), f"<unknown:{kind}>")


def _pad_for(kind: Any, stream_name: str) -> str | None:
    """流/种类 → 视图格名。多流订阅的**唯一**分派点（按流身份，不按到达顺序）。"""
    if kind == "FactorEvent" and stream_name in (FACTOR_STREAM, ""):
        return "ma20"
    if kind == "PoolEvent" and stream_name in (POOL_DRAIN_STREAM, POOL_STREAM, ""):
        return "pool"
    if kind == "EntitySnapshot" and stream_name in (ENTITY_SNAPSHOT_STREAM, ""):
        return "entity"
    if kind == "SignalEvent" and stream_name in (SIGNAL_STREAM, ""):
        return "signal"
    if kind == "OrderEvent" and stream_name in (ORDER_STREAM, ""):
        return "order"
    if kind == "PerformanceEvent" and stream_name in (PERF_STREAM, ""):
        return "perf"
    if kind == "FeedbackEvent" and stream_name in (FEEDBACK_STREAM, ""):
        return "feedback"
    return None


def make_dashboard_ledger() -> Callable[..., Any]:
    """无 UI 版视图（对照臂）：同一份视图语义，但**不产出任何帧**。

    它存在的唯一目的是让「UI / 无 UI 同源」两侧都可运行、都可比对：
      - 有 UI 臂：dashboard_view 注册，产出 dashboard.frames 上的 RenderFrame；
      - 无 UI 臂：本资源注册（同样的订阅、同样的 state 形状），产出为空。
    两侧**上游统一体（ma20/池/物化/延迟环）的事件序列必须逐字节一致** ——
    这就是 L357「差异只在是否编译进视图统一体」的可执行判据。
    """

    def fn(body: Any, event: dict[str, Any], engine: Any) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        state = getattr(body, "state", None)
        if not isinstance(state, dict) or "ledger" not in state:
            state = view_ledger()
            state["pads"] = {name: {"seen": 0, "source": "", "payload": None} for name in VIEW_PADS}
        kind = event.get("kind")
        stream_name = str(event.get("stream") or "")
        payload = event.get("payload") or {}
        prev_frames = int(state.get("frames", 0))  # 无 UI 臂：帧计数恒为 0（本函数从不产出帧）
        state["frames"] = prev_frames
        if _pad_for(kind, stream_name) is None:
            state["skipped"] = int(state.get("skipped", 0)) + 1
            return state, []
        state["seen"] = int(state.get("seen", 0)) + 1
        ledger = dict(state["ledger"])
        entry = dict(ledger.get(canonical_stream(kind, stream_name)) or {"count": 0, "last": ""})
        entry["count"] = int(entry["count"]) + 1
        entry["last"] = canonical(payload).decode("utf-8")
        ledger[canonical_stream(kind, stream_name)] = entry
        state["ledger"] = ledger
        return state, []

    return fn


# ------------------------------------------------------------------ 资源表

def make_test_runner() -> Callable[..., Any]:
    def fn(body: Any, event: dict[str, Any], engine: Any) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        state = getattr(body, "state", None)
        if not isinstance(state, dict) or "requests" not in state:
            state = {"requests": 0, "passed": 0, "failed": 0, "last_all_ok": None, "results": []}
        if event.get("kind") != "TestRequest":
            return state, []
        payload = event.get("payload") or {}
        checks = list(payload.get("checks") or [])
        results = [{"name": str(c.get("name", "")), "ok": bool(c.get("ok"))} for c in checks]
        passed = sum(1 for r in results if r["ok"]); failed = len(results) - passed
        all_ok = failed == 0 and len(results) > 0
        state["requests"] = int(state.get("requests", 0)) + 1
        state["passed"] = int(state.get("passed", 0)) + passed
        state["failed"] = int(state.get("failed", 0)) + failed
        state["last_all_ok"] = all_ok
        state["results"] = results[-32:]
        return state, [{"stream": "test.results", "kind": "TestResultEvent", "payload": {"test_id": str(payload.get("test_id", "test")), "all_ok": all_ok, "total": len(results), "passed": passed, "failed": failed, "results": results, "body_id": getattr(body, "id", "")}}]

    return fn


def factory(kind: str, params: dict[str, Any]) -> Callable[..., Any]:
    """fnRef → 实现。params 由配置线给（v9.0 §3.2 params：按资源 schema 校验）。"""
    if kind == "sdk.source.tick_bars":
        return make_tick_source(
            base=float(params.get("base", 100.0)),
            drift=float(params.get("drift", 0.35)),
            wave=float(params.get("wave", 2.4)),
            symbol=str(params.get("symbol", "SH000001")),
        )
    if kind == "sdk.factor.ma20":
        return make_ma20()
    if kind == "sdk.sink.factor_file":
        return make_factor_sink(_anchor_out_path(params.get("path", "v2/artifacts/factor_ma20.jsonl")))
    if kind == "sdk.pool.signal":
        return make_pool(capacity=int(params.get("capacity", 4)), stay=int(params.get("stay", 3)))
    if kind == "sdk.pool.timed_delay":
        return make_timed_delay(capacity=int(params.get("capacity", 4)), settle=int(params.get("settle", 1)))
    if kind == "sdk.pool.drain":
        return make_drain(capacity=int(params.get("capacity", 4)))
    if kind == "sdk.factor.signal":
        return make_signal_source(angle=float(params.get("angle", 0.9)), gain=float(params.get("gain", 0.5)), arm_at=int(params.get("arm_at", 2)))
    if kind == "sdk.exec.order":
        return make_exec()
    if kind == "sdk.factor.perf":
        return make_perf()
    if kind == "sdk.delay.feedback":
        return make_delay(delay=int(params.get("delay", 2)), capacity=int(params.get("capacity", 8)))
    if kind == "sdk.delta.gen":
        return make_delta_source(symbol=str(params.get("symbol", "SH000001")))
    if kind == "sdk.materializer.store":
        return make_materializer(snapshot_every=int(params.get("snapshot_every", 1)), include_meta=bool(params.get("include_meta", False)))
    if kind == "sdk.recorder.snapshots":
        return make_recorder(kind_filter=params.get("kind"))
    if kind == "sdk.dashboard.view":
        return make_dashboard_view(ma_window=int(params.get("ma_window", 20)), capacity=int(params.get("capacity", 4)))
    if kind == "sdk.dashboard.ledger":
        return make_dashboard_ledger()
    if kind == "sdk.test.runner":
        return make_test_runner()
    raise KeyError(f"未注册的业务资源: {kind}")


RESOURCE_SCHEMAS: dict[str, dict[str, Any]] = {
    "sdk.test.runner": {
        "provides": {"inputs": ["test.requests"], "outputs": ["test.results"]},
        "params": {},
    },
    "sdk.source.tick_bars": {
        "provides": {"inputs": [], "outputs": [BARS_STREAM]},
        "params": {"base": {"type": "float", "default": 100.0}, "drift": {"type": "float", "default": 0.35}, "wave": {"type": "float", "default": 2.4}, "symbol": {"type": "string", "default": "SH000001"}},
    },
    "sdk.factor.ma20": {
        "provides": {"inputs": [BARS_STREAM], "outputs": [FACTOR_STREAM]},
        "params": {"window": {"type": "int", "default": WINDOW}},
    },
    "sdk.sink.factor_file": {
        "provides": {"inputs": [FACTOR_STREAM], "outputs": []},
        "params": {"path": {"type": "string", "default": "v2/artifacts/factor_ma20.jsonl"}},
    },
    "sdk.pool.signal": {
        "provides": {"inputs": [POOL_COMMAND_STREAM, BARS_STREAM, "engine.to_bus"], "outputs": [POOL_STREAM, POOL_DRAIN_STREAM]},
        # SC3 的两个参数：池容量与停留时长（拍）
        "params": {"capacity": {"type": "int", "default": 4}, "stay": {"type": "int", "default": 3}},
    },
    "sdk.pool.timed_delay": {
        "provides": {"inputs": [POOL_COMMAND_STREAM, "engine.to_bus"], "outputs": [POOL_STREAM]},
        "params": {"capacity": {"type": "int", "default": 4}, "settle": {"type": "int", "default": 1}},
    },
    "sdk.pool.drain": {
        "provides": {"inputs": [POOL_STREAM], "outputs": []},
        "params": {"capacity": {"type": "int", "default": 4}},
    },
    # ---- 延迟反馈环（ST2 delay_feedback / SC4）----
    "sdk.factor.signal": {
        "provides": {"inputs": ["engine.to_bus", FEEDBACK_STREAM], "outputs": [SIGNAL_STREAM]},
        # arm_at：前 N 拍只续订不发射（S2「不到时无事件」的可观测形式）
        "params": {"angle": {"type": "float", "default": 0.9}, "gain": {"type": "float", "default": 0.5}, "arm_at": {"type": "int", "default": 2}},
    },
    "sdk.exec.order": {
        "provides": {"inputs": [SIGNAL_STREAM], "outputs": [ORDER_STREAM]},
        "params": {},
    },
    "sdk.factor.perf": {
        "provides": {"inputs": [ORDER_STREAM], "outputs": [PERF_STREAM]},
        "params": {},
    },
    "sdk.delay.feedback": {
        "provides": {"inputs": [PERF_STREAM, "engine.to_bus"], "outputs": [FEEDBACK_STREAM]},
        # delay：延迟拍数（入队后第 delay 个定时边界才出队）；capacity：延迟队列上界
        "params": {"delay": {"type": "int", "default": 2}, "capacity": {"type": "int", "default": 8}},
    },
    # ---- 物化器（ST2 materializer）----
    "sdk.delta.gen": {
        "provides": {"inputs": ["engine.to_bus"], "outputs": [DELTA_STREAM]},
        "params": {"symbol": {"type": "string", "default": "SH000001"}},
    },
    "sdk.materializer.store": {
        "provides": {"inputs": [DELTA_STREAM], "outputs": [ENTITY_SNAPSHOT_STREAM]},
        # snapshot_every：每 N 条 delta 物化一次（1 = 每条都物化）；include_meta：信封元信息是否进载荷
        "params": {"snapshot_every": {"type": "int", "default": 1}, "include_meta": {"type": "bool", "default": False}},
    },
    "sdk.recorder.snapshots": {
        "provides": {"inputs": [ENTITY_SNAPSHOT_STREAM], "outputs": []},
        # kind：只记录该 kind 的事件（null = 全记）
        "params": {"kind": {"type": "string", "default": "EntitySnapshot"}},
    },
    # ---- 视图统一体（ST2 dashboard_view）----
    "sdk.dashboard.view": {
        # 多流订阅：七个产出者的流在同一张 subscribe 表上（≥2 条即满足"多流"判据）
        "provides": {"inputs": [FACTOR_STREAM, POOL_DRAIN_STREAM, ENTITY_SNAPSHOT_STREAM, SIGNAL_STREAM, ORDER_STREAM, PERF_STREAM, FEEDBACK_STREAM], "outputs": [VIEW_STREAM]},
        # ma_window：视图中 MA 格的回看长度（只用于描述，不改写上游载荷）；capacity：池面板容量口径
        "params": {"ma_window": {"type": "int", "default": 20}, "capacity": {"type": "int", "default": 4}},
    },
    "sdk.dashboard.ledger": {
        # 无 UI 对照臂：同样的订阅，零产出（证明"差异只在是否编译进视图统一体"）
        "provides": {"inputs": [FACTOR_STREAM, POOL_DRAIN_STREAM, ENTITY_SNAPSHOT_STREAM, SIGNAL_STREAM, ORDER_STREAM, PERF_STREAM, FEEDBACK_STREAM], "outputs": []},
        "params": {},
    },
}

POOL_FN_REFS: frozenset[str] = frozenset({"sdk.pool.signal", "sdk.pool.timed_delay", "sdk.pool.drain"})

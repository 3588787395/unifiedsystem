#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
统一体最小引擎原型（ST0）
可直接运行：python plan/meta_proto_mini_engine.py
实现：引擎五件事、统一体八协议、六槽 state、五段 fn、唯一定时器（先续订再发布）
"""

import heapq
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple


# ============================================================================
# 1. 事件信封（FP1 身份：id/ts/seq/category/kind/subject/payload/meta）
# ---------------------------------------------------------------------------
@dataclass
class Event:
    id: str
    ts: float
    seq: int
    cat: str          # Cmd / Evt / St / Tmr / Ctrl
    kind: str
    subj: str
    payload: Any = None
    meta: Any = None

    def __lt__(self, other: "Event") -> bool:
        return (self.ts, self.seq) < (other.ts, other.seq)


# ---------------------------------------------------------------------------
# 2. 统一体：8 固定协议 + 6 槽 state + 5 段 fn
# ---------------------------------------------------------------------------
@dataclass
class Body:
    id: str
    role: str                 # FP1 身份
    version: str              # FP1 身份
    subscribe: List[str] = field(default_factory=list)   # FP4 订阅
    produce: List[str] = field(default_factory=list)     # FP5 产出
    timers: List[Tuple[str, float, float, float]] = field(default_factory=list)  # (kind, interval, end_time, next_trigger)

    # 6 槽 state
    L: dict = field(default_factory=dict)   # 本层业务状态
    E: dict = field(default_factory=dict)   # 实体状态（池/持仓/订单/账户）
    C: dict = field(default_factory=dict)   # 子统一体槽
    B: dict = field(default_factory=dict)   # 绑定表
    S: dict = field(default_factory=dict)   # 统计槽
    V: dict = field(default_factory=dict)   # 视图

    # FP2 契约：fn(state, events) -> (state, events)
    fn: Optional[Callable] = None

    # FP8 自测
    selftest: Optional[Callable] = None

    _seq_counter: int = field(default=0, init=False)

    def next_seq(self) -> int:
        self._seq_counter += 1
        return self._seq_counter


# ---------------------------------------------------------------------------
# 2. 引擎：五件事 + 唯一定时器
# ---------------------------------------------------------------------------
class Engine:
    def __init__(self):
        self.bodies: Dict[str, Body] = {}
        self.subs: Dict[str, List[str]] = {}      # stream -> [body_id]
        self.timer_heap: List[Tuple[float, int, str, str, float, float]] = []  # (next, seq, body_id, kind, interval, end_time)
        self.timer_seq: int = 0
        self.event_seq: int = 0
        self.queue: List[Event] = []
        self.snapshots: Dict[str, bytes] = {}
        self.graph_version: int = 0
        self.now: float = time.time()
        self.iteration: int = 0

    # ---- 注册 ----
    def register(self, b: Body):
        self.bodies[b.id] = b
        for s in b.subscribe:
            self.subs.setdefault(s, []).append(b.id)
        for (kind, interval, end_time, next_trig) in b.timers:
            self.timer_seq += 1
            heapq.heappush(self.timer_heap, (next_trig, self.timer_seq, b.id, kind, interval, end_time))

    # ---- 引擎五件事 ----
    def tick(self):
        """T：唯一定时器触发，先续订再发布 TimerEvent，不调用 fn，不等待结果"""
        self.now = time.time()
        while self.timer_heap and self.timer_heap[0][0] <= self.now:
            next_t, seq, bid, kind, interval, end_time = heapq.heappop(self.timer_heap)
            # 先续订
            new_next = self.now + interval
            if new_next <= end_time:
                self.timer_seq += 1
                heapq.heappush(self.timer_heap, (new_next, self.timer_seq, bid, kind, interval, end_time))
            # 再发布 TimerEvent（不调用 fn，不等待结果）
            self.event_seq += 1
            ev = Event(
                id=f"t{self.event_seq}",
                ts=self.now,
                seq=self.event_seq,
                cat="Tmr",
                kind=kind,
                subj=bid,
                payload=None,
                meta=None,
            )
            self.queue.append(ev)

    def deliver(self):
        """D：事件投递，按订阅表调用 fn(state, events) -> (state, events)"""
        batch = self.queue
        self.queue = []
        for ev in batch:
            for bid in self.subs.get(ev.subj, []):
                b = self.bodies[bid]
                if b.fn is None:
                    continue
                # 5 段 fn：收/路/调/算/发
                new_state, outs = b.fn(b, [ev])
                b.state = new_state
                for out in outs:
                    self.event_seq += 1
                    out.seq = self.event_seq
                    out.ts = self.now
                    self.queue.append(out)

    def snapshot(self):
        """S：字节级树形快照（按 body_id，不解析内容）"""
        import pickle
        for bid, b in self.bodies.items():
            self.snapshots[bid] = pickle.dumps({
                "L": b.L, "E": b.E, "C": b.C, "B": b.B, "S": b.S, "V": b.V,
                "timers": b.timers,
            })

    def switch_version(self, version: int):
        """图版本切换（确定性边界）"""
        self.graph_version = version

    # ---- 主循环 ----
    def run(self, max_iter: int = 1000):
        for _ in range(max_iter):
            self.iteration += 1
            self.tick()
            if not self.queue and not self.timer_heap:
                break
            self.deliver()
            if self.iteration % 10 == 0:
                self.snapshot()


# ---------------------------------------------------------------------------
# 3. 示例统一体：source（定时源）/ calc（计算）/ sink（输出）
# ---------------------------------------------------------------------------
def source_fn(b: Body, events: List[Event]):
    """纯源：靠定时器激活，产出 BarEvent"""
    outs = []
    b.S["tick_count"] = b.S.get("tick_count", 0) + 1
    for ev in events:
        if ev.kind == "tick":
            b.L["last_tick"] = ev.ts
            outs.append(Event(
                id=f"e{b.next_seq()}", ts=ev.ts, seq=b.next_seq(),
                cat="Evt", kind="BarEvent", subj="bar.000001",
                payload={"price": 100.0 + b.S["tick_count"] * 0.1},
            ))
    return b.state, outs


def calc_fn(b: Body, events: List[Event]):
    """算子：订阅 BarEvent，维护 20 根窗口，算 MA20，产出 FactorEvent"""
    outs = []
    window = b.L.setdefault("window", [])
    for ev in events:
        if ev.kind == "BarEvent":
            price = ev.payload["price"]
            window.append(price)
            if len(window) > 20:
                window.pop(0)
            b.L["window"] = window
            if len(window) == 20:
                ma = sum(window) / 20
                outs.append(Event(
                    id=f"e{b.next_seq()}", ts=ev.ts, seq=b.next_seq(),
                    cat="Evt", kind="FactorEvent", subj="factor.ma20",
                    payload={"ma20": ma},
                ))
            b.S["calc_count"] = b.S.get("calc_count", 0) + 1
    return b.state, outs


def sink_fn(b: Body, events: List[Event]):
    """汇：订阅 FactorEvent，打印输出"""
    for ev in events:
        if ev.kind == "FactorEvent":
            print(f"[sink] ts={ev.ts:.3f} subj={ev.subj} payload={ev.payload}")
            b.S["sink_count"] = b.S.get("sink_count", 0) + 1
    return b.state, []


# ---------------------------------------------------------------------------
# 4. 运行示例
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    eng = Engine()

    # source：每 0.1 秒产出一个 BarEvent，共 25 根
    source = Body(
        id="source", role="源", version="1.0",
        subscribe=[], produce=["bar.000001"],
        timers=[("tick", 0.1, time.time() + 3.0, time.time() + 0.1)],
        fn=source_fn,
    )

    # calc：订阅 bar.000001，产出 factor.ma20
    calc = Body(
        id="calc", role="算子", version="1.0",
        subscribe=["bar.000001"], produce=["factor.ma20"],
        timers=[], fn=calc_fn,
    )

    # sink：订阅 factor.ma20
    sink = Body(
        id="sink", role="汇", version="1.0",
        subscribe=["factor.ma20"], produce=[],
        timers=[], fn=sink_fn,
    )

    eng.register(source)
    eng.register(calc)
    eng.register(sink)

    print("=== 引擎启动 ===")
    eng.run(max_iter=500)
    print(f"=== 引擎停止，迭代 {eng.iteration} 次 ===")
    print(f"快照数：{len(eng.snapshots)}")
    print(f"source 计数：{source.S.get('tick_count', 0)}")
    print(f"calc 计数：{calc.S.get('calc_count', 0)}")
    print(f"sink 计数：{sink.S.get('sink_count', 0)}")
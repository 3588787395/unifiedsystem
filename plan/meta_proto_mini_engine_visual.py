#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
统一体最小引擎原型（ST0）+ 强制可视化
==============================================================================
必须同时交付：(1) 功能实现 (2) 业务可视化 (3) 调试可视化（E/N/O/T 四类）
缺一不可，该步不通过。

可直接运行：python plan/meta_proto_mini_engine_visual.py
依赖：仅 Python 标准库 tkinter
"""

import heapq
import time
import tkinter as tk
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


# ============================================================================
# 3. 引擎：五件事 + 唯一定时器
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

    def register(self, b: Body):
        self.bodies[b.id] = b
        for s in b.subscribe:
            self.subs.setdefault(s, []).append(b.id)
        for (kind, interval, end_time, next_trig) in b.timers:
            self.timer_seq += 1
            heapq.heappush(self.timer_heap, (next_trig, self.timer_seq, b.id, kind, interval, end_time))

    def tick(self):
        """T：唯一定时器触发，先续订再发布 TimerEvent，不调用 fn，不等待结果"""
        self.now = time.time()
        while self.timer_heap and self.timer_heap[0][0] <= self.now:
            next_t, seq, bid, kind, interval, end_time = heapq.heappop(self.timer_heap)
            new_next = self.now + interval
            if new_next <= end_time:
                self.timer_seq += 1
                heapq.heappush(self.timer_heap, (new_next, self.timer_seq, bid, kind, interval, end_time))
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
        self.graph_version = version

    def run(self, max_iter: int = 1000):
        for _ in range(max_iter):
            self.iteration += 1
            self.tick()
            if not self.queue and not self.timer_heap:
                break
            self.deliver()
            if self.iteration % 10 == 0:
                self.snapshot()


# ============================================================================
# 3. 示例统一体：source（定时源）/ calc（计算）/ sink（输出）
# ---------------------------------------------------------------------------
def source_fn(b: Body, events: List[Event]):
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
    for ev in events:
        if ev.kind == "FactorEvent":
            b.S["sink_count"] = b.S.get("sink_count", 0) + 1
    return b.state, []


# ============================================================================
# 4. 可视化工作台（业务可视化 + 调试可视化 E/N/O/T 四类）
# ---------------------------------------------------------------------------
class VisualWorkbench:
    def __init__(self, engine: Engine):
        self.engine = engine
        self.root = tk.Tk()
        self.root.title("Unified Body Engine - Visual Workbench (ST0)")
        self.root.geometry("1200x800")

        # 左侧：业务画布（卡片 + 连线 + 粒子）
        self.canvas = tk.Canvas(self.root, width=700, height=600, bg="#1e1e1e")
        self.canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        # 右侧：开发者视图（调试可视化 E/N/O/T）
        self.dev = tk.Frame(self.root, width=480, height=800, bg="#2d2d2d")
        self.dev.pack(side=tk.RIGHT, fill=tk.BOTH, expand=False)

        self._build_dev_panel()

        # 运行状态
        self.running = False
        self.particles: List[dict] = []  # 业务粒子：{x1,y1,x2,y2,color,steps,total,canvas_id}

        # 启动循环
        self.root.after(50, self._tick)

    def _build_dev_panel(self):
        # N-类：引擎循环面板
        tk.Label(self.dev, text="EngineLoop (N-类)", bg="#2d2d2d", fg="white", font=("Consolas", 10, "bold")).pack(anchor="w", padx=5, pady=2)
        self.engine_panel = tk.Text(self.dev, height=8, width=58, bg="#1e1e1e", fg="#00ff00", font=("Consolas", 9))
        self.engine_panel.pack(padx=5, pady=2)

        # T-类：定时器堆面板
        tk.Label(self.dev, text="TimerHeap (T-类)", bg="#2d2d2d", fg="white", font=("Consolas", 10, "bold")).pack(anchor="w", padx=5, pady=2)
        self.timer_panel = tk.Text(self.dev, height=6, width=58, bg="#1e1e1e", fg="#00ffff", font=("Consolas", 9))
        self.timer_panel.pack(padx=5, pady=2)

        # O-类：算子检查器
        tk.Label(self.dev, text="BodyInspector (O-类)", bg="#2d2d2d", fg="white", font=("Consolas", 10, "bold")).pack(anchor="w", padx=5, pady=2)
        self.body_panel = tk.Text(self.dev, height=10, width=58, bg="#1e1e1e", fg="#ff9900", font=("Consolas", 9))
        self.body_panel.pack(padx=5, pady=2)

        # E-类：事件追踪器
        tk.Label(self.dev, text="EventTracer (E-类)", bg="#2d2d2d", fg="white", font=("Consolas", 10, "bold")).pack(anchor="w", padx=5, pady=2)
        self.event_panel = tk.Text(self.dev, height=10, width=58, bg="#1e1e1e", fg="#ff5555", font=("Consolas", 9))
        self.event_panel.pack(padx=5, pady=2)

        # 控制按钮
        btn_frame = tk.Frame(self.dev, bg="#2d2d2d")
        btn_frame.pack(padx=5, pady=5)
        tk.Button(btn_frame, text="开始", command=self.start, bg="#4caf50", fg="white").pack(side=tk.LEFT, padx=2)
        tk.Button(btn_frame, text="暂停", command=self.pause, bg="#ff9800", fg="white").pack(side=tk.LEFT, padx=2)
        tk.Button(btn_frame, text="快照", command=self.do_snapshot, bg="#2196f3", fg="white").pack(side=tk.LEFT, padx=2)

    def start(self):
        self.running = True

    def pause(self):
        self.running = False

    def do_snapshot(self):
        self.engine.snapshot()
        self._log_event("SYSTEM", "Snapshot", "All bodies", "Snapshot taken")

    def _log_event(self, kind: str, subj: str, payload: str, color: str = "#ff5555"):
        line = f"[{time.time():.3f}] {kind} {subj} -> {payload}\n"
        self.event_panel.insert(tk.END, line)
        self.event_panel.see(tk.END)

    def _log_engine(self, text: str):
        self.engine_panel.insert(tk.END, f"[{time.time():.3f}] {text}\n")
        self.engine_panel.see(tk.END)

    def _log_timer(self, text: str):
        self.timer_panel.insert(tk.END, f"[{time.time():.3f}] {text}\n")
        self.timer_panel.see(tk.END)

    def _log_body(self, bid: str, text: str):
        self.body_panel.insert(tk.END, f"[{bid}] {text}\n")
        self.body_panel.see(tk.END)

    # ---- 业务可视化：卡片与连线 ----
    def _draw_card(self, bid: str, x: int, y: int, w: int = 150, h: int = 140):
        b = self.engine.bodies[bid]
        # 卡片外框
        self.canvas.create_rectangle(x, y, x + w, y + h, fill="#3a3a3a", outline="#666666", width=2, tags=(bid, "card"))
        # 标题栏
        self.canvas.create_rectangle(x, y, x + w, y + 28, fill="#444444", outline="", tags=(bid, "card"))
        self.canvas.create_text(x + 8, y + 14, anchor="w", text=f"{bid} [{b.role}]", fill="white", font=("Consolas", 10, "bold"), tags=(bid, "card"))
        # 定时徽章（右上角）
        if b.timers:
            self.canvas.create_oval(x + w - 24, y + 6, x + w - 8, y + 20, fill="#ff9800", outline="", tags=(bid, "timer"))
            self.canvas.create_text(x + w - 16, y + 12, text="T", fill="white", font=("Consolas", 8), tags=(bid, "timer"))
        # 输入端口（左侧）
        for i, s in enumerate(b.subscribe):
            yp = y + 40 + i * 22
            self.canvas.create_oval(x - 6, yp - 6, x + 6, yp + 6, fill="#00ff00", outline="", tags=(bid, "in_port"))
            self.canvas.create_text(x - 14, yp, anchor="e", text=s[:12], fill="#00ff00", font=("Consolas", 7), tags=(bid, "in_port"))
        # 输出端口（右侧）
        for i, s in enumerate(b.produce):
            yp = y + 40 + i * 22
            self.canvas.create_oval(x + w - 6, yp - 6, x + w + 6, yp + 6, fill="#ff5555", outline="", tags=(bid, "out_port"))
            self.canvas.create_text(x + w + 14, yp, anchor="w", text=s[:12], fill="#ff5555", font=("Consolas", 7), tags=(bid, "out_port"))
        # 六槽摘要（中部）
        slots = f"L:{len(b.L)} E:{len(b.E)} C:{len(b.C)} B:{len(b.B)} S:{len(b.S)} V:{len(b.V)}"
        self.canvas.create_text(x + w // 2, y + h - 60, text=slots, fill="#aaaaaa", font=("Consolas", 8), tags=(bid, "slots"))
        # 五段摘要（底部）
        self.canvas.create_text(x + w // 2, y + h - 40, text="收/路/调/算/发", fill="#888888", font=("Consolas", 8), tags=(bid, "stages"))
        # 测试点
        self.canvas.create_oval(x + w - 16, y + h - 20, x + w - 4, y + h - 6, fill="#ff00ff", outline="", tags=(bid, "test"))

    def _draw_connections(self):
        """画统一体之间的事件流连线（灰色贝塞尔近似为直线）"""
        self.canvas.delete("conn")
        for bid, b in self.engine.bodies.items():
            card = self.canvas.find_withtag(bid)
            if not card:
                continue
            # 取卡片右侧中心作为输出端
            x2 = self.canvas.coords(bid)[2]
            y2 = self.canvas.coords(bid)[1] + 70
            for s in b.produce:
                for target_id, target in self.engine.bodies.items():
                    if s in target.subscribe:
                        x1 = self.canvas.coords(target_id)[0]
                        y1 = self.canvas.coords(target_id)[1] + 70
                        self.canvas.create_line(x2, y2, x1, y1, fill="#444444", width=1, tags=("conn", bid, target_id))

    def _draw_particles(self):
        """粒子沿连线流动（业务可视化：事件流动）"""
        self.canvas.delete("particle")
        new_particles = []
        for p in self.particles:
            p["steps"] += 1
            if p["steps"] > p["total"]:
                continue
            t = p["steps"] / p["total"]
            x = p["x1"] + (p["x2"] - p["x1"]) * t
            y = p["y1"] + (p["y2"] - p["y1"]) * t
            cid = self.canvas.create_oval(x - 3, y - 3, x + 3, y + 3, fill=p["color"], outline="", tags=("particle",))
            new_particles.append(p)
        self.particles = new_particles

    def _emit_particle(self, from_bid: str, to_bid: str, color: str = "#00ffff"):
        """从一个卡片向另一个卡片发射一个粒子"""
        if from_bid not in self.engine.bodies or to_bid not in self.engine.bodies:
            return
        x1 = self.canvas.coords(from_bid)[2]
        y1 = self.canvas.coords(from_bid)[1] + 70
        x2 = self.canvas.coords(to_bid)[0]
        y2 = self.canvas.coords(to_bid)[1] + 70
        self.particles.append({"x1": x1, "y1": y1, "x2": x2, "y2": y2, "color": color, "steps": 0, "total": 30})

    # ---- 主循环（引擎 + 可视化同步） ----
    def _tick(self):
        if self.running:
            # 执行引擎一步
            self.engine.tick()
            self.engine.deliver()

            # N-类：引擎循环日志
            self._log_engine(f"Iter {self.engine.iteration}: queue={len(self.engine.queue)} timer_heap={len(self.engine.timer_heap)}")

            # T-类：定时器堆日志
            for item in self.engine.timer_heap:
                self._log_timer(f"{item[2]}/{item[3]} next={item[0]:.3f}")

            # O-类：BodyInspector（每张卡片状态）
            self.body_panel.delete("1.0", tk.END)
            for bid, b in self.engine.bodies.items():
                self._log_body(bid, f"L={len(b.L)} E={len(b.E)} S={len(b.S)} timers={len(b.timers)}")

            # 业务可视化：重绘卡片与连线
            self.canvas.delete("card", "in_port", "out_port", "slots", "stages", "test", "timer")
            positions = {
                "source": (50, 100),
                "calc": (350, 100),
                "sink": (650, 100),
            }
            for bid in self.engine.bodies:
                if bid in positions:
                    self._draw_card(bid, *positions[bid])
            self._draw_connections()

            # 产生粒子：source -> calc -> sink
            if self.engine.queue:
                for ev in self.engine.queue:
                    if ev.kind == "BarEvent":
                        self._emit_particle("source", "calc", "#00ff00")
                    elif ev.kind == "FactorEvent":
                        self._emit_particle("calc", "sink", "#ff5555")

            self._draw_particles()

        self.root.after(100, self._tick)

    def run(self):
        self.root.mainloop()


# ---------------------------------------------------------------------------
# 5. 主程序
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    eng = Engine()

    source = Body(
        id="source", role="源", version="1.0",
        subscribe=[], produce=["bar.000001"],
        timers=[("tick", 0.1, time.time() + 3.0, time.time() + 0.1)],
        fn=source_fn,
    )
    calc = Body(
        id="calc", role="算子", version="1.0",
        subscribe=["bar.000001"], produce=["factor.ma20"],
        timers=[], fn=calc_fn,
    )
    sink = Body(
        id="sink", role="汇", version="1.0",
        subscribe=["factor.ma20"], produce=[],
        timers=[], fn=sink_fn,
    )

    eng.register(source)
    eng.register(calc)
    eng.register(sink)

    wb = VisualWorkbench(eng)
    wb.run()
"""示例统一体：映射叶子、汇与定时消费体。"""

from __future__ import annotations

from engine.body import Body
from engine.envelope import new_event


class DemoMapper(Body):
    """示例映射体：把输入 n 加一后产出映射事件。"""

    def __init__(self):
        super().__init__(
            id="demo.mapper",
            subscribe=["demo.in"],
            produce=["demo.out"],
            state={"processed": 0},
            fn=self._map,
            label="示例映射体",
        )

    def _map(self, state, events):
        new_state = dict(state)
        out = []
        for event in events:
            n = event.payload.get("n", 0)
            subject = event.payload.get("subject", event.subject)
            new_state["processed"] = new_state.get("processed", 0) + 1
            out.append(
                new_event(
                    "Evt",
                    "demo.mapped",
                    subject,
                    {"n": n + 1, "subject": subject},
                )
            )
        return new_state, out


class DemoSink(Body):
    """示例汇：只累计计数与求和，不再产出事件。"""

    # 任务 11（P11/H27/B-2，doc B:73）生命周期钩子正例载具：可选 init/destroy
    # 体方法，声明门控见 contract.lifecycle（config/graph.py _run_lifecycle_init
    # 与 run.py System.shutdown）。计数与记录序均为实例属性、非 state 键——
    # 不进快照/序列化；未声明时两方法零触发，构造与 fn 行为零变更。

    def __init__(self):
        super().__init__(
            id="demo.sink",
            subscribe=["demo.out"],
            produce=[],
            state={"count": 0, "sum": 0},
            fn=self._sink,
            label="示例汇",
        )

    def init(self):
        """B-2 装配期钩子（恰一次）：计数并记记录序首项。"""
        self.init_calls = int(getattr(self, "init_calls", 0)) + 1
        if not hasattr(self, "lifecycle_order"):
            self.lifecycle_order = []
        self.lifecycle_order.append("init")

    def destroy(self):
        """B-2 关闭期钩子（恰一次）：计数。"""
        self.destroy_calls = int(getattr(self, "destroy_calls", 0)) + 1

    def _sink(self, state, events):
        new_state = dict(state)
        for event in events:
            new_state["count"] = new_state.get("count", 0) + 1
            new_state["sum"] = new_state.get("sum", 0) + int(event.payload.get("n", 0))
        return new_state, []


class HotspotScan(Body):
    """热点扫描子体：读输入 n，产出实体记录的 delta 事件。"""

    def __init__(self, body_id="hotspot.scan", label="热点扫描"):
        super().__init__(
            id=body_id,
            subscribe=["demo.in"],
            produce=["demo.delta"],
            state={"scanned": 0},
            fn=self._scan,
            label=label,
        )

    def _scan(self, state, events):
        new_state = dict(state)
        out = []
        for event in events:
            n = int((event.payload or {}).get("n", 0))
            subject = (event.payload or {}).get("subject", event.subject)
            new_state["scanned"] = new_state.get("scanned", 0) + 1
            out.append(
                new_event(
                    "Evt",
                    "demo.delta",
                    subject,
                    {"op": "put", "id": subject, "record": {"score": n}},
                )
            )
        return new_state, out


class HotspotScore(Body):
    """热点打分子体：订阅 delta，只统计打分次数，不产出事件。"""

    def __init__(self, body_id="hotspot.score", label="热点打分"):
        super().__init__(
            id=body_id,
            subscribe=["demo.delta"],
            produce=[],
            state={"scored": 0},
            fn=self._score,
            label=label,
        )

    def _score(self, state, events):
        new_state = dict(state)
        new_state["scored"] = new_state.get("scored", 0) + len(events)
        return new_state, []


class DemoClock(Body):
    """定时消费体：只统计收到的到时事件数量，不参与续订。"""

    def __init__(self):
        super().__init__(
            id="clock.heartbeat",
            subscribe=["timer.ticks"],
            produce=[],
            state={"ticks": 0},
            fn=self._count,
            label="心跳时钟体",
            filters={"timer.ticks": {"subject": ["clock.heartbeat"]}},
        )

    def _count(self, state, events):
        new_state = dict(state)
        new_state["ticks"] = new_state.get("ticks", 0) + len(events)
        return new_state, []

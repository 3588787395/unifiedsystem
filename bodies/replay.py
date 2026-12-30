"""回放归档体：承接引擎级 MetricEvent，按交易日下采样归档（R1 单一数据通道）。

任务 6（P0-2 单一数据通道）：原 run.py::_archive_replay 的帧归档迁到本订阅体。
引擎每轮在 iterate 尾部向 sys.metrics 发布 MetricEvent{source:"engine"}，
本体验证后按行情源进度（SourceProgressEvent）切日归档：跨日另起一日，
日与帧同刻创建，永不出现空帧日；上限 400 日（FIFO 淘汰最旧）。
"""

from __future__ import annotations

import time

from engine.body import Body

REPLAY_MAX_DAYS = 400


class ReplayBody(Body):
    """replay：数据管线体（spec.md:120，非平台组件，不带 sys. 前缀），只消费引擎级指标事件，归档精简帧遥测。"""

    def __init__(
        self,
        metrics_stream: str = "sys.metrics",
        max_days: int = REPLAY_MAX_DAYS,
        internal_streams=(),
    ):
        self.metrics_stream = str(metrics_stream)
        self.max_days = int(max_days)
        # 任务 4（P0-6 生命周期）：装配注入的内部平台流全集（含 sys.metrics）——
        # 回放帧流增量剔除口径（含 sys.lifecycle）。体模块不反向 import
        # config.graph（规避装配环与模块重量），由 run.py 以 INTERNAL_STREAMS
        # 注入；缺省仅 metrics_stream，原有行为不变。
        self.internal_streams = frozenset({self.metrics_stream}) | frozenset(
            internal_streams
        )
        super().__init__(
            id="replay",
            subscribe=[self.metrics_stream],
            produce=[],
            state={
                "days": [],
                "stream_names": [],
                "day": None,
                "progress": None,
                "last_pushed": None,
            },
            fn=self._apply,
            label="回放归档体",
        )
        # 归档是可再生缓存（由指标流重建）：不参与引擎快照（M5 同机制），
        # 恢复后保持现值；进程重启后按新流重建。
        self.snapshot_parts = lambda state: {}
        # 任务 12.7（③a）：DSL role 字面值（spec.md:120 数据管线体——非 doc C
        # §9 九体表行，回放另册注册，报告披露口径）
        self.dsl_role = "数据管线体"

    def _apply(self, state, events):
        new_state = dict(state)
        for event in events:
            if event.cat not in ("Cmd", "Evt"):
                continue
            payload = event.payload or {}
            source = str(payload.get("source") or "")
            if source == "engine":
                self._archive(new_state, payload)
            elif source == "data.market_source" and payload.get("metric") == "progress":
                new_state["progress"] = {
                    "index": int(payload.get("index", 0) or 0),
                    "date": str(payload.get("date") or ""),
                    "exhausted": bool(payload.get("exhausted", False)),
                }
        return (new_state, [])

    def _archive(self, state, payload):
        progress = state.get("progress") or {}
        index = int(progress.get("index", 0) or 0)
        if index <= 0 or bool(progress.get("exhausted")):
            return
        frame = self._frame(state, payload)
        days = list(state.get("days") or [])
        day = state.get("day")
        if day is None or int(day["index"]) != index:
            day = {
                "index": index,
                "date": str(progress.get("date") or ""),
                "start_iter": int(frame["iteration"]),
                "end_iter": int(frame["iteration"]),
                "frames": [frame],
            }
            days.append(day)
            if len(days) > self.max_days:
                days.pop(0)
            state["days"] = days
            state["day"] = day
            return
        day["end_iter"] = int(frame["iteration"])
        day["frames"].append(frame)
        state["days"] = days

    def _frame(self, state, payload):
        """精简帧：引擎帧计数 + 各流推送增量（内部指标流不计入）。"""
        pushed = dict(payload.get("stream_pushed") or {})
        # 任务 4（P0-6 生命周期）：内部平台流全集剔除（sys.metrics 由引擎
        # 载荷自排除/此处兜底，sys.lifecycle 同口径）——回放帧流增量不出现
        # 内部平台流（tests/test_telemetry_golden.py backtest.events 名单）。
        for name in list(pushed):
            if name in self.internal_streams:
                pushed.pop(name, None)
        prev = state.get("last_pushed")
        if prev is None:
            counts = dict(pushed)
        else:
            counts = {
                name: int(pushed.get(name, 0)) - int(prev.get(name, 0))
                for name in pushed
            }
        names = list(state.get("stream_names") or [])
        added = [name for name in counts if name not in names]
        if added:
            for name in added:
                names.append(name)
            for day in state.get("days") or []:
                for item in day["frames"]:
                    item["streams"] = list(item["streams"]) + [0] * len(added)
        state["stream_names"] = names
        state["last_pushed"] = pushed
        return {
            "iteration": int(payload.get("iteration", 0)),
            "events_in": int(payload.get("events_in", 0)),
            "deliveries": int(payload.get("deliveries", 0)),
            "fn_ms": float(payload.get("fn_ms", 0.0)),
            "snapshot_bytes": int(payload.get("snapshot_bytes", 0)),
            "backpressure": int(payload.get("backpressure", 0)),
            "timer_fired": int(payload.get("timer_fired", 0)),
            "graph_version": str(payload.get("graph_version", "")),
            "ts": time.time(),
            "streams": [int(counts.get(name, 0)) for name in names],
        }

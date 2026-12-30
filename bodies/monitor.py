"""遥测聚合体：订阅内部指标流，按 source 聚合最新遥测（R1 单一数据通道）。

任务 6（P0-2 单一数据通道）：端点不再直读引擎/总线/存储内部，只读本体的
状态槽；引擎级计数、行情源摘要、绩效摘要、各统一体 observe 摘要统一经由
sys.metrics 送达后在此聚合。
"""

from __future__ import annotations

from engine.body import Body


class MonitorBody(Body):
    """sys.metrics 的唯一聚合点：每个 source 只保留最新一份载荷。"""

    def __init__(self, metrics_stream: str = "sys.metrics", internal_streams=()):
        self.metrics_stream = str(metrics_stream)
        # 任务 4（P0-6 生命周期）：装配注入的内部平台流全集（含 sys.metrics）——
        # 引擎级指标载荷的水位行剔除口径（含 sys.lifecycle）。体模块不反向
        # import config.graph（规避装配环与模块重量），口径由 run.py 以
        # INTERNAL_STREAMS 注入；缺省仅 metrics_stream，原有行为不变。
        self.internal_streams = frozenset({self.metrics_stream}) | frozenset(
            internal_streams
        )
        super().__init__(
            id="sys.monitor",
            subscribe=[self.metrics_stream],
            produce=[],
            state={
                "engine": None,  # 引擎级 MetricEvent 载荷（最新一帧）
                "data_source": None,  # 行情源 SourceSummaryEvent 载荷
                "source_progress": None,  # 行情源 SourceProgressEvent 载荷
                "metrics_performance": None,  # 绩效体 MetricEvent 载荷
                "bodies": {},  # 各统一体 observe 摘要载荷（按 source 索引）
                "control_events": 0,  # Control 事件计数（Task 2 2.6 延期项迁移槽）
                "received": 0,
            },
            fn=self._apply,
            label="遥测聚合体",
        )
        # 不落盘（M5 同机制）：部件会内嵌引擎载荷的 fn_ms 墙钟浮点，破坏
        # store 确定性（xproc/恢复逐字节一致，tests/test_m6.py）；聚合态随
        # sys.metrics 通道每帧重建，control_events 由 _mount 重挂时结转。
        self.snapshot_parts = lambda state: {}

    def _apply(self, state, events):
        new_state = dict(state)
        received = int(new_state.get("received", 0))
        for event in events:
            if event.cat not in ("Cmd", "Evt"):
                continue
            payload = event.payload or {}
            source = str(payload.get("source") or "")
            if not source:
                continue
            received += 1
            if source == "engine":
                # 任务 4（P0-6 生命周期）：引擎仅自排除 sys.metrics（MF-R4-6），
                # 其余内部平台流（sys.lifecycle）的水位行在此统一剔除——
                # golden 基线 watermarks 行数/流名单不漂移
                # （tests/test_telemetry_golden.py）。
                new_state["engine"] = self._filter_engine_payload(payload)
            elif source == "data.market_source":
                metric = payload.get("metric")
                if metric == "progress":
                    new_state["source_progress"] = dict(payload)
                elif metric == "summary":
                    new_state["data_source"] = dict(payload)
                else:
                    self._record_body(new_state, source, payload)
            elif source == "metrics.performance":
                new_state["metrics_performance"] = dict(payload)
            else:
                self._record_body(new_state, source, payload)
        new_state["received"] = received
        return (new_state, [])

    @staticmethod
    def _record_body(state, source, payload):
        bodies = dict(state.get("bodies") or {})
        bodies[source] = dict(payload)
        state["bodies"] = bodies

    def _filter_engine_payload(self, payload):
        """引擎级载荷浅拷贝并剔除内部平台流水位行（任务 4，全口径见 __init__）。"""
        payload = dict(payload)
        watermarks = payload.get("watermarks")
        if isinstance(watermarks, list):
            payload["watermarks"] = [
                dict(item)
                for item in watermarks
                if str((item or {}).get("stream") or "")
                not in self.internal_streams
            ]
        return payload

    def record_control(self) -> int:
        """记账一条 Control 事件并返回累计数（Task 2 2.6 延期项核销）。

        control_events 计数自 System 过渡字段迁入本槽。控制事件在引擎外
        产生（HTTP 线程经 post_control_event 直推 sys.control），不经
        sys.metrics 通道，故不随 _apply 记账；由投递方持 System 锁同步
        调用（tests/test_control_events.py 钉死无拍即查的同步语义）。
        """
        count = int(self.state.get("control_events", 0)) + 1
        self.state["control_events"] = count
        return count

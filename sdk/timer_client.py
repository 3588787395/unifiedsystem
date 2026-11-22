"""定时器客户端与控制统一体：所有定时操作只落到引擎唯一 TimerHeap。"""

from __future__ import annotations

from engine.body import Body


class TimerClient:
    """最小定时器客户端：注册/改周期/取消直接调用引擎唯一堆。"""

    def __init__(self, timer=None):
        self.timer = timer

    def bind(self, timer):
        """绑定引擎的唯一定时器堆（装配期延迟注入）。"""
        self.timer = timer
        return self

    def _require(self):
        if self.timer is None:
            raise RuntimeError("TimerClient 尚未绑定定时器堆")
        return self.timer

    def register(self, body_id, kind, interval, end_time=None):
        """注册定时器，返回 TimerEntry。"""
        return self._require().register(body_id, kind, interval, end_time)

    def update(self, body_id, kind, interval=None, end_time=None) -> bool:
        """改周期/结束时间。"""
        return self._require().update(body_id, kind, interval, end_time)

    def cancel(self, body_id, kind) -> bool:
        """取消注册。"""
        return self._require().cancel(body_id, kind)


class TimerControlBody(Body):
    """把 Control 请求映射为定时操作：只读 payload 字段做自身业务判断。"""

    OPS = ("register", "update", "cancel")

    def __init__(self, client: TimerClient):
        self.client = client
        super().__init__(
            id="sys.timer.control",
            subscribe=["ctl"],
            produce=[],
            state={"applied": 0},
            fn=self._apply,
            label="定时控制体",
        )

    def _apply(self, state, events):
        new_state = dict(state)
        applied = int(new_state.get("applied", 0))
        for event in events:
            if event.cat not in ("Cmd", "Evt"):
                continue
            payload = event.payload or {}
            op = payload.get("op")
            if op not in self.OPS:
                continue
            body_id = payload.get("body_id", event.subject)
            kind = payload.get("kind", "clock.tick")
            try:
                if op == "register":
                    self.client.register(
                        body_id, kind, payload.get("interval", 1.0), payload.get("end_time")
                    )
                elif op == "update":
                    self.client.update(
                        body_id, kind, payload.get("interval"), payload.get("end_time")
                    )
                else:
                    self.client.cancel(body_id, kind)
            except (ValueError, RuntimeError):
                continue
            applied += 1
        new_state["applied"] = applied
        return new_state, []

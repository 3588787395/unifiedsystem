"""池相关的业务统一体：阈值信号体把 delta 分数或因子值转为池写命令。"""

from __future__ import annotations

from engine.body import Body
from engine.envelope import new_event


class SignalThresholdBody(Body):
    """阈值信号体：demo.delta 的 record.score 或 factor.value 的 |value|*100 达阈值时产 pool.command。

    通过 ``extra_streams`` 可同时订阅因子流；订阅列表按出现顺序去重。
    """

    def __init__(
        self,
        body_id="signal.threshold",
        threshold=2,
        label="阈值信号",
        extra_streams=None,
        base_streams=None,
    ):
        self.threshold = float(threshold)
        base = list(base_streams if base_streams is not None else ["demo.delta"])
        extras = [str(name) for name in (extra_streams or ())]
        subscribe = []
        for name in base + extras:
            if name not in subscribe:
                subscribe.append(name)
        super().__init__(
            id=body_id,
            subscribe=subscribe,
            produce=["pool.command"],
            state={"signals": 0},
            fn=self._signal,
            label=label,
        )
        self.out_kinds = ["pool.command"]

    def _signal(self, state, events):
        new_state = dict(state)
        signals = int(new_state.get("signals", 0))
        out = []
        for event in events:
            payload = event.payload or {}
            if event.kind == "factor.value" or "value" in payload:
                factor = str(payload.get("factor") or "factor")
                try:
                    value = float(payload.get("value", 0.0) or 0.0)
                except (TypeError, ValueError):
                    continue
                metric = abs(value) * 100.0
                if metric < self.threshold:
                    continue
                score = max(1, int(round(metric)))
                price = float(payload.get("price", 10.0) or 10.0)
                record = {
                    "score": score,
                    "price": round(price, 6),
                    "factor": factor,
                    "value": round(value, 8),
                }
                key = "signal:%s:%s:%s" % (payload.get("id") or event.subject, factor, score)
            else:
                record = payload.get("record") or {}
                try:
                    score = int(record.get("score", 0) or 0)
                except (TypeError, ValueError):
                    continue
                if float(score) < self.threshold:
                    continue
                price = payload.get("price") or record.get("price") or 10.0
                try:
                    price = float(price)
                except (TypeError, ValueError):
                    price = 10.0
                record = dict(record)
                record.setdefault("price", round(price, 6))
                key = "signal:%s:%s" % (payload.get("id") or event.subject, score)
            entity_id = str(payload.get("id") or event.subject)
            signals += 1
            out.append(
                new_event(
                    "Cmd",
                    "pool.command",
                    entity_id,
                    {
                        "op": "submit",
                        "id": entity_id,
                        "score": score,
                        "price": round(price, 6),
                        "record": record,
                    },
                    {
                        "body": self.id,
                        "idempotency_key": key,
                    },
                    ts=float(event.ts),
                )
            )
        new_state["signals"] = signals
        return new_state, out

    def stats(self) -> dict:
        return {
            "signals": int(self.state.get("signals", 0)),
            "threshold": self.threshold,
            "streams": list(self.subscribe),
        }

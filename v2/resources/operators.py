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
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable

BARS_STREAM = "market.bars"
FACTOR_STREAM = "factor.ma20"
WINDOW = 20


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


# ------------------------------------------------------------------ 资源表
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
        return make_factor_sink(params.get("path", "v2/artifacts/factor_ma20.jsonl"))
    raise KeyError(f"未注册的业务资源: {kind}")


RESOURCE_SCHEMAS: dict[str, dict[str, Any]] = {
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
}

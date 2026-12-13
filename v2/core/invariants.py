"""8 不变量（I1–I8）。冻结：改动需书面批准（v14.0 §2 元自锁）。

元统一体只允许依赖本模块定义的这些结构，不得引入其他语义。
"""
from __future__ import annotations

from typing import Any

# I1 统一体骨架（六项，恒定）：8 字段的结构容器
SKELETON: tuple[str, ...] = ("id", "role", "version", "contract", "state", "modules")

# I2 8 协议 FP1–FP8
PROTOCOLS: tuple[str, ...] = (
    "FP1_identity",
    "FP2_contract",
    "FP3_state",
    "FP4_subscribe",
    "FP5_produce",
    "FP6_timer",
    "FP7_describe",
    "FP8_selftest",
)
HEADLESS_PROTOCOLS: frozenset[str] = frozenset({"FP3_state", "FP4_subscribe", "FP5_produce", "FP6_timer"})

# I3 装配规则：必填检查 + 空槽跳过 + 槽位填入
ASSEMBLY_REQUIRED: frozenset[str] = frozenset({"FP1_identity", "FP2_contract", "FP7_describe", "FP8_selftest"})
ASSEMBLY_OPTIONAL: frozenset[str] = HEADLESS_PROTOCOLS

# I4 事件信封（8 字段）
ENVELOPE: tuple[str, ...] = ("id", "ts", "seq", "category", "kind", "subject", "payload", "meta")

# I5 流契约结构：schema / payloadSemantics / filter / partitionKey / backpressure
STREAM_FIELDS: tuple[str, ...] = ("schema", "payloadSemantics", "filter", "partitionKey", "backpressure")

# I6 定时注册结构
TIMER_REG: tuple[str, ...] = ("body_id", "kind", "interval", "end_time")

# I7 快照槽结构：body_id -> slot
SNAPSHOT_SLOT: tuple[str, ...] = ("body_id", "slot")

# I8 资源协议（8 方法）
RESOURCE_METHODS: tuple[str, ...] = (
    "key",
    "kind",
    "version",
    "paramSchema",
    "provides",
    "requires",
    "selfTest",
    "describe",
)


class InvariantViolation(RuntimeError):
    """运行时断言：8 不变量被破坏即崩溃（v14.0 L4）。"""


def assert_envelope(event: dict[str, Any]) -> None:
    missing = [f for f in ENVELOPE if f not in event]
    if missing:
        raise InvariantViolation(f"I4 事件信封缺字段: {missing}")


def assert_timer_registration(reg: dict[str, Any]) -> None:
    missing = [f for f in TIMER_REG if f not in reg]
    if missing:
        raise InvariantViolation(f"I6 定时注册缺字段: {missing}")

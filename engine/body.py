"""统一体：引擎唯一认识的节点类型，只有一种函数签名。"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Callable


@dataclass
class Body:
    """统一体描述：id、订阅/产出流、state、函数与展示标签。

    引擎只使用 id/subscribe/produce/state/fn/serialize/snapshot_parts；
    label 仅供展示；filters 是订阅方的流契约过滤声明（按 kind/subject 允许列表）。
    """

    id: str
    subscribe: list[str]
    produce: list[str]
    state: dict
    fn: Callable
    label: str = ""
    filters: dict[str, dict] = field(default_factory=dict)

    def serialize(self, state: dict) -> bytes:
        """确定性序列化 state 为字节，引擎按字节存取。"""
        return json.dumps(
            state,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        ).encode("utf-8")

    def state_bytes(self) -> bytes:
        """当前 state 的序列化字节。"""
        return self.serialize(self.state)

    def snapshot_parts(self, state: dict) -> dict[str, bytes]:
        """快照分片：默认只有本统一体一个 part，复合统一体可覆盖以展开子体。"""
        return {self.id: self.serialize(state)}

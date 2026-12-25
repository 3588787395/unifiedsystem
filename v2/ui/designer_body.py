"""TXT-36/57：设计器与注册表统一体（非外挂层）。

设计器画布是 state，用户操作是事件，渲染是产出；注册表同构运行在同一 Engine。
每一体均由 8 槽装配（assemble）生成真实 definition，过阵法/色身/模板校验后挂入主引擎，
并按引擎快照协议以 bytes 进出 state。
"""
from __future__ import annotations
import copy, json
from typing import Any

from ..meta.assemble import assemble

_FULL_MODULES = {k: True for k in ("subscribe", "produce", "timer", "snapshot", "observe", "view", "ui", "persist", "control")}
_UI = {"title": "title", "role": "role", "fn": "fn", "state": {"field": "state"},
       "in_port": {"field": "subscribe"}, "out_port": {"field": "produce"}}


class _UnifiedStateBody:
    """设计器/注册表共用生命周期：8 协议定义 + bytes 快照协议 + 迁移。"""
    id = ""
    role = ""
    version = "1.0.0"
    category = ""
    fn_ref = ""
    input_kind = ""
    state_schema = ""
    state_fields: list[str] = []
    subscribe: list[str] = []
    produce: list[str] = []
    timers: list[dict[str, Any]] = []
    params: dict[str, Any] = {}
    modules = dict(_FULL_MODULES)
    ui = dict(_UI)

    def __init__(self, workbench: Any) -> None:
        self.workbench = workbench
        self.state: dict[str, Any] = {}
        self.definition: dict[str, Any] = {}

    def body_config(self) -> dict[str, Any]:
        return {
            "id": self.id, "role": self.role, "version": self.version, "category": self.category,
            "fn": self.fn_ref, "effects": ["StateUpdate", "EventProduce"], "params": {},
            "modules": dict(self.modules),
            "state": {"schema": self.state_schema, "version": self.version, "fields": list(self.state_fields)},
            "subscribe": [{"stream": s, "filter": {"kind": self.input_kind}, "backpressure": "block"} for s in self.subscribe],
            "produce": [{"stream": s, "payload": "snapshot"} for s in self.produce],
            "timer": [], "children": [], "ui": copy.deepcopy(self.ui),
        }

    def bind_definition(self) -> dict[str, Any]:
        definition = assemble(self.body_config(), None)
        definition["fn"] = self.fn
        self.definition = definition
        return definition

    def snapshot_bytes(self) -> bytes:
        return json.dumps({"version": self.version, "state": self.state}, ensure_ascii=False, sort_keys=True).encode("utf-8")

    def preview_restore_bytes(self, raw: bytes) -> Any:
        if not isinstance(raw, (bytes, bytearray)):
            raise TypeError("快照恢复只接受 bytes")
        data = json.loads(bytes(raw).decode("utf-8"))
        if not isinstance(data, dict) or "state" not in data:
            raise ValueError("快照结构非法")
        return data["state"]

    def restore_bytes(self, raw: bytes) -> Any:
        self.state = self.preview_restore_bytes(raw)
        return self.state

    def snapshot(self) -> bytes:
        return self.snapshot_bytes()

    def restore(self, data: bytes) -> Any:
        return self.restore_bytes(data)

    def migrate(self, old_version: str, state: dict[str, Any]) -> dict[str, Any]:
        return copy.deepcopy(state)


class DesignerBody(_UnifiedStateBody):
    id = "workbench.designer"
    role = "设计角色"
    version = "1.0.0"
    category = "designer"
    fn_ref = "sdk.workbench.designer"
    input_kind = "DesignerCommand"
    state_schema = "workbench.designer.state"
    state_fields = ["commands", "last_action", "last_render"]
    subscribe = ["designer.commands"]
    produce = ["designer.render.frames"]

    def __init__(self, workbench: Any) -> None:
        super().__init__(workbench)
        self.state = {"commands": 0, "last_action": "", "last_render": {}}
        self.bind_definition()

    def fn(self, body: Any, event: dict[str, Any], engine: Any) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        if event.get("kind") != "DesignerCommand":
            return body.state, []
        p = event.get("payload") or {}
        action = str(p.get("action") or "")
        data = p.get("payload") if isinstance(p.get("payload"), dict) else {}
        result = body.workbench._designer_event_action(action, data)
        body.state = {"commands": int(body.state.get("commands", 0)) + 1,
                      "last_action": action, "last_render": result}
        return body.state, [{"stream": "designer.render.frames", "kind": "DesignerRenderFrame",
                             "payload": result}]


class RegistryBody(_UnifiedStateBody):
    id = "workbench.registry"
    role = "注册角色"
    version = "1.0.0"
    category = "registry"
    fn_ref = "sdk.workbench.registry"
    input_kind = "RegistryCommand"
    state_schema = "workbench.registry.state"
    state_fields = ["queries", "last_result"]
    subscribe = ["registry.commands"]
    produce = ["registry.results"]

    def __init__(self, workbench: Any) -> None:
        super().__init__(workbench)
        self.state = {"queries": 0, "last_result": {}}
        self.bind_definition()

    def fn(self, body: Any, event: dict[str, Any], engine: Any) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        if event.get("kind") != "RegistryCommand":
            return body.state, []
        query = str((event.get("payload") or {}).get("query") or "snapshot")
        result = body.workbench._registry_event_query(query)
        body.state = {"queries": int(body.state.get("queries", 0)) + 1, "last_result": result}
        return body.state, [{"stream": "registry.results", "kind": "RegistryResult",
                             "payload": result}]
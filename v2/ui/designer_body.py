"""TXT-36/57：设计器与注册表统一体（非外挂层）。

设计器画布是 state，用户操作是事件，渲染是产出；注册表同构运行在同一 Engine。
"""
from __future__ import annotations
import copy, json
from typing import Any

_FULL_MODULES = {k: True for k in ("subscribe", "produce", "timer", "snapshot", "observe", "view", "ui", "persist", "control")}


class DesignerBody:
    id = "workbench.designer"
    role = "设计角色"
    version = "1.0.0"
    category = "designer"
    subscribe = ["designer.commands"]
    produce = ["designer.render.frames"]
    timers: list[dict[str, Any]] = []
    params: dict[str, Any] = {}
    modules = dict(_FULL_MODULES)
    ui = {"title": "设计器", "role": "设计角色", "state": {"field": "state"}, "in_port": {"field": "subscribe"}, "out_port": {"field": "produce"}}

    def __init__(self, workbench: Any) -> None:
        self.workbench = workbench
        self.state: dict[str, Any] = {"commands": 0, "last_action": "", "last_render": {}}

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

    def snapshot(self) -> bytes:
        return json.dumps({"version": self.version, "state": self.state}, ensure_ascii=False, sort_keys=True).encode("utf-8")

    def restore(self, data: bytes) -> dict[str, Any]:
        self.state = json.loads(data.decode("utf-8")).get("state", {})
        return self.state

    @staticmethod
    def migrate(old_version: str, state: dict[str, Any]) -> dict[str, Any]:
        return copy.deepcopy(state)


class RegistryBody:
    id = "workbench.registry"
    role = "注册角色"
    version = "1.0.0"
    category = "registry"
    subscribe = ["registry.commands"]
    produce = ["registry.results"]
    timers: list[dict[str, Any]] = []
    params: dict[str, Any] = {}
    modules = dict(_FULL_MODULES)
    ui = {"title": "注册表", "role": "注册角色", "state": {"field": "state"}, "in_port": {"field": "subscribe"}, "out_port": {"field": "produce"}}

    def __init__(self, workbench: Any) -> None:
        self.workbench = workbench
        self.state: dict[str, Any] = {"queries": 0, "last_result": {}}

    def fn(self, body: Any, event: dict[str, Any], engine: Any) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        if event.get("kind") != "RegistryCommand":
            return body.state, []
        query = str((event.get("payload") or {}).get("query") or "snapshot")
        result = body.workbench._registry_event_query(query)
        body.state = {"queries": int(body.state.get("queries", 0)) + 1, "last_result": result}
        return body.state, [{"stream": "registry.results", "kind": "RegistryResult",
                             "payload": result}]

    def snapshot(self) -> bytes:
        return json.dumps({"version": self.version, "state": self.state}, ensure_ascii=False, sort_keys=True).encode("utf-8")

    def restore(self, data: bytes) -> dict[str, Any]:
        self.state = json.loads(data.decode("utf-8")).get("state", {})
        return self.state

    @staticmethod
    def migrate(old_version: str, state: dict[str, Any]) -> dict[str, Any]:
        return copy.deepcopy(state)

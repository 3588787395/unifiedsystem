"""TXT-36/57：设计器与注册表统一体（非外挂层）。

设计器画布是 state，用户操作是事件，渲染是产出；注册表同构运行在同一 Engine。
"""
from __future__ import annotations
from typing import Any


class DesignerBody:
    id = "workbench.designer"
    role = "设计角色"
    version = "1.0.0"
    subscribe = ["designer.commands"]
    produce = ["designer.render.frames"]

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


class RegistryBody:
    id = "workbench.registry"
    role = "注册角色"
    version = "1.0.0"
    subscribe = ["registry.commands"]
    produce = ["registry.results"]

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

"""配置线加载：YAML 目录 → 归一配置（元驱动表示）+ 流声明集合。

目录（v9.0 §4.1）：
    project.yaml           项目元信息
    events/*.yaml          事件字典
    streams/*.yaml         流契约
    bodies/<ns.key>/body.yaml  参数组（BodySpec）
本模块只读配置，不做任何校验判断（校验归阵法）。
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from ..core.protocol import OPTIONAL_FIELDS, REQUIRED_FIELDS


def _load(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        data = yaml.safe_load(handle) or {}
    if not isinstance(data, dict):
        raise ValueError(f"配置文件必须是映射: {path}")
    return data


def load_config(root: Path) -> dict[str, Any]:
    root = Path(root)
    project = _load(root / "project.yaml") if (root / "project.yaml").exists() else {}
    events = [_load(p) for p in sorted((root / "events").glob("*.yaml"))] if (root / "events").exists() else []
    streams = [_load(p) for p in sorted((root / "streams").glob("*.yaml"))] if (root / "streams").exists() else []
    bodies: list[dict[str, Any]] = []
    for path in sorted((root / "bodies").glob("*/body.yaml")):
        bodies.append(_load_body_node(path.parent, root))
    from .config_reuse import expand_bodies
    bodies = expand_bodies(root, bodies)
    bodies = [_normalise_tree(body, root) for body in bodies]
    # S6：默认关闭手写逃生口；只有 advanced:true + 有效审批记录才放行
    from ..seal.escape_gate import enforce_bodies
    enforce_bodies(root, bodies)
    return {
        "project": project,
        "visual_templates": project.get("visual_templates") or {},
        "events": events,
        "streams": streams,
        "bodies": bodies,
        "external_producers": external_producers(events),
    }


def external_producers(events: list[dict[str, Any]]) -> dict[str, str]:
    """引擎自身向流里发布会话事件（定时器 → engine.to_bus、运行时样本、配置变更）。

    这是配置里显式登记的上游生产者，不是隐式通道：阵法 R14 照样检查，
    没有登记就报“无上游产出者”。
    """
    out: dict[str, str] = {}
    for event in events:
        if event.get("producer") == "engine":
            for stream in event.get("streams") or []:
                out[stream] = str(event.get("kind", "engine"))
    return out


def _load_body_node(body_dir: Path, root: Path) -> dict[str, Any]:
    """递归加载配置树：bodies/<key>/body.yaml 与 bodies/<key>/children/<child>/body.yaml。

    目录子体与内联 children 不允许同时出现（否则结构二义，加载即拒绝）。
    """
    path = body_dir / "body.yaml"
    body = _load(path)
    body.setdefault("source", str(path.relative_to(root)))
    children_dir = body_dir / "children"
    if children_dir.is_dir():
        if body.get("children"):
            raise ValueError(f"配置体 {path.relative_to(root)} 同时声明内联 children 与 children/ 子目录")
        child_nodes: list[dict[str, Any]] = []
        for child_body_file in sorted(children_dir.glob("*/body.yaml")):
            child_nodes.append(_load_body_node(child_body_file.parent, root))
        if child_nodes:
            body["children"] = child_nodes
    return body


def _normalise_tree(body: dict[str, Any], path: Path) -> dict[str, Any]:
    node_path = (path / body["source"]) if body.get("source") else path
    out = _normalise(body, node_path)
    if isinstance(out.get("children"), list):
        out["children"] = [_normalise_tree(child, path) for child in out["children"]]
    return out


def _normalise(body: dict[str, Any], path: Path) -> dict[str, Any]:
    """补默认值 + 记录“声明字段集合”，供装配时检测第 9 字段。"""
    if "_declared_fields" in body:
        return body
    declared = set(body)
    body.setdefault("id", path.parent.name)
    body.setdefault("version", "1.0.0")
    body["_declared_fields"] = sorted(declared & (set(REQUIRED_FIELDS) | set(OPTIONAL_FIELDS)))
    return body


def declared_streams(config: dict[str, Any]) -> set[str]:
    return {s.get("name") for s in config.get("streams", []) if s.get("name")}


def stream_contracts(config: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {s["name"]: s for s in config.get("streams", []) if s.get("name")}


def event_kinds(config: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {e["kind"]: e for e in config.get("events", []) if e.get("kind")}

"""容器标注与校验：纯组织容器不得有本层 state/产出/定时，fn 必须是转发。"""

from __future__ import annotations

from dataclasses import dataclass, field

# 容器分类 A–I（模式库候选，仅是描述，引擎不读取）
CATEGORIES = ("A", "B", "C", "D", "E", "F", "G", "H", "I")


class ConfigError(Exception):
    """配置期错误：图 DSL 或容器标注非法。"""


@dataclass
class ContainerSpec:
    """容器标注：分类、名称、是否纯组织、本层 state schema 名、声明产出/定时。"""

    category: str
    name: str
    pure_organizer: bool
    local_state_schema: str | None = None
    produces: tuple = field(default_factory=tuple)
    timers: tuple = field(default_factory=tuple)


def container_from_dict(data) -> ContainerSpec:
    """把 DSL 中的容器段解析为 ContainerSpec。"""
    if not isinstance(data, dict):
        raise ConfigError("容器标注必须是 JSON 对象")
    category = str(data.get("category", ""))
    name = str(data.get("name", ""))
    if "pure" in data:
        pure = bool(data.get("pure"))
    else:
        pure = bool(data.get("pure_organizer", False))
    produces = tuple(data.get("produces") or ())
    timers = tuple(data.get("timers") or ())
    return ContainerSpec(
        category=category,
        name=name,
        pure_organizer=pure,
        local_state_schema=data.get("local_state_schema"),
        produces=produces,
        timers=timers,
    )


def _is_forwarder(body) -> bool:
    """fn 必须是转发：由 body.forward_only 或 fn.forward_only 标记。"""
    if getattr(body, "forward_only", False):
        return True
    return bool(getattr(getattr(body, "fn", None), "forward_only", False))


def validate_container(spec: ContainerSpec, body) -> list[str]:
    """校验容器标注；返回问题清单，存在违规时抛 ConfigError。"""
    issues = []
    if spec.category not in CATEGORIES:
        issues.append("容器分类必须是 A–I 之一: %r" % (spec.category,))
    if not spec.name:
        issues.append("容器必须声明名称")
    if spec.pure_organizer:
        if dict(body.state):
            issues.append("纯组织容器不得有本层 state")
        if body.produce:
            issues.append("纯组织容器不得有产出流")
        if spec.produces:
            issues.append("纯组织容器不得声明产出")
        if getattr(body, "timers", None) or spec.timers:
            issues.append("纯组织容器不得注册定时")
        if spec.local_state_schema:
            issues.append("纯组织容器不得声明本层 state schema")
        if not _is_forwarder(body):
            issues.append("纯组织容器的 fn 必须是转发（forward_only）")
    if issues:
        raise ConfigError(
            "容器 %s 违规: %s" % (spec.name or body.id, "；".join(issues))
        )
    return issues


def annotate(body, spec: ContainerSpec):
    """把容器标注挂到统一体上（仅展示与校验用，引擎不读取）。"""
    body.container = spec
    return body


def is_pure(body) -> bool:
    """是否为纯组织容器。"""
    spec = getattr(body, "container", None)
    return bool(spec is not None and spec.pure_organizer)

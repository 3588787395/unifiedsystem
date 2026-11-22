"""提升/降合（展开/折叠）迁移规划：state、订阅、定时、端口四类迁移与语义差异记录。

纯函数：只读取入参与统一体实例，返回可直接交给引擎 ``stage_graph`` 的
``seed_states`` 与定时器迁移清单；不修改任何统一体。
"""

from __future__ import annotations

import copy
import json
import os
import time

from config.ports import port_map
from sdk.composite import CompositeBody

DEFAULT_DIR = "artifacts/refactor"

SEMANTIC_DIFF = [
    "内聚↔解耦：折叠态父体 fn 内直接调用子体；展开态子体独立订阅、跨统一体经事件流",
    "快照边界：折叠态子体状态位于父 state.children；展开态每个子体各自独立 part",
    "定时：折叠态由父体代理注册 <child>::<kind>；展开态由子体直接注册 <kind>",
]

EQUIVALENCE = "折叠/展开外部事件序列等价（I11）"


def _source_state(source_table, body_id) -> dict | None:
    """取目标体应继承的 state：自身表内 state，或某父体 state.children 内的子体 state。"""
    body = source_table.get(body_id)
    if body is not None and isinstance(getattr(body, "state", None), dict):
        return body.state
    for parent_id in sorted(source_table):
        parent = source_table[parent_id]
        state = getattr(parent, "state", None)
        if not isinstance(state, dict):
            continue
        children = state.get("children")
        if isinstance(children, dict) and body_id in children:
            return children[body_id]
    return None


def _composite_state(body, source_table) -> dict | None:
    """目标复合体的 state：同 id 复用；折叠回转时从展开的独立子体收集。"""
    old = source_table.get(body.id)
    if old is not None and isinstance(getattr(old, "state", None), dict):
        state = old.state
        if isinstance(state.get("children"), dict):
            return copy.deepcopy(state)
    state = {"children": {}, "routed": 0, "unmatched": 0}
    found = False
    for child in body.children:
        child_state = _target_state(child, source_table)
        if child_state is not None:
            state["children"][child.id] = child_state
            found = True
    return state if found else None


def _target_state(body, source_table) -> dict | None:
    """目标统一体（叶或复合）的迁移 state，找不到返回 None。"""
    if isinstance(body, CompositeBody):
        return _composite_state(body, source_table)
    state = _source_state(source_table, body.id)
    return copy.deepcopy(state) if state is not None else None


def _subscription_map(bodies) -> dict:
    """统一体列表 → 订阅表（流名 → body_id 列表，按出现顺序）。"""
    subs: dict[str, list] = {}
    for body in bodies:
        for name in body.subscribe:
            subs.setdefault(str(name), []).append(body.id)
    return subs


def _needed_registrations(target_table, scope) -> dict:
    """目标侧所需定时注册：复合体代理或叶子 timer_specs，仅保留 scope 内 body_id。"""
    needed: dict[tuple[str, str], dict] = {}
    for body_id in sorted(target_table):
        body = target_table[body_id]
        regs = []
        if hasattr(body, "timer_registrations"):
            regs = list(body.timer_registrations() or [])
        if not regs:
            for spec in getattr(body, "timer_specs", []) or []:
                regs.append(
                    {
                        "body_id": body.id,
                        "kind": spec["kind"],
                        "interval": spec.get("interval", 1.0),
                        "end_time": spec.get("end_time"),
                    }
                )
        for reg in regs:
            body_ref = str(reg.get("body_id") or body.id)
            if body_ref not in scope:
                continue
            end_time = reg.get("end_time")
            needed[(body_ref, str(reg["kind"]))] = {
                "body_id": body_ref,
                "kind": str(reg["kind"]),
                "interval": float(reg.get("interval", 1.0)),
                "end_time": None if end_time is None else float(end_time),
            }
    return needed


def migrate_switch(source_table, target_bodies, registered, action) -> dict:
    """规划一次展开/折叠切换：返回 seed_states、定时迁移清单与记录。"""
    source_table = dict(source_table or {})
    target_table = {body.id: body for body in (target_bodies or [])}
    source_ids = set(source_table)
    target_ids = set(target_table)
    source_bodies = [source_table[key] for key in sorted(source_table)]
    target_body_list = [target_table[key] for key in sorted(target_table)]

    seed_states = {}
    byte_map = {}
    for body_id in sorted(target_table):
        state = _target_state(target_table[body_id], source_table)
        if state is None:
            continue
        seed_states[body_id] = state
        byte_map[body_id] = len(target_table[body_id].serialize(state))

    scope = (target_ids - source_ids) | (source_ids - target_ids)

    needed = _needed_registrations(target_table, scope)
    current = set()
    for item in registered or []:
        body_ref = str(item.get("body") or item.get("body_id") or "")
        kind = str(item.get("kind") or "")
        if body_ref in scope:
            current.add((body_ref, kind))

    cancel = sorted(current - set(needed))
    register = [needed[key] for key in sorted(needed) if key not in current]

    before_subs = _subscription_map(source_bodies)
    after_subs = _subscription_map(target_body_list)
    stream_diff = {}
    for name in sorted(set(before_subs) | set(after_subs)):
        before = before_subs.get(name, [])
        after = after_subs.get(name, [])
        if before != after:
            stream_diff[name] = {"before": before, "after": after}

    record = {
        "action": str(action),
        "version": "",
        "ts": 0.0,
        "bodies": {
            "added": sorted(target_ids - source_ids),
            "removed": sorted(source_ids - target_ids),
        },
        "state_migration": {
            "migrated": sorted(seed_states),
            "bytes": byte_map,
        },
        "subscription_migration": {"stream": stream_diff},
        "timer_migration": {
            "cancelled": [{"body_id": body_id, "kind": kind} for body_id, kind in cancel],
            "registered": register,
        },
        "port_map": port_map(source_bodies, target_body_list, action),
        "semantic_diff": list(SEMANTIC_DIFF),
        "equivalence": EQUIVALENCE,
    }
    return {
        "seed_states": seed_states,
        "cancel": list(cancel),
        "register": register,
        "record": record,
    }


def write_record(record, directory=DEFAULT_DIR) -> str:
    """把迁移记录写成确定性 JSON，文件名带毫秒时间戳；返回写入路径。"""
    if not isinstance(record, dict):
        raise ValueError("迁移记录必须是 dict")
    action = str(record.get("action") or "switch")
    directory = str(directory or DEFAULT_DIR)
    os.makedirs(directory, exist_ok=True)
    stamp = int(time.time() * 1000)
    path = os.path.join(directory, "refactor-%s-%d.json" % (action, stamp))
    text = json.dumps(record, sort_keys=True, indent=2, ensure_ascii=False)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)
    return path

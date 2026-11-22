"""实体状态存储原语：统一体 state 中实体集合的唯一更新入口。

所有函数都是纯函数：返回新的 state，不修改入参，结果只取决于入参。
统一体只能调用这些原语更新实体，不得自造合并规则。
"""

from __future__ import annotations

import copy
import hashlib
import json

# M2 唯一的实体状态 schema 版本
SCHEMA = "entity_store.v1"

# apply_delta 支持的写操作
OPS = ("put", "upsert", "patch", "remove")


def new_state() -> dict:
    """构造空实体状态：schema / 版本号 / 实体字典。"""
    return {"schema": SCHEMA, "version": 0, "entities": {}}


def _check_state(state) -> None:
    """校验实体状态结构，非法直接抛 ValueError。"""
    if not isinstance(state, dict):
        raise ValueError("实体状态必须是 dict")
    if state.get("schema") != SCHEMA:
        raise ValueError("未知实体状态 schema: %r" % (state.get("schema"),))
    if not isinstance(state.get("entities"), dict):
        raise ValueError("实体状态缺少 entities 字典")
    if not isinstance(state.get("version"), int):
        raise ValueError("实体状态 version 必须是整数")


def _check_id(entity_id) -> str:
    """实体 id 必须是非空字符串。"""
    if not isinstance(entity_id, str) or not entity_id:
        raise ValueError("实体 id 必须是非空字符串: %r" % (entity_id,))
    return entity_id


def _check_record(record) -> dict:
    """实体记录必须是 JSON 对象（dict）。"""
    if not isinstance(record, dict):
        raise ValueError("实体记录必须是 dict: %r" % (type(record).__name__,))
    return record


def _copy(state) -> dict:
    """深拷贝实体状态，保证纯函数不修改入参。"""
    return copy.deepcopy(state)


def _bump(state: dict) -> dict:
    """状态版本号加一（每次成功写操作一次）。"""
    state["version"] = int(state["version"]) + 1
    return state


def put(state, entity_id, record) -> dict:
    """整条覆盖写入实体；不存在则新建。"""
    _check_state(state)
    entity_id = _check_id(entity_id)
    record = _check_record(record)
    new_state_ = _copy(state)
    new_state_["entities"][entity_id] = copy.deepcopy(record)
    return _bump(new_state_)


def upsert(state, entity_id, record) -> dict:
    """合并字段写入实体：同名字段覆盖，其余保留；不存在则新建。"""
    _check_state(state)
    entity_id = _check_id(entity_id)
    record = _check_record(record)
    new_state_ = _copy(state)
    entities = new_state_["entities"]
    merged = dict(entities.get(entity_id) or {})
    merged.update(copy.deepcopy(record))
    entities[entity_id] = merged
    return _bump(new_state_)


def patch(state, entity_id, fields) -> dict:
    """按字段局部更新，实体不存在抛 ValueError。"""
    _check_state(state)
    entity_id = _check_id(entity_id)
    fields = _check_record(fields)
    entities = state["entities"]
    if entity_id not in entities:
        raise ValueError("实体不存在，无法 patch: %s" % entity_id)
    new_state_ = _copy(state)
    merged = dict(new_state_["entities"][entity_id])
    merged.update(copy.deepcopy(fields))
    new_state_["entities"][entity_id] = merged
    return _bump(new_state_)


def remove(state, entity_id) -> dict:
    """删除实体，实体不存在抛 ValueError。"""
    _check_state(state)
    entity_id = _check_id(entity_id)
    if entity_id not in state["entities"]:
        raise ValueError("实体不存在，无法 remove: %s" % entity_id)
    new_state_ = _copy(state)
    new_state_["entities"].pop(entity_id, None)
    return _bump(new_state_)


def apply_delta(state, delta) -> dict:
    """按 delta 描述应用一次写操作：op ∈ put/upsert/patch/remove。"""
    _check_state(state)
    if not isinstance(delta, dict):
        raise ValueError("delta 必须是 dict")
    op = delta.get("op")
    if op not in OPS:
        raise ValueError("未知 delta 操作: %r" % (op,))
    entity_id = _check_id(delta.get("id"))
    if op == "put":
        return put(state, entity_id, delta.get("record") or {})
    if op == "upsert":
        return upsert(state, entity_id, delta.get("record") or {})
    if op == "patch":
        fields = delta.get("fields")
        if fields is None:
            fields = delta.get("record") or {}
        return patch(state, entity_id, fields)
    return remove(state, entity_id)


def snapshot(state) -> dict:
    """返回实体状态的深拷贝，供只读展示或产出快照载荷。"""
    _check_state(state)
    return copy.deepcopy(state)


def entity_count(state) -> int:
    """当前实体数量。"""
    _check_state(state)
    return len(state["entities"])


def digest(state) -> str:
    """对排序后的实体状态做 sha256，用于确定性比较。"""
    _check_state(state)
    text = json.dumps(state, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def migrate(state, target_schema) -> dict:
    """版本迁移入口：M2 只支持当前 schema，未知 schema 抛 ValueError。"""
    _check_state(state)
    if target_schema != SCHEMA:
        raise ValueError("未知目标实体 schema: %r" % (target_schema,))
    return snapshot(state)

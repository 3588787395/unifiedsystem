"""六槽状态的字节级编解码（P1/P2 共用，不依赖引擎内部）。

设计口径（v22.0 S1–S6）：快照按 body_id 保存 bytes + version + hash；
引擎存取不解析 state；解码/版本校验在解释器/运行宿主侧完成。
本模块只做确定性编码：同一 SixSlotState 两次编码字节一致。
"""
from __future__ import annotations

import json
from typing import Any, Iterable

from .six_slot import SLOTS, SixSlotState
from .hash import sha256_bytes


class StateCodecError(ValueError):
    code = "DYN-CODEC-01"


def encode_state(state: SixSlotState | dict[str, Any]) -> bytes:
    if isinstance(state, SixSlotState):
        raw: dict[str, Any] = state.raw_slots()
    elif isinstance(state, dict):
        if set(state) != set(SLOTS):
            raise StateCodecError("state 必须是六槽结构 L/E/C/B/S/V")
        raw = {slot: state[slot] for slot in SLOTS}
        for slot in SLOTS:
            if not isinstance(raw[slot], dict):
                raise StateCodecError(f"槽 {slot} 必须是对象")
    else:
        raise TypeError(f"encode_state 只接受 SixSlotState/dict，得到 {type(state).__name__}")
    try:
        return json.dumps(raw, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                          allow_nan=False).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise StateCodecError(f"state 不可确定性 JSON 编码: {exc}") from exc


def decode_state(raw: bytes, *, body_id: str | None = None) -> SixSlotState:
    if not isinstance(raw, (bytes, bytearray)):
        raise TypeError("decode_state 只接受 bytes")
    try:
        data = json.loads(bytes(raw).decode("utf-8"))
    except Exception as exc:
        raise StateCodecError(f"state bytes 不是合法 JSON: {exc}") from exc
    if not isinstance(data, dict) or set(data) != set(SLOTS):
        raise StateCodecError("state bytes 必须是六槽对象 L/E/C/B/S/V")
    for slot in SLOTS:
        if not isinstance(data[slot], dict):
            raise StateCodecError(f"槽 {slot} 必须是对象")
    return SixSlotState(data, owner=body_id)


def state_hash(state: SixSlotState | dict[str, Any]) -> str:
    return sha256_bytes(encode_state(state))


def _version_key(version: str) -> tuple:
    if not isinstance(version, str) or not version.strip():
        raise StateCodecError("版本号必须是非空字符串")
    parts = []
    for piece in version.strip().split("."):
        if not piece.isdigit():
            raise StateCodecError(f"版本号段必须是数字: {version!r}")
        parts.append(int(piece))
    return tuple(parts)


def _migration_step(entry: Any, current_version: str) -> tuple[str, Any]:
    """规范化迁移条目：支持 {to, fn} / (to, fn) / 旧式直接到当前版本的可调用对象。"""
    if callable(entry):
        return current_version, entry
    if isinstance(entry, dict) and "to" in entry and callable(entry.get("fn")):
        to_version, fn = entry["to"], entry["fn"]
    elif isinstance(entry, (tuple, list)) and len(entry) == 2 and callable(entry[1]):
        to_version, fn = entry[0], entry[1]
    else:
        raise StateCodecError("迁移条目必须是 {to, fn} / (to, fn) 或可调用对象")
    if not isinstance(to_version, str) or not to_version:
        raise StateCodecError("迁移目标版本必须是非空字符串")
    _version_key(to_version)
    return to_version, fn


def restore_with_migrations(raw: bytes, version: str, current_version: str,
                            migrations: dict[str, Any] | None = None, *,
                            body_id: str | None = None) -> SixSlotState:
    """按版本链逐步执行迁移（纯字节/状态变换，不在引擎内）。

    迁移表按源版本索引，条目为 {to: 目标版本, fn: 变换} 或 (目标版本, 变换)，
    也兼容旧式可调用对象（表示从该版本一步迁移到 current_version）。
    规则：当前版本原样解码；旧快照必须完整走到 current_version，缺步骤/环/倒退拒绝；
    新于当前 schema 的快照拒绝恢复（S4/V6）。
    """
    if version == current_version:
        return decode_state(raw, body_id=body_id)
    if _version_key(version) > _version_key(current_version):
        raise StateCodecError(
            f"快照版本 {version} 高于当前 schema 版本 {current_version}，拒绝降级恢复")
    state = decode_state(raw, body_id=body_id)
    seen: list[str] = []
    cur = version
    table = migrations or {}
    for _ in range(64):
        if cur == current_version:
            return state
        if cur in seen:
            raise StateCodecError(f"版本迁移出现环: {' -> '.join([*seen, cur])}")
        seen.append(cur)
        if cur not in table:
            raise StateCodecError(f"缺少版本迁移: {cur} -> {current_version}")
        to_version, fn = _migration_step(table[cur], current_version)
        if to_version == cur:
            raise StateCodecError(f"版本迁移目标未推进: {cur} -> {to_version}")
        result = fn(state)
        state = result if isinstance(result, SixSlotState) else decode_state(result, body_id=body_id)
        cur = to_version
    raise StateCodecError("版本迁移步数超过上限（疑似迁移链环）")

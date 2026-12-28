"""v1.4 统一体 state 固定六槽（L/E/C/B/S/V）与固定原语。

唯一事实源：docs/deepseek_text_20261109_27e47a.txt
- 六槽：L 本地计算、E 实体、C 子体、B 绑定、S 统计、V 视图。
- 业务代码经固定原语读写槽；统计槽 O(1) 更新，直方图按固定桶计数。
- 槽归属 runner 创建的 BodyStateToken；跨体访问一律拒绝。
- 兼容旧算子：SixSlotState 将旧扁平键路由进对应槽，读时可按旧键回映。
"""
from __future__ import annotations

from bisect import bisect_left
from collections import OrderedDict
import copy
from typing import Any, Iterable

SLOTS: tuple[str, ...] = ("L", "E", "C", "B", "S", "V")
SLOT_NAMES = frozenset(SLOTS)


class StateOwnershipError(PermissionError):
    """跨体状态直接访问。"""


class PrimitiveViolation(ValueError):
    """固定原语使用违规（槽名/端口/折叠约束等）。"""


# 旧扁平字段 -> 六槽归属（只用于旧算子兼容适配，不改变槽语义）
_ENTITY_KEYS = frozenset({
    "store", "items", "candidates", "pending", "commands", "raise_queue", "settle_queue",
    "orders", "positions", "accounts", "balances", "inventory", "entities", "books",
    "signals", "quotes", "bars", "fills", "ledger", "records", "panels", "dirty",
})
_CHILD_KEYS = frozenset({"children", "child_states", "subbodies"})
_BIND_KEYS = frozenset({"bindings", "binding", "routes", "routing", "mappings", "providers", "sources"})
_STAT_KEYS = frozenset({
    "emitted", "skipped", "written", "count", "applied", "frames", "stage_ct", "last_seq",
    "dropped", "queued_total", "replayed", "requests", "passed", "failed", "total", "hits",
    "misses", "errors", "attempts", "sent", "received", "pushed", "produced", "consumed",
})
_VIEW_KEYS = frozenset({"view", "views", "rendered", "display", "projection", "summary"})


def route_slot(key: str) -> str:
    """旧扁平键到六槽的确定性路由。"""
    if key in _ENTITY_KEYS:
        return "E"
    if key in _CHILD_KEYS:
        return "C"
    if key in _BIND_KEYS:
        return "B"
    if key in _STAT_KEYS or key.startswith("stat_") or key.startswith("count_"):
        return "S"
    if key in _VIEW_KEYS:
        return "V"
    return "L"


class BodyStateToken:
    """runner 颁发的状态归属令牌：每次 fn 调用只允许访问自己的 state。"""

    __slots__ = ("body_id", "generation")

    def __init__(self, body_id: str, generation: int = 1) -> None:
        self.body_id = str(body_id)
        self.generation = int(generation)

    def __repr__(self) -> str:  # pragma: no cover - debug
        return f"BodyStateToken({self.body_id!r}, gen={self.generation})"


class SixSlotState(dict):
    """固定六槽 state。底层 dict 键恒为 L/E/C/B/S/V；旧扁平键通过路由兼容读写。"""

    def __init__(self, initial: Any = None, *, owner: str | None = None, strict: bool = False) -> None:
        super().__init__({k: {} for k in SLOTS})
        object.__setattr__(self, "_owner", str(owner) if owner is not None else None)
        object.__setattr__(self, "_strict", bool(strict))
        if initial is None:
            return
        if isinstance(initial, SixSlotState):
            object.__setattr__(self, "_owner", initial._owner if owner is None else owner)
            for k in SLOTS:
                dict.__setitem__(self, k, copy.deepcopy(initial.raw_slot(k)))
            return
        if isinstance(initial, dict) and set(initial) == SLOT_NAMES:
            for k in SLOTS:
                v = initial.get(k)
                dict.__setitem__(self, k, copy.deepcopy(v) if isinstance(v, dict) else {})
            return
        if isinstance(initial, dict):
            for k, v in initial.items():
                self[k] = copy.deepcopy(v)
            return
        raise TypeError(f"SixSlotState 只接受 dict/None，得到 {type(initial).__name__}")

    # ---- 槽 API ----
    def owner_of(self) -> str | None:
        return object.__getattribute__(self, "_owner")

    def bind_owner(self, body_id: str) -> "SixSlotState":
        object.__setattr__(self, "_owner", str(body_id))
        return self

    def require_owner(self, actor: str | BodyStateToken | None) -> None:
        owner = self.owner_of()
        if owner is None:
            return
        aid = actor.body_id if isinstance(actor, BodyStateToken) else str(actor or "")
        if aid != owner:
            raise StateOwnershipError(f"跨体状态访问被拒绝: owner={owner} actor={aid or '<none>'}")

    def raw_slot(self, slot: str) -> dict[str, Any]:
        if slot not in SLOT_NAMES:
            raise PrimitiveViolation(f"未知六槽: {slot!r}")
        return dict.__getitem__(self, slot)

    def raw_slots(self) -> dict[str, dict[str, Any]]:
        return {k: dict.__getitem__(self, k) for k in SLOTS}

    def axis(self, key: str) -> str:
        """某旧键当前所在槽（用于六槽视图与路由校验）。"""
        if key in SLOT_NAMES:
            return key
        for slot in SLOTS:
            if key in dict.__getitem__(self, slot):
                return slot
        return route_slot(key)

    def legacy_view(self) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for slot in SLOTS:
            out.update(dict.__getitem__(self, slot))
        return out

    def is_empty_all(self) -> bool:
        return all(not dict.__getitem__(self, k) for k in SLOTS)

    # ---- dict 兼容层（旧算子只读/写旧键；JSON 始终导出六槽） ----
    def __getitem__(self, key: str) -> Any:
        if key in SLOT_NAMES:
            return dict.__getitem__(self, key)
        for slot in SLOTS:
            cell = dict.__getitem__(self, slot)
            if key in cell:
                return cell[key]
        raise KeyError(key)

    def __setitem__(self, key: str, value: Any) -> None:
        if key in SLOT_NAMES:
            if not isinstance(value, dict):
                raise PrimitiveViolation(f"六槽 {key} 必须是 dict")
            super().__setitem__(key, value)
            return
        slot = self.axis(key)
        frozen = dict.__getitem__(self, slot)
        frozen[key] = value

    def __delitem__(self, key: str) -> None:
        if key in SLOT_NAMES:
            raise PrimitiveViolation("不得删除六槽")
        for slot in SLOTS:
            cell = dict.__getitem__(self, slot)
            if key in cell:
                del cell[key]
                return
        raise KeyError(key)

    def __contains__(self, key: object) -> bool:
        if not isinstance(key, str):
            return False
        if key in SLOT_NAMES:
            return True
        return any(key in dict.__getitem__(self, s) for s in SLOTS)

    def get(self, key: str, default: Any = None) -> Any:
        if key in SLOT_NAMES:
            return dict.__getitem__(self, key)
        for slot in SLOTS:
            cell = dict.__getitem__(self, slot)
            if key in cell:
                return cell[key]
        return default

    def setdefault(self, key: str, default: Any = None) -> Any:
        if key in SLOT_NAMES:
            return dict.__getitem__(self, key)
        for slot in SLOTS:
            cell = dict.__getitem__(self, slot)
            if key in cell:
                return cell[key]
        self[key] = default
        return default

    def pop(self, key: str, *default: Any) -> Any:
        if key in SLOT_NAMES:
            raise PrimitiveViolation("不得弹出六槽")
        for slot in SLOTS:
            cell = dict.__getitem__(self, slot)
            if key in cell:
                return cell.pop(key)
        if default:
            return default[0]
        raise KeyError(key)

    def update(self, *args: Any, **kwargs: Any) -> None:  # type: ignore[override]
        if args:
            other = args[0]
            items = other.items() if hasattr(other, "items") else other
            for k, v in items:
                self[k] = v
        for k, v in kwargs.items():
            self[k] = v

    def __eq__(self, other: object) -> bool:
        if isinstance(other, SixSlotState):
            return all(dict.__getitem__(self, k) == dict.__getitem__(other, k) for k in SLOTS)
        if isinstance(other, dict):
            if set(other) == SLOT_NAMES:
                return all(dict.__getitem__(self, k) == other.get(k) for k in SLOTS)
            return self.legacy_view() == other
        return False

    def __ne__(self, other: object) -> bool:
        return not self.__eq__(other)

    def __bool__(self) -> bool:
        return not self.is_empty_all()

    def __len__(self) -> int:
        return len(self.legacy_view())

    def keys(self):  # JSON / 六槽导出用
        return [k for k in SLOTS]

    def items(self):  # JSON encoder 调用 items() -> 始终导出六槽
        return [(k, dict.__getitem__(self, k)) for k in SLOTS]

    def values(self):
        return [dict.__getitem__(self, k) for k in SLOTS]

    def __iter__(self):
        # 旧算子/测试按扁平键遍历；JSON 序列化仍由 items() 输出六槽
        return iter(self.legacy_view())

    def copy(self) -> "SixSlotState":
        return SixSlotState(self, owner=self.owner_of())

    def __deepcopy__(self, memo: dict[int, Any]) -> "SixSlotState":
        return SixSlotState(copy.deepcopy(self.raw_slots(), memo), owner=self.owner_of())


# ---- 固定原语（v1.4 §5） ----
def put(state: SixSlotState | dict[str, Any], slot: str, key: str, value: Any, *, actor: str | BodyStateToken | None = None) -> None:
    """定点写：只替换指定槽内的 key。"""
    if slot not in SLOT_NAMES:
        raise PrimitiveViolation(f"put 槽非法: {slot!r}")
    if not isinstance(key, str) or not key:
        raise PrimitiveViolation("put key 必须是非空字符串")
    if isinstance(state, SixSlotState):
        state.require_owner(actor)
        state.raw_slot(slot)[key] = value
    else:
        state.setdefault(slot, {})[key] = value


def remove(state: SixSlotState | dict[str, Any], slot: str, key: str, *, actor: str | BodyStateToken | None = None) -> bool:
    if slot not in SLOT_NAMES:
        raise PrimitiveViolation(f"remove 槽非法: {slot!r}")
    if isinstance(state, SixSlotState):
        state.require_owner(actor)
        return state.raw_slot(slot).pop(key, None) is not None or key not in state.raw_slot(slot)
    cell = state.setdefault(slot, {})
    if key in cell:
        del cell[key]
    return True


def apply_delta(state: SixSlotState | dict[str, Any], slot: str, delta: dict[str, Any], *, actor: str | BodyStateToken | None = None) -> None:
    """增量写：按 delta 更新槽内已有字段；不允许整槽合并自造对象。"""
    if slot not in SLOT_NAMES or not isinstance(delta, dict):
        raise PrimitiveViolation("apply_delta 需要合法槽与 dict delta")
    if isinstance(state, SixSlotState):
        state.require_owner(actor)
        cell = state.raw_slot(slot)
    else:
        cell = state.setdefault(slot, {})
    for k, v in delta.items():
        if isinstance(v, dict) and "delta" in v and isinstance(cell.get(k), (int, float)):
            cell[k] = cell[k] + v["delta"]
        else:
            cell[k] = v


def upsert(state: SixSlotState | dict[str, Any], slot: str, key: str, value: Any, *, id_field: str = "id",
           actor: str | BodyStateToken | None = None) -> str:
    """集合幂等 upsert：槽内 key 为 list 时按 id_field 替换/追加；dict 时按键写。返回 upserted。"""
    if slot not in SLOT_NAMES:
        raise PrimitiveViolation(f"upsert 槽非法: {slot!r}")
    cell = state.raw_slot(slot) if isinstance(state, SixSlotState) else state.setdefault(slot, {})
    if isinstance(state, SixSlotState):
        state.require_owner(actor)
    bucket = cell.setdefault(key, [])
    if isinstance(bucket, list):
        ident = value.get(id_field) if isinstance(value, dict) else value
        for i, row in enumerate(bucket):
            row_id = row.get(id_field) if isinstance(row, dict) else row
            if row_id == ident:
                bucket[i] = value
                return "updated"
        bucket.append(value)
        return "inserted"
    if isinstance(bucket, dict) and isinstance(value, dict):
        bucket.update(value)
        return "updated"
    cell[key] = value
    return "replaced"


def transition(state: SixSlotState | dict[str, Any], key: str, event: str, transitions: Iterable[Any], *,
               slot: str = "L", actor: str | BodyStateToken | None = None) -> str:
    """状态机显式迁移：只接受声明在 transitions 内的边，非法边抛错。"""
    if slot not in SLOT_NAMES:
        raise PrimitiveViolation(f"transition 槽非法: {slot!r}")
    if isinstance(state, SixSlotState):
        state.require_owner(actor)
        cell = state.raw_slot(slot)
    else:
        cell = state.setdefault(slot, {})
    cur = cell.get(key)
    target = None
    for tr in transitions:
        if isinstance(tr, dict) and tr.get("from") == cur and tr.get("event") == event:
            target = tr.get("to"); break
        if isinstance(tr, (list, tuple)) and len(tr) == 3 and tr[0] == cur and tr[1] == event:
            target = tr[2]; break
    if target is None:
        raise PrimitiveViolation(f"非法状态迁移: {cur!r} --{event}--> ?")
    cell[key] = target
    return str(target)


def _stats_cell(state: SixSlotState | dict[str, Any], *, actor: str | BodyStateToken | None = None) -> dict[str, Any]:
    if isinstance(state, SixSlotState):
        state.require_owner(actor)
        return state.raw_slot("S")
    return state.setdefault("S", {})


def stat_inc(state: SixSlotState | dict[str, Any], name: str, delta: int = 1, *, actor: str | BodyStateToken | None = None) -> int:
    s = _stats_cell(state, actor=actor)
    obj = s.get(name)
    if isinstance(obj, dict) and obj.get("kind") == "counter":
        obj["value"] = int(obj.get("value", 0)) + int(delta)
        return obj["value"]
    n = int(s.get(name, 0) if not isinstance(obj, dict) else 0) + int(delta)
    s[name] = n
    return n


def stat_add(state: SixSlotState | dict[str, Any], name: str, delta: float, *, actor: str | BodyStateToken | None = None) -> float:
    s = _stats_cell(state, actor=actor)
    obj = s.get(name)
    if isinstance(obj, dict) and obj.get("kind") == "gauge":
        obj["value"] = float(obj.get("value", 0.0)) + float(delta)
        obj["updates"] = int(obj.get("updates", 0)) + 1
        return obj["value"]
    v = float(s.get(name, 0.0)) + float(delta)
    s[name] = v
    return v


def stat_gauge(state: SixSlotState | dict[str, Any], name: str, value: float, *, actor: str | BodyStateToken | None = None) -> dict[str, Any]:
    s = _stats_cell(state, actor=actor)
    obj = {"kind": "gauge", "value": float(value), "updates": int((s.get(name) or {}).get("updates", 0) if isinstance(s.get(name), dict) else 0) + 1}
    s[name] = obj
    return obj


def stat_observe(state: SixSlotState | dict[str, Any], name: str, value: float,
                 bounds: Iterable[float] | None = None, *, actor: str | BodyStateToken | None = None) -> dict[str, Any]:
    """O(1) 观测直方图：固定桶边界，每样本只做一次 bisect + 桶计数递增。"""
    s = _stats_cell(state, actor=actor)
    edges = list(bounds) if bounds is not None else [0.0, 1.0, 2.0, 5.0, 10.0, 20.0, 50.0, 100.0, 200.0, 500.0, 1000.0]
    obj = s.get(name)
    if not isinstance(obj, dict) or obj.get("kind") != "histogram":
        obj = {"kind": "histogram", "bounds": edges, "bins": [0] * (len(edges) + 1), "count": 0,
               "sum": 0.0, "min": None, "max": None}
        s[name] = obj
    elif obj.get("bounds") != edges:
        raise PrimitiveViolation(f"直方图 {name} 桶边界固定，不允许运行期改动")
    v = float(value)
    idx = bisect_left(obj["bounds"], v)
    obj["bins"][idx] += 1
    obj["count"] += 1
    obj["sum"] = float(obj["sum"]) + v
    obj["min"] = v if obj["min"] is None else min(obj["min"], v)
    obj["max"] = v if obj["max"] is None else max(obj["max"], v)
    return obj


def stat_histogram_count(obj: dict[str, Any], lo: float, hi: float) -> int:
    """按固定桶求和返回 O(桶数) 计数；查询不重扫样本。"""
    bounds = obj.get("bounds") or []
    bins = obj.get("bins") or []
    total = 0
    for i, c in enumerate(bins):
        left = float("-inf") if i == 0 else bounds[i - 1]
        right = float("inf") if i == len(bounds) else bounds[i]
        if right >= lo and left <= hi and (right > lo and left < hi):
            total += int(c)
    return total


def emit(declared_outputs: Iterable[str], port: str, kind: str, payload: dict[str, Any], *, subject: str = "") -> dict[str, Any]:
    """唯一 emit：只允许发往 Body 定义里已声明的 produce 端口。"""
    declared = set(declared_outputs)
    if port not in declared:
        raise PrimitiveViolation(f"emit 到未声明端口 {port!r}; 已声明={sorted(declared)}")
    return {"stream": port, "kind": str(kind or "Out"), "payload": dict(payload or {}), "subject": subject}


def call_child(folded_children: Iterable[str], child_id: str, fn: Any, state: Any = None, event: dict[str, Any] | None = None) -> Any:
    """只有构造期折叠的子体才允许同步 call_child；未折叠走事件流。"""
    if child_id not in set(folded_children):
        raise PrimitiveViolation(f"call_child 仅限折叠子体: {child_id!r}")
    if not callable(fn):
        raise PrimitiveViolation("call_child fn 不可调用")
    return fn(state, event or {})


class PrimitiveContext:
    """绑定单个 Body 的固定原语上下文（含 timer 路由与端口白名单）。"""

    def __init__(self, body_id: str, state: SixSlotState | dict[str, Any], *, declared_outputs: Iterable[str] = (),
                 folded_children: Iterable[str] = (), timer: Any = None, generation: int = 1) -> None:
        self.token = BodyStateToken(body_id, generation)
        self.state = state
        if isinstance(state, SixSlotState):
            if state.owner_of() is None:
                state.bind_owner(body_id)
            state.require_owner(self.token)
        self.declared_outputs = tuple(declared_outputs)
        self.folded_children = tuple(folded_children)
        self.timer = timer
        self._timers: "OrderedDict[str, dict[str, Any]]" = OrderedDict()

    def put(self, slot: str, key: str, value: Any) -> None: put(self.state, slot, key, value, actor=self.token)
    def apply_delta(self, slot: str, delta: dict[str, Any]) -> None: apply_delta(self.state, slot, delta, actor=self.token)
    def remove(self, slot: str, key: str) -> bool: return remove(self.state, slot, key, actor=self.token)
    def upsert(self, slot: str, key: str, value: Any, **kw: Any) -> str: return upsert(self.state, slot, key, value, actor=self.token, **kw)
    def transition(self, key: str, event: str, transitions: Iterable[Any], *, slot: str = "L") -> str:
        return transition(self.state, key, event, transitions, slot=slot, actor=self.token)
    def stat_inc(self, name: str, delta: int = 1) -> int: return stat_inc(self.state, name, delta, actor=self.token)
    def stat_add(self, name: str, delta: float) -> float: return stat_add(self.state, name, delta, actor=self.token)
    def stat_gauge(self, name: str, value: float) -> dict[str, Any]: return stat_gauge(self.state, name, value, actor=self.token)
    def stat_observe(self, name: str, value: float, bounds: Iterable[float] | None = None) -> dict[str, Any]:
        return stat_observe(self.state, name, value, bounds, actor=self.token)
    def emit(self, port: str, kind: str, payload: dict[str, Any], *, subject: str = "") -> dict[str, Any]:
        return emit(self.declared_outputs, port, kind, payload, subject=subject or self.token.body_id)
    def call_child(self, child_id: str, fn: Any, state: Any = None, event: dict[str, Any] | None = None) -> Any:
        return call_child(self.folded_children, child_id, fn, state, event)
    def register_timer(self, timer_id: str, interval: float, *, kind: str = "TimerEvent", end_time: float | None = None, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        if not timer_id or float(interval) <= 0:
            raise PrimitiveViolation("register_timer 需要 timer_id 且 interval>0")
        rec = {"id": timer_id, "interval": float(interval), "kind": kind, "end_time": end_time, "payload": dict(payload or {})}
        self._timers[timer_id] = rec
        if self.timer is not None:
            self.timer.register(f"{self.token.body_id}:{timer_id}", kind, float(interval), float("inf") if end_time is None else float(end_time), 0.0)
        return rec
    def update_timer(self, timer_id: str, *, interval: float | None = None, payload: dict[str, Any] | None = None, end_time: float | None = None) -> dict[str, Any]:
        if timer_id not in self._timers:
            raise PrimitiveViolation(f"update_timer 未注册: {timer_id!r}")
        rec = self._timers[timer_id]
        if interval is not None: rec["interval"] = float(interval)
        if payload is not None: rec["payload"] = dict(payload)
        if end_time is not None: rec["end_time"] = end_time
        return rec
    def cancel_timer(self, timer_id: str) -> bool:
        if timer_id not in self._timers:
            return False
        self._timers.pop(timer_id)
        if self.timer is not None and hasattr(self.timer, "cancel"):
            try: self.timer.cancel(f"{self.token.body_id}:{timer_id}")
            except Exception: pass
        return True
    def timers(self) -> dict[str, dict[str, Any]]:
        return {k: copy.deepcopy(v) for k, v in self._timers.items()}

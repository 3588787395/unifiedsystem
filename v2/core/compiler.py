"""配置树 → 不可变 ExecutionPlan（P2 编译器，严格语义）。

与旧 `meta/assemble.py` 的启发式 flatten 不同：
- 保留父子层级；折叠子体不注册为引擎 unit，其状态归父体 C 槽，供 call_child 执行；
  展开子体注册为独立 unit，拥有独立订阅/定时/快照槽；
- 纯组织容器必须有显式转发映射 `forward_map`，并在全维端口契约等价（流/schema/
  payloadSemantics/filter/partitionKey/backpressure/version/写入口/快照边界）时消除；
  不等价一律 `CMP-PURE-01` 拒绝，绝不静默广播/降级；
- 全局 id 唯一、嵌套深度 ≤4、层容量 K2/L8/M18/N32；
- 产物是确定性 JSON（plan_hash = sha256(canonical(plan))）。

错误码：
    CMP-ID-01       id 缺失/全局重复
    CMP-NEST-01     子体结构非法
    CMP-NEST-02     嵌套深度 > 4
    CMP-NEST-03     单层子体数超过 K2/L8/M18/N32
    CMP-PORT-01     subscribe/produce/timer 结构非法
    CMP-PURE-01     纯组织容器不满足消除等价条件（拒绝，不静默保留/广播）
    CMP-PURE-02     纯组织容器含折叠子体/本层功能，无法零成本消除
    CMP-CYCLE-01    双向订阅环缺少延迟统一体（E8 / R9）
    CMP-MOD-01      模块开关非法/关闭模块仍声明对应内容（零成本关闭）
"""
from __future__ import annotations

import copy
from dataclasses import dataclass
from typing import Any

from .hash import canonical, sha256_bytes

MAX_DEPTH = 4
CAPACITY_BY_DEPTH = {1: 2, 2: 8, 3: 18, 4: 32}
PURE_MARKER_KEYS = ("pure", "pure_organizer")
MODULE_KEYS = ("subscribe", "produce", "timer", "children", "snapshot",
               "migration", "observe", "view", "ui", "persist", "control")


class CompileError(ValueError):
    def __init__(self, code: str, where: str, message: str) -> None:
        self.code = code
        self.where = where
        super().__init__(f"{code} @ {where}: {message}")


@dataclass(frozen=True)
class ExecutionPlan:
    graph_version: int
    plan_hash: str
    units: tuple[dict[str, Any], ...]
    hierarchy: tuple[dict[str, Any], ...]
    subscriptions: tuple[dict[str, Any], ...]
    timers: tuple[dict[str, Any], ...]
    port_maps: tuple[dict[str, Any], ...]
    eliminations: tuple[dict[str, Any], ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "graph_version": self.graph_version,
            "plan_hash": self.plan_hash,
            "units": list(self.units),
            "hierarchy": list(self.hierarchy),
            "subscriptions": list(self.subscriptions),
            "timers": list(self.timers),
            "port_maps": list(self.port_maps),
            "eliminations": list(self.eliminations),
        }


def _fail(code: str, where: str, message: str) -> None:
    raise CompileError(code, where, message)


# ---------------------------------------------------------------- 结构归一
def _port_items(body: dict[str, Any], field: str, where: str) -> list[dict[str, Any]]:
    raw = body.get(field)
    if raw is None:
        return []
    if isinstance(raw, dict) and "streams" in raw:
        raw = raw.get("streams")
    if not isinstance(raw, list):
        _fail("CMP-PORT-01", f"{where}.{field}", "端口声明必须是数组或 {streams: []}")
    out: list[dict[str, Any]] = []
    for i, item in enumerate(raw):
        wi = f"{where}.{field}[{i}]"
        if isinstance(item, str):
            item = {"stream": item}
        if not isinstance(item, dict):
            _fail("CMP-PORT-01", wi, "端口项必须是对象或流名字符串")
        stream = item.get("stream")
        if not isinstance(stream, str) or not stream:
            _fail("CMP-PORT-01", wi, "端口项缺 stream")
        if field == "subscribe":
            allowed = {"stream", "filter", "backpressure"}
            extra = set(item) - allowed
            if extra:
                _fail("CMP-PORT-01", wi, f"subscribe 未知键: {sorted(extra)}")
            bp = item.get("backpressure")
            if bp not in (None, "block", "drop", "alert"):
                _fail("CMP-PORT-01", wi, f"非法 backpressure: {bp!r}")
            flt = item.get("filter")
            if flt is not None and not isinstance(flt, dict):
                _fail("CMP-PORT-01", wi, "filter 必须是对象或 null")
            out.append({"stream": stream, "filter": copy.deepcopy(flt), "backpressure": bp})
        else:  # produce
            allowed = {"stream", "payload", "deltaBaseline"}
            extra = set(item) - allowed
            if extra:
                _fail("CMP-PORT-01", wi, f"produce 未知键: {sorted(extra)}")
            payload = item.get("payload", "snapshot")
            if payload not in ("snapshot", "delta", "command"):
                _fail("CMP-PORT-01", wi, f"非法 payload 语义: {payload!r}")
            if payload == "delta" and not item.get("deltaBaseline"):
                _fail("CMP-PORT-01", wi, "delta 产出必须声明 deltaBaseline")
            out.append({"stream": stream, "payload": payload,
                        "deltaBaseline": item.get("deltaBaseline")})
    return out


def _timers(body: dict[str, Any], where: str) -> list[dict[str, Any]]:
    raw = body.get("timer")
    if raw is None:
        return []
    if isinstance(raw, dict) and "specs" in raw:
        raw = raw.get("specs")
    if not isinstance(raw, list):
        _fail("CMP-PORT-01", f"{where}.timer", "timer 必须是数组或 {specs: []}")
    out = []
    for i, item in enumerate(raw):
        wi = f"{where}.timer[{i}]"
        if not isinstance(item, dict):
            _fail("CMP-PORT-01", wi, "timer 项必须是对象")
        kind = item.get("kind")
        interval = item.get("interval")
        end_time = item.get("end_time")
        if not isinstance(kind, str) or not kind:
            _fail("CMP-PORT-01", wi, "timer.kind 必须是非空字符串")
        if isinstance(interval, bool) or not isinstance(interval, (int, float)) or interval <= 0:
            _fail("CMP-PORT-01", wi, "timer.interval 必须 > 0")
        if end_time in (None, "inf"):
            end_time = "inf"
        elif isinstance(end_time, bool) or not isinstance(end_time, (int, float)):
            _fail("CMP-PORT-01", wi, "timer.end_time 必须是数字或 inf")
        out.append({"kind": kind, "interval": interval, "end_time": end_time,
                    "controlPolicy": item.get("controlPolicy", "renew")})
    return out


def _state_present(body: dict[str, Any]) -> bool:
    st = body.get("state")
    return isinstance(st, dict) and bool(st.get("schema") or st.get("version") or st.get("migration"))


def _is_folded_child(child: dict[str, Any], child_where: str) -> bool:
    return not _port_items(child, "subscribe", child_where) and not _timers(child, child_where)


def _streams_map(streams: Any) -> dict[str, dict[str, Any]]:
    if streams is None:
        return {}
    if isinstance(streams, dict):
        return {str(k): dict(v or {}) for k, v in streams.items()}
    out = {}
    if isinstance(streams, list):
        for row in streams:
            if isinstance(row, dict) and row.get("name"):
                out[str(row["name"])] = dict(row)
    return out


def _effective_sub(sub: dict[str, Any], streams: dict[str, dict[str, Any]], where: str) -> dict[str, Any]:
    name = sub["stream"]
    if streams and name not in streams:
        _fail("CMP-PORT-01", where, f"订阅未声明流: {name}")
    contract = streams.get(name, {})
    bp = sub.get("backpressure") or contract.get("backpressure") or "block"
    if bp not in ("block", "drop", "alert"):
        _fail("CMP-PORT-01", where, f"非法背压策略: {bp!r}")
    return {
        "stream": name,
        "schema": contract.get("schema"),
        "payloadSemantics": contract.get("payloadSemantics"),
        "version": contract.get("version"),
        "partitionKey": contract.get("partitionKey"),
        "filter": copy.deepcopy(sub.get("filter")),
        "backpressure": bp,
    }


def _effective_produce(item: dict[str, Any], streams: dict[str, dict[str, Any]], where: str) -> dict[str, Any]:
    name = item["stream"]
    if streams and name not in streams:
        _fail("CMP-PORT-01", where, f"产出未声明流: {name}")
    contract = streams.get(name, {})
    declared = contract.get("payloadSemantics")
    if declared is not None and declared != item["payload"]:
        _fail("CMP-PORT-01", where,
              f"产出 payload 语义 {item['payload']!r} 与流契约 {declared!r} 不一致: {name}")
    return {
        "stream": name,
        "schema": contract.get("schema"),
        "payloadSemantics": item["payload"],
        "version": contract.get("version"),
        "deltaBaseline": item.get("deltaBaseline"),
    }


# ---------------------------------------------------------------- 纯组织容器判定/消除
def _is_pure_marked(body: dict[str, Any]) -> bool:
    container = body.get("container")
    if isinstance(container, dict) and any(container.get(k) for k in PURE_MARKER_KEYS):
        return True
    adv = body.get("advanced")
    return isinstance(adv, dict) and adv.get("forward_only") is True


def _validate_pure_container(node: dict[str, Any], where: str, streams: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """验证纯组织容器可零成本消除；返回规范化 port_map。任何非等价一律拒绝。"""
    if _state_present(node):
        _fail("CMP-PURE-02", where, "纯组织容器不得有本层 state")
    if _timers(node, where):
        _fail("CMP-PURE-02", where, "纯组织容器不得有本层 timer")
    produces = _port_items(node, "produce", where)
    if produces:
        _fail("CMP-PURE-02", where, "纯组织容器不得有本层 produce 产出")
    children = node.get("children") or []
    if not children:
        _fail("CMP-PURE-02", where, "纯组织容器必须有 children")
    by_id = {c.get("id"): c for c in children if isinstance(c, dict)}
    subs = _port_items(node, "subscribe", where)
    if not subs:
        _fail("CMP-PURE-01", where, "纯组织容器无 subscribe 时无法证明转发等价（缺 forward_map 输入）")
    sub_by_stream: dict[str, dict[str, Any]] = {}
    for i, sub in enumerate(subs):
        if sub["stream"] in sub_by_stream:
            _fail("CMP-PURE-01", where, f"纯组织容器重复订阅同一流，无法证明单映射: {sub['stream']}")
        sub_by_stream[sub["stream"]] = _effective_sub(sub, streams, f"{where}.subscribe[{i}]")
    forward_map = node.get("forward_map")
    if not isinstance(forward_map, list) or not forward_map:
        _fail("CMP-PURE-01", where, "纯组织容器缺少 forward_map，禁止启发式广播/消除")

    covered: dict[str, int] = {name: 0 for name in sub_by_stream}
    normalized: list[dict[str, Any]] = []
    for i, mapping in enumerate(forward_map):
        wm = f"{where}.forward_map[{i}]"
        if not isinstance(mapping, dict):
            _fail("CMP-PURE-01", wm, "forward_map 项必须是对象")
        extra = set(mapping) - {"from", "to_child", "to_stream", "filter", "backpressure"}
        if extra:
            _fail("CMP-PURE-01", wm, f"forward_map 未知键: {sorted(extra)}")
        frm = mapping.get("from")
        child_id = mapping.get("to_child")
        to_stream = mapping.get("to_stream", frm)
        if frm not in sub_by_stream:
            _fail("CMP-PURE-01", wm, f"forward_map.from 不在容器 subscribe 内: {frm!r}")
        if child_id not in by_id:
            _fail("CMP-PURE-01", wm, f"forward_map.to_child 不存在: {child_id!r}")
        if to_stream != frm:
            # 改名只有在流契约逐字段相同才可能等价；当前保守拒绝，避免隐式载荷语义转换
            _fail("CMP-PURE-01", wm, "纯组织消除不允许隐式改流名（to_stream 必须等于 from）")
        parent_contract = sub_by_stream[frm]
        map_filter = mapping.get("filter")
        if map_filter is not None and map_filter != parent_contract["filter"]:
            _fail("CMP-PURE-01", wm, "forward_map.filter 改变/收窄了父订阅过滤条件，不等价")
        map_bp = mapping.get("backpressure")
        if map_bp is not None and map_bp != parent_contract["backpressure"]:
            _fail("CMP-PURE-01", wm, "forward_map.backpressure 改变父订阅背压策略，不等价")
        child = by_id[child_id]
        child_subs = _port_items(child, "subscribe", f"{where}.children[{child_id}]")
        target_sub = next((s for s in child_subs if s["stream"] == frm), None)
        if target_sub is None:
            _fail("CMP-PURE-01", wm, f"目标子体 {child_id} 未订阅父输入流 {frm}，消除后事件无法等价送达")
        child_contract = _effective_sub(target_sub, streams, f"{where}.children[{child_id}].subscribe")
        if child_contract != parent_contract:
            _fail("CMP-PURE-01", wm,
                  f"目标子体 {child_id} 的订阅契约与父订阅不等价（filter/backpressure/schema/payload/version/partitionKey）")
        # 目标子体不得被折叠（折叠子体无订阅，前面已排除）
        if _is_folded_child(child, f"{where}.children[{child_id}]"):
            _fail("CMP-PURE-02", wm, f"纯组织容器转发目标为折叠子体: {child_id}")
        covered[frm] += 1
        normalized.append({
            "from": frm, "to_child": child_id, "to_stream": frm,
            "effective_subscription": copy.deepcopy(parent_contract),
        })
    for name, count in covered.items():
        if count == 0:
            _fail("CMP-PURE-01", where, f"父订阅流未被 forward_map 覆盖，事件将被吞掉: {name}")
    return normalized


# ---------------------------------------------------------------- 模块开关 M1–M11（v4.0）
def _normalize_modules(node: dict[str, Any], where: str) -> dict[str, bool]:
    """默认全开；明确关闭的模块必须零成本（对应配置不得再声明内容）。

    返回 11 键确定序字典，进入 definition 与 ExecutionPlan（plan_hash 锁定）。
    """
    raw = node.get("modules")
    if raw is None:
        return {key: True for key in MODULE_KEYS}
    if not isinstance(raw, dict):
        _fail("CMP-MOD-01", f"{where}.modules", "modules 必须是对象")
    extra = set(raw) - set(MODULE_KEYS)
    if extra:
        _fail("CMP-MOD-01", f"{where}.modules", f"未知模块开关: {sorted(extra)}")
    out = {key: True for key in MODULE_KEYS}
    for key, value in raw.items():
        if not isinstance(value, bool):
            _fail("CMP-MOD-01", f"{where}.modules.{key}", "模块开关必须是布尔值")
        out[key] = value
    # 关闭模块不得在配置中留下内容（零成本：配置/计划/运行时都不生成）
    if not out["subscribe"] and _port_items(node, "subscribe", where):
        _fail("CMP-MOD-01", where, "subscribe 模块已关闭，仍声明 subscribe")
    if not out["produce"] and _port_items(node, "produce", where):
        _fail("CMP-MOD-01", where, "produce 模块已关闭，仍声明 produce")
    if not out["timer"] and _timers(node, where):
        _fail("CMP-MOD-01", where, "timer 模块已关闭，仍声明 timer")
    if not out["children"] and (node.get("children") or []):
        _fail("CMP-MOD-01", where, "children 模块已关闭，仍声明 children")
    if not out["migration"]:
        st = node.get("state")
        if isinstance(st, dict) and st.get("migration"):
            _fail("CMP-MOD-01", where, "migration 模块已关闭，仍声明 state.migration")
    if not out["ui"] and node.get("ui") is not None:
        _fail("CMP-MOD-01", where, "ui 模块已关闭，仍声明 ui")
    return out


# ---------------------------------------------------------------- 编译主流程
def _normalize_body(node: dict[str, Any], where: str) -> dict[str, Any]:
    if not isinstance(node, dict):
        _fail("CMP-NEST-01", where, "统一体配置必须是对象")
    bid = node.get("id")
    if not isinstance(bid, str) or not bid:
        _fail("CMP-ID-01", where, "统一体缺非空 id")
    children = node.get("children") or []
    if not isinstance(children, list):
        _fail("CMP-NEST-01", where, "children 必须是数组")
    modules = _normalize_modules(node, where)
    state_def = copy.deepcopy(node.get("state")) if _state_present(node) else None
    if isinstance(state_def, dict) and not modules["migration"]:
        state_def.pop("migration", None)
    definition = {
        "id": bid,
        "version": node.get("version", "1.0.0"),
        "fn": copy.deepcopy(node.get("fn")),
        "state": state_def,
        "subscribe": _port_items(node, "subscribe", where),
        "produce": _port_items(node, "produce", where),
        "timer": _timers(node, where),
        "ui": copy.deepcopy(node.get("ui")) if modules["ui"] else None,
        "modules": modules,
        "container": copy.deepcopy(node.get("container")),
        "params": copy.deepcopy(node.get("params")),
        "forward_map": copy.deepcopy(node.get("forward_map")),
        "source": node.get("source"),
    }
    return definition


def compile_plan(definitions: Any, *, streams: Any = None, graph_version: int = 1) -> ExecutionPlan:
    """把配置树编译成不可变 ExecutionPlan；失败抛 CompileError（含错误码/定位）。"""
    if isinstance(definitions, dict) and "bodies" in definitions:
        roots = definitions["bodies"]
    elif isinstance(definitions, dict):
        roots = [definitions]
    elif isinstance(definitions, list):
        roots = definitions
    else:
        _fail("CMP-NEST-01", "$", "definitions 必须是配置、配置数组或 {bodies:[]}")
    if not isinstance(roots, list) or not roots:
        _fail("CMP-NEST-01", "$", "至少需要一个顶层统一体")
    smap = _streams_map(streams)

    units: list[dict[str, Any]] = []
    hierarchy: list[dict[str, Any]] = []
    subscriptions: list[dict[str, Any]] = []
    timers: list[dict[str, Any]] = []
    port_maps: list[dict[str, Any]] = []
    eliminations: list[dict[str, Any]] = []
    seen_ids: set[str] = set()

    def register_id(bid: str, where: str) -> None:
        if bid in seen_ids:
            _fail("CMP-ID-01", where, f"统一体 id 全局重复: {bid}")
        seen_ids.add(bid)

    def compile_node(node: dict[str, Any], *, path: str, depth: int, parent_id: str | None,
                     folded: bool, where: str) -> list[dict[str, Any]]:
        if depth > MAX_DEPTH:
            _fail("CMP-NEST-02", where, f"嵌套深度 {depth} 超过上限 {MAX_DEPTH}")
        definition = _normalize_body(node, where)
        bid = definition["id"]
        register_id(bid, where)
        raw_children = node.get("children") or []
        capacity = CAPACITY_BY_DEPTH[depth]
        if len(raw_children) > capacity:
            _fail("CMP-NEST-03", where,
                  f"层 {depth} 子体数 {len(raw_children)} 超过容量 {capacity}")
        if folded:
            if definition["subscribe"] or definition["timer"]:
                _fail("CMP-NEST-01", where, "折叠子体不得有 subscribe/timer")
            if not definition["fn"]:
                _fail("CMP-NEST-01", where, "折叠子体缺 fn")
            if raw_children:
                _fail("CMP-NEST-01", where, "折叠子体不得再含 children（深度折叠边界仅一层执行单元）")

        # 1) 纯组织容器：先验证全维等价，再递归子体（消除后子体提升）
        if _is_pure_marked(node):
            port_map = _validate_pure_container(node, where, smap)
            compiled_children: list[dict[str, Any]] = []
            for i, child in enumerate(raw_children):
                c_where = f"{where}.children[{i}]"
                if _is_folded_child(child, c_where):
                    _fail("CMP-PURE-02", c_where, "纯组织容器的子体不得为折叠态")
                compiled_children.extend(compile_node(
                    child, path=f"{path}/{child.get('id')}", depth=depth + 1,
                    parent_id=parent_id, folded=False, where=c_where))
            eliminations.append({
                "id": bid, "path": path, "parent": parent_id, "depth": depth,
                "port_map": port_map, "children_promoted": [r["id"] for r in compiled_children],
                "equivalent": True,
            })
            port_maps.append({"container": bid, "mappings": port_map})
            hierarchy.append({"id": bid, "parent": parent_id, "depth": depth,
                              "folded": False, "eliminated": True,
                              "children": [c.get("id") for c in raw_children if isinstance(c, dict)]})
            return compiled_children

        # 2) 常规节点：处理 children（折叠进父 C 槽，展开递归为独立 unit）
        folded_defs: dict[str, dict[str, Any]] = {}
        expanded_children: list[dict[str, Any]] = []
        hierarchy_children: list[str] = []
        for i, child in enumerate(raw_children):
            c_where = f"{where}.children[{i}]"
            cid = child.get("id") if isinstance(child, dict) else None
            hierarchy_children.append(cid)
            if _is_folded_child(child, c_where):
                if depth + 1 > MAX_DEPTH:
                    _fail("CMP-NEST-02", c_where, f"嵌套深度 {depth + 1} 超过上限 {MAX_DEPTH}")
                if child.get("children"):
                    _fail("CMP-NEST-01", c_where,
                          "折叠子体不得再含 children；需要子层级时请给子体配置 subscribe/timer 使其展开")
                cdef = _normalize_body(child, c_where)
                register_id(cdef["id"], c_where)
                folded_defs[cdef["id"]] = {
                    "id": cdef["id"], "parent": bid,
                    "definition": cdef,
                    "state_slot": f"C.{cdef['id']}",
                }
                hierarchy.append({"id": cdef["id"], "parent": bid, "depth": depth + 1,
                                  "folded": True, "eliminated": False, "children": []})
                if cdef["subscribe"] or cdef["timer"]:
                    _fail("CMP-NEST-01", c_where, "折叠子体不得有 subscribe/timer")
            else:
                expanded_children.extend(compile_node(
                    child, path=f"{path}/{cid}", depth=depth + 1,
                    parent_id=bid, folded=False, where=c_where))

        unit = {
            "id": bid,
            "path": path,
            "depth": depth,
            "parent": parent_id,
            "folded": folded,
            "definition": definition,
            "folded_children": folded_defs,
            "effective_produce": [
                *[_effective_produce(p, smap, where) for p in definition["produce"]],
                *[dict(p, folded_from=cid)
                  for cid, row in folded_defs.items()
                  for p in row["definition"]["produce"]],
            ],
            "expanded_children": [r["id"] for r in expanded_children],
        }
        units.append(unit)
        hierarchy.append({"id": bid, "parent": parent_id, "depth": depth,
                          "folded": False, "eliminated": False,
                          "children": hierarchy_children})
        sub_rows = list(enumerate(definition["subscribe"]))
        for j, sub in sub_rows:
            eff = _effective_sub(sub, smap, f"{where}.subscribe[{j}]")
            subscriptions.append({
                "body_id": bid, "stream": sub["stream"],
                "filter": copy.deepcopy(sub.get("filter")),
                "backpressure": eff["backpressure"],
                "contract": eff,
            })
        for t in definition["timer"]:
            timers.append({"body_id": bid, **copy.deepcopy(t)})
        return [unit, *expanded_children]

    for i, root in enumerate(roots):
        if not isinstance(root, dict):
            _fail("CMP-NEST-01", f"bodies[{i}]", "顶层统一体必须是对象")
        compile_node(root, path=root.get("id", f"bodies[{i}]"), depth=1, parent_id=None,
                     folded=False, where=f"bodies[{i}]({root.get('id', '?')})")

    # E8/R9：运行时启动前拒绝无延迟统一体打断的双向订阅环
    unit_by_id = {u["id"]: u for u in units}
    producers_by_stream: dict[str, set[str]] = {}
    for u in units:
        for p in u["definition"].get("produce") or []:
            producers_by_stream.setdefault(p["stream"], set()).add(u["id"])
        for row in (u.get("folded_children") or {}).values():
            for p in row["definition"].get("produce") or []:
                producers_by_stream.setdefault(p["stream"], set()).add(u["id"])
    edges: set[tuple[str, str]] = set()
    for sub in subscriptions:
        for producer in producers_by_stream.get(sub["stream"], ()):
            if producer != sub["body_id"]:
                edges.add((producer, sub["body_id"]))
    for a, b in edges:
        if (b, a) in edges:
            a_timer = bool((unit_by_id.get(a) or {}).get("definition", {}).get("timer"))
            b_timer = bool((unit_by_id.get(b) or {}).get("definition", {}).get("timer"))
            if not (a_timer or b_timer):
                _fail("CMP-CYCLE-01", f"between({a},{b})",
                      "检测到无延迟统一体打断的双向订阅环（E8/R9），拒绝启动")

    body = {
        "graph_version": graph_version,
        "units": units,
        "hierarchy": hierarchy,
        "subscriptions": subscriptions,
        "timers": timers,
        "port_maps": port_maps,
        "eliminations": eliminations,
    }
    digest = sha256_bytes(canonical(body))
    return ExecutionPlan(graph_version=graph_version, plan_hash=digest,
                         units=tuple(units), hierarchy=tuple(hierarchy),
                         subscriptions=tuple(subscriptions), timers=tuple(timers),
                         port_maps=tuple(port_maps), eliminations=tuple(eliminations))
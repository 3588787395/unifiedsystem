"""声明式 Program 统一体适配层：ExecutionPlan + ProgramLibrary → 引擎可运行统一体。

边界：
- 本模块不实现业务语义；ProgramBody 只把引擎的 `(body, event, engine) -> (state, out)`
  旧适配签名委托给固定解释器 `execute(program, state, events)`；
- 状态固定六槽、快照字节级、版本取统一体配置 version；
- 折叠子体编译为父体 C 槽内子程序，由解释器 `call_child` 调用，不注册到引擎；
- 不依赖资源线具体算子实现（只依赖 ProgramLibrary 的按 key 查资源协议）。
"""
from __future__ import annotations

import copy
from typing import Any

from .compiler import ExecutionPlan
from .interpreter import CompiledProgram, execute
from .six_slot import SixSlotState
from .snapshot_codec import decode_state, encode_state
from ..resources.program_loader import ProgramLibrary, ProgramResource, compile_program_resource


CORE_STREAMS: dict[str, dict[str, Any]] = {
    "engine.problems": {"schema": "ProblemEvent", "payloadSemantics": "command", "version": "1.0.0",
                        "backpressure": "block", "capacity": 4096},
    "engine.to_bus": {"schema": "Event", "payloadSemantics": "command", "version": "1.0.0",
                      "backpressure": "block", "capacity": 4096},
}


class ProgramRuntimeError(ValueError):
    code = "PRG-RUNTIME-01"


class ProgramBody:
    """引擎统一体适配器；一个 unit 对应一个 ProgramBody。"""

    handles_own_transitions = True

    def __init__(self, *, body_id: str, definition: dict[str, Any], resource: ProgramResource,
                 compiled: CompiledProgram, children: dict[str, "ProgramBody"] | None = None,
                 initial_state: Any = None) -> None:
        self.id = body_id
        self.definition = definition
        self.resource = resource
        self.compiled = compiled
        self.children: dict[str, ProgramBody] = dict(children or {})
        self.version = str(definition.get("version") or resource.version)
        self.state: SixSlotState = self._normalise_initial(initial_state)

    def _normalise_initial(self, initial: Any) -> SixSlotState:
        state, _ = execute(self.compiled, initial, [], children={
            cid: child.compiled for cid, child in self.children.items()
        })
        return state

    # ---- 引擎统一体旧适配签名（只做委托，不含业务判断） ----
    def fn(self, body: Any, event: dict[str, Any], engine: Any) -> tuple[SixSlotState, list[dict[str, Any]]]:
        modules = self.definition.get("modules") if isinstance(self.definition, dict) else None
        if isinstance(modules, dict) and modules.get("control") is False and isinstance(event, dict) and event.get("kind") == "ControlEvent":
            return self.state, []
        ev = event
        meta = event.get("meta") if isinstance(event, dict) else None
        if isinstance(meta, dict) and "stream" not in meta and isinstance(event.get("stream"), str):
            ev = {**event, "meta": {**meta, "stream": event["stream"]}}
        if isinstance(meta, dict) and "stream" not in meta and not isinstance(event.get("stream"), str):
            # 引擎 deliver 会预先写入 meta.stream；缺失时保留原事件，由解释器仅按 kind 匹配。
            ev = event
        state, out = execute(self.compiled, self.state, [ev], children={
            cid: child.compiled for cid, child in self.children.items()
        })
        self.state = state
        return state, out

    # ---- 字节级快照 ----
    def snapshot_bytes(self) -> bytes:
        return encode_state(self.state)

    def preview_restore_bytes(self, raw: bytes) -> SixSlotState:
        return decode_state(raw, body_id=self.id)

    def restore_bytes(self, raw: bytes) -> SixSlotState:
        self.state = self.preview_restore_bytes(raw)
        return self.state

    def destroy(self) -> bool:
        self.state = SixSlotState(owner=self.id)
        return True


def _compile_unit(definition: dict[str, Any], folded_defs: dict[str, dict[str, Any]],
                  library: ProgramLibrary) -> tuple[ProgramResource, CompiledProgram, dict[str, ProgramBody]]:
    fn_ref = definition.get("fn")
    if not isinstance(fn_ref, str) or not fn_ref:
        raise ProgramRuntimeError(f"统一体 {definition.get('id')!r} 缺 fn 资源引用")
    try:
        resource = library.get(fn_ref)
    except KeyError as exc:
        raise ProgramRuntimeError(f"统一体 {definition.get('id')!r} 引用的资源不存在: {fn_ref}") from exc
    outputs = [p["stream"] for p in definition.get("produce") or []]
    folded_ids = list(folded_defs)
    compiled = compile_program_resource(
        resource, params=definition.get("params") or {},
        body_id=definition["id"], declared_outputs=outputs,
        folded_children=folded_ids,
    )
    children: dict[str, ProgramBody] = {}
    for cid, row in folded_defs.items():
        cdef = row["definition"]
        cres, ccompiled, cchildren = _compile_unit(cdef, {}, library)
        children[cid] = ProgramBody(body_id=cid, definition=cdef, resource=cres,
                                    compiled=ccompiled, children=cchildren)
    return resource, compiled, children


def build_program_bodies(plan: ExecutionPlan, library: ProgramLibrary, *,
                         initial_states: dict[str, Any] | None = None) -> dict[str, ProgramBody]:
    """由 ExecutionPlan 构建全部展开运行单元（折叠子体只挂在父体 children 内）。"""
    if not isinstance(plan, ExecutionPlan):
        raise TypeError("build_program_bodies 只接受 ExecutionPlan")
    if not isinstance(library, ProgramLibrary):
        raise TypeError("build_program_bodies 只接受 ProgramLibrary")
    if initial_states is not None and not isinstance(initial_states, dict):
        raise TypeError("initial_states 必须是 {body_id: state} 映射")
    bodies: dict[str, ProgramBody] = {}
    for unit in plan.units:
        definition = unit["definition"]
        folded = unit.get("folded_children") or {}
        resource, compiled, children = _compile_unit(definition, folded, library)
        body = ProgramBody(
            body_id=definition["id"], definition=definition, resource=resource,
            compiled=compiled, children=children,
            initial_state=(initial_states or {}).get(definition["id"]),
        )
        bodies[body.id] = body
    return bodies


def stream_contract_for_bus(name: str, contract: dict[str, Any] | None) -> dict[str, Any]:
    contract = dict(contract or {})
    out = {"name": name}
    if "schema" in contract:
        out["schema"] = contract["schema"]
    if "payloadSemantics" in contract:
        out["payloadSemantics"] = contract["payloadSemantics"]
    elif "payload" in contract:
        out["payloadSemantics"] = contract["payload"]
    if "backpressure" in contract:
        out["backpressure"] = contract["backpressure"]
    if "capacity" in contract:
        out["capacity"] = contract["capacity"]
    return out


def install_plan(engine: Any, plan: ExecutionPlan, library: ProgramLibrary, *,
                 streams: dict[str, dict[str, Any]] | None = None,
                 initial_states: dict[str, Any] | None = None) -> dict[str, ProgramBody]:
    """把 ExecutionPlan 装到引擎：声明流、注册展开单元、订阅、定时；折叠子体留父 C 槽。

    所有输入（plan/library/流契约/参数/程序）先在构建与校验阶段完成，
    构建失败不产生半安装状态；安装阶段只做确定性挂载。
    """
    bodies = build_program_bodies(plan, library, initial_states=initial_states)
    stream_map = dict(streams or {})
    # 流声明：已存在的不覆盖；未知契约的流（未在 streams 中）拒绝，避免伪造默认契约。
    required_streams: set[str] = set()
    for row in plan.subscriptions:
        required_streams.add(row["stream"])
    for unit in plan.units:
        for p in unit["definition"].get("produce") or []:
            required_streams.add(p["stream"])
        for row in (unit.get("folded_children") or {}).values():
            for p in row["definition"].get("produce") or []:
                required_streams.add(p["stream"])
    missing = sorted(
        name for name in required_streams
        if not engine.bus.declared(name) and name not in stream_map and name not in CORE_STREAMS
    )
    if missing:
        raise ProgramRuntimeError(f"流 {missing} 未在引擎声明，且未提供流契约（拒绝默认契约）")
    # 核心协议流按固定契约声明（不属业务流）；优先使用调用方显式契约
    for name, contract in CORE_STREAMS.items():
        if not engine.bus.declared(name):
            engine.bus.declare(stream_contract_for_bus(name, stream_map.get(name, contract)))
    for name in sorted(required_streams):
        if engine.bus.declared(name):
            continue
        engine.bus.declare(stream_contract_for_bus(name, stream_map[name]))
    for body_id, body in bodies.items():
        if body_id in engine.bodies:
            raise ProgramRuntimeError(f"引擎已存在统一体: {body_id}")
    for body_id, body in bodies.items():
        engine.add_body(body)
    if hasattr(engine.snapshots, "set_hierarchy"):
        engine.snapshots.set_hierarchy(plan.hierarchy)
    for row in plan.subscriptions:
        stream = row["stream"]
        backpressure = row.get("backpressure")
        if hasattr(engine.bus, "subscribe") and backpressure is not None:
            try:
                engine.bus.subscribe(row["body_id"], stream, backpressure=backpressure)
            except TypeError:
                engine.bus.subscribe(row["body_id"], stream)
        else:
            engine.bus.subscribe(row["body_id"], stream)
    now = float(engine.clock())
    for t in plan.timers:
        if t["body_id"] not in bodies:
            raise ProgramRuntimeError(f"定时条目指向未知运行单元: {t['body_id']}")
        end_time = float("inf") if t["end_time"] == "inf" else float(t["end_time"])
        ok = engine.timer.register(t["body_id"], t["kind"], float(t["interval"]), end_time, now)
        if not ok:
            raise ProgramRuntimeError(f"定时注册被拒绝: {t['body_id']}:{t['kind']}")
    engine.installed_plan = plan
    engine.installed_program_ids = set(bodies)
    engine.installed_plan_hash = plan.plan_hash
    return bodies


def apply_plan(engine: Any, plan: ExecutionPlan, library: ProgramLibrary, *,
               streams: dict[str, dict[str, Any]] | None = None,
               initial_states: dict[str, Any] | None = None,
               reason: str = "plan-switch") -> dict[str, ProgramBody]:
    """P2 图版本切换的唯一事务入口：先完整构建/校验，再原子替换旧 plan。

    失败（资源/程序/流契约/定时注册非法）不改变现有 bodies/订阅/定时/plan_hash/graph_version。
    """
    if not isinstance(plan, ExecutionPlan):
        raise TypeError("apply_plan 只接受 ExecutionPlan")
    new_bodies = build_program_bodies(plan, library, initial_states=initial_states)
    # 状态迁移规则（确定性）：同 id 且 fn 资源引用/版本/状态 schema 相同 → 保留旧六槽状态；
    # 资源或版本变化视为新程序，不猜测迁移（由显式 initial_states/快照 migration 负责）。
    carried: list[str] = []
    for bid, new_body in new_bodies.items():
        old_body = getattr(engine, "bodies", {}).get(bid)
        if old_body is None:
            continue
        old_def = getattr(old_body, "definition", {}) or {}
        new_def = new_body.definition or {}
        same_program = (old_def.get("fn") == new_def.get("fn")
                        and str(old_def.get("version") or getattr(old_body, "version", "")) == str(new_def.get("version") or new_body.version)
                        and old_def.get("state") == new_def.get("state"))
        if same_program and isinstance(getattr(old_body, "state", None), SixSlotState):
            new_body.state = copy.deepcopy(old_body.state)
            carried.append(bid)
    stream_map = dict(streams or {})
    required: set[str] = set()
    for row in plan.subscriptions:
        required.add(row["stream"])
    for unit in plan.units:
        for p in unit["definition"].get("produce") or []:
            required.add(p["stream"])
        for row in (unit.get("folded_children") or {}).values():
            for p in row["definition"].get("produce") or []:
                required.add(p["stream"])
    existing = set(getattr(engine.bus, "streams", {}))
    missing = sorted(n for n in required if n not in existing and n not in stream_map and n not in CORE_STREAMS)
    if missing:
        raise ProgramRuntimeError(f"流 {missing} 未在引擎声明，且未提供流契约（拒绝默认契约）")
    # 校验定时注册参数合法性，避免替换后才发现失败
    now = float(engine.clock())
    for t in plan.timers:
        if t["body_id"] not in new_bodies:
            raise ProgramRuntimeError(f"定时条目指向未知运行单元: {t['body_id']}")
    old_ids = set(getattr(engine, "installed_program_ids", set()))
    old_bodies = {bid: engine.bodies.get(bid) for bid in old_ids}
    old_plan = getattr(engine, "installed_plan", None)
    old_hash = getattr(engine, "installed_plan_hash", None)
    old_version = engine.graph_version
    try:
        from ..engine.engine import remove_body
        for bid in sorted(old_ids):
            remove_body(engine, bid)
        for name in sorted(required):
            if not engine.bus.declared(name):
                contract = stream_map.get(name, CORE_STREAMS.get(name))
                if contract is None:
                    raise ProgramRuntimeError(f"流 {name!r} 缺契约")
                engine.bus.declare(stream_contract_for_bus(name, contract))
        for bid, body in new_bodies.items():
            engine.add_body(body)
        if hasattr(engine.snapshots, "set_hierarchy"):
            engine.snapshots.set_hierarchy(plan.hierarchy)
        for row in plan.subscriptions:
            stream = row["stream"]
            backpressure = row.get("backpressure")
            if backpressure is not None:
                try:
                    engine.bus.subscribe(row["body_id"], stream, backpressure=backpressure)
                except TypeError:
                    engine.bus.subscribe(row["body_id"], stream)
            else:
                engine.bus.subscribe(row["body_id"], stream)
        for t in plan.timers:
            end_time = float("inf") if t["end_time"] == "inf" else float(t["end_time"])
            if not engine.timer.register(t["body_id"], t["kind"], float(t["interval"]), end_time, now):
                raise ProgramRuntimeError(f"定时注册被拒绝: {t['body_id']}:{t['kind']}")
        engine.installed_plan = plan
        engine.installed_program_ids = set(new_bodies)
        engine.installed_plan_hash = plan.plan_hash
        engine.last_plan_switch = {"from_hash": old_hash, "to_hash": plan.plan_hash,
                                   "reason": reason, "carried_state": sorted(carried)}
        engine.switch_graph_version(reason)
        return new_bodies
    except Exception:
        # 回滚：移除新装单元，恢复旧单元与旧 plan 元数据
        from ..engine.engine import remove_body
        for bid in list(new_bodies):
            engine.bodies.pop(bid, None)
            engine.counters.pop(bid, None)
            try:
                engine.bus.unsubscribe(bid)
                engine.timer.unregister(bid)
            except Exception:
                pass
        for bid, body in old_bodies.items():
            if body is not None:
                engine.add_body(body)
        for row in (getattr(old_plan, "subscriptions", ()) or ()):
            try:
                engine.bus.subscribe(row["body_id"], row["stream"])
            except Exception:
                pass
        for t in (getattr(old_plan, "timers", ()) or ()):
            try:
                end_time = float("inf") if t["end_time"] == "inf" else float(t["end_time"])
                engine.timer.register(t["body_id"], t["kind"], float(t["interval"]), end_time, now)
            except Exception:
                pass
        engine.installed_plan = old_plan
        engine.installed_program_ids = old_ids
        engine.installed_plan_hash = old_hash
        engine.graph_version = old_version
        if old_plan is not None and hasattr(engine.snapshots, "set_hierarchy"):
            engine.snapshots.set_hierarchy(old_plan.hierarchy)
        raise

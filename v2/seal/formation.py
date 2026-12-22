"""阵法 · 协议校验器（结界第一层，≤300 行，纯函数）。

输入：配置（元驱动 dict；表驱动与 bit 位经 core.protocol 归一）+ 已声明流集合
      + 产物哈希比对结果 + 当前时间。
输出：{"ok": bool, "rules": ["R3", ...], "problems": [{rule, where, detail}], "forms": {id: "Fxx"}}

任一条失败即带规则号返回（v23.0 §1.2/§1.3/§1.5）。本模块不依赖运行时、不依赖 AI，只依赖配置。
"""
from __future__ import annotations

from typing import Any

from ..core.protocol import (
    CAPACITY_BY_DEPTH,
    FN_EFFECTS,
    MAX_DEPTH,
    OPTIONAL_FIELDS,
    PAYLOAD_SEMANTICS,
    REQUIRED_FIELDS,
    form_is_legal,
    form_number,
)

# 可派生 ui 标记（v23.0 色身 C9）：不算“覆盖”，也不构成“非空”
MARKERS = frozenset({"ui_state", "ui_ports", "ui_fn", "ui_timer", "ui_children", "ui_notes"})
_UI_OR_META = frozenset({"advanced"})
# ui 元素名 → 它覆盖的功能字段（U3 一一对应表；元素本身不是字段，故不构成第 9 字段）
ELEMENT_FIELDS: dict[str, str] = {
    "title": "id",
    "role": "role",
    "fn": "fn",
    "state": "state",
    "in_port": "subscribe",
    "out_port": "produce",
    "timer": "timer",
    "children": "children",
}
# 元数据列（不属于 8 字段）
META_KEYS = frozenset({"category", "pos", "role", "description", "advanced", "source"})
# 模块开关（v4.0 §2.1/§3.3）：词键 + M 码；依赖与前置声明
MODULE_KEYS = ("subscribe", "produce", "timer", "children", "snapshot", "migration", "observe", "view", "ui", "persist", "control")
MODULE_CODES = {"M1": "subscribe", "M2": "produce", "M3": "timer", "M4": "children", "M5": "snapshot", "M6": "migration", "M7": "observe", "M8": "view", "M9": "ui", "M10": "persist", "M11": "control"}
MODULE_DEP = {"view": "produce", "ui": "view", "observe": "produce", "control": "subscribe"}
MODULE_REQ = {"snapshot": "schema", "migration": "version"}
# 模块开关 → contract.effects 中应剔除的记号（v4.0 未规定 observe/persist/control 记号；既有统一体仅 StateUpdate/EventProduce，故为空操作，保留供扩展）
MODULE_EFFECTS = {"observe": "Observe", "control": "Control"}
OFF_MARKERS = ("snapshot", "view", "persist")


def is_empty(value: Any) -> bool:
    return value is None or value == [] or value == {}


def walk(body: dict[str, Any], depth: int = 1, parent: str = "") -> list[tuple[dict[str, Any], int, str]]:
    nodes = [(body, depth, parent)]
    children = body.get("children")
    for child in children if isinstance(children, list) else []:
        if isinstance(child, dict):
            nodes.extend(walk(child, depth + 1, body.get("id") or ""))
    return nodes


def fields_of(body: dict[str, Any]) -> set[str]:
    """已填的可变字段 + fn（R6 的“必须被 ui 覆盖”集合）。"""
    keys = {"fn"}
    for field in OPTIONAL_FIELDS:
        if not is_empty(body.get(field)):
            keys.add(field)
    return keys


def ui_present(body: dict[str, Any]) -> set[str]:
    """ui 中出现的元素所覆盖的功能字段集合（U3）。"""
    ui = body.get("ui")
    if not isinstance(ui, dict):
        return set()
    covered: set[str] = set()
    for key, element in ui.items():
        if key in MARKERS:
            continue
        field = ELEMENT_FIELDS.get(key, element.get("field") if isinstance(element, dict) else None)
        if field:
            covered.add(field)
        elif key in REQUIRED_FIELDS or key in OPTIONAL_FIELDS:
            covered.add(key)
    return covered


def _refs(items: Any) -> list[str]:
    if not isinstance(items, list):
        return []
    out: list[str] = []
    for item in items:
        out.append(item.get("stream", "") if isinstance(item, dict) else str(item))
    return out


def _topology(unit: dict[str, Any]) -> tuple[set[str], set[str]]:
    """一个顶层统一体（含子体）的产出流集合与订阅流集合。"""
    produced: set[str] = set()
    consumed: set[str] = set()
    for node, _d, _p in walk(unit):
        produced |= set(_refs(node.get("produce")))
        consumed |= set(_refs(node.get("subscribe")))
    return produced, consumed


def _word_key(key: Any, where: str) -> str:
    word = MODULE_CODES.get(key, key if key in MODULE_KEYS else ("timer" if key == "timers" else ""))
    if not word:
        raise ValueError(f"modules 键非法 {key!r} @ {where}（11 键或 M1–M11）")
    return word


def normalize_modules(raw: Any, where: str = "<unknown>") -> dict[str, bool]:
    """归一 modules 块为完整 11 键表（缺省全开，向后兼容）；列表写法=仅列出的为开。"""
    table = {key: True for key in MODULE_KEYS}
    if raw is None:
        return table
    if isinstance(raw, list):
        on = {_word_key(key, where) for key in raw}
        return {key: (key in on) for key in table}
    if not isinstance(raw, dict):
        raise ValueError(f"modules 必须是对象或列表 @ {where}")
    for key, value in raw.items():
        word = _word_key(key, where)
        if isinstance(value, dict):
            if "on" not in value:
                raise ValueError(f"modules.{key} 值须为布尔或 {{on: 布尔}} @ {where}")
            table[word] = value["on"] is not False
        elif isinstance(value, bool):
            table[word] = value
        else:
            raise ValueError(f"modules.{key} 值须为布尔或 {{on: 布尔}} @ {where}")
    return table


def compile_eliminate(definition: dict[str, Any], modules: dict[str, bool]) -> dict[str, Any]:
    """装配期消除：关闭的模块不生成其槽位/数据/效果（v4.0 §3.1–§3.3，非运行时 if）。"""
    off = {key for key, on in modules.items() if not on}
    if "children" in off and definition.get("children"):
        raise ValueError(f"children=off 但声明了子体 @ {definition.get('id')}")
    definition["modules"] = {key: bool(modules.get(key, True)) for key in MODULE_KEYS}
    for key, blank in (("subscribe", None), ("produce", None), ("timer", None), ("children", []), ("ui", None)):
        if key in off:
            definition[key] = blank
    for key in OFF_MARKERS:
        if key in off:
            definition.setdefault("markers", {})[key] = False
    if "migration" in off and isinstance(definition.get("state"), dict):
        definition["state"]["migration"] = None
    effects = definition.setdefault("contract", {}).get("effects")
    if isinstance(effects, list):
        drop = {MODULE_EFFECTS[k] for k in off if k in MODULE_EFFECTS}
        definition["contract"]["effects"] = [e for e in effects if e not in drop]
    return definition


def _module_switches(node: dict[str, Any], nid: str, fail: Any) -> dict[str, bool] | None:
    """读取 modules 块；只保留**显式声明**的键（未声明键默认开，不触发依赖违约）。"""
    raw = node.get("modules")
    if raw is None:
        return None
    try:
        table = normalize_modules(raw, nid)
    except ValueError as exc:
        fail("R17", nid, str(exc))
        return {}
    keys = raw if isinstance(raw, list) else list(raw)
    explicit = {_word_key(key, nid) for key in keys}
    return {key: value for key, value in table.items() if key in explicit}


def validate(
    configuration: dict[str, Any],
    declared_streams: set[str],
    hash_mismatches: list[str] | None = None,
    now: float = 0.0,
    known_fns: set[str] | None = None,
) -> dict[str, Any]:
    problems: list[dict[str, str]] = []
    forms: dict[str, str] = {}

    def fail(rule: str, where: str, detail: str) -> None:
        problems.append({"rule": rule, "where": where, "detail": detail})

    units: list[dict[str, Any]] = list(configuration.get("bodies") or [])
    if not units:
        fail("R13", "bodies", "没有统一体可校验")
        return _report(problems, forms)

    # ---------- R1 / R15 全局 id 唯一（含子体；父子体间重复归 R15）
    seen: dict[str, str] = {}
    for unit in units:
        for node, _depth, parent in walk(unit):
            bid = node.get("id") or ""
            if not bid:
                fail("R13", unit.get("id") or "<anon>", "缺 id（无法寻址/快照/引用）")
                continue
            if bid in seen:
                fail("R15" if parent else "R1", bid, f"重复 id（首见 {seen[bid]}）")
            else:
                seen[bid] = bid

    # ---------- 逐节点检查
    for unit in units:
        for node, depth, parent in walk(unit):
            nid = node.get("id") or unit.get("id") or "<anon>"

            n = form_number(node)
            forms[nid] = f"F{n:02d}"
            # F00/F16 结构性判据：无端口、无定时、无子体（无任何对外能力）= 惰性 = 非法。
            # 显式检查，不依赖形态号：形态号是 5 位二进制的派生表示，不能作为唯一依据。
            inert = (
                not _refs(node.get("subscribe"))
                and not _refs(node.get("produce"))
                and not (node.get("timer") if isinstance(node.get("timer"), list) else [])
                and not (node.get("children") if isinstance(node.get("children"), list) else [])
            )
            bool_keys = [k for k, v in node.items() if isinstance(v, bool) and k not in _UI_OR_META]
            if bool_keys:
                fail("R13", nid, f"字段非法：布尔值充当字段 {bool_keys}")
            elif inert:
                fail("R13", nid, "形态 F00/F16 非法（无任何能力：无端口、无定时、无子体）")
            elif not form_is_legal(n):
                fail("R13", nid, f"形态 F{n:02d} 非法（无能力且无 children）")

            # R2 fn 签名 + 效果声明
            if not node.get("fn") or not isinstance(node.get("fn"), str):
                fail("R2", nid, "缺 fn 或 fn 类型错误（引擎无法调用）")
            elif known_fns is not None and node.get("fn") not in known_fns:
                fail("R2", nid, f"fn 未解析到可调用资源: {node.get('fn')}")
            effects = set(node.get("effects") or FN_EFFECTS) if isinstance(node.get("effects") or [], (list, tuple)) else {str(node.get("effects"))}
            if effects - FN_EFFECTS:
                fail("R2", nid, f"fn 效果声明非法: {sorted(effects - FN_EFFECTS)}")

            # 字段类型（list 类字段必须是列表；布尔值/字符串一律非法）
            for field in ("subscribe", "produce", "timer", "children"):
                value = node.get(field)
                if value not in (None, []) and not isinstance(value, list):
                    fail("R13", nid, f"字段 {field} 类型非法（应为列表，实为 {type(value).__name__}）")

            # R3 流已声明 + 载荷语义
            for ref in _refs(node.get("subscribe")) + _refs(node.get("produce")):
                if ref not in declared_streams:
                    fail("R3", nid, f"引用未声明流: {ref}")
            for item in node.get("produce") or []:
                if not isinstance(item, dict):
                    continue
                payload = item.get("payload", "snapshot")
                if payload not in PAYLOAD_SEMANTICS:
                    fail("R3", nid, f"载荷语义非法: {payload}")
                if payload == "delta" and not item.get("deltaBaseline"):
                    fail("R3", nid, "delta 流缺 deltaBaseline")

            # state 需 schema + version；子体 state 需独立 schema
            state = node.get("state")
            if state is not None:
                if not isinstance(state, dict) or not state.get("schema"):
                    fail("R8", nid, "有 state 无 schema")
                elif not state.get("version"):
                    fail("R8", nid, "有 state 无 version")
                if parent and isinstance(state, dict) and state.get("schema") == unit.get("state", {}).get("schema"):
                    fail("R8", nid, "子体 state 与父体共用 schema（须独立）")

            # R4 timer
            for timer in node.get("timer") if isinstance(node.get("timer"), list) else []:
                if not isinstance(timer, dict):
                    fail("R4", nid, "timer 条目类型非法")
                    continue
                kind = timer.get("kind", "?")
                interval = timer.get("interval")
                end_time = timer.get("end_time")
                if not isinstance(interval, (int, float)) or interval <= 0:
                    fail("R4", nid, f"timer {kind} interval<=0")
                if end_time != "inf" and (not isinstance(end_time, (int, float)) or end_time <= now):
                    fail("R4", nid, f"timer {kind} end_time<=now")

            # R6 / R7 / R8 ui
            ui = node.get("ui")
            covered = ui_present(node)
            if ui is None:
                fail("R7", nid, "缺 ui（结构强制：无 ui 不生成）")
            elif not isinstance(ui, dict):
                fail("R6", nid, "ui 类型错误")
            elif not covered:
                fail("R7", nid, "ui 为空")
            else:
                missing = sorted(fields_of(node) - covered)
                if missing:
                    fail("R6", nid, f"ui 未覆盖已填字段: {missing}")
                if state is not None and "state" not in covered:
                    fail("R8", nid, "有 state 但 ui 无 state 区")
                for key, element in ui.items():
                    if key in MARKERS and isinstance(element, dict) and "field" in element and element["field"] not in node:
                        fail("R6", nid, f"ui 元素 {key} 无对应功能字段")

            # R10 / R11 / R16 children
            children = node.get("children") if isinstance(node.get("children"), list) else []
            if depth > MAX_DEPTH:
                fail("R10", nid, f"children 深度 {depth} > {MAX_DEPTH}")
            if children and len(children) > CAPACITY_BY_DEPTH.get(depth, 0):
                fail("R11", nid, f"第 {depth} 层子体 {len(children)} > 容量 {CAPACITY_BY_DEPTH.get(depth, 0)}")
            slots: dict[Any, str] = {}
            for child in children:
                slot = (child.get("pos") or {}).get("slot")
                cid = child.get("id") or "?"
                if slot is None:
                    continue
                if slot in slots:
                    fail("R16", nid, f"子体 {slots[slot]} 与 {cid} 槽位重叠 {slot}")
                slots[slot] = cid

    # ---------- R17 / R18 模块开关（v4.0 §3.3 依赖规则）
    # 显式键依赖语义：仅当 key 与 dep 均在 modules 中显式声明、key 开而 dep 关时报违约；
    # 未声明键默认开，不触发。允许的组合（不判违约）：produce=off 无下游订阅；
    # subscribe=off 且 timer=off 仅被父统一体 fn 内直接调用。
    for unit in units:
        for node, _depth, _parent in walk(unit):
            nid = node.get("id") or unit.get("id") or "<anon>"
            mods = _module_switches(node, nid, fail)
            if not mods:
                continue
            for key, dep in MODULE_DEP.items():
                if key in mods and dep in mods and mods[key] and not mods[dep]:
                    fail("R18", nid, f"模块 {key}=on 但依赖 {dep}=off（v4.0 §3.3）")
            if mods.get("children") and not node.get("children"):
                fail("R18", nid, "children=on 却未声明子体（v4.0 §3.3）")
            state_decl = node.get("state")
            for key, sub in MODULE_REQ.items():
                if mods.get(key) and not (isinstance(state_decl, dict) and state_decl.get(sub)):
                    fail("R18", nid, f"{key}=on 但缺 state.{sub}（v4.0 §3.3）")

    # ---------- R14 键合合法性
    # 删除检验的语义（v0.7 F-BIND-13 / v11.0 E16）：删掉任一统一体后，其余统一体仍能编译运行。
    # 展开态下游在“上游缺失”时走默认分支（该订阅跳过，不视为结构非法）；
    # 因此结构性非法只包含：订阅了**既无上游产出者、也非引擎外部生产者**的流。
    produce = {u.get("id") or "": _topology(u)[0] for u in units}
    consume = {u.get("id") or "": _topology(u)[1] for u in units}
    external = configuration.get("external_producers") or {}
    all_streams = {s["name"] for s in configuration.get("streams", []) if isinstance(s, dict) and s.get("name")} if "deleting" not in configuration else set()
    declared_any = set(declared_streams)
    for downstream, streams in consume.items():
        for stream in streams:
            owners = [u for u, s in produce.items() if stream in s]
            if owners or stream in external:
                continue
            if configuration.get("deleting") and (stream in all_streams or stream in declared_any):
                continue  # 默认分支：上游被删除，订阅器走空输入继续运行
            fail("R14", downstream, f"订阅的流 {stream} 未声明或缺上游产出者")

    # ---------- R9 双向订阅必须有延迟统一体
    for a in produce:
        for b in produce:
            if a >= b:
                continue
            ab = produce[a] & consume.get(b, set())
            ba = produce[b] & consume.get(a, set())
            if ab and ba:
                by_id = {str(u.get("id") or ""): u for u in units}
                def explicit_buffer(uid: str) -> bool:
                    u = by_id.get(uid) or {}
                    params = u.get("params") if isinstance(u.get("params"), dict) else {}
                    delay = params.get("delay")
                    has_delay = isinstance(delay, (int, float)) and not isinstance(delay, bool) and delay > 0
                    has_timer = bool(u.get("timer"))
                    return has_delay and has_timer
                if not any(explicit_buffer(u) for u in (a, b)):
                    fail("R9", f"{a}|{b}", "双向订阅但无显式延迟/缓冲统一体打断（需 params.delay>0 且 timer）")

    # ---------- R12 产物哈希
    for mismatch in hash_mismatches or []:
        fail("R12", mismatch, "产物哈希与重生成哈希不一致（手改或不确定）")

    return _report(problems, forms)


def _report(problems: list[dict[str, str]], forms: dict[str, str]) -> dict[str, Any]:
    rules = sorted({p["rule"] for p in problems}, key=lambda r: int(r[1:]))
    return {"ok": not problems, "rules": rules, "problems": problems, "forms": forms}

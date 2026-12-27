"""性质推导器（v25.0 §3–§5，纯函数）。

协议不只是 R1–R16 检查表：输入统一体 8 字段配置，推导性质集合与角色，
并检查性质自洽性。角色不是配置里“填”的，而是从字段配置涌现出来。
本模块不读写文件、不依赖运行时，给定同一配置输出字节级一致的 JSON。
"""
from __future__ import annotations

from typing import Any

from ..core.protocol import (
    FORM_BIT, LAYERS, MAX_DEPTH, REQUIRED_FIELDS, form_is_legal, form_number,
    form_label, layer_of_depth, period_of_depth,
)
from .formation_modules import fields_of, ui_present


def _as_list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _children_depth(body: dict[str, Any]) -> int:
    """children 嵌套层数：叶子=0，一层子体=1，最大受协议层容量约束。"""
    kids = [c for c in _as_list(body.get("children")) if isinstance(c, dict)]
    if not kids:
        return 0
    return 1 + max(_children_depth(c) for c in kids)


def _descendant_count(body: dict[str, Any]) -> tuple[int, int]:
    """返回 (直接子体数, 全部后代数)。"""
    kids = [c for c in _as_list(body.get("children")) if isinstance(c, dict)]
    total = len(kids)
    for child in kids:
        total += _descendant_count(child)[1]
    return len(kids), total


def _saturation(body: dict[str, Any]) -> tuple[bool, list[str], int]:
    """八隅体饱和检查：8 字段必填/合法形态/外围自洽/ui 覆盖；返回 (ok, 原因, 已填字段数)。"""
    reasons: list[str] = []
    for f in REQUIRED_FIELDS:
        if body.get(f) in (None, "", [], {}):
            reasons.append(f"缺必填字段 {f}")
    n = form_number(body)
    if not form_is_legal(n):
        reasons.append(f"形态 F{n:02d}（{form_label(n)}）非法")
    state = body.get("state")
    if state is not None:
        if not isinstance(state, dict) or not state.get("schema"):
            reasons.append("state 缺 schema")
        elif not state.get("version"):
            reasons.append("state 缺 version")
    for timer in _as_list(body.get("timer")):
        if not isinstance(timer, dict):
            reasons.append("timer 条目类型非法")
            continue
        interval = timer.get("interval")
        if not isinstance(interval, (int, float)) or isinstance(interval, bool) or interval <= 0:
            reasons.append(f"timer {timer.get('kind', '?')} interval<=0")
        end_time = timer.get("end_time")
        if end_time != "inf" and not isinstance(end_time, (int, float)):
            reasons.append(f"timer {timer.get('kind', '?')} end_time 非法")
    ui = body.get("ui")
    if not isinstance(ui, dict) or not ui_present(body):
        reasons.append("ui 缺失或为空")
    else:
        missing = sorted(fields_of(body) - ui_present(body))
        if missing:
            reasons.append(f"ui 未覆盖已填字段: {missing}")
        if state is not None and "state" not in ui_present(body):
            reasons.append("有 state 但 ui 无 state 区")
    filled = sum(1 for f in FORM_BIT if body.get(f) not in (None, "", [], {}))
    filled += sum(1 for f in REQUIRED_FIELDS if body.get(f) not in (None, "", [], {}))
    return (not reasons), reasons, filled


def _estimate_reactivity(body: dict[str, Any], complexity: int) -> dict[str, Any]:
    """反应性 = fn 的计算成本估算（纯函数、结构化）：端口/状态/定时/嵌套加权。"""
    score = 0
    score += 2 * len(_as_list(body.get("subscribe"))) + 2 * len(_as_list(body.get("produce")))
    score += 2 if body.get("state") not in (None, {}, []) else 0
    score += 2 if _as_list(body.get("timer")) else 0
    score += 3 * complexity
    level = "high" if score >= 10 else ("medium" if score >= 5 else "low")
    return {"score": score, "level": level}


# v25.0 V11：性质推导器可替换，替换后协议语义（校验 ok/problems/形态）不变；性质只是视图不是本体
_PROPERTY_PROVIDER = {"current": "builtin"}
_PROPERTY_PROVIDERS: dict[str, Any] = {}


def register_property_provider(name: str, fn: Any) -> None:
    """注册可替换的性质推导器（纯函数：输入深拷贝配置，输出性质字段映射）。"""
    if not name or not callable(fn):
        raise ValueError("provider name/fn invalid")
    _PROPERTY_PROVIDERS[str(name)] = fn


def use_property_provider(name: str = "builtin") -> None:
    if name != "builtin" and name not in _PROPERTY_PROVIDERS:
        raise KeyError(f"unknown property provider: {name}")
    _PROPERTY_PROVIDER["current"] = str(name)


def current_property_provider() -> str:
    return _PROPERTY_PROVIDER["current"]


def _builtin_properties(body: dict[str, Any]) -> dict[str, Any]:
    """输入 8 字段配置，输出性质集合 + 自洽性检查（v25.0 §4.2 纯函数）。"""
    if not isinstance(body, dict):
        return {"ok": False, "consistent": False, "reasons": ["配置不是对象"], "role": "非法",
                "valence": 0, "direction": "neutral", "direction_label": "中性", "memory": False,
                "initiative": False, "complexity": 0, "cohesion": 0.0, "stability": False,
                "saturation": {"ok": False, "filled": 0, "reasons": ["配置不是对象"]},
                "reactivity": {"score": 0, "level": "low"}, "inert": True,
                "bond_type": "无键", "form": "F00", "form_label": form_label(0),
                "family": 0, "period": "K", "ports": {"in": 0, "out": 0}}

    ports_in = len(_as_list(body.get("subscribe")))
    ports_out = len(_as_list(body.get("produce")))
    valence = ports_in + ports_out
    delta = ports_out - ports_in
    direction = "source" if delta > 0 else ("sink" if delta < 0 else "neutral")
    direction_label = {"source": "源倾向", "sink": "汇倾向", "neutral": "中性和"}[direction]
    memory = body.get("state") not in (None, {}, [])
    initiative = bool(_as_list(body.get("timer")))
    complexity = _children_depth(body)
    direct_children, total_desc = _descendant_count(body)
    cohesion = round(direct_children / total_desc, 4) if total_desc else 0.0
    stable, sat_reasons, filled = _saturation(body)
    reactivity = _estimate_reactivity(body, complexity)
    inert = ports_in == 0 and ports_out == 0 and not initiative and total_desc == 0
    n = form_number(body)
    form = f"F{n:02d}"

    # 角色从性质组合涌现（v25.0 §4.3）；不读取/不要求配置显式 role 字段。
    role = "通用统一体"
    if inert:
        role = "惰性（非法）"
    elif complexity > 0:
        role = "复合"
    elif memory and initiative and valence >= 2:
        role = "纯池"
    elif not memory and ports_out > 0 and ports_in == 0 and initiative:
        role = "纯源"
    elif not memory and ports_in > 0 and ports_out == 0 and not initiative:
        role = "纯汇"
    elif not memory and initiative and valence >= 1:
        role = "定时统一体"
    elif not memory and valence == 2 and direction == "neutral" and not initiative:
        role = "纯算子"
    elif memory:
        role = "有状态统一体"

    # 键型（v25.0 §5.2）：方向性决定键型。
    if inert:
        bond_type = "无键"
    elif direction == "source" and not memory:
        bond_type = "离子键（源）"
    elif direction == "sink" and not memory:
        bond_type = "离子键（汇）"
    elif ports_out > 1 and ports_out > ports_in:
        bond_type = "金属键（扇出）"
    elif ports_in and ports_out:
        bond_type = "共价键（双向，需延迟打断）"
    else:
        bond_type = "单向外键"

    # 性质自洽性（v25.0 §4.2）：惰性、不稳定、无端口却有外围能力等。
    reasons: list[str] = []
    if inert:
        reasons.append("惰性：无端口 + 无定时 + 无子体，不能存在于系统中")
    if not stable:
        reasons.extend(sat_reasons)
    if valence == 0 and not inert and total_desc == 0 and not initiative:
        reasons.append("化合价为 0 但非惰性：有能力却无端口")
    if direction == "source" and ports_in > 0:
        reasons.append("方向性=源但 subscribe 非空")
    if direction == "sink" and ports_out > 0:
        reasons.append("方向性=汇但 produce 非空")
    consistent = not reasons

    # 周期/族（v20.0 §2）：children 深度+1 → 层 K/L/M/N；输出端口数 → 族（>8 原样保留）。
    depth_level = min(complexity + 1, MAX_DEPTH + 1)
    period = period_of_depth(depth_level) if depth_level <= MAX_DEPTH else ">N"
    layer = layer_of_depth(depth_level) if depth_level <= MAX_DEPTH else ">N"
    family = ports_out if ports_out <= 8 else f">{8}"

    return {
        "ok": consistent,
        "consistent": consistent,
        "reasons": reasons,
        "role": role,
        "valence": valence,
        "ports": {"in": ports_in, "out": ports_out},
        "direction": direction,
        "direction_label": direction_label,
        "memory": bool(memory),
        "initiative": bool(initiative),
        "complexity": complexity,
        "cohesion": cohesion,
        "stability": bool(stable),
        "saturation": {"ok": bool(stable), "filled": filled, "reasons": sat_reasons},
        "reactivity": reactivity,
        "inert": bool(inert),
        "bond_type": bond_type,
        "form": form,
        "form_label": form_label(n),
        "period": period,
        "layer": layer,
        "family": family,
        "layers_total": len(LAYERS),
    }


# ---------------------------------------------------------------- v20.0 化学键派生
BOND_TYPES = ("共价键", "离子键", "金属键", "氢键", "配位键")


def _flatten_bodies(bodies: list[Any]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []

    def walk(node: Any) -> None:
        if not isinstance(node, dict):
            return
        out.append(node)
        for child in _as_list(node.get("children")):
            walk(child)

    for b in bodies:
        walk(b)
    return out


def _has_delay(body: dict[str, Any]) -> bool:
    params = body.get("params") if isinstance(body.get("params"), dict) else {}
    delay = params.get("delay")
    return bool(isinstance(delay, (int, float)) and not isinstance(delay, bool) and delay > 0 and _as_list(body.get("timer")))


def bonds_of(config: dict[str, Any]) -> dict[str, Any]:
    """v20.0 §3 化学键 = 流契约：从真实 produce/subscribe/filter/materializer/delay 推导五类键并校验。"""
    bodies = _flatten_bodies(list(config.get("bodies") or []))
    by_id = {str(b.get("id") or ""): b for b in bodies if b.get("id")}
    stream_cfg = {str(s.get("name")): s for s in (config.get("streams") or []) if isinstance(s, dict) and s.get("name")}
    produces: dict[str, list[str]] = {}
    subs: dict[str, list[tuple[str, Any]]] = {}
    for bid, body in by_id.items():
        for item in _as_list(body.get("produce")):
            name = str(item.get("stream") if isinstance(item, dict) else item)
            if name:
                produces.setdefault(name, []).append(bid)
        for item in _as_list(body.get("subscribe")):
            name = str(item.get("stream") if isinstance(item, dict) else item)
            if name:
                subs.setdefault(name, []).append((bid, item))

    def mutual(a: str, b: str) -> bool:
        if a == b:
            return False
        a_sub = {str(x.get("stream") if isinstance(x, dict) else x) for x in _as_list(by_id[a].get("subscribe"))}
        b_sub = {str(x.get("stream") if isinstance(x, dict) else x) for x in _as_list(by_id[b].get("subscribe"))}
        a_prod = {str(x.get("stream") if isinstance(x, dict) else x) for x in _as_list(by_id[a].get("produce"))}
        b_prod = {str(x.get("stream") if isinstance(x, dict) else x) for x in _as_list(by_id[b].get("produce"))}
        return bool((a_sub & b_prod) and (b_sub & a_prod))

    bonds: list[dict[str, Any]] = []
    violations: list[dict[str, str]] = []
    seen: set[tuple[str, str, str, str]] = set()
    for stream in sorted(set(produces) | set(subs)):
        producers = produces.get(stream, [])
        consumers = subs.get(stream, [])
        plain_ids = [sid for sid, item in consumers if not (isinstance(item, dict) and item.get("filter") not in (None, {}, []))]
        for pid in producers:
            pbody = by_id[pid]
            for sid, item in consumers:
                if sid == pid:
                    continue
                sub_filter = item.get("filter") if isinstance(item, dict) else None
                bid_key = (pid, sid, stream, "")
                vrule, vdetail = "", ""
                if mutual(pid, sid):
                    btype = "共价键"
                    ok = _has_delay(pbody) or _has_delay(by_id[sid])
                    if not ok:
                        vrule = "CHEM-R9"
                        vdetail = f"共价键 ({stream}) 缺少显式延迟/缓冲统一体打断（params.delay>0 且 timer）"
                elif str((pbody.get("behavior") or {}).get("kind") or "") == "materializer":
                    btype, ok = "配位键", True
                elif sub_filter not in (None, {}, []):
                    btype = "氢键"
                    ok = isinstance(sub_filter, dict) and isinstance(sub_filter.get("kind"), str) and bool(sub_filter["kind"].strip())
                    if not ok:
                        vrule = "CHEM-FILTER"
                        vdetail = f"氢键 ({stream}) 过滤条件未在每个订阅端口声明合法 kind（filter 必须为带 kind 的声明对象）"
                elif len(plain_ids) > 1 and len(producers) == 1:
                    btype, ok = "金属键", True
                else:
                    btype, ok = "离子键", True
                key = (pid, sid, stream, btype)
                if key in seen:
                    continue
                seen.add(key)
                row = {"from": pid, "to": sid, "stream": stream, "type": btype, "ok": bool(ok)}
                if btype == "金属键":
                    row["fanout"] = len(plain_ids)
                if btype == "氢键":
                    row["filter"] = sub_filter
                if btype == "配位键":
                    row["materializer"] = pid
                if btype == "共价键":
                    row["delay_from"] = pid if _has_delay(pbody) else (sid if _has_delay(by_id[sid]) else None)
                bonds.append(row)
                if not ok:
                    violations.append({"rule": vrule or "CHEM", "where": f"{pid}|{sid}", "detail": vdetail})
    counts = {t: sum(1 for b in bonds if b["type"] == t) for t in BOND_TYPES}
    return {"ok": not violations, "bonds": bonds, "counts": counts, "violations": violations,
            "types": list(BOND_TYPES), "streams": len(stream_cfg), "bodies": len(by_id)}


def properties_of(body: dict[str, Any], provider: str | None = None) -> dict[str, Any]:
    """性质推导入口（v25 V11）：默认内置推导器；可替换推导器只覆盖性质视图，校验语义保持不变。"""
    base = _builtin_properties(body)
    name = provider if provider is not None else _PROPERTY_PROVIDER["current"]
    if name != "builtin":
        fn = _PROPERTY_PROVIDERS.get(name)
        if not callable(fn):
            raise KeyError(f"unknown property provider: {name}")
        alt = fn(_deepcopy_input(body))
        if not isinstance(alt, dict):
            raise TypeError("property provider must return dict")
        merged = {**base, **alt, "provider": name, "builtin_consistent": base.get("consistent"),
                  "builtin_role": base.get("role")}
        return merged
    out = dict(base)
    out["provider"] = "builtin"
    return out


def _deepcopy_input(body: Any) -> Any:
    import copy
    return copy.deepcopy(body)


# 兼容公开别名（性质/键派生公开名）
derive_properties = properties_of
derive_bonds = bonds_of


def unstable_bodies(config: dict[str, Any]) -> list[dict[str, Any]]:
    """v25 V11：稳定性=false 的统一体不得存在/生成；递归检查 bodies/children。"""
    out: list[dict[str, Any]] = []
    def walk(items: Any) -> None:
        for b in items or []:
            if not isinstance(b, dict):
                continue
            pr = properties_of(b)
            if not pr.get("stability"):
                out.append({"id": str(b.get("id") or "<anon>"), "reasons": list(pr.get("reasons") or [])})
            walk(b.get("children"))
    if isinstance(config, dict):
        walk(config.get("bodies"))
    return out


def all_properties(config: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """v25 V12/V13：结构→配置→性质→角色在顶层与嵌套 children 全层级同一抽象。"""
    out: dict[str, dict[str, Any]] = {}
    def walk(items: Any) -> None:
        for b in items or []:
            if not isinstance(b, dict):
                continue
            out[str(b.get("id") or "<anon>")] = properties_of(b)
            walk(b.get("children"))
    if isinstance(config, dict):
        walk(config.get("bodies"))
    return out

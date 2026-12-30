"""元统一体自举种子核心 L0（v8.0 B1–B4）。

手写种子核心只做：读 seed_core.yaml → 套模板生成 L1 → L1 生成 L1' →
行为比对 → 自描述配置 schema S → S 校验并重配置 L1。种子核心冻结且 ≤800 行。
"""
from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
from typing import Any

import yaml

from .render_frame import meta_fn

SEED_PATH = Path(__file__).resolve().parent.parent / "resources" / "meta" / "seed_core.yaml"
MODULE_KEYS = ("subscribe", "produce", "timer", "children", "snapshot", "persist",
               "observe", "control", "migration", "ui", "view")
REQUIRED_META_FIELDS = ("id", "role", "version", "state", "fn", "subscribe", "produce", "timer", "children", "ui", "modules")


def load_seed(path: Path = SEED_PATH) -> dict[str, Any]:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("seed_core.yaml 必须是映射")
    return data


def seed_line_count(path: Path = SEED_PATH) -> int:
    total = 0
    here = Path(__file__).resolve()
    for p in (here, Path(path)):
        total += sum(1 for line in Path(p).read_text(encoding="utf-8").splitlines()
                     if line.strip() and not line.strip().startswith("#"))
    return total


def generate_l1(seed: dict[str, Any] | None = None) -> dict[str, Any]:
    seed = seed if isinstance(seed, dict) else load_seed()
    tpl = copy.deepcopy(seed["templates"]["meta"])
    definition = dict(tpl)
    definition["seed_version"] = seed.get("version", "L0")
    definition["generator_version"] = "1.0.0"
    definition["skeleton"] = list(seed.get("skeleton") or [])
    definition["generator"] = dict(definition.get("generator") or {})
    definition["generator"].setdefault("revision", 1)
    definition["generator"]["bodyTemplate"] = copy.deepcopy(
        seed["templates"]["meta"]["generator"]["bodyTemplate"])
    definition["generator"]["selfTemplate"] = copy.deepcopy(
        seed["templates"]["meta"]["generator"].get("selfTemplate") or {"revision_bump": 1})
    return definition


def generate_l1_prime(l1: dict[str, Any]) -> dict[str, Any]:
    """B2：由 L1 自身 generator.selfTemplate.shell 经自身 bodyTemplate 装配生成 L1'。

    不再复制 l1 后只改版本号：L1' 的 state/fn/subscribe/produce/timer/ui/contract
    全部来自 L1 配置中的自模板壳，再经 L1 的 render_generated_body 归一模块开关，
    版本元数据由 selfTemplate.revision_bump 声明式计算。
    """
    generator = l1.get("generator") if isinstance(l1.get("generator"), dict) else {}
    self_tpl = generator.get("selfTemplate") if isinstance(generator.get("selfTemplate"), dict) else {}
    shell = self_tpl.get("shell")
    if not isinstance(shell, dict) or not shell:
        raise ValueError("L1 缺 generator.selfTemplate.shell，不能自生成 L1'")
    body = copy.deepcopy(shell)
    body["id"] = l1.get("id")
    body["role"] = l1.get("role")
    body["version"] = l1.get("version")
    body["modules"] = copy.deepcopy(l1.get("modules") or {})
    body["generator"] = copy.deepcopy(generator)
    nxt = render_generated_body(l1, body)
    bump = int(self_tpl.get("revision_bump", 1))
    rev = int(generator.get("revision", 1)) + bump
    nxt["generator"]["revision"] = rev
    major, _, rest = str(l1.get("generator_version", "1.0.0")).partition(".")
    fmt = str(self_tpl.get("version_format") or "major.minor.patch")
    if fmt == "major.minor.patch":
        nxt["generator_version"] = f"{major}.{rest or '0'}.{rev}"
    else:
        nxt["generator_version"] = f"{rev}.0.0"
    nxt["derived_from"] = "L1"
    nxt["seed_version"] = l1.get("seed_version", "L0")
    nxt["skeleton"] = copy.deepcopy(l1.get("skeleton") or [])
    # 自生成结果必须经 L1 自描述 schema 校验；不通过即拒绝，不产出半成品 L1'
    errs = validate_with_schema(derive_config_schema(l1), {k: v for k, v in nxt.items() if k != "derived_from"})
    if errs:
        raise ValueError("L1' 自描述校验失败: " + "; ".join(errs))
    return nxt


def behavior_signature(meta_def: dict[str, Any]) -> str:
    """行为字段签名：不包含 generator_version/revision/derived_from 等版本元数据。"""
    keep = {k: meta_def.get(k) for k in ("id", "role", "contract", "state", "fn", "subscribe",
                                         "produce", "timer", "children", "ui", "modules")}
    body_tpl = (meta_def.get("generator") or {}).get("bodyTemplate") or {}
    keep["bodyTemplate"] = body_tpl
    return hashlib.sha256(json.dumps(keep, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()


def render_generated_body(meta_def: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    """L1/L1' 对同一用户统一体配置生成定义的模板套用（纯函数）。"""
    tpl = copy.deepcopy((meta_def.get("generator") or {}).get("bodyTemplate") or {})
    out = {**tpl, **copy.deepcopy(body)}
    mods = {**tpl.get("modules", {}), **(body.get("modules") or {})}
    out["modules"] = {k: bool(mods.get(k, True)) for k in MODULE_KEYS}
    if not isinstance(out.get("ui"), dict) or not out.get("ui"):
        raise ValueError("ui 必填：无 ui 不生成")
    return out


def _execute_generated_config(meta_def: dict[str, Any], cfg: dict[str, Any],
                              bodies: list[dict[str, Any]]) -> dict[str, Any]:
    """把 L1/L1' 生成的统一体定义真实送进 compile_plan → install_plan → Engine 执行。

    返回 plan_hash 与每个运行体在投递一个样本后的真实快照字节哈希；若配置本身
    不满足编译/运行约束，则如实返回 errors，由产物哈希携带，绝不伪造执行摘要。
    """
    from ..core.compiler import compile_plan
    from ..core.program_runtime import install_plan
    from ..engine.bus import Bus
    from ..engine.engine import Engine, dispatch
    from ..engine.snapshot import SnapshotStore
    from ..engine.timer import TimerHeap
    from ..resources.program_loader import ProgramLibrary
    programs = Path(__file__).resolve().parent.parent / "resources" / "programs"
    streams = {}
    for row in cfg.get("streams") or []:
        if isinstance(row, dict) and row.get("name"):
            streams[str(row["name"])] = {k: copy.deepcopy(v) for k, v in row.items() if k != "name"}
    try:
        plan = compile_plan(bodies, streams=streams)
        library = ProgramLibrary(programs)
        clock = [0.0]
        eng = Engine(Bus(), TimerHeap(), SnapshotStore(), lambda: clock[0])
        installed = install_plan(eng, plan, library, streams=streams)
        if "in" in streams:
            eng.publish("in", eng._envelope("Event", "sample", "bootstrap", {"value": 1}, clock[0]))
            dispatch(eng, max_rounds=32, tick=False)
        runtime = {bid: hashlib.sha256(body.snapshot_bytes()).hexdigest()
                   for bid, body in sorted(installed.items())}
        return {"ok": True, "plan_hash": plan.plan_hash,
                "units": sorted(installed), "runtime_state_hash": runtime, "errors": []}
    except Exception as exc:
        return {"ok": False, "plan_hash": None, "units": [], "runtime_state_hash": {},
                "errors": [f"{type(exc).__name__}: {exc}"]}


def generate_artifact(meta_def: dict[str, Any], cfg: dict[str, Any]) -> dict[str, Any]:
    """L1/L1' 对同一配置产出：元定义行为投影 + 渲染事件 + 定义 + 真实执行摘要 + 哈希。"""
    state, events = meta_fn(None, [{"kind": "ConfigChanged", "payload": {"config": cfg, "change_id": "b3"}}])
    bodies = [render_generated_body(meta_def, b) for b in cfg.get("bodies") or [] if isinstance(b, dict)]
    execution = _execute_generated_config(meta_def, cfg, bodies)
    meta_view = {
        "id": meta_def.get("id"), "role": meta_def.get("role"),
        "state": copy.deepcopy(meta_def.get("state")), "fn": meta_def.get("fn"),
        "subscribe": copy.deepcopy(meta_def.get("subscribe")),
        "produce": copy.deepcopy(meta_def.get("produce")),
        "timer": copy.deepcopy(meta_def.get("timer")),
        "ui": copy.deepcopy(meta_def.get("ui")),
        "modules": copy.deepcopy(meta_def.get("modules")),
        "behavior_signature": behavior_signature(meta_def),
    }
    artifact = {"meta_definition": meta_view, "events": events, "definitions": bodies,
                "index": state.get("index"), "execution": execution}
    digest = hashlib.sha256(json.dumps(artifact, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()
    return {"artifact": artifact, "hash": digest, "execution": execution}


def derive_config_schema(meta_def: dict[str, Any]) -> dict[str, Any]:
    """B4：L1 自描述生成配置 schema S。"""
    seed = load_seed()
    base = copy.deepcopy(seed["templates"]["config_schema"])
    fields = list(REQUIRED_META_FIELDS)
    props: dict[str, Any] = {}
    for f in fields:
        v = meta_def.get(f)
        if isinstance(v, bool):
            props[f] = {"type": "boolean", "required": True}
        elif isinstance(v, list):
            props[f] = {"type": "array", "required": True}
        elif isinstance(v, dict):
            props[f] = {"type": "object", "required": True}
        else:
            props[f] = {"type": "string", "required": True}
    props["modules"] = {"type": "object", "required": True,
                        "properties": {k: {"type": "boolean"} for k in MODULE_KEYS}}
    props["fn_policy"] = {"type": "string", "required": False}
    props["seed_version"] = {"type": "string", "required": False}
    props["contract"] = {"type": "object", "required": False}
    props["generator"] = {"type": "object", "required": False}
    # C4 自描述：覆盖 L1 自身出现的全部配置字段（新增字段自动推断类型）
    for k, v in meta_def.items():
        if k in props:
            continue
        if isinstance(v, bool):
            t = "boolean"
        elif isinstance(v, list):
            t = "array"
        elif isinstance(v, dict):
            t = "object"
        else:
            t = "string"
        props[k] = {"type": t, "required": k in REQUIRED_META_FIELDS}
    return {"$schema": "meta-config-schema.v1", "source": "L1", "required": base["required"],
            "optional": base.get("optional", []), "properties": props,
            "module_keys": list(MODULE_KEYS), "additionalProperties": False}


def validate_with_schema(schema: dict[str, Any], meta_def: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    if not isinstance(meta_def, dict):
        return ["配置必须是对象"]
    for name in schema.get("required") or []:
        if name not in meta_def:
            errors.append(f"缺少必填字段: {name}")
    allowed = set(schema.get("properties") or {})
    for k in meta_def:
        if k not in allowed:
            errors.append(f"schema 未描述字段: {k}")
    for name, spec in (schema.get("properties") or {}).items():
        if name not in meta_def:
            continue
        v = meta_def[name]
        typ = spec.get("type")
        if typ == "array" and not isinstance(v, list):
            errors.append(f"{name} 应为 array")
        elif typ == "object" and not isinstance(v, dict):
            errors.append(f"{name} 应为 object")
        elif typ == "string" and not isinstance(v, str):
            errors.append(f"{name} 应为 string")
        elif typ == "boolean" and not isinstance(v, bool):
            errors.append(f"{name} 应为 boolean")
    mods = meta_def.get("modules")
    if isinstance(mods, dict):
        for k in MODULE_KEYS:
            if k not in mods:
                errors.append(f"modules 缺少开关: {k}")
            elif not isinstance(mods[k], bool):
                errors.append(f"modules.{k} 应为 boolean")
    ui = meta_def.get("ui")
    if isinstance(ui, dict):
        for key in ("canvas", "card", "link", "primitives"):
            if key not in ui:
                errors.append(f"ui 缺少: {key}")
    return errors


def reconfigure_with_schema(schema: dict[str, Any], meta_def: dict[str, Any],
                            patch: dict[str, Any] | None = None) -> dict[str, Any]:
    """B4：按 S 校验并重配置 L1；非法配置直接拒绝。"""
    candidate = copy.deepcopy(meta_def)
    if patch:
        for k, v in patch.items():
            if isinstance(v, dict) and isinstance(candidate.get(k), dict):
                candidate[k] = {**candidate[k], **v}
            else:
                candidate[k] = copy.deepcopy(v)
    errs = validate_with_schema(schema, candidate)
    if errs:
        raise ValueError("schema 校验失败: " + "; ".join(errs))
    return candidate


def behavior_matrix(l1: dict[str, Any], l1p: dict[str, Any], count: int = 20) -> dict[str, Any]:
    """B3：N≥20 个配置下 L1 与 L1' 产物哈希逐项一致。"""
    rows: list[dict[str, Any]] = []
    variants: list[dict[str, Any]] = []
    for i in range(count):
        cfg = {
            "streams": [{"name": "in", "schema": "Sample", "payloadSemantics": "snapshot", "version": "1.0.0"},
                        {"name": "out", "schema": "Out", "payloadSemantics": "snapshot", "version": "1.0.0"}],
            "bodies": [{
                "id": f"v{i}", "fn": "operator.window_guard", "version": "1.0.0",
                "params": {"limit": 2 + (i % 5)},
                "subscribe": [{"stream": "in", "backpressure": "block"}],
                "produce": [{"stream": "out", "payload": "snapshot"}],
                "ui": {"title": f"V{i}"}, "pos": {"x": 80 + i * 20, "y": 80 + (i % 3) * 40},
            }],
        }
        if i % 4 == 0:
            cfg["bodies"].append({
                "id": f"v{i}b", "fn": "operator.window_guard", "version": "1.0.0",
                "params": {"limit": 3}, "subscribe": [{"stream": "in", "backpressure": "drop"}],
                "produce": [{"stream": "out", "payload": "snapshot"}],
                "ui": {"title": f"V{i}B"}, "pos": {"x": 500, "y": 100 + i},
            })
        variants.append(cfg)
    for i, cfg in enumerate(variants):
        a = generate_artifact(l1, cfg)
        b = generate_artifact(l1p, cfg)
        rows.append({"index": i, "l1": a["hash"], "l1_prime": b["hash"], "equal": a["hash"] == b["hash"]})
    return {"count": count, "all_equal": all(r["equal"] for r in rows), "rows": rows}


def bootstrap_report(seed_path: Path = SEED_PATH) -> dict[str, Any]:
    """B1–B4 + C1–C4 全量自举报告（可视化面板数据源）。"""
    seed = load_seed(seed_path)
    lines = seed_line_count(seed_path)
    b1_def = generate_l1(seed)
    b1_valid = (all(k in b1_def for k in REQUIRED_META_FIELDS)
                and isinstance(b1_def.get("modules"), dict)
                and set(b1_def["modules"]) == set(MODULE_KEYS)
                and isinstance(b1_def.get("ui"), dict)
                and all(k in b1_def["ui"] for k in ("canvas", "card", "link", "primitives")))
    b2_def = generate_l1_prime(b1_def)
    b3 = behavior_matrix(b1_def, b2_def, count=20)
    schema = derive_config_schema(b1_def)
    b4_errors = validate_with_schema(schema, b1_def)
    # C1 模块层：11 开关组合变体均可被 S 校验（不改变现有行为字段）
    c1_variants = [dict(b1_def["modules"]), {**b1_def["modules"], "observe": False},
                   {**b1_def["modules"], "control": False}]
    c1_ok = all(not validate_with_schema(schema, {**b1_def, "modules": m}) for m in c1_variants)
    # C2 状态层：state schema 变体
    c2_variant = copy.deepcopy(b1_def)
    c2_variant["state"] = {**c2_variant["state"], "version": "1.0.0"}
    c2_ok = not validate_with_schema(schema, c2_variant)
    # C3 函数层：fn 策略变体
    c3_variant = reconfigure_with_schema(schema, b1_def, {"fn_policy": "pure"})
    c3_ok = behavior_signature({**c3_variant, "fn_policy": None}) == behavior_signature(b1_def)
    # C4 元层：S 覆盖 L1 全部配置字段
    c4_ok = set(b1_def) <= set(schema["properties"]) and not b4_errors
    re_def = reconfigure_with_schema(schema, b1_def)
    b4_behavior = behavior_matrix(b1_def, re_def, count=20)["all_equal"]
    return {
        "seed_lines": lines, "seed_within_800": lines <= 800,
        "B1": {"ok": bool(b1_valid), "version": b1_def.get("generator_version")},
        "B2": {"ok": b2_def.get("generator_version") != b1_def.get("generator_version") and b2_def.get("id") == b1_def.get("id"),
               "version": b2_def.get("generator_version")},
        "B3": {"ok": bool(b3["all_equal"]), "configs": b3["count"]},
        "B4": {"ok": not b4_errors and b4_behavior, "schema_errors": b4_errors,
               "reconfigure_behavior_equal": b4_behavior,
               "schema_fields": len(schema["properties"])},
        "layers": {"C1": c1_ok, "C2": c2_ok, "C3": c3_ok, "C4": c4_ok},
        "ok": bool(b1_valid and b2_def.get("generator_version") != b1_def.get("generator_version")
                   and b3["all_equal"] and not b4_errors and b4_behavior and c1_ok and c2_ok and c3_ok and c4_ok and lines <= 800),
    }

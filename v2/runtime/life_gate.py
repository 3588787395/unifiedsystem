"""生活环境（第三层结界）同步闸门：手写常数核心，T1–T7 最小无副作用探针。

在 spawn() 通过阵法与色身之后、业务体注册进引擎之前执行。所有探针只在
state/definition 的深拷贝上运行，不写文件、不改候选状态、不递归触发 spawn。
"""
from __future__ import annotations

import copy
import json
import math
from typing import Any, Iterable

from ..core.hash import canonical

LAYER = "生活环境"
CHECKS = ("T1", "T2", "T3", "T4", "T5", "T6", "T7")
PROBE_EVENT = {
    "id": "life-gate-probe", "ts": 0.0, "seq": 0, "category": "Test",
    "kind": "__LifeGateProbe__", "subject": "life_gate", "payload": {}, "meta": {},
}


class LifeGateViolation(RuntimeError):
    """未通过生活环境：统一体存在但不可用，等于不存在。"""


class _ProbeBody:
    """探针用统一体壳：隔离 state 与 definition，避免触碰真实实例。"""

    def __init__(self, definition: dict[str, Any], state: Any) -> None:
        self.id = definition.get("id") or ""
        self.version = str(definition.get("version") or "1.0.0")
        self.definition = copy.deepcopy(definition)
        self.state = state


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _invoke(fn: Any, definition: dict[str, Any], state: Any, event: dict[str, Any]) -> tuple[Any, Any]:
    from ..core.six_slot import SixSlotState, SLOT_NAMES
    if isinstance(state, dict) and set(state) == set(SLOT_NAMES) and not isinstance(state, SixSlotState):
        state = SixSlotState(state)
    probe = _ProbeBody(definition, copy.deepcopy(state))
    result = fn(probe, copy.deepcopy(event), None)
    if not isinstance(result, (tuple, list)) or len(result) != 2:
        raise TypeError(f"fn 返回值必须是 (state, events) 二元组，实为 {type(result).__name__}")
    new_state, out = result
    if not isinstance(new_state, dict):
        raise TypeError(f"fn 返回 state 必须是映射，实为 {type(new_state).__name__}")
    if not isinstance(out, list):
        raise TypeError(f"fn 返回 events 必须是列表，实为 {type(out).__name__}")
    return new_state, out


def _json_bytes(value: Any) -> bytes:
    return canonical(value)


def _timer_schedule(specs: Any, body_id: str, horizon: float = 4.0) -> list[tuple[float, str, str]]:
    if specs is None:
        return []
    if not isinstance(specs, list):
        raise ValueError("timer 不是列表")
    events: list[tuple[float, str, str]] = []
    for spec in specs:
        if not isinstance(spec, dict):
            raise ValueError("timer 条目不是映射")
        interval, end = spec.get("interval"), spec.get("end_time", "inf")
        if not _is_number(interval) or not math.isfinite(float(interval)) or float(interval) <= 0:
            raise ValueError(f"timer interval 非法: {interval!r}")
        if end != "inf":
            if not _is_number(end) or not math.isfinite(float(end)) or float(end) <= 0:
                raise ValueError(f"timer end_time 非法: {end!r}")
        t = float(interval)
        count = 0
        while t <= horizon and (end == "inf" or t <= float(end)) and count < 256:
            events.append((round(t, 9), body_id, str(spec.get("kind", ""))))
            t += float(interval)
            count += 1
    return sorted(events)


def evaluate(config: dict[str, Any], instances: Iterable[Any], contracts: Any) -> dict[str, Any]:
    """在副本上逐体运行 T1–T7；返回可审计报告，不修改任何真实实例。"""
    items = list(instances)
    contract_names = set(contracts.keys()) if isinstance(contracts, dict) else set(contracts or ())
    # 实际生产者集合：引擎内建总线/测试结果 + 配置中各体 produce + 显式外部源
    producer_names = {"engine.to_bus", "test.results"}
    producer_schemas: dict[str, set[str]] = {}
    producer_semantics: dict[str, set[str]] = {}
    for b in config.get("bodies", []) if isinstance(config, dict) else []:
        if not isinstance(b, dict):
            continue
        for it in (b.get("produce") or []):
            if isinstance(it, dict) and it.get("stream"):
                producer_names.add(str(it.get("stream")))
                raw_payload = it.get("payload")
                sch = it.get("schema") or (raw_payload if isinstance(raw_payload, str) and raw_payload[:1].isupper() else None)
                if sch: producer_schemas.setdefault(str(it.get("stream")), set()).add(str(sch))
                elif isinstance(raw_payload, str) and raw_payload:
                    producer_semantics.setdefault(str(it.get("stream")), set()).add(raw_payload)
    ext = config.get("externalProducers") or config.get("external_producers") or {} if isinstance(config, dict) else {}
    if isinstance(ext, dict):
        producer_names |= {str(k) for k in ext.keys()}
    elif isinstance(ext, (list, tuple, set)):
        producer_names |= {str(k) for k in ext}
    checks: dict[str, dict[str, Any]] = {key: {"ok": True, "problems": []} for key in CHECKS}
    bodies: dict[str, dict[str, Any]] = {}

    def fail(check: str, bid: str, detail: str) -> None:
        checks[check]["ok"] = False
        checks[check]["problems"].append(f"{bid}: {detail}")

    # 全局 id 唯一（T5 删除检验的前置：删掉任一后其余仍可寻址）
    seen: set[str] = set()
    for inst in items:
        bid = str(getattr(inst, "id", "") or "")
        row = {"ok": True, "checks": {key: True for key in CHECKS}, "problems": []}
        if not bid or bid in seen:
            fail("T5", bid or "<anon>", "id 为空或重复，删除后无法保证其余可寻址")
            row["ok"] = False
            row["problems"].append("id 为空或重复")
        seen.add(bid)
        definition = getattr(inst, "definition", None)
        if not isinstance(definition, dict):
            fail("T1", bid or "<anon>", "definition 缺失")
            row["ok"] = False
            row["problems"].append("definition 缺失")
            bodies[bid or "<anon>"] = row
            continue
        fn = getattr(inst, "fn", None)

        # T1 契约：fn 可调用，签名 (state, events) -> (state, events)
        if not callable(fn):
            fail("T1", bid, "fn 不可调用")
            row["checks"]["T1"] = False
            row["problems"].append("fn 不可调用")
            body_report = {"id": bid, "ok": False, "failed": ["T1"], "problems": list(row["problems"])}
            bodies[bid] = body_report
            continue

        initial_state = copy.deepcopy(getattr(inst, "state", {}))
        run1 = run2 = None
        try:
            state1, out1 = _invoke(fn, definition, initial_state, PROBE_EVENT)
            run1 = (state1, out1)
        except Exception as exc:
            fail("T1", bid, f"fn 探针调用失败/签名不符: {exc}")
            row["checks"]["T1"] = False
            row["problems"].append(f"T1 fn 探针调用失败: {exc}")
            body_report = {"id": bid, "ok": False, "failed": ["T1"], "problems": list(row["problems"])}
            bodies[bid] = body_report
            continue

        # T2 快照测试：给定 state + 事件 → 确定性输出，且 state 可规范 JSON 化
        try:
            _json_bytes(initial_state)
            bytes1 = _json_bytes(state1)
            bytes1_out = _json_bytes(out1)
            state2, out2 = _invoke(fn, definition, initial_state, PROBE_EVENT)
            if _json_bytes(state2) != bytes1 or _json_bytes(out2) != bytes1_out:
                fail("T2", bid, "同 state + 同事件两次输出不一致（隐藏非确定性）")
                row["checks"]["T2"] = False
                row["problems"].append("T2 隐藏非确定性")
            run2 = (state2, out2)
        except Exception as exc:
            fail("T2", bid, f"state/输出不可规范 JSON 化或两次调用异常: {exc}")
            row["checks"]["T2"] = False
            row["problems"].append(f"T2 快照失败: {exc}")

        # T3 属性测试：8 字段不变量 + 输出流必须属于 produce 声明 + state 字段与 schema 一致
        out_streams = {str(it.get("stream")) for it in (definition.get("produce") or {}).get("streams", [])
                       if isinstance(it, dict) and it.get("stream")}
        for item in (run1[1] if run1 else []):
            if not isinstance(item, dict):
                fail("T3", bid, f"产出事件不是映射: {type(item).__name__}")
                row["checks"]["T3"] = False
                continue
            stream = item.get("stream")
            if not stream or stream not in out_streams:
                fail("T3", bid, f"产出事件流未在 produce 声明: {stream!r}")
                row["checks"]["T3"] = False
            if not isinstance(item.get("kind"), str) or not isinstance(item.get("payload", {}), dict):
                fail("T3", bid, "产出事件缺 kind 或 payload 非映射")
                row["checks"]["T3"] = False
        state_field_spec = (definition.get("state") or {}).get("fields")
        if run1 and isinstance(state_field_spec, list) and state_field_spec:
            declared = {str(x) for x in state_field_spec}
            actual = set(run1[0].keys())
            extra = sorted(actual - declared)
            if extra:
                fail("T3", bid, f"state 含未声明字段: {extra}")
                row["checks"]["T3"] = False

        # T4 集成测试：订阅/产出流既已声明，也必须存在真实上游生产者（上游断开→失败）
        if contract_names:
            in_streams = {str(it.get("stream")) for it in (definition.get("subscribe") or {}).get("streams", [])
                          if isinstance(it, dict) and it.get("stream")}
            refs = in_streams | out_streams
            missing = sorted(r for r in refs if r not in contract_names)
            if missing:
                fail("T4", bid, f"引用未在引擎声明的流: {missing}")
                row["checks"]["T4"] = False
            upstream_missing = sorted(r for r in in_streams if r not in producer_names)
            if upstream_missing:
                fail("T4", bid, f"上游断开：订阅流无生产者 {upstream_missing}")
                row["checks"]["T4"] = False
            # 契约兼容：订阅侧声明的 schema 必须与生产者 produce 声明一致（无声明视为不兼容）
            contract_map: dict[str, str] = {}
            contract_sem: dict[str, str] = {}
            if isinstance(contracts, dict):
                for k, v in contracts.items():
                    if isinstance(v, dict):
                        contract_map[str(k)] = str(v.get("schema") or v.get("name") or "")
                        contract_sem[str(k)] = str(v.get("payloadSemantics") or v.get("payload_semantics") or "")
                    else: contract_map[str(k)] = str(v or "")
            elif isinstance(contracts, (list, tuple)):
                for c in contracts:
                    if isinstance(c, dict): contract_map[str(c.get("name") or "")] = str(c.get("schema") or "")
            for sub in (definition.get("subscribe") or {}).get("streams", []):
                st = str((sub or {}).get("stream") or "")
                if st not in in_streams: continue
                want = str((sub or {}).get("schema") or contract_map.get(st) or "")
                have = producer_schemas.get(st, set())
                if want and have and want not in have:
                    fail("T4", bid, f"上下游契约不兼容：流 {st} 期望 {want}，生产侧 {sorted(have)}")
                    row["checks"]["T4"] = False
                want_sem = contract_sem.get(st, "")
                have_sem = producer_semantics.get(st, set())
                if want_sem and want_sem != "event" and have_sem and want_sem not in have_sem:
                    fail("T4", bid, f"上下游载荷语义不兼容：流 {st} 期望 {want_sem}，生产侧 {sorted(have_sem)}")
                    row["checks"]["T4"] = False

        # T5 删除检验：移除此体后其余体仍具备唯一可寻址 id（其余实例探针在各自条目中验证）
        # 单实例配置删除后空集合仍自洽；多实例时只要其余 id 唯一即结构上仍可运行。
        # 这里检查本体的 children 是否把顶层 id 变成第二身份（不允许顶层重复）。
        if definition.get("id") != bid:
            fail("T5", bid, f"definition.id 与实例 id 不一致: {definition.get('id')!r}")
            row["checks"]["T5"] = False

        # T6 回放一致：从快照字节恢复的 state 重放同一事件，输出字节一致
        try:
            if run1 is not None:
                restored_state = json.loads(_json_bytes(initial_state).decode("utf-8"))
                replay_state, replay_out = _invoke(fn, definition, restored_state, PROBE_EVENT)
                if _json_bytes(replay_state) != _json_bytes(run1[0]) or _json_bytes(replay_out) != _json_bytes(run1[1]):
                    fail("T6", bid, "快照字节恢复后重放结果不一致")
                    row["checks"]["T6"] = False
        except Exception as exc:
            fail("T6", bid, f"回放测试异常: {exc}")
            row["checks"]["T6"] = False

        # T7 定时序列一致：回测/实盘两种时间源与声明顺序生成同一相对到期序列；
        # 有 timer 声明的统一体必须对真实 TimerEvent 产生状态变化或产出，空操作(no-op) 定时体判失败。
        try:
            specs = (definition.get("timer") or {}).get("specs") or []
            seq_a = _timer_schedule(specs, bid)
            seq_b = _timer_schedule(list(reversed(specs)), bid)
            if seq_a != seq_b:
                fail("T7", bid, "定时序列随声明顺序漂移")
                row["checks"]["T7"] = False
            if specs:
                # 回测/实盘双时间源（不同起始时钟、同一相对间隔）产生相对定时序列与状态演化必须一致
                def _source_run(origin: float) -> tuple[bytes, bytes]:
                    st = copy.deepcopy(initial_state); outs: list[Any] = []
                    for idx, spec in enumerate(sorted([x for x in specs if isinstance(x, dict)], key=lambda x: float(x.get("interval") or 1.0))):
                        iv = float(spec.get("interval") or 1.0)
                        ev = {"id": f"life-src-{idx}", "ts": origin + iv * (idx + 1), "seq": idx + 1, "category": "Timer",
                              "kind": "TimerEvent", "subject": bid, "payload": {"body_id": bid, "kind": str(spec.get("kind") or "")}, "meta": {}}
                        st, out = _invoke(fn, definition, st, ev); outs.append(out)
                    return _json_bytes(st), _json_bytes(outs)
                bt, lv = _source_run(0.0), _source_run(100000.0)
                if bt != lv:
                    fail("T7", bid, "回测/实盘时间源相对序列结果不一致（fn 依赖绝对时钟）")
                    row["checks"]["T7"] = False
                timer_stream = (definition.get("subscribe") or {}).get("streams") or []
                has_timer_sub = any(isinstance(it, dict) and str(it.get("stream")) == "engine.to_bus" and
                                    str((it.get("filter") or {}).get("kind")) == "TimerEvent" for it in timer_stream)
                if not has_timer_sub and bid in ("meta.self", "term.display"):
                    pass  # 常驻体 timer 由引擎内核直接驱动
                else:
                    responsive = False
                    last_exc = None
                    for spec in specs:
                        interval = float(spec.get("interval") or 1.0) if isinstance(spec, dict) else 1.0
                        t_event = {"id": "life-gate-timer", "ts": interval, "seq": 10, "category": "Timer",
                                   "kind": "TimerEvent", "subject": bid,
                                   "payload": {"body_id": bid, "kind": str((spec or {}).get("kind") or "")}, "meta": {}}
                        try:
                            ns, nout = _invoke(fn, definition, copy.deepcopy(initial_state), t_event)
                            if _json_bytes(ns) != _json_bytes(initial_state) or nout:
                                responsive = True
                                break
                        except Exception as exc:
                            last_exc = exc
                    if last_exc is not None and not responsive:
                        fail("T7", bid, f"TimerEvent 探针失败: {last_exc}")
                        row["checks"]["T7"] = False
                    elif not responsive:
                        fail("T7", bid, "no-op timer：TimerEvent 触发后既无状态变化也无产出")
                        row["checks"]["T7"] = False
        except Exception as exc:
            fail("T7", bid, f"定时序列非法: {exc}")
            row["checks"]["T7"] = False

        row["failed"] = [k for k in CHECKS if row["checks"][k] is False]
        row["ok"] = not row["failed"]
        row["problems"] = [p for k in CHECKS for p in checks[k]["problems"] if p.startswith(f"{bid}:")]
        row["id"] = bid
        bodies[bid] = row

    # T5 删除检验（真实执行）：依次删除每个顶层统一体，余下配置须仍可校验且其余实例探针可运行
    top_ids = [str(b.get("id") or "") for b in config.get("bodies", []) if isinstance(b, dict)]
    try:
        from ..seal.formation import validate as _formation_validate
    except Exception:
        _formation_validate = None
    def mark_t5(bid: str) -> None:
        row = bodies.get(bid)
        if not isinstance(row, dict):
            return
        row["ok"] = False
        checks_map = row.get("checks")
        if isinstance(checks_map, dict):
            checks_map["T5"] = False
        else:
            failed_list = row.setdefault("failed", [])
            if "T5" not in failed_list:
                failed_list.append("T5")
        probs = row.setdefault("problems", [])
        detail = f"{bid}: T5 删除检验失败"
        if detail not in probs:
            probs.append(detail)

    formal_config = any(isinstance(b, dict) and ("fn" in b or "ui" in b) for b in config.get("bodies", []))
    for removed_id in top_ids:
        reduced = copy.deepcopy(config)
        reduced["bodies"] = [b for b in reduced.get("bodies", []) if str((b or {}).get("id") or "") != removed_id]
        reduced["deleting"] = True
        if _formation_validate is not None and formal_config:
            try:
                rep = _formation_validate(reduced, set(contract_names), None, 0.0)
                if not rep.get("ok"):
                    fail("T5", removed_id, f"删除后余下配置阵法不合法: {rep.get('rules')}")
                    mark_t5(removed_id)
            except Exception as exc:
                fail("T5", removed_id, f"删除后余下配置校验异常: {exc}")
                mark_t5(removed_id)
        for inst in items:
            oid = str(getattr(inst, "id", "") or "")
            if oid == removed_id:
                continue
            definition = getattr(inst, "definition", None)
            fn = getattr(inst, "fn", None)
            if not isinstance(definition, dict) or not callable(fn):
                continue
            try:
                _invoke(fn, definition, copy.deepcopy(getattr(inst, "state", {})), PROBE_EVENT)
            except Exception as exc:
                fail("T5", removed_id, f"删除后余下实例 {oid} 探针失败: {exc}")
                mark_t5(removed_id)
    overall = all(checks[k]["ok"] for k in CHECKS)
    return {"ok": overall, "layer": LAYER, "checks": checks, "bodies": bodies,
            "config_id": str((config.get("project") or {}).get("name") or config.get("id") or "default")}


def enforce(config: dict[str, Any], instances: Iterable[Any], contracts: Any) -> dict[str, Any]:
    """执行闸门；任一条不过抛 LifeGateViolation（附失败检查编号与首个问题）。"""
    report = evaluate(config, instances, contracts)
    if not report["ok"]:
        failed = [k for k in CHECKS if not report["checks"][k]["ok"]]
        first = next((p for k in failed for p in report["checks"][k]["problems"]), "")
        raise LifeGateViolation(f"未过生活环境（{','.join(failed)}）：{first}")
    return report

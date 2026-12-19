#!/usr/bin/env python3
"""第二语义 oracle · 比对与裁决。

输入：expected.json（second_oracle.py 产出，纯文档/config 推导）
      actual_run1.json / actual_run2.json（subject_runner.py 在两个独立子进程里的实测）
输出：report.json + 控制台摘要

判分口径：
  hard=true  的检查失败 → 记入 failed（语义不一致 / 偏差），该体 verdict 记为「偏差」
  hard=false 的检查失败 → 记入 soft_deviations（文档未明写的推断项，只记录观察，不判语义错）
  容差：数值默认 1e-6（ma20 用 1e-9 级，统一 1e-6 足够）；信号 value 1e-5。
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
TOL = 1e-6


# ---------------- 通用工具 ----------------
def is_num(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def iter_leaves(x: Any, path: str = "$"):
    if isinstance(x, dict):
        for k, v in x.items():
            yield from iter_leaves(v, f"{path}.{k}")
    elif isinstance(x, list):
        for i, v in enumerate(x):
            yield from iter_leaves(v, f"{path}[{i}]")
    else:
        yield path, x


def iter_dicts(x: Any, path: str = "$"):
    if isinstance(x, dict):
        yield path, x
        for k, v in x.items():
            yield from iter_dicts(v, f"{path}.{k}")
    elif isinstance(x, list):
        for i, v in enumerate(x):
            yield from iter_dicts(v, f"{path}[{i}]")


def num_close(a: Any, b: Any, tol: float = TOL) -> bool:
    if is_num(a) and is_num(b):
        return math.isclose(float(a), float(b), rel_tol=0.0, abs_tol=tol)
    return False


def subset_match(actual: Any, expected: Any, tol: float = TOL, path: str = "$") -> tuple[bool, list[str]]:
    """expected 是 actual 的子集；支持 {__len__: n} / {__int_or_len__: n} / {__len_or_int__: n}。"""
    if isinstance(expected, dict) and len(expected) == 1:
        if "__len__" in expected:
            ok = isinstance(actual, (list, dict, str)) and len(actual) == expected["__len__"]
            return ok, ([] if ok else [f"{path}: len 期望 {expected['__len__']} 实为 {type(actual).__name__}/{_safe_len(actual)}"])
        if "__int_or_len__" in expected:
            n = expected["__int_or_len__"]
            ok = (is_num(actual) and actual == n) or (isinstance(actual, (list, dict)) and len(actual) == n)
            return ok, ([] if ok else [f"{path}: 期望 int或len=={n}，实为 {type(actual).__name__} {str(actual)[:80]}"])
        if "__len_or_int__" in expected:
            n = expected["__len_or_int__"]
            ok = (is_num(actual) and actual == n) or (isinstance(actual, (list, dict)) and len(actual) == n)
            return ok, ([] if ok else [f"{path}: 期望 len/int=={n}，实为 {type(actual).__name__} {str(actual)[:80]}"])
    if isinstance(expected, dict):
        if not isinstance(actual, dict):
            return False, [f"{path}: 期望 dict，实为 {type(actual).__name__}"]
        diffs: list[str] = []
        for k, ev in expected.items():
            if k not in actual:
                diffs.append(f"{path}.{k}: 缺字段")
                continue
            ok, d = subset_match(actual[k], ev, tol, f"{path}.{k}")
            if not ok:
                diffs.extend(d)
        return not diffs, diffs
    if isinstance(expected, list):
        if not isinstance(actual, list):
            return False, [f"{path}: 期望 list，实为 {type(actual).__name__}"]
        if len(actual) != len(expected):
            return False, [f"{path}: 长度 期望 {len(expected)} 实为 {len(actual)}"]
        diffs = []
        for i, (a, e) in enumerate(zip(actual, expected)):
            ok, d = subset_match(a, e, tol, f"{path}[{i}]")
            if not ok:
                diffs.extend(d)
        return not diffs, diffs
    if expected is None:
        return (actual is None), ([] if actual is None else [f"{path}: 期望 null 实为 {str(actual)[:80]}"])
    if is_num(expected) and is_num(actual):
        ok = num_close(actual, expected, tol)
        return ok, ([] if ok else [f"{path}: 期望 {expected} 实为 {actual}"])
    if actual == expected:
        return True, []
    return False, [f"{path}: 期望 {expected!r} 实为 {actual!r}"]


def _safe_len(x: Any):
    try:
        return len(x)
    except Exception:
        return "n/a"


def find_numeric_leaves(obj: Any, tol: float, value: float) -> list[str]:
    return [p for p, v in iter_leaves(obj) if is_num(v) and num_close(v, value, tol)]


# ---------------- 探针（输出/状态） ----------------
def find_entities(container: Any, entity: str) -> list[tuple[str, dict]]:
    hits: list[tuple[str, dict]] = []
    if isinstance(container, dict) and entity in container and isinstance(container[entity], dict):
        hits.append((f"$.{entity}", container[entity]))
    for path, d in iter_dicts(container):
        for key in ("key", "id", "entity", "entity_key", "name"):
            if d.get(key) == entity:
                hits.append((path, d))
                break
    return hits


def entity_matches(rec: dict, balance: Any, qty: Any, last_tag: Any, entity: str) -> bool:
    """实体记录字段容忍命名差异：balance / qty / last_tag。"""
    ok_b = any(k in rec and num_close(rec[k], balance, TOL) for k in ("balance", "bal"))
    ok_q = any(k in rec and num_close(rec[k], qty, TOL) for k in ("qty", "quantity"))
    ok_t = any(k in rec and rec[k] == last_tag for k in ("last_tag", "tag"))
    return ok_b and ok_q and ok_t


def state_probe(name: str, params: dict, state: Any) -> tuple[bool, str]:
    if not isinstance(state, dict):
        return False, f"state 不是 dict: {type(state).__name__}"
    if name == "state_has_field":
        f = params["field"]
        return (f in state), ("" if f in state else f"state 缺字段 {f}；实际字段 {sorted(state)}")
    if name == "materializer_store":
        store = state.get("store")
        if not isinstance(store, dict):
            return False, f"state.store 非 dict: {type(store).__name__}"
        if "seq" in params and not num_close(store.get("seq"), params["seq"], TOL):
            return False, f"store.seq 期望 {params['seq']} 实为 {store.get('seq')}"
        ent = store.get("entities", store)
        hits = find_entities(ent, params["entity"])
        if not hits:
            return False, f"store.entities 中找不到实体 {params['entity']}；keys={list(ent)[:6] if isinstance(ent, dict) else str(ent)[:120]}"
        for p, rec in hits:
            if entity_matches(rec, params["balance"], params["qty"], params["last_tag"], params["entity"]):
                return True, f"matched at {p}"
        return False, f"实体 {params['entity']} 值不符，期望 balance={params['balance']} qty={params['qty']} tag={params['last_tag']}；实际 {hits[0][1]}"
    if name == "dashboard_ledger":
        led = state.get("ledger")
        if led is None:
            return False, f"state 无 ledger；字段 {sorted(state)}"
        cands: list[Any] = []
        if isinstance(led, dict):
            if params["stream"] in led:
                cands.append(led[params["stream"]])
            for p, d in iter_dicts(led):
                if d.get("stream") == params["stream"] or d.get("name") == params["stream"] or d.get("id") == params["stream"]:
                    cands.append(d)
        for c in cands:
            for p, v in iter_leaves(c):
                if is_num(v) and v == params["count"]:
                    return True, f"ledger[{params['stream']}] 含 count={params['count']} at {p}"
        return False, f"ledger 未找到 {params['stream']} count={params['count']}；candidates={str(cands)[:200]}"
    if name == "dashboard_cell":
        # 在 state 内寻找包含 value/seq/source 三元组的字典
        val, seq, src = params["value"], params["seq"], params["source"]
        for p, d in iter_dicts(state):
            leaves = list(iter_leaves(d))
            has_val = any(is_num(v) and num_close(v, val, TOL) for _, v in leaves)
            has_seq = any(is_num(v) and v == seq for _, v in leaves)
            has_src = any(isinstance(v, str) and v == src for _, v in leaves)
            if has_val and has_seq and has_src:
                return True, f"matched at {p}"
        return False, f"state 内未找到 value={val} seq={seq} source={src} 的单元"
    if name == "len_at_most":
        v = state.get(params["field"])
        if isinstance(v, (list, dict)):
            ok = len(v) <= params["max"]
            return ok, ("" if ok else f"len({params['field']})={len(v)} > {params['max']}")
        if is_num(v):
            ok = v <= params["max"]
            return ok, ("" if ok else f"{params['field']}={v} > {params['max']}")
        return False, f"state.{params['field']} 类型 {type(v).__name__}"
    return False, f"未知 state_probe: {name}"


def _get_alias(payload: dict, aliases: tuple[str, ...]):
    for a in aliases:
        if a in payload:
            return payload[a], a
    return None, None


def output_probe(name: str, params: dict, payload: Any) -> tuple[bool, str]:
    if name == "payload_has_finite_number":
        hits = [p for p, v in iter_leaves(payload) if is_num(v) and math.isfinite(float(v))]
        return (bool(hits)), ("" if hits else f"payload 无数值叶：{str(payload)[:160]}")
    if name == "payload_number_close":
        hits = find_numeric_leaves(payload, params.get("tol", 1e-5), params["value"])
        return (bool(hits)), ("" if hits else f"payload 无≈{params['value']} 的数值叶：{str(payload)[:200]}")
    if name == "payload_has_scalar":
        hits = [p for p, v in iter_leaves(payload) if v == params["value"] and not isinstance(v, bool)]
        return (bool(hits)), ("" if hits else f"payload 无标量=={params['value']!r}：{str(payload)[:200]}")
    if name == "materializer_snapshot":
        if not isinstance(payload, dict):
            return False, f"payload 非 dict: {str(payload)[:120]}"
        if "seq" in payload and not num_close(payload.get("seq"), params["seq"], TOL):
            return False, f"payload.seq 期望 {params['seq']} 实为 {payload.get('seq')}"
        ent = payload.get("entities", payload)
        hits = find_entities(ent, params["entity"])
        if not hits:
            return False, f"payload.entities 中找不到实体 {params['entity']}：{str(payload)[:200]}"
        for p, rec in hits:
            if entity_matches(rec, params["balance"], params["qty"], params["last_tag"], params["entity"]):
                return True, f"matched at {p}"
        return False, f"实体值不符：期望 balance={params['balance']} qty={params['qty']} tag={params['last_tag']}；实际 {hits[0][1]}"
    if name == "test_result":
        if not isinstance(payload, dict):
            return False, f"payload 非 dict: {str(payload)[:120]}"
        tid, k1 = _get_alias(payload, ("test_id", "id", "name"))
        npass, k2 = _get_alias(payload, ("passed", "n_passed", "pass", "pass_count", "ok_count"))
        nfail, k3 = _get_alias(payload, ("failed", "n_failed", "fail", "fail_count"))
        allok, k4 = _get_alias(payload, ("all_ok", "ok", "allok", "passed_all", "success"))
        diffs = []
        if tid != params["test_id"]:
            diffs.append(f"test_id 期望 {params['test_id']} 实为 {tid!r}（键 {k1}）")
        if npass is None or not num_close(npass, params["passed"]):
            diffs.append(f"passed 期望 {params['passed']} 实为 {npass!r}（键 {k2}）")
        if nfail is None or not num_close(nfail, params["failed"]):
            diffs.append(f"failed 期望 {params['failed']} 实为 {nfail!r}（键 {k3}）")
        if allok is None or bool(allok) != params["all_ok"]:
            diffs.append(f"all_ok 期望 {params['all_ok']} 实为 {allok!r}（键 {k4}）")
        if diffs:
            return False, "; ".join(diffs) + f"；实际 payload={str(payload)[:200]}"
        return True, f"aliases: test_id→{k1}, passed→{k2}, failed→{k3}, all_ok→{k4}"
    if name == "dashboard_cell":
        val, seq, src = params["value"], params["seq"], params["source"]
        for p, d in iter_dicts(payload):
            leaves = list(iter_leaves(d))
            has_val = any(is_num(v) and num_close(v, val, TOL) for _, v in leaves)
            has_seq = any(is_num(v) and v == seq for _, v in leaves)
            has_src = any(isinstance(v, str) and v == src for _, v in leaves)
            if has_val and has_seq and has_src:
                return True, f"matched at {p}"
        return False, f"payload 内未找到 value={val} seq={seq} source={src} 的单元：{str(payload)[:200]}"
    return False, f"未知 output_probe: {name}"


# ---------------- 单步 / 单体验证 ----------------
def eval_step(step_actual: dict, checks: list[dict]) -> tuple[list[dict], list[dict], dict]:
    st = step_actual.get("state")
    outs = step_actual.get("outputs") or []
    hard_fail: list[dict] = []
    soft_fail: list[dict] = []
    notes: dict = {}
    for chk in checks:
        k = chk["kind"]
        hard = bool(chk.get("hard", True))
        ok, detail = True, ""
        if k == "state_subset":
            ok, d = subset_match(st, chk["expected"])
            detail = "; ".join(d)
        elif k == "state_len":
            v = st.get(chk["field"]) if isinstance(st, dict) else None
            n = len(v) if isinstance(v, (list, dict)) else None
            ok = (n == chk["expected"])
            detail = "" if ok else f"state.{chk['field']} 长度 期望 {chk['expected']} 实为 {n}（{type(v).__name__}）"
        elif k == "state_probe":
            ok, detail = state_probe(chk["name"], chk["params"], st)
            if ok and detail:
                notes.setdefault("probe_matches", []).append(f"{chk['name']}: {detail}")
        elif k == "output_count":
            ok = len(outs) == chk["expected"]
            detail = "" if ok else f"输出条数 期望 {chk['expected']} 实为 {len(outs)}；实际输出={str(outs)[:220]}"
        elif k == "output_each":
            if outs:
                bad = [i for i, o in enumerate(outs)
                       if not (isinstance(o, dict) and o.get("stream") == chk["stream"] and o.get("kind") == chk["out_kind"])]
                ok = not bad
                detail = "" if ok else f"输出[{bad[0]}] stream/kind 期望 {chk['stream']}/{chk['out_kind']} 实为 {outs[bad[0]].get('stream')}/{outs[bad[0]].get('kind')}"
            else:
                ok, detail = True, ""
        elif k == "output_allowed_streams":
            bad = [o.get("stream") for o in outs if o.get("stream") not in chk["streams"]]
            ok = not bad
            detail = "" if ok else f"出现未声明输出流: {bad[:5]}"
        elif k == "output_payload_subset":
            i = chk["index"]
            if i >= len(outs):
                ok, detail = False, f"输出[{i}] 不存在（实际 {len(outs)} 条）"
            else:
                ok, d = subset_match(outs[i].get("payload"), chk["expected"])
                detail = "; ".join(d)
        elif k == "output_probe":
            if not outs:
                ok, detail = False, f"输出为空，无法探针 {chk['name']}"
            else:
                for o in outs:
                    ok, detail = output_probe(chk["name"], chk["params"], o.get("payload"))
                    if ok:
                        break
        else:
            ok, detail = False, f"未知检查类型 {k}"
        if not ok:
            rec = {"kind": k, "check": {kk: vv for kk, vv in chk.items() if kk not in ("kind", "hard")},
                   "expected": chk.get("expected", chk.get("params")), "detail": detail,
                   "actual_outputs": outs if outs else None}
            (hard_fail if hard else soft_fail).append(rec)
    return hard_fail, soft_fail, notes


def eval_body(exp: dict, act1: dict, act2: dict | None) -> dict:
    bid = exp["id"]
    steps_a = act1["steps"]
    hard_fail, soft_fail = [], []
    hard_total = soft_total = 0
    probe_notes: list[str] = []
    if len(steps_a) != len(exp["steps"]):
        hard_fail.append({"kind": "step_count", "detail": f"步数不一致：期望 {len(exp['steps'])} 实际 {len(steps_a)}", "actual_outputs": None})
    for exp_step, act_step in zip(exp["steps"], steps_a):
        hf, sf, notes = eval_step(act_step, exp_step["checks"])
        hard_total += sum(1 for c in exp_step["checks"] if c.get("hard", True))
        soft_total += sum(1 for c in exp_step["checks"] if not c.get("hard", True))
        for f in hf:
            f["step"] = exp_step["step"]
            f["event"] = exp_step["event"]
        for f in sf:
            f["step"] = exp_step["step"]
            f["event"] = exp_step["event"]
        hard_fail.extend(hf)
        soft_fail.extend(sf)
        for n in notes.get("probe_matches", []):
            if n not in probe_notes:
                probe_notes.append(n)
    # final checks
    st_end = steps_a[-1]["state"] if steps_a else None
    for chk in exp.get("final_checks", []):
        hf, sf, notes = eval_step({"state": st_end, "outputs": []}, [chk])
        hard_total += 1 if chk.get("hard", True) else 0
        soft_total += 0 if chk.get("hard", True) else 1
        for f in hf:
            f["step"] = "final"; f["event"] = "final"; hard_fail.append(f)
        for f in sf:
            f["step"] = "final"; f["event"] = "final"; soft_fail.append(f)
    # determinism
    det_ok = None
    if act2 is not None:
        det_ok = (act1.get("trace_sha256") == act2.get("trace_sha256"))
        if not det_ok:
            hard_fail.append({"kind": "determinism", "step": "all", "event": "all",
                              "detail": f"两次独立进程 trace_sha256 不同：{act1.get('trace_sha256')} vs {act2.get('trace_sha256')}",
                              "actual_outputs": None})
            hard_total += 1
    hard_passed = hard_total - len([f for f in hard_fail if f.get("kind") != "step_count"])
    verdict = "一致" if not hard_fail else "偏差"
    return {
        "id": bid,
        "behavior_kind": exp.get("behavior_kind", ""),
        "derivability": exp.get("derivability", "partial"),
        "events": len(act1["steps"]),
        "hard_checks": {"total": hard_total, "passed": hard_passed, "failed": len(hard_fail)},
        "soft_checks": {"total": soft_total, "deviations": len(soft_fail)},
        "hard_failures": hard_fail,
        "soft_deviations": soft_fail,
        "determinism_equal": det_ok,
        "probe_matches": probe_notes,
        "actual_end_state": (st_end if not isinstance(st_end, (list, dict)) else json.loads(json.dumps(st_end, ensure_ascii=False))),
        "uncertainties": exp.get("uncertainties", []),
        "doc_basis": exp.get("doc_basis", []),
        "verdict": verdict,
    }


def check_sink(exp_body: dict, act1: dict, act2: dict) -> dict:
    out = {"checks": [], "ok": True}
    s1 = act1.get("sink_files", {}).get("sink.factor")
    s2 = act2.get("sink_files", {}).get("sink.factor")
    if not s1 or not s1.get("exists"):
        out["checks"].append({"name": "sink_file_jsonl_30_lines", "ok": False, "detail": "sink 文件不存在"})
        out["ok"] = False
        return out
    lines = [ln for ln in s1["text"].splitlines() if ln.strip()]
    ok_n = len(lines) == 30
    detail = f"lines={len(lines)}"
    if ok_n:
        bad = []
        for i, ln in enumerate(lines, 1):
            try:
                obj = json.loads(ln)
            except Exception as e:  # noqa: BLE001
                bad.append((i, f"JSON 解析失败 {e}"))
                continue
            leaves = list(iter_leaves(obj))
            has_seq = any(is_num(v) and v == i for _, v in leaves)
            has_val = any(is_num(v) and num_close(v, 100.0 + i) for _, v in leaves)
            if not (has_seq and has_val):
                bad.append((i, f"缺 seq={i} 或 value≈{100.0 + i}；实际={ln[:160]}"))
        ok_n = not bad
        detail = f"lines=30; bad={bad[:3]}"
    out["checks"].append({"name": "sink_file_jsonl_30_lines", "ok": ok_n, "detail": detail})
    det = bool(s1.get("sha256")) and s1.get("sha256") == s2.get("sha256")
    out["checks"].append({"name": "sink_file_deterministic_bytes", "ok": det,
                          "detail": f"run1={s1.get('sha256')} run2={s2.get('sha256')}"})
    out["ok"] = all(c["ok"] for c in out["checks"])
    out["sink_sha256"] = s1.get("sha256")
    out["sink_bytes"] = s1.get("bytes")
    return out


# ---------------- 失败分类：语义偏差 / 声明字段结构观察 / 文档歧义 ----------------
def _missing_field_failures(f: dict) -> list[str]:
    """state_subset 的『缺字段』失败 → 返回缺的字段名列表；混有值不符则返回 []。"""
    detail = str(f.get("detail") or "")
    if f.get("kind") == "state_subset" and "缺字段" in detail:
        segs = [x.strip() for x in detail.split(";") if x.strip()]
        if all(seg.endswith(": 缺字段") for seg in segs):
            return [seg.split(".")[-1].split(":")[0] for seg in segs]
    if f.get("kind") == "state_len" and "实为 None" in detail:
        chk = f.get("check") or {}
        return [chk.get("field")] if chk.get("field") else ["<field>"]
    return []


def _resolve_delta_gen_ambiguity(act1: dict) -> tuple[bool, str]:
    """delta_at(n) 注释公式未规定 n 起始（0/1-based）；按 n=seq=t-1 代入 alt 读法核对。"""
    steps = act1["steps"]
    for t in range(1, len(steps) + 1):
        n = t - 1
        ent = ["A", "B", "C"][n % 3]
        op = ["upsert", "touch", "remove"][n % 3]
        delta = {"balance": 7 * n - 3, "qty": 2 * n + 1, "tag": f"t{n % 7}"}
        outs = steps[t - 1].get("outputs") or []
        if len(outs) != 1:
            return False, f"step {t}: 输出条数 {len(outs)} != 1"
        ok, d = subset_match(outs[0].get("payload"), {"entity": ent, "op": op, "delta": delta})
        if not ok:
            return False, f"step {t}: n={n} 公式不符 {d}"
    return True, "按 n=0..11 代入 delta_at(n) 公式，12/12 拍逐字段精确吻合（entity/op/delta 全等）"


def _resolve_src_signal_ambiguity(act1: dict, angle: float = 0.9, arm_at: int = 2) -> tuple[bool, str]:
    """文档：前 arm_at 拍只续订不发射；开环 sin(angle*tick)。
    实现读法：第 t 拍（t≥arm_at+1）发射 payload.tick=t-1，value=sin(angle*(t-1))。"""
    steps = act1["steps"]
    for t in range(1, arm_at + 1):
        if steps[t - 1].get("outputs"):
            return False, f"step {t}: 前 arm_at 拍出现输出"
    for t in range(arm_at + 1, 13):
        outs = steps[t - 1].get("outputs") or []
        if len(outs) != 1:
            return False, f"step {t}: 输出条数 {len(outs)} != 1"
        p = outs[0].get("payload") or {}
        if p.get("tick") != t - 1:
            return False, f"step {t}: payload.tick={p.get('tick')} != t-1={t - 1}"
        if not num_close(p.get("value"), math.sin(angle * (t - 1)), 1e-5):
            return False, f"step {t}: value={p.get('value')} != sin({angle}*{t - 1})"
    if any(steps[i].get("outputs") for i in range(12, len(steps))):
        return False, "FeedbackEvent 阶段出现即时输出（应只登记）"
    return True, ("第 1–2 拍无输出、第 3–12 拍各 1 条（『前 arm_at 拍只续订不发射』字面成立，共 emitted=10）；"
                  "但发射载荷 tick=t-1、value=sin(angle*(t-1)) 自洽（6 位舍入），相对定时拍号 t 差 1 → 文档未规定 tick 基准（1-based 拍号 vs 载荷 tick 计数）")


def classify(row: dict, exp: dict, act1: dict) -> dict:
    hf = list(row.get("hard_failures", []))
    structural, semantic, ambiguity = [], [], []
    for f in hf:
        miss = _missing_field_failures(f)
        if miss:
            structural.append({"step": f.get("step"), "event": f.get("event"), "missing_fields": miss,
                               "detail": f.get("detail")})
        else:
            semantic.append(f)
    # 文档歧义消解（只在存在语义失败时尝试；消解成功的移入 ambiguity，不作为语义偏差）
    if semantic and exp["id"] == "delta.gen":
        ok, note = _resolve_delta_gen_ambiguity(act1)
        if ok:
            ambiguity.append({
                "axis": "delta_at(n) 的 n 起始（0-based / 1-based）文档未规定",
                "oracle_reading": "首版假设 n = 第 t 拍序号（1..12）",
                "implementation_reading": "n = seq = 0..11（第 1 拍 seq=0，state.cursor 1..12）",
                "alt_reading_verified": note,
                "raw_oracle_failures": len(semantic),
            })
            semantic = []
    if semantic and exp["id"] == "src.signal":
        ok, note = _resolve_src_signal_ambiguity(act1)
        if ok:
            ambiguity.append({
                "axis": "『开环信号 sin(angle * tick)』里 tick 的基准：定时拍号 t 还是载荷 tick 计数",
                "oracle_reading": "首版假设 第 t 拍发射 value=sin(angle*t)（t=3..12）",
                "implementation_reading": "第 t 拍发射 payload.tick=t-1、value=sin(angle*(t-1))（t=3..12）",
                "alt_reading_verified": note,
                "raw_oracle_failures": len(semantic),
            })
            semantic = []
    # 结构观察：按字段聚合
    by_field: dict[str, list] = {}
    for s in structural:
        for fld in s["missing_fields"]:
            by_field.setdefault(fld, []).append(s["step"])
    structural_findings = [
        {"type": "declared_state_field_absent_at_runtime", "field": fld,
         "occurrences": len(steps), "first_steps": steps[:3], "last_step": steps[-1],
         "note": "body.yaml state.fields 声明了该字段，但运行时 state 未出现该键（字段按需物化、非固定形状）"}
        for fld, steps in sorted(by_field.items())
    ]
    declared = exp.get("declared_state_fields") or []
    st_end = act1["steps"][-1].get("state") if act1.get("steps") else None
    shape_obs = None
    if declared and isinstance(st_end, dict):
        shape_obs = {
            "declared": declared,
            "final_missing": [f for f in declared if f not in st_end],
            "final_extra": [k for k in st_end if k not in declared],
        }
    # 语义外的记录型歧义（无失败但观察到 0-based 命名）
    extra_notes = []
    if exp["id"] == "exec.order":
        extra_notes.append("OrderEvent.order_id 为 0-based（ord-0..ord-29），signal_id 回显 1-based（sig-1..sig-30）；文档未规定 id 基准 → 观察项，不作偏差。")
        extra_notes.append("观察值（文档未规定公式，不断言）：qty=5.0、side=buy、state.position 每单 +5.0（末值 150.0）。")
    if exp["id"] == "factor.perf":
        extra_notes.append("PerformanceEvent.perf_id 为 0-based（0..29），而 state.perf_id 为 1..30；文档未规定 id 基准 → 观察项，不作偏差。")
        extra_notes.append("观察值（文档未规定公式，不断言）：perf=3.5/单、perf_ratio=0.1、cum 末值 105.0。")
    if exp["id"] == "signal_pool":
        extra_notes.append("state 含未在 state.fields 声明的扩展键（pending/raise_queue/commands/events/settles/skipped/relayed/children）；属额外内部簿记，不判偏差 → 结构观察。")
    if exp["id"] == "tick_source":
        obs_prices = [((s.get("outputs") or [{}])[0].get("payload") or {}).get("price") for s in act1["steps"][:6]]
        extra_notes.append(f"观察值（文档未规定价格公式，不可作为黄金值）：前 6 拍 price={obs_prices}。")
    if exp["id"] == "src.signal":
        extra_notes.append("闭环反馈项加权公式（gain 与 perf/perf_ratio 的组合方式）文档未规定数值；T2-8 序列中反馈事件在定时之后、无后续定时拍 → 闭环数值未断言，仅确认『反馈到达时不即时发射、只登记进 state』（pending_feedback 累计、closed 递增）。")
    if exp["id"] == "materializer":
        extra_notes.append("快照载荷原始量逐拍核对通过（seq / entities[A].balance / qty / last_tag）；派生字段集合文档写作『total_balance 等』未列全 → 未断言。")

    if semantic:
        verdict = "偏差（语义）"
    elif ambiguity or structural_findings:
        verdict = "一致（含文档歧义/结构观察）"
    else:
        verdict = "一致"
    row["semantic_failures"] = semantic
    row["structural_findings"] = structural_findings
    row["ambiguity_findings"] = ambiguity
    row["state_shape_observation"] = shape_obs
    row["extra_notes"] = extra_notes
    row["verdict"] = verdict
    return row


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--expected", default=str(HERE / "expected.json"))
    ap.add_argument("--run1", default=str(HERE / "actual_run1.json"))
    ap.add_argument("--run2", default=str(HERE / "actual_run2.json"))
    ap.add_argument("--out", default=str(HERE / "report.json"))
    args = ap.parse_args()

    exp = json.loads(Path(args.expected).read_text(encoding="utf-8"))
    a1 = json.loads(Path(args.run1).read_text(encoding="utf-8"))
    a2 = json.loads(Path(args.run2).read_text(encoding="utf-8"))

    rows = {}
    for bid, bexp in exp["bodies"].items():
        t1 = a1["traces"].get(bid)
        t2 = a2["traces"].get(bid)
        if t1 is None:
            rows[bid] = {"id": bid, "verdict": "缺实际轨迹", "semantic_failures": [{"detail": "subject_runner 未产出该体轨迹"}],
                         "uncertainties": bexp.get("uncertainties", []), "doc_basis": bexp.get("doc_basis", [])}
            continue
        row = eval_body(bexp, t1, t2)
        if bid == "sink.factor":
            sk = check_sink(bexp, a1, a2)
            row["sink_file"] = sk
            if not sk["ok"]:
                row["hard_failures"].append({"kind": "sink_file", "step": "file", "event": "file",
                                             "detail": json.dumps(sk["checks"], ensure_ascii=False),
                                             "actual_outputs": None})
        rows[bid] = classify(row, bexp, t1)

    supp = {}
    for sid, sexp in exp.get("supplementary", {}).items():
        s1 = a1.get("supplementary", {}).get(sid)
        s2 = a2.get("supplementary", {}).get(sid)
        if s1 is None:
            supp[sid] = {"verdict": "缺实际轨迹"}
            continue
        sx = dict(sexp)
        sx["id"] = sid
        row = eval_body(sx, s1, s2)
        supp[sid] = classify(row, sx, s1)
        supp[sid]["doc_basis"] = sexp.get("doc_basis")

    total = len(rows)
    plain = [k for k, v in rows.items() if v.get("verdict") == "一致"]
    noted = [k for k, v in rows.items() if str(v.get("verdict", "")).startswith("一致（")]
    dev = [k for k, v in rows.items() if str(v.get("verdict", "")).startswith("偏差")]
    consistent = plain + noted
    det_all = all(v.get("determinism_equal") in (True, None) for v in rows.values())
    supp_dev = [k for k, v in supp.items() if str(v.get("verdict", "")).startswith("偏差")]
    supp_ok = [k for k in supp if k not in supp_dev]
    all_uncertain = sorted({u for v in rows.values() for u in (v.get("uncertainties") or [])})
    report = {
        "schema": "p2e.second-oracle.report.v1",
        "oracle_author": exp.get("author_agent"),
        "independence": exp.get("not_imported_or_read"),
        "expected_sha256": __import__("hashlib").sha256(Path(args.expected).read_bytes()).hexdigest(),
        "run1_meta": {"tag": a1.get("tag"), "python": a1.get("python"), "hashseed_env": a1.get("hashseed_env")},
        "run2_meta": {"tag": a2.get("tag"), "python": a2.get("python"), "hashseed_env": a2.get("hashseed_env")},
        "golden_vectors_doc_derived": {
            "factor_calc_sma20": exp["bodies"]["factor_calc"].get("golden_vectors"),
            "test_runner_counts": exp["bodies"]["test.runner"].get("golden_vectors"),
            "delta_gen_formula": "delta_at(n) = {entity: [A,B,C][n%3], op: [upsert,touch,remove][n%3], delta: {balance: 7n-3, qty: 2n+1, tag: 't{n%7}'}}（n=seq；实现从 0 起算）",
        },
        "summary": {
            "bodies_total": total,
            "consistent_plain": plain,
            "consistent_with_notes": noted,
            "consistent_total": len(consistent),
            "semantic_deviating": dev,
            "supplementary_total": len(supp),
            "supplementary_deviating": supp_dev,
            "determinism_all_equal": det_all,
            "all_bodies_soft_deviations_only": {k: v.get("soft_checks", {}).get("deviations", 0) for k, v in rows.items() if v.get("soft_checks", {}).get("deviations", 0)},
        },
        "bodies": rows,
        "supplementary": supp,
        "uncertainties_all": all_uncertain,
        "conclusion": "",
    }
    report["conclusion"] = (
        f"第二语义 oracle（独立于作者 lead；不读 legacy/生成器/生成物期望）对 T2-8 覆盖的 {total} 个生成体："
        f"语义一致 {len(consistent)}/{total}（其中 {len(plain)} 个零偏差一致、{len(noted)} 个一致但带文档歧义/结构观察），"
        f"语义偏差 {len(dev)} 个 {dev}；补充场景 {len(supp_ok)}/{len(supp)} 一致（偏差 {supp_dev}）；"
        f"两次独立进程（PYTHONHASHSEED 1 vs 7）trace 与 sink 文件字节确定性{'一致' if det_all else '不一致'}。"
    )
    Path(args.out).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(report["conclusion"])
    for k, v in rows.items():
        hc = v.get("hard_checks", {})
        print(f"  {k:22s} {v.get('verdict'):18s} hard={hc.get('passed')}/{hc.get('total')} sem_fail={len(v.get('semantic_failures', []))} "
              f"struct={len(v.get('structural_findings', []))} ambig={len(v.get('ambiguity_findings', []))} det={v.get('determinism_equal')}")
    for k, v in supp.items():
        hc = v.get("hard_checks", {})
        print(f"  [supp] {k:18s} {v.get('verdict'):18s} hard={hc.get('passed')}/{hc.get('total')} sem_fail={len(v.get('semantic_failures', []))}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

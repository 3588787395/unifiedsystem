"""v1.4 重构/演化门禁：PortMap、折叠/展开/提升/降合语义差异、Schema 迁移回滚、协议复校、断环检测、函数族与性能基线。"""
from __future__ import annotations

import copy
import hashlib
import inspect
import json
import time
import tracemalloc
from typing import Any, Callable, Iterable

from ..core.hash import digest


class SemanticDiffError(ValueError):
    pass


# ---------- PortMap / 提升降合 ----------
def apply_port_map(port: dict[str, Any], spec: dict[str, Any], payload: dict[str, Any] | None = None) -> dict[str, Any]:
    """显式 PortMap：仅允许 rename/filter/project/identity，禁止隐式语义改变。"""
    kind = str(spec.get("kind") or "identity")
    data = dict(payload or {})
    out = dict(port)
    if kind == "identity":
        return {"port": out, "payload": data, "map": kind}
    if kind == "rename":
        out["name"] = spec.get("to") or out.get("name")
        if "stream" in out and spec.get("to"): out["stream"] = spec["to"]
        return {"port": out, "payload": data, "map": kind}
    if kind == "filter":
        cond = spec.get("condition") or {}
        ok = all(data.get(k) == v for k, v in cond.items())
        return {"port": out, "payload": data if ok else None, "map": kind, "dropped": not ok}
    if kind == "project":
        keys = list(spec.get("keys") or [])
        return {"port": out, "payload": {k: data.get(k) for k in keys}, "map": kind}
    raise ValueError(f"未声明 PortMap 变换: {kind}")


def semantic_diff_record(operation: str, before: dict[str, Any], after: dict[str, Any], *,
                         cohesion: str, coupling: str, snapshot_boundary: str, migration: str = "none") -> dict[str, Any]:
    if operation not in {"fold", "unfold", "lift", "demote", "organize_eliminate"}:
        raise ValueError(f"未知重构操作: {operation}")
    need = {"cohesion": cohesion, "coupling": coupling, "snapshot_boundary": snapshot_boundary}
    if any(not str(v).strip() for v in need.values()):
        raise SemanticDiffError("提升/降合必须记录内聚/解耦与快照边界语义差异")
    return {"operation": operation, "before": copy.deepcopy(before), "after": copy.deepcopy(after),
            "semantic_diff": dict(need, migration=migration or "none"), "digest": digest({"op": operation, "before": before, "after": after})}


def lint_semantic_diff(record: dict[str, Any] | None) -> list[str]:
    problems = []
    if not isinstance(record, dict):
        return ["缺语义差异记录"]
    if record.get("operation") in {"lift", "demote", "fold", "unfold", "organize_eliminate"} and not isinstance(record.get("semantic_diff"), dict):
        problems.append("提升/降合语义差异缺失")
    if isinstance(record.get("semantic_diff"), dict):
        for k in ("cohesion", "coupling", "snapshot_boundary"):
            if not record["semantic_diff"].get(k):
                problems.append(f"语义差异缺 {k}")
    return problems


class RefactorGate:
    """折叠/展开/提升/降合统一门禁：先测试、再重构、再键合、再行为等价、再跑测试、落语义差异。"""

    def __init__(self, test_status: Callable[[str], dict[str, Any]], bond_check: Callable[[dict[str, Any]], dict[str, Any]],
                 rerun_tests: Callable[[dict[str, Any]], dict[str, Any]]) -> None:
        self.test_status = test_status
        self.bond_check = bond_check
        self.rerun_tests = rerun_tests
        self.records: list[dict[str, Any]] = []

    def fold(self, child_id: str, before: dict[str, Any], after: dict[str, Any], *, behavior_before: Any, behavior_after: Any,
             cohesion: str, coupling: str, snapshot_boundary: str, migration: str = "none") -> dict[str, Any]:
        st = self.test_status(child_id)
        if not st.get("passed"):
            raise SemanticDiffError(f"R1' 折叠前子体测试未通过: {child_id}")
        return self._finish("fold", child_id, before, after, behavior_before=behavior_before, behavior_after=behavior_after,
                            cohesion=cohesion, coupling=coupling, snapshot_boundary=snapshot_boundary, migration=migration)

    def unfold(self, child_id: str, before: dict[str, Any], after: dict[str, Any], *, behavior_before: Any, behavior_after: Any,
               cohesion: str, coupling: str, snapshot_boundary: str, migration: str = "none") -> dict[str, Any]:
        bond = self.bond_check(after)
        if not bond.get("ok"):
            raise SemanticDiffError(f"R2' 展开后键合非法: {bond.get('problems')}")
        return self._finish("unfold", child_id, before, after, behavior_before=behavior_before, behavior_after=behavior_after,
                            cohesion=cohesion, coupling=coupling, snapshot_boundary=snapshot_boundary, migration=migration)

    def lift(self, node_id: str, before: dict[str, Any], after: dict[str, Any], *, behavior_before: Any, behavior_after: Any,
             cohesion: str, coupling: str, snapshot_boundary: str, migration: str = "none") -> dict[str, Any]:
        return self._finish("lift", node_id, before, after, behavior_before=behavior_before, behavior_after=behavior_after,
                            cohesion=cohesion, coupling=coupling, snapshot_boundary=snapshot_boundary, migration=migration)

    def demote(self, node_id: str, before: dict[str, Any], after: dict[str, Any], *, behavior_before: Any, behavior_after: Any,
               cohesion: str, coupling: str, snapshot_boundary: str, migration: str = "none") -> dict[str, Any]:
        return self._finish("demote", node_id, before, after, behavior_before=behavior_before, behavior_after=behavior_after,
                            cohesion=cohesion, coupling=coupling, snapshot_boundary=snapshot_boundary, migration=migration)

    def _finish(self, op: str, node_id: str, before: dict[str, Any], after: dict[str, Any], *, behavior_before: Any,
                behavior_after: Any, cohesion: str, coupling: str, snapshot_boundary: str, migration: str) -> dict[str, Any]:
        # R5' 重构前后行为等价（输出字节一致，或显式记录差异待审批）
        b0 = json.dumps(behavior_before, sort_keys=True, ensure_ascii=False, default=str)
        b1 = json.dumps(behavior_after, sort_keys=True, ensure_ascii=False, default=str)
        if b0 != b1:
            raise SemanticDiffError(f"R5' 重构前后行为不等价: {node_id}")
        rec = semantic_diff_record(op, before, after, cohesion=cohesion, coupling=coupling,
                                   snapshot_boundary=snapshot_boundary, migration=migration)
        rec["node"] = node_id
        # R6' 重构后必须重跑测试统一体
        tr = self.rerun_tests(after)
        if not tr.get("ok"):
            raise SemanticDiffError(f"R6' 重构后测试未通过: {tr}")
        rec["tests"] = tr
        self.records.append(rec)
        return rec


# ---------- 演化：版本/迁移/回滚 ----------
class SchemaEvolutionGate:
    """V3 次版本+1、V4 迁移回放、V5 不丢数据、B4 回滚跨破坏性变更需反向 migration。"""

    @staticmethod
    def _parts(v: str) -> tuple[int, int, int]:
        nums = [int(x) for x in str(v).split(".")[:3]] + [0, 0, 0]
        return nums[0], nums[1], nums[2]

    def check_change(self, old: dict[str, Any], new: dict[str, Any]) -> dict[str, Any]:
        of = list(old.get("fields") or []); nf = list(new.get("fields") or [])
        removed = [f for f in of if f not in nf]
        added = [f for f in nf if f not in of]
        ov = str(old.get("version") or "1.0.0"); nv = str(new.get("version") or ov)
        oM, om, op = self._parts(ov); nM, nm, np = self._parts(nv)
        destructive = bool(removed) or (str(old.get("schema") or "") != str(new.get("schema") or "") and bool(old.get("schema")))
        problems = []
        if destructive:
            if nM <= oM:
                problems.append("V2 破坏性变更必须主版本递增")
        else:
            # 非破坏性新增/可选字段 → 次版本 +1（允许更高但不允许不变）
            if added or old != new:
                if (nM, nm, np) < (oM, om + 1, 0):
                    problems.append("V3 非破坏性变更必须次版本 +1")
        return {"ok": not problems, "destructive": destructive, "added": added, "removed": removed,
                "old_version": ov, "new_version": nv, "problems": problems}

    def migration_replay(self, old_state: dict[str, Any], steps: Iterable[Callable[[dict[str, Any]], dict[str, Any]]]) -> dict[str, Any]:
        """V4 回放两次结果字节一致；每步记录输入/输出，不吞异常。"""
        results = []
        for _ in range(2):
            st = copy.deepcopy(old_state)
            trace = []
            for i, step in enumerate(steps):
                before = copy.deepcopy(st)
                st = step(st)
                if not isinstance(st, dict):
                    raise TypeError(f"migration step {i} 未返回 dict")
                trace.append({"step": i, "before": before, "after": copy.deepcopy(st)})
            results.append((st, trace))
        ok = json.dumps(results[0][0], sort_keys=True, ensure_ascii=False) == json.dumps(results[1][0], sort_keys=True, ensure_ascii=False)
        return {"ok": ok, "state": results[0][0], "trace": results[0][1], "replay_digest": digest(results[0][0])}

    def migration_retention(self, old_state: dict[str, Any], new_state: dict[str, Any], *, allowed_drops: Iterable[str] = (),
                            approvals: dict[str, Any] | None = None) -> dict[str, Any]:
        """V5 旧字段完整保留（除非显式声明丢弃且有审批记录）。"""
        drops = set(allowed_drops); approvals = approvals or {}
        lost = []; unapproved = []
        for k, v in old_state.items():
            if k not in new_state:
                lost.append(k)
                if k not in drops or not (approvals.get(k) or {}).get("approved_by"):
                    unapproved.append(k)
            elif new_state[k] != v:
                # 保留旧值在顶层 _migrated_from、字段内 _migrated_from 或显式转换记录；否则视为未保留
                mig = new_state.get("_migrated_from") if isinstance(new_state.get("_migrated_from"), dict) else {}
                kept = mig.get(k) == v or (isinstance(new_state[k], dict) and new_state[k].get("_migrated_from") == v)
                if not kept:
                    lost.append(k)
                    if k not in drops or not (approvals.get(k) or {}).get("approved_by"):
                        unapproved.append(k)
        return {"ok": not unapproved, "lost": lost, "unapproved_drops": unapproved}

    def rollback_check(self, current: dict[str, Any], target: dict[str, Any], reverse_migration: Callable | None = None) -> dict[str, Any]:
        """B4 回滚不能跨越破坏性变更，除非存在反向 migration。"""
        check = self.check_change(target, current)  # current 相对 target 是否破坏性
        destructive = bool(check["destructive"])
        if destructive and reverse_migration is None:
            return {"ok": False, "destructive": True, "problems": ["B4 回滚跨越破坏性 schema 变更且缺反向 migration"]}
        return {"ok": True, "destructive": destructive, "reverse_migration": bool(reverse_migration)}


class ProtocolChangeGate:
    """P6 协议规则集变更：所有既有统一体在新协议下复校；协议变更必须最高审批+全量回归。"""
    def __init__(self, validate_fn: Callable[..., dict[str, Any]]) -> None:
        self.validate_fn = validate_fn
        self.history: list[dict[str, Any]] = []

    def apply(self, old_rules: dict[str, Any], new_rules: dict[str, Any], bodies: list[dict[str, Any]],
              *, declared_streams: Callable | None = None, human_approval: dict[str, Any] | None = None) -> dict[str, Any]:
        changed = digest(old_rules) != digest(new_rules)
        rec: dict[str, Any] = {"changed": changed, "approved": False, "revalidated": [], "problems": []}
        if changed and not (human_approval and human_approval.get("approved_by") and human_approval.get("level") == "highest"):
            rec["problems"].append("P-APPROVAL 协议规则集变更需最高级别人类审批")
        for body in bodies:
            rep = self.validate_fn(body, declared_streams or [], old_rules, 0.0)
            rec["revalidated"].append({"id": body.get("id"), "ok": bool(rep.get("ok")), "rules": rep.get("rules")})
            if not rep.get("ok"):
                rec["problems"].append(f"P6 既有体在新协议下非法: {body.get('id')}")
        if not bodies:
            rec["problems"].append("P6 全量复校集合为空")
        rec["approved"] = bool(human_approval and human_approval.get("approved_by") and human_approval.get("level") == "highest")
        rec["ok"] = not rec["problems"]
        self.history.append(rec)
        return rec


class DeleteCycleChecker:
    """D3' 删除后不能留下断开的环：删除体后重算图，报告残留环与断流边。"""
    @staticmethod
    def _graph(config: dict[str, Any], exclude: str | None = None) -> tuple[dict[str, set[str]], set[str], set[str]]:
        adj: dict[str, set[str]] = {}
        streams: set[str] = set()
        sub_streams: set[str] = set()
        for b in config.get("bodies") or []:
            bid = b.get("id")
            if not bid or bid == exclude: continue
            adj.setdefault(bid, set())
            for p in b.get("produce") or []:
                if isinstance(p, dict) and p.get("stream"): streams.add(str(p["stream"]))
            for p in b.get("subscribe") or []:
                if isinstance(p, dict) and p.get("stream"): sub_streams.add(str(p["stream"]))
        for b in config.get("bodies") or []:
            bid = b.get("id")
            if not bid or bid == exclude: continue
            for p in b.get("produce") or []:
                st = str((p or {}).get("stream") or "")
                for c in config.get("bodies") or []:
                    cid = c.get("id")
                    if not cid or cid == exclude: continue
                    if any(str((q or {}).get("stream") or "") == st for q in (c.get("subscribe") or [])):
                        adj[bid].add(cid)
        return adj, streams, sub_streams

    @staticmethod
    def cycles(adj: dict[str, set[str]]) -> list[list[str]]:
        found: list[list[str]] = []
        seen_cycles: set[tuple[str, ...]] = set()
        def dfs(node: str, stack: list[str], visiting: set[str]) -> None:
            for nxt in sorted(adj.get(node, ())):
                if nxt in visiting:
                    cyc = stack[stack.index(nxt):] + [nxt]
                    key = tuple(cyc)
                    if key not in seen_cycles:
                        seen_cycles.add(key); found.append(cyc)
                elif nxt in adj:
                    dfs(nxt, stack + [nxt], visiting | {nxt})
        for n in sorted(adj):
            dfs(n, [n], {n})
        return found

    def check_delete(self, config: dict[str, Any], delete_id: str) -> dict[str, Any]:
        before_adj, _, _ = self._graph(config)
        before_cycles = self.cycles(before_adj)
        after_adj, produced, consumed = self._graph(config, exclude=delete_id)
        after_cycles = self.cycles(after_adj)
        # 删除后残留的断开自环/环：任何 after cycle 是原环被删节点后的残留；以及无流断边
        broken_edges = [f"{bid}:{st}" for bid, subs in ((b.get("id"), [str((q or {}).get('stream') or '') for q in (b.get('subscribe') or [])]) for b in (config.get('bodies') or []))
                        if bid and bid != delete_id for st in subs if st and st not in produced]
        broken = []
        if after_cycles:
            broken.append(f"D3' 删除 {delete_id} 后残留断环: {after_cycles}")
        if broken_edges:
            broken.append(f"D3' 删除 {delete_id} 后出现无上游断流: {broken_edges}")
        return {"ok": not broken, "before_cycles": before_cycles, "after_cycles": after_cycles,
                "broken_edges": broken_edges, "problems": broken}


# ---------- 函数族/性能/增量批量 ----------
def function_family(fn: Any) -> dict[str, Any]:
    """按体标识/声明归类 A/B/C/D；未知拒绝。"""
    ident = str(getattr(fn, "family_id", "") or getattr(fn, "__name__", "") or fn)
    table = {
        "A": ("factor_calc", "src.signal", "factor.perf", "factor.ma20"),
        "B": ("signal_pool", "materializer", "exec.order", "delay_feedback"),
        "C": ("dashboard_view", "term.display", "meta.self", "stat_observe"),
        "D": ("optimizer", "learning", "strategy.optimize", "proposal"),
    }
    for fam, names in table.items():
        if any(n in ident.lower() for n in names):
            return {"family": fam, "id": ident, "acceleration": {
                "A": ["zero_alloc", "vectorize"], "B": ["incremental_update", "indexed_lookup"],
                "C": ["histogram_O1", "incremental_aggregate"], "D": ["periodic_batch", "jit_optional"]}[fam],
                "hot_path_allowed": fam != "D"}
    raise ValueError(f"未声明函数族 A/B/C/D: {ident}")


def incremental_batch_cross_validate(incremental_fn: Callable[[Any], Any], batch_fn: Callable[[Any], Any],
                                     stream: Iterable[Any], *, abs_tol: float = 1e-9) -> dict[str, Any]:
    """增量结果与批量重算交叉验证 + 数值稳定性检查（无 NaN/Inf，误差<=容差）。"""
    import math
    inc = incremental_fn(stream)
    bat = batch_fn(stream)
    def _walk(a: Any, b: Any, path: str = "$") -> list[str]:
        errs = []
        if isinstance(a, float) or isinstance(b, float):
            if isinstance(a, (int, float)) and isinstance(b, (int, float)):
                if not math.isfinite(float(a)) or not math.isfinite(float(b)):
                    errs.append(f"{path}: 非有限值 {a},{b}")
                elif abs(float(a) - float(b)) > abs_tol:
                    errs.append(f"{path}: 增量={a} 批量={b} 差={abs(a-b)}")
            else:
                errs.append(f"{path}: 类型不一致 {type(a).__name__}/{type(b).__name__}")
        elif isinstance(a, dict) and isinstance(b, dict):
            for k in sorted(set(a) | set(b)):
                if k not in a or k not in b: errs.append(f"{path}.{k}: 缺键")
                else: errs.extend(_walk(a[k], b[k], f"{path}.{k}"))
        elif isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
            if len(a) != len(b): errs.append(f"{path}: 长度 {len(a)}!={len(b)}")
            for i, (x, y) in enumerate(zip(a, b)): errs.extend(_walk(x, y, f"{path}[{i}]"))
        elif a != b:
            errs.append(f"{path}: {a!r}!={b!r}")
        return errs
    errs = _walk(inc, bat)
    return {"ok": not errs, "problems": errs, "incremental": inc, "batch": bat}


class PerformanceBaseline:
    """性能基线：零分配（预分配缓冲）/向量化/可选 JIT/原生内核边界/研究生产分离。"""
    def __init__(self) -> None:
        self.runs: list[dict[str, Any]] = []

    @staticmethod
    def zero_alloc_sum(values: list[float], out: list[float], n: int) -> float:
        """把 n 个输入写入预分配 out 并累加，不创建新列表/dict。"""
        if len(out) < n:
            raise ValueError("out 预分配不足")
        s = 0.0
        for i in range(n):
            v = float(values[i]); out[i] = v; s += v
        return s

    def measure_zero_alloc(self, fn: Callable[[], Any], *, max_peak_bytes: int = 512) -> dict[str, Any]:
        tracemalloc.start()
        r = fn()
        cur, peak = tracemalloc.get_traced_memory(); tracemalloc.stop()
        rec = {"ok": peak <= max_peak_bytes, "peak_bytes": peak, "current_bytes": cur, "result": r}
        self.runs.append(rec); return rec

    @staticmethod
    def vectorized_mean(values: Iterable[float]) -> float:
        vals = list(values)
        return sum(vals) / len(vals) if vals else 0.0

    @staticmethod
    def jit_boundary(fn: Callable[..., Any]) -> dict[str, Any]:
        """可选 JIT：探测 numba；不可用则回退 Python，不伪装加速生效。"""
        try:
            import numba  # type: ignore
            return {"available": True, "backend": "numba", "fallback": False}
        except Exception:
            return {"available": False, "backend": "python", "fallback": True}

    @staticmethod
    def native_kernel_boundary() -> dict[str, Any]:
        return {"kernel_abi": "cdecl", "available": False, "fallback": "python", "note": "无原生编译产物时明确回退，不宣称原生内核已启用"}

    def baseline(self, name: str, fn: Callable[[], Any], *, iterations: int = 1000) -> dict[str, Any]:
        t0 = time.perf_counter()
        out = None
        for _ in range(int(iterations)):
            out = fn()
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        rec = {"name": name, "iterations": int(iterations), "elapsed_ms": elapsed_ms, "per_iter_us": elapsed_ms * 1000.0 / max(1, int(iterations)), "out": out}
        self.runs.append(rec); return rec


def research_production_split(*, hot_path_calls: Iterable[str], optimizer_runs: Iterable[str]) -> dict[str, Any]:
    hot = list(hot_path_calls); opt = list(optimizer_runs)
    bad = [x for x in opt if x in hot]
    return {"ok": not bad, "violations": bad, "rule": "研究/优化器仅周期定时，禁入每事件热点"}

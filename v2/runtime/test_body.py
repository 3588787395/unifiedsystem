"""测试统一体（v13.0 52247c：检测即统一体，同引擎/同构/事件驱动）。

FP1 身份 test.<target>.<test_class>；FP2 fn=test_fn；FP3 state={cases,results,history,coverage}；
FP4 订阅目标产出流/系统事件流/state 快照流；FP5 产出 TestResultEvent/ProblemEvent/ReportEvent；
FP6 定时按需；FP7 描述 {testSuite, assertions, expectedBehaviors}；FP8 由元测试统一体测试。
支持五层能力 L1 黑盒 / L2 镜像 / L3 注入 / L4 白盒 / L5 时间旅行（回放）+ 12 类测试名。
本模块不 import 旧业务算子/生成模板；只按事件与只读 state 观察目标。
"""
from __future__ import annotations

import copy
import json
import time
from typing import Any

TEST_CLASSES = ("contract", "snapshot", "property", "integration", "replay", "timer_sequence",
                "deletion", "performance", "consistency", "shadow", "mutation", "fuzz")
TEST_CLASS_RESULT = {
    "contract": "ContractResult", "snapshot": "SnapshotResult", "property": "PropertyResult",
    "integration": "IntegrationResult", "replay": "ReplayResult",
    "timer_sequence": "TimerSequenceResult", "deletion": "DeletionResult",
    "performance": "PerformanceResult", "consistency": "ConsistencyResult",
    "shadow": "ShadowResult", "mutation": "MutationResult", "fuzz": "FuzzResult",
}
TEST_CLASS_LAYER = {
    "contract": "L1", "property": "L1", "integration": "L1", "performance": "L1",
    "deletion": "L1", "consistency": "L1", "mutation": "L1", "timer_sequence": "L1",
    "snapshot": "L4", "whitebox": "L4", "shadow": "L2", "fuzz": "L3", "replay": "L5",
}
TEST_LAYERS = ("L1", "L2", "L3", "L4", "L5")
PROBLEM_STREAM = "engine.problems"


class TestBody:
    __test__ = False
    handles_own_transitions = True

    def __init__(self, target_id: str, test_class: str = "contract", *,
                 cases: list[dict[str, Any]] | None = None,
                 target_output_stream: str = "out",
                 inject_stream: str | None = None,
                 result_stream: str = "test.results",
                 version: str = "1.0.0") -> None:
        if not isinstance(target_id, str) or not target_id:
            raise ValueError("target_id 必须是非空字符串")
        if test_class not in TEST_CLASS_LAYER:
            raise ValueError(f"未知测试类型: {test_class!r}；合法: {sorted(TEST_CLASS_LAYER)}")
        if not isinstance(cases, list):
            raise ValueError("cases 必须是数组")
        need_inject = any(isinstance(c, dict) and c.get("inject_stream") for c in cases)
        if need_inject and not inject_stream:
            inject_stream = "in"
        self.id = f"test.{target_id}.{test_class}"
        self.target_id = target_id
        self.test_class = test_class
        self.version = str(version)
        self.target_output_stream = target_output_stream
        self.inject_stream = inject_stream
        self.result_stream = result_stream
        self.cases = [copy.deepcopy(c) for c in cases if isinstance(c, dict)]
        for c in self.cases:
            if not isinstance(c.get("id"), str) or not c["id"]:
                raise ValueError("测试 case 必须有非空 id")
        if len({c["id"] for c in self.cases}) != len(self.cases):
            raise ValueError("测试 case id 不得重复")
        self.state: dict[str, Any] = {
            "cases": {c["id"]: copy.deepcopy(c) for c in self.cases},
            "results": [],
            "history": [],
            "coverage": {"layers": {layer: 0 for layer in TEST_LAYERS},
                         "classes": {name: 0 for name in TEST_CLASSES}},
        }
        self._pending: dict[str, dict[str, Any]] = {}
        self._view: dict[str, Any] = {}
        self.definition: dict[str, Any] = {
            "id": self.id, "version": self.version, "fn": "test_fn",
            "contract": {"fn": "test_fn(state, events) -> (state, events)"},
            "subscribe": [{"stream": target_output_stream}, {"stream": "test.commands"},
                          {"stream": "state.snapshots"}],
            "produce": [{"stream": result_stream, "payload": "snapshot"}],
            "ui": {"title": self.id},
            "testSuite": {"target": target_id, "test_class": test_class,
                          "layer": TEST_CLASS_LAYER[test_class], "cases": [c["id"] for c in self.cases]},
            "assertions": [c.get("id") for c in self.cases],
            "expectedBehaviors": [c.get("description", c["id"]) for c in self.cases],
        }

    # ------------------------------------------------------------ 只读观察端口（非 engine 入参）
    def bind_observer(self, engine: Any) -> None:
        def _has_target(target_id: str) -> bool:
            return target_id in getattr(engine, "bodies", {})
        def _target_state(target_id: str) -> Any:
            target = getattr(engine, "bodies", {}).get(target_id)
            return copy.deepcopy(getattr(target, "state", None)) if target is not None else None
        def _snapshot_restore(target_id: str) -> tuple[list[str], bool]:
            snaps = engine.snapshot()
            target = getattr(engine, "bodies", {}).get(target_id)
            if target is None:
                return [s.get("body_id") for s in snaps], False
            raw = engine.snapshots.get(target_id)
            if hasattr(target, "preview_restore_bytes"):
                target.restore_bytes(raw)
            return [s.get("body_id") for s in snaps], True
        def _replay_roundtrip(target_id: str) -> tuple[bytes, bytes] | None:
            target = getattr(engine, "bodies", {}).get(target_id)
            if target is None or not hasattr(target, "snapshot_bytes"):
                return None
            raw1 = target.snapshot_bytes()
            target.restore_bytes(raw1)
            raw2 = target.snapshot_bytes()
            return raw1, raw2
        self._view = {"has_target": _has_target, "target_state": _target_state,
                      "snapshot_restore": _snapshot_restore, "replay_roundtrip": _replay_roundtrip}

    # ------------------------------------------------------------ 事件入口（统一签名）
    def fn(self, state: dict[str, Any], events: list[dict[str, Any]]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        self.state = state
        out: list[dict[str, Any]] = []
        evs = events if isinstance(events, list) else [events]
        for event in evs:
            kind = event.get("kind") if isinstance(event, dict) else None
            if len(self.state["history"]) >= 128:
                self.state["history"] = self.state["history"][-64:]
            self.state["history"].append({"seq": event.get("seq") if isinstance(event, dict) else None, "kind": kind,
                                          "stream": event.get("stream") if isinstance(event, dict) else None})
            if kind == "RunTests":
                out.extend(self._start_run())
            elif kind == "StateSnapshot":
                out.extend(self._on_state_snapshot(event))
            elif self._is_target_event(event):
                out.extend(self._on_target_event(event))
        return self.state, out

    def _event_stream(self, event: dict[str, Any]) -> str | None:
        return event.get("stream") or (event.get("meta") or {}).get("stream")

    def _is_target_event(self, event: dict[str, Any]) -> bool:
        stream = self._event_stream(event)
        if stream == self.target_output_stream:
            return True
        return any(row.get("watch_stream") == stream for row in self._pending.values())

    # ------------------------------------------------------------ 运行
    def _layer_for(self, case: dict[str, Any]) -> str:
        """按用例能力推导五层覆盖：注入 L3 / 白盒 L4 / 快照回放 L5 / 镜像 L2 / 其余黑盒 L1。"""
        if case.get("inject_stream"):
            return "L3"
        if "whitebox_expect" in case:
            return "L4"
        if case.get("check") in ("snapshot_roundtrip", "replay_bytes"):
            return "L5"
        cls = str(case.get("test_class") or self.test_class)
        if cls == "shadow":
            return "L2"
        if cls == "fuzz":
            return "L3"
        if cls in ("replay", "snapshot", "whitebox"):
            return "L4" if cls == "snapshot" else ("L5" if cls == "replay" else "L4")
        return TEST_CLASS_LAYER.get(cls, "L1")

    def _emit_inject(self, case: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
        return {"stream": str(case["inject_stream"]), "kind": str(case.get("inject_kind") or "TestCase"),
                "payload": copy.deepcopy(payload)}

    def _start_run(self) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        self._pending = {}
        started = time.perf_counter()
        for case in self.cases:
            cid = case["id"]
            layer = self._layer_for(case)
            self.state["coverage"]["layers"][layer] = self.state["coverage"]["layers"].get(layer, 0) + 1
            cls = str(case.get("test_class") or self.test_class)
            if cls in TEST_CLASS_RESULT:
                self.state["coverage"]["classes"][cls] = self.state["coverage"]["classes"].get(cls, 0) + 1
            # ---- 类别专属执行：property/fuzz 多输入语料、timer_sequence 事件序列 ----
            if "inject_values" in case or "fuzz" in case:
                raw_values = case.get("inject_values")
                if raw_values is None:
                    raw_values = (case.get("fuzz") or {}).get("inputs") or []
                for item in raw_values:
                    payload = copy.deepcopy(item) if isinstance(item, dict) else {"value": item}
                    out.append(self._emit_inject(case, payload))
                self._pending[cid] = {"case": case, "state": "waiting_multi", "received": [],
                                      "watch_stream": str(case.get("watch_stream") or self.target_output_stream),
                                      "started": started, "expected_count": max(1, len(raw_values))}
                continue
            if cls == "timer_sequence" or "expect_sequence" in case:
                self._pending[cid] = {"case": case, "state": "waiting_sequence", "received": [],
                                      "watch_stream": str(case.get("watch_stream") or
                                                          ("engine.to_bus" if cls == "timer_sequence" else self.target_output_stream)),
                                      "started": started}
                continue
            if "inject_stream" in case:
                out.append(self._emit_inject(case, case.get("inject_payload") or {}))
            watch = str(case.get("watch_stream") or self.target_output_stream)
            if "expect_event" in case:
                self._pending[cid] = {"case": case, "state": "waiting", "watch_stream": watch, "started": started}
            elif "property" in case:
                self._pending[cid] = {"case": case, "state": "waiting_multi", "received": [],
                                      "watch_stream": watch, "started": started,
                                      "expected_count": int(case.get("sample_count") or 1)}
            elif "performance" in case:
                self._pending[cid] = {"case": case, "state": "waiting_performance", "received": [],
                                      "watch_stream": watch, "started": started}
            elif "consistency" in case:
                self._pending[cid] = {"case": case, "state": "waiting_consistency", "watch_stream": watch,
                                      "started": started}
            elif "shadow_expect" in case:
                self._pending[cid] = {"case": case, "state": "waiting_shadow", "watch_stream": watch,
                                      "started": started}
            elif "whitebox_expect" in case:
                if any(c.get("expect_event") or c.get("inject_stream") or c.get("expect_sequence")
                       or c.get("property") or c.get("fuzz") for c in self.cases):
                    self._pending[cid] = {"case": case, "state": "deferred_whitebox"}
                else:
                    passed, actual = self._check_whitebox(case)
                    out.extend(self._record_case(case, passed, actual))
            elif case.get("check") == "target_absent":
                has_target = self._view.get("has_target")
                present = bool(has_target(self.target_id)) if has_target else False
                out.extend(self._record_case(case, not present, {"present": present}))
            elif case.get("check") == "snapshot_roundtrip":
                out.extend(self._record_snapshot_case(case))
            elif case.get("check") == "replay_bytes":
                out.extend(self._record_replay_case(case))
            else:
                out.extend(self._record_case(case, False, {"reason": "case 缺可执行断言"}))
        out.extend(self._maybe_report())
        return out

    @staticmethod
    def _matches(expected: dict[str, Any], event: dict[str, Any]) -> bool:
        if expected.get("kind") is not None and event.get("kind") != expected.get("kind"):
            return False
        payload = event.get("payload") if isinstance(event.get("payload"), dict) else {}
        return all(payload.get(k) == v for k, v in (expected.get("payload") or {}).items())

    def _eval_property(self, case: dict[str, Any], received: list[dict[str, Any]]) -> tuple[bool, Any]:
        spec = case.get("property") if isinstance(case.get("property"), dict) else {}
        payloads = [e.get("payload") if isinstance(e.get("payload"), dict) else {} for e in received]
        ok = len(payloads) >= int(spec.get("min_samples") or len(payloads) or 1)
        mono = spec.get("monotonic")
        if mono:
            values = [p.get(mono) for p in payloads]
            ok = ok and all(isinstance(v, (int, float)) for v in values) and all(
                values[i] <= values[i + 1] for i in range(len(values) - 1))
        all_sat = spec.get("all_satisfy")
        if isinstance(all_sat, dict):
            field = all_sat.get("field")
            op = all_sat.get("op")
            bound = all_sat.get("value")
            for p in payloads:
                v = p.get(field)
                if op == "lte": ok = ok and isinstance(v, (int, float)) and v <= bound
                elif op == "gte": ok = ok and isinstance(v, (int, float)) and v >= bound
                elif op == "eq": ok = ok and v == bound
        final = spec.get("final")
        if isinstance(final, dict):
            ok = ok and bool(payloads) and all(payloads[-1].get(k) == v for k, v in final.items())
        return bool(ok), {"assertion_kind": "property_invariants", "emitted": len(payloads),
                          "payloads": payloads}

    def _eval_fuzz(self, case: dict[str, Any], received: list[dict[str, Any]]) -> tuple[bool, Any]:
        spec = case.get("fuzz") if isinstance(case.get("fuzz"), dict) else {}
        expected = int(spec.get("expected_emitted") or len(spec.get("inputs") or []))
        forbidden = set(spec.get("forbid_kinds") or ["ProblemEvent"])
        kinds = [e.get("kind") for e in received]
        ok = len(received) == expected and not any(k in forbidden for k in kinds)
        return bool(ok), {"assertion_kind": "fuzz_corpus", "emitted": len(received),
                          "kinds": kinds, "expected_emitted": expected}

    def _on_target_event(self, event: dict[str, Any]) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        stream = self._event_stream(event)
        for cid, row in list(self._pending.items()):
            case = row["case"]
            state = row.get("state")
            if state == "waiting":
                expected = case.get("expect_event") or {}
                if not self._matches(expected, event):
                    continue
                payload = event.get("payload") if isinstance(event.get("payload"), dict) else {}
                del self._pending[cid]
                out.extend(self._record_case(case, True, {"kind": event.get("kind"), "payload": copy.deepcopy(payload)}))
            elif state == "waiting_sequence":
                if stream != row.get("watch_stream"):
                    continue
                row["received"].append({"kind": event.get("kind"),
                                        "payload": copy.deepcopy(event.get("payload") if isinstance(event.get("payload"), dict) else {})})
                seq = case.get("expect_sequence") or []
                if len(row["received"]) >= len(seq):
                    ok = len(seq) > 0 and all(self._matches(exp, got) for exp, got in zip(seq, row["received"]))
                    actual = {"assertion_kind": "timer_sequence_order", "sequence": copy.deepcopy(row["received"])}
                    del self._pending[cid]
                    out.extend(self._record_case(case, ok, actual))
            elif state == "waiting_multi":
                if stream != row.get("watch_stream"):
                    continue
                row["received"].append(event)
                if len(row["received"]) >= int(row.get("expected_count") or 1):
                    if "fuzz" in case:
                        ok, actual = self._eval_fuzz(case, row["received"])
                    else:
                        ok, actual = self._eval_property(case, row["received"])
                    del self._pending[cid]
                    out.extend(self._record_case(case, ok, actual))
            elif state == "waiting_performance":
                if stream != row.get("watch_stream"):
                    continue
                row["received"].append(event)
                received_events = len(row["received"])
                spec = case.get("performance") if isinstance(case.get("performance"), dict) else {}
                elapsed_ms = round((time.perf_counter() - float(row.get("started") or 0.0)) * 1000.0, 3)
                max_ms = float(spec.get("max_elapsed_ms", 1000.0))
                min_events = int(spec.get("min_events", 1))
                ok = elapsed_ms <= max_ms and received_events >= min_events and received_events > 0
                actual = {"assertion_kind": "performance_threshold", "elapsed_ms": elapsed_ms,
                          "max_elapsed_ms": max_ms, "received_events": received_events,
                          "min_events": min_events}
                del self._pending[cid]
                out.extend(self._record_case(case, ok, actual))
            elif state == "waiting_consistency":
                if stream != row.get("watch_stream"):
                    continue
                spec = case.get("consistency") if isinstance(case.get("consistency"), dict) else {}
                payload = event.get("payload") if isinstance(event.get("payload"), dict) else {}
                pval = _deep_get(payload, spec.get("payload_path", "count"))
                reader = self._view.get("target_state")
                target_state = reader(self.target_id) if reader is not None else None
                sval = _deep_get(target_state, spec.get("state_path", "L.count"))
                ok = target_state is not None and pval is not None and pval == sval
                actual = {"assertion_kind": "event_state_consistency", "payload_value": pval,
                          "state_value": sval}
                del self._pending[cid]
                out.extend(self._record_case(case, ok, actual))
            elif state == "waiting_shadow":
                if stream != row.get("watch_stream"):
                    continue
                expected = case.get("shadow_expect") or {}
                payload = event.get("payload") if isinstance(event.get("payload"), dict) else {}
                ok = bool(expected) and payload == expected
                actual = {"assertion_kind": "shadow_full_equality", "payload": copy.deepcopy(payload)}
                del self._pending[cid]
                out.extend(self._record_case(case, ok, actual))
        # 注入/观察类事件完成后再评估延后的白盒断言，保证检查的是稳定后的 state
        if not any(r.get("state") in ("waiting", "waiting_multi", "waiting_sequence", "waiting_performance",
                                      "waiting_consistency", "waiting_shadow") for r in self._pending.values()):
            for cid, row in list(self._pending.items()):
                if row.get("state") != "deferred_whitebox":
                    continue
                case = row["case"]
                passed, actual = self._check_whitebox(case)
                del self._pending[cid]
                out.extend(self._record_case(case, passed, actual))
        out.extend(self._maybe_report())
        return out

    def _on_state_snapshot(self, event: dict[str, Any]) -> list[dict[str, Any]]:
        payload = event.get("payload") if isinstance(event.get("payload"), dict) else {}
        if payload.get("body_id") not in (None, self.target_id):
            return []
        out: list[dict[str, Any]] = []
        state = payload.get("state")
        for cid, row in list(self._pending.items()):
            case = row["case"]
            if "whitebox_expect" not in case:
                continue
            expected = case["whitebox_expect"]
            actual = _deep_get(state, expected["path"]) if isinstance(expected, dict) else state
            ok = actual == expected.get("equals") if isinstance(expected, dict) else False
            del self._pending[cid]
            out.extend(self._record_case(case, ok, actual))
        return out

    def _check_whitebox(self, case: dict[str, Any]) -> tuple[bool, Any]:
        spec = case["whitebox_expect"]
        reader = self._view.get("target_state")
        if reader is None:
            return False, {"reason": "未绑定只读观察端口"}
        state = reader(self.target_id)
        if state is None:
            return False, {"reason": f"目标不存在: {self.target_id}"}
        actual = _deep_get(state, spec["path"])
        return actual == spec.get("equals"), actual

    def _record_snapshot_case(self, case: dict[str, Any]) -> list[dict[str, Any]]:
        fn = self._view.get("snapshot_restore")
        if fn is None:
            return self._record_case(case, False, {"reason": "未绑定只读观察端口"})
        try:
            names, restored = fn(self.target_id)
            ok = restored and any(name == self.target_id for name in names)
            return self._record_case(case, ok, {"snapshots": names})
        except Exception as exc:
            return self._record_case(case, False, {"error": str(exc)})

    def _record_replay_case(self, case: dict[str, Any]) -> list[dict[str, Any]]:
        fn = self._view.get("replay_roundtrip")
        if fn is None:
            return self._record_case(case, False, {"reason": "未绑定只读观察端口"})
        try:
            pair = fn(self.target_id)
        except Exception as exc:
            return self._record_case(case, False, {"error": str(exc)})
        if pair is None:
            return self._record_case(case, False, {"reason": "目标不可快照"})
        raw1, raw2 = pair
        ok = raw1 == raw2 and (not case.get("expect_hash") or __import__("hashlib").sha256(raw2).hexdigest() == case["expect_hash"])
        return self._record_case(case, ok, {"roundtrip": raw1 == raw2, "bytes": len(raw2)})

    def _record_case(self, case: dict[str, Any], passed: bool, actual: Any) -> list[dict[str, Any]]:
        cid = case["id"]
        cls = str(case.get("test_class") or self.test_class)
        layer = self._layer_for(case)
        expected = (case.get("expect_event") or case.get("property") or case.get("fuzz")
                    or case.get("expect_sequence") or case.get("performance") or case.get("consistency")
                    or case.get("shadow_expect") or case.get("whitebox_expect") or case.get("check"))
        result = {
            "case_id": cid, "passed": bool(passed), "test_class": cls, "layer": layer,
            "result_kind": TEST_CLASS_RESULT.get(cls, "TestResult"),
            "expected": copy.deepcopy(expected),
            "actual": copy.deepcopy(actual),
        }
        self.state["results"] = [r for r in self.state["results"] if r.get("case_id") != cid] + [result]
        out = [{"stream": self.result_stream, "kind": "TestResultEvent",
                "payload": {"test_id": self.id, "target": self.target_id, **result}}]
        if not passed:
            out.append({"stream": PROBLEM_STREAM, "kind": "ProblemEvent", "payload": {
                "code": "TEST-FAIL-01", "rule": "test", "layer": "RUN", "where": self.id,
                "case_id": cid, "message": f"测试用例失败: {cid}", "expected": result["expected"],
                "actual": result["actual"], "doc_ref": "docs/deepseek_txt_20261211_52247c.txt:123-186"}})
        return out

    def _maybe_report(self) -> list[dict[str, Any]]:
        if self._pending or len(self.state["results"]) < len(self.cases):
            return []
        passed = sum(1 for r in self.state["results"] if r["passed"])
        return [{"stream": self.result_stream, "kind": "ReportEvent", "payload": {
            "test_id": self.id, "target": self.target_id, "total": len(self.state["results"]),
            "passed": passed, "failed": len(self.state["results"]) - passed,
            "results": copy.deepcopy(self.state["results"])}}]

    # ------------------------------------------------------------ 字节级快照
    def snapshot_bytes(self) -> bytes:
        return json.dumps(self.state, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")

    def preview_restore_bytes(self, raw: bytes) -> dict[str, Any]:
        data = json.loads(raw.decode("utf-8"))
        if not isinstance(data, dict) or set(data) != {"cases", "results", "history", "coverage"}:
            raise ValueError("TestBody 快照必须是 {cases,results,history,coverage}")
        return data

    def restore_bytes(self, raw: bytes) -> dict[str, Any]:
        self.state = self.preview_restore_bytes(raw)
        return self.state

    def destroy(self) -> bool:
        self.state = {"cases": {}, "results": [], "history": [],
                      "coverage": {"layers": {l: 0 for l in TEST_LAYERS}, "classes": {c: 0 for c in TEST_CLASSES}}}
        return True


def _deep_get(state: Any, path: Any) -> Any:
    cur = state
    if isinstance(path, str):
        parts = path.split(".")
    elif isinstance(path, (list, tuple)):
        parts = list(path)
    else:
        return None
    for part in parts:
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        elif isinstance(part, str) and part.isdigit() and isinstance(cur, (list, tuple)):
            idx = int(part)
            if idx >= len(cur):
                return None
            cur = cur[idx]
        else:
            return None
    return cur

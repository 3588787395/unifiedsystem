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

    def _is_target_event(self, event: dict[str, Any]) -> bool:
        stream = event.get("stream") or (event.get("meta") or {}).get("stream")
        return stream == self.target_output_stream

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

    def _start_run(self) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        self._pending = {}
        for case in self.cases:
            cid = case["id"]
            layer = self._layer_for(case)
            self.state["coverage"]["layers"][layer] = self.state["coverage"]["layers"].get(layer, 0) + 1
            cls = str(case.get("test_class") or self.test_class)
            if cls in TEST_CLASS_RESULT:
                self.state["coverage"]["classes"][cls] = self.state["coverage"]["classes"].get(cls, 0) + 1
            if "inject_stream" in case:
                out.append({"stream": str(case["inject_stream"]), "kind": str(case.get("inject_kind") or "TestCase"),
                            "payload": copy.deepcopy(case.get("inject_payload") or {})})
            if "expect_event" in case:
                self._pending[cid] = {"case": case, "state": "waiting"}
            elif "whitebox_expect" in case:
                if any(c.get("expect_event") or c.get("inject_stream") for c in self.cases):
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

    def _on_target_event(self, event: dict[str, Any]) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for cid, row in list(self._pending.items()):
            case = row["case"]
            if "expect_event" not in case:
                continue
            expected = case.get("expect_event") or {}
            if expected.get("kind") is not None and event.get("kind") != expected.get("kind"):
                continue
            payload = event.get("payload") if isinstance(event.get("payload"), dict) else {}
            ok = all(payload.get(k) == v for k, v in (expected.get("payload") or {}).items())
            del self._pending[cid]
            out.extend(self._record_case(case, ok, {"kind": event.get("kind"), "payload": copy.deepcopy(payload)}))
        # 注入/观察类事件完成后再评估延后的白盒断言，保证检查的是稳定后的 state
        if not any("expect_event" in r["case"] for r in self._pending.values()):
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
        result = {
            "case_id": cid, "passed": bool(passed), "test_class": cls, "layer": layer,
            "result_kind": TEST_CLASS_RESULT.get(cls, "TestResult"),
            "expected": copy.deepcopy(case.get("expect_event") or case.get("whitebox_expect") or case.get("check")),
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

"""测试统一体骨架（手写常数核心，8 协议同构）：与被测统一体跑在同一引擎、消费同一批事件。

对应 v13.0 §1.1/§1.2 与 spec §6.3：测试不是外部脚本，而是同一引擎上的统一体；
最小元测试桩 `stub.py` 验证它在已知正确/错误输入上给出正确/错误结果。
"""
from __future__ import annotations

from v2.engine.bus import Bus
from v2.engine.engine import Engine
from v2.engine.snapshot import SnapshotStore
from v2.engine.timer import TimerHeap
from v2.tests.stub import case, metatest


class BodyTestSkeleton:
    """test.<subject>.contract：订阅 TestRequest，产出 TestResultEvent（8 字段齐备）。"""

    id = "test.probe.contract"
    version = "1.0.0"

    def __init__(self) -> None:
        self.state = {"requests": 0, "passed": 0, "failed": 0, "last_all_ok": None, "results": []}
        self.definition = {
            "id": self.id,
            "version": self.version,
            "state": {"schema": "test.probe.state", "version": "1.0.0", "fields": ["requests", "passed", "failed", "last_all_ok", "results"]},
            "contract": {"fnRef": "test.probe.fn", "effects": ["StateUpdate", "EventProduce"]},
            "subscribe": {"streams": [{"stream": "engine.to_bus", "filter": {"kind": "TestRequest"}}]},
            "produce": {"streams": [{"stream": "test.results", "payload": "snapshot"}]},
            "timer": {"specs": []},
            "children": [],
            "ui": {"title": True, "state": True, "in_port": True, "out_port": True, "fn": True},
            "selftest": {"suite": ["contract", "snapshot", "property"]},
        }

    def fn(self, body, event, engine):
        if event.get("kind") != "TestRequest":
            return body.state, []
        payload = event.get("payload") or {}
        checks = list(payload.get("checks") or [])
        results = [{"name": str(c.get("name", "")), "ok": bool(c.get("ok"))} for c in checks]
        passed = sum(1 for r in results if r["ok"])
        failed = len(results) - passed
        all_ok = failed == 0 and len(results) > 0
        body.state["requests"] += 1
        body.state["passed"] += passed
        body.state["failed"] += failed
        body.state["last_all_ok"] = all_ok
        body.state["results"] = results[-32:]
        return body.state, [{
            "stream": "test.results", "kind": "TestResultEvent",
            "payload": {"test_id": str(payload.get("test_id", "test")), "all_ok": all_ok,
                        "total": len(results), "passed": passed, "failed": failed, "results": results},
        }]


def _engine_with_test_body():
    bus = Bus()
    for name in ("engine.to_bus", "test.results"):
        bus.declare({"name": name, "schema": "X", "payloadSemantics": "snapshot", "backpressure": "drop", "capacity": 64})
    engine = Engine(bus=bus, timer=TimerHeap(), snapshots=SnapshotStore(), clock=lambda: 0.0)
    body = BodyTestSkeleton()
    engine.add_body(body)
    engine.bus.subscribe(body.id, "engine.to_bus")
    return engine, body


def _run_request(checks):
    engine, body = _engine_with_test_body()
    engine.publish("engine.to_bus", engine._envelope("Command", "TestRequest", "test", {"test_id": "t1", "checks": checks}, 0.0))
    engine.deliver()
    out = engine.bus.streams["test.results"].drain()
    result = out[-1]["payload"] if out else None
    return body, result


def test_body_skeleton_same_engine_produces_test_result_and_consumes_same_events():
    body, result = _run_request([{"name": "contract", "ok": True}, {"name": "snapshot", "ok": True}])
    assert result is not None and result["all_ok"] is True and result["passed"] == 2 and result["failed"] == 0
    assert body.state["requests"] == 1 and body.state["last_all_ok"] is True


def test_body_skeleton_failed_check_marks_not_done_without_trusting_claims():
    body, result = _run_request([{"name": "contract", "ok": True}, {"name": "property", "ok": False}])
    assert result is not None and result["all_ok"] is False and result["failed"] == 1
    assert body.state["last_all_ok"] is False


def test_body_skeleton_definition_has_eight_protocol_slots():
    d = BodyTestSkeleton().definition
    assert {"id", "contract", "state", "subscribe", "produce", "timer", "children", "ui", "selftest"}.issubset(d)
    assert d["produce"]["streams"][0]["stream"] == "test.results"
    assert d["subscribe"]["streams"][0]["stream"] == "engine.to_bus"


def test_minimal_stub_metatests_test_body_pass_and_fail_cases():
    def run(checks):
        _body, result = _run_request(checks)
        return {"ok": bool(result and result["all_ok"]), "rules": [] if result and result["all_ok"] else ["T-FAIL"]}

    good = [{"name": "ok", "ok": True}]
    bad = [{"name": "bad", "ok": False}]
    summary = metatest([case("pass", good, True, run), case("fail", bad, False, run)])
    assert summary["ok"] and summary["passed"] == 2

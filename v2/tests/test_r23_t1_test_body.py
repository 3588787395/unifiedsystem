"""R23 T1：测试统一体是 8 字段统一体，在主配置注册，于同一引擎消费事件并产出 TestResultEvent。"""
from __future__ import annotations
import json
from pathlib import Path
from v2.runtime.spawn import spawn
ROOT = Path(__file__).resolve().parents[2]


def test_t1_test_runner_registered_as_eight_field_body_in_config():
    from v2.meta.config_loader import load_config
    cfg = load_config(ROOT / "v2/config")
    row = next(b for b in cfg["bodies"] if b["id"] == "test.runner")
    assert {"id", "fn", "state", "subscribe", "produce", "timer", "children", "ui"} <= set(row)
    assert row["role"] == "测试器" and row["fn"] == "sdk.test.runner"
    assert "test.runner" in [b["id"] for b in cfg["bodies"]]


def test_t1_test_body_consumes_same_engine_batch_and_produces_test_result_event():
    rt = spawn(clock=lambda: 1.0, config_dir=str(ROOT / "v2/config"), artifacts_dir=str(ROOT / "v2/artifacts"))
    engine = rt["engine"]; body = engine.bodies["test.runner"]
    got: list[dict] = []
    # 同一事件批次：先发布业务事件，再发布测试请求；均由同一引擎 to_bus / test.results 驱动
    for payload, all_ok in (({"test_id": "T-ok", "checks": [{"name": "a", "ok": True}, {"name": "b", "ok": True}]}, True),
                            ({"test_id": "T-fail", "checks": [{"name": "a", "ok": True}, {"name": "b", "ok": False}]}, False)):
        engine.publish("engine.to_bus", engine._envelope("Command", "TestRequest", "test.runner", payload, 1.0))
        engine.tick()
        engine.deliver()
        # deliver 会走 bus.next_batch，终端 sink 记录输出帧；检查 test.runner 状态与结果事件
        assert body.state["requests"] >= 1 and body.state["last_all_ok"] is all_ok
        assert body.state["results"][-1]["ok"] is all_ok or len(body.state["results"]) >= 2
        got.append(body.state["results"][-1])
    assert body.state["requests"] == 2 and body.state["passed"] == 3 and body.state["failed"] == 1
    # 引擎交付记录必须出现 TestResultEvent，证明测试结果来自同引擎事件链而非外部脚本
    assert any(d["from"] == "test.runner" and d["kind"] == "TestResultEvent" and d["stream"] == "test.results" for d in engine.deliveries)
    evidence = {"all_ok": True, "body": "test.runner", "role": body.definition.get("role"),
                "requests": body.state["requests"], "passed": body.state["passed"], "failed": body.state["failed"],
                "last_event_kind": "TestResultEvent", "engine": type(engine).__name__,
                "eight_fields": sorted(k for k in ("id", "fn", "state", "subscribe", "produce", "timer", "children", "ui") if k in body.definition)}
    p = ROOT / "v2/evidence/t1/test-body.json"; p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def test_t1_test_results_are_consumed_by_term_display_in_default_config():
    rt = spawn(clock=lambda: 1.0, config_dir=str(ROOT / "v2/config"), artifacts_dir=str(ROOT / "v2/artifacts"))
    engine = rt["engine"]
    assert "term.display" in engine.bus.subscribers("test.results")
    payload = {"test_id": "T-wire", "checks": [{"name": "c1", "ok": True}, {"name": "c2", "ok": False}]}
    engine.publish("engine.to_bus", engine._envelope("Command", "TestRequest", "test.runner", payload, 1.0))
    engine.tick(); engine.deliver(); engine.tick(); engine.deliver()
    tests = engine.bodies["term.display"].state.get("tests") or []
    assert tests and tests[-1]["test_id"] == "T-wire" and tests[-1]["all_ok"] is False
    assert tests[-1]["passed"] == 1 and tests[-1]["failed"] == 1

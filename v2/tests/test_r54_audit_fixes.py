"""第77轮：TXT-36/57 HTTP 写路由全部经设计器统一体事件流；TXT-126 runner 输出篡改负例与流映射按 body 命名空间绑定。"""
from __future__ import annotations

import copy
import inspect
import json
import shutil
from pathlib import Path

import pytest

from v2.meta.config_loader import load_config
from v2.runtime.definition_tests import _property_event_sequence
from v2.seal.viz_template_check import validate_runner_output
from v2.workbench import Workbench

ROOT = Path(__file__).resolve().parents[1]


def _wb(tmp_path):
    cfg, art = tmp_path / "config", tmp_path / "artifacts"
    shutil.copytree(ROOT / "config", cfg)
    shutil.copytree(ROOT / "artifacts", art)
    return Workbench(cfg, art), cfg, art


def test_all_http_post_workbench_write_routes_dispatch_through_designer(tmp_path):
    from v2.terminal import server as srv_mod
    src = inspect.getsource(srv_mod._StaticHandler.do_POST)
    # 每个 POST 分支都必须经 designer_dispatch；不得直接调用 Workbench 写方法
    direct = [m for m in ("wb.delete_body(", "wb.test_body(", "wb.apply_existing(", "wb.validate_payload(",
                          "wb.connect(", "wb.add_layer(", "wb.save_layout(", "wb.refactor(", "wb.collab(",
                          "wb.artifact_code(", "wb.dsl(", "wb.expr_eval(", "wb.autofix(", "wb.ai_propose(",
                          "wb.ai_decide(", "wb.undo(", "wb.redo(", "wb.definitions_api(", "wb.publish_body(")
              if m in src]
    assert direct == [], direct
    assert src.count("wb.designer_dispatch(") >= 18, src.count("wb.designer_dispatch(")


def test_http_write_routes_increment_designer_body_events(tmp_path):
    wb, cfg, art = _wb(tmp_path)
    rt = wb._unified_runtime()
    eng = rt["engine"]
    before = eng.counters.get("workbench.designer", {}).get("in", 0)
    # 经设计器事件动作执行只读校验/测试/边连接，必须驱动主引擎计数器
    v = wb.designer_dispatch("validate", {"body": {"id": "no.such"}, "streams": []})
    assert isinstance(v, dict)
    lr = wb.designer_dispatch("layout", {"action": "add_layer", "name": "probe-layer"})
    assert isinstance(lr, dict)
    e = wb.designer_dispatch("expr", {"expression": "1 + 1"})
    assert e.get("ok") is True, e
    assert eng.counters["workbench.designer"]["in"] == before + 3
    # 未知动作仍返回结构化失败而非崩溃
    bad = wb.designer_dispatch("no_such_action", {})
    assert bad.get("ok") is False and "未知设计器事件动作" in str(bad.get("detail"))


def _valid_runner_output():
    cd, nonce, rd, rs, as_ = "cfg", "n", "req", "runner", "artifact"
    meta = {"runner_id": "viz-test-runner:x", "config_digest": cd, "runner_sha": rs,
            "request_digest": rd, "artifact_sha": as_}
    env = {"id": "e1", "ts": 1.0, "seq": 0, "category": "Event", "kind": "TestResultEvent",
           "subject": "t", "payload": {"all_ok": True, "test_id": "tpl"}, "meta": dict(meta)}
    benv = {"id": "e2", "ts": 1.0, "seq": 1, "category": "Event", "kind": "TestResultEvent",
            "subject": "b", "payload": {"all_ok": True, "test_id": "viz_body::b::c"}, "meta": dict(meta)}
    return {
        "runner_id": "viz-test-runner:x", "config_digest": cd, "nonce": nonce,
        "request_digest": rd, "runner_sha": rs, "artifact_sha": as_,
        "runner_body": {"id": "test.runner", "is_body_instance": True, "has_snapshot_bytes": True,
                        "has_restore_bytes": True,
                        "definition_keys": ["id", "role", "version", "contract", "state", "subscribe",
                                            "produce", "timer", "ui", "selftest", "fn"]},
        "events": [env],
        "body_results": [{"index": 0, "id": "b", "category": "c", "ok": True}],
        "body_events": [benv],
    }


def _validate(out, body_checks=None):
    return validate_runner_output(out, cats=["x"], config_digest="cfg", nonce="n", request_digest="req",
                                  runner_sha="runner", artifact_sha="artifact",
                                  body_checks=body_checks if body_checks is not None else [{"id": "b", "category": "c"}])


def test_runner_output_valid_passes_and_body_event_tamper_rejected():
    good = _valid_runner_output()
    ok = _validate(good)
    assert ok["runner_body"]["id"] == "test.runner" and len(ok["body_events"]) == 1

    t1 = copy.deepcopy(good); t1["body_events"][0]["payload"]["all_ok"] = False
    with pytest.raises(RuntimeError, match="body 事件信封非法"):
        _validate(t1)
    t2 = copy.deepcopy(good); t2["body_events"][0]["payload"]["test_id"] = "viz_body::other::c"
    with pytest.raises(RuntimeError, match="body 事件信封非法"):
        _validate(t2)
    t3 = copy.deepcopy(good); t3["body_events"][0]["meta"]["request_digest"] = "tampered"
    with pytest.raises(RuntimeError, match="body 事件信封非法"):
        _validate(t3)
    t4 = copy.deepcopy(good); t4["body_events"][0]["extra"] = 1
    with pytest.raises(RuntimeError, match="body 事件信封非法"):
        _validate(t4)
    t5 = copy.deepcopy(good); t5["runner_body"]["has_restore_bytes"] = False
    with pytest.raises(RuntimeError, match="完整 8 协议"):
        _validate(t5)


def test_property_mapped_stream_must_bind_to_body_namespace():
    cfg = load_config(ROOT / "config")
    base = json.loads(json.dumps(next(b for b in cfg["bodies"] if b.get("id") == "delta.gen")))
    good_ok, good_detail = _property_event_sequence(base, "delta.gen", "1.0.0", ROOT / "config")
    assert good_ok is True, good_detail
    # hybrid：在合法流外再塞一个配置中存在但非该 body 命名空间的已声明流 → 必须拒绝
    hybrid = copy.deepcopy(base)
    hybrid["produce"] = list(base.get("produce") or []) + [{"stream": "market.bars", "payload": "delta"}]
    ok, detail = _property_event_sequence(hybrid, "delta.gen", "1.0.0", ROOT / "config")
    assert ok is False and "未声明输出流" in detail, detail
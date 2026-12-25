"""独立进程模板测试 runner（TXT-126）。

在独立 Python 进程内装配真实 Engine + 测试统一体 TestBody，通过 TestRequest
事件执行模板 V1–V6 与 body 检查，产出正式 8 字段 TestResultEvent。
业务进程不能通过 monkeypatch 绕过该 runner 生成通过结果。
"""
from __future__ import annotations

import hashlib, json, os, sys, time
from pathlib import Path
from typing import Any

from ..engine.bus import Bus
from ..engine.engine import Engine
from ..engine.snapshot import SnapshotStore
from ..engine.timer import TimerHeap
from ..seal.viz_template_check import check_visual_templates


class TemplateTestBody:
    """测试角色统一体：消费 TestRequest，调用模板检查，产出 TestResultEvent。"""

    def __init__(self, templates: Any) -> None:
        self.id = "meta.self"
        self.templates = templates
        self.state: dict[str, Any] = {"runs": 0}

    def fn(self, body: Any, event: dict[str, Any], engine: Any) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        if event.get("kind") != "TestRequest":
            return body.state, []
        payload = event.get("payload") or {}
        checks = payload.get("checks") or []
        out: list[dict[str, Any]] = []
        for chk in checks:
            test_id = str(chk.get("test_id") or "")
            want_cat = str(chk.get("category") or "default")
            res = check_visual_templates(self.templates, want_cat, chk.get("params"))
            tp = {
                "test_id": test_id,
                "all_ok": bool(res["ok"]),
                "template": res.get("template"),
                "checks": [{"name": e["code"], "ok": False, "detail": e["detail"]} for e in res["errors"]]
                          or [{"name": "V1-V6", "ok": True}],
            }
            if chk.get("kind") == "body":
                tp.update({"body_id": str(chk.get("id") or ""), "category": want_cat,
                           "errors": res["errors"]})
            out.append({"stream": "test.results", "kind": "TestResultEvent", "payload": tp})
        body.state = {"runs": int(body.state.get("runs", 0)) + 1}
        return body.state, out


def main() -> int:
    req = json.loads(sys.stdin.read() or "{}")
    templates = req.get("templates")
    categories = sorted(set(str(c) for c in (req.get("categories") or [])))
    config_digest = str(req.get("config_digest") or "")
    nonce = str(req.get("nonce") or "")
    request_digest = hashlib.sha256(f"{nonce}:{config_digest}".encode("utf-8")).hexdigest()
    runner_sha = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    runner_id = f"viz-test-runner:{os.getpid()}"

    bus = Bus()
    for name in ("test.requests", "test.results"):
        bus.declare({"name": name, "schema": "json", "payloadSemantics": "snapshot",
                     "backpressure": "drop" if name == "test.results" else "block", "capacity": 4096})
    engine = Engine(bus=bus, timer=TimerHeap(), snapshots=SnapshotStore(), clock=time.time)
    tb = TemplateTestBody(templates)
    engine.add_body(tb)
    bus.subscribe(tb.id, "test.requests")

    checks: list[dict[str, Any]] = []
    for cat in categories:
        checks.append({"kind": "template", "test_id": f"viz_template::{cat}", "category": cat})
    for bc in req.get("body_checks") or []:
        bid = str(bc.get("id") or ""); bcat = str(bc.get("category") or "default")
        checks.append({"kind": "body", "test_id": f"viz_body::{bid}::{bcat}", "id": bid,
                       "category": bcat, "params": bc.get("params")})
    env = engine._envelope("Command", "TestRequest", "viz.runner", {"checks": checks}, 0.0)
    engine.publish("test.requests", env)
    engine.step()
    raw_events = [e for e in bus.streams["test.results"].drain()]
    out = []
    for raw in raw_events:
        ev = dict(raw)
        ev["meta"] = {"runner_id": runner_id, "config_digest": config_digest,
                      "runner_sha": runner_sha, "request_digest": request_digest}
        out.append(ev)
    tpl_events: list[dict[str, Any]] = []
    body_events: list[dict[str, Any]] = []
    body_results: list[dict[str, Any]] = []
    for ev in out:
        pl = ev.get("payload") or {}
        if str(pl.get("test_id", "")).startswith("viz_body::"):
            body_events.append(ev)
            body_results.append({"index": len(body_results), "id": str(pl.get("body_id") or ""),
                                 "category": str(pl.get("category") or "default"),
                                 "ok": bool(pl.get("all_ok")), "errors": pl.get("errors") or []})
        else:
            tpl_events.append(ev)
    json.dump({"runner_id": runner_id, "config_digest": config_digest, "runner_sha": runner_sha,
               "nonce": nonce, "request_digest": request_digest, "events": tpl_events,
               "body_results": body_results, "body_events": body_events}, sys.stdout, ensure_ascii=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

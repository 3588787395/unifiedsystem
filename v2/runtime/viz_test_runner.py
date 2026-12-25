"""独立进程模板测试 runner（TXT-126）。

由 stdio 接收 {templates, categories, config_digest}，在独立 Python 进程内执行
check_visual_templates 并产出正式 8 字段 TestResultEvent。业务进程不能通过
monkeypatch 绕过该 runner 生成通过结果。
"""
from __future__ import annotations

import hashlib, json, os, sys
from pathlib import Path

from ..engine.envelope import EnvelopeFactory
from ..seal.viz_template_check import check_visual_templates


def main() -> int:
    req = json.loads(sys.stdin.read() or "{}")
    templates = req.get("templates")
    categories = req.get("categories") or []
    config_digest = str(req.get("config_digest") or "")
    nonce = str(req.get("nonce") or "")
    request_digest = hashlib.sha256(f"{nonce}:{config_digest}".encode("utf-8")).hexdigest()
    runner_sha = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    factory = EnvelopeFactory()
    runner_id = f"viz-test-runner:{os.getpid()}"
    body_results = []
    body_events = []
    for i, bc in enumerate(req.get("body_checks") or []):
        bid = str(bc.get("id") or ""); bcat = str(bc.get("category") or "default")
        bres = check_visual_templates(templates, bcat, bc.get("params"))
        body_results.append({"index": i, "id": bid, "category": bcat, "ok": bool(bres["ok"]), "errors": bres["errors"]})
        bp = {"test_id": f"viz_body::{bid}::{bcat}", "all_ok": bool(bres["ok"]), "checks": [{"name": e["code"], "ok": False, "detail": e["detail"]} for e in bres["errors"]] or [{"name": "V1-V6", "ok": True}]}
        benv = factory.make("Event", "TestResultEvent", "meta.self", bp, ts=__import__("time").time()).as_dict()
        benv["meta"] = {"runner_id": runner_id, "config_digest": config_digest, "runner_sha": runner_sha, "request_digest": request_digest}
        body_events.append(benv)
    out = []
    for cat in sorted(set(categories)):
        res = check_visual_templates(templates, cat)
        payload = {
            "test_id": f"viz_template::{cat}",
            "all_ok": bool(res["ok"]),
            "template": res.get("template"),
            "checks": [{"name": e["code"], "ok": False, "detail": e["detail"]} for e in res["errors"]] or [{"name": "V1-V6", "ok": True}],
        }
        env = factory.make("Event", "TestResultEvent", "meta.self", payload, ts=__import__("time").time())
        ev = env.as_dict()
        ev["meta"] = {"runner_id": runner_id, "config_digest": config_digest, "runner_sha": runner_sha, "request_digest": request_digest}
        out.append(ev)
    json.dump({"runner_id": runner_id, "config_digest": config_digest, "runner_sha": runner_sha,
               "nonce": nonce, "request_digest": request_digest, "events": out, "body_results": body_results, "body_events": body_events}, sys.stdout, ensure_ascii=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
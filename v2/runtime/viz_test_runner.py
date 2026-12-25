"""独立进程模板测试 runner（TXT-126）。

加载主配置生成的 `v2/artifacts/test.runner.generated.py`，在独立 Python 进程内装配
真实 Engine + 主配置 8 槽装配生成的完整 8 协议 test.runner 统一体（BodyInstance：
definition/state/fn + snapshot_bytes/restore_bytes），经 engine.to_bus 发布 TestRequest，
由生成产物实际执行模板 V1–V6 / body 检查并产出 test.results TestResultEvent。
"""
from __future__ import annotations

import hashlib, json, os, sys, time
from pathlib import Path
from typing import Any

from ..engine.bus import Bus
from ..engine.engine import Engine
from ..engine.snapshot import SnapshotStore
from ..engine.timer import TimerHeap
from ..meta.assemble import BodyInstance, assemble, flatten
from ..meta.config_loader import load_config


def _load_generated_test_runner(repo_root: Path) -> Any:
    art = repo_root / "v2" / "artifacts" / "test.runner.generated.py"
    ns: dict[str, Any] = {}
    exec(compile(art.read_text(encoding="utf-8"), str(art), "exec"), ns)
    return ns["build"]({})


def _load_runner_body(repo_root: Path, fn: Any) -> BodyInstance:
    """从主配置 test.runner 的统一体定义 8 槽装配出完整 BodyInstance，不用最小适配体。"""
    cfg = load_config(repo_root / "v2" / "config")
    spec = next((b for b in (cfg.get("bodies") or []) if isinstance(b, dict) and b.get("id") == "test.runner"), None)
    if not isinstance(spec, dict):
        raise RuntimeError("主配置缺少 test.runner 统一体定义")
    rows = flatten(assemble(spec, None))
    row = dict(rows[0])
    row["fn"] = fn
    return BodyInstance(row, fn, {})


def _body_info(body: BodyInstance) -> dict[str, Any]:
    d = body.definition or {}
    return {"id": body.id, "is_body_instance": isinstance(body, BodyInstance),
            "definition_keys": sorted(d.keys()),
            "has_snapshot_bytes": callable(getattr(body, "snapshot_bytes", None)),
            "has_restore_bytes": callable(getattr(body, "restore_bytes", None)),
            "snapshot_size": len(body.snapshot_bytes())}


def main() -> int:
    req = json.loads(sys.stdin.read() or "{}")
    templates = req.get("templates")
    categories = sorted(set(str(c) for c in (req.get("categories") or [])))
    config_digest = str(req.get("config_digest") or "")
    nonce = str(req.get("nonce") or "")
    runner_sha = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    runner_id = f"viz-test-runner:{os.getpid()}"
    repo_root = Path(__file__).resolve().parents[2]
    artifact_path = repo_root / "v2" / "artifacts" / "test.runner.generated.py"
    artifact_sha = hashlib.sha256(artifact_path.read_bytes()).hexdigest()
    if artifact_sha != str(req.get("artifact_sha") or ""):
        raise RuntimeError("主 test.runner 生成产物哈希与请求不一致")
    request_digest = hashlib.sha256(f"{nonce}:{config_digest}:{artifact_sha}".encode("utf-8")).hexdigest()

    checks: list[dict[str, Any]] = []
    for cat in categories:
        checks.append({"kind": "template", "test_id": f"viz_template::{cat}", "category": cat})
    for bc in req.get("body_checks") or []:
        bid = str(bc.get("id") or ""); bcat = str(bc.get("category") or "default")
        checks.append({"kind": "body", "test_id": f"viz_body::{bid}::{bcat}", "id": bid,
                       "category": bcat, "params": bc.get("params")})

    bus = Bus()
    for name, bp in (("engine.to_bus", "block"), ("test.results", "drop")):
        bus.declare({"name": name, "schema": "json", "payloadSemantics": "snapshot",
                     "backpressure": bp, "capacity": 4096})
    engine = Engine(bus=bus, timer=TimerHeap(), snapshots=SnapshotStore(), clock=time.time)
    tb = _load_runner_body(repo_root, _load_generated_test_runner(repo_root))
    engine.add_body(tb)
    bus.subscribe(tb.id, "engine.to_bus")

    out: list[dict[str, Any]] = []
    for chk in checks:
        one = dict(chk, name=str(chk.get("test_id") or ""), template_check=True)
        env = engine._envelope("Command", "TestRequest", "viz.runner",
                               {"test_id": one["test_id"], "templates": templates, "checks": [one]}, time.time())
        engine.publish("engine.to_bus", env)
        engine.deliver()
        raws = list(bus.streams["test.results"].drain())
        if not raws:
            continue
        for raw in raws:
            ev = dict(raw)
            ev["meta"] = {"runner_id": runner_id, "config_digest": config_digest,
                          "runner_sha": runner_sha, "request_digest": request_digest,
                          "artifact_sha": artifact_sha}
            pl = dict(raw.get("payload") or {})
            res = (pl.get("results") or [{}])[0]
            ok = bool(res.get("ok"))
            pl["all_ok"] = ok
            if chk["kind"] == "template":
                pl["template"] = res.get("template")
                pl["checks"] = ([{"name": "V1-V6", "ok": True}] if ok else
                                [{"name": str(e.get("code") or "E"), "ok": False, "detail": str(e.get("detail") or "")}
                                 for e in (res.get("errors") or [])])
            else:
                pl["body_id"] = chk["id"]; pl["category"] = chk["category"]; pl["errors"] = res.get("errors") or []
            ev["payload"] = pl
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
               "nonce": nonce, "request_digest": request_digest, "artifact_sha": artifact_sha,
               "runner_body": _body_info(tb),
               "events": tpl_events, "body_results": body_results, "body_events": body_events}, sys.stdout, ensure_ascii=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
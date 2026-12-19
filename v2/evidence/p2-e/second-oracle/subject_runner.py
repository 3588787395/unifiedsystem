#!/usr/bin/env python3
"""第二语义 oracle · 受试执行器（system under test = 当前生成体）。

职责仅限：在**独立子进程**里加载 `v2/artifacts/<id>.generated.py`（生成实现，受试对象），
按 t28_sequence 的输入序列逐步调用，记录实际 state/outputs 落盘。
本文件不做任何期望/判分，也不读取 oracle 的期望值；它只报告“实际发生了什么”。

调用约定与 v2/tools/t28_behavior_compare.py 对受试体的调用一致：
  mod.build(params) -> fn；fn(body, event, None) -> (state, outputs)；
  body 提供 .id / .version / .definition(assemble(body, None)) / .state
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import importlib.util
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]  # …/unifiedsystem
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))

from t28_sequence import (  # noqa: E402
    delay_feedback_scenario_b,
    load_body_specs,
    signal_pool_scenario_b,
    t28_events,
)

from v2.meta.assemble import assemble  # noqa: E402
from v2.meta.config_loader import load_config  # noqa: E402


def _sha(obj) -> str:
    return hashlib.sha256(
        json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str).encode("utf-8")
    ).hexdigest()


def _clean(x):
    """JSON 安全化（不改变语义值）。"""
    return json.loads(json.dumps(x, ensure_ascii=False, default=str))


class _Body:
    pass


def run_trace(bid: str, body_cfg: dict, params: dict, events: list[dict]) -> dict:
    art = ROOT / "v2" / "artifacts" / f"{bid}.generated.py"
    spec = importlib.util.spec_from_file_location(f"sut_{bid.replace('.', '_')}", art)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    fn = mod.build(copy.deepcopy(params))
    b = _Body()
    b.id = bid
    b.version = body_cfg.get("version", "1.0.0")
    b.definition = assemble(body_cfg, None)
    b.state = {}
    steps = []
    for ev in events:
        st, out = fn(b, copy.deepcopy(ev), None)
        b.state = st
        steps.append({
            "event": ev.get("kind"),
            "state": _clean(st),
            "outputs": _clean(out),
        })
    return {"steps": steps, "trace_sha256": _sha(steps), "artifact": str(art.relative_to(ROOT)),
            "artifact_sha256": hashlib.sha256(art.read_bytes()).hexdigest()}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--sink-dir", required=True)
    args = ap.parse_args()

    sink_dir = Path(args.sink_dir)
    sink_dir.mkdir(parents=True, exist_ok=True)

    cfg = load_config(ROOT / "v2/config")
    specs = load_body_specs(ROOT / "v2/config")
    bodies = {b["id"]: b for b in cfg.get("bodies", []) if (b.get("behavior") or {}).get("kind")}

    traces: dict[str, dict] = {}
    sink_files: dict[str, dict] = {}
    for bid in sorted(bodies):
        bcfg = bodies[bid]
        params = copy.deepcopy(bcfg.get("params") or {})
        kind = (bcfg.get("behavior") or {}).get("kind")
        if kind == "factor_sink":
            p = sink_dir / f"sink_{args.tag}.jsonl"
            params["path"] = str(p)
            if p.exists():
                p.unlink()
        tr = run_trace(bid, specs[bid], params, t28_events(specs[bid]))
        traces[bid] = tr
        if kind == "factor_sink":
            p = sink_dir / f"sink_{args.tag}.jsonl"
            data = p.read_bytes() if p.exists() else b""
            sink_files["sink.factor"] = {
                "path": str(p),
                "exists": p.exists(),
                "bytes": len(data),
                "sha256": hashlib.sha256(data).hexdigest(),
                "text": data.decode("utf-8", errors="replace"),
            }

    supplementary: dict[str, dict] = {}
    if "delay_feedback" in specs:
        b = specs["delay_feedback"]
        bb = bodies["delay_feedback"]
        supplementary["delay_feedback.b"] = run_trace(
            "delay_feedback", specs["delay_feedback"],
            copy.deepcopy(bb.get("params") or {}), delay_feedback_scenario_b(b),
        )
    if "signal_pool" in specs:
        b = specs["signal_pool"]
        bb = bodies["signal_pool"]
        supplementary["signal_pool.b"] = run_trace(
            "signal_pool", specs["signal_pool"],
            copy.deepcopy(bb.get("params") or {}), signal_pool_scenario_b(b),
        )

    out = {
        "schema": "p2e.second-oracle.actual.v1",
        "tag": args.tag,
        "python": sys.version.split()[0],
        "hashseed_env": __import__("os").environ.get("PYTHONHASHSEED"),
        "traces": traces,
        "supplementary": supplementary,
        "sink_files": sink_files,
    }
    Path(args.out).write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"tag": args.tag, "bodies": len(traces),
                      "sink_sha256": sink_files.get("sink.factor", {}).get("sha256")}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
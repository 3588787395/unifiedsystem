#!/usr/bin/env python3
"""V10 实测：配置变更（ConfigChange）→ 元统一体生成 RenderFrame → term.display/ExportSink 收到帧并完成 WS 载荷序列化。

口径（v24.0 §8 / 约束总表 V10）：<25ms 全链路。本探针测服务端全链路（不含浏览器像素绘制）：
- 计时起点：publish("meta.config.changes", ConfigChange) 前
- 计时终点：sink.frames 新增且该帧已完成 json.dumps(WS 载荷)（即 TerminalServer 广播前最后一步 CPU 工作）
在真实 spawn() 引擎上执行；每轮独立发布一次 ConfigChange。输出逐轮毫秒样本与分位数证据。
"""
from __future__ import annotations
import json, statistics, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
import sys
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from v2.runtime.spawn import spawn

LIMIT_MS = 25.0
WARMUP = 5
ROUNDS = 30


def run() -> dict:
    rt = spawn(clock=lambda: 1.0, config_dir=str(ROOT / "v2/config"), artifacts_dir=str(ROOT / "v2/artifacts"))
    engine, sink, cfg = rt["engine"], rt["sink"], rt["config"]
    samples: list[float] = []
    serialized_bytes = 0
    for i in range(WARMUP + ROUNDS):
        before = len(sink.frames)
        t0 = time.perf_counter()
        engine.publish("meta.config.changes", engine._envelope("Command", "ConfigChange", "meta.self", cfg, 0.0))
        for _ in range(8):
            engine.tick(); engine.deliver()
            if len(sink.frames) > before:
                break
        if len(sink.frames) <= before:
            raise RuntimeError("V10 probe: sink 未在 8 次 tick/deliver 内收到 RenderFrame")
        frame = sink.frames[-1]
        payload = json.dumps({"kind": "RenderFrame", "ops": frame.get("ops", []), "digest": frame.get("digest", "")}, ensure_ascii=False)
        dt = (time.perf_counter() - t0) * 1000.0
        if i >= WARMUP:
            samples.append(round(dt, 4)); serialized_bytes = len(payload)
    s = sorted(samples)
    p95 = s[min(len(s) - 1, int(round(0.95 * (len(s) - 1))))]
    out = {"constraint": "V10", "metric": "config_change_to_canvas_server_push_ms", "limit_ms": LIMIT_MS,
           "rounds": ROUNDS, "warmup": WARMUP, "scope": "publish ConfigChange -> RenderFrame -> ExportSink + WS JSON 序列化（不含浏览器绘制/网络）",
           "min_ms": s[0], "median_ms": round(statistics.median(s), 4), "p99_ms": s[min(len(s)-1, int(round(0.99*(len(s)-1))))],
           "p95_ms": p95, "max_ms": s[-1], "all_under_limit": max(s) < LIMIT_MS, "ws_payload_bytes": serialized_bytes,
           "samples_ms": samples}
    out["summary_sha256"] = __import__("hashlib").sha256(json.dumps(out, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return out


def main() -> int:
    res = run()
    p = ROOT / "v2/evidence/h-wb/V10-latency.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(res, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: res[k] for k in ("limit_ms", "median_ms", "p95_ms", "max_ms", "all_under_limit", "rounds")}, ensure_ascii=False))
    return 0 if res["all_under_limit"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

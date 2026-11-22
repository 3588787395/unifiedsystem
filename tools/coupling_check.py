"""耦合检验：删除任一顶层统一体后其余仍可编译运行，并校验折叠/展开外部等价。

结果写入 ``artifacts/coupling/coupling.json``；全部通过时退出码 0，否则 1。
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config.demo_graph import build_demo_dsl
from config.graph import compile_graph
from engine.bus import EventBus
from engine.core import Engine
from engine.envelope import new_event
from engine.store import StateStore
from engine.time_source import BacktestClock
from engine.trace import TraceRecorder

OUTPUT_DIR = os.path.join("artifacts", "coupling")
OUTPUT_NAME = "coupling.json"
FRAMES = 3
INPUTS = [
    ("600000.SH", 1),
    ("000001.SZ", 2),
    ("600000.SH", 3),
    ("300750.SZ", 4),
    ("000001.SZ", 5),
]


def dsl_without(body_id):
    """复制 DEMO_DSL 并删除一个顶层统一体节点。"""
    dsl = build_demo_dsl()
    dsl["bodies"] = [node for node in dsl["bodies"] if node.get("id") != body_id]
    return dsl


def register_body_timers(engine) -> None:
    """按统一体声明注册定时（复合体代理 / 池体 / 展开态叶子 timer_specs）。"""
    for body in engine.body_table.values():
        regs = list(body.timer_registrations()) if hasattr(body, "timer_registrations") else []
        if not regs:
            for spec in getattr(body, "timer_specs", []) or []:
                regs.append(
                    {
                        "body_id": body.id,
                        "kind": spec["kind"],
                        "interval": spec.get("interval", 1.0),
                        "end_time": spec.get("end_time"),
                    }
                )
        for reg in regs:
            engine.timer.register(
                reg["body_id"], reg["kind"], reg["interval"], reg.get("end_time")
            )


def build_engine(compiled, trace=None):
    """按已编译配置装配总线与引擎。"""
    bus = EventBus()
    for spec in compiled.streams:
        bus.add_stream(spec)
    trace = trace if trace is not None else TraceRecorder()
    engine = Engine(
        compiled.bodies,
        bus,
        StateStore(),
        trace_sink=trace,
        clock=BacktestClock(0.0),
    )
    register_body_timers(engine)
    return engine


def run_frames(engine, inputs):
    """按同一事件序列推进：每帧注入一条 demo.in 并推进回测时钟。"""
    for index, (subject, n) in enumerate(inputs):
        engine.submit(
            "demo.in",
            new_event("Evt", "demo.in", subject, {"n": int(n), "subject": subject}, ts=float(index)),
        )
        engine.clock.advance(1.2)
        engine.iterate()


def produced_kinds(trace) -> list:
    """从只读旁路取生成的事件 kind 序列（排除到时事件与输入事件），按 seq 排序。"""
    rows = []
    for record in trace.snapshot()["events"]:
        if record["cat"] == "Tmr":
            continue
        if record["kind"] == "demo.in":
            continue
        rows.append((int(record["seq"]), record["kind"]))
    rows.sort(key=lambda item: item[0])
    return [kind for _seq, kind in rows]


def check_deletion(body_id, expand=False) -> dict:
    """删除指定顶层体后编译并跑固定帧，返回通过与否。"""
    result = {"removed": body_id, "expand": bool(expand), "ok": False, "error": ""}
    try:
        compiled = compile_graph(dsl_without(body_id), expand=expand)
        engine = build_engine(compiled)
        run_frames(engine, INPUTS[:FRAMES])
        result["ok"] = True
    except Exception as exc:  # 删除检验失败原因需在结果里保留
        result["error"] = "%s: %s" % (type(exc).__name__, exc)
    return result


def check_equivalence() -> dict:
    """折叠/展开两配置同一输入序列，产出事件 kind 序列应一致（I11）。"""
    result = {"ok": False, "folded": [], "expanded": [], "error": ""}
    try:
        folded_trace = TraceRecorder()
        folded = build_engine(compile_graph(build_demo_dsl(), expand=False), folded_trace)
        expanded_trace = TraceRecorder()
        expanded = build_engine(compile_graph(build_demo_dsl(), expand=True), expanded_trace)
        run_frames(folded, INPUTS)
        run_frames(expanded, INPUTS)
        folded.iterate()
        expanded.iterate()
        result["folded"] = produced_kinds(folded_trace)
        result["expanded"] = produced_kinds(expanded_trace)
        result["ok"] = result["folded"] == result["expanded"]
        if not result["ok"]:
            result["error"] = "折叠/展开事件 kind 序列不一致"
    except Exception as exc:
        result["error"] = "%s: %s" % (type(exc).__name__, exc)
    return result


def run_checks(write=True) -> dict:
    """执行全部耦合检验并（可选）写出 JSON 结果。"""
    dsl = build_demo_dsl()
    top_ids = [node["id"] for node in dsl["bodies"]]
    deletions = [check_deletion(body_id, expand=False) for body_id in top_ids]
    expanded_deletion = check_deletion("pool.candidate", expand=True)
    equivalence = check_equivalence()

    ok = (
        all(item["ok"] for item in deletions)
        and expanded_deletion["ok"]
        and equivalence["ok"]
    )
    report = {
        "ok": bool(ok),
        "frames": FRAMES,
        "deletions": deletions,
        "expanded_deletion": expanded_deletion,
        "equivalence": equivalence,
    }

    print("[耦合] 折叠态逐个删除顶层统一体（共 %d 个）:" % len(deletions))
    for item in deletions:
        print("  删除 %-18s → %s%s" % (
            item["removed"],
            "通过" if item["ok"] else "失败",
            "" if item["ok"] else "（%s）" % item["error"],
        ))
    print("[耦合] 展开态删除 pool.candidate → %s%s" % (
        "通过" if expanded_deletion["ok"] else "失败",
        "" if expanded_deletion["ok"] else "（%s）" % expanded_deletion["error"],
    ))
    print("[耦合] 折叠/展开产出 kind 序列一致(I11) → %s" % ("通过" if equivalence["ok"] else "失败"))
    if not equivalence["ok"] and equivalence["error"]:
        print("  原因: %s" % equivalence["error"])

    if write:
        os.makedirs(OUTPUT_DIR, exist_ok=True)
        path = os.path.join(OUTPUT_DIR, OUTPUT_NAME)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(json.dumps(report, sort_keys=True, indent=2, ensure_ascii=False))
        print("[耦合] 结果已写入 %s" % path)
    return report


def main() -> int:
    report = run_checks()
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

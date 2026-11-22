"""设计时巡检：DEMO + 20 个模式模板编译/linter/试跑，写 artifacts/linter/report.json。"""

from __future__ import annotations

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from config.demo_graph import DEMO_DSL
from config.graph import compile_graph
from config.linter import lint_graph
from config.patterns import all_patterns, build_category
from engine.bus import EventBus
from engine.core import Engine
from engine.envelope import new_event
from engine.store import StateStore
from engine.time_source import BacktestClock
from engine.trace import TraceRecorder


def _build_engine(compiled):
    """按编译结果装配总线、引擎与定时注册。"""
    bus = EventBus()
    for spec in compiled.streams:
        bus.add_stream(spec)
    trace = TraceRecorder()
    engine = Engine(
        compiled.bodies,
        bus,
        StateStore(),
        trace_sink=trace,
        clock=BacktestClock(0.0),
    )
    _register_timers(engine)
    return engine, trace


def _register_timers(engine) -> None:
    """把统一体声明的定时注册到定时堆（折叠代理优先）。"""
    for body in engine.body_table.values():
        regs = []
        if hasattr(body, "timer_registrations"):
            regs.extend(list(body.timer_registrations()))
        if not regs:
            for spec in getattr(body, "timer_specs", None) or []:
                regs.append(
                    {
                        "body_id": body.id,
                        "kind": spec.get("kind"),
                        "interval": spec.get("interval", 1.0),
                        "end_time": spec.get("end_time"),
                    }
                )
        for reg in regs:
            engine.timer.register(
                reg["body_id"], reg["kind"], reg["interval"], reg.get("end_time")
            )


def _source_stream(compiled) -> str | None:
    """选择无生产者的第一条流作为外部注入入口。"""
    producers = {name for body in compiled.bodies for name in body.produce}
    for spec in compiled.streams:
        if spec.name not in producers:
            return spec.name
    return None


def _run(compiled, frames=2):
    """注入一条来源事件后推进 frames 帧，返回 trace 事件列表。"""
    engine, trace = _build_engine(compiled)
    source = _source_stream(compiled)
    if source is not None:
        spec = next(item for item in compiled.streams if item.name == source)
        kind = sorted(spec.schema)[0] if spec.schema else "demo.in"
        engine.submit(
            source,
            new_event(
                "Evt",
                kind,
                "600000.SH",
                {"n": 3, "subject": "600000.SH"},
                ts=0.0,
            ),
        )
    for _ in range(frames):
        engine.clock.advance(1.0)
        engine.iterate()
    return trace.snapshot()["events"]


def _rule_counts(report) -> dict:
    counts = {}
    for item in report["issues"]:
        counts[item["rule"]] = counts.get(item["rule"], 0) + 1
    return counts


def _summary(report) -> dict:
    return {
        "rules": report["summary"]["rules"],
        "errors": report["summary"]["errors"],
        "warnings": report["summary"]["warnings"],
        "promotions": len(report["promotions"]),
        "hits": _rule_counts(report),
    }


def _consumer_kinds(events, stream):
    return [item["kind"] for item in events if item.get("stream") == stream]


def main() -> int:
    report = {"demo": {}, "patterns": [], "eliminations": [], "summary": {}}
    errors = 0

    # ---- DEMO：折叠/展开各编译 + lint ----
    for label, expand in (("folded", False), ("expanded", True)):
        compiled = compile_graph(DEMO_DSL, expand=expand)
        lint = lint_graph(compiled, dsl=DEMO_DSL)
        report["demo"][label] = _summary(lint)
        errors += lint["summary"]["errors"]
        print("[DEMO:%s] errors=%d warnings=%d promotions=%d" % (
            label,
            lint["summary"]["errors"],
            lint["summary"]["warnings"],
            len(lint["promotions"]),
        ))
        for rule in lint["rules"]:
            print("  %s %s hits=%d" % (rule["id"], rule["title"], len(rule["hits"])))

    # ---- 9 类 + 11 域模板：编译 + lint + 试跑 2 帧 ----
    for key, dsl in all_patterns().items():
        kind = "category" if key.isupper() else "domain"
        compiled = compile_graph(dsl)
        lint = lint_graph(compiled, dsl=dsl)
        try:
            events = _run(compiled)
            ran = True
            run_note = "events=%d" % len(events)
        except Exception as exc:  # noqa: BLE001 - 巡检需汇总所有模板失败
            ran = False
            run_note = "运行失败: %r" % (exc,)
            errors += 1
        row = {
            "key": key,
            "kind": kind,
            "ok": bool(ran and lint["summary"]["errors"] == 0),
            "ran": ran,
            "run_note": run_note,
            **_summary(lint),
        }
        report["patterns"].append(row)
        errors += lint["summary"]["errors"]
        print("[模板:%s] %s errors=%d warnings=%d %s" % (
            key,
            "OK" if row["ok"] else "FAIL",
            lint["summary"]["errors"],
            lint["summary"]["warnings"],
            run_note,
        ))

    # ---- A 类纯组织消除前后等价 ----
    dsl = build_category("A")
    before_events = _run(compile_graph(dsl))
    after_compiled = compile_graph(dsl, eliminate_pure=True)
    after_events = _run(after_compiled)
    before = _consumer_kinds(before_events, "a.out")
    after = _consumer_kinds(after_events, "a.out")
    equal = before == after
    if not equal:
        errors += 1
    records = []
    for record in after_compiled.eliminations:
        records.append(
            {
                **record,
                "equivalence": {"before": before, "after": after, "equal": equal},
            }
        )
    report["eliminations"] = records
    print("[消除] 记录数=%d 等价=%s before=%s after=%s" % (
        len(records),
        equal,
        before,
        after,
    ))

    report["summary"] = {
        "errors": errors,
        "warnings": sum(row["warnings"] for row in report["patterns"]),
        "demo_errors": report["demo"]["folded"]["errors"] + report["demo"]["expanded"]["errors"],
        "patterns": len(report["patterns"]),
        "rules": report["demo"]["folded"]["rules"],
        "eliminations": len(records),
    }
    out_dir = os.path.join(ROOT, "artifacts", "linter")
    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, "report.json")
    with open(out_path, "w", encoding="utf-8") as handle:
        json.dump(report, handle, ensure_ascii=False, sort_keys=True, indent=2)
        handle.write("\n")
    print("[汇总] errors=%d warnings=%d patterns=%d -> %s" % (
        errors,
        report["summary"]["warnings"],
        len(report["patterns"]),
        out_path,
    ))
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())

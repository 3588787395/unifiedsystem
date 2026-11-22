"""提升/降合命令行小工具：打印折叠/展开两配置差异并写迁移记录。

用法：
  python tools/refactor.py promote hotspot.score
  python tools/refactor.py demote clean.hotspot
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config.demo_graph import DEMO_DSL
from config.graph import compile_graph
from config.ports import validate_port_map
from engine.bus import EventBus
from engine.core import Engine
from engine.store import StateStore
from engine.time_source import BacktestClock
from sdk.refactor import migrate_switch, write_record


def build_config(expand):
    """编译并装配一个含定时注册的引擎（回测时钟，不跑迭代）。"""
    compiled = compile_graph(DEMO_DSL, expand=expand)
    bus = EventBus()
    for spec in compiled.streams:
        bus.add_stream(spec)
    engine = Engine(compiled.bodies, bus, StateStore(), clock=BacktestClock(0.0))
    register_body_timers(engine)
    return compiled, engine


def register_body_timers(engine) -> None:
    """按统一体声明的定时注册（复合体代理 / 池体 / 展开态叶子 timer_specs）。"""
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


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="提升/降合迁移差异工具")
    parser.add_argument("action", choices=("promote", "demote"), help="promote=展开，demote=折叠")
    parser.add_argument("body_id", help="child_id（promote）或 parent_id（demote）")
    args = parser.parse_args(argv)

    source_expand = args.action == "demote"
    target_expand = args.action == "promote"
    source_compiled, source_engine = build_config(source_expand)
    target_compiled, _target_engine = build_config(target_expand)

    source_ids = set(source_engine.body_table)
    target_ids = {body.id for body in target_compiled.bodies}
    if args.body_id not in source_ids and args.body_id not in target_ids:
        print("统一体不存在于折叠或展开配置: %s" % args.body_id)
        return 1

    plan = migrate_switch(
        source_engine.body_table,
        target_compiled.bodies,
        source_engine.timer.entries(),
        args.action,
    )
    record = plan["record"]
    record["version"] = "local"
    record["ts"] = time.time()

    port_ok, port_reason = validate_port_map(record.get("port_map"))
    if not port_ok:
        print("[E-PORT-11] 端口迁移记录不完整: %s" % port_reason)
        return 1

    print("[迁移] 动作=%s 目标统一体=%s" % (args.action, args.body_id))
    print("  added=%s" % ",".join(record["bodies"]["added"]))
    print("  removed=%s" % ",".join(record["bodies"]["removed"]))
    print("  migrated=%s" % ",".join(record["state_migration"]["migrated"]))
    for name, item in sorted(record["subscription_migration"]["stream"].items()):
        print("  订阅 %s: %s → %s" % (name, item["before"], item["after"]))
    print("  timer cancelled=%s" % [
        "%s::%s" % (row["body_id"], row["kind"]) for row in record["timer_migration"]["cancelled"]
    ])
    print("  timer registered=%s" % [
        "%s::%s" % (row["body_id"], row["kind"]) for row in record["timer_migration"]["registered"]
    ])
    entry = record["port_map"]
    print("  port_map from=%s to=%s" % (sorted(entry["from"]), sorted(entry["to"])))
    print("  port_map filter_merge=%d version_migration=%d" % (
        len(entry["filter_merge"]), len(entry["version_migration"]),
    ))
    replay = entry["replay_compatibility"]
    print("  port_map 稳定生产者=%s 变更生产者=%s" % (
        replay["stable_producers"], replay["producer_changed"],
    ))
    for line in record["semantic_diff"]:
        print("  语义差异: %s" % line)
    print("  等价性: %s" % record["equivalence"])
    path = write_record(record)
    print("[迁移] 记录已写入 %s" % path)
    print("[迁移] 记录摘要=%s" % json.dumps(record["bodies"], sort_keys=True, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

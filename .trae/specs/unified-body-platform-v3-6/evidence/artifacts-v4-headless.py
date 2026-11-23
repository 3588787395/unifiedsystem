# -*- coding: utf-8 -*-
# ============================================================
# GENERATED ARTIFACT — 生成即产物（v5.0 §4）；请勿手改
# target   : headless-script（v4.0 §5 无 UI 单文件脚本）
# source   : 统一体脉冲链 v4（定义摘要 sha256: 36c637bacec3caab2e2f64c378cdb68109418453eabce2dbc4bf171f4b11d679）
# regen    : POST /api/designer/generate {"dsl": <同一份定义>, "target": "headless-script（v4.0 §5 无 UI 单文件脚本）"}（同一定义同哈希）
# ============================================================
"""统一体脉冲链 v4 — 无 UI 单文件运行脚本：同一份定义，同一引擎（run.System）。"""

import argparse
import json
import sys
import time
from pathlib import Path

DSL = json.loads(
    '{"bodies": [{"id": "clock.source", "label": "时钟源", "params": {"interval": 1.5, "mode": "live"}, "produce": ["clock.time"], "role": "source", "subscribe": ["timer.ticks"], "type": "clock_source"}, {"children": [{"id": "pulse.mapper", "label": "脉冲映射", "produce": ["pulse.mapped"], "role": "operator", "subscribe": ["clock.time"], "type": "demo_mapper"}, {"id": "pulse.scan", "label": "脉冲扫描", "params": {"out_kind": "demo.delta"}, "produce": ["pulse.delta"], "role": "operator", "subscribe": ["pulse.mapped"], "type": "hotspot_scan"}], "dispatch": [{"child": "pulse.mapper", "kinds": ["clock.time"]}, {"child": "pulse.scan", "kinds": ["demo.mapped"]}], "folded": true, "id": "pulse.chain", "label": "脉冲处理组", "produce": ["pulse.mapped", "pulse.delta"], "role": "container", "subscribe": ["clock.time"], "timers": [{"child": "pulse.scan", "interval": 5.0, "kind": "pulse.scan.tick"}], "type": "composite"}, {"id": "pulse.count", "label": "脉冲计数", "produce": [], "role": "operator", "subscribe": ["pulse.mapped"], "type": "demo_sink"}, {"id": "probe.mute", "label": "静默探针（模块全关）", "modules": {"control": false, "migration": false, "observe": false, "persist": false, "produce": false, "snapshot": false, "subscribe": false, "timers": false, "ui": false, "view": false}, "produce": [], "role": "operator", "subscribe": ["pulse.mapped"], "type": "demo_sink"}, {"children": [{"id": "pulse.signal", "label": "阈值信号", "params": {"out_stream": "pool.command", "threshold": 1}, "produce": ["pool.command"], "role": "operator", "subscribe": ["pulse.delta"], "type": "signal_threshold"}], "dispatch": [{"child": "pulse.signal", "kinds": ["demo.delta"]}], "folded": true, "id": "pulse.signal.grp", "label": "阈值信号（组）", "local_state": {}, "produce": ["pool.command"], "role": "container", "subscribe": ["pulse.delta"], "timers": [], "type": "composite"}, {"id": "pool.candidate", "label": "候选池", "params": {"admit_grace": 1.2, "alert_interval": 3.0, "alert_threshold": 2, "capacity": 5, "expire_interval": 2.0, "expire_seconds": 4.0, "leave_grace": 2.0, "reside_grace": 1.2, "sector_interval": 5.0}, "produce": ["pool.snapshot", "pool.delta", "pool.sorted", "pool.alert"], "role": "pool", "subscribe": ["pool.command", "timer.ticks"], "type": "pool"}, {"id": "pool.sink", "label": "池快照汇", "produce": [], "role": "operator", "subscribe": ["pool.snapshot"], "type": "demo_sink"}, {"id": "ui.view", "label": "界面视图", "modules": {"observe": true, "ui": true, "view": true}, "params": {"layout": {"clock.source": {"x": 80, "y": 120}, "pool.candidate": {"x": 800, "y": 100}, "pool.sink": {"x": 800, "y": 320}, "probe.mute": {"x": 540, "y": 320}, "pulse.chain": {"x": 320, "y": 100}, "pulse.count": {"x": 320, "y": 320}, "pulse.signal.grp": {"x": 540, "y": 70}}}, "produce": ["ui.changed"], "role": "operator", "subscribe": ["ui.command"], "type": "view"}], "design": {"groups": [{"h": 200, "id": "lane.1", "kind": "lane", "name": "脉冲流水线", "w": 1280, "x": 40, "y": 60}], "nodes": {"clock.source": {"x": 80, "y": 120}, "pool.candidate": {"x": 800, "y": 100}, "pool.sink": {"x": 800, "y": 320}, "probe.mute": {"x": 540, "y": 320}, "pulse.chain": {"x": 320, "y": 100}, "pulse.count": {"x": 320, "y": 320}, "pulse.signal.grp": {"x": 540, "y": 70}}, "notes": [{"id": "note.1", "text": "运作实例 v4：时钟源 1.5s 自驱 → 映射 → 扫描 → 阈值 → 候选池；probe.mute 模块全关（关闭即零成本）；ui.view 声明 observe/view/ui 模块镜像", "x": 40, "y": 470}], "refactors": [], "view": {"grid": true, "panX": 0, "panY": 0, "snap": true, "zoom": 1}}, "events": {"clock.time": {"category": "时钟", "schema": ["mode", "now", "tick", "ts"], "version": 1}, "demo.delta": {"category": "脉冲", "schema": ["op", "id", "record"], "version": 1}, "demo.mapped": {"category": "脉冲", "schema": ["n", "subject"], "version": 1}, "pool.command": {"category": "池", "schema": ["op", "id", "score", "price", "record"], "version": 1}, "pool.snapshot": {"category": "池", "schema": ["entities", "counts"], "version": 1}}, "name": "统一体脉冲链 v4", "streams": [{"buffer": "Bounded", "capacity": 64, "key": "subject", "name": "timer.ticks", "order": "FIFO", "schema": ["timer.tick", "clock_tick"], "semantics": "Snapshot"}, {"buffer": "Bounded", "capacity": 64, "key": "subject", "name": "clock.time", "order": "FIFO", "schema": ["clock.time"], "semantics": "Snapshot"}, {"buffer": "Bounded", "capacity": 64, "key": "subject", "name": "pulse.mapped", "order": "FIFO", "schema": ["demo.mapped"], "semantics": "Snapshot"}, {"buffer": "Bounded", "capacity": 64, "key": "subject", "name": "pulse.delta", "order": "FIFO", "schema": ["demo.delta"], "semantics": "Delta"}, {"buffer": "Bounded", "capacity": 64, "key": "subject", "name": "pool.command", "order": "FIFO", "schema": ["pool.command"], "semantics": "Command"}, {"buffer": "Bounded", "capacity": 32, "key": "subject", "name": "pool.snapshot", "order": "FIFO", "schema": ["pool.snapshot"], "semantics": "Snapshot"}, {"buffer": "Bounded", "capacity": 64, "key": "subject", "name": "pool.delta", "order": "FIFO", "schema": ["pool.delta"], "semantics": "Delta"}, {"buffer": "Bounded", "capacity": 32, "key": "subject", "name": "pool.sorted", "order": "FIFO", "schema": ["pool.sorted"], "semantics": "Snapshot"}, {"buffer": "Bounded", "capacity": 32, "key": "subject", "name": "pool.alert", "order": "FIFO", "schema": ["pool.alert"], "semantics": "Snapshot"}, {"buffer": "Bounded", "capacity": 32, "key": "subject", "name": "ctl", "order": "FIFO", "schema": ["ctrl.timer.register", "ctrl.graph.switch"], "semantics": "Command"}, {"buffer": "Bounded", "capacity": 64, "key": "subject", "name": "ui.command", "order": "FIFO", "schema": ["view.layout", "view.deck", "view.reset"], "semantics": "Command"}, {"buffer": "Bounded", "capacity": 64, "key": "subject", "name": "ui.changed", "order": "FIFO", "schema": ["view.changed"], "semantics": "Delta"}], "version": "v1"}'
)

NAME = "统一体脉冲链 v4"


def _find_root():
    """定位系统根（含 run.py 与 engine/）；脚本可放根目录或其子目录，运行目录兜底。"""
    here = Path(__file__).resolve()
    for cand in (here.parent, *here.parents, Path.cwd()):
        if (cand / "run.py").is_file() and (cand / "engine").is_dir():
            return cand
    sys.stderr.write("未找到统一体系统根目录：请把本脚本放进系统根目录内运行\n")
    raise SystemExit(2)


def main():
    parser = argparse.ArgumentParser(description="无 UI 单文件运行（v4.0 §5 双目标编译）")
    parser.add_argument("--iterations", type=int, default=10, help="引擎迭代帧数（默认 10）")
    parser.add_argument("--interval", type=float, default=0.05, help="帧间睡眠秒（默认 0.05）")
    args = parser.parse_args()
    root = _find_root()
    sys.path.insert(0, str(root))
    from run import System  # 同一定义管线：compile_graph → 引擎装配（引擎零改动）

    system = System(dsl=DSL, interval=max(0.02, args.interval))
    frames = max(1, args.iterations)
    for _ in range(frames):
        system.pump()
        if args.interval > 0:
            time.sleep(args.interval)
    print(json.dumps({
        "ok": True,
        "name": NAME,
        "iterations": frames,
        "bodies": len(system.engine.body_table),
        "streams": len(system.compiled.streams),
    }, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

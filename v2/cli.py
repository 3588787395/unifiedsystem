"""统一体系统 v2 · 驾驶舱（唯一配置写入口，也是唯一启动入口）。

    python v2/cli.py apply      # 配置 → 阵法 → 色身 → 生成（哈希）→ 打印证据
    python v2/cli.py check      # 只跑阵法 + 色身
    python v2/cli.py render     # 打印渲染帧摘要（不启动终端）
    python v2/cli.py run        # 启动引擎 + 显示终端（浏览器打开 URL 看画布）
    python v2/cli.py verify     # R12 重生成哈希一致性
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT.parent) not in sys.path:
    sys.path.insert(0, str(ROOT.parent))

from v2 import pipeline  # noqa: E402
from v2.meta.config_loader import declared_streams, load_config  # noqa: E402
from v2.meta.resolver import Resolver  # noqa: E402
from v2.resources.loader import ResourceLoader  # noqa: E402
from v2.runtime.spawn import spawn  # noqa: E402
from v2.meta.assemble import assemble  # noqa: E402

CONFIG_DIR = ROOT / "config"
ARTIFACT_DIR = ROOT / "artifacts"


def _load() -> dict:
    return load_config(CONFIG_DIR)


def _definitions(config: dict, runtime: dict) -> dict:
    loader = ResourceLoader({"meta": runtime["meta"], "terminal": runtime["terminal"]})
    loader.bind_params({b["fn"]: dict(b.get("params") or {}) for b in config.get("bodies", []) if b.get("fn")})
    resolver = Resolver(loader)
    return {body["id"]: assemble(body, resolver) for body in config.get("bodies", [])}


def cmd_check(_args: argparse.Namespace) -> int:
    config = _load()
    result = pipeline.check(config, declared_streams(config), use_current_time=True)
    print(json.dumps({"ok": result["ok"], "rules": result["formation"]["rules"], "forms": result["formation"]["forms"], "problems": result["formation"]["problems"] + result["body_form_problems"]}, ensure_ascii=False, indent=2))
    return 0 if result["ok"] else 1


def cmd_apply(_args: argparse.Namespace) -> int:
    """填表 → 查 R1–R16 → 生成（带哈希）。R12 只在“已存在产物”时生效：首次生成确立基线。"""
    config = _load()
    runtime = spawn()
    definitions = _definitions(config, {"meta": runtime["meta"], "terminal": runtime["terminal"]})
    # R12：已存在的产物必须与重生成一致；不存在的产物是“首次生成”，不构成手改
    tampered = [m for m in pipeline.verify_artifacts(config, definitions, ARTIFACT_DIR) if (ARTIFACT_DIR / f"{m}.generated.txt").exists()]
    # R4 的 end_time 必须对照真实当前时间；测试里用可控 now 以保证确定性
    result = pipeline.check(config, declared_streams(config), hashes_only=tampered, use_current_time=True)
    if not result["ok"]:
        print(json.dumps({"ok": False, "rules": result["formation"]["rules"], "problems": result["formation"]["problems"] + result["body_form_problems"]}, ensure_ascii=False, indent=2))
        return 1
    artifacts = pipeline.generate(config, definitions, ARTIFACT_DIR)
    print(json.dumps({"ok": True, "config_digest": pipeline.config_digest(config), "artifacts": artifacts, "forms": result["formation"]["forms"]}, ensure_ascii=False, indent=2))
    return 0


def cmd_verify(_args: argparse.Namespace) -> int:
    config = _load()
    runtime = spawn()
    definitions = _definitions(config, {"meta": runtime["meta"], "terminal": runtime["terminal"]})
    mismatches = pipeline.verify_artifacts(config, definitions, ARTIFACT_DIR)
    print(json.dumps({"ok": not mismatches, "mismatches": mismatches}, ensure_ascii=False))
    return 0 if not mismatches else 1


def cmd_render(_args: argparse.Namespace) -> int:
    config = _load()
    runtime = spawn()
    engine = runtime["engine"]
    meta = runtime["meta"]
    config_event = engine._envelope("Command", "ConfigChange", "meta.self", config, 0.0)
    engine.publish("meta.config.changes", config_event)
    engine.run(1)
    frames = engine.render_frames()
    print(json.dumps({"frames": len(frames), "last_ops": len(frames[-1]["ops"]) if frames else 0, "primitives": frames[-1]["primitives"] if frames else 0}, ensure_ascii=False))
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    from v2.terminal.server import TerminalServer

    config = _load()
    runtime = spawn(clock=time.time)
    engine = runtime["engine"]
    meta = runtime["meta"]
    sink = runtime["sink"]

    # 六件事证据（当前阶段已归档）必须在启动时进入元统一体，否则卡片无法如实显示绿/红
    for stage in ("stage1", "stage0"):
        evidence_path = ROOT / "evidence" / stage / "evidence.json"
        if evidence_path.exists():
            report = json.loads(evidence_path.read_text(encoding="utf-8"))
            meta.state["证据"] = {bid: item for bid, item in report.get("bodies", {}).items()}
            break

    server = TerminalServer(sink, port=args.port).start()
    sink.bind_source(meta)  # 界面查询（详情/协议表）的数据源是元统一体，终端只转发
    print(f"显示终端: {server.url()}  (页面 :{args.port} / WebSocket :{server.ws_port})", flush=True)
    engine.publish("meta.config.changes", engine._envelope("Command", "ConfigChange", "meta.self", config, time.time()))
    tick = 0
    try:
        while True:
            engine.tick()
            engine.deliver()
            tick += 1
            if tick % 10 == 0:
                # 运行时样本回到元统一体：in/out 计数来自引擎，不是画布猜的
                sample = {"counters": engine.counters, "timer": engine.timer.stats(), "graph_version": engine.graph_version}
                engine.publish("engine.runtime", engine._envelope("State", "RuntimeSample", "engine", sample, time.time()))
                # 统一体观测样本（V10 详情：state 快照 / 最近事件 / 异常）——来自真实运行对象
                # 走 engine.runtime（元统一体已订阅的运行期通道），不发到渲染帧流
                for bid, instance in engine.bodies.items():
                    state = getattr(instance, "state", {}) or {}
                    recent = [str(k) for k in list(state)[:3]] if isinstance(state, dict) else []
                    engine.publish(
                        "engine.runtime",
                        engine._envelope(
                            "State",
                            "BodyObservation",
                            "engine",
                            {
                                "body_id": bid,
                                "snapshot": json.dumps(state, ensure_ascii=False, sort_keys=True)[:180] if state else None,
                                "events": recent,
                                # U6：真实异常源（v17.0 §4.3 异常标红规则）
                                "anomaly": _anomaly_of(bid, instance, engine, started=tick > 60),
                            },
                            time.time(),
                        ),
                    )
            time.sleep(0.05)
    except KeyboardInterrupt:
        server.stop()
        return 0


def _anomaly_of(body_id: str, instance: Any, engine: Any, started: bool = True) -> str | None:
    """运行期异常判据（v17.0 §4.3 异常标红规则）——基于真实引擎计数，不造假。

    规则：
      1. 有输入无输出：in > 0 且 out == 0 且该体声明了 produce
      2. 流断开：该体 produce 的流没有任何订阅者
      3. 有订阅无输入：仅在系统已跑起来（started=True 且已过足够 tick）才判，
         否则启动瞬间所有下游都会误报
    返回中文原因；无异常返回 None。
    """
    counters = engine.counters.get(body_id) or {}
    definition = getattr(instance, "definition", {}) or {}
    produce = ((definition.get("produce") or {}).get("streams")) or []
    subscribe = ((definition.get("subscribe") or {}).get("streams")) or []
    inn, out = counters.get("in", 0), counters.get("out", 0)

    if produce:
        unsubscribed = [s["stream"] for s in produce if not engine.bus.subscribers(s["stream"])]
        if unsubscribed:
            return f"流断开（无订阅者: {', '.join(unsubscribed)}）"
    if produce and inn > 0 and out == 0:
        return f"有输入无输出（in={inn}, out=0）"
    if subscribe and started and inn == 0:
        return "有订阅无输入（上游未投递）"
    return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="v2", description="统一体系统 v2 驾驶舱")
    sub = parser.add_subparsers(dest="cmd", required=True)
    for name, fn in (("check", cmd_check), ("apply", cmd_apply), ("verify", cmd_verify), ("render", cmd_render), ("run", cmd_run)):
        p = sub.add_parser(name)
        if name == "run":
            p.add_argument("--port", type=int, default=8787)
        p.set_defaults(fn=fn)
    args = parser.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    raise SystemExit(main())

"""统一体系统 v2 · 驾驶舱（唯一配置写入口，也是唯一启动入口）。

    python v2/cli.py apply      # 配置 → 阵法 → 色身 → 生成（哈希）→ 打印证据
    python v2/cli.py check      # 只跑阵法 + 色身
    python v2/cli.py render     # 打印渲染帧摘要（不启动终端）
    python v2/cli.py run        # 启动引擎 + 显示终端（浏览器打开 URL 看画布）
    python v2/cli.py verify     # R12 重生成哈希一致性
"""
from __future__ import annotations

import argparse
import ast
import json
import sys
import threading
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

# ---------------------------------------------------------------- v17.0 §4.3 异常标红规则
# 文档六条（L190–204）逐条编号。键名进画布与详情面板，人看到的就是文档里的那条规则。
RULE_NAMES: dict[int, str] = {
    1: "有输入无输出",
    2: "定时空转",
    3: "流断开",
    4: "state 未初始化",
    5: "测试失败",
    6: "定时延迟",
}
# 文档「严重度」列：错误 → 红框；警告 → 黄框
ERROR_RULES: tuple[str, ...] = tuple(f"R{i}-{RULE_NAMES[i]}" for i in (1, 3, 4, 5))
WARN_RULES: tuple[str, ...] = tuple(f"R{i}-{RULE_NAMES[i]}" for i in (2, 6))
SEVERITY_ERROR, SEVERITY_WARN = "错误", "警告"
IN_NO_OUT_HOLD = 3.0  # 判据 1 的「持续 3s」，来自文档原文
# 判据 2/6 是警告，文档没给时长；用同一条 3s 防抖动口径，避免采样瞬间抖动就挂黄框。
TIMER_IDLE_HOLD = 3.0
TIMER_LATE_HOLD = 3.0


def _load(config_dir: Path | None = None) -> dict:
    return load_config(config_dir or CONFIG_DIR)


def _definitions(config: dict, runtime: dict) -> dict:
    loader = ResourceLoader({"meta": runtime["meta"], "terminal": runtime["terminal"]})
    loader.bind_params({b["fn"]: dict(b.get("params") or {}) for b in config.get("bodies", []) if b.get("fn")})
    resolver = Resolver(loader)
    return {body["id"]: assemble(body, resolver) for body in config.get("bodies", [])}


def _operator_layer_check(config: dict, operators_path: Path | None = None) -> dict:
    """Validate the operator module and every configured factory reference."""
    operators_path = operators_path or ROOT / "resources" / "operators.py"
    try:
        source = operators_path.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(operators_path))
    except (OSError, SyntaxError, UnicodeError) as exc:
        return {"ok": False, "errors": [f"算子模块无法读取或解析: {exc}"], "checked": 0}

    top_level_functions = {node.name for node in tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}
    if "factory" not in top_level_functions:
        return {"ok": False, "errors": ["算子模块缺少 factory 入口"], "checked": 0}

    try:
        from v2.resources import operators
    except Exception as exc:
        return {"ok": False, "errors": [f"算子模块导入失败: {type(exc).__name__}: {exc}"], "checked": 0}

    errors: list[str] = []
    checked = 0
    stack = list(config.get("bodies", []))
    while stack:
        node = stack.pop()
        if isinstance(node, list):
            stack.extend(node)
            continue
        if not isinstance(node, dict):
            continue
        stack.extend(node.get("children") or [])
        ref = node.get("fn")
        if not isinstance(ref, str) or not ref or ref == "fn" or ref in ("meta.generator", "terminal.display"):
            continue
        checked += 1
        if node.get("behavior") is not None:
            from v2.workbench import validate_behavior

            errors.extend(f"{node.get('id', '<unknown>')}: {e}" for e in validate_behavior(node))
            continue
        try:
            implementation = operators.factory(ref, dict(node.get("params") or {}))
            if not callable(implementation):
                errors.append(f"{node.get('id', '<unknown>')}: {ref} 未返回可调用实现")
        except Exception as exc:
            errors.append(f"{node.get('id', '<unknown>')}: {ref}: {type(exc).__name__}: {exc}")

    return {"ok": not errors, "errors": errors, "checked": checked}


def cmd_check(_args: argparse.Namespace) -> int:
    config = _load()
    result = pipeline.check(config, declared_streams(config), use_current_time=True)
    operator_layer = _operator_layer_check(config)
    ok = result["ok"] and operator_layer["ok"]
    print(json.dumps({"ok": ok, "rules": result["formation"]["rules"], "forms": result["formation"]["forms"], "problems": result["formation"]["problems"] + result["body_form_problems"], "operator_layer": operator_layer}, ensure_ascii=False, indent=2))
    return 0 if ok else 1


def cmd_apply(_args: argparse.Namespace) -> int:
    """填表 → 查 R1–R16 → 生成（带哈希）。R12 只在“已存在产物”时生效：首次生成确立基线。"""
    config = _load()
    runtime = spawn()
    definitions = _definitions(config, {"meta": runtime["meta"], "terminal": runtime["terminal"]})
    # R12：已存在的产物必须与重生成一致；不存在的产物是“首次生成”，不构成手改
    tampered = [m for m in pipeline.verify_artifacts(config, definitions, ARTIFACT_DIR, meta=runtime["meta"], include_code=False) if (ARTIFACT_DIR / f"{m}.generated.txt").exists()]
    # R4 的 end_time 必须对照真实当前时间；测试里用可控 now 以保证确定性
    result = pipeline.check(config, declared_streams(config), hashes_only=tampered, use_current_time=True)
    if not result["ok"]:
        print(json.dumps({"ok": False, "rules": result["formation"]["rules"], "problems": result["formation"]["problems"] + result["body_form_problems"]}, ensure_ascii=False, indent=2))
        return 1
    artifacts = pipeline.generate(config, definitions, ARTIFACT_DIR, meta=runtime["meta"])
    print(json.dumps({"ok": True, "config_digest": pipeline.config_digest(config), "artifacts": artifacts, "forms": result["formation"]["forms"]}, ensure_ascii=False, indent=2))
    return 0


def cmd_verify(_args: argparse.Namespace) -> int:
    config = _load()
    runtime = spawn()
    definitions = _definitions(config, {"meta": runtime["meta"], "terminal": runtime["terminal"]})
    mismatches = pipeline.verify_artifacts(config, definitions, ARTIFACT_DIR, meta=runtime["meta"])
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


def _host_wait_plan(engine: Any, now: float, active: bool, next_sample: float, pending_dirty: bool) -> dict[str, Any]:
    """事件驱动宿主等待计划：仅在队列/定时器/热应用/实时采样确有工作时运行，空闲睡到最近截止。"""
    queued = any(len(s.buffer) > 0 for s in engine.bus.streams.values())
    due = engine.timer.earliest() <= now
    do_sample = bool(active and next_sample > 0 and now >= next_sample)
    deadline = engine.timer.earliest()
    if active and next_sample > 0:
        deadline = min(deadline, next_sample)
    return {"has_work": bool(pending_dirty or queued or due), "queued": queued, "due": due,
            "do_sample": do_sample, "deadline": deadline, "delay": deadline - now}


def cmd_run(args: argparse.Namespace) -> int:
    from v2.terminal.server import TerminalServer

    config_dir = Path(getattr(args, "config_dir", None) or CONFIG_DIR)
    artifact_dir = Path(getattr(args, "artifacts_dir", None) or ARTIFACT_DIR)
    config = _load(config_dir)
    runtime = spawn(clock=time.time, config_dir=config_dir, artifacts_dir=artifact_dir)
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
    local_evidence = config_dir.parent / "evidence.json"
    if local_evidence.exists():
        report = json.loads(local_evidence.read_text(encoding="utf-8"))
        meta.state.setdefault("证据", {}).update({bid: item for bid, item in report.get("bodies", {}).items()})

    from v2.workbench import Workbench, hot_sync

    workbench = Workbench(config_dir, artifact_dir, meta=meta, runtime=runtime)
    pending_apply: list[bool] = []
    pending_visual: list[bool] = []
    wake = threading.Event()

    def _wake_apply() -> None:
        pending_apply.append(True)
        wake.set()

    def _wake_visual() -> None:
        pending_visual.append(True)
        wake.set()

    server = TerminalServer(sink, port=args.port, workbench=workbench,
                            on_apply=_wake_apply,
                            on_reject=_wake_visual,
                            on_wake=wake.set,
                            terminal=runtime.get("terminal")).start()
    sink.bind_source(meta)  # 界面查询（详情/协议表）的数据源是元统一体，终端只转发
    print(f"显示终端: {server.url()}  (页面 :{args.port} / WebSocket :{server.ws_port})", flush=True)
    engine.publish("meta.config.changes", engine._envelope("Command", "ConfigChange", "meta.self", config, time.time()))
    tick = 0
    watch: dict[str, dict[str, Any]] = {}  # 每体的跨采样计时（判据 1 的 3s、判据 6 的超期）
    next_sample = 0.0
    try:
        while True:
            wake.clear()
            pending_dirty = bool(pending_visual or pending_apply)
            if pending_visual:
                # 仅被拦配置变化：无需重载引擎，直接让元统一体按当前配置/被拦态重算并推送帧
                pending_visual.clear()
                try:
                    engine.publish("meta.config.changes", engine._envelope("Command", "ConfigChange", "meta.self", runtime["config"], time.time()))
                except Exception as exc:
                    print(f"可视化同步失败: {type(exc).__name__}: {exc}", flush=True)
            if pending_apply:
                pending_apply.clear()
                try:
                    applied = hot_sync(runtime)
                    engine.publish("meta.config.changes", engine._envelope("Command", "ConfigChange", "meta.self", runtime["config"], time.time()))
                    print(f"配置热应用: {applied}", flush=True)
                except Exception as exc:
                    print(f"配置热应用失败: {type(exc).__name__}: {exc}", flush=True)
            now = engine.clock()
            has_clients = bool(getattr(sink, "clients", None))
            active = has_clients or server.activity_age() < 5.0
            if active and next_sample <= 0:
                next_sample = now + 0.5
            plan = _host_wait_plan(engine, now, active, next_sample, pending_dirty)
            do_sample = plan["do_sample"]
            if do_sample:
                next_sample = now + 0.5
            has_work = plan["has_work"]
            if has_work:
                engine.step()
                tick += 1
            if do_sample:
                now = engine.clock()
                # 运行时样本回到元统一体：in/out 计数来自引擎，不是画布猜的
                _cfg = runtime.get("config") or {}
                _ports = [{"name": s.get("name"), "family": s.get("portFamily") or s.get("port_family"), "direction": s.get("direction"),
                           "role": s.get("topologyRole"), "backpressure": s.get("backpressure")}
                          for s in (_cfg.get("streams") or []) if isinstance(s, dict)]
                _refs = []
                for _b in (_cfg.get("bodies") or []):
                    if isinstance(_b, dict):
                        for _k in ("subscribe", "produce"):
                            for _p in (_b.get(_k) or []):
                                if isinstance(_p, dict): _refs.append({"body": _b.get("id"), "kind": _k, "stream": _p.get("stream")})
                from v2.seal.port_linter import lint_ports
                from v2.runtime.observation_window import observation_window
                _pl = lint_ports(_cfg)
                _ops = list(engine.op_trace)[-20:]
                _evs = list(engine.event_trace)[-40:]
                def _brief(st):
                    if not isinstance(st, dict):
                        return st
                    try:
                        if len(json.dumps(st, ensure_ascii=False, default=str)) <= 1500:
                            return st
                    except Exception:
                        pass
                    return {"_truncated": True, "keys": list(st)[:12]}
                def _slot_values(st):
                    if not isinstance(st, dict):
                        return {}
                    if any(x in st for x in ("L", "E", "C", "B", "S", "V")):
                        return {k: _brief(st.get(k, {})) for k in ("L", "E", "C", "B", "S", "V")}
                    return {"L": _brief(st)}
                from v2.runtime.observation_window import engine_overview, timer_stats
                sample = {"now": now, "observation": observation_window(engine), "counters": engine.counters, "timer": timer_stats(engine), "graph_version": engine.graph_version,
                          "engine": engine_overview(engine),
                          "op_trace": _ops, "event_trace": _evs,
                          "port_errors": _pl.get("problems") or [], "ports": _ports, "port_refs": _refs,
                          "fn_trace": [{"body": x.get("body"), "fn_calls": 1, "elapsed_ms": x.get("elapsed_ms"), "in_kind": x.get("kind"), "out_kinds": [o.get("kind") for o in x.get("outputs") or []]} for x in _ops],
                          "states": {bid: {"slots": ["L", "E", "C", "B", "S", "V"],
                                           "slot_values": _slot_values(getattr(inst, "state", None)),
                                           "snapshot_bytes": len(inst.snapshot_bytes()) if hasattr(inst, "snapshot_bytes") else 0,
                                           "state": _brief(getattr(inst, "state", None))} for bid, inst in engine.bodies.items()}}
                engine.publish("engine.runtime", engine._envelope("State", "RuntimeSample", "engine", sample, now))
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
                                # U10/U11/U12：真实异常源，逐条对齐 v17.0 §4.3 六条规则 + 严重度
                                "anomaly": _anomaly_of(bid, instance, engine, now, watch.setdefault(bid, {})),
                            },
                            now,
                        ),
                    )
            if not (has_work or do_sample):
                delay = plan["delay"] if plan["deadline"] == engine.timer.earliest() else min(plan["deadline"], engine.timer.earliest()) - engine.clock()
                if delay > 0:
                    wake.wait(delay)
                else:
                    wake.wait(0.001)
    except KeyboardInterrupt:
        server.stop()
        return 0


def _anomaly_of(body_id: str, instance: Any, engine: Any, now: float, watch: dict[str, Any]) -> dict[str, Any] | None:
    """运行期异常判据 —— 逐条对照 v17.0 §4.3 异常标红规则（L190–204 原文六条）。

    文档规则表（条件 / 严重度 / 显示）：
      1 输入>0 且 输出=0 **持续 3s**  错误  红框「有输入无输出」
      2 定时在跑 但 输入=0            警告  黄框「定时空转」
      3 **输出>0** 但 下游无输入       错误  连线标红「流断开」
      4 state 快照缺失                错误  红框「state 未初始化」
      5 测试失败                      错误  测试点变红
      6 定时倒计时超期                警告  黄框「定时延迟」

    数据全部取自真实运行对象（engine.counters / engine.bus / engine.timer /
    engine.deliveries / body.state / 六件事证据），不造任何值。

    `watch` 是跨采样保留的计时器（判据 1 的 3s、判据 6 的超期起点），
    由调用方在同一进程内传递；本函数只读引擎、只写 `watch`。
    返回带 severity 的结构，或 None（无异常）。
    """
    counters = engine.counters.get(body_id) or {}
    definition = getattr(instance, "definition", {}) or {}
    produce = ((definition.get("produce") or {}).get("streams")) or []
    subscribe = ((definition.get("subscribe") or {}).get("streams")) or []
    inn, out = int(counters.get("in", 0)), int(counters.get("out", 0))
    rules = {_rule_name(i): False for i in range(1, 7)}
    detail = ""

    # ---- 判据 1：有输入无输出，持续 3s（时间维度，不是「此刻 out==0」）
    # 只对**能力形态**做此判断：文档条件的前提是「输入 > 0」。
    # 纯汇（F08，subscribe 只有、produce 为空）没有输出能力，out=0 是它的定义，
    # 不是故障——否则系统里每一个终端/落盘汇都会挂一条永久假红点（同 U11 的那类稀释）。
    # 输入=0 的汇由判据 2（定时空转）覆盖；它的上游没产出时，红点在**上游**，不在汇上。
    if produce and inn > 0 and out == 0:
        watch.setdefault("in_no_out_since", now)
        held = now - float(watch["in_no_out_since"])
        if held >= IN_NO_OUT_HOLD:
            rules[_rule_name(1)] = True
            detail = f"in={inn}, out=0，已持续 {held:.1f}s（阈值 3s）"
    else:
        watch.pop("in_no_out_since", None)

    # ---- 判据 3：输出 > 0 但下游无输入（先有输出才可能断流；从未产出过的流不报）
    dead: list[str] = []
    if out > 0:
        dead = [s["stream"] for s in produce if not engine.bus.subscribers(s["stream"])]
        if dead:
            rules[_rule_name(3)] = True
            detail = detail or f"已输出 {out} 条，但无订阅者: {', '.join(dead)}"

    # ---- 判据 4：state 快照缺失（配了 state，运行期却没有 state）
    if definition.get("state"):
        live = getattr(instance, "state", None)
        if not isinstance(live, dict) or not live:
            rules[_rule_name(4)] = True
            detail = detail or "配了 state，但运行期 state 为空"

    # ---- 判据 5：测试失败（六件事证据里的 C3，取真实证据，不在这里跑测试）
    six = ((_evidence(engine).get(body_id) or {}).get("six")) or {}
    if six and six.get("C3_测试通过") is False:
        rules[_rule_name(5)] = True
        detail = detail or "六件事 C3 测试未过"

    # ---- 判据 2 / 6：定时（两个严重度都是「警告」）
    #   2 定时在跑 但 输入=0            → 定时空转
    #   6 定时倒计时超期（该触发没触发） → 定时延迟
    # 「在跑」= 引擎定时器堆里确实有它；「超期」= 堆里那次触发时刻已过 now（真实的定时器堆，
    # 不是从 interval 反推的截止时间）。
    specs = ((definition.get("timer") or {}).get("specs")) or []
    heap = engine.timer.stats()["running"]  # [(体, 定时, 下次触发时刻)]：真实定时器堆，非反推
    mine = [s["kind"] for s in specs if any(bid == body_id and kind == s["kind"] for bid, kind, _ in heap)]
    if mine and inn == 0:
        watch.setdefault("timer_idle_since", now)
        held_idle = now - float(watch["timer_idle_since"])
        if held_idle >= TIMER_IDLE_HOLD:
            rules[_rule_name(2)] = True
            detail = detail or f"定时在跑（{', '.join(mine)}）但输入=0，已持续 {held_idle:.1f}s"
    else:
        watch.pop("timer_idle_since", None)

    late = [kind for bid, kind, due in heap if bid == body_id and due < now]
    if late:
        watch.setdefault("timer_late_since", now)
        held_late = now - float(watch["timer_late_since"])
        if held_late >= TIMER_LATE_HOLD:
            rules[_rule_name(6)] = True
            detail = detail or f"定时倒计时超期未触发（{', '.join(late)}），已持续 {held_late:.1f}s"
    else:
        watch.pop("timer_late_since", None)

    if not any(rules.values()):
        return None
    return {
        "severity": SEVERITY_ERROR if any(rules[k] for k in ERROR_RULES) else SEVERITY_WARN,
        "rules": rules,
        "message": detail or "异常",
        "streams": dead,  # 判据 3 的断流清单 → 画布据此把对应连线标红
        "in": inn,
        "out": out,
        "since": watch.get("in_no_out_since"),
        "now": now,
        "hint": _hint(rules),
    }


def _rule_name(index: int) -> str:
    return f"R{index}-{RULE_NAMES[index]}"


def _evidence(engine: Any) -> dict[str, Any]:
    """六件事证据来源：引擎里的元统一体 state（运行期真值），没有则空。"""
    meta = engine.bodies.get("meta.self")
    state = getattr(meta, "state", None)
    return (state or {}).get("证据") or {} if isinstance(state, dict) else {}


def _hint(rules: dict[str, bool]) -> str:
    """「建议检查什么」（v18.0 §6.2 点开异常红框第五项）。"""
    hints = []
    if rules[_rule_name(1)]:
        hints.append("查 fn 是否被短路、produce 是否漏写、参数窗口是否永远凑不满")
    if rules[_rule_name(3)]:
        hints.append("查该流有没有下游订阅者；没有就删掉这条 produce 或补一个消费体")
    if rules[_rule_name(2)]:
        hints.append("查 fn 是否忽略了自己的 TimerEvent（激活 ≠ 计算）")
    if rules[_rule_name(4)]:
        hints.append("查 fn 是否从未写入 state，或快照槽是否注册")
    if rules[_rule_name(5)]:
        hints.append("查六件事 C3 的测试统一体输出")
    if rules[_rule_name(6)]:
        hints.append("查事件循环是否被长任务卡住、定时器是否被重复续订")
    return "；".join(hints)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="v2", description="统一体系统 v2 驾驶舱")
    sub = parser.add_subparsers(dest="cmd", required=True)
    for name, fn in (("check", cmd_check), ("apply", cmd_apply), ("verify", cmd_verify), ("render", cmd_render), ("run", cmd_run)):
        p = sub.add_parser(name)
        if name == "run":
            p.add_argument("--port", type=int, default=8787)
            p.add_argument("--config-dir", default=None)
            p.add_argument("--artifacts-dir", default=None)
        p.set_defaults(fn=fn)
    for name in ("config-list", "config-put", "config-delete", "config-test", "config-apply", "config-publish"):
        p = sub.add_parser(name)
        if name in ("config-put", "config-test"):
            p.add_argument("--file", default=None)
        if name in ("config-delete", "config-publish"):
            p.add_argument("--id", required=True)
        if name == "config-publish":
            p.add_argument("--reason", default="publish")
            p.add_argument("--approval", action="append", default=[])
            p.add_argument("--release-type", default="candidate")
        p.add_argument("--config-dir", default=None)
        p.add_argument("--artifacts-dir", default=None)
        p.set_defaults(_wb_cmd=name)
    args = parser.parse_args(argv)
    if getattr(args, "_wb_cmd", None):
        args.cmd = args._wb_cmd
        from v2.workbench import cli_main as wb_main
        return wb_main(args)
    return args.fn(args)


if __name__ == "__main__":
    raise SystemExit(main())

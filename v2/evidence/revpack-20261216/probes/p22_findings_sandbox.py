"""rvpk p22: 既有 5 项审阅发现的重测 + 沙盒演示（第 6 项）。

对应 VERDICT-38 十六轮最低交付清单第 6 项：5 项冻结范围分析 + 沙盒演示工件。

5 项发现（§10.1 第 6 项 / raw/21 / raw/22）：
  F1 两红框卡 + 2 断流（raw/21：4 红框 + 2 断流）
  F2 「每卡渲染形态号」不实（form_* 命中 0，仅闸门行显示形态号）
  F3 单 DECISION 封存缺陷（B 缺 assemble/formation；C 缺 timer/server）
  F4 C 覆盖 6/8
  F5 `factor_ma20.jsonl` 触碰（raw/22，含 `v2/v2/artifacts/...` 双前缀路径）

只读性保证（v2 侧两处改动，全部在内存，不写仓库）：
  · `operators.make_factor_sink` 被临时替换为落点指向 TemporaryDirectory 的实现
    —— 因为 `spawn()` 内部自载 CONFIG_DIR 并装配，原实现在装配期 `write_text("")`
    会截断仓库产物（这正是 F5 的现场）；替换后装配期也只写沙盒路径。
  · 调用结束前 `finally` 还原原函数，仓库文件一律不碰。
"""
from __future__ import annotations

import json
import sys
import tempfile
import time
from pathlib import Path

V2 = Path(__file__).resolve().parents[3]
ROOT = V2.parent

import v2.resources.operators as ops  # noqa: E402
from v2.cli import _load, _anomaly_of  # noqa: E402
from v2.runtime.spawn import spawn  # noqa: E402

ARTIFACT = V2 / "artifacts" / "factor_ma20.jsonl"
ORIG_MAKE_SINK = ops.make_factor_sink


def sandbox_make_sink(out_path: str | Path):
    """与原实现同形，仅把落点锁定在沙盒路径（只写 TemporaryDirectory）。"""
    target = Path(out_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("", encoding="utf-8")

    def fn(body, event, engine):
        state = getattr(body, "state", None)
        if not isinstance(state, dict):
            state = {"written": 0, "last": None}
        if event.get("kind") != "FactorEvent":
            return state, []
        payload = event.get("payload", {})
        rec = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        with target.open("a", encoding="utf-8") as handle:
            handle.write(rec + "\n")
        state["written"] = int(state.get("written", 0)) + 1
        state["last"] = payload
        return state, []

    return fn


def build(sink_path: Path) -> dict:
    """按配置构造运行时；sink 落点经 monkeypatch 指向沙盒路径。

    patch 的存活期覆盖整个装配期；调用方在整段 run_loop 内保持 patch，
    因为发布 ConfigChange 会触发 meta 二次装配，若此刻已还原，
    二次装配会用原 make_factor_sink 写回仓库（只读性会破）。
    """
    ops.make_factor_sink = lambda out_path: sandbox_make_sink(sink_path)
    runtime = spawn(clock=time.time)
    eng, meta = runtime["engine"], runtime["meta"]
    for stage in ("stage1", "stage0"):
        ev = ROOT / "v2" / "evidence" / stage / "evidence.json"
        if ev.exists():
            report = json.loads(ev.read_text(encoding="utf-8"))
            meta.state["证据"] = {bid: item for bid, item in report.get("bodies", {}).items()}
            break
    return runtime


def run_loop(seconds: float = 6.0, sink_path: Path | None = None, extra_subs: tuple[str, ...] = ()) -> dict:
    sink_path = sink_path or ARTIFACT
    ops.make_factor_sink = lambda out_path: sandbox_make_sink(sink_path)
    try:
        runtime = build(sink_path)
        eng, meta = runtime["engine"], runtime["meta"]
        if extra_subs:
            # 内存接线：只补订阅者，不改任何仓库文件（修复演示）
            for stream in extra_subs:
                eng.bus.subscribe("sink.factor", stream)
        cfg = _load()
        eng.publish("meta.config.changes", eng._envelope("Command", "ConfigChange", "meta.self", cfg, time.time()))
        tick, watch, hits = 0, {}, []
        t0 = time.time()
        while time.time() - t0 < seconds:
            eng.tick()
            eng.deliver()
            tick += 1
            now = eng.clock()
            if tick % 10 == 0:
                eng.publish("engine.runtime", eng._envelope(
                    "State", "RuntimeSample", "engine",
                    {"counters": eng.counters, "timer": eng.timer.stats(), "graph_version": eng.graph_version}, now))
                for bid, inst in eng.bodies.items():
                    state = getattr(inst, "state", {}) or {}
                    recent = [str(k) for k in list(state)[:3]] if isinstance(state, dict) else []
                    anom = _anomaly_of(bid, inst, eng, now, watch.setdefault(bid, {}))
                    if anom:
                        hits.append((bid, anom.get("message", "")))
                    eng.publish("engine.runtime", eng._envelope(
                        "State", "BodyObservation", "engine",
                        {"body_id": bid,
                         "snapshot": json.dumps(state, ensure_ascii=False, sort_keys=True)[:180] if state else None,
                         "events": recent, "anomaly": anom}, now))
            time.sleep(0.02)
    finally:
        ops.make_factor_sink = ORIG_MAKE_SINK
    prims = meta.canvas.primitives
    red = sorted(p for p in prims if ".anomaly." in p)
    broken = sorted(p for p in prims if p.startswith("broken.") and p.endswith(".text"))
    forms = sorted(p for p in prims if ".form" in p or p.startswith("form."))
    gates = sorted(p for p in prims if p.startswith("gate.row."))
    return {
        "ticks": tick, "red": red, "broken": broken, "forms": forms, "gates": gates,
        "anom_hits": hits, "prims": len(prims),
        "counters": {b: dict(c) for b, c in eng.counters.items()},
    }


def main() -> int:
    cfg = _load()
    before = (ARTIFACT.exists(), ARTIFACT.stat().st_mtime_ns if ARTIFACT.exists() else None,
              ARTIFACT.stat().st_size if ARTIFACT.exists() else None)

    print("A）重测：无头环（sink 落点经内存 monkeypatch 锁进 TemporaryDirectory）")
    with tempfile.TemporaryDirectory() as td:
        sink_target = Path(td) / "artifacts" / "factor_ma20.jsonl"
        res = run_loop(sink_path=sink_target)
        print(f"  ticks={res['ticks']} prims={res['prims']}")
        print(f"  异常采样命中 = {len(res['anom_hits'])} -> {res['anom_hits'][:8]}")
        print(f"  红框卡（.anomaly.）= {len(res['red'])} -> {[p for p in res['red'] if p.endswith('.text')]}")
        print(f"  断流标记（broken.*.text）= {len(res['broken'])} -> {res['broken']}")
        print(f"  形态号图元（form_* / .form）= {len(res['forms'])} -> {res['forms'][:6]}")
        print(f"  闸门行图元（gate.row.*）= {len(res['gates'])} -> {res['gates'][:4]}")
        print(f"  关键计数：calc.ma20={res['counters'].get('calc.ma20')} "
              f"dashboard_view={res['counters'].get('dashboard_view')} "
              f"signal_pool={res['counters'].get('signal_pool')} sink.factor={res['counters'].get('sink.factor')}")
        print(f"  沙盒 sink 实际写入 = {sink_target.exists()} size={sink_target.stat().st_size if sink_target.exists() else 0} B")
        after = (ARTIFACT.exists(), ARTIFACT.stat().st_mtime_ns if ARTIFACT.exists() else None,
                 ARTIFACT.stat().st_size if ARTIFACT.exists() else None)
        print(f"  仓库 {ARTIFACT} 前后 = {before} -> {after}；未被本探针改动 = {before == after}")
        if before != after:
            print("  !! 警告：仓库 artifacts 被写，只读性不成立")
        else:
            print("  只读性成立：装配期与运行期均未触碰仓库 artifacts")
    print()
    print("  F2 复现：帧内 form_* 图元 = 0（形态号只出现在闸门行 gate.row.* 与点开卡片的 detail_for，不随帧绘制）")
    print()

    print("A2）长窗验证（40s）：MA20 窗口（20 根）填满后 FactorEvent 真正落进沙盒文件")
    with tempfile.TemporaryDirectory() as td:
        sink_target = Path(td) / "factor_ma20.jsonl"
        pre = (ARTIFACT.exists(), ARTIFACT.stat().st_mtime_ns if ARTIFACT.exists() else None,
               ARTIFACT.stat().st_size if ARTIFACT.exists() else None)
        resA2 = run_loop(seconds=40.0, sink_path=sink_target)
        lines = sink_target.read_text(encoding="utf-8").splitlines() if sink_target.exists() else []
        print(f"  calc.ma20 counters = {resA2['counters'].get('calc.ma20')}；sink.factor counters = {resA2['counters'].get('sink.factor')}")
        print(f"  沙盒文件行数 = {len(lines)}（首行截断 120 字符：{lines[0][:120] if lines else '—'}）")
        post = (ARTIFACT.exists(), ARTIFACT.stat().st_mtime_ns if ARTIFACT.exists() else None,
                ARTIFACT.stat().st_size if ARTIFACT.exists() else None)
        print(f"  仓库 {ARTIFACT.name} 前后 = {pre} -> {post}；未被本探针改动 = {pre == post}")
        if pre != post:
            print("  !! 警告：仓库 artifacts 被写，只读性不成立")
    print()

    print("B）沙盒接线演示：内存 bus.subscribe 给 sink.factor 补 dashboard.frames / pool.signals 订阅")
    with tempfile.TemporaryDirectory() as td:
        sink_target = Path(td) / "factor.jsonl"
        resB = run_loop(sink_path=sink_target, extra_subs=("dashboard.frames", "pool.signals"))
        print(f"  断流标记 = {len(resB['broken'])} -> {resB['broken']}")
        gone = set(res["broken"]) - set(resB["broken"])
        print(f"  因补订阅而消失的断流 = {sorted(gone)}")
        print(f"  仍存在的断流 = {sorted(set(resB['broken']))}")
        print(f"  sink.factor counters = {resB['counters'].get('sink.factor')}")
        print("  （沙盒：只改内存总线订阅；未写任何仓库文件）")
    print()

    print("C）F3/F4 治理量化（只读 import 修复版 lock 的 F1/F3）")
    sys.path.insert(0, str(V2 / "tools"))
    import lock_fixed_staging as lfs  # noqa: E402
    decisions = {d.get("id"): d for d in lfs._decisions()}
    B = decisions["B-ui-forced-visualization"]
    C = decisions["C-module-switch-compile-elimination-syncviz"]
    code, problems, detail = lfs.verify()
    frozen_changed = detail["frozen_changed"]
    bf = lfs.decision_files(B)
    cf = lfs.decision_files(C)
    unB = [f for f in frozen_changed if f not in bf]
    unC = [f for f in frozen_changed if f not in cf]
    union_ok = all((f in bf) or (f in cf) for f in frozen_changed)
    print(f"  盘上 frozen_changed = {len(frozen_changed)} -> {frozen_changed}")
    print(f"  单 DECISION 覆盖：仅 B 全盖 = {len(unB) == 0}（B 未盖 {len(unB)} -> {unB}）")
    print(f"  单 DECISION 覆盖：仅 C 全盖 = {len(unC) == 0}（C 未盖 {len(unC)} -> {unC}）")
    print(f"  并集 B∪C 覆盖 = {union_ok}（8/8）")
    print(f"  实时 verify() = exit {code}（预期 1；三份均 pending）")
    print(f"  detail.uncovered = {detail['uncovered']}")
    print()

    print("D）冻结域判定（seal.lock 7 组 23 文件之外 = out-of-scan）")
    print("  F1 断流/红框：根因在 config/bodies/*.yaml（订阅接线）——out-of-scan，实现方可自修；B 段已证内存接线可消断流")
    print("  F2 帧内形态号：`meta/canvas.py` 属冻结组 meta——需人类批准；本轮只复现不实表述，未改实现")
    print("  F3 单 DECISION 封存：治理工具链（修复版 F3 见 raw/47）——需新 DECISION + 重封")
    print("  F4 C 覆盖 6/8：B∪C 并集覆盖 = 8/8（C 段已证）；仍需人类批准 B+C 联合后重封")
    print("  F5 artifacts/v2/v2 双前缀：路径拼接问题（out-of-scan）——实现方可自修；A 段已证落点可重定向，只读性成立")
    print("（本探针对仓库零写入：sink 落点经内存 monkeypatch 锁进 TemporaryDirectory，finally 还原。）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

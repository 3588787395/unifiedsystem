"""阶段 2 可视化审核包运行器：真实 runtime/engine/meta/terminal。
仅把 stage1 evidence.json 中重命名前的两个键映射到 ST2 指定名
(src.bars→tick_source、calc.ma20→factor_calc)，让 14/14 六件事证据在画布如实显示。"""
from __future__ import annotations
import json, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from v2.cli import _load, _anomaly_of
from v2.runtime.spawn import spawn
from v2.terminal.server import TerminalServer

def main(port: int = 8791) -> int:
    config = _load(); runtime = spawn(clock=time.time); engine = runtime["engine"]; meta = runtime["meta"]; sink = runtime["sink"]
    report = json.loads((ROOT / "v2/evidence/stage1/evidence.json").read_text(encoding="utf-8"))
    ev = {bid: item for bid, item in report.get("bodies", {}).items()}
    if "tick_source" not in ev and "src.bars" in ev: ev["tick_source"] = ev["src.bars"]
    if "factor_calc" not in ev and "calc.ma20" in ev: ev["factor_calc"] = ev["calc.ma20"]
    meta.state["证据"] = ev
    server = TerminalServer(sink, port=port).start(); sink.bind_source(meta)
    print(f"显示终端: {server.url()}  (页面 :{port} / WebSocket :{port+1})", flush=True)
    engine.publish("meta.config.changes", engine._envelope("Command", "ConfigChange", "meta.self", config, time.time()))
    tick = 0; watch: dict = {}
    try:
        while True:
            engine.tick(); engine.deliver(); tick += 1
            if tick % 10 == 0:
                now = engine.clock()
                sample = {"counters": engine.counters, "timer": engine.timer.stats(), "graph_version": engine.graph_version}
                engine.publish("engine.runtime", engine._envelope("State", "RuntimeSample", "engine", sample, now))
                for bid, instance in engine.bodies.items():
                    state = getattr(instance, "state", {}) or {}
                    recent = [str(k) for k in list(state)[:3]] if isinstance(state, dict) else []
                    engine.publish("engine.runtime", engine._envelope("State", "BodyObservation", "engine", {"body_id": bid, "snapshot": json.dumps(state, ensure_ascii=False, sort_keys=True)[:180] if state else None, "events": recent, "anomaly": _anomaly_of(bid, instance, engine, now, watch.setdefault(bid, {}))}, now))
            time.sleep(0.05)
    except KeyboardInterrupt:
        server.stop()
    return 0

if __name__ == "__main__":
    raise SystemExit(main(int(sys.argv[1]) if len(sys.argv) > 1 else 8791))

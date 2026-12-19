"""临时探针（用后即删）：真实引擎 + 真实时钟跑 run 循环，采 `_anomaly_of` 六条判据。

不是手工构造信封——走 cli.cmd_run 的同一批对象（engine / instance / bus / timer）。
"""
import sys, json, time
sys.path.insert(0, ".")
from v2.runtime.spawn import spawn
from v2.meta.config_loader import load_config
from v2.cli import _anomaly_of, _rule_name

rt = spawn(clock=time.time)
engine, meta = rt["engine"], rt["meta"]
meta.projection = load_config(__import__("pathlib").Path("v2/config"))
engine.publish("meta.config.changes", engine._envelope("Command", "ConfigChange", "meta.self", meta.projection, time.time()))

watch = {}
snaps = []
tick = 0
t0 = time.time()
while time.time() - t0 < 14.0:
    engine.tick()
    engine.deliver()
    tick += 1
    if tick % 10 == 0:
        now = engine.clock()
        engine.publish("engine.runtime", engine._envelope("State", "RuntimeSample", "engine",
                       {"counters": engine.counters, "timer": engine.timer.stats()}, now))
        for bid, inst in engine.bodies.items():
            st = getattr(inst, "state", {}) or {}
            engine.publish("engine.runtime", engine._envelope("State", "BodyObservation", "engine", {
                "body_id": bid,
                "snapshot": json.dumps(st, ensure_ascii=False, sort_keys=True)[:180] if st else None,
                "events": [str(k) for k in list(st)[:3]] if isinstance(st, dict) else [],
                "anomaly": _anomaly_of(bid, inst, engine, now, watch.setdefault(bid, {})),
            }, now))
    time.sleep(0.05)

for bid in sorted(engine.bodies):
    a = (meta.state.get("异常") or {}).get(bid)
    c = engine.counters.get(bid, {})
    print(f"{bid:14s} in/out={c.get('in',0)}/{c.get('out',0):3d}  "
          f"{'异常=' + a['severity'] + '|' + a['message'] if a else '无'}")
print()
print("six-rule matrix (哪个体触发了哪些规则):")
for bid in sorted(engine.bodies):
    a = (meta.state.get("异常") or {}).get(bid) or {}
    on = [k for k, v in (a.get("rules") or {}).items() if v]
    print(f"  {bid:14s} {on}")
print()
print("订阅者:", {s: engine.bus.subscribers(s) for s in ["meta.problems", "meta.bodies.generated", "market.bars", "factor.ma20"]})
print("timer 在跑:", [(b, k) for b in engine.bodies for k in [] ] or [i[2:4] for i in engine.timer._heap])

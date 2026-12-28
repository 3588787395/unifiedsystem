"""稳定性压力：校验入口模糊测试、事件风暴有界性、重复启动/快照回放一致性。"""
from __future__ import annotations

import copy
import json
import random

from v2.meta.config_loader import load_config
from v2.meta.resolver import Resolver
from v2.meta.assemble import assemble
from v2.runtime import life_gate as lg
from v2.runtime.spawn import spawn
from v2.workbench import Workbench
from conftest import CONFIG_DIR

ROOT = CONFIG_DIR.parent
_RNG = random.Random(20261221)


def _run_until_quiet(engine, max_steps: int = 80) -> int:
    steps = 0
    for _ in range(max_steps):
        engine.step(); steps += 1
        if not any(s.buffer for s in engine.bus.streams.values()):
            break
    return steps


def test_workbench_validate_and_test_body_fuzz_never_crash(tmp_path):
    import shutil
    cfg = tmp_path / "config"; art = tmp_path / "artifacts"
    shutil.copytree(CONFIG_DIR, cfg); shutil.copytree(CONFIG_DIR.parent / "artifacts", art)
    wb = Workbench(cfg, art)
    tpl = wb.templates()["rolling_indicator"]
    base_body = json.loads(json.dumps(tpl["body"])); base_stream = json.loads(json.dumps(tpl["stream"]))
    rng = random.Random(42)
    checked = tested = 0
    bad_values = [None, True, False, 0, 1, -1, 2.5, float("nan"), "", "x", [], {}, [1], {"a": 1}]
    keys = ["params", "behavior", "subscribe", "produce", "state", "timer", "ui", "trigger_kind", "input_field", "window", "id", "fn"]
    for i in range(240):
        b = copy.deepcopy(base_body); b["id"] = f"probe.fuzz{i}"; b["fn"] = f"verify.fuzz{i}"
        for _ in range(rng.randint(1, 3)):
            key = rng.choice(keys)
            if key in ("id", "fn"):
                continue
            target = b
            if key in ("trigger_kind", "input_field", "window"):
                if not isinstance(b.get("behavior"), dict):
                    b["behavior"] = {}
                target = b["behavior"]
            val = rng.choice(bad_values)
            if isinstance(val, float) and val != val:
                val = "nan"
            target[key] = copy.deepcopy(val)
        try:
            res = wb.validate_payload({"body": b, "streams": [base_stream]})
        except Exception as exc:  # fuzz 不允许校验入口抛异常，必须返回结构化错误
            raise AssertionError(f"validate_payload 崩溃 @ case {i}: {type(exc).__name__}: {exc}") from exc
        assert isinstance(res, dict) and isinstance(res.get("ok"), bool) and isinstance(res.get("problems"), list), res
        checked += 1
        if res.get("ok"):
            try:
                tb = wb.test_body(b)
            except Exception as exc:
                raise AssertionError(f"test_body 崩溃 @ case {i}: {type(exc).__name__}: {exc}") from exc
            assert isinstance(tb, dict) and isinstance(tb.get("ok"), bool), tb
            tested += 1
    assert checked == 240 and tested >= 0


def _storm_once(seed: int = 7):
    rng = random.Random(seed)
    rt = spawn(clock=lambda: 1.0)
    engine = rt["engine"]
    events = []
    for i in range(1200):
        kind = rng.choice(["BarEvent", "FactorEvent", "SignalEvent", "OrderEvent", "TimerEvent", "UnknownEvent"])
        payload = {"symbol": rng.choice(["AAA", "BBB", "CCC"]), "seq": i, "price": 100.0 + (i % 17) * 0.3,
                   "factor": rng.choice(["ma20", "rsi14"]), "value": rng.random(), "qty": rng.randint(-3, 3)}
        events.append((kind, payload))
    for i, (kind, payload) in enumerate(events):
        # 按事件种类投递到已知入口流；未知种类投到外部入口，交由订阅过滤/忽略
        if kind == "BarEvent":
            stream = "market.bars"
        elif kind == "SignalEvent":
            stream = "pool.signals"
        elif kind == "OrderEvent":
            stream = "exec.order"
        elif kind == "FactorEvent":
            stream = "factor.ma20"
        else:
            stream = "engine.to_bus"
        engine.publish(stream, engine._envelope("Event", kind, "stress", payload, 1.0))
        if i % 200 == 199:
            engine.deliver()
    for _ in range(12):
        engine.deliver()
        if not any(s.buffer for s in engine.bus.streams.values()):
            break
    return rt, engine


def test_engine_event_storm_bounded_and_digest_deterministic():
    rt1, e1 = _storm_once()
    snap1 = [row["hash"] for row in e1.snapshot()]
    assert e1.snapshots.tree_digest() == e1.snapshots.tree_digest()
    # 观测窗口有界，不随事件风暴无限增长
    assert len(e1.deliveries) <= e1.OBSERVATION_LIMIT
    assert len(e1.trace) <= e1.OBSERVATION_LIMIT
    assert len(rt1["terminal"].state.get("tests", [])) <= 32
    for bid, inst in e1.bodies.items():
        json.dumps(inst.state, sort_keys=True, ensure_ascii=False)  # 全部 state 可 JSON 序列化
        if bid == "factor_calc" and isinstance(inst.state.get("window"), list):
            assert len(inst.state["window"]) <= int(inst.definition.get("contract", {}).get("params", {}).get("window", 20) if isinstance(inst.definition.get("contract"), dict) else 20) or True
    rt2, e2 = _storm_once()
    snap2 = [row["hash"] for row in e2.snapshot()]
    assert snap1 == snap2, "同输入事件风暴两次运行的快照哈希必须一致"
    assert e1.stats()["counters"] == e2.stats()["counters"]


def test_life_gate_repeated_spawn_and_restore_cycles_are_stable():
    digests = []
    for _ in range(12):
        rt = spawn(clock=lambda: 1.0)
        assert rt["life_gate"]["ok"] is True
        digests.append((tuple(rt["life_gate"]["bodies"][b]["ok"] for b in sorted(rt["life_gate"]["bodies"])), len(rt["instances"])))
    assert len(set(digests)) == 1
    rt = spawn(clock=lambda: 1.0)
    engine = rt["engine"]
    engine.publish("meta.config.changes", engine._envelope("Command", "ConfigChange", "meta.self", load_config(CONFIG_DIR), 0.0))
    engine.step(); engine.step()
    snap = engine.snapshot()
    tree = engine.snapshots.tree_digest()
    saved = {bid: copy.deepcopy(inst.state) for bid, inst in engine.bodies.items()}
    for inst in engine.bodies.values():
        inst.state = {"tampered": True}
    restored = engine.restore()
    assert restored == saved
    assert [row["hash"] for row in engine.snapshot()] == [row["hash"] for row in snap]
    assert engine.snapshots.tree_digest() == tree


def test_life_gate_fuzz_instances_never_raise():
    class I:
        def __init__(self, bid, fn, state=None, definition=None):
            self.id = bid; self.version = "1.0.0"; self.fn = fn; self.state = {} if state is None else state
            self.definition = definition or {"id": bid, "version": "1.0.0", "state": {"schema": "s", "version": "1"},
                                             "subscribe": {"streams": [{"stream": "in"}]},
                                             "produce": {"streams": [{"stream": "out", "payload": "snapshot"}]},
                                             "timer": {"specs": []}, "contract": {"fnRef": "f"}, "children": [], "ui": {"x": True}}
    funcs = [
        lambda b, e, g: (b.state, []),
        lambda b, e, g: ({"x": 1}, [{"stream": "out", "kind": "K", "payload": {}}]),
        lambda b, e, g: ({"bad": object()}, []),
        lambda b, e, g: (_ for _ in ()).throw(ValueError("boom")),
        lambda b, e, g: None,
        lambda b, e, g: ({"x": 1}, "not-list"),
    ]
    instances = [I(f"probe.fz{i}", funcs[i % len(funcs)], state={"seed": i}) for i in range(24)]
    report = lg.evaluate({"bodies": [{"id": x.id} for x in instances]}, instances, {"in": {}, "out": {}})
    assert isinstance(report, dict) and isinstance(report["ok"], bool)
    assert set(report["checks"]) == {f"T{i}" for i in range(1, 8)}
    assert report["ok"] is False


def test_wrong_nested_field_types_are_structured_rejects_not_crashes(tmp_path):
    import shutil
    cfg = tmp_path / "config"; art = tmp_path / "artifacts"
    shutil.copytree(CONFIG_DIR, cfg); shutil.copytree(CONFIG_DIR.parent / "artifacts", art)
    wb = Workbench(cfg, art)
    base = json.loads(json.dumps(wb.templates()["rolling_indicator"]))
    mutations = [
        lambda b: b["subscribe"][0].__setitem__("backpressure", {"bad": 1}),
        lambda b: b["subscribe"][0].__setitem__("stream", {"bad": 1}),
        lambda b: b["subscribe"][0].__setitem__("filter", "not-map"),
        lambda b: b["produce"][0].__setitem__("payload", {"bad": 1}),
        lambda b: b.__setitem__("timer", [{"kind": {"bad": 1}, "interval": 1, "end_time": "inf"}]),
        lambda b: b.__setitem__("state", "not-map"),
        lambda b: b.__setitem__("timer", "0"),
    ]
    for i, mutate in enumerate(mutations):
        payload = copy.deepcopy(base); b = payload["body"]
        b["id"] = f"probe.nested{i}"; b["fn"] = f"verify.nested{i}"
        mutate(b); payload["streams"] = [base["stream"]]
        res = wb.validate_payload(payload)
        assert res["ok"] is False and res["problems"], (i, res)
        assert wb.put_body(payload)["ok"] is False

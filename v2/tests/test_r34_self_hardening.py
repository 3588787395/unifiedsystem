"""R34 自硬化：引擎边界输入/快照恢复/背压账目/审计链损坏必须 fail-closed 且不损既有语义。"""
from __future__ import annotations

import copy
import json
import random
from pathlib import Path

import pytest

from v2.engine.bus import Bus
from v2.engine.engine import Engine
from v2.engine.envelope import EnvelopeFactory
from v2.engine.snapshot import SnapshotStore
from v2.engine.timer import INF, TimerHeap
from v2.evolution import AuditChain
from v2.runtime.backpressure import BackpressureBus, BackpressureEngine, ObservableTimerHeap


# ---------------------------------------------------------------- timer
def test_timer_rejects_nonfinite_and_invalid_numeric_inputs():
    timer = TimerHeap()
    for bad in (0, -1, float("nan"), float("inf"), float("-inf"), True, False, "1", None):
        assert timer.register("b", "t", bad, INF, now=0.0) is False, bad
    for bad_end in (float("nan"), float("-inf"), True, "inf", None):
        assert timer.register("b", "t", 1.0, bad_end, now=0.0) is False, bad_end
    assert timer.register("b", "t", 1.0, INF, now=float("nan")) is False
    assert timer.register("b", "t", 1.0, INF, now=float("inf")) is False
    assert timer.size() == 0 and len(timer.rejected) == 16

    assert timer.register("b", "t", 1.0, INF, now=0.0) is True
    with pytest.raises(ValueError):
        timer.step(float("nan"))
    with pytest.raises(ValueError):
        timer.step(float("inf"))
    # 非法调用不得弹出或续订合法条目
    assert timer.size() == 1 and timer.fired == 0 and timer.renewals == 0
    ev = timer.step(1.0)
    assert ev and ev["body_id"] == "b" and timer.renewals == 1


# ---------------------------------------------------------------- envelope
def test_envelope_rejects_invalid_payload_meta_and_timestamp():
    factory = EnvelopeFactory()
    for bad_payload in ([], "x", 1, True):
        with pytest.raises((TypeError, ValueError)):
            factory.make("Event", "K", "s", payload=bad_payload, ts=0.0)
    for bad_meta in ([], "x", 1, True):
        with pytest.raises((TypeError, ValueError)):
            factory.make("Event", "K", "s", payload={}, ts=0.0, meta=bad_meta)
    for bad_ts in (float("nan"), float("inf"), float("-inf"), True, "0"):
        with pytest.raises((TypeError, ValueError)):
            factory.make("Event", "K", "s", payload={}, ts=bad_ts)
    # seq 不因失败调用被消耗
    env = factory.make("Event", "K", "s", payload={"a": {"v": 1}}, ts=1.0)
    assert env.seq == 1 and env.id == "Event:1"
    # 外部修改输入不得污染已建信封（深隔离）
    src = {"a": {"v": 1}}
    env2 = factory.make("Event", "K", "s", payload=src, ts=2.0)
    src["a"]["v"] = 999
    assert env2.payload == {"a": {"v": 1}}
    with pytest.raises(TypeError):
        env2.payload["a"]["v"] = 7
    assert src["a"]["v"] == 999 and env2.payload == {"a": {"v": 1}}


# ---------------------------------------------------------------- bus / engine
def test_r58_envelope_freeze_safe_under_concurrent_dict_mutation():
    """VERDICT-101 P2-1：并发线程改写同一字典时，freeze 先快照复制，不再抛 dictionary changed size。"""
    import threading
    import time

    from v2.engine.envelope import FrozenDict, freeze

    shared = {str(i): {"v": i, "arr": [i, {"x": i}]} for i in range(800)}
    stop = threading.Event()
    errors: list[BaseException] = []

    def writer():
        n = 800
        while not stop.is_set():
            shared[str(n)] = {"v": n, "arr": [n, {"x": n}]}
            n += 1
            if n % 3 == 0:
                shared.pop(str(n - 2), None)
            if len(shared) > 1200:
                for k in list(shared)[:200]:
                    shared.pop(k, None)

    def reader():
        for _ in range(80):
            try:
                frozen = freeze(shared)
                assert isinstance(frozen, FrozenDict)
            except BaseException as exc:  # noqa: BLE001 - 测试记录并发异常
                errors.append(exc)
                return

    tw = threading.Thread(target=writer)
    tr = threading.Thread(target=reader)
    tw.start()
    tr.start()
    tr.join(timeout=20)
    stop.set()
    tw.join(timeout=5)
    assert not tr.is_alive() and not tw.is_alive()
    assert errors == [], errors


def test_bus_rejects_invalid_stream_contracts_and_events():
    bus = Bus()
    for bad_cap in (0, -1, True, 1.5, "1"):
        with pytest.raises((TypeError, ValueError)):
            bus.declare({"name": "bad", "capacity": bad_cap})
    with pytest.raises(ValueError):
        bus.declare({"name": "bad", "backpressure": "explode"})
    with pytest.raises(ValueError):
        bus.declare({"name": ""})
    bus.declare({"name": "s", "schema": "X", "payloadSemantics": "snapshot", "capacity": 2, "backpressure": "block"})
    for bad_event in ([], "x", 1, None):
        with pytest.raises(TypeError):
            bus.publish("s", bad_event)
    for bad_body in ("", None, 1):
        with pytest.raises((TypeError, ValueError)):
            bus.subscribe(bad_body, "s")
    with pytest.raises(KeyError):
        bus.publish("nope", {})
    with pytest.raises(KeyError):
        bus.subscribe("b", "nope")

    # 背压路径（BackpressureStream.push 覆写）同样必须拒绝非字典事件，含满队列分支且不污染账目
    for policy in ("block", "drop", "alert"):
        bp = _bp_bus(policy=policy, capacity=1, pending=1)
        assert bp.publish("s", {"ok": True}) == "ok"
        before = bp.snapshot_state()
        for bad_event in ([], "x", 1, None):
            with pytest.raises(TypeError):
                bp.publish("s", bad_event)
            assert bp.snapshot_state() == before, (policy, bad_event)
        # 填满 buffer 后进入满队列分支，仍应先拒非法事件
        assert bp.publish("s", {"ok": 2}) in ("block", "drop")
        before = bp.snapshot_state()
        for bad_event in ([], "x", 1, None):
            with pytest.raises(TypeError):
                bp.publish("s", bad_event)
            assert bp.snapshot_state() == before, ("full", policy, bad_event)


class _MutatingBody:
    def __init__(self, bid, engine, bus, seen):
        self.id, self.version, self.state = bid, "1.0.0", {"n": 0}
        self.engine, self.bus, self.seen = engine, bus, seen
        self.fn = self._fn

    def _fn(self, _body, event, _engine):
        self.seen.append(event["kind"])
        self.state["n"] += 1
        if self.id == "a":
            c = _MutatingBody("c", self.engine, self.bus, self.seen)
            self.engine.add_body(c)
            self.bus.subscribe("c", "s")
        return self.state, []


def test_deliver_snapshots_subscribers_and_fails_closed_on_unknown_subscriber():
    bus = Bus()
    bus.declare({"name": "s", "schema": "X", "payloadSemantics": "snapshot", "capacity": 8})
    eng = Engine(bus=bus, timer=ObservableTimerHeap(), snapshots=SnapshotStore(), clock=lambda: 0.0)
    seen = []
    a = _MutatingBody("a", eng, bus, seen)
    b = _MutatingBody("b", eng, bus, seen)
    eng.add_body(a); eng.add_body(b)
    bus.subscribe("a", "s"); bus.subscribe("b", "s")
    eng.publish("s", eng._envelope("Event", "E1", "seed", {}, 0.0))
    assert eng.deliver() == 2
    assert seen == ["E1", "E1"], "投递中新增的订阅者不得收到当前批次（订阅表须快照）"
    assert "c" in eng.bodies and "c" not in [x for x in seen]
    eng.publish("s", eng._envelope("Event", "E2", "seed", {}, 0.0))
    eng.deliver()
    assert seen.count("E2") == 3, "新订阅者应从下一批开始收到事件"

    bus2 = Bus()
    bus2.declare({"name": "s", "schema": "X", "payloadSemantics": "snapshot"})
    eng2 = Engine(bus=bus2, timer=ObservableTimerHeap(), snapshots=SnapshotStore(), clock=lambda: 0.0)
    bus2.subscribe("ghost", "s")
    eng2.publish("s", eng2._envelope("Event", "E", "seed", {}, 0.0))
    with pytest.raises(KeyError):
        eng2.deliver()


# ---------------------------------------------------------------- snapshot
def test_snapshot_store_rejects_invalid_puts_and_isolates_bytes():
    store = SnapshotStore()
    for bid in ("", None, 1):
        with pytest.raises((TypeError, ValueError)):
            store.put(bid, b"{}", "1.0.0")
    for ver in ("", None, 1):
        with pytest.raises((TypeError, ValueError)):
            store.put("b", b"{}", ver)
    for raw in ("{}", [1], 1, None):
        with pytest.raises(TypeError):
            store.put("b", raw, "1.0.0")
    raw = bytearray(b'{"x":1}')
    store.put("b", raw, "1.0.0")
    raw[:] = b'{"x":9}'
    assert store.get("b") == b'{"x":1}'
    assert store.get("b").__class__ is bytes


# ---------------------------------------------------------------- backpressure
def _bp_bus(policy="block", capacity=3, pending=2):
    b = BackpressureBus()
    b.declare({"name": "s", "schema": "X", "payloadSemantics": "snapshot", "capacity": capacity,
               "pendingCapacity": pending, "backpressure": policy})
    return b


def test_backpressure_declare_rejects_invalid_capacity_and_policy():
    b = BackpressureBus()
    for cap in (0, -1, True, 1.5, "1"):
        with pytest.raises((TypeError, ValueError)):
            b.declare({"name": "s", "capacity": cap})
        with pytest.raises((TypeError, ValueError)):
            b.declare({"name": "s", "capacity": 2, "pendingCapacity": cap})
    with pytest.raises(ValueError):
        b.declare({"name": "s", "backpressure": "explode"})
    with pytest.raises(ValueError):
        b.declare({"name": ""})
    b.declare({"name": "s", "schema": "X", "payloadSemantics": "snapshot", "capacity": 2, "backpressure": "block"})
    for bad_body in ("", None, 1, []):
        with pytest.raises((TypeError, ValueError)):
            b.subscribe(bad_body, "s")
    with pytest.raises(KeyError):
        b.subscribe("ok", "nope")


def test_backpressure_restore_state_rejects_corrupt_snapshots():
    good = _bp_bus(capacity=3, pending=2)
    good.subscribe("worker", "s")
    for i in range(5):
        good.publish("s", {"i": i})
    state = good.snapshot_state()

    def mutate(fn):
        x = copy.deepcopy(state)
        fn(x)
        return x

    bad_states = [
        mutate(lambda x: x["streams"].__setitem__("ghost", {})),
        mutate(lambda x: x.__setitem__("streams", [])),
        mutate(lambda x: x.__setitem__("subscriptions", {"ghost": ["w"]})),
        mutate(lambda x: x.__setitem__("subscriptions", {"s": "worker"})),
        mutate(lambda x: x["streams"]["s"].pop("pushed")),
        mutate(lambda x: x["streams"]["s"].__setitem__("buffer", "bad")),
        mutate(lambda x: x["streams"]["s"].__setitem__("buffer", [1])),
        mutate(lambda x: x["streams"]["s"].__setitem__("pending_block", [{}] * 3)),
        mutate(lambda x: x["streams"]["s"].__setitem__("sent", -1)),
        mutate(lambda x: x["streams"]["s"].__setitem__("sent", True)),
        mutate(lambda x: x["streams"]["s"].__setitem__("sent", 99)),
        mutate(lambda x: x.__setitem__("delivered", -1)),
    ]
    for bs in bad_states:
        dst = _bp_bus(capacity=3, pending=2)
        with pytest.raises((TypeError, ValueError)):
            dst.restore_state(bs)
    # 合法恢复必须精确恢复（包括空订阅表，不得保留目标旧订阅）
    dst = _bp_bus(capacity=3, pending=2)
    dst.subscribe("old", "s")
    dst.restore_state(state)
    assert dst.snapshot_state() == state
    dst2 = _bp_bus(capacity=3, pending=2)
    empty = dst2.snapshot_state()
    assert empty["subscriptions"] == {}
    dst.subscribe("old", "s")
    dst.restore_state(empty)
    assert dst.snapshot_state() == empty


def test_backpressure_restore_rejects_unknown_backpressure_keys_without_mutating():
    good = _bp_bus(capacity=2, pending=1)
    good.subscribe("worker", "s")
    good.publish("s", {"i": 0})
    state = good.snapshot_state()
    dst = _bp_bus(capacity=2, pending=1)
    dst.subscribe("old", "s")
    before = dst.snapshot_state()
    for key in ("ghost", 1, None, ""):
        bad = copy.deepcopy(state)
        bad["backpressure"][key] = 1
        with pytest.raises((TypeError, ValueError)):
            dst.restore_state(bad)
        assert dst.snapshot_state() == before
    # backpressure 中声明的流键允许省略（旧快照兼容），已有键值必须合法
    dst.restore_state(state)
    assert dst.snapshot_state() == state


def test_engine_restore_is_atomic_on_corrupt_or_missing_snapshot():
    class _B:
        def __init__(self, bid, state):
            self.id, self.version, self.state = bid, "1.0.0", state
            self.fn = lambda *_: (self.state, [])

    def make_engine(snaps):
        eng = Engine(bus=Bus(), timer=ObservableTimerHeap(), snapshots=snaps, clock=lambda: 0.0)
        a, b = _B("a", {"n": 1}), _B("b", {"n": 2})
        eng.add_body(a); eng.add_body(b)
        return eng, a, b

    snaps = SnapshotStore()
    src, a0, b0 = make_engine(snaps)
    src.snapshot()
    # 合法恢复
    ok, a, b = make_engine(snaps)
    assert ok.restore() == {"a": {"n": 1}, "b": {"n": 2}}
    assert a.state == {"n": 1} and b.state == {"n": 2}

    for bad in (b"\xff\xfe", b"{not-json"):
        bad_snaps = SnapshotStore()
        bad_snaps.put("a", b'{"n": 10}', "1.0.0")
        bad_snaps.put("b", bad, "1.0.0")
        eng, a, b = make_engine(bad_snaps)
        with pytest.raises(ValueError):
            eng.restore()
        assert a.state == {"n": 1} and b.state == {"n": 2}, "后序损坏快照不得部分覆盖前序 body"

    missing = SnapshotStore()
    missing.put("a", b'{"n": 10}', "1.0.0")
    eng, a, b = make_engine(missing)
    with pytest.raises(KeyError):
        eng.restore()
    assert a.state == {"n": 1} and b.state == {"n": 2}, "缺快照也不得部分恢复"


def test_backpressure_engine_restore_is_atomic_on_corrupt_bus_snapshot():
    class _B:
        def __init__(self, bid, state):
            self.id, self.version, self.state = bid, "1.0.0", state
            self.fn = lambda *_: (self.state, [])

    from v2.runtime.backpressure import BUS_SNAPSHOT_ID

    def make_engine(snaps=None):
        bus = BackpressureBus()
        bus.declare({"name": "s", "schema": "X", "payloadSemantics": "snapshot", "capacity": 2, "pendingCapacity": 1, "backpressure": "block"})
        snaps = snaps if snaps is not None else SnapshotStore()
        eng = BackpressureEngine(bus=bus, timer=ObservableTimerHeap(), snapshots=snaps, clock=lambda: 0.0)
        body = _B("a", {"n": 1})
        eng.add_body(body)
        return eng, body, bus, snaps

    # 合法恢复
    shared = SnapshotStore()
    src, _body, _bus, _snaps = make_engine(shared)
    src.snapshot()
    ok, body, bus, _ = make_engine(shared)
    assert ok.restore() == {"a": {"n": 1}}
    assert body.state == {"n": 1}

    for bad_bus in (b"\xff\xfe", b"{not-json", json.dumps({"streams": {}}).encode()):
        eng, body, bus, snaps = make_engine()
        snaps.put("a", b'{"n": 99}', "1.0.0")
        snaps.put(BUS_SNAPSHOT_ID, bad_bus, "1.0.0")
        before_bus = bus.snapshot_state()
        with pytest.raises((ValueError, KeyError)):
            eng.restore()
        assert body.state == {"n": 1} and bus.snapshot_state() == before_bus, "总线快照损坏不得部分恢复 body 或修改总线"

    # 合法 JSON 但总线 restore_state 拒绝（未知 backpressure 键）也不得部分恢复 body
    eng, body, bus, snaps = make_engine()
    bad_state = bus.snapshot_state(); bad_state["backpressure"]["ghost"] = 1
    snaps.put("a", b'{"n": 99}', "1.0.0")
    snaps.put(BUS_SNAPSHOT_ID, json.dumps(bad_state).encode(), "1.0.0")
    with pytest.raises(ValueError):
        eng.restore()
    assert body.state == {"n": 1}


def test_backpressure_randomized_accounting_and_restore_roundtrip():
    for seed in range(10):
        rng = random.Random(seed)
        policy = rng.choice(["block", "drop"])
        capacity = rng.randint(1, 5)
        pending = rng.randint(1, 4)
        bus = _bp_bus(policy=policy, capacity=capacity, pending=pending)
        twin = _bp_bus(policy=policy, capacity=capacity, pending=pending)
        bus.subscribe("worker", "s"); twin.subscribe("worker", "s")
        for step in range(80):
            op = rng.choice(["push", "push", "push", "batch", "snapshot", "restore"])
            if op == "push":
                sig = bus.publish("s", {"step": step})
                assert sig in ("ok", "block", "drop")
            elif op == "batch":
                bus.next_batch()
            elif op == "snapshot":
                bus.restore_state(bus.snapshot_state())
            else:
                snap = bus.snapshot_state()
                twin.restore_state(snap)
                assert twin.snapshot_state() == snap
                # 恢复后的后续行为与直接恢复一致
                bus = twin
                twin_other = _bp_bus(policy=policy, capacity=capacity, pending=pending)
                twin_other.restore_state(snap)
                bus = twin_other
            st = bus.snapshot_state()
            row = st["streams"]["s"]
            assert len(row["buffer"]) <= capacity
            assert len(row["pending_block"]) <= pending
            assert row["pushed"] == row["sent"] + len(row["pending_block"]) + row["dropped"]
            assert min(row.values(), key=lambda v: 0) >= 0 if False else all(
                isinstance(v, int) and not isinstance(v, bool) and v >= 0
                for k, v in row.items() if k not in ("buffer", "pending_block")
            )


# ---------------------------------------------------------------- audit chain
def test_audit_chain_verify_reports_corrupt_lines_instead_of_crashing(tmp_path):
    chain = AuditChain(tmp_path / "audit")
    chain.append("change", {"i": 0})
    chain.append("change", {"i": 1})
    assert chain.verify()["ok"] is True
    log = chain.log_path
    original = log.read_text(encoding="utf-8")
    # 1) 尾部截断/非法 JSON：verify 必须给出 ok=False 与问题，而不是崩溃
    log.write_text(original + '{"seq":3,"bad"\n', encoding="utf-8")
    v = chain.verify()
    assert v["ok"] is False and v["problems"], v
    assert any("JSON" in p or "损坏" in p or "解析" in p for p in v["problems"]), v["problems"]
    # 2) 合法 JSON 但不是对象（数组）同样报告损坏
    log.write_text(original + '[1,2,3]\n', encoding="utf-8")
    v2 = chain.verify()
    assert v2["ok"] is False and v2["problems"], v2
    # 3) 非法 UTF-8 字节/截断多字节字符不得让 verify 崩溃
    log.write_bytes(original.encode("utf-8") + b"\xff\xfe\n")
    v3 = chain.verify()
    assert v3["ok"] is False and v3["problems"], v3
    assert any("UTF-8" in p or "损坏" in p or "解析" in p for p in v3["problems"]), v3["problems"]
    log.write_bytes(original.encode("utf-8") + b'{"seq":3,"x":"\xe4')
    v4 = chain.verify()
    assert v4["ok"] is False and v4["problems"], v4
    # 4) 恢复原样后可重新通过
    log.write_text(original, encoding="utf-8")
    assert chain.verify()["ok"] is True


# ---------------------------------------------------------------- R37 observability / meta problem contract
def test_engine_observation_windows_are_bounded_and_keep_newest():
    limit = Engine.OBSERVATION_LIMIT
    assert isinstance(limit, int) and 0 < limit <= 10000
    bus = Bus()
    bus.declare({"name": "in", "schema": "X", "payloadSemantics": "snapshot", "capacity": limit + 10})
    bus.declare({"name": "out", "schema": "X", "payloadSemantics": "snapshot", "capacity": limit + 10})

    class Emitter:
        id, version, state = "emitter", "1.0.0", {}

        @staticmethod
        def fn(_body, event, _engine):
            i = event["i"]
            return {}, [{"stream": "out", "kind": f"E{i}", "payload": {"i": i}}]

    eng = Engine(bus=bus, timer=TimerHeap(), snapshots=SnapshotStore(), clock=lambda: 0.0)
    eng.add_body(Emitter())
    bus.subscribe("emitter", "in")
    for i in range(limit + 5):
        bus.publish("in", {"i": i})
    eng.deliver()
    assert len(eng.deliveries) == limit
    assert eng.deliveries[0]["kind"] == "E5" and eng.deliveries[-1]["kind"] == f"E{limit + 4}"
    for i in range(limit + 5):
        eng.switch_graph_version(f"r{i}")
    assert len(eng.trace) == limit
    assert eng.trace[0]["reason"] == "r5" and eng.trace[-1]["reason"] == f"r{limit + 4}"


def test_meta_self_publishes_problem_event_contract_and_terminal_consumes():
    from v2.meta.config_loader import declared_streams, load_config
    from v2.meta.meta_body import MetaBody
    from v2.terminal.server import ExportSink, TerminalBody

    cfg = load_config(Path(__file__).resolve().parents[2] / "v2/config")
    declared = declared_streams(cfg)
    bus = Bus()
    for name in sorted(declared | {"meta.config.changes"}):
        bus.declare({"name": name, "schema": "X", "payloadSemantics": "snapshot", "capacity": 100000})
    eng = Engine(bus=bus, timer=TimerHeap(), snapshots=SnapshotStore(), clock=lambda: 0.0)
    meta = MetaBody(resolver=None, declared_streams=declared)
    sink = ExportSink()
    terminal = TerminalBody(sink)

    class Holder:
        def __init__(self, bid, version, state, fn):
            self.id, self.version, self.state, self.fn = bid, version, state, fn

    eng.add_body(Holder("meta.self", "1.0.0", meta.state, meta.fn))
    eng.add_body(Holder("term.display", "1.0.0", terminal.state, terminal.fn))
    bus.subscribe("meta.self", "meta.config.changes")
    bus.subscribe("term.display", "meta.problems")

    # 合法配置：不产生 ProblemEvent
    eng.publish("meta.config.changes", eng._envelope("Command", "ConfigChange", "meta.self", cfg, 0.0))
    eng.deliver()
    assert not any(d["stream"] == "meta.problems" for d in eng.deliveries)
    assert meta.state["管线状态"]["valid"] is True

    # 非法配置（空 ui 触发 R7）：meta.self 必须真实产出 ProblemEvent，经总线投递给 term.display
    bad = copy.deepcopy(cfg)
    bad["bodies"][0]["ui"] = {}
    eng.publish("meta.config.changes", eng._envelope("Command", "ConfigChange", "meta.self", bad, 1.0))
    eng.deliver()
    rows = [d for d in eng.deliveries if d["from"] == "meta.self" and d["stream"] == "meta.problems"]
    assert len(rows) == 1 and rows[0]["kind"] == "ProblemEvent"
    assert meta.state["管线状态"]["valid"] is False
    eng.deliver()  # 下一轮投递：ProblemEvent 经 meta.problems 被 term.display 消费
    assert len(terminal.state["problems"]) >= 1
    assert any(p.get("rule") in ("R6", "R7", "R8") for p in terminal.state["problems"])


# ---------------------------------------------------------------- R39 public lifecycle API / hot_sync facade
def test_engine_remove_body_uses_public_bus_and_timer_cleanup():
    from v2.engine.engine import remove_body
    bus = Bus()
    bus.declare({"name": "in", "schema": "X", "payloadSemantics": "snapshot", "capacity": 4})
    eng = Engine(bus=bus, timer=TimerHeap(), snapshots=SnapshotStore(), clock=lambda: 0.0)

    class Body:
        id, version, state = "b", "1.0.0", {}

        @staticmethod
        def fn(_body, _event, _engine):
            return {}, []

    eng.add_body(Body())
    bus.subscribe("b", "in")
    assert eng.timer.register("b", "tick", 1.0, INF, 0.0) is True
    assert "b" in eng.bodies and bus.subscribers("in") == ["b"] and eng.timer.size() == 1
    assert remove_body(eng, "b") is True
    assert "b" not in eng.bodies and "b" not in eng.counters
    assert bus.subscribers("in") == [] and eng.timer.size() == 0
    assert eng.deliver() == 0                    # 无悬空订阅导致 KeyError
    assert remove_body(eng, "b") is False         # 幂等
    bus.subscribe("c", "in"); bus.subscribe("d", "in")
    assert bus.unsubscribe("c") == 1 and bus.subscribers("in") == ["d"]


def test_hot_sync_does_not_touch_engine_private_structures():
    import inspect
    from v2.workbench import hot_sync
    source = inspect.getsource(hot_sync)
    for token in ("engine.bodies", "engine.counters", "engine.bus.subscriptions", "engine.timer._heap", "heapq"):
        assert token not in source, f"hot_sync 绕过公开生命周期 API: {token}"

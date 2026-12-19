"""S9 路径 A2 · 背压信号透传的语义测试（已合入工作区；DECISION-D-s9-backpressure）。

覆盖五条（每条都有正向 + 反例，容量 1 或 2 制造真实拥塞）：
    1. block 下不再静默丢件：事件进 pending_block，sent 不自增
    2. 拥塞信号真的传导到上游：产出体可见地被挡（out < 产出条数），且事件迟到而不丢失
    3. drop 下 dropped 精确自增、且 out 不自增
    4. counters["out"] 与真实投递数严格相等（5 条事件、容量 4 → out == 4，不是 5）
    5. block 与 drop 在同一场景下产生不同的可观测结果（策略不是死字段）

另有两条附带：
    6. 订阅项 backpressure 与流契约冲突 → 拒绝（fail-closed）
    7. pending_block 入快照 + restore_state 真恢复（快照不再丢件）

判据一律是可执行断言；print 出来的数字是给报告用的实测输出。
"""
from __future__ import annotations

from v2.runtime.backpressure import BUS_SNAPSHOT_ID, BackpressureBus as Bus, BackpressureEngine as Engine
from v2.engine.snapshot import SnapshotStore
from v2.engine.timer import TimerHeap


# ================================================================== 夹具
class Producer:
    """每收到一条事件，就往 out_stream 连发 n 条。"""

    def __init__(self, bid: str, out_stream: str, n: int) -> None:
        self.id = bid
        self.version = "1.0.0"
        self.state: dict = {}
        self.out_stream = out_stream
        self.n = n

    def fn(self, body, event, engine):  # noqa: ANN001, ANN201
        return self.state, [{"stream": self.out_stream, "kind": "Out", "payload": {"i": i}} for i in range(self.n)]


class Consumer:
    """把收到的每条事件都记下来（含对象身份，用于 E6 共享引用判据）。"""

    def __init__(self, bid: str) -> None:
        self.id = bid
        self.version = "1.0.0"
        self.state: dict = {}
        self.seen: list = []

    def fn(self, body, event, engine):  # noqa: ANN001, ANN201
        self.seen.append(event)
        return self.state, []


def make_engine(policy: str, capacity: int, produce_n: int, pending_capacity: int = 8):
    """生产者 → `tiny`（策略/容量可配）→ 消费者。另有一条 seed 流点火。

    pending_capacity 默认 8（远大于 produce_n=3）：这些用例要验证「block 不丢件」，
    所以 pending_block 不能被上限截断；有界性由 test_pending_block_is_bounded 单独钉。
    """
    bus = Bus()
    bus.declare({"name": "seed", "schema": "S", "payloadSemantics": "snapshot"})
    bus.declare({"name": "tiny", "schema": "T", "payloadSemantics": "snapshot", "capacity": capacity, "backpressure": policy, "pendingCapacity": pending_capacity})
    engine = Engine(bus=bus, timer=TimerHeap(), snapshots=SnapshotStore(), clock=lambda: 0.0)
    producer = Producer("prod", "tiny", produce_n)
    consumer = Consumer("cons")
    engine.add_body(producer)
    engine.add_body(consumer)
    bus.subscribe("prod", "seed")
    bus.subscribe("cons", "tiny")
    return engine, producer, consumer


def fire(engine: Engine) -> None:
    engine.publish("seed", engine._envelope("Event", "Go", "seed", {}, 0.0))
    engine.deliver()


# ================================================================== 1. block 不静默丢件
def test_block_never_silently_drops() -> None:
    """S9 · 正向：block 满队列时事件进 pending_block，sent 不自增，账目守恒。"""
    bus = Bus()
    bus.declare({"name": "s", "schema": "X", "payloadSemantics": "snapshot", "capacity": 1, "backpressure": "block"})
    assert bus.publish("s", {"i": 0}) == "ok"
    assert bus.publish("s", {"i": 1}) == "block"
    row = bus.stats()["s"]
    print(f"[1-正向] block stats = {row}")
    print(f"[1-正向] pending_block = {list(bus.streams['s'].pending_block)}")

    assert row["sent"] == 1, "block 时 sent 不该自增（事件没投递）"
    assert row["blocked"] == 1
    assert row["dropped"] == 0, "block 不是 drop：不许记成丢弃"
    assert row["pending"] == 1, "block 的事件必须有账：进 pending_block"
    assert row["backpressure"] == 1
    # 账目守恒（口径见 bus.py docstring）：sent + pending + dropped == pushed
    assert row["sent"] + row["pending"] + row["dropped"] == row["pushed"] == 2

    # 队列腾空后，被阻塞的事件**迟到但不丢**
    drained = bus.next_batch()
    assert drained == [("s", {"i": 0})], drained
    assert bus.stats()["s"]["pending"] == 0, "pending 应被提升回队列"
    assert bus.stats()["s"]["queued"] == 1
    print(f"[1-正向] 腾空后 stats = {bus.stats()['s']}")

    # **drain 之后恒等式仍须成立**（lead 缺陷 1：旧写法在提升时记 sent 会破账）
    after = bus.stats()["s"]
    print(f"[1-正向] drain 后 sent+pending+dropped = {after['sent'] + after['pending'] + after['dropped']}  pushed = {after['pushed']}")
    assert after["sent"] + after["pending"] + after["dropped"] == after["pushed"], "drain 后恒等式不许破"
    assert after["sent"] == 2, "提升也算 sent（进入过 buffer 的事件数）"
    assert after["promoted"] == 1
    assert after["blocked"] == 1, "blocked 是过程计数，不随提升减少"

    # 反例：drop 策略同场景 → 事件真的消失，pending 永远为空
    b2 = Bus()
    b2.declare({"name": "s", "schema": "X", "payloadSemantics": "snapshot", "capacity": 1, "backpressure": "drop"})
    b2.publish("s", {"i": 0})
    assert b2.publish("s", {"i": 1}) == "drop"
    row2 = b2.stats()["s"]
    print(f"[1-反例] drop stats = {row2}")
    assert row2["dropped"] == 1 and row2["pending"] == 0 and row2["sent"] == 1
    assert row2["sent"] + row2["pending"] + row2["dropped"] == row2["pushed"] == 2
    assert b2.next_batch() == [("s", {"i": 0})], "drop 的事件不再出现"

    # 再反例：block 的事件确实**不可**被冒充成已投递
    assert row2["sent"] != row["sent"] + 1, "两个策略的 sent 语义必须能区分"


# ================================================================== 2. 信号传导到上游
def test_congestion_signal_reaches_upstream() -> None:
    """S9 · 正向：容量 1 时生产 3 条，上游 out 只有 1（被挡住），剩 2 条阻塞后迟到抵达。"""
    engine, producer, consumer = make_engine("block", capacity=1, produce_n=3)
    fire(engine)
    c = engine.counters["prod"]
    st = engine.bus.stats()["tiny"]
    print(f"[2-正向] 第一轮 prod counters = {c}")
    print(f"[2-正向] 第一轮 tiny stats   = {st}")
    print(f"[2-正向] 第一轮 cons 收到    = {len(consumer.seen)}")

    assert c["out"] == 1, "out 只算真的进队列的"
    assert c["block"] == 2, "另 2 条必须作为拥塞信号被登记（不是无声消失）"
    assert st["blocked"] == 2 and st["pending"] == 2 and st["dropped"] == 0
    assert len(consumer.seen) == 0, "同一轮 drain 发生在 push 之前，下游本轮必然是 0 条"
    assert len(engine.trace) == 2 and all(t["signal"] == "block" for t in engine.trace)

    # 继续跑：被挡的事件逐轮抵达，一条都不少
    for _ in range(3):
        engine.deliver()
    print(f"[2-正向] 三轮后 cons 收到 = {[e['payload']['i'] for e in consumer.seen]}")
    print(f"[2-正向] 三轮后 tiny stats = {engine.bus.stats()['tiny']}")
    assert len(consumer.seen) == 3, "block 只是迟到，不许丢"
    assert engine.bus.stats()["tiny"]["dropped"] == 0
    assert engine.bus.stats()["tiny"]["pending"] == 0

    # 反例：drop 同场景 → 下游永远只见 1 条，2 条永久消失
    e2, p2, c2 = make_engine("drop", capacity=1, produce_n=3)
    fire(e2)
    for _ in range(3):
        e2.deliver()
    print(f"[2-反例] drop 三轮后 cons 收到 = {len(c2.seen)}   counters={e2.counters['prod']}")
    assert len(c2.seen) == 1, "drop 的事件不会迟到抵达"
    assert e2.counters["prod"]["drop"] == 2
    assert e2.bus.stats()["tiny"]["dropped"] == 2
    assert len(c2.seen) < len(consumer.seen), "两种策略的可观测结果必须不同"


# ================================================================== 3. drop 精确计数、out 不自增
def test_drop_counts_exactly_and_out_does_not_grow() -> None:
    """S9 · 正向：容量 2、一次产 5 条 → out == 2、drop == 3，dropped 精确等于 3。"""
    engine, producer, consumer = make_engine("drop", capacity=2, produce_n=5)
    fire(engine)
    c = engine.counters["prod"]
    st = engine.bus.stats()["tiny"]
    print(f"[3-正向] counters = {c}")
    print(f"[3-正向] stats    = {st}")

    assert c["out"] == 2, "out 不许把被丢弃的 3 条算成已投递"
    assert c["drop"] == 3
    assert st["dropped"] == 3, "dropped 必须精确等于 3"
    assert st["sent"] + st["pending"] + st["dropped"] == st["pushed"] == 5, "账目守恒"
    assert len(engine.deliveries) == 2, "deliveries 只该有真的投递进去的 2 条"
    assert [t["signal"] for t in engine.trace] == ["drop", "drop", "drop"]

    # 反例：block 同场景 → dropped == 0，计数落在 block 上
    e2, p2, c2 = make_engine("block", capacity=2, produce_n=5)
    fire(e2)
    c2c = e2.counters["prod"]
    print(f"[3-反例] block counters = {c2c}  stats = {e2.bus.stats()['tiny']}")
    assert c2c["drop"] if "drop" in c2c else 0 == 0
    assert e2.bus.stats()["tiny"]["dropped"] == 0
    assert c2c["block"] == 3


# ================================================================== 4. out 严格等于真实投递数
def test_out_equals_real_deliveries_not_attempts() -> None:
    """S9 · 正向：5 条事件、容量 4 → out == 4（不是 5），且与 deliveries / sent 三者一致。"""
    engine, producer, consumer = make_engine("block", capacity=4, produce_n=5)
    fire(engine)
    c = engine.counters["prod"]
    st = engine.bus.stats()["tiny"]
    print(f"[4-正向] 5 产 / 容量 4 → counters={c} stats={st} deliveries={len(engine.deliveries)}")

    assert c["out"] == 4, f"真实投递数是 4，out 不许是 5（拿到 {c['out']}）"
    assert c["out"] != 5, "旧实现无条件 +1 会给出 5"
    assert c["out"] == len(engine.deliveries)
    assert c["out"] == st["sent"]
    assert c["out"] + c.get("block", 0) + c.get("drop", 0) == 5, "5 条产出必须全部有账"

    # 反例：把容量放大到 8，同样 5 条 → out == 5，证明上面不是恒等于条数
    e2, p2, c2 = make_engine("block", capacity=8, produce_n=5)
    fire(e2)
    print(f"[4-反例] 5 产 / 容量 8 → counters={e2.counters['prod']}")
    assert e2.counters["prod"]["out"] == 5
    assert e2.counters["prod"]["out"] != c["out"], "out 必须随真实投递变化，不能是常数"


# ================================================================== 5. 策略有分辨力
def test_block_and_drop_are_distinguishable() -> None:
    """S9 · 正向：同一场景（容量 1、产 3 条）两策略的可观测结果必须不同。"""
    def observe(policy: str):
        engine, producer, consumer = make_engine(policy, capacity=1, produce_n=3)
        fire(engine)
        for _ in range(4):
            engine.deliver()
        st = engine.bus.stats()["tiny"]
        return {
            "delivered_to_consumer": len(consumer.seen),
            "dropped": st["dropped"],
            "blocked": st["blocked"],
            "pending": st["pending"],
            "out": engine.counters["prod"]["out"],
        }

    block = observe("block")
    drop = observe("drop")
    print(f"[5] block 观测 = {block}")
    print(f"[5] drop  观测 = {drop}")

    assert block != drop, "两策略结果相同 → 策略仍是死字段"
    assert block["delivered_to_consumer"] == 3 and drop["delivered_to_consumer"] == 1
    assert block["dropped"] == 0 and drop["dropped"] == 2
    assert block["blocked"] == 2 and drop["blocked"] == 0
    assert block["out"] == drop["out"] == 1
    # 分流判据：至少两个维度不同
    diff = [k for k in block if block[k] != drop[k]]
    print(f"[5] 差异维度 = {diff}")
    assert len(diff) >= 2


# ================================================================== 6. 订阅项冲突 fail-closed
def test_subscription_backpressure_must_match_stream_contract() -> None:
    """S9 · 正向：订阅项写与契约一致的策略 → 接受；反例：写不一致 → ValueError。"""
    bus = Bus()
    bus.declare({"name": "s", "schema": "X", "payloadSemantics": "snapshot", "capacity": 4, "backpressure": "block"})
    bus.subscribe("b1", "s", "block")  # 复述契约：接受
    bus.subscribe("b1", "s", None)  # 不写：接受
    print(f"[6-正向] subscribers = {bus.subscribers('s')}")
    assert bus.subscribers("s") == ["b1"]

    try:
        bus.subscribe("b2", "s", "drop")
    except ValueError as exc:
        print(f"[6-反例] 冲突被拒绝: {exc}")
    else:  # pragma: no cover
        raise AssertionError("订阅背压与流契约冲突时必须拒绝")
    assert bus.subscribers("s") == ["b1"], "被拒绝的订阅不许登记"


# ================================================================== 7. pending_block 入快照并可恢复
def _env(seq: int) -> dict:
    """最小事件信封（E6：不可变、可共享）。"""
    return {"seq": seq, "category": "Event", "kind": "E", "payload": {"i": seq}}


def test_pending_block_survives_engine_snapshot_and_restore() -> None:
    """S9 · 正向（引擎级，不是 Bus 自洽）：pending_block 非空时 Engine.snapshot()
    → 新引擎 Engine.restore() → 事件仍在、快照树摘要逐字节一致、续跑能投递。"""
    import json

    engine, producer, consumer = make_engine("block", capacity=1, produce_n=3)
    fire(engine)
    before_stats = engine.bus.stats()["tiny"]
    print(f"[7-正向] 快照前 tiny stats = {before_stats}")

    snapshot = engine.snapshot()
    before_digest = engine.snapshots.tree_digest()
    print(f"[7-正向] 快照后 tree_digest = {before_digest[:16]}")
    print(f"[7-正向] 快照记录 body_id = {[r['body_id'] for r in snapshot]}")
    assert any(r["body_id"] == BUS_SNAPSHOT_ID for r in snapshot), "总线状态必须进快照树"
    bus_blob = engine.snapshots.get(BUS_SNAPSHOT_ID).decode("utf-8")
    print(f"[7-正向] 总线快照含 pending = {json.loads(bus_blob)['streams']['tiny']['pending_block']}")

    # 起一个**全新引擎**（新的 Bus / Timer / SnapshotStore 都从空开始），只靠恢复
    engine2, producer2, consumer2 = make_engine("block", capacity=1, produce_n=3)
    engine2.snapshots = engine.snapshots  # 同一棵快照树 = 落盘再读回
    engine2.restore()
    print(f"[7-正向] 恢复后 tiny stats = {engine2.bus.stats()['tiny']}")

    assert engine2.bus.stats()["tiny"]["pending"] == 2, "pending_block 必须真的恢复"
    assert [e["payload"]["i"] for e in engine2.bus.streams["tiny"].pending_block] == [1, 2]
    assert engine2.snapshots.tree_digest() == before_digest, "快照树摘要逐字节一致"

    # 续跑：恢复出来的 pending 能被继续投递出去（不是死数据）
    for _ in range(3):
        engine2.deliver()
    print(f"[7-正向] 续跑后 cons 收到 = {[e['payload']['i'] for e in consumer2.seen]}")
    assert len(consumer2.seen) == 3, "恢复后必须能继续把被阻塞的事件送出去"

    # 反例：不接总线的旧引擎快照 —— 只存 body.state，pending 全丢
    e3, p3, c3 = make_engine("block", capacity=1, produce_n=3)
    fire(e3)
    body_only = {bid: json.dumps(b.state, sort_keys=True) for bid, b in e3.bodies.items()}
    print(f"[7-反例] 仅 body 状态的快照键 = {sorted(body_only)}")
    assert BUS_SNAPSHOT_ID not in body_only, "旧实现只有 body 状态，pending_block 无处安放"
    assert e3.bus.stats()["tiny"]["pending"] == 2
    # 仅恢复 body 状态（模拟旧行为）→ 新引擎的 pending 仍为空 → 相当于丢件
    e4, p4, c4 = make_engine("block", capacity=1, produce_n=3)
    for bid, raw in body_only.items():
        e4.bodies[bid].state = json.loads(raw)
    print(f"[7-反例] 仅恢复 body 后 tiny stats = {e4.bus.stats()['tiny']}")
    assert e4.bus.stats()["tiny"]["pending"] == 0, "只恢复 body.state 会把在途事件丢掉"
    assert list(e4.bus.streams["tiny"].pending_block) == []


# ================================================================== 9. 旧快照向后兼容
def test_legacy_snapshot_without_bus_key_is_skipped_silently() -> None:
    """S9 · 反例钉死：**旧快照**（不含 `$bus` 键）恢复时是「静默跳过」而不是报错。

    这是向后兼容的代价：旧快照仍会丢 pending_block。必须显式钉住，
    否则「能恢复」会被误读成「所有快照都能恢复队列」。
    """
    import json

    engine, producer, consumer = make_engine("block", capacity=1, produce_n=3)
    fire(engine)
    assert engine.bus.stats()["tiny"]["pending"] == 2

    # 模拟旧格式快照：只有 body 状态，没有 $bus
    legacy = SnapshotStore()
    for bid, body in engine.bodies.items():
        legacy.put(bid, json.dumps(body.state, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8"), str(body.version))
    print(f"[9] 旧快照树 ids = {legacy.ids()}")
    assert BUS_SNAPSHOT_ID not in legacy.ids()

    e2, p2, c2 = make_engine("block", capacity=1, produce_n=3)
    e2.snapshots = legacy
    restored = e2.restore()  # 不报错
    print(f"[9] 旧快照 restore() 返回值 keys = {sorted(restored)}")
    print(f"[9] 旧快照恢复后 tiny stats = {e2.bus.stats()['tiny']}")
    assert BUS_SNAPSHOT_ID not in restored, "$bus 不该被当成 body 返回"
    assert e2.bus.stats()["tiny"]["pending"] == 0, "旧快照恢复后 pending 仍为 0（旧行为）"

    # 对照：新格式快照能恢复出 pending
    e3, p3, c3 = make_engine("block", capacity=1, produce_n=3)
    fire(e3)
    e3.snapshot()
    e4, p4, c4 = make_engine("block", capacity=1, produce_n=3)
    e4.snapshots = e3.snapshots
    e4.restore()
    print(f"[9] 新格式快照恢复后 tiny stats = {e4.bus.stats()['tiny']}")
    assert e4.bus.stats()["tiny"]["pending"] == 2
    assert e2.bus.stats()["tiny"]["pending"] != e4.bus.stats()["tiny"]["pending"], "新旧格式必须可区分"


# ================================================================== 10. E6 引用语义的边界
def test_e6_reference_identity_does_not_survive_snapshot_boundary() -> None:
    """S9 · 反例钉死：E6「事件同引用」在**同一轮 fan-out** 内成立，
    但跨「快照→恢复」边界**不成立**（恢复出来是等值的新 dict）。

    如实记录，不含糊：json.dumps/loads 必然复制对象。
    """
    import json

    # 正向：同一轮 fan-out 内两个订阅者拿到同一对象
    bus = Bus()
    bus.declare({"name": "a", "schema": "X", "payloadSemantics": "snapshot"})
    engine = Engine(bus=bus, timer=TimerHeap(), snapshots=SnapshotStore(), clock=lambda: 0.0)
    c1, c2 = Consumer("c1"), Consumer("c2")
    engine.add_body(c1)
    engine.add_body(c2)
    bus.subscribe("c1", "a")
    bus.subscribe("c2", "a")
    engine.publish("a", engine._envelope("Event", "E", "x", {"k": 1}, 0.0))
    engine.deliver()
    print(f"[10-正向] 同轮 fan-out 同引用 = {c1.seen[0] is c2.seen[0]}")
    assert c1.seen[0] is c2.seen[0]

    # 反例：跨快照边界 → 不再是同一对象（等值但不是同一引用）
    e, p, c = make_engine("drop", capacity=8, produce_n=2)
    fire(e)
    before_obj = e.bus.streams["tiny"].buffer[0]
    print(f"[10-反例] 快照前 buffer[0] id={id(before_obj)} payload={before_obj['payload']}")
    e.snapshot()
    e.restore()
    after_obj = e.bus.streams["tiny"].buffer[0]
    print(f"[10-反例] 恢复后 buffer[0] id={id(after_obj)} payload={after_obj['payload']}")
    print(f"[10-反例] is={after_obj is before_obj}  ==={after_obj == before_obj}")
    assert after_obj == before_obj, "值必须一致"
    assert after_obj is not before_obj, "跨快照边界引用必然断裂（json 复制）"
    # 且恢复出来的确实是新 dict，不是原对象
    assert json.loads(json.dumps(before_obj)) == after_obj


# ================================================================== 8. E6 共享同一引用
def test_fanout_shares_the_same_event_object() -> None:
    """S9 · 正向：两个订阅者拿到的是同一个事件对象（E6 不复制 payload）。"""
    bus = Bus()
    bus.declare({"name": "a", "schema": "X", "payloadSemantics": "snapshot"})
    engine = Engine(bus=bus, timer=TimerHeap(), snapshots=SnapshotStore(), clock=lambda: 0.0)
    c1, c2 = Consumer("c1"), Consumer("c2")
    engine.add_body(c1)
    engine.add_body(c2)
    bus.subscribe("c1", "a")
    bus.subscribe("c2", "a")
    engine.publish("a", engine._envelope("Event", "E", "x", {"k": 1}, 0.0))
    engine.deliver()
    print(f"[8-正向] 两订阅者收到条数 = {len(c1.seen)}, {len(c2.seen)}; 同一对象 = {c1.seen[0] is c2.seen[0]}")
    assert c1.seen[0] is c2.seen[0]

    # 反例：两个订阅者拿到的不是两份拷贝
    assert c1.seen[0] is not dict(c2.seen[0]), "必须是同一引用，不是等值拷贝"


# ================================================================== 11. 恒等式跨 drain 成立
def test_accounting_identity_holds_across_drain() -> None:
    """S9 · lead 缺陷 1：恒等式 sent+pending+dropped == pushed 必须在 drain 前后都成立。

    修前：cap=4 推 5 条 → push 后 sent=4 blocked=1（和=5）；
          next_batch() 后 sent=5 blocked=1（和=6 ≠ 5）→ 破账。
    修后：恒等式用 pending（而非 blocked），drain 只是 sent+1/pending-1 的内部转移。
    """
    bus = Bus()
    bus.declare({"name": "s", "schema": "X", "payloadSemantics": "snapshot", "capacity": 4, "backpressure": "block"})
    for i in range(5):
        bus.publish("s", {"i": i})
    before = bus.stats()["s"]
    print(f"[11] push 后   stats = {before}")
    print(f"[11] push 后   sent+pending+dropped = {before['sent'] + before['pending'] + before['dropped']}  pushed={before['pushed']}")
    assert before["sent"] + before["pending"] + before["dropped"] == before["pushed"] == 5

    bus.next_batch()
    after = bus.stats()["s"]
    print(f"[11] drain 后  stats = {after}")
    print(f"[11] drain 后  sent+pending+dropped = {after['sent'] + after['pending'] + after['dropped']}  pushed={after['pushed']}")
    assert after["sent"] + after["pending"] + after["dropped"] == after["pushed"] == 5, "drain 后恒等式不许破"
    assert after["pushed"] == before["pushed"], "pushed 只随 push 增长"
    assert after["promoted"] == 1 and after["sent"] == 5 and after["pending"] == 0

    # 反例：旧口径 sent+blocked+dropped 在 drain 后确实破账（证明上面不是恒真）
    naive = after["sent"] + after["blocked"] + after["dropped"]
    print(f"[11-反例] 旧口径 sent+blocked+dropped = {naive}（≠ 5，故不可用作恒等式）")
    assert naive != after["pushed"], "旧口径在 drain 后必然破账"


# ================================================================== 12. pending_block 有界（I14）
def test_pending_block_is_bounded() -> None:
    """S9 · lead 缺陷 2：pending_block 必须有界（I14 ∀s:|Q_s| ≤ cap_s），不能无界增长。

    修前：cap=4 推 10000 条 block → buffer=4, pending_block=9996（无界，违反 I14）。
    修后：pending_capacity = capacity，超出后溢出拒绝并记 overflow，dropped 累加。
    """
    bus = Bus()
    bus.declare({"name": "s", "schema": "X", "payloadSemantics": "snapshot", "capacity": 4, "backpressure": "block"})
    for i in range(10000):
        bus.publish("s", {"i": i})
    row = bus.stats()["s"]
    print(f"[12] block cap=4 推 10000 条 → {row}")
    assert row["pending"] == 4, f"pending_block 必须有界（=capacity），拿到 {row['pending']}"
    assert row["pending"] <= row["pending_capacity"] == row["capacity"]
    assert row["queued"] <= row["capacity"]
    print(f"[12] 在途总量 = {row['queued'] + row['pending']} ≤ 2*capacity = {2 * row['capacity']}")
    assert row["queued"] + row["pending"] <= 2 * row["capacity"]
    assert row["overflow"] == 10000 - 4 - 4, f"溢出计数 = {row['overflow']}"
    assert row["sent"] + row["pending"] + row["dropped"] == row["pushed"] == 10000
    assert row["dropped"] == row["overflow"], "溢出即拒绝投递（有界优先于不丢件）"

    # 反例：drop 策略同场景也有界，且无 overflow 概念（直接 dropped）
    b2 = Bus()
    b2.declare({"name": "s", "schema": "X", "payloadSemantics": "snapshot", "capacity": 4, "backpressure": "drop"})
    for i in range(10000):
        b2.publish("s", {"i": i})
    row2 = b2.stats()["s"]
    print(f"[12-反例] drop cap=4 推 10000 条 → {row2}")
    assert row2["pending"] == 0 and row2["queued"] == 4
    assert row2["dropped"] == 10000 - 4 and row2["overflow"] == 0
    assert row2["sent"] + row2["pending"] + row2["dropped"] == row2["pushed"] == 10000


# ================================================================== 13. 订阅表随快照恢复
def test_subscriptions_survive_snapshot_restore() -> None:
    """S9 · lead 缺陷 3：restore_state() 必须恢复 subscriptions，否则恢复后谁都收不到事件。

    修前：restore 后 subscriptions == {}（快照里是 {'s': ['bodyA']}）→ deliver 空转。
    """
    bus = Bus()
    bus.declare({"name": "s", "schema": "X", "payloadSemantics": "snapshot", "capacity": 4, "backpressure": "block"})
    bus.subscribe("bodyA", "s", "block")
    state = bus.snapshot_state()
    print(f"[13] 快照 subscriptions = {state['subscriptions']}")

    b2 = Bus()
    b2.declare({"name": "s", "schema": "X", "payloadSemantics": "snapshot", "capacity": 4, "backpressure": "block"})
    print(f"[13] 恢复前 subscriptions = {b2.subscriptions}")
    assert b2.subscribers("s") == []
    b2.restore_state(state)
    print(f"[13] 恢复后 subscriptions = {b2.subscriptions}")
    assert b2.subscribers("s") == ["bodyA"], "订阅表必须随快照恢复"

    # 恢复后确实能把事件投给订阅者（不是空转）
    b2.publish("s", _env(1))
    batch = b2.next_batch()
    print(f"[13] 恢复后 next_batch = {batch}")
    assert len(batch) == 1 and batch[0][0] == "s"

    # 反例：若订阅表不恢复（旧行为），deliver 就是空转
    b3 = Bus()
    b3.declare({"name": "s", "schema": "X", "payloadSemantics": "snapshot", "capacity": 4, "backpressure": "block"})
    b3.publish("s", _env(1))
    print(f"[13-反例] 未恢复订阅表的 subscribers('s') = {b3.subscribers('s')}")
    assert b3.subscribers("s") == [], "未恢复订阅表时无人接收（旧行为的空洞）"
    assert len(b3.next_batch()) == 1, "事件仍在队列里，但投不出去"

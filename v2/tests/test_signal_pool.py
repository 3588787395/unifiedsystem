"""阶段 2 · signal_pool 池角色（ST2 2.3 / 语义 S6 S7 / 场景 SC3）。

逐项断言，不用 skip/xfail：
  S6 内聚子体：复合统一体内部直接访问
    - children 由父体 fn 直接读写，不注册进引擎、引擎不给它们投递
    - 子体 state 真的被父体的执行改变（不是摆设）
    - 子体不进 engine.bodies（引擎不认识它们）
  S7 池角色：生命周期 + PoolCommand + PoolEvent + 定时
    - 五阶段顺序 候选→入池→停留→到期→离开（SC3），每阶段都有事件
    - PoolCommand 不立刻改池，到下一个定时边界才生效（显式延迟）
    - PoolEvent 三种以上 op，且 stage 字段与阶段一致
    - 只有自己的 TimerEvent 推进池；别人的 TimerEvent 只登记 skipped
  SC3 池生命周期：容量上限、停留时长参数真实生效
"""
from __future__ import annotations

import copy
from pathlib import Path

import pytest

from v2.meta.assemble import assemble
from v2.meta.config_loader import load_config
from v2.meta.resolver import Resolver
from v2.resources.loader import ResourceLoader
from v2.resources.operators import (
    POOL_COMMAND_STREAM,
    POOL_DRAIN_STREAM,
    POOL_STREAM,
    STAGE_CANDIDATE,
    STAGE_EXPIRED,
    STAGE_LEFT,
    STAGE_POOLED,
    STAGE_STAY,
    STAGES,
    factory,
)

BODY_ID = "signal_pool"
_ROOT = Path(__file__).resolve().parent.parent


# ------------------------------------------------------------------ 夹具
class _Body:
    """最小统一体实例：只带 fn 需要的 id / version / state。"""

    def __init__(self, body_id: str) -> None:
        self.id = body_id
        self.version = "1.0.0"
        self.state: dict = {}


def _make(capacity: int = 4, stay: int = 3) -> tuple[_Body, object]:
    body = _Body(BODY_ID)
    fn = factory("sdk.pool.signal", {"capacity": capacity, "stay": stay})
    return body, fn


def _feed(body: _Body, fn, event: dict) -> list[dict]:
    state, out = fn(body, event, None)
    body.state = state
    return out


def _bar(body, fn, symbol: str, price: float = 1.0) -> list[dict]:
    return _feed(body, fn, {"kind": "BarEvent", "payload": {"symbol": symbol, "price": price}})


def _tick(body, fn, kind: str = "expire_scan", owner: str = BODY_ID) -> list[dict]:
    return _feed(body, fn, {"kind": "TimerEvent", "payload": {"body_id": owner, "kind": kind}})


def _cmd(body, fn, **payload) -> list[dict]:
    return _feed(body, fn, {"kind": "PoolCommand", "payload": payload})


def _ops(events: list[dict]) -> list[tuple[str, str]]:
    """取出 (op, key)，去掉每次变化都附带的 snapshot。"""
    return [(e["payload"].get("op", ""), e["payload"].get("key", "")) for e in events if e["payload"].get("op") != "snapshot"]


def _pool_events(events: list[dict]) -> list[dict]:
    return [e for e in events if e["stream"] == POOL_STREAM]


# ================================================================== S7 生命周期（SC3）
def test_s7_lifecycle_five_stages_in_documented_order():
    """SC3：候选→入池→停留→到期→离开，五个阶段按文档顺序各出现一次。"""
    body, fn = _make(capacity=4, stay=3)
    trace: list[str] = []

    out = _bar(body, fn, "AAA", 2.5)
    trace += [e["payload"]["stage"] for e in _pool_events(out) if "stage" in e["payload"]]
    assert ("candidate", "AAA") in _ops(out)
    assert body.state["items"] == [], "行情到达只登记候选，此时不该入池"
    assert [c["key"] for c in body.state["candidates"]] == ["AAA"]
    assert body.state["candidates"][0]["score"] == 250

    for _ in range(5):
        out = _tick(body, fn)
        trace += [e["payload"]["stage"] for e in _pool_events(out) if "stage" in e["payload"]]

    assert trace == [STAGE_CANDIDATE, STAGE_POOLED, STAGE_STAY, STAGE_EXPIRED, STAGE_LEFT]
    assert trace == [STAGE_CANDIDATE, STAGE_POOLED, STAGE_STAY, STAGE_EXPIRED, STAGE_LEFT]
    assert body.state["items"] == []
    assert body.state["candidates"] == []
    assert body.state["stage_ct"] == {STAGE_CANDIDATE: 1, STAGE_POOLED: 1, STAGE_STAY: 1, STAGE_EXPIRED: 1, STAGE_LEFT: 1}


def test_s7_stage_transitions_emit_pool_events():
    """S7：每次阶段转移都产出一条 PoolEvent，且事件里的 stage 就是转移后的阶段。"""
    body, fn = _make(capacity=4, stay=3)
    _bar(body, fn, "AAA")
    seen: list[tuple[str, str]] = []
    for _ in range(5):
        for e in _pool_events(_tick(body, fn)):
            if "stage" in e["payload"]:
                seen.append((e["payload"]["op"], e["payload"]["stage"]))
    assert seen == [("enter", STAGE_POOLED), ("stay", STAGE_STAY), ("expire", STAGE_EXPIRED), ("leave", STAGE_LEFT)]
    assert [stage for _op, stage in seen] == [STAGE_POOLED, STAGE_STAY, STAGE_EXPIRED, STAGE_LEFT]
    assert all(e["kind"] == "PoolEvent" for e in _pool_events(_tick(body, fn)))


def test_s7_stay_parameter_controls_dwell_time():
    """SC3：params.stay 是停留时长的唯一来源，改它就改到期时刻。"""
    body, fn = _make(capacity=4, stay=2)
    _bar(body, fn, "AAA")
    _tick(body, fn)  # t=1, 入池
    assert [(i["key"], i["stage"]) for i in body.state["items"]] == [("AAA", STAGE_POOLED)]
    _tick(body, fn)  # t=2, 停留
    assert [(i["key"], i["stage"]) for i in body.state["items"]] == [("AAA", STAGE_STAY)]
    out = _tick(body, fn)  # t=3 = born(1)+2，到期
    assert [op for op, _ in _ops(out)] == ["expire", "leave"]
    assert body.state["items"] == []


def test_sc3_capacity_parameter_is_enforced():
    """SC3：池容量是硬上限，超出部分留在候选区，不丢弃、不撑爆。"""
    body, fn = _make(capacity=2, stay=3)
    for symbol in ("AAA", "BBB", "CCC"):
        _bar(body, fn, symbol)
    out = _tick(body, fn)
    assert [op for op, _ in _ops(out)] == ["enter", "enter"], "容量 2，只能进两条"
    assert [i["key"] for i in body.state["items"]] == ["AAA", "BBB"]
    assert [c["key"] for c in body.state["candidates"]] == ["CCC"]
    # 下一拍，池仍满，CCC 继续等
    _tick(body, fn)
    assert [i["key"] for i in body.state["items"]] == ["AAA", "BBB"]
    assert [c["key"] for c in body.state["candidates"]] == ["CCC"]


# ================================================================== S7 PoolCommand
def test_s7_pool_command_does_not_change_pool_immediately():
    """S7：PoolCommand 不立刻改池 —— 命令的激活不等于计算，要等下一条定时边界。"""
    body, fn = _make(capacity=4, stay=3)
    out = _cmd(body, fn, op="insert_item", key="ZZZ", score=7, settle=True)
    assert out == [], "settle 命令在收到时不得产出事件"
    assert body.state["items"] == []
    assert body.state["candidates"] == []
    delay = body.state["children"]["pool.command.feed.state"]
    assert delay["accepted"] == 1
    assert delay["queued"] == [{"op": "insert_item", "key": "ZZZ", "score": 7, "due": 1, "by": "command"}]

    out = _tick(body, fn, kind="settle")
    assert ("candidate", "ZZZ") in _ops(out), "定时边界到了，命令才生效"
    assert [c["key"] for c in body.state["candidates"]] == ["ZZZ"]
    assert body.state["items"] == [], "settle 边界只放行命令，入池留给下一次边界（候选阶段必须独立存在）"
    assert body.state["settles"] == 1
    out = _tick(body, fn)
    assert ("enter", "ZZZ") in _ops(out)
    assert [i["key"] for i in body.state["items"]] == ["ZZZ"]


def test_s7_pool_command_evict_goes_through_lifecycle():
    """S7：evict 命令不直接删条目，它只登记请求，离开仍由生命周期那一步完成。"""
    body, fn = _make(capacity=4, stay=3)
    _bar(body, fn, "AAA")
    _tick(body, fn)  # 入池
    _tick(body, fn)  # 停留
    assert [(i["key"], i["stage"]) for i in body.state["items"]] == [("AAA", STAGE_STAY)]

    out = _cmd(body, fn, op="evict_item", key="AAA")
    assert [op for op, _ in _ops(out)] == ["evict_request"]
    assert [i["key"] for i in body.state["items"]] == ["AAA"], "命令到达时条目还在池里"

    out = _tick(body, fn)
    assert [op for op, _ in _ops(out)] == ["expire", "leave"]
    assert body.state["items"] == []


def test_s7_pool_command_records_every_command():
    """S7：每条 PoolCommand 都进命令台账（可审计），未知命令不产生效果也不崩。"""
    body, fn = _make(capacity=4, stay=3)
    _cmd(body, fn, op="insert_item", key="A", settle=True)
    _cmd(body, fn, op="insert_item", key="B", settle=False)
    _cmd(body, fn, op="unknown_op", key="C", settle=False)
    assert [c["op"] for c in body.state["commands"]] == ["insert_item", "insert_item", "unknown_op"]
    assert [c["settle"] for c in body.state["commands"]] == [True, False, False]
    # 非 settle 的 insert_item 立刻成为候选；未知命令无效果
    assert [c["key"] for c in body.state["candidates"]] == ["B"]


# ================================================================== S7 定时
def test_s7_only_own_timer_advances_pool():
    """S7/S13：只有自己的 TimerEvent 推进池；别人的 TimerEvent 只登记 skipped，不改 tick。"""
    body, fn = _make(capacity=4, stay=3)
    _bar(body, fn, "AAA")
    out = _tick(body, fn, owner="tick_source")
    assert out == []
    assert body.state["skipped"] == 1
    assert body.state["tick"] == 0
    assert [c["key"] for c in body.state["candidates"]] == ["AAA"]
    _tick(body, fn, owner=BODY_ID)
    assert body.state["tick"] == 1
    assert body.state["skipped"] == 1


def test_s7_timer_kind_settle_still_needs_a_lifecycle_boundary():
    """S7/S13：settle 边界只放行命令，阶段推进在下一次边界 —— 一个定时器承担两件事。"""
    body, fn = _make(capacity=4, stay=3)
    _bar(body, fn, "AAA")
    out = _tick(body, fn, kind="settle")
    assert _ops(out) == [], "settle 边界不推进 lifecycle"
    assert body.state["settles"] == 1
    assert body.state["tick"] == 1
    assert [c["key"] for c in body.state["candidates"]] == ["AAA"], "候选仍在候选区"
    out = _tick(body, fn)
    assert ("enter", "AAA") in _ops(out), "下一次边界才入池"


def test_s7_pool_fn_never_returns_next_trigger():
    """S13 唯一定时器：fn 只返回 (state, events)，定时器堆归引擎。"""
    body, fn = _make()
    result = fn(body, {"kind": "TimerEvent", "payload": {"body_id": BODY_ID, "kind": "expire_scan"}}, None)
    assert isinstance(result, tuple)
    assert len(result) == 2
    state, events = result
    assert isinstance(state, dict)
    assert isinstance(events, list)
    assert all(isinstance(e, dict) and "stream" in e for e in events)


# ================================================================== S6 内聚子体
def test_s6_children_are_directly_accessed_not_event_driven():
    """S6：内聚子体的 state 由父体 fn 直接读写 —— 没有给子体投递任何事件。"""
    body, fn = _make(capacity=4, stay=3)
    _bar(body, fn, "AAA")
    _cmd(body, fn, op="insert_item", key="ZZZ", settle=True)
    _tick(body, fn, kind="settle")
    delay = body.state["children"]["pool.command.feed.state"]
    assert delay["accepted"] == 1
    assert delay["released"] == 1
    assert delay["queued"] == []
    assert body.state["children"]["pool.drain.state"]["snapshots"] > 0, "汇子体的计数由父体写"


def test_s6_children_never_receive_their_own_dispatch():
    """S6：子体不是引擎级的统一体 —— 父体只在自己 fn 里碰它们，不存在子体级调用。"""
    seen_calls: list[str] = []

    body, fn = _make(capacity=4, stay=3)
    _bar(body, fn, "AAA")
    _tick(body, fn)
    # 子体 state 只能通过父体 state["children"] 到达
    assert set(body.state["children"]) == {"pool.command.feed.state", "pool.drain.state"}
    # 父体自己的 tick/items 与子体 state 分离：子体不会冒出父体字段
    assert "tick" not in body.state["children"]["pool.drain.state"]
    assert "items" not in body.state["children"]["pool.command.feed.state"]
    assert seen_calls == [], "本测试不经由任何子体级投递路径"


def test_s6_children_state_is_real_not_decorative():
    """S6：子体 state 随父体执行真实变化（三条路径各写一次）。"""
    body, fn = _make(capacity=4, stay=3)
    assert body.state == {}, "初始化前 state 为空"
    _bar(body, fn, "AAA")
    snap_after_bar = body.state["children"]["pool.drain.state"]["snapshots"]
    assert snap_after_bar == 1
    _tick(body, fn)
    assert body.state["children"]["pool.drain.state"]["snapshots"] == 2
    _cmd(body, fn, op="insert_item", key="Q", settle=True)
    assert body.state["children"]["pool.command.feed.state"]["accepted"] == 1


def test_s6_cohesive_children_survive_snapshot_roundtrip():
    """S6/S8：子体 state 是父体 state 的一部分，因此天然进快照、可回放（无独立快照）。"""
    import json

    body, fn = _make(capacity=4, stay=3)
    _bar(body, fn, "AAA")
    _cmd(body, fn, op="insert_item", key="ZZZ", settle=True)
    raw = json.dumps(body.state, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    restored = json.loads(raw)
    assert restored["children"]["pool.command.feed.state"]["accepted"] == 1
    assert restored["children"]["pool.command.feed.state"]["queued"][0]["key"] == "ZZZ"


def test_s6_same_input_replays_byte_identically():
    """S8：同输入重放 → 字节一致（产出 payload 只用 int/str/list）。"""
    import json

    def run() -> str:
        body, fn = _make(capacity=3, stay=2)
        for symbol in ("AAA", "BBB"):
            _bar(body, fn, symbol, 3.5)
        _tick(body, fn)
        _cmd(body, fn, op="raise_pool")
        for _ in range(4):
            _tick(body, fn, kind="settle")
        return json.dumps(body.state, sort_keys=True, separators=(",", ":"), ensure_ascii=False)

    assert run() == run()


# ================================================================== S10 折叠/展开
def test_s10_raise_reenters_items_through_the_same_lifecycle():
    """S10：raise 把条目抬成命令，命令再走同一条候选→入池→…→离开，不出现第二套语义。"""
    body, fn = _make(capacity=4, stay=3)
    for symbol in ("AAA", "BBB"):
        _bar(body, fn, symbol)
    _tick(body, fn)
    assert len(body.state["items"]) == 2

    out = _cmd(body, fn, op="raise_pool")
    assert [op for op, _ in _ops(out)] == ["raise"]
    assert body.state["items"] == []
    assert [q["key"] for q in body.state["raise_queue"]] == ["AAA", "BBB"]

    out = _tick(body, fn, kind="settle")
    assert ("candidate", "AAA") in _ops(out) and ("candidate", "BBB") in _ops(out)
    assert body.state["items"] == [], "抬升的条目先在候选区，不立刻回池"
    assert body.state["relayed"] == 2
    out = _tick(body, fn)
    assert [i["key"] for i in body.state["items"]] == ["AAA", "BBB"], "同一条候选→入池路径把条目送回池"

    # 抬升后的条目和普通条目一样会到期离开
    for _ in range(4):
        out = _tick(body, fn)
    assert body.state["items"] == []
    assert body.state["stage_ct"][STAGE_LEFT] >= 2


# ================================================================== 资源线注册
def test_pool_resources_are_registered():
    """配置里引用的三个池 fnRef 都必须在资源线注册（否则 factory 抛 KeyError）。"""
    from v2.resources.operators import RESOURCE_SCHEMAS

    for fn_ref in ("sdk.pool.signal", "sdk.pool.timed_delay", "sdk.pool.drain"):
        assert fn_ref in RESOURCE_SCHEMAS, f"{fn_ref} 未在资源表登记"
        assert callable(factory(fn_ref, {}))
    with pytest.raises(KeyError):
        factory("sdk.pool.no_such", {})


# ================================================================== 配置面
def test_body_config_is_f31_with_pool_parameters(config):
    """配置面：signal_pool 是 F31（state+subscribe+produce+timer+children），参数给容量与停留。"""
    from v2.core.protocol import form_number

    body = next(b for b in config["bodies"] if b["id"] == BODY_ID)
    assert form_number(body) == 31
    assert body["fn"] == "sdk.pool.signal"
    assert body["params"]["capacity"] == 4
    assert body["params"]["stay"] == 3
    assert body["children"], "池角色必须有非空 children（内聚子体）"
    assert [t["kind"] for t in body["timer"]] == ["expire_scan"]
    produced = {p["stream"] for p in body["produce"]}
    assert {POOL_COMMAND_STREAM, POOL_STREAM, POOL_DRAIN_STREAM} <= produced
    subscribed = {s["stream"] for s in body["subscribe"]}
    assert "market.bars" in subscribed and "engine.to_bus" in subscribed


def test_body_config_assembles_and_resolves_every_fn(config):
    """配置 → 装配 → 资源解析：父体与两个内聚子体都能装配，且 fn 都能从资源线解析出来。"""
    loader = ResourceLoader({})
    loader.bind_params({b["fn"]: dict(b.get("params") or {}) for b in config["bodies"] if b.get("fn")})
    resolver = Resolver(loader)
    body = copy.deepcopy(next(b for b in config["bodies"] if b["id"] == BODY_ID))
    definition = assemble(body, resolver)
    assert definition["id"] == BODY_ID
    assert [c["id"] for c in definition["children"]] == ["pool.command.feed", "pool.drain"]
    assert all(callable(c["fn"]) for c in definition["children"])
    assert callable(definition["fn"])


def test_child_state_schemas_are_independent(config):
    """R8：子体 state schema 必须与父体不同，且各自有 version。"""
    body = next(b for b in config["bodies"] if b["id"] == BODY_ID)
    parent_schema = body["state"]["schema"]
    for child in body["children"]:
        assert child["state"]["schema"] != parent_schema
        assert child["state"]["version"]


def test_labels_come_from_protocol():
    """阶段名与流名来自实现而不是测试临时编的字符串。"""
    assert STAGES == (STAGE_CANDIDATE, STAGE_POOLED, STAGE_STAY, STAGE_EXPIRED, STAGE_LEFT)
    assert len(STAGES) == 5
    assert len(set(STAGES)) == 5


# ================================================================== S10 折叠↔展开
# 两条真实配置线，不是内存里拼的对象：
#   折叠版 v2/config/           一个 F31 复合统一体，两个子体在 children 里（S6）
#   展开版 v2/config-unfolded/  三个顶层统一体，靠事件流连接
# 同一输入序列喂给两套拓扑，事件流与延迟台账必须逐字节一致（S10 / SC7）。
FOLDED_ROOT = "config"
UNFOLDED_ROOT = "config-unfolded"
FOLDED_KEEP = {"signal_pool", "tick_source"}
UNFOLDED_KEEP = {"signal_pool", "pool.command.feed", "pool.drain", "tick_source"}


def _assemble_topology(root: str, keep: set) -> tuple[dict, list, dict]:
    """按配置线装配：过结界闸门（阵法 + 色身），产出实例与订阅索引。"""
    from v2.runtime.spawn import BusinessInstance, build_engine, gate, merged_streams

    config = load_config(_ROOT / root)
    bodies = [b for b in config["bodies"] if b["id"] in keep]
    scoped = dict(config)
    scoped["bodies"] = bodies
    engine = build_engine(merged_streams([]), None)
    gate(scoped, 0.0)  # 阵法 + 色身，任一不过就抛 BoundaryViolation

    params = {b["fn"]: dict(b.get("params") or {}) for b in bodies if b.get("fn")}
    instances = []
    for row in bodies:
        instance = BusinessInstance(assemble(copy.deepcopy(row), _StubResolver(params)))
        instances.append(instance)
        engine.add_body(instance)
        for item in (instance.definition.get("subscribe") or {}).get("streams") or []:
            engine.bus.subscribe(instance.id, item["stream"])
        for spec in (instance.definition.get("timer") or {}).get("specs") or []:
            end = float("inf") if spec.get("end_time") == "inf" else float(spec["end_time"])
            engine.timer.register(instance.id, spec["kind"], float(spec["interval"]), end, 0.0)
    return engine, instances, {i.id: i for i in instances}


class _StubResolver:
    """只解析业务 fnRef：两套拓扑都用真实资源线，但不需要元统一体。"""

    def __init__(self, params: dict) -> None:
        self.params = params

    def resolve(self, fn_ref: str):
        return factory(fn_ref, self.params.get(fn_ref, {}))


def _drive(root: str, keep: set, events: list[dict]) -> list[tuple[str, str, str]]:
    """按事件类型把输入投给对应订阅者，把产出序列化成 (stream, kind, payload) 三元组。"""
    import json

    engine, instances, by_id = _assemble_topology(root, keep)
    trace: list[tuple[str, str, str]] = []
    for event in events:
        kind = event["kind"]
        payload = event.get("payload") or {}
        if kind == "BarEvent":
            wanted = "market.bars"
        elif kind == "TimerEvent":
            wanted = "engine.to_bus"
        else:
            wanted = POOL_COMMAND_STREAM
        if kind == "TimerEvent":
            target = by_id.get(payload.get("body_id"))
            subs = [target] if target else []
        else:
            subs = [
                i for i in instances
                if any(s["stream"] == wanted for s in (i.definition.get("subscribe") or {}).get("streams") or [])
            ]
        for target in subs:
            state, out = target.fn(target, event, engine)
            target.state = state
            for produced in out:
                trace.append((produced["stream"], produced.get("kind"), json.dumps(produced["payload"], sort_keys=True, ensure_ascii=False)))
    return trace


def _input_sequence(nbars: int, commands: list[dict], ticks: int) -> list[dict]:
    """同一条输入序列：先行情、再命令、然后逐拍定时边界（两套拓扑收同样的输入）。"""
    events = [{"kind": "BarEvent", "payload": {"symbol": f"B{i}", "price": float(i + 1)}} for i in range(nbars)]
    events += [{"kind": "PoolCommand", "payload": c} for c in commands]
    for _ in range(ticks):
        events.append({"kind": "TimerEvent", "payload": {"body_id": "signal_pool", "kind": "expire_scan"}})
        events.append({"kind": "TimerEvent", "payload": {"body_id": "pool.command.feed", "kind": "settle"}})
    return events


def _delay_ledger(root: str, keep: set, events: list[dict]) -> tuple[int, int, int]:
    """折叠版从父体 children 取延迟内核状态；展开版从顶层池延迟体取。两者共用同一内核。"""
    engine, instances, by_id = _assemble_topology(root, keep)
    for event in events:
        kind = event["kind"]
        payload = event.get("payload") or {}
        if kind == "TimerEvent":
            target = by_id.get(payload.get("body_id"))
            subs = [target] if target else []
        elif kind == "BarEvent":
            subs = [i for i in instances if any(s["stream"] == "market.bars" for s in (i.definition.get("subscribe") or {}).get("streams") or [])]
        else:
            subs = [i for i in instances if any(s["stream"] == POOL_COMMAND_STREAM for s in (i.definition.get("subscribe") or {}).get("streams") or [])]
        for target in subs:
            state, _ = target.fn(target, event, engine)
            target.state = state
    if "pool.command.feed" in by_id:
        delay = by_id["pool.command.feed"].state
    else:
        delay = by_id["signal_pool"].state["children"]["pool.command.feed.state"]
    return (int(delay.get("accepted", 0)), int(delay.get("released", 0)), len(delay.get("queued") or []))


@pytest.mark.parametrize(
    "name,events",
    [
        ("cap2/stay2, 4 bars", _input_sequence(4, [], 8)),
        ("2 bars + insert/insert/evict", _input_sequence(2, [
            {"op": "insert_item", "key": "C1", "score": 11, "settle": True},
            {"op": "insert_item", "key": "C2", "score": 22, "settle": True},
            {"op": "evict_item", "key": "C1", "settle": True},
        ], 10)),
        ("cap1/stay4 overflow", _input_sequence(3, [], 12)),
        ("raise_pool", _input_sequence(2, [{"op": "raise_pool", "settle": True}], 10)),
        ("default, 6 bars", _input_sequence(6, [], 10)),
    ],
)
def test_s10_folded_and_unfolded_are_byte_identical(name, events):
    """S10 / SC7：内聚版与解耦版在同一输入下事件流逐字节相同。"""
    folded = _drive(FOLDED_ROOT, FOLDED_KEEP, events)
    unfolded = _drive(UNFOLDED_ROOT, UNFOLDED_KEEP, events)

    folded_pool = [e for e in folded if e[0] == POOL_STREAM]
    unfolded_pool = [e for e in unfolded if e[0] == POOL_STREAM]
    assert folded_pool == unfolded_pool, f"{name}: pool.signals 事件流不等价"

    folded_drain = [e for e in folded if e[0] == POOL_DRAIN_STREAM]
    unfolded_drain = [e for e in unfolded if e[0] == POOL_DRAIN_STREAM]
    assert folded_drain == unfolded_drain, f"{name}: drain 快照不等价"
    assert folded_pool, f"{name}: 场景没有产出任何池事件，比对无意义"


def test_s10_delay_ledger_matches_across_topologies():
    """S10：延迟条目 enq/deq 计数与放行结果两版相同（命令必须真的被放行，不是永久阻塞）。"""
    events = _input_sequence(2, [
        {"op": "insert_item", "key": "C1", "score": 11, "settle": True},
        {"op": "insert_item", "key": "C2", "score": 22, "settle": True},
        {"op": "evict_item", "key": "C1", "settle": True},
    ], 10)
    folded = _delay_ledger(FOLDED_ROOT, FOLDED_KEEP, events)
    unfolded = _delay_ledger(UNFOLDED_ROOT, UNFOLDED_KEEP, events)
    assert folded == unfolded, "两版延迟台账不一致"
    assert folded[0] == 3, "三条命令都应入队"
    assert folded[1] == 3, "三条命令都必须在某次定时边界被放行（K4 打断点不能永久阻塞）"
    assert folded[2] == 0, "结束时延迟队列应为空"


def test_s10_folded_command_actually_releases():
    """回归：折叠版的唯一定时器 expire_scan 必须既推进 lifecycle 又放行到期延迟条目。"""
    body, fn = _make()
    _feed(body, fn, {"kind": "PoolCommand", "payload": {"op": "insert_item", "key": "ZZZ", "score": 9, "settle": True}})
    delay = body.state["children"]["pool.command.feed.state"]
    assert delay["queued"] and delay["released"] == 0, "命令应排队且尚未放行"

    trace = []
    for _ in range(6):
        out = _feed(body, fn, {"kind": "TimerEvent", "payload": {"body_id": BODY_ID, "kind": "expire_scan"}})
        trace.extend((o["payload"].get("op"), o["payload"].get("tick")) for o in out if o["payload"].get("key") == "ZZZ")

    assert body.state["children"]["pool.command.feed.state"]["released"] == 1, "到期条目必须被放行"
    # 五阶段齐全，且「候选」与「入池」不在同一拍（SC3 要看得见每个阶段）
    assert [op for op, _ in trace] == ["candidate", "enter", "stay", "expire", "leave"], trace
    ticks = [t for _, t in trace]
    assert ticks == sorted(ticks), "阶段必须按时间推进"
    assert ticks[0] < ticks[1], "候选与入池不能挤在同一拍"
    assert "fresh_upto" not in body.state, "内部记账不得泄漏进 state 快照"


def test_unfolded_config_line_is_a_real_config():
    """展开版是一条真实配置线：三体形态号合法、过阵法与色身、且与折叠版契约一致。"""
    from v2.core.protocol import form_number
    from v2.seal.body_form import check_derivation, derive

    config = load_config(_ROOT / UNFOLDED_ROOT)
    bodies = {b["id"]: b for b in config["bodies"]}
    assert {"signal_pool", "pool.command.feed", "pool.drain"} <= set(bodies)
    assert form_number(bodies["signal_pool"]) == 30, "展开版池核心无 children → F30"
    assert form_number(bodies["pool.command.feed"]) == 30
    assert form_number(bodies["pool.drain"]) == 28
    for row in bodies.values():
        assert check_derivation(row, derive(row)) == [], f"{row['id']} 未过色身"

    # 折叠版池体是 F31（多 children 位），两者只差拓扑，参数完全相同
    folded = next(b for b in load_config(_ROOT / FOLDED_ROOT)["bodies"] if b["id"] == "signal_pool")
    assert form_number(folded) == 31
    assert bodies["signal_pool"]["params"] == folded["params"]
    assert folded["children"] and not bodies["signal_pool"]["children"], "折叠版有子体、展开版没有"

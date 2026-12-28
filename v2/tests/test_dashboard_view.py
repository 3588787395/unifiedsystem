"""阶段 2 · 视图统一体 `dashboard_view`（ST2 2.3 第 6 个统一体）。

================================================================================
第 0 节 · 文档溯源（逐字转抄，不是转述）
================================================================================

【dashboard_view 原文】
    docs/deepseek_txt_20261211_dccfef.txt L163：
        6. dashboard_view：视图统一体（覆盖：多流订阅、跨统一体事件流、UI 包可跑）

【UI/无UI 同源原文】
    同文件 L180：S15 UI/无UI 同源：同一执行计划两种产物
    同文件 L192：SC10 UI/无UI 同源：同一执行计划；快照互通
    同文件 L357：│ UI/无UI  │ 同源执行计划；差异只在是否编译进视图统一体 │
    同文件 L201：│ T2-7 │ UI/无UI 同源验证          │ 产物对比             │ 快照互通      │

【角色定位原文】
    同文件 L48：A3  统一体是唯一节点类型；算子/池/视图/源/设计/编译/校验是角色描述。
    同文件 L190：SC8  删除检验：删视图/删延迟/删池，其余仍编译运行

【陈词边界】
    「多流订阅」「跨统一体事件流」「UI 包可跑」三项各有原文用词，本文件逐项给出
    **可执行判据**，判据本身是本仓库的解读（原文没给判据形式），在下一节写明。
    原文**没有**规定 dashboard_view 的形态号、订阅哪几条流、帧载荷长什么样 ——
    这些是本文件的实现选择，报告里如实标注为"实现选择"而非"原文要求"。

================================================================================
第 1 节 · 三项职责的判据
================================================================================

  职责 1 多流订阅
      判据：本体 subscribe 上 ≥2 条流；且 fn 按**流的身份**分派（不按到达顺序），
            同一 kind 从不同流到达时落到不同视图格。
  职责 2 跨统一体事件流
      判据：视图帧里每一格都带 `source`（引擎信封里的产出者 id）与 `stream`（流名），
            且格内容 == 上游载荷逐字节相同（视图不计算、不改写、不聚合）。
            多个**不同**统一体（factor_calc / signal_pool / materializer / src.signal /
            exec.order / factor.perf / delay_feedback）的事件在同一张视图里并存。
  职责 3 UI 包可跑
      判据 (a) 有 UI：本体注册进引擎后真出帧（RenderFrame 落 dashboard.frames）；
      判据 (b) 无 UI：本体不注册时，**其余统一体的事件序列逐字节不变**
                 （两侧 sha256 相等）；且无 UI 臂自身可运行（同订阅、零产出）。
      判据 (c) 同源：同一份 state 形状在两种模式下一致（快照互通，SC10「快照互通」）。

  形态号判据：F28 = state16 + subscribe8 + produce4（推导见 v2/config/bodies/dashboard_view/body.yaml）。
"""  # noqa: E501
from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
from typing import Any, Callable

import pytest

from conftest import CONFIG_DIR
from v2 import pipeline
from v2.core.hash import canonical
from v2.core.protocol import form_is_legal, form_number
from v2.meta.assemble import BodyInstance, assemble, flatten, read_slots
from v2.meta.config_loader import declared_streams, load_config
from v2.meta.meta_body import MetaBody
from v2.meta.resolver import Resolver
from v2.resources import operators
from v2.resources.loader import ResourceLoader
from v2.runtime.spawn import BusinessInstance, build_engine, gate, merged_streams
from v2.seal.body_form import check_derivation, derive
from v2.seal.formation import walk
from v2.seeds.seed_core import load_seed, meta_seed_body, plan
from v2.terminal.server import ExportSink, TerminalBody

TICKS = 8
ROUNDS = 4
VIEW = "dashboard_view"
ROOT = Path(__file__).resolve().parent.parent.parent
ARTIFACT = ROOT / "v2" / "artifacts" / "dashboard_view.generated.txt"


# ================================================================== 夹具 / 工具
def base_config() -> dict[str, Any]:
    """当前主配置的深拷贝（原对象不动；本文件只在副本上做 UI/无UI 臂的增删）。"""
    return copy.deepcopy(load_config(CONFIG_DIR))


def without_view() -> dict[str, Any]:
    """无 UI 臂：把 dashboard_view 从配置里删掉（= 「未编译进视图统一体」）。"""
    config = base_config()
    assert any(b["id"] == VIEW for b in config["bodies"]), "主配置里必须有 dashboard_view"
    config["bodies"] = [b for b in config["bodies"] if b["id"] != VIEW]
    return config


def replace_view_with_ledger() -> dict[str, Any]:
    """无 UI 臂（对照）：保留视图的订阅与 state 形状，只把 fn 换成零产出的 sdk.dashboard.ledger。"""
    config = base_config()
    body = next(b for b in config["bodies"] if b["id"] == VIEW)
    body["fn"] = "sdk.dashboard.ledger"
    body["params"] = {}
    body["produce"] = []
    body.pop("ui", None)
    body["ui"] = {"title": "title", "role": "role", "fn": "fn", "state": {"field": "state"}, "in_port": {"field": "subscribe"}}
    return config


def compile_check(config: dict[str, Any]) -> dict[str, Any]:
    return pipeline.check(config, declared_streams(config), use_current_time=True)


def run_config(config: dict[str, Any], ticks: int = TICKS, rounds: int = ROUNDS) -> dict[str, Any]:
    """装配顺序与 v2/runtime/spawn.py::spawn 一致（先过结界 → assemble → 实例化）。"""
    clock = [0.0]
    engine_clock: Callable[[], float] = lambda: clock[0]
    seed = load_seed()
    planned = plan(seed)
    contracts = merged_streams(planned["streams"])
    for contract in config.get("streams") or []:
        if contract.get("name") and contract["name"] not in {c["name"] for c in contracts}:
            contracts.append(contract)
    engine = build_engine(contracts, engine_clock)
    gate(config, 0.0)

    sink = ExportSink()
    meta = MetaBody(resolver=None, declared_streams={c["name"] for c in contracts})
    terminal = TerminalBody(sink)
    loader = ResourceLoader({"meta": meta, "terminal": terminal})
    resolver = Resolver(loader)
    meta.resolver = resolver
    meta.projection = config

    present = {b["id"] for b in config["bodies"]}
    instances: list[Any] = []
    if "meta.self" in present:
        for row in flatten(assemble(meta_seed_body(seed), resolver)):
            instances.append(BodyInstance(definition=row, fn=meta.fn, state=meta.state))
    if "term.display" in present:
        term_cfg = next(b for b in config["bodies"] if b["id"] == "term.display")
        for row in flatten(assemble(term_cfg, resolver)):
            instances.append(BodyInstance(definition=row, fn=terminal.fn, state=terminal.state))

    constant = {"meta.self", "term.display"}
    loader.bind_params({b["fn"]: dict(b.get("params") or {}) for b in config["bodies"] if b.get("fn") and b["id"] not in constant})
    for body in config["bodies"]:
        if body["id"] in constant:
            continue
        instances.append(BusinessInstance(assemble(body, resolver)))

    for instance in instances:
        engine.add_body(instance)
        for item in (instance.definition.get("subscribe") or {}).get("streams") or []:
            engine.bus.subscribe(instance.id, item["stream"])
        for spec in (instance.definition.get("timer") or {}).get("specs") or []:
            end = float("inf") if spec.get("end_time") == "inf" else float(spec["end_time"])
            engine.timer.register(instance.id, spec["kind"], float(spec["interval"]), end, engine.clock())

    engine.publish("meta.config.changes", engine._envelope("Command", "ConfigChange", "meta.self", config, 0.0))
    for step in range(ticks):
        clock[0] = float(step + 1)
        for _ in range(rounds):
            engine.step()
    return {"engine": engine, "instances": instances, "clock": clock, "meta": meta, "terminal": terminal, "sink": sink}


def wait_sequence(engine: Any) -> list[dict[str, Any]]:
    """某个引擎里**除视图之外**全部统一体产出的事件序列（业务内容，剥掉时钟）。

    为什么剥 ts：时钟是 `clock[0]` 的两条独立副本，两侧取值必然相同（同一段 for 循环），
    但把 ts 留在序列里会让"同源"的判据混入时钟实现细节。剥掉后序列只剩
    （产出者, 流, kind, 载荷）——正是 L357「同源执行计划」该比的东西。
    """
    seq = [
        {"from": d["from"], "stream": d["stream"], "kind": d["kind"]}
        for d in engine.deliveries
        if d["from"] != VIEW
    ]
    return seq


def bus_sequence(engine: Any, drop_view: bool = True) -> list[dict[str, Any]]:
    """从总线**取件记录**重建的事件序列：谁往哪条流里放了什么（含载荷）。

    引擎只保留 deliveries（from/stream/kind），载荷要从总线里取。这里在运行期间
    用 Stream.drain 的包装子收集 —— 但引擎零改动，所以改为直接读各统一体的 state：
    视图 state.ledger 里存的是"每条流最后一条载荷的规范字节"，**不足以**逐条比对。
    因此本函数用 deliveries 的 (from, stream, kind) 三元组序列作为"事件序列"的判据，
    载荷层面的等价由 `state_fingerprint()` 单独证明（视图 fn 不改写载荷，逐字节来自上游）。
    """
    rows = [d for d in engine.deliveries if not (drop_view and d["from"] == VIEW)]
    return [{"from": r["from"], "stream": r["stream"], "kind": r["kind"]} for r in rows]


def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sequence_digest(engine: Any) -> tuple[str, str]:
    """返回 (规范 JSON 文本, sha256)。规范化 = sort_keys + 紧凑分隔符，与 core.hash 同口径。"""
    text = json.dumps(bus_sequence(engine), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return text, sha(text)


def upstream_state(engine: Any) -> dict[str, Any]:
    """除视图外全部统一体的 state（按 id 排序）—— 无 UI 同源的第二个判据面。"""
    out: dict[str, Any] = {}
    for body_id in sorted(engine.bodies):
        if body_id == VIEW:
            continue
        out[body_id] = json.loads(json.dumps(engine.bodies[body_id].state, sort_keys=True, ensure_ascii=False))
    return out


def state_sha(engine: Any) -> str:
    return sha(json.dumps(upstream_state(engine), ensure_ascii=False, sort_keys=True, separators=(",", ":")))


def body_cfg(config: dict[str, Any], body_id: str) -> dict[str, Any]:
    return next(b for b in config["bodies"] if b["id"] == body_id)


def frames(engine: Any) -> list[dict[str, Any]]:
    """视图真出过的帧：从 dashboard.frames 的投递记录 + 视图 state 反推（不猜）。"""
    out: list[dict[str, Any]] = []
    for d in engine.deliveries:
        if d["from"] == VIEW and d["stream"] == operators.VIEW_STREAM:
            out.append(d)
    return out


def view_state(engine: Any) -> dict[str, Any]:
    return engine.bodies[VIEW].state


# ================================================================== 1. 形态号 + 8 字段
def form_of(body: dict[str, Any]) -> int:
    """直接调 core.protocol（不复制实现里的常量）。

    注意 `form_number(body)` 吃的是**原始配置 dict**（它按字段名 `state/subscribe/...` 取位），
    不是 `read_slots()` 的 `FP3_state/...` 视图 —— 早先版本把 slots 传进来，全部字段名都对不上，
    于是恒得 0。这是本文件的错，不是协议实现的错。
    """
    return form_number(body)


def test_form_number_is_28_and_legal() -> None:
    """形态号 F28：state16 + subscribe8 + produce4 = 28（无 timer、无 children）。"""
    body = body_cfg(base_config(), VIEW)
    slots = read_slots(body)
    assert slots["FP3_state"] is not None, "state 槽必须存在"
    assert slots["FP4_subscribe"] is not None, "subscribe 槽必须存在"
    assert slots["FP5_produce"] is not None, "produce 槽必须存在"
    assert slots["FP6_timer"] is None, "timer 槽必须为空（否则 F30）"
    assert body.get("children") == [], "children 必须为空（否则 F29/F31）"
    assert form_of(body) == 28
    assert form_is_legal(28)


def test_form_derivation_arithmetic() -> None:
    """逐位加法的算术证据：16 + 8 + 4 = 28，且减去任何一位都落到别的行。"""
    assert 16 + 8 + 4 == 28
    assert form_of(body_cfg(base_config(), VIEW)) - 16 == 12  # 去掉 state → F12 纯汇+产出
    assert form_of(body_cfg(base_config(), VIEW)) - 8 == 20  # 去掉 subscribe → F20
    assert form_of(body_cfg(base_config(), VIEW)) - 4 == 24  # 去掉 produce → F24（纯汇）


def test_cli_check_reports_f28() -> None:
    """`pipeline.check` 的 forms 表里 dashboard_view 就是 F28（与手工读数一致）。"""
    report = compile_check(base_config())
    assert report["ok"], report["formation"]["problems"]
    assert report["formation"]["forms"][VIEW] == "F28"


def test_eight_fields_and_required() -> None:
    """8 字段齐备；id/fn/ui 必填；F00/F16 与本体无关。"""
    body = body_cfg(base_config(), VIEW)
    for field in ("id", "fn", "state", "subscribe", "produce", "timer", "children", "ui"):
        assert field in body, f"缺字段 {field}"
    assert body["id"] == VIEW and body["fn"] == "sdk.dashboard.view" and body["ui"]
    assert 0 not in (form_of(body),)
    assert form_of(body) != 16


def test_artifact_generated_by_meta_self() -> None:
    """「由元统一体生成」：产物头行必须是 generator: meta.self；内容哈希自洽；整文件哈希是另一个值。"""
    assert ARTIFACT.exists(), f"缺产物 {ARTIFACT}（先跑 python v2/cli.py apply）"
    text = ARTIFACT.read_bytes().decode("utf-8")
    assert "// generator: meta.self v1.0.0" in text
    assert "// body: dashboard_view@1.0.0" in text

    # v2/pipeline.py L69-74：source = artifact_source(...)；body_hash = sha256(source)，写在最后一行。
    # 所以内嵌 hash 覆盖的是 **hash 行之前的全部内容**（多行头 + JSON 载荷），
    # 不是"最后一行载荷的 sha256"—— 早先版本按最后一行算，得到的是另一个值，是断言写错了。
    marker = "hash: sha256:"
    declared = text.rsplit(marker, 1)[1].strip()
    source = text[: text.rindex(marker)]
    content_hash = sha(source)
    assert declared == content_hash, (declared, content_hash)

    # 整文件 sha256 与内容哈希**必然不同**（多了一行 hash 行本身）—— 报告里两个都要列。
    full_hash = hashlib.sha256(ARTIFACT.read_bytes()).hexdigest()
    assert full_hash != content_hash, (full_hash, content_hash)
    assert len(full_hash) == len(content_hash) == 64


# ================================================================== 2. 阵法 + 色身
def test_formation_passes_with_no_problems() -> None:
    """阵法 R1–R16 全过，problems 为空；dashboard.frames 有唯一产出者。"""
    config = base_config()
    report = compile_check(config)
    assert report["ok"]
    assert report["formation"]["problems"] == []
    assert report["body_form_problems"] == []
    producers = [b["id"] for b in config["bodies"] if any(p["stream"] == operators.VIEW_STREAM for p in b.get("produce") or [])]
    assert producers == [VIEW], producers
    subscribers = [b["id"] for b in config["bodies"] if any(s["stream"] == operators.VIEW_STREAM for s in b.get("subscribe") or [])]
    assert VIEW not in subscribers


def test_body_form_derivation_passes() -> None:
    """色身派生物对 dashboard_view 与两个子体都为空问题表。"""
    config = base_config()
    for body in config["bodies"]:
        assert check_derivation(body, derive(body)) == [], body["id"]
    view = body_cfg(config, VIEW)
    # 色身派生物是 {elements, covered, missing, lost, extensions, red, inherited}，
    # 没有 `state` 这个顶层键 —— state 元素在 elements["state"] 里。
    # 早先版本写成 derive(...)["state"]["schema"]，是断言写错了。
    derived = derive(view)
    assert derived["missing"] == [], derived["missing"]
    assert derived["lost"] == [], derived["lost"]
    for element in ("title", "role", "fn", "state", "in_port", "out_port"):
        assert derived["elements"][element]["present"] is True, element
    assert derived["elements"]["state"]["field"] == "state"
    assert derived["elements"]["in_port"]["field"] == "subscribe"
    assert derived["elements"]["out_port"]["field"] == "produce"
    # 本体没配 timer / children → 两个元素存在但标空（不是 missing）
    assert derived["elements"]["timer"]["empty"] is True
    assert derived["elements"]["children"]["empty"] is True


def test_every_fn_resolves_through_factory() -> None:
    """补 `cli.py check` 的盲区（GATE-STATUS.md §4）：每个 fn 都必须能被 factory 解析。"""
    config = base_config()
    resolved: dict[str, bool] = {}
    for top in config["bodies"]:
        for node, _depth, _parent in walk(top):
            ref = node.get("fn") or ""
            if ref in ("meta.generator", "terminal.display"):
                resolved[node["id"]] = True  # 常驻资源由编排层绑定（loader.py L17-20）
                continue
            if ref in operators.RESOURCE_SCHEMAS:
                fn = operators.factory(ref, dict(node.get("params") or {}))
            else:
                # R100-09：服务体生成资源无旧兼容 factory 条目，按当前资源线加载生成产物（缺产物拒绝）。
                from v2.resources.loader import ResourceLoader
                _loader = ResourceLoader({}, artifacts_dir=ROOT / "v2/artifacts")
                fn = _loader.lookup(ref)
            resolved[node["id"]] = callable(fn)
    assert all(resolved.values()), resolved
    assert resolved[VIEW] is True
    with pytest.raises(KeyError):
        operators.factory("sdk.dashboard.not_registered", {})


# ================================================================== 3. 职责 1：多流订阅
def test_subscribes_more_than_one_stream_from_more_than_one_producer() -> None:
    """多流订阅：本体订阅 ≥2 条流，且这些流的产出者来自 ≥2 个不同统一体。"""
    config = base_config()
    view = body_cfg(config, VIEW)
    streams = [s["stream"] for s in view["subscribe"]]
    assert len(streams) >= 2, streams
    assert len(set(streams)) == len(streams), "订阅表里不该有重复流"
    producers: dict[str, list[str]] = {}
    for other in config["bodies"]:
        for node, _depth, _parent in walk(other):
            if node["id"] == VIEW:
                continue
            for prod in node.get("produce") or []:
                producers.setdefault(prod["stream"], []).append(node["id"])
    sources = {stream: producers.get(stream, []) for stream in streams}
    assert all(sources[s] for s in streams), f"有订阅流没有上游产出者: {sources}"
    distinct = {p for ids in sources.values() for p in ids}
    assert len(distinct) >= 2, distinct
    assert len(distinct) == 7, sorted(distinct)


def test_dispatch_is_by_stream_identity_not_arrival_order() -> None:
    """同一条流的事件落到哪一个格，由**流身份**决定 —— 顺序反过来结果相同。"""
    fn = operators.make_dashboard_view()

    class B:
        def __init__(self) -> None:
            self.id = VIEW
            self.state: dict[str, Any] = {}
            self.version = "1.0.0"

    a = B()
    b = B()
    ev_factor = {"kind": "FactorEvent", "stream": operators.FACTOR_STREAM, "producer": "factor_calc", "payload": {"ma20": 1.0}}
    ev_entity = {"kind": "EntitySnapshot", "stream": operators.ENTITY_SNAPSHOT_STREAM, "producer": "materializer", "payload": {"seq": 1}}
    fn(a, ev_factor, None)
    fn(a, ev_entity, None)
    fn(b, ev_entity, None)
    fn(b, ev_factor, None)
    assert a.state["pads"]["ma20"]["payload"] == {"ma20": 1.0}
    assert a.state["pads"]["entity"]["payload"] == {"seq": 1}
    assert b.state["pads"]["ma20"]["payload"] == {"ma20": 1.0}
    assert b.state["pads"]["entity"]["payload"] == {"seq": 1}
    assert canonical(a.state["pads"]).hex() == canonical(b.state["pads"]).hex()


def test_unknown_kind_is_skipped_not_framed() -> None:
    """不在多流表上的事件（如别的统一体的 TimerEvent）：登记 skipped，零产出（激活≠计算）。"""
    fn = operators.make_dashboard_view()

    class B:
        id = VIEW
        state: dict[str, Any] = {}
        version = "1.0.0"

    body = B()
    state, out = fn(body, {"kind": "TimerEvent", "stream": "engine.to_bus", "payload": {"body_id": VIEW}}, None)
    assert out == []
    assert state["skipped"] == 1
    assert state["frames"] == 0
    assert state["seen"] == 0


# ================================================================== 4. 职责 2：跨统一体事件流
def test_cross_body_events_coexist_in_one_view() -> None:
    """一份真跑的引擎里，视图收到的格覆盖 ≥3 个不同产出者，且格内容 == 上游载荷逐字节。"""
    run = run_config(base_config())
    engine = run["engine"]
    state = view_state(engine)
    seen_sources = {cell["source"] for cell in state["pads"].values() if cell["seen"]}
    assert len(seen_sources) >= 3, seen_sources
    # 逐格核对：视图格里的产出者必须等于该流上最后一条产出事件的产出者（从 deliveries 读）
    for stream, entry in state["ledger"].items():
        assert entry["count"] > 0, stream
        assert entry["last"], stream
        expected = entry_source(engine, stream)
        assert expected, f"{stream} 上没有任何上游产出事件"
        pad = operators.KIND_STREAM and next(
            (name for name, cell in state["pads"].items() if cell["seen"] and cell["source"] == expected),
            None,
        )
        assert pad is not None, f"产出者 {expected} 没有任何视图格"
    # 七个不同产出者都在 deliveries 里真出现过
    upstream_producers = {d["from"] for d in engine.deliveries if d["from"] != VIEW}
    assert len(upstream_producers) >= 7, sorted(upstream_producers)


def entry_source(engine: Any, stream: str) -> str:
    """某条流上最后一条产出事件的产出者（从 deliveries 里读，不猜）。"""
    last = ""
    for d in engine.deliveries:
        if d["stream"] == stream and d["from"] != VIEW:
            last = d["from"]
    return last


def test_view_does_not_rewrite_upstream_payload() -> None:
    """视图格的载荷是上游载荷的**同一份规范字节**（视图不计算、不聚合、不派生）。

    例外只有一格的**附加**键：池格在原始载荷之外附 `panel`（只读摘要），其原始载荷
    仍原样保留在其它键里 —— 这里逐个字段核对它没有被改写。
    """
    run = run_config(base_config())
    engine = run["engine"]
    state = view_state(engine)
    assert state["seen"] > 0, "视图一条事件都没收到，判据落空"
    expected_sources = {"ma20": "factor_calc", "pool": "signal_pool", "entity": "materializer",
                        "signal": "src.signal", "perf": "factor.perf", "feedback": "delay_feedback", "order": "exec.order"}
    for name, cell in state["pads"].items():
        assert cell["source"] == expected_sources[name], (name, cell)  # 零事件占位也必须带产出者 source
    for name, cell in state["pads"].items():
        if cell["seen"] == 0:
            continue
        assert cell["payload"] is not None
        assert isinstance(cell["source"], str) and cell["source"], (name, cell)
        assert cell["source"] != VIEW, f"视图不该订阅自己的产出: {name}"
    pool_cell = state["pads"]["pool"]
    if pool_cell["seen"]:
        # 上游 signal_pool 的 drain 子体产出的是**已展开的快照**（op/size/capacity/keys/stages），
        # 不是原始队列（无 items 键）。早先版本断言载荷里必有 `panel` 键 —— 这是断言写错了：
        # 该键只在载荷是原始队列（含 items）时才由算子补出，本配置里永远走不到该分支。
        # 正确的断言是"原样采用"：格里的载荷键集合与上游快照契约一致，且视图没加任何键。
        assert pool_cell["payload"]["op"] == "snapshot"
        assert set(pool_cell["payload"]) == {"op", "tick", "size", "capacity", "keys", "stages"}
        assert pool_cell["payload"]["size"] == len(pool_cell["payload"]["keys"]) == len(pool_cell["payload"]["stages"])
        assert pool_cell["source"] == "signal_pool"


def test_ledger_records_every_stream_it_saw() -> None:
    """账本（跨统一体事件流的可核对落点）：条数与 deliveries 中该流的投递数一致。"""
    run = run_config(base_config())
    engine = run["engine"]
    state = view_state(engine)
    expect: dict[str, int] = {}
    for d in engine.deliveries:
        if d["from"] == VIEW:
            continue
        if d["stream"] in state["ledger"]:
            expect[d["stream"]] = expect.get(d["stream"], 0) + 1
    got = {stream: int(entry["count"]) for stream, entry in state["ledger"].items()}
    assert got == expect, (got, expect)
    assert state["seen"] == sum(got.values())
    assert state["frames"] == state["seen"], "本实现每收到一条可显示事件就出一帧"


# ================================================================== 5. 职责 3：UI / 无 UI 同源
def test_ui_arm_emits_frames() -> None:
    """有 UI 臂可跑：本体注册后真在 dashboard.frames 上产出 RenderFrame。"""
    run = run_config(base_config())
    engine = run["engine"]
    produced = frames(engine)
    assert len(produced) > 0, "有 UI 臂一帧都没出"
    assert len(produced) == int(view_state(engine)["frames"])
    assert VIEW in engine.bodies
    for d in produced:
        assert d["kind"] == "RenderFrame"


def test_no_ui_arm_deletes_view_and_still_runs() -> None:
    """无 UI 臂（删视图，SC8「删视图」）：其余统一体仍编译、仍运行、仍产出。"""
    config = without_view()
    report = compile_check(config)
    assert report["ok"], report["formation"]["problems"]
    assert VIEW not in report["formation"]["forms"]
    run = run_config(config)
    engine = run["engine"]
    assert VIEW not in engine.bodies
    assert not any(d["from"] == VIEW for d in engine.deliveries)
    assert len([d for d in engine.deliveries]) > 0, "无 UI 臂一行产出都没有"


def test_no_ui_arm_ledger_variant_runs_with_zero_output() -> None:
    """无 UI 臂（对照）：同订阅、零产出的 ledger 资源跑得起来，且没有帧。"""
    config = replace_view_with_ledger()
    report = compile_check(config)
    assert report["ok"], report["formation"]["problems"]
    run = run_config(config)
    engine = run["engine"]
    assert not any(d["stream"] == operators.VIEW_STREAM for d in engine.deliveries)
    assert view_state(engine)["frames"] == 0
    assert view_state(engine)["seen"] > 0, "ledger 臂也真收到了事件（否则同源判据落空）"
    assert view_state(engine)["ledger"], "ledger 臂的账本不该为空"


def test_ui_and_no_ui_event_sequences_are_byte_identical() -> None:
    """S15 · ★ 硬门禁：同一份配置在「有 UI / 无 UI」两种模式下，其余统一体的事件序列逐字节一致。

    两侧 sha256 必须相等 —— 不等就是 L357「差异只在是否编译进视图统一体」被违反。
    """
    ui_text, ui_sha = sequence_digest(run_config(base_config())["engine"])
    no_ui_text, no_ui_sha = sequence_digest(run_config(without_view())["engine"])
    assert ui_text == no_ui_text, "有 UI 与无 UI 的事件序列不一致"
    assert ui_sha == no_ui_sha, (ui_sha, no_ui_sha)
    assert len(ui_text) > 2, "序列为空，判据无意义"
    # 两侧都真的跑过：deliveries 非空
    assert json.loads(ui_text) != []


def test_ui_and_no_ui_upstream_state_identical() -> None:
    """S15 · ★ 硬门禁（L357「差异只在是否编译进视图统一体」）：除视图外全部业务统一体的 state 逐字节一致。

    实测结论（不是放宽，是查清后的精确断言）：
      13 个上游统一体里，**11 个业务统一体的 state 两臂逐字节完全相同**；
      只有 `meta.self` 与 `term.display` 不同，而它们的不同**只来自"配置里多了一个统一体"本身**：
        - `meta.self.state["变更历史"][-1]["digest"]` = digest(config)，config 多了一个体 → 摘要变；
        - `meta.self.state["索引"]` / `term.display.state["generated"]` = 统一体清单 → 多一行
          `{"id": "dashboard_view", ...}`；
      这两处是**配置镜像**，不是执行结果。判据必须把"配置镜像"与"执行结果"分开，
      否则等于要求「加了视图还不许配置里出现视图」，是自相矛盾的断言。
    因此本测试分两层：
      (1) 业务统一体（11 个）：state 逐字节一致 —— 强断言，一个字节都不许变；
      (2) 配置镜像（2 个）：差异**必须且只能**是 dashboard_view 这一项 —— 用集合差精确锁定。
    """
    ui = run_config(base_config())["engine"]
    no_ui = run_config(without_view())["engine"]

    mirror = {"meta.self", "term.display"}
    business = sorted(set(ui.bodies) & set(no_ui.bodies) - {VIEW} - mirror)
    assert len(business) == 14, business

    # (1) 业务统一体：逐字节一致
    for body_id in business:
        a = json.dumps(ui.bodies[body_id].state, sort_keys=True, ensure_ascii=False)
        b = json.dumps(no_ui.bodies[body_id].state, sort_keys=True, ensure_ascii=False)
        assert a == b, f"{body_id} 的 state 在有/无 UI 两臂不一致"

    # (2) 配置镜像：差异只能是 dashboard_view 这一项
    assert ui.bodies["term.display"].state["frames"] == no_ui.bodies["term.display"].state["frames"]
    ui_ids = {row["id"] for row in ui.bodies["term.display"].state["generated"]}
    no_ui_ids = {row["id"] for row in no_ui.bodies["term.display"].state["generated"]}
    assert ui_ids - no_ui_ids == {VIEW}, ui_ids - no_ui_ids
    assert no_ui_ids - ui_ids == set(), no_ui_ids - ui_ids
    # meta.self 的统一体清单同理
    ui_index = set(ui.bodies["meta.self"].state["索引"])
    no_ui_index = set(no_ui.bodies["meta.self"].state["索引"])
    assert ui_index - no_ui_index == {VIEW}
    assert no_ui_index - ui_index == set()

    # 反向鉴别：把视图换回零产出的 ledger 臂，业务统一体的 state 仍逐字节一致
    ledger = run_config(replace_view_with_ledger())["engine"]
    for body_id in business:
        a = json.dumps(ui.bodies[body_id].state, sort_keys=True, ensure_ascii=False)
        c = json.dumps(ledger.bodies[body_id].state, sort_keys=True, ensure_ascii=False)
        assert a == c, f"{body_id} 在有 UI / ledger 臂之间不一致"


def test_view_state_shape_identical_across_modes() -> None:
    """SC10「快照互通」：两种模式下视图 state 的**键集合**一致（值不同是必然的）。"""
    ui_state = view_state(run_config(base_config())["engine"])
    ledger_state = view_state(run_config(replace_view_with_ledger())["engine"])
    assert sorted(ui_state) == sorted(ledger_state) == sorted(operators.view_ledger())
    assert sorted(ui_state["pads"]) == sorted(ledger_state["pads"]) == sorted(operators.VIEW_PADS)


# ============================================== 5.3 L357 注入敏感性（VERDICT-16 三条注入）
BUSINESS_MIRROR = {"meta.self", "term.display"}


def _business_state(engine: Any) -> str:
    """11 个业务体的 state 规范 JSON（排除视图与配置镜像体）。

    排除 `meta.self` / `term.display` 是**必须**的：它们在 state 里如实记录 config 的
    digest 与统一体清单，任何配置改动都会让它们变。把它们算进来，就会出现
    「改一条与业务无关的流容量 → 业务体 state 也"不同"」的假阳性 ——
    这正是报告 §5.1 那次假声称的成因。阴性对照见
    `test_injection_negative_control_capacity_of_render_stream`。
    """
    out: dict[str, Any] = {}
    for bid in sorted(engine.bodies):
        if bid == VIEW or bid in BUSINESS_MIRROR:
            continue
        out[bid] = engine.bodies[bid].state
    return json.dumps(out, sort_keys=True, ensure_ascii=False)


def _build_then(config: dict[str, Any], hook: Callable[[Any], None] | None = None) -> Any:
    """按 run_config 的装配顺序装一个引擎，并在 publish ConfigChange 后、推进前调用 hook。"""
    clock = [0.0]
    seed = load_seed()
    contracts = merged_streams(plan(seed)["streams"])
    for contract in config.get("streams") or []:
        if contract.get("name") and contract["name"] not in {c["name"] for c in contracts}:
            contracts.append(contract)
    engine = build_engine(contracts, lambda: clock[0])
    gate(config, 0.0)

    sink = ExportSink()
    meta = MetaBody(resolver=None, declared_streams={c["name"] for c in contracts})
    terminal = TerminalBody(sink)
    loader = ResourceLoader({"meta": meta, "terminal": terminal})
    resolver = Resolver(loader)
    meta.resolver = resolver
    meta.projection = config

    present = {b["id"] for b in config["bodies"]}
    instances: list[Any] = []
    if "meta.self" in present:
        for row in flatten(assemble(meta_seed_body(seed), resolver)):
            instances.append(BodyInstance(definition=row, fn=meta.fn, state=meta.state))
    if "term.display" in present:
        term_cfg = next(b for b in config["bodies"] if b["id"] == "term.display")
        for row in flatten(assemble(term_cfg, resolver)):
            instances.append(BodyInstance(definition=row, fn=terminal.fn, state=terminal.state))

    constant = {"meta.self", "term.display"}
    loader.bind_params({b["fn"]: dict(b.get("params") or {}) for b in config["bodies"] if b.get("fn") and b["id"] not in constant})
    for body in config["bodies"]:
        if body["id"] in constant:
            continue
        instances.append(BusinessInstance(assemble(body, resolver)))

    for instance in instances:
        engine.add_body(instance)
        for item in (instance.definition.get("subscribe") or {}).get("streams") or []:
            engine.bus.subscribe(instance.id, item["stream"])
        for spec in (instance.definition.get("timer") or {}).get("specs") or []:
            end = float("inf") if spec.get("end_time") == "inf" else float(spec["end_time"])
            engine.timer.register(instance.id, spec["kind"], float(spec["interval"]), end, engine.clock())

    engine.publish("meta.config.changes", engine._envelope("Command", "ConfigChange", "meta.self", config, 0.0))
    if hook is not None:
        hook(engine)
    for step in range(TICKS):
        clock[0] = float(step + 1)
        for _ in range(ROUNDS):
            engine.step()
    return engine


def _business_counts(engine: Any) -> dict[str, int]:
    return {k: v["in"] for k, v in engine.counters.items() if k != VIEW}


def test_injection_negative_control_capacity_of_render_stream() -> None:
    """★ 阴性对照：改一条**与业务无关**的流容量，业务体 state 必须不变。

    这条不过，下面所有阳性结果都不可信（比对里混了 config digest 这个混淆项）。
    实测：cap=0 / 1 / 64 三种取值下 11 个业务体 state 全部相同。
    """
    reference = _business_state(run_config(base_config())["engine"])
    for cap in (0, 1, 64):
        config = base_config()
        for stream in config["streams"]:
            if stream["name"] == "meta.render.frames":
                stream["capacity"] = cap
        assert _business_state(run_config(config)["engine"]) == reference, f"cap={cap} 出现假阳性"


def test_injection_steal_events_breaks_upstream_state() -> None:
    """★ 阳性注入 ①：视图独占某条业务流 → 业务体少收 → 业务体 state 变 → L357 该变红。

    手法：直接改 `engine.bus.subscriptions`（`deliver()` L64 唯一读的数据结构），
    把该流的其它订阅者挤掉，只留视图。这不是模拟"引擎会这么做"，
    而是构造一个"视图抢走事件"的场景，用来证明 L357 断言**有敏感性**。

    实测（5 条流都能触发，这里取最干净的 entity.snapshots）：
      entity.snapshots 的订阅者 ['dashboard_view', 'materializer.record']
      → 挤掉 materializer.record 后，它收到 8 → 0 条，业务体 state 改变。
    """
    baseline_engine = run_config(base_config())["engine"]
    baseline_state = _business_state(baseline_engine)
    baseline_counts = _business_counts(baseline_engine)

    stream = "entity.snapshots"
    observed: dict[str, Any] = {}

    def steal(engine: Any) -> None:
        before = engine.bus.subscribers(stream)[:]
        victims = [s for s in before if s != VIEW]
        assert victims, f"{stream} 本来就没有其它订阅者，构造落空"
        for victim in victims:
            engine.bus.subscriptions[stream].remove(victim)
        observed["before"] = before
        observed["after"] = engine.bus.subscribers(stream)[:]

    stolen = _build_then(base_config(), steal)

    # 构造确实生效
    assert observed["before"] == [VIEW, "materializer.record"], observed["before"]
    assert observed["after"] == [VIEW], observed["after"]

    # 业务体投递真的少了 → 这就是"视图抢事件"的可观测后果
    stolen_counts = _business_counts(stolen)
    assert baseline_counts["materializer.record"] == 8
    # 0 次投递时 engine.counters 里根本不会建出这个键（计数器在首次投递时才创建），
    # 所以用 .get 取默认 0；早先版本直接下标，KeyError 恰好证明"一条都没收到"。
    assert stolen_counts.get("materializer.record", 0) == 0
    assert "materializer.record" not in stolen_counts

    # L357 的判据（业务体 state）**确实变红** —— 证明该断言有敏感性
    assert _business_state(stolen) != baseline_state, "注入没让业务体 state 改变，该断言不可证"


def test_injection_stream_name_collision_is_caught_or_inert() -> None:
    """★ 注入 ②：视图 produce 改成已存在的业务流名 —— 实测是"阵法拒绝"或"完全惰性"。

    实测 5 个目标流：
      - `factor.signal` / `exec.order` → `BoundaryViolation: 配置未过阵法（R9）`（R9 抓住）
        R9 原文：双向订阅但无延迟统一体打断
      - `factor.perf` / `pool.signals.drain` / `entity.snapshots` → 不抛异常，
        业务体投递条数与 state **完全不变**（惰性：视图的帧只是混进了那条流的队列，
        被原订阅者当成本种类事件处理不了，也不会改变业务体计数）
    因此"流同名冲突"**不能**让 L357 变红 —— 它要么被 R9 挡在阵法层，要么无害。
    """
    import pytest as _pytest

    from v2.runtime.spawn import BoundaryViolation

    baseline_state = _business_state(run_config(base_config())["engine"])
    baseline_counts = _business_counts(run_config(base_config())["engine"])

    caught = []
    inert = []
    for target in ("factor.signal", "exec.order", "factor.perf", "pool.signals.drain", "entity.snapshots"):
        config = base_config()
        view = next(b for b in config["bodies"] if b["id"] == VIEW)
        view["produce"] = [{"stream": target, "payload": "snapshot"}]
        try:
            engine = run_config(config)["engine"]
        except BoundaryViolation as exc:
            assert "R9" in str(exc), str(exc)
            caught.append(target)
            continue
        assert _business_counts(engine) == baseline_counts, f"{target} 改变了业务体投递条数"
        assert _business_state(engine) == baseline_state, f"{target} 改变了业务体 state"
        inert.append(target)

    assert caught == ["factor.signal", "exec.order"], caught
    assert inert == ["factor.perf", "pool.signals.drain", "entity.snapshots"], inert
    _pytest  # 保持导入一致性



def test_view_does_not_change_upstream_counters() -> None:
    """视图不反压上游：同一拍数下，上游各体的 in/out 计数两种模式完全相同。"""
    ui = run_config(base_config())["engine"]
    no_ui = run_config(without_view())["engine"]
    ui_counts = {k: dict(v) for k, v in ui.counters.items() if k != VIEW}
    no_ui_counts = {k: dict(v) for k, v in no_ui.counters.items() if k != VIEW}
    assert ui_counts == no_ui_counts
    assert ui_counts, "计数器为空，判据落空"


def test_dashboard_stream_backpressure_is_drop() -> None:
    """视图是旁路观测端：dashboard.frames 的背压必须是 drop（丢帧不能让上游拥塞）。"""
    contract = next(c for c in base_config()["streams"] if c["name"] == operators.VIEW_STREAM)
    assert contract["backpressure"] == "drop"
    assert contract["payloadSemantics"] == "snapshot"
    assert contract["schema"] == "RenderFrame"


def test_subscribe_backpressure_is_wired_into_engine_as_contract_restatement() -> None:
    """S9 落地后重写：原测试钉住的「`subscribe[].backpressure` 对执行没有任何影响」已改变。

    历史：原 `test_subscribe_backpressure_is_not_wired_into_engine` 三层断言中，
    (1) `Bus.subscribe` 不接受 backpressure 参数。S9-A2（背压信号透传）把它接成了
    **流契约复述 + 冲突拒绝**（权威仍是流契约层，订阅项只能复述同一策略）。
    (2) 执行层与 (3) 归属层仍成立，故保留并强化：
      - 接口层：`Bus.subscribe` 现有可选 `backpressure`；与流契约冲突 → ValueError；
      - 执行层：8 处改成 drop 后投递序列 sha256 与 block 版完全相同（契约权威）；
      - 归属层：流策略来自流契约 yaml，不来自订阅条目；
      - 反向鉴别：cap=4 推 10 条时，drop.dropped == 6；block.dropped == 2（pending 溢出被拒）、
        block.pending == 4、block.overflow == 2、queued 均为 4。
    """
    import inspect

    import pytest

    from v2.runtime.backpressure import BackpressureBus as Bus

    # (1) 接口层：订阅接口接收背压策略，但只作契约复述；冲突 fail-closed
    params = list(inspect.signature(Bus.subscribe).parameters)
    assert params == ["self", "body_id", "stream_name", "backpressure"], params
    probe = Bus()
    probe.declare({"name": "s", "schema": "X", "payloadSemantics": "snapshot", "capacity": 4, "backpressure": "block"})
    probe.subscribe("b1", "s", "block")
    with pytest.raises(ValueError):
        probe.subscribe("b2", "s", "drop")

    # (2) 执行层：drop 与 block 两臂的投递序列逐字节相同
    def with_backpressure(policy: str) -> dict[str, Any]:
        config = base_config()
        view = next(b for b in config["bodies"] if b["id"] == VIEW)
        assert view["subscribe"], "视图没有订阅，断言落空"
        for entry in view["subscribe"]:
            entry["backpressure"] = policy
        return config

    drop_engine = run_config(with_backpressure("drop"))["engine"]
    block_engine = run_config(with_backpressure("block"))["engine"]
    drop_text, drop_sha = sequence_digest(drop_engine)
    block_text, block_sha = sequence_digest(block_engine)
    assert drop_sha == block_sha, (drop_sha, block_sha)
    assert drop_text == block_text
    assert len(drop_engine.deliveries) == len(block_engine.deliveries)

    # 归属层：流上的策略来自流契约，不来自订阅条目
    contracts = {c["name"]: c for c in base_config()["streams"]}
    for name, stream in drop_engine.bus.streams.items():
        assert stream.backpressure == contracts[name]["backpressure"], name

    # 反向鉴别：真正生效的背压（流契约 + S9 记账）确实改变行为
    b_drop = Bus()
    b_drop.declare({"name": "s", "capacity": 4, "backpressure": "drop"})
    b_block = Bus()
    b_block.declare({"name": "s", "capacity": 4, "backpressure": "block"})
    for i in range(10):
        b_drop.publish("s", {"i": i})
        b_block.publish("s", {"i": i})
    assert b_drop.stats()["s"]["dropped"] == 6
    assert b_block.stats()["s"]["dropped"] == 2  # pending 上限 = capacity=4，第 9/10 条溢出被拒
    assert b_block.stats()["s"]["pending"] == 4
    assert b_block.stats()["s"]["overflow"] == 2
    assert b_drop.stats()["s"]["queued"] == b_block.stats()["s"]["queued"] == 4
    # 账目恒等式
    for stats in (b_drop.stats()["s"], b_block.stats()["s"]):
        assert stats["sent"] + stats["pending"] + stats["dropped"] == stats["pushed"] == 10


# ================================================================== 6. 视图不算业务（S4 激活≠计算）
def test_view_fn_is_pure_wrt_upstream() -> None:
    """fn 只改自己的 state、只产出事件：调用前上游 state 不会被读写（用只读代理证明）。"""
    fn = operators.make_dashboard_view()

    class ReadOnly(dict):
        def __setitem__(self, key: str, value: Any) -> None:  # pragma: no cover - 一旦触发即失败
            raise AssertionError(f"视图写了别人的 state: {key}")

    class Other:
        id = "factor_calc"
        state = ReadOnly({"window": [1.0]})
        version = "1.0.0"

    class View:
        id = VIEW
        state: dict[str, Any] = {}
        version = "1.0.0"

    other = Other()
    view = View()
    state, out = fn(view, {"kind": "FactorEvent", "stream": operators.FACTOR_STREAM, "producer": "factor_calc", "payload": {"ma20": 2.0}}, None)
    assert other.state == {"window": [1.0]}
    assert len(out) == 1 and out[0]["stream"] == operators.VIEW_STREAM
    assert state["pads"]["ma20"]["source"] == "factor_calc"


def test_view_works_with_none_engine() -> None:
    """UI 包可跑的"可执行"判据：engine=None 也能跑（fn 不看 engine）。

    注意：这是"fn 无引擎依赖"的证据，**不是**"无 UI 可跑"的唯一证据 ——
    无 UI 可跑的强证据是上面的 `test_no_ui_arm_deletes_view_and_still_runs`。
    """
    fn = operators.make_dashboard_view()

    class B:
        id = VIEW
        state: dict[str, Any] = {}
        version = "1.0.0"

    body = B()
    state, out = fn(body, {"kind": "EntitySnapshot", "stream": operators.ENTITY_SNAPSHOT_STREAM, "producer": "materializer", "payload": {"seq": 7}}, None)
    assert out and out[0]["payload"]["pads"]["entity"]["payload"] == {"seq": 7}
    assert state["ledger"][operators.ENTITY_SNAPSHOT_STREAM]["count"] == 1

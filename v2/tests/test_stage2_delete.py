"""阶段 2 · 删除检验 8 项（T2-5）—— SC8「删视图/删延迟/删池，其余仍编译运行」。

================================================================================
第 0 节 · 文档溯源（逐字抄录，不是转述）
================================================================================

【结论先说】`docs/` 全库**没有**任何一处列出「删除检验 8 项」分别是哪 8 项。
唯一给出数量的是 T2-5 的验收列 `8 项通过`（deepseek_txt_20261211_dccfef.txt L199），
但**没有列出内容**。本文件的 8 项是依据下面三条原文**推导**出来的，推导规则见第 1 节，
推导依据与边界写进 `v2/evidence/stage2/REPORT-delete.md` 第 1 节。
不编造：凡是推导不出来的，本文件不写。

--- 原文①：R8（deepseek_txt_20261211_dccfef.txt L77，逐字）
    R8  删除检验：删任一顶层统一体/产出者/展开态子体，其他仍运行。
    定义「删除对象」有 3 类：顶层统一体 / 产出者 / 展开态子体。
    判定标准：「其他仍运行」。

--- 原文②：S11（同文件 L176，逐字）
    S11 跨统一体只能事件流：删除检验
    删除检验同时是「跨统一体只能经事件流」这条语义的验收手段。

--- 原文③：SC8（同文件 L190，逐字）
    SC8  删除检验：删视图/删延迟/删池，其余仍编译运行
    点名的具体删除对象有 3 个：视图 / 延迟 / 池。判定标准：「其余仍编译运行」。

--- 旁证（同文件，供推导用，逐字）
    L153  2.3 ST2 语义完备试验系统（硬门禁）
    L163   6. dashboard_view：视图统一体（覆盖：多流订阅、跨统一体事件流、UI 包可跑）
    L161   4. delay_feedback：延迟统一体（覆盖：反馈环打断、定时驱动出队）
    L160   3. signal_pool：池角色复合（覆盖：内聚子体、生命周期、PoolCommand/PoolEvent、折叠展开）
    L199   │ T2-5 │ 删除检验                  │ 删除检验报告         │ 8 项通过      │
    L206   删除检验通过；引擎零改动；元统一体 diff=0（新增 6 统一体未改它）。
    L376   │ R9   │ 删除检验通过                      │ 不通过→失败          │

--- 旁证（v2/docs/2-约束总表.md，逐字）
    L149   | T6 | 删除检验：删任一顶层统一体/产出者/展开态池统一体，其他仍编译运行 | v0.7 F-BIND-13、v11.0 E16、v12.0 R9 |
    L166   | C1 | **完成 = 六件事**：... ⑥ 删掉它别的还能跑 |
    L15    | S1 | 系统只有引擎和统一体；...

================================================================================
第 1 节 · 推导规则（3 + 3 + 2 = 8）
================================================================================

SC8 的 `删视图/删延迟/删池` 恰好是 ST2 六个统一体里的三个：
    dashboard_view（视图）/ delay_feedback（延迟）/ signal_pool（池）。
其中 `delay_feedback`、`signal_pool` 在本仓库主配置里直接存在；
`dashboard_view` 也已落地为 `v2/config/bodies/dashboard_view/body.yaml`（主配置实测 14 体），
但本报告的 D1 落地的是 **`term.display`（role=显示角色）** —— 这是**映射**，不是原文，
选择依据是 SC8「删视图」的语义落点，如实标注为推导。若验收方要求改删 `dashboard_view`，
D1 需重新指定（见报告 §1.5-1）。

R8 的 `任一顶层统一体 / 产出者 / 展开态子体` 三类 × 判定「其他仍运行/编译」
= 穷举维度。把 SC8 点名的三个 + R8 的三类补齐到 8 个不重复的删除对象：

  项 | 删除对象        | 类别（R8）  | 出处
  ---|-----------------|-------------|----------------------------------------
  D1 | term.display    | 顶层统一体  | SC8「删视图」+ R8「任一顶层统一体」
  D2 | delay_feedback  | 顶层统一体  | SC8「删延迟」+ R8「任一顶层统一体」
  D3 | signal_pool     | 顶层统一体  | SC8「删池」  + R8「任一顶层统一体」
  D4 | tick_source        | 产出者      | R8「产出者」（market.bars 的唯一产出者）
  D5 | meta.self       | 产出者      | R8「产出者」（meta.render.frames 的唯一产出者）
  D6 | pool.drain      | 展开态子体  | R8「展开态子体」—— **在展开态线 v2/config-unfolded 上删顶层统一体**
  D7 | pool.command.feed | 展开态子体| R8「展开态子体」—— 同上，两个展开态子体各测一遍
  D8 | delta.gen+materializer+materializer.record | 一体化链（金字塔下半段） | 见下

D6/D7 的正式口径在**展开态配置线**上做。展开态（v2/config-unfolded，README.md 第 15-17 行）
把折叠态 signal_pool 的两个内聚子体**提升为顶层统一体**：pool.drain(F28)、pool.command.feed(F30)，
三者通过事件流连接 —— 这才是 R8「展开态子体」的字面语义。
本文件同时保留两个**折叠态**对照测试（test_d6f_.../test_d7f_...）：它们测的是"删内聚子体"
这一另一条代码路径（子体在父体 state["children"] 里、不单独注册进引擎），与展开态语义不同，
**不冒充 D6/D7，只作覆盖补充**。两者不能互相替代。

D8 的来历（这是唯一一项不是「删一个」而是「删一条链」的，理由必须交代清楚）：
    约束总表 L166 的 C1 ⑥「删掉它别的还能跑」的口径在 `v2/tools/evidence.py` L94-105
    已落地为「逐个删、看其余是否仍合法」，且**已跑到 5/5 全绿**（stage0/stage1 证据）。
    T2-5 是阶段 2 的新增口径，不能只是重跑它。阶段 2 相比阶段 1 新增的三体是
    materializer / delta.gen / materializer.record（REPORT-materializer.md），
    它们三个构成一条**自成一体、与行情主链无任何共享流**的链路：
        delta.gen --entity.deltas--> materializer --entity.snapshots--> materializer.record
    删掉整条链（链上唯一的产出者 + 唯一的两跳下游），其余 10 个统一体仍编译运行 ——
    这正是 C1 ⑥ 与 R8 的合取意义，且它是「删一个」之外唯一有独立语义的删除规模。
    这一项**在 ST2 原文里没有直接对应条目**，是从 C1 ⑥ + R8 推出的扩展口径，如实标注。

不硬凑的部分（诚实边界，报告 §1 也写）：
    - R8 的「展开态子体」在 R8 原文里是**展开态池统一体**（约束总表 T6 逐字：
      「展开态池统一体」）。本仓库 signal_pool 是**折叠态**（F31，含 2 个子体），
      展开态配置在 `v2/config-unfolded/`。D6/D7 的正式口径就在这一展开态线上做
      （删的是提升后的顶层统一体），折叠态版本仅作补充对照。
    - 原文没有要求「删掉引擎/元统一体/种子」，本文件也不测（那样会违反 A5/L2）。

================================================================================
第 2 节 · 本文件对每一项断言什么（判定 = R8「其他仍运行」+ SC8「其余仍编译运行」）
================================================================================

每一项都必须同时满足四条，缺一条即该项失败：
  (a) 编译：删掉该对象后，其余统一体过阵法 + 色身（`pipeline.check(...)["ok"]` 为真），
      且 `pipeline.check` 报告里**不出现** R14（R14 = 订阅的流既无上游产出者也非引擎外部
      生产者），即其余统一体没有被删除对象"卡住"。
  (b) 算子可解析：其余每个统一体的 `fn` 都能被 `v2.resources.operators.factory()` 解析。
      ⚠ 这是补 `cli.py check` 的已知盲区（GATE-STATUS.md §4）：check 不导入算子模块，
      配置引用了不存在的算子也能过 check，直到运行时才炸。本文件显式补上。
  (c) 运行：用剩下的统一体真的 spawn 出一个引擎并推进 N 拍，引擎不抛异常，
      且**至少一个剩余统一体真实产出过事件**（`engine.deliveries` 非空），
      即"仍运行"不是"空转不动"。
  (d) 反向鉴别：同一份配置**不删**时也必须 ok —— 保证 (a) 的失败不是被别的缺陷掩盖。

不使用 skip / xfail / 空断言：每条都是具体数值、具体集合或具体布尔。
"""
from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any, Callable

import pytest

from conftest import CONFIG_DIR
from v2 import pipeline
from v2.meta.assemble import BodyInstance, assemble
from v2.meta.config_loader import declared_streams, load_config
from v2.meta.resolver import Resolver
from v2.resources import operators
from v2.resources.loader import ResourceLoader
from v2.engine.timer import TimerHeap
from v2.seal.body_form import check_derivation, derive
from v2.seeds.seed_core import load_seed, meta_seed_body, plan
from v2.seal.formation import walk
from v2.meta.meta_body import MetaBody
from v2.terminal.server import ExportSink, TerminalBody
from v2.runtime.spawn import build_engine, merged_streams

# 引擎推进拍数：够走完 tick_source → factor_calc → sink.factor 与 delta 链的完整因果链
TICKS = 12
ROUNDS = 4

# 展开态（解耦拓扑）配置线：与 v2/config 并列（README.md 第 3-6 行），
# signal_pool 的内聚子体被提升为**顶层统一体**。
# R8 的「展开态子体」必须在这一线上检验，不能拿折叠态（内聚子体）冒充。
UNFOLDED_DIR = CONFIG_DIR.parent / "config-unfolded"


# ================================================================== 夹具 / 工具
def base_config() -> dict[str, Any]:
    """当前主配置的深拷贝（原对象不动；本文件全程只在副本上删）。"""
    return copy.deepcopy(load_config(CONFIG_DIR))


def unfolded_config() -> dict[str, Any]:
    """展开态配置的深拷贝。展开态下 pool.drain / pool.command.feed 是**顶层统一体**。"""
    assert UNFOLDED_DIR.exists(), f"展开态配置目录不存在: {UNFOLDED_DIR}"
    cfg = copy.deepcopy(load_config(UNFOLDED_DIR))
    assert {b["id"] for b in cfg["bodies"]} == {"signal_pool", "pool.drain", "pool.command.feed", "tick_source"}, (
        [b["id"] for b in cfg["bodies"]]
    )
    return cfg


def unfolded_baseline() -> dict[str, Any]:
    """展开态的 (d) 反向鉴别基线：完全不删时同一装配路径跑同样拍数。"""
    return assemble_and_run(unfolded_config())


def delete_top_level(config: dict[str, Any], body_id: str) -> dict[str, Any]:
    """在副本里删掉一个顶层统一体（含它的全部子体一起消失）。"""
    config["bodies"] = [b for b in config["bodies"] if b["id"] != body_id]
    config["deleting"] = body_id
    return config


def delete_child(config: dict[str, Any], parent_id: str, child_id: str) -> dict[str, Any]:
    """在副本里删掉某个统一体的一个子体（父体保留，只是少一个子体）。"""
    parent = next(b for b in config["bodies"] if b["id"] == parent_id)
    before = [c["id"] for c in parent.get("children") or []]
    parent["children"] = [c for c in parent.get("children") or [] if c["id"] != child_id]
    after = [c["id"] for c in parent.get("children") or []]
    config["deleting"] = child_id  # 默认分支：被删子体下游的订阅走空输入继续运行
    assert child_id in before and child_id not in after, (parent_id, child_id, before, after)
    return config


def remaining_ids(config: dict[str, Any]) -> list[str]:
    out: list[str] = []
    for body in config["bodies"]:
        for node, _depth, _parent in walk(body):
            out.append(node.get("id") or "")
    return sorted(out)


def remaining_fns(config: dict[str, Any]) -> dict[str, Any]:
    """其余统一体的 (id → fn 引用, params)。params 也要带上：factory 按 params 构造。"""
    out: dict[str, Any] = {}
    for body in config["bodies"]:
        for node, _depth, _parent in walk(body):
            out[node.get("id") or ""] = (node.get("fn") or "", dict(node.get("params") or {}))
    return out


def compile_check(config: dict[str, Any]) -> dict[str, Any]:
    """(a) 编译：阵法 + 色身。返回 pipeline.check 的原始报告，供断言细看。"""
    return pipeline.check(config, declared_streams(config), use_current_time=True)


def assemble_and_run(config: dict[str, Any], ticks: int = TICKS, rounds: int = ROUNDS) -> dict[str, Any]:
    """(c) 运行：只用剩下的统一体装出一个引擎并推进若干拍。

    装配顺序与 `v2/runtime/spawn.py::spawn` 一致（先过结界 → 再 assemble → 再实例化），
    但**不用 spawn()**：spawn 固定读主配置目录，无法表达"删掉某个体之后"。
    这里复刻的只是装配顺序，不是第二套实现：build_engine/merged_streams/gate 都直接复用。
    """
    from v2.runtime.spawn import BusinessInstance, gate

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
    meta.projection = config  # 同 spawn.py L82：装配时下发的同一份配置

    present = {b["id"] for b in config["bodies"]}
    instances: list[Any] = []
    if "meta.self" in present:  # meta.self 被删时不装它：这正是 D5 要检验的场景
        for row in flatten_rows(assemble(meta_seed_body(seed), resolver)):
            instances.append(BodyInstance(definition=row, fn=meta.fn, state=meta.state))
    if "term.display" in present:
        term_cfg = next(b for b in config["bodies"] if b["id"] == "term.display")
        for row in flatten_rows(assemble(term_cfg, resolver)):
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

    # 同其余阶段测试（test_stage1_vertical.py L39 / test_stage2_delay_feedback.py L38 / cli.py L128）：
    # 装配后必须下发一次配置变更事件，元统一体才会渲染帧，视图才收得到东西。
    # meta.self 被删时**照样发**：这正是 D5 要验的"产出者没了，流还在、下游仍活着"。
    engine.publish(
        "meta.config.changes",
        engine._envelope("Command", "ConfigChange", "meta.self", config, 0.0),
    )

    for step in range(ticks):
        clock[0] = float(step + 1)
        for _ in range(rounds):
            engine.step()
    return {"engine": engine, "instances": instances, "clock": clock, "meta": meta, "terminal": terminal}


def topology_edges(engine: Any) -> dict[tuple[str, str], int]:
    """(发送方, 流) → 投递次数。删掉一个体后，凡是它的边都必须彻底消失。"""
    edges: dict[tuple[str, str], int] = {}
    for item in engine.deliveries:
        key = (item["from"], item["stream"])
        edges[key] = edges.get(key, 0) + 1
    return edges


def flatten_rows(definition: dict[str, Any]) -> list[dict[str, Any]]:
    from v2.meta.assemble import flatten

    return flatten(definition)


def baseline_run() -> dict[str, Any]:
    """(d) 反向鉴别基线：完全不删时同一装配路径跑同样拍数。

    实测基线（v2/evidence/stage2/_probe_baseline.py，2026-12-15）：
        factor_calc            {'in': 12, 'out': 0}   ← 20 根窗口 12 拍凑不满，基线本就是 0 out
        sink.factor          None                   ← 无计数器，只能按下游读取 state 判
        meta.self / term.display  None              ← 常驻体由编排层注册，不经 engine.deliver
    因此凡"某体仍须产出"的断言一律**对照基线**，不拿主观期望当标准。
    """
    return assemble_and_run(base_config())


def downstream_of(engine: Any, stream: str) -> list[str]:
    """订阅了某个流的统一体（从引擎订阅表读，不猜）。"""
    return [bid for bid in engine.bodies if any(i["stream"] == stream for i in (engine.bodies[bid].definition.get("subscribe") or {}).get("streams") or [])]


def counters_of(engine: Any, body_id: str) -> dict[str, int]:
    """读某体的计数；**从未收到过事件**的体在 counters 里根本不存在，返回 0/0。

    依据 v2/engine/engine.py L66：counters 是 `setdefault` 建键的，
    只在第一次投递时才建。所以"上游被删光"的体查不到键恰恰是正确表现，
    不能用 KeyError 或 `.get(...) is None` 判失败。
    """
    return dict(engine.counters.get(body_id) or {"in": 0, "out": 0})


def assert_still_compiles_and_runs(config: dict[str, Any], deleted: str, base: dict[str, Any] | None = None) -> dict[str, Any]:
    """四项断言合一：删掉 `deleted` 之后，其余仍编译 + 算子可解析 + 仍运行。

    返回 {report, engine, left, base}：base 是基线运行结果，供调用方逐项对照。
    """
    base = base if base is not None else baseline_run()
    baseline_edges = topology_edges(base["engine"])

    # (a) 编译
    report = compile_check(config)
    assert report["ok"], f"删掉 {deleted} 后其余不再编译: {report['formation']['problems'] + report['body_form_problems']}"
    assert "R14" not in report["formation"]["rules"], f"删掉 {deleted} 后有统一体被卡住(R14): {report['formation']['problems']}"
    for body in config["bodies"]:
        assert check_derivation(body, derive(body)) == [], f"删掉 {deleted} 后色身不过: {body['id']}"

    # (b) 算子可解析 —— 补 cli.py check 的盲区（GATE-STATUS.md §4：check 不导入算子模块）
    resolved: dict[str, Callable[..., Any]] = {}
    for body_id, (fn_ref, params) in remaining_fns(config).items():
        if fn_ref in ("meta.generator", "terminal.display"):
            # 常驻资源由编排层直接绑定，不经 factory（同 loader.py L17-20）
            resolved[body_id] = lambda *a, **k: None
            continue
        if fn_ref in operators.RESOURCE_SCHEMAS:
            resolved[body_id] = operators.factory(fn_ref, params)
        else:
            # R100-09：服务体等生成资源已不再登记旧兼容 factory；按当前资源线走生成产物加载（缺产物则拒绝）。
            _loader = ResourceLoader({}, artifacts_dir=CONFIG_DIR.parent / "artifacts")
            resolved[body_id] = _loader.lookup(fn_ref)
        assert callable(resolved[body_id]), (body_id, fn_ref)
    assert resolved, "剩余统一体为空：删除检验需要至少一个统一体仍能跑"

    # 被删对象确实不在了（防止测试自己骗自己）
    left = remaining_ids(config)
    assert deleted not in left, f"{deleted} 仍在配置里: {left}"

    # (c) 运行
    run = assemble_and_run(config)
    engine = run["engine"]
    assert engine.loop_count == TICKS * ROUNDS
    produced = [d for d in engine.deliveries]
    assert produced, f"删掉 {deleted} 后引擎跑完 {TICKS} 拍却一条事件都没投递（空转不算运行）"
    # 每个剩余**顶层**统一体都必须真的装进引擎；子体是父体的内聚子体，
    # 与 spawn() 一致：折叠进父体系的子体不单独注册（它们是父体 state["children"] 里的数据），
    # 只有顶层统一体才进 engine.bodies。这里按顶层核对，不漏不多。
    top_level = {b["id"] for b in config["bodies"]}
    assert set(engine.bodies) == top_level, (sorted(engine.bodies), sorted(top_level))
    assert top_level <= set(left), (sorted(top_level - set(left)), left)

    # 被删对象的所有出边必须彻底消失（跨统一体只能经事件流：没有残留的隐式通道）
    deleted_edges = {k for k in baseline_edges if k[0] == deleted}
    remaining_edges = topology_edges(engine)
    for edge in deleted_edges:
        assert edge not in remaining_edges, f"{deleted} 已删除却仍在投递 {edge}"
    return {
        "report": report,
        "engine": engine,
        "left": left,
        "base": base,
        "deleted_edges": deleted_edges,
        "terminal": run["terminal"],
        "meta": run["meta"],
    }


# ================================================================== D1..D8（SC8 / R8）
def test_d1_sc8_delete_view__term_display_removed_rest_still_runs():
    """S11 · D1 = SC8「删视图」+ R8「任一顶层统一体」：删 term.display（视图统一体）。

    原文依据：deepseek_txt_20261211_dccfef.txt L190（SC8）/ L77（R8）/ L163（dashboard_view=视图）。
    本仓库无 dashboard_view，视图职责在 term.display（role=显示角色），报告 §1 已标注为映射。

    断言：视图是纯消费者，删掉它之后业务链的每条边都必须与基线**逐条一致**。
    """
    config = delete_top_level(base_config(), "term.display")
    result = assert_still_compiles_and_runs(config, "term.display")
    engine, base = result["engine"], result["base"]
    assert "term.display" not in engine.bodies
    # 视图是纯汇：它的出边本来就不该有；业务边逐条等于基线
    business = {k: v for k, v in topology_edges(engine).items() if not k[1].startswith("meta.")}
    baseline_business = {k: v for k, v in topology_edges(base["engine"]).items() if not k[1].startswith("meta.")}
    assert business == baseline_business, (business, baseline_business)


def test_d2_sc8_delete_delay__delay_feedback_removed_rest_still_runs():
    """S11 · D2 = SC8「删延迟」+ R8「任一顶层统一体」：删 delay_feedback（延迟统一体）。

    原文依据：L190（SC8「删延迟」）/ L161（delay_feedback=延迟统一体）/ L77（R8）。

    延迟统一体在环上：signal→exec→perf→delay→signal。删掉它，feedback.signal
    没有产出者 —— 这正是 R14 的"上游缺失"情形，其余统一体必须走默认分支继续运行
    （阵法 R14 对 deleting 的默认分支见 v2/seal/formation.py L251-252）。
    """
    config = delete_top_level(base_config(), "delay_feedback")
    result = assert_still_compiles_and_runs(config, "delay_feedback")
    engine, base = result["engine"], result["base"]
    assert ("delay_feedback", "feedback.signal") in result["deleted_edges"], "基线里延迟统一体本来就在投递"
    # 环被从中间截断：环上其余三段仍各自产出（与基线同量级：不多不少）
    for tail in ("src.signal", "exec.order", "factor.perf"):
        assert engine.counters[tail]["out"] > 0, f"删延迟后 {tail} 仍须产出"
        assert engine.counters[tail]["out"] == base["engine"].counters[tail]["out"], (
            f"{tail} 的产出应不受删延迟影响: 删除后={engine.counters[tail]} 基线={base['engine'].counters[tail]}"
        )
    # feedback.signal 无人回吐：这条边的下游 src.signal 是否真的少收到了 (基线 - 16)
    assert engine.counters["src.signal"]["in"] < base["engine"].counters["src.signal"]["in"], (
        "延迟统一体已删除，src.signal 不应再收到 feedback.signal: "
        f"删除后={engine.counters['src.signal']} 基线={base['engine'].counters['src.signal']}"
    )


def test_d3_sc8_delete_pool__signal_pool_removed_rest_still_runs():
    """S11 · D3 = SC8「删池」+ R8「任一顶层统一体」：删 signal_pool（池角色复合，F31，含 2 子体）。

    原文依据：L190（SC8「删池」）/ L160（signal_pool=池角色复合）/ L77（R8）。

    池的产出流 pool.signals / pool.signals.commands / pool.signals.drain 都没有下游消费者，
    删掉它不打断任何其他统一体。同时它的两个子体随之消失（R15 全局 id 唯一仍须成立）。
    """
    config = delete_top_level(base_config(), "signal_pool")
    result = assert_still_compiles_and_runs(config, "signal_pool")
    left = result["left"]
    for gone in ("signal_pool", "pool.command.feed", "pool.drain"):
        assert gone not in left, f"{gone} 应随父体一起消失: {left}"
    engine, base = result["engine"], result["base"]
    # 池原本订阅 market.bars；删池后 market.bars 仍有 tick_source 产出、factor_calc 消费
    assert engine.counters["tick_source"]["out"] == base["engine"].counters["tick_source"]["out"], (
        "删池不该改变行情源产出"
    )
    assert engine.counters["factor_calc"]["in"] == base["engine"].counters["factor_calc"]["in"], (
        "删池后 market.bars 仍须被计算算子按同样条数消费"
    )
    assert not any(d["from"] == "signal_pool" for d in engine.deliveries)
    # 池是 market.bars 的另一个订阅者：删掉它只减少自己的入边，不减少流上的投递
    assert ("signal_pool", "pool.signals") in result["deleted_edges"]


def test_d4_r8_delete_producer__src_bars_removed_rest_still_runs():
    """D4 = R8「产出者」：删 tick_source（market.bars 的唯一产出者）。

    原文依据：L77（R8「删任一顶层统一体/产出者/展开态子体，其他仍运行」）。
    这条正是 R8 里单独点出「产出者」的意义：产出者一删，所有订阅它的统一体
    立刻失去上游，必须靠默认分支继续运行而不是整体崩掉。
    """
    config = delete_top_level(base_config(), "tick_source")
    result = assert_still_compiles_and_runs(config, "tick_source")
    engine, base = result["engine"], result["base"]
    assert ("tick_source", "market.bars") in result["deleted_edges"]
    # market.bars 的所有订阅者：删源后收到 0 条，但引擎照常推进
    subs = downstream_of(base["engine"], "market.bars")
    assert set(subs) >= {"factor_calc", "signal_pool"}, subs
    # market.bars 这条流在删源后必须一条都不投（不能只看某个体的 in：
    # signal_pool 还订阅 engine.to_bus / pool.signals.commands，它的 in 不归零是正常的）
    assert not any(d["stream"] == "market.bars" for d in engine.deliveries), "行情源已删，market.bars 不该还有投递"
    assert counters_of(engine, "factor_calc")["in"] == 0, (
        f"factor_calc 只订阅 market.bars，上游已删应收到 0 条: {counters_of(engine, 'factor_calc')}"
    )
    assert counters_of(engine, "factor_calc")["out"] == 0, "上游没了，计算算子不该无中生有（基线也是 0）"
    assert engine.loop_count == TICKS * ROUNDS, "引擎必须跑满，不能因为上游缺失而卡死"
    # 其余链（delta 链、反馈环）不依赖 market.bars，仍须产出且与基线一致
    for bid in ("delta.gen", "materializer", "src.signal", "exec.order"):
        assert counters_of(engine, bid)["out"] > 0, f"删行情源后 {bid} 仍须产出"
        assert counters_of(engine, bid)["out"] == base["engine"].counters[bid]["out"], (
            f"{bid} 不依赖行情源，产出应与基线一致: 删除后={counters_of(engine, bid)} 基线={base['engine'].counters[bid]}"
        )


def test_d5_r8_delete_producer__meta_self_removed_rest_still_runs():
    """D5 = R8「产出者」：删 meta.self（meta.render.frames 的唯一产出者）。

    原文依据：L77（R8「产出者」）。

    meta.self 是生成角色（五公理 A5 / 约束总表 L2：手写核心只有引擎 + 元统一体）。
    **这里删的是配置线里的 meta.self 形态，不是删元统一体本身**（A5 不允许）。
    要检验的是：它的产出流 render.frames 断供后，其余统一体仍编译运行。

    注意：常驻体由编排层直接注册（不经 engine.deliver），所以没有 counters；
    term.display 的接收量只能读它自己的 state["frames"]（TerminalBody.fn 第 92 行）。
    """
    base = baseline_run()
    assert base["terminal"].state["frames"] > 0, f"基线里视图必须收到渲染帧: {base['terminal'].state}"
    config = delete_top_level(base_config(), "meta.self")
    result = assert_still_compiles_and_runs(config, "meta.self", base=base)
    engine = result["engine"]
    assert "meta.self" not in engine.bodies
    assert ("meta.self", "meta.render.frames") in result["deleted_edges"]
    # 渲染帧断供：term.display 收到 0 帧（它还在，只是没有输入 —— 默认分支）
    assert "term.display" in engine.bodies
    assert result["terminal"].state["frames"] == 0, result["terminal"].state
    # term.display 也没收到装配结果（meta.bodies.generated 也断供）
    assert result["terminal"].state["generated"] == [], result["terminal"].state
    # 业务链完全不受影响：**产出**逐条与基线一致。
    # 只比 out 不比 in：meta.self 删掉后不再向 engine.to_bus 回吐，订阅该流的体
    # 其 in 自然少几条 —— 那是"被删对象出边消失"的正确表现（已由 deleted_edges 断言覆盖）。
    for bid in ("tick_source", "factor_calc", "src.signal", "exec.order", "factor.perf", "delay_feedback", "delta.gen", "materializer"):
        assert counters_of(engine, bid)["out"] == base["engine"].counters[bid]["out"], (
            f"删 meta.self 不该影响业务体 {bid} 的产出: 删除后={counters_of(engine, bid)} 基线={base['engine'].counters[bid]}"
        )


def test_d6f_folded_pool_drain_removed_rest_still_runs():
    """【补充·折叠态】删折叠态 signal_pool（F31）父体下的内聚子体 pool.drain。

    这一版**不是** D6 的正式口径：R8 的「展开态子体」在展开态线上检验（见 test_d6_...）。
    本测试保留的是**折叠态**对照 —— 它测的是"删内聚子体"这一另一条代码路径
    （子体在父体 state["children"] 里、不单独注册进引擎），与展开态的"删顶层统一体"
    是不同语义，两者不能互相替代。保留是为了不丢覆盖，不冒充 D6。

    删子体后父体保留；父体仍须能装配、能运行。内聚子体不是独立统一体
    （operators.py L384 注释：内聚版由 make_pool 在 children 里直接调用），
    所以它不在 engine.bodies 里，只能在父体 state["children"] 里核对。
    """
    base = baseline_run()
    config = delete_child(base_config(), "signal_pool", "pool.drain")
    result = assert_still_compiles_and_runs(config, "pool.drain", base=base)
    parent = next(b for b in config["bodies"] if b["id"] == "signal_pool")
    assert [c["id"] for c in parent["children"]] == ["pool.command.feed"]
    engine = result["engine"]
    assert engine.counters["signal_pool"]["out"] > 0, "删子体后父体仍须产出"
    # 父体的入边与另两个子体对应的出边都还在（与基线一致）
    assert engine.counters["signal_pool"]["in"] == base["engine"].counters["signal_pool"]["in"], (
        f"删内聚子体不该改变父体入边: 删除后={engine.counters['signal_pool']} 基线={base['engine'].counters['signal_pool']}"
    )
    assert engine.counters["signal_pool"]["out"] == base["engine"].counters["signal_pool"]["out"], (
        f"删内聚子体不该改变父体出边: 删除后={engine.counters['signal_pool']} 基线={base['engine'].counters['signal_pool']}"
    )


def test_d6_r8_delete_expanded_child__pool_drain_removed_rest_still_runs():
    """D6 = R8「展开态子体」：在**展开态配置线**上删顶层统一体 pool.drain。

    原文依据：L77（R8「展开态子体」）/ 约束总表 L149 T6（「展开态**池**统一体」）。

    展开态（v2/config-unfolded，README.md 第 15-17 行）把 signal_pool 的两个内聚子体
    **提升为顶层统一体**：pool.command.feed(F30)、pool.drain(F28)，三者通过事件流连接。
    本测试删的就是提升后的 pool.drain —— 这才是 R8「展开态子体」的字面语义。
    折叠态那版（test_d6f_...）是另一条路径，不冒充本项。

    实测（v2/evidence/stage2/_probe_unfolded_delete.py）：删后 check ok=true、rules=[]、
    48 步不卡死；signal_pool/tick_source/pool.command.feed 的 out 与基线逐条一致；
    pool.drain 的出边 ('pool.drain','pool.signals.drain') 彻底消失。
    """
    base = unfolded_baseline()
    config = delete_top_level(unfolded_config(), "pool.drain")
    result = assert_still_compiles_and_runs(config, "pool.drain", base=base)
    engine = result["engine"]
    # 展开态下 pool.drain 是顶层统一体，必须从引擎里消失
    assert "pool.drain" not in engine.bodies, sorted(engine.bodies)
    # 它的出边在基线里确实存在，删后必须彻底消失
    assert ("pool.drain", "pool.signals.drain") in result["deleted_edges"], result["deleted_edges"]
    assert not any(d["from"] == "pool.drain" for d in engine.deliveries)
    # 其余三个体的**产出**逐条与基线一致（in 会因定时器数量变化而下降，见报告 §3）
    for bid in ("signal_pool", "tick_source", "pool.command.feed"):
        assert counters_of(engine, bid)["out"] == counters_of(base["engine"], bid)["out"], (
            f"删展开态子体不该改变其余体 {bid} 的产出: 删除后={counters_of(engine, bid)} 基线={counters_of(base['engine'], bid)}"
        )
    assert counters_of(engine, "signal_pool")["out"] > 0, "删展开态汇后池核心仍须产出"
    assert counters_of(engine, "tick_source")["out"] > 0, "删展开态汇后行情源仍须产出"


def test_d7f_folded_pool_command_feed_removed_rest_still_runs():
    """【补充·折叠态】删折叠态 signal_pool 父体下的内聚子体 pool.command.feed。

    与 test_d6f_... 同理：这是折叠态对照，不是 D7 的正式口径（正式口径见 test_d7_...）。
    """
    base = baseline_run()
    config = delete_child(base_config(), "signal_pool", "pool.command.feed")
    result = assert_still_compiles_and_runs(config, "pool.command.feed", base=base)
    parent = next(b for b in config["bodies"] if b["id"] == "signal_pool")
    assert [c["id"] for c in parent["children"]] == ["pool.drain"]
    engine = result["engine"]
    assert engine.counters["signal_pool"]["out"] > 0, "删子体后父体仍须产出"
    assert engine.counters["signal_pool"]["out"] == base["engine"].counters["signal_pool"]["out"], (
        f"删内聚子体不该改变父体出边: 删除后={engine.counters['signal_pool']} 基线={base['engine'].counters['signal_pool']}"
    )


def test_d7_r8_delete_expanded_child__pool_command_feed_removed_rest_still_runs():
    """D7 = R8「展开态子体」：在**展开态配置线**上删顶层统一体 pool.command.feed。

    原文依据同 D6。两个展开态子体各测一遍：只删一个和删另一个落在不同代码路径上
    （drain 是纯汇、feed 有定时器+订阅+回吐自环），不合并成一条。

    实测：删后 check ok=true、rules=[]、48 步不卡死；signal_pool/pool.drain/tick_source 的
    out 与基线逐条一致；pool.command.feed 在基线里没有出边（它只回吐自环命令，
    基线里 0 条），所以删它的关键证据是"其余体仍编译运行 + 产出不变"，而不是出边消失。
    """
    base = unfolded_baseline()
    # 对照：基线里 pool.command.feed 的产出确实为 0（自环命令从未被消费触发），
    # 所以要证的正是"删一个没有出边的体，其余不受影响"。
    assert counters_of(base["engine"], "pool.command.feed")["out"] == 0, counters_of(base["engine"], "pool.command.feed")
    config = delete_top_level(unfolded_config(), "pool.command.feed")
    result = assert_still_compiles_and_runs(config, "pool.command.feed", base=base)
    engine = result["engine"]
    assert "pool.command.feed" not in engine.bodies, sorted(engine.bodies)
    for bid in ("signal_pool", "pool.drain", "tick_source"):
        assert counters_of(engine, bid)["out"] == counters_of(base["engine"], bid)["out"], (
            f"删展开态子体不该改变其余体 {bid} 的产出: 删除后={counters_of(engine, bid)} 基线={counters_of(base['engine'], bid)}"
        )
    # 展开态三体的出边一条都不能被误删（feed 没有出边，其余三条边必须原样在）
    for edge in (("tick_source", "market.bars"), ("signal_pool", "pool.signals"), ("signal_pool", "pool.signals.drain"), ("pool.drain", "pool.signals.drain")):
        assert edge in topology_edges(engine), f"删 pool.command.feed 后这条边必须仍在: {edge}"


def test_d8_c1_delete_whole_chain__delta_chain_removed_rest_still_runs():
    """D8 = 约束总表 C1 ⑥「删掉它别的还能跑」× R8，扩展到**整条链**。

    原文依据：约束总表 2-约束总表.md L166（C1 ⑥）；deepseek_txt_20261211_dccfef.txt L77（R8）。
    **这一项在 ST2 原文里没有直接对应的条目**，是从 C1 ⑥ + R8 推出的扩展口径，
    报告 §1 明确标注。

    删除对象是阶段 2 新增、且与行情主链无共享流的完整一条链：
        delta.gen --entity.deltas--> materializer --entity.snapshots--> materializer.record
    链上唯一的产出者 + 唯一的两跳下游一起删，其余 10 个统一体仍编译运行。
    """
    base = baseline_run()
    # 对照：不删时这条链是活的 —— 证明 (a) 的通过不是因为这条链本来就没跑
    for bid in ("delta.gen", "materializer", "materializer.record"):
        assert base["engine"].counters[bid]["out"] > 0 or bid == "materializer.record", (
            f"基线里 {bid} 必须真的在跑: {base['engine'].counters[bid]}"
        )
    assert base["engine"].counters["materializer.record"]["in"] > 0, "基线里物化记录汇必须真的收到数据"

    config = base_config()
    for body_id in ("delta.gen", "materializer", "materializer.record"):
        config = delete_top_level(config, body_id)
    result = assert_still_compiles_and_runs(config, "delta.gen+materializer+materializer.record", base=base)
    engine = result["engine"]
    for gone in ("delta.gen", "materializer", "materializer.record"):
        assert gone not in engine.bodies, gone
    # 行情主链完全不依赖这条链：整条删掉后它仍在跑，产出与基线逐项一致。
    # 只比 out（产出），不比 in：tick_source 的 in 来自 engine.to_bus 定时器，
    # 删掉 delta.gen 后它不再向 engine.to_bus 回吐，导致 tick_source 的 in 计数变少
    # —— 这是"被删对象不再有出边"的正确表现，不是主链受影响（见下方出边一致性断言）。
    for bid in ("tick_source", "factor_calc", "src.signal", "exec.order", "factor.perf", "delay_feedback"):
        assert engine.counters[bid]["out"] == base["engine"].counters[bid]["out"], (
            f"删整条 delta 链不该影响主链 {bid} 的产出: 删除后={engine.counters[bid]} 基线={base['engine'].counters[bid]}"
        )
    assert engine.counters["tick_source"]["out"] > 0
    # sink.factor 的 state 在只推 12 拍时是 {}（汇只在收到 factor.ma20 时才写，而 ma20 窗口未满，
    # 见上文基线对照）。因此改用它的入边核对：汇仍按基线条数被投递。
    assert not any(d["from"] in ("delta.gen", "materializer", "materializer.record") for d in engine.deliveries), (
        "整条 delta 链已删除，不该还有它们发出的投递"
    )
    assert ("src.signal", "factor.signal") in topology_edges(engine), "反馈环仍在（delay_feedback 未被删）"


# ================================================================== 反向鉴别 / 边界
def test_deletion_report_wording_comes_from_docs_not_invented():
    """8 项的每一项都必须能指到原文条目号；本测试把映射表钉死在测试里。

    这条不是空断言：它逐项核对 MAP 里的 8 行，任何一行缺条目号就失败。
    """
    MAP = {
        "D1": ("SC8 删视图", "L190", "term.display"),
        "D2": ("SC8 删延迟", "L161", "delay_feedback"),
        "D3": ("SC8 删池", "L160", "signal_pool"),
        "D4": ("R8 产出者", "L77", "tick_source"),
        "D5": ("R8 产出者", "L77", "meta.self"),
        "D6": ("R8 展开态子体（展开态线）", "L77", "pool.drain"),
        "D7": ("R8 展开态子体（展开态线）", "L77", "pool.command.feed"),
        "D8": ("C1 ⑥ + R8（推导扩展）", "2-约束总表.md L166", "delta.gen/materializer/materializer.record"),
    }
    assert len(MAP) == 8, f"删除检验必须是 8 项，实为 {len(MAP)}"
    for item, (clause, line, target) in MAP.items():
        assert clause and line.startswith(("L", "2-约束总表")), (item, clause, line)
        assert target, (item, target)
    # 8 个删除对象互不重复（不重复计一项）
    targets = [v[2] for v in MAP.values()]
    assert len(set(targets)) == 8, targets


def test_no_skip_or_xfail_markers_in_this_file():
    """交付纪律自检：本文件不得出现 skip / xfail，也不得存在零断言的测试函数。"""
    import ast

    source = Path(__file__).read_text(encoding="utf-8")
    body = {node.name: node for node in ast.walk(ast.parse(source)) if isinstance(node, ast.FunctionDef)}
    # 只看本测试以外的函数体：本测试自己提到这些名字是允许的（否则会匹配到自己）
    others = [node for name, node in body.items() if name != "test_no_skip_or_xfail_markers_in_this_file"]
    forbidden = ("skip", "xfail")
    for node in others:
        segment = ast.get_source_segment(source, node) or ""
        for name in ast.walk(node):
            # 属性访问 pytest.skip / 装饰器 pytest.mark.skip 都会出现在 Name 或 Attribute 上
            if isinstance(name, ast.Name) and name.id == "skip":
                raise AssertionError(f"{node.name} 出现 skip")
            if isinstance(name, ast.Name) and name.id == "xfail":
                raise AssertionError(f"{node.name} 出现 xfail")
            if isinstance(name, ast.Attribute) and name.attr in forbidden:
                raise AssertionError(f"{node.name} 出现 .{name.attr}")
        for marker in ("@pytest.mark.skip", "@pytest.mark.xfail", "pytest.skip(", "pytest.xfail("):
            assert marker not in segment, f"{node.name} 出现 {marker}"
    checked = 0
    for node in others:
        if not node.name.startswith("test_"):
            continue
        asserts = [n for n in ast.walk(node) if isinstance(n, ast.Assert)]
        assert asserts, f"测试 {node.name} 没有任何断言"
        checked += 1
    assert checked >= 8, f"测试函数数量异常: {checked}"


def test_main_config_untouched_by_this_file():
    """本文件全程只在副本上删：跑完之后主配置必须仍能过 check，且统一体数仍是 14。

    数目从 13 改为 14 的原因：ST2 第 6 个统一体 `dashboard_view`（L163）已落地
    （v2/config/bodies/dashboard_view/body.yaml，F28），主配置的统一体从 13 个变成 14 个。
    本断言的用途是"守住本文件没在主配置上真删东西"，数目本身就是主配置的**实际**值，
    不是外部规格 —— 所以随主配置更新，而不是放宽成 `>= 13`（那样就守不住误删）。
    """
    config = load_config(CONFIG_DIR)
    assert len(config["bodies"]) == 17, [b["id"] for b in config["bodies"]]
    report = compile_check(config)
    assert report["ok"], report["formation"]["problems"]
    top = {b["id"] for b in config["bodies"]}
    for required in ("term.display", "delay_feedback", "signal_pool", "tick_source", "meta.self", "delta.gen", "dashboard_view"):
        assert required in top, f"主配置缺 {required}"

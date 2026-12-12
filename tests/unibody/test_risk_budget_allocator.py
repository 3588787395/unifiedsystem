# -*- coding: utf-8 -*-
"""risk_budget_allocator（风险预算分配）统一体完整测试——B07 risk 域。

r_specific：R-F04-172（风险预算分配：按 1/vol 逆波动率归一化分配总
预算 risk_budget；vol<=0 不参与逆权、全缺时等权兜底；随波动率更新
逐事件重算）。

§1 真实配置：BUSINESS_DSL 节点 risk.budget_allocator（type
    risk_budget_allocator，params {risk_budget 0.10}，subscribe
    factor.value，produce risk.risk_budget）。
§2 全系统上下文：真实全量图运行（build_system，seed=7）：
    factor.value（7 消费者共享流）→ risk.budget_allocator →
    risk.risk_budget（Snapshot 悬垂流）。
§3 功能面：DSL 实例与初态、前 5 帧静默期、批量 4 例逐事件滚动归一
    化（逆权快照逐位复算，payload 探针 S1 校准；二次源逐位复算）、
    raw=0 等权兜底（share=_round(budget/n,8)）、raw<0 跳过、非
    volatility 因子跳过、E-5 修复回归（events 双计撤销：仅 allocations
    单计；旧态残留 events 键兼容透传，见
    test_old_state_residual_events_key_harmless）、40 帧自然流全量第二源
    （A2 重锚：旧「allocations 48、events 48」双计表述随 E-5 撤销
    events，仅 allocations 48；budgets 终值精确）、直构校验（反）、
    工厂校验（反）、确定性复跑等价。

第二源纪律：期望值由本文件内联重实现（vols 滚动/inverse={1/v if
    v>0 else 0}/total>0 → budgets[s]=_round(budget×inv/total)（6
    位）否则等权 _round(budget/n, 8)（8 位）逐位镜像 bodies.business.
    RiskBudgetAllocatorBody L5358-5407 的双精度算术）从 factor.value
    trace 记录（processed，按 seq）独立复算；绝不 import 被测实现求
    期望。
"""

import pytest

from bodies.business import RiskBudgetAllocatorBody
from config.business_graph import BUSINESS_DSL
from config.graph import ConfigError
from conftest import dsl_variant, replay_digest

BODY_ID = "risk.budget_allocator"
NODE_TYPE = "risk_budget_allocator"

# factor.value 共享流全量消费者（探针 3 subscription_table 实测 7 项）
FACTOR_VALUE_CONSUMERS = {
    "factor.combiner",
    "factor.ic_tracker",
    "factor.normalizer",
    "risk.budget_allocator",
    "risk.circuit_breaker",
    "risk.volatility_targeting",
    "signal.threshold",
}

INITIAL_STATE = {
    "risk_budget": 0.1,
    "vols": {},
    "budgets": {},
    # A2 重锚（E-5，b07 裁定）：旧此处有 "events": 0——events 与
    # allocations 在 _run 同点双计恒等，裁定撤销冗余 events 键
    # （ctor/_run/stats 三处对称移除），仅保 allocations 单计数。
    "allocations": 0,
    "passed": 0,
}


def _node():
    for node in BUSINESS_DSL["bodies"]:
        if node.get("id") == BODY_ID:
            return node
    raise AssertionError("DSL 缺少节点: %s" % BODY_ID)


def _r(value, digits=6):
    return round(float(value), int(digits))


def _fv(sym, raw, ts, factor="volatility", price=100.0):
    """factor.value 自然形状（探针 1 实测样例镜像）。"""
    return {
        "id": sym,
        "factor": factor,
        "value": raw,
        "raw": raw,
        "price": price,
        "mean": 0.0,
        "std": raw,
        "ts": ts,
    }


def _stream_decl(name):
    for item in BUSINESS_DSL["streams"]:
        if item.get("name") == name:
            return item
    raise AssertionError("DSL 缺少流声明: %s" % name)


def _budget_second(records, params):
    """第二源：逐位镜像 RiskBudgetAllocatorBody._run 的逆波动率分配算术。

    返回 (vols, budgets, allocations, payloads)。
    A2 重锚（E-5，b07 裁定）：旧镜像返回 (vols, budgets, allocations,
    events, payloads) 并自增 events——与 allocations 同点双计恒等，
    随实现撤销冗余 events 计数，镜像对称只保 allocations。
    """
    risk_budget = float(params["risk_budget"])
    vols = {}
    budgets = {}
    allocations = 0
    payloads = []
    for record in records:
        payload = record["envelope"]["payload"]
        if str(payload.get("factor") or "") != "volatility":
            continue
        symbol = str(payload.get("id") or record["subject"])
        try:
            current = float(payload.get("raw", 0.0) or 0.0)
        except (TypeError, ValueError):
            continue
        if current < 0.0:
            continue
        vols[symbol] = current
        inverse = {s: (1.0 / v if v > 0.0 else 0.0) for s, v in vols.items()}
        total = sum(inverse.values())
        if total > 0.0:
            budgets = {s: _r(risk_budget * inv / total) for s, inv in inverse.items()}
        elif vols:
            share = _r(risk_budget / len(vols), 8)
            budgets = {s: share for s in vols}
        allocations += 1
        payloads.append(
            {
                "id": symbol,
                "risk_budget": _r(risk_budget, 8),
                "vol": _r(vols.get(symbol, 0.0), 8),
                "budget": budgets.get(symbol, 0.0),
                "budgets": dict(budgets),
                "as_of": _r(record["envelope"]["ts"]),
            }
        )
    return vols, budgets, allocations, payloads


def test_dsl_instance_and_wiring(full_graph):
    """【risk_budget_allocator｜用例｜合｜R-F04-172】DSL 实例、初态与装配。"""
    node = _node()
    assert node["type"] == NODE_TYPE
    assert node["label"] == "风险预算分配"
    assert node["role"] == "operator"
    assert node["subscribe"] == ["factor.value"]
    assert node["produce"] == ["risk.risk_budget"]
    assert node["params"] == {"risk_budget": 0.10}

    body = full_graph.body(BODY_ID)
    assert isinstance(body, RiskBudgetAllocatorBody)
    assert body.id == BODY_ID
    assert body.subscribe == ["factor.value"]
    assert body.produce == ["risk.risk_budget"]
    assert body.state == dict(INITIAL_STATE)

    # 装配：因子流 7 消费者全集；预算流悬垂
    assert set(full_graph.engine.subscription_table["factor.value"]) == (
        FACTOR_VALUE_CONSUMERS
    )
    assert full_graph.engine.subscription_table["risk.risk_budget"] == []
    assert _stream_decl("risk.risk_budget") == {
        "name": "risk.risk_budget",
        "schema": ["risk.risk_budget"],
        "key": "subject",
        "order": "FIFO",
        "buffer": "Bounded",
        "semantics": "Snapshot",
        "capacity": 32,
    }


def test_silence_first_frames(full_graph):
    """【risk_budget_allocator｜用例｜正｜R-F04-172】前 5 帧静默：初态不动。"""
    full_graph.run(5)
    assert full_graph.body(BODY_ID).state == dict(INITIAL_STATE)
    assert full_graph.payloads("risk.risk_budget") == []
    assert full_graph.pushed("risk.risk_budget") == 0


def test_injection_batch_running_normalization(full_graph):
    """【risk_budget_allocator｜用例｜合｜R-F04-172】批量 4 例逐事件滚动
    归一化：逆权快照逐位复算（payload 探针 S1 校准；二次源逐位复算）。"""
    cases = [
        # (symbol, raw)
        ("600000.SH", 0.3),
        ("000001.SZ", 0.075),
        ("600519.SH", 0.15),
        ("000858.SZ", 3.0),
    ]
    for symbol, raw in cases:
        full_graph.submit(
            "factor.value", "Evt", "factor.value", symbol,
            _fv(symbol, raw, 1.2), ts=1.2,
        )
    full_graph.run(1)
    state = full_graph.body(BODY_ID).state
    assert state["vols"] == {
        "600000.SH": 0.3,
        "000001.SZ": 0.075,
        "600519.SH": 0.15,
        "000858.SZ": 3.0,
    }
    assert state["budgets"] == {
        "600000.SH": 0.014085,
        "000001.SZ": 0.056338,
        "600519.SH": 0.028169,
        "000858.SZ": 0.001408,
    }
    assert state["allocations"] == 4
    # A2 重锚（E-5，b07 裁定）：旧断言 assert state["events"] == 4——
    # events 与 allocations 同点双计恒等，裁定撤销 events 键，
    # 仅 allocations 单计。
    assert state["passed"] == 1
    payloads = full_graph.payloads("risk.risk_budget")
    expected = [
        {"id": "600000.SH", "risk_budget": 0.1, "vol": 0.3, "budget": 0.1,
         "budgets": {"600000.SH": 0.1}, "as_of": 1.2},
        {"id": "000001.SZ", "risk_budget": 0.1, "vol": 0.075, "budget": 0.08,
         "budgets": {"600000.SH": 0.02, "000001.SZ": 0.08}, "as_of": 1.2},
        {"id": "600519.SH", "risk_budget": 0.1, "vol": 0.15, "budget": 0.028571,
         "budgets": {"600000.SH": 0.014286, "000001.SZ": 0.057143,
                     "600519.SH": 0.028571}, "as_of": 1.2},
        {"id": "000858.SZ", "risk_budget": 0.1, "vol": 3.0, "budget": 0.001408,
         "budgets": {"600000.SH": 0.014085, "000001.SZ": 0.056338,
                     "600519.SH": 0.028169, "000858.SZ": 0.001408},
         "as_of": 1.2},
    ]
    assert payloads == expected
    # 第二源：4 例滚动逆权快照逐位复算
    records = [
        record
        for record in full_graph.trace_events(kind="factor.value")
        if record["status"] == "processed"
    ]
    assert len(records) == 4
    vols, budgets, allocations, expected2 = _budget_second(
        records, _node()["params"]
    )
    assert vols == state["vols"]
    assert budgets == state["budgets"]
    # A2 重锚（E-5，b07 裁定）：旧断言 assert (allocations, events) ==
    # (4, 4)——events 与 allocations 同点双计恒等，裁定撤销冗余
    # events 计数，镜像对称只保 allocations。
    assert allocations == 4
    assert expected2 == payloads


def test_injection_zero_vol_equal_split(full_graph):
    """【risk_budget_allocator｜用例｜反｜R-F04-172】raw=0：逆权不参与
    （total=0）→ 等权兜底 share=_round(budget/n, 8)（探针 S1 校准）。"""
    full_graph.submit(
        "factor.value", "Evt", "factor.value", "000001.SZ",
        _fv("000001.SZ", 0.0, 1.2), ts=1.2,
    )
    full_graph.run(1)
    state = full_graph.body(BODY_ID).state
    assert state["vols"] == {"000001.SZ": 0.0}
    assert state["budgets"] == {"000001.SZ": 0.1}
    assert state["allocations"] == 1
    # A2 重锚（E-5，b07 裁定）：旧断言 assert state["events"] == 1——
    # events 与 allocations 同点双计恒等，裁定撤销 events 键，
    # 仅 allocations 单计。
    assert full_graph.payloads("risk.risk_budget") == [
        {"id": "000001.SZ", "risk_budget": 0.1, "vol": 0.0, "budget": 0.1,
         "budgets": {"000001.SZ": 0.1}, "as_of": 1.2}
    ]


def test_injection_negative_and_other_factor_skipped(full_graph):
    """【risk_budget_allocator｜用例｜反｜R-F04-172】raw<0 跳过、非
    volatility 因子跳过（源码 L5365 continue / L5372 continue）——均
    不计事件；批计数 passed 仍+1（计 _run 调用非事件，business.py
    L5406 批后单增）。"""
    full_graph.submit(
        "factor.value", "Evt", "factor.value", "000001.SZ",
        _fv("000001.SZ", -0.5, 1.2), ts=1.2,
    )
    full_graph.submit(
        "factor.value", "Evt", "factor.value", "000858.SZ",
        _fv("000858.SZ", 0.4, 1.2, factor="momentum"), ts=1.2,
    )
    full_graph.run(1)
    assert full_graph.body(BODY_ID).state == dict(INITIAL_STATE, passed=1)
    assert full_graph.payloads("risk.risk_budget") == []


def test_natural_flow_40f_second_source(full_graph):
    """【risk_budget_allocator｜用例｜合｜R-F04-172】40 帧自然流全量第二源。

    自然流锚点（探针 1/3，seed=7）：因子流 96 例记录（48 波动＋48 非
    波动源）→ 体侧 48 例波动事件 allocations 48、events 48、passed
    12；budgets 终值精确四标的。
    """
    full_graph.run(40)
    state = full_graph.body(BODY_ID).state
    assert state["budgets"] == {
        "000001.SZ": 0.023183,
        "000858.SZ": 0.024796,
        "600000.SH": 0.030711,
        "600519.SH": 0.02131,
    }
    assert state["allocations"] == 48
    # A2 重锚（E-5，b07 裁定）：旧断言 assert state["events"] == 48——
    # events 与 allocations 同点双计恒等，裁定撤销 events 键，
    # 仅 allocations 单计。
    assert state["passed"] == 12
    payloads = full_graph.payloads("risk.risk_budget")
    assert len(payloads) == 48
    assert full_graph.pushed("risk.risk_budget") == 48
    # 第二源：因子流 96 例自然记录（48 波动＋48 非波动因子源）全量
    # 复算——镜像仅认 factor=="volatility"（48 例）
    records = [
        record
        for record in full_graph.trace_events(kind="factor.value")
        if record["status"] == "processed"
    ]
    assert len(records) == 96
    assert sum(
        1
        for record in records
        if str(record["envelope"]["payload"].get("factor") or "")
        == "volatility"
    ) == 48
    vols, budgets, allocations, expected = _budget_second(
        records, _node()["params"]
    )
    assert vols == state["vols"]
    assert budgets == state["budgets"]
    # A2 重锚（E-5，b07 裁定）：旧断言 assert (allocations, events) ==
    # (48, 48)——events 与 allocations 同点双计恒等，裁定撤销冗余
    # events 计数，镜像对称只保 allocations。
    assert allocations == 48
    assert expected == payloads


def test_old_state_residual_events_key_harmless(full_graph):
    """【risk_budget_allocator｜用例｜合｜R-F04-172】E-5 旧态兼容：历史
    状态残留 events 键（旧实现与 allocations 同点双计遗留）经
    deepcopy 透传无害——新实现不读不写该键，逐事件分配照常，残键
    原样保留。"""
    full_graph.submit(
        "factor.value", "Evt", "factor.value", "000001.SZ",
        _fv("000001.SZ", 0.2, 1.2), ts=1.2,
    )
    full_graph.run(1)
    body = full_graph.body(BODY_ID)
    assert body.state["allocations"] == 1
    # 模拟旧实现遗留残键（E-5 后 ctor/_run 不再有 events）
    body.state["events"] = 99
    full_graph.submit(
        "factor.value", "Evt", "factor.value", "000858.SZ",
        _fv("000858.SZ", 0.4, 2.4), ts=2.4,
    )
    full_graph.run(1)  # 不抛异常即兼容；残键 deepcopy 透传
    state = body.state
    assert state["events"] == 99  # 残键原样保留（新实现不读不写）
    assert state["allocations"] == 2  # 分配计数照常
    assert state["vols"] == {"000001.SZ": 0.2, "000858.SZ": 0.4}
    assert state["budgets"] == {"000001.SZ": 0.066667, "000858.SZ": 0.033333}
    assert len(full_graph.payloads("risk.risk_budget")) == 2


def test_validation_direct_body():
    """【risk_budget_allocator｜用例｜反｜R-F04-172】直构参数校验
    （ValueError）。"""
    with pytest.raises(ValueError, match="总风险预算必须为正: 0"):
        RiskBudgetAllocatorBody(risk_budget=0)
    with pytest.raises(ValueError, match="总风险预算必须为正: -0.1"):
        RiskBudgetAllocatorBody(risk_budget=-0.1)
    with pytest.raises(ValueError, match="总风险预算必须为正: nan"):
        RiskBudgetAllocatorBody(risk_budget=float("nan"))
    # 合法界：极小正预算
    ok = RiskBudgetAllocatorBody(risk_budget=1e-9)
    assert ok.risk_budget == 1e-9


def test_validation_factory(make_graph):
    """【risk_budget_allocator｜用例｜反｜R-F04-172】DSL 工厂校验
    （ConfigError，消息与探针 2 S12 矩阵逐字一致）。"""
    with pytest.raises(ConfigError) as excinfo:
        make_graph(dsl=dsl_variant(BODY_ID, params={"risk_budget": "x"}))
    assert str(excinfo.value) == "总风险预算必须是数值: risk.budget_allocator（'x'）"
    with pytest.raises(ConfigError) as excinfo:
        make_graph(dsl=dsl_variant(BODY_ID, params={"risk_budget": 0}))
    assert str(excinfo.value) == (
        "风险预算分配 risk.budget_allocator 配置非法: 总风险预算必须为正: 0.0"
    )
    with pytest.raises(ConfigError) as excinfo:
        make_graph(dsl=dsl_variant(BODY_ID, params={"risk_budget": -0.1}))
    assert str(excinfo.value) == (
        "风险预算分配 risk.budget_allocator 配置非法: 总风险预算必须为正: -0.1"
    )


def test_determinism_replay(full_graph, make_graph):
    """【risk_budget_allocator｜用例｜合｜R-F04-172】确定性复跑等价
    （40 帧）。"""
    full_graph.run(40)
    assert full_graph.digest() == replay_digest(make_graph, BUSINESS_DSL, 40)

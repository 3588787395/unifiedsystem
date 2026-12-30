# -*- coding: utf-8 -*-
"""volatility_targeting（波动率目标）统一体完整测试——B07 risk 域。

r_specific：R-F04-165（波动率目标：缩放系数＝目标波动率/当前波动率，
夹在 [min_scale, max_scale]；当前波动率为零视为无信息满配；只取
factor=="volatility" 的事件）。

§1 真实配置：BUSINESS_DSL 节点 risk.volatility_targeting（type
    volatility_targeting，params {target_vol 0.15, max_scale 2.0,
    min_scale 0.1}，subscribe factor.value，produce risk.vol_target）。
§2 全系统上下文：真实全量图运行（build_system，seed=7），链路
    factor.volatility → factor.value（7 消费者共享流）→
    risk.volatility_targeting → risk.vol_target（Snapshot 悬垂流）。
§3 功能面：DSL 实例与初态、前 5 帧静默期、一批 4 标的缩放边界矩阵
    （0.5/上限 2.0/1.0/下限 0.1，二次源）、raw=0 满配、raw<0 跳过、
    非 volatility 因子跳过、40 帧自然流全量第二源、直构校验（反）、
    工厂校验（反）、确定性复跑等价。

第二源纪律：期望值由本文件内联重实现（缩放公式逐位镜像
bodies.business.VolatilityTargetingBody L4689-4707：raw<0 跳过、
current<=0 满配、clamp(target/current)、current_vol/scale 舍入 8/6 位）
从 factor.value trace 记录（processed，factor=="volatility"）独立复算；
绝不 import 被测实现求期望。
"""

import pytest

from bodies.business import VolatilityTargetingBody
from config.business_graph import BUSINESS_DSL
from config.graph import ConfigError
from conftest import dsl_variant, replay_digest

BODY_ID = "risk.volatility_targeting"
NODE_TYPE = "volatility_targeting"

# factor.value 共享流全量消费者（探针 1 subscription_table 实测）
VALUE_CONSUMERS = {
    "factor.ic_tracker",
    "factor.normalizer",
    "factor.combiner",
    "risk.volatility_targeting",
    "risk.circuit_breaker",
    "risk.budget_allocator",
    "signal.threshold",
}

INITIAL_STATE = {
    "target_vol": 0.15,
    "max_scale": 2.0,
    "min_scale": 0.1,
    "current_vol": 0.0,
    "scale": 0.0,
    "events": 0,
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


def _vol_target_second(records, params):
    """第二源：逐位镜像 VolatilityTargetingBody._run 的缩放算术。

    返回 (current_vol, scale, events, payloads)。
    """
    target_vol = float(params["target_vol"])
    max_scale = float(params["max_scale"])
    min_scale = float(params["min_scale"])
    current_out = scale_out = 0.0
    events = 0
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
        scale = max_scale if current <= 0.0 else min(
            max(target_vol / current, min_scale), max_scale
        )
        current_out = _r(current, 8)
        scale_out = _r(scale)
        events += 1
        payloads.append(
            {
                "id": symbol,
                "target_vol": _r(target_vol, 8),
                "current_vol": _r(current, 8),
                "scale": _r(scale),
                "max_scale": _r(max_scale),
                "as_of": _r(float(record["envelope"]["ts"])),
            }
        )
    return current_out, scale_out, events, payloads


def test_dsl_instance_and_wiring(full_graph):
    """【volatility_targeting｜用例｜合｜R-F04-165】DSL 实例、初态与装配。"""
    node = _node()
    assert node["type"] == NODE_TYPE
    assert node["label"] == "波动率目标"
    assert node["role"] == "operator"
    assert node["subscribe"] == ["factor.value"]
    assert node["produce"] == ["risk.vol_target"]
    assert node["params"] == {"target_vol": 0.15, "max_scale": 2.0, "min_scale": 0.1}

    body = full_graph.body(BODY_ID)
    assert isinstance(body, VolatilityTargetingBody)
    assert body.id == BODY_ID
    assert body.subscribe == ["factor.value"]
    assert body.produce == ["risk.vol_target"]
    assert body.state == dict(INITIAL_STATE)

    # 装配：factor.value 订阅者全集（探针 1 实测 7 消费者）
    subscribers = set(full_graph.engine.subscription_table["factor.value"])
    assert subscribers == VALUE_CONSUMERS
    assert full_graph.engine.subscription_table["risk.vol_target"] == []
    assert _stream_decl("risk.vol_target") == {
        "name": "risk.vol_target",
        "schema": ["risk.vol_target"],
        "key": "subject",
        "order": "FIFO",
        "buffer": "Bounded",
        "semantics": "Snapshot",
        "capacity": 32,
    }


def test_silence_first_frames(full_graph):
    """【volatility_targeting｜用例｜正｜R-F04-165】前 5 帧静默：初态不动。"""
    full_graph.run(5)
    assert full_graph.body(BODY_ID).state == dict(INITIAL_STATE)
    assert full_graph.pushed("risk.vol_target") == 0
    assert full_graph.payloads("risk.vol_target") == []


def test_injection_scale_boundary_matrix(full_graph):
    """【volatility_targeting｜用例｜合｜R-F04-165】一批 4 标的缩放边界矩阵：
    0.3→0.5、0.075→上限 2.0、0.15→1.0、3.0→下限 0.1（二次源逐位复算）。"""
    batch = [
        ("600000.SH", 0.3),
        ("000001.SZ", 0.075),
        ("600519.SH", 0.15),
        ("000858.SZ", 3.0),
    ]
    for sym, raw in batch:
        full_graph.submit(
            "factor.value", "Evt", "factor.value", sym,
            _fv(sym, raw, 1.2), ts=1.2,
        )
    full_graph.run(1)
    state = full_graph.body(BODY_ID).state
    assert state["current_vol"] == 3.0
    assert state["scale"] == 0.1
    assert state["events"] == 4
    assert state["passed"] == 1
    payloads = full_graph.payloads("risk.vol_target")
    assert payloads == [
        {"id": "600000.SH", "target_vol": 0.15, "current_vol": 0.3, "scale": 0.5, "max_scale": 2.0, "as_of": 1.2},
        {"id": "000001.SZ", "target_vol": 0.15, "current_vol": 0.075, "scale": 2.0, "max_scale": 2.0, "as_of": 1.2},
        {"id": "600519.SH", "target_vol": 0.15, "current_vol": 0.15, "scale": 1.0, "max_scale": 2.0, "as_of": 1.2},
        {"id": "000858.SZ", "target_vol": 0.15, "current_vol": 3.0, "scale": 0.1, "max_scale": 2.0, "as_of": 1.2},
    ]
    # 第二源：从 factor.value trace 记录逐位复算
    records = [
        record
        for record in full_graph.trace_events(kind="factor.value")
        if record["status"] == "processed"
    ]
    assert len(records) == 4
    current_out, scale_out, events, expected = _vol_target_second(
        records, _node()["params"]
    )
    assert (current_out, scale_out, events) == (3.0, 0.1, 4)
    assert payloads == expected


def test_injection_raw_zero_full_allocation(full_graph):
    """【volatility_targeting｜用例｜正｜R-F04-165】raw=0：无信息满配 2.0。"""
    full_graph.submit(
        "factor.value", "Evt", "factor.value", "000001.SZ",
        _fv("000001.SZ", 0.0, 1.2), ts=1.2,
    )
    full_graph.run(1)
    state = full_graph.body(BODY_ID).state
    assert state["current_vol"] == 0.0
    assert state["scale"] == 2.0
    assert state["events"] == 1
    payload = full_graph.payloads("risk.vol_target")[0]
    assert payload == {
        "id": "000001.SZ",
        "target_vol": 0.15,
        "current_vol": 0.0,
        "scale": 2.0,
        "max_scale": 2.0,
        "as_of": 1.2,
    }


def test_injection_raw_negative_skipped(full_graph):
    """【volatility_targeting｜用例｜反｜R-F04-165】raw<0 跳过：无事件，
    状态不动，但批次仍计 passed（非空批调用）。"""
    full_graph.submit(
        "factor.value", "Evt", "factor.value", "000001.SZ",
        _fv("000001.SZ", -0.5, 1.2), ts=1.2,
    )
    full_graph.run(1)
    state = full_graph.body(BODY_ID).state
    assert state["current_vol"] == 0.0
    assert state["scale"] == 0.0
    assert state["events"] == 0
    assert state["passed"] == 1
    assert full_graph.payloads("risk.vol_target") == []
    assert full_graph.pushed("risk.vol_target") == 0


def test_injection_non_volatility_factor_skipped(full_graph):
    """【volatility_targeting｜用例｜反｜R-F04-165】factor!=volatility 跳过。"""
    full_graph.submit(
        "factor.value", "Evt", "factor.value", "000001.SZ",
        _fv("000001.SZ", 0.3, 1.2, factor="momentum"), ts=1.2,
    )
    full_graph.run(1)
    state = full_graph.body(BODY_ID).state
    assert state["events"] == 0
    assert state["passed"] == 1
    assert full_graph.payloads("risk.vol_target") == []


def test_natural_flow_40f_second_source(full_graph):
    """【volatility_targeting｜用例｜合｜R-F04-165】40 帧自然流全量第二源。

    自然流锚点（探针 1，seed=7）：factor.value 96 事件（48 volatility＋
    48 momentum），volatility 事件全部进入缩放：events=48、12 个非空批
    passed=12、终态 current_vol 2.09270222 / scale 0.1。
    """
    full_graph.run(40)
    state = full_graph.body(BODY_ID).state
    assert state["target_vol"] == 0.15
    assert state["max_scale"] == 2.0
    assert state["min_scale"] == 0.1
    assert state["current_vol"] == 2.09270222
    assert state["scale"] == 0.1
    assert state["events"] == 48
    assert state["passed"] == 12
    payloads = full_graph.payloads("risk.vol_target")
    assert len(payloads) == 48
    assert payloads[-1] == {
        "id": "600519.SH",
        "target_vol": 0.15,
        "current_vol": 2.09270222,
        "scale": 0.1,
        "max_scale": 2.0,
        "as_of": 40.8,
    }
    # 第二源：从 factor.value trace 记录逐位复算（过滤 volatility）
    records = [
        record
        for record in full_graph.trace_events(kind="factor.value")
        if record["status"] == "processed"
    ]
    assert len(records) == 96
    current_out, scale_out, events, expected = _vol_target_second(
        records, _node()["params"]
    )
    assert (current_out, scale_out, events) == (2.09270222, 0.1, 48)
    assert payloads == expected
    assert full_graph.pushed("risk.vol_target") == 48


def test_validation_direct_body():
    """【volatility_targeting｜用例｜反｜R-F04-165】直构参数校验（ValueError）。"""
    with pytest.raises(ValueError, match="目标波动率必须为正: 0"):
        VolatilityTargetingBody(target_vol=0)
    with pytest.raises(ValueError, match="缩放上限必须为正: 0"):
        VolatilityTargetingBody(max_scale=0)
    with pytest.raises(ValueError, match="缩放下限必须非负: -1"):
        VolatilityTargetingBody(min_scale=-1)
    with pytest.raises(ValueError, match="缩放下限不得大于上限: 3.0 > 2.0"):
        VolatilityTargetingBody(min_scale=3.0)
    # 合法界：min_scale=0 合法；target/current 恰等 → scale 1.0
    ok = VolatilityTargetingBody(min_scale=0.0)
    assert ok.min_scale == 0.0


def test_validation_factory(make_graph):
    """【volatility_targeting｜用例｜反｜R-F04-165】DSL 工厂校验（ConfigError，
    消息与探针 2 S12 矩阵逐字一致）。"""
    with pytest.raises(ConfigError) as excinfo:
        make_graph(dsl=dsl_variant(BODY_ID, params={"target_vol": "x"}))
    assert str(excinfo.value) == "目标波动率必须是数值: risk.volatility_targeting（'x'）"
    with pytest.raises(ConfigError) as excinfo:
        make_graph(dsl=dsl_variant(BODY_ID, params={"max_scale": "x"}))
    assert str(excinfo.value) == "缩放上限必须是数值: risk.volatility_targeting（'x'）"
    with pytest.raises(ConfigError) as excinfo:
        make_graph(dsl=dsl_variant(BODY_ID, params={"min_scale": "x"}))
    assert str(excinfo.value) == "缩放下限必须是数值: risk.volatility_targeting（'x'）"
    with pytest.raises(ConfigError) as excinfo:
        make_graph(dsl=dsl_variant(BODY_ID, params={"target_vol": 0}))
    assert str(excinfo.value) == (
        "波动率目标 risk.volatility_targeting 配置非法: 目标波动率必须为正: 0.0"
    )
    with pytest.raises(ConfigError) as excinfo:
        make_graph(dsl=dsl_variant(
            BODY_ID, params={"target_vol": 0.15, "max_scale": 2.0, "min_scale": 3.0}
        ))
    assert str(excinfo.value) == (
        "波动率目标 risk.volatility_targeting 配置非法: 缩放下限不得大于上限: 3.0 > 2.0"
    )


def test_determinism_replay(full_graph, make_graph):
    """【volatility_targeting｜用例｜合｜R-F04-165】确定性复跑等价（40 帧）。"""
    full_graph.run(40)
    assert full_graph.digest() == replay_digest(make_graph, BUSINESS_DSL, 40)

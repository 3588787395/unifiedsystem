# -*- coding: utf-8 -*-
"""volatility（波动率因子）统一体完整测试——B04 factor 域。

r_specific：R-F04-137（波动率因子：std_period 期收益率滚动标准差、
批次横截面 z-score、std_period 参数化）。

§1 真实配置：BUSINESS_DSL 节点 factor.volatility（params
    {std_period 5}，subscribe market.bar.clean，produce factor.value）。
§2 全系统上下文：真实全量图运行（build_system，seed=7），链路
    market.source → bar_router → clean.bar_validator → market.bar.clean
    → factor.volatility → factor.value（momentum 共享流，7 消费者）。
§3 功能面：DSL 实例与初态、首根只建 prev 的静默期、首批独立第二源
    复算、探针标定常数锚定、34 帧中程状态、std_period 参数化变体、
    窗口校验（反）、60 帧长跑全量第二源、确定性复跑等价。

第二源纪律：期望值由本文件内联重实现（Welford 滑窗增删算术逐位
镜像 family_b.rolling_std、两遍横截面 z-score 逐位镜像
bodies._cross_section）从 clean 记录（status=processed，按投递帧分批）
独立复算；绝不 import family_a/family_b/family_c 求期望。
"""

import math

import pytest

from bodies.business import VolatilityFactorBody
from config.business_graph import BUSINESS_DSL
from config.graph import ConfigError
from conftest import dsl_variant, replay_digest

BODY_ID = "factor.volatility"
STD_PERIOD = 5

# factor.value 共享流（momentum/volatility 同流）全量消费者
VALUE_CONSUMERS = {
    "factor.ic_tracker",
    "factor.normalizer",
    "factor.combiner",
    "risk.volatility_targeting",
    "risk.circuit_breaker",
    "risk.budget_allocator",
    "signal.threshold",
}


def _node():
    for node in BUSINESS_DSL["bodies"]:
        if node.get("id") == BODY_ID:
            return node
    raise AssertionError("DSL 缺少节点: %s" % BODY_ID)


def _r(value, digits=6):
    return round(float(value), int(digits))


def _cross_section_second(values):
    """两遍横截面 z-score（逐位镜像 bodies._cross_section：mean/std 8 位）。"""
    if not values:
        return [], 0.0, 0.0
    mean = sum(values) / len(values)
    mean_out = _r(mean, 8)
    variance = sum((item - mean) ** 2 for item in values) / len(values)
    std = math.sqrt(variance)
    if std <= 1e-12:
        return [0.0 for _ in values], mean_out, 0.0
    return [_r((item - mean) / std, 8) for item in values], mean_out, _r(std, 8)


def _welford_std_step(state, x):
    """单步 Welford（逐位镜像 family_b._welford_step），返回满窗 std 或 None。"""
    window = state["window"]
    if state["count"] < window:
        n = state["count"] + 1
        delta = x - state["mean"]
        state["mean"] += delta / n
        state["m2"] += delta * (x - state["mean"])
        state["buf"].append(x)
        state["count"] = n
    else:
        evicted = state["buf"][state["head"]]
        old_mean = state["mean"]
        new_mean = old_mean - (evicted - old_mean) / (window - 1)
        state["m2"] -= (evicted - old_mean) * (evicted - new_mean)
        state["mean"] = new_mean
        delta = x - state["mean"]
        state["mean"] += delta / window
        state["m2"] += delta * (x - state["mean"])
        state["buf"][state["head"]] = x
        state["head"] = (state["head"] + 1) % window
        state["count"] += 1
    if state["count"] < window:
        return None
    return math.sqrt(state["m2"] / window)


def _volatility_replay(graph, window=STD_PERIOD):
    """第二源：从 clean 记录独立复算全部 volatility factor.value 事件。"""
    processed = [
        record
        for record in graph.trace_events(kind="market.bar.clean")
        if record["status"] == "processed"
    ]
    batches = {}
    for record in processed:
        batches.setdefault(record["iteration"], []).append(record)
    prev = {}
    std_states = {}
    expected = []
    for frame in sorted(batches):
        pending = []
        for record in batches[frame]:
            payload = record["envelope"]["payload"]
            entity = str(payload.get("id") or record["subject"])
            close = float(payload.get("close", 0.0) or 0.0)
            if close <= 0.0:
                continue
            price = _r(close)
            last = float(prev.get(entity) or 0.0)
            prev[entity] = price
            if last <= 0.0:
                continue  # 首根只建 prev，不进步进
            if entity not in std_states:
                std_states[entity] = {
                    "window": window, "buf": [], "head": 0,
                    "count": 0, "mean": 0.0, "m2": 0.0,
                }
            raw = _welford_std_step(std_states[entity], (price - last) / last)
            if raw is None:
                continue
            pending.append(
                (entity, float(raw), close, float(record["envelope"]["ts"]))
            )
        if not pending:
            continue
        zs, mean_out, std_out = _cross_section_second([item[1] for item in pending])
        for (entity, raw, close, ts), value in zip(pending, zs):
            expected.append({
                "id": entity, "factor": "volatility", "value": value,
                "raw": _r(raw, 8), "price": _r(close),
                "mean": mean_out, "std": std_out, "ts": ts,
            })
    return expected


def _assert_events_match(graph, expected):
    """实际 factor.value 事件与第二源期望逐位对账。"""
    actual = graph.events_of_body(BODY_ID, "factor.value")
    assert len(actual) == len(expected)
    for record, want in zip(actual, expected):
        assert record["envelope"]["payload"] == want
        assert record["subject"] == want["id"]
        assert record["envelope"]["ts"] == want["ts"]
        assert record["envelope"]["meta"] == {"body": BODY_ID}
        assert record["kind"] == "factor.value"
    return actual


def test_dsl_instance_and_wiring(full_graph):
    """【volatility｜DSL 实例与初态｜正｜R-F04-137】

    真实配置实例：params {std_period 5}、subscribe market.bar.clean、
    produce factor.value；初始状态 {prev {}, std {}, values 0,
    last_batch {}}；out_kinds [factor.value]；无定时器注册（事件驱动体）。
    """
    node = _node()
    assert node["type"] == "volatility"
    assert node["params"] == {"std_period": 5}
    assert node["subscribe"] == ["market.bar.clean"]
    assert node["produce"] == ["factor.value"]
    graph = full_graph
    body = graph.body(BODY_ID)
    assert isinstance(body, VolatilityFactorBody)
    assert body.std_period == 5
    assert body.state == {"prev": {}, "std": {}, "values": 0, "last_batch": {}}
    assert body.out_kinds == ["factor.value"]
    assert not hasattr(body, "timer_registrations") or (
        body.timer_registrations() == []
    )
    assert body.stats() == {
        "values": 0, "symbols": 0,
        "last_batch": {"mean": 0.0, "std": 0.0, "count": 0},
    }


def test_quiet_until_std_fills(full_graph):
    """【volatility｜首根静默与滑窗累积｜正｜R-F04-137】

    std_period=5：每标的首根 clean 只写 prev（不进步进）；11 帧＝
    3 批已投递（探针标定 clean 投递 7,9,11）→ 每标的 2 个收益率入
    环形（count 2、head 0、buf 长 2）、窗口未满 → 0 事件；
    prev＝最新 _round(close)。
    """
    graph = full_graph
    graph.run(11)
    body = graph.body(BODY_ID)
    assert graph.events_of_body(BODY_ID, "factor.value") == []
    assert body.state["values"] == 0
    assert body.stats()["values"] == 0
    clean = [
        r for r in graph.trace_events(kind="market.bar.clean")
        if r["status"] == "processed"
    ]
    assert len(clean) == 12  # 3 批 × 4 标的
    last_close = {}
    for record in clean:
        payload = record["envelope"]["payload"]
        entity = str(payload.get("id") or record["subject"])
        last_close[entity] = _r(payload.get("close", 0.0))
    assert set(last_close) == {"000001.SZ", "000858.SZ", "600000.SH", "600519.SH"}
    assert body.state["prev"] == last_close
    assert set(body.state["std"]) == set(last_close)
    for ring in body.state["std"].values():
        assert ring["window"] == 5
        assert ring["count"] == 2
        assert ring["head"] == 0
        assert len(ring["buf"]) == 2


def test_first_batch_second_source(full_graph):
    """【volatility｜首批独立第二源复算｜正｜R-F04-137】

    19 帧＝6 批 clean 已投递：第 5 个收益率触发首个滚动标准差输出，
    4 条 factor.value 逐位等于内联第二源（Welford＋横截面 z-score）；
    状态 values 4、last_batch {mean, std, count 4}。
    """
    graph = full_graph
    graph.run(19)
    expected = _volatility_replay(graph)
    assert len(expected) == 4
    _assert_events_match(graph, expected)
    body = graph.body(BODY_ID)
    assert body.state["values"] == 4
    first = expected[0]
    assert body.state["last_batch"] == {
        "mean": first["mean"], "std": first["std"], "count": 4,
    }
    assert body.stats() == {
        "values": 4, "symbols": 4,
        "last_batch": {"mean": first["mean"], "std": first["std"], "count": 4},
    }


def test_probe_constants_first_batch(full_graph):
    """【volatility｜首批探针标定常数锚定｜正｜R-F04-137】

    探针（task4 probe_b04_anchors，seed=7）首批（ts 15.599999999999996）
    逐标的锚定：raw/value 与 mean/std（探针实测，非推算）；
    000001.SZ 价格与 momentum 同根（同 clean 批）一致。
    """
    graph = full_graph
    graph.run(19)
    events = {
        r["subject"]: r["envelope"]["payload"]
        for r in graph.events_of_body(BODY_ID, "factor.value")
    }
    assert set(events) == {"000001.SZ", "000858.SZ", "600000.SH", "600519.SH"}
    p1 = events["000001.SZ"]
    assert p1["ts"] == 15.599999999999996
    assert p1["raw"] == 1.65247693
    assert p1["value"] == 0.11641442
    assert p1["price"] == 101.523706
    assert p1["mean"] == 1.5458447
    assert p1["std"] == 0.91597096
    assert p1["factor"] == "volatility"
    assert events["000858.SZ"]["raw"] == 3.00197566
    assert events["000858.SZ"]["value"] == 1.58971301
    assert events["600000.SH"]["value"] == -0.89679481
    assert events["600519.SH"]["value"] == -0.80933262


def test_mid_run_state_anchor_34f(full_graph):
    """【volatility｜34 帧中程状态锚定｜正｜R-F04-137】

    34 帧＝14 批 clean 已投递 → 9 批输出（第 6 批起）：values 36、
    last_batch {count 4, mean 1.41950007, std 0.58143197}（探针标定）；
    prev 探针锚定；每标的环形 count 13、head 3（满转 8 次）、buf 长 5。
    第二源全量对账。
    """
    graph = full_graph
    graph.run(34)
    expected = _volatility_replay(graph)
    assert len(expected) == 36
    _assert_events_match(graph, expected)
    body = graph.body(BODY_ID)
    assert body.state["values"] == 36
    assert body.state["last_batch"] == {
        "count": 4, "mean": 1.41950007, "std": 0.58143197,
    }
    clean = [
        r for r in graph.trace_events(kind="market.bar.clean")
        if r["status"] == "processed"
    ]
    assert len(clean) == 56  # 14 批 × 4 标的
    last_close = {}
    for record in clean:
        payload = record["envelope"]["payload"]
        entity = str(payload.get("id") or record["subject"])
        last_close[entity] = _r(payload.get("close", 0.0))
    assert last_close == {
        "000001.SZ": 33.569843, "000858.SZ": 89.47124,
        "600000.SH": 63.729349, "600519.SH": 162.856985,
    }
    assert body.state["prev"] == last_close
    for ring in body.state["std"].values():
        assert ring["count"] == 13
        assert ring["head"] == 3
        assert len(ring["buf"]) == 5


def test_std_period_variant(make_graph):
    """【volatility｜std_period 参数化变体｜正｜R-F04-137】

    变体 std_period=2：第 2 个收益率即满窗输出（F-FEAT-1 参数化生效，
    工厂管道真实）；12 帧＝3 批 clean 已投递（7,9,11）→ 第 3 批 4 条
    事件；第二源 window=2 逐位对账。
    """
    dsl = dsl_variant(BODY_ID, params={"std_period": 2})
    graph = make_graph(dsl=dsl)
    graph.run(12)
    body = graph.body(BODY_ID)
    assert body.std_period == 2
    expected = _volatility_replay(graph, window=2)
    assert len(expected) == 4
    _assert_events_match(graph, expected)
    assert body.state["values"] == 4
    assert len({e["ts"] for e in expected}) == 1  # 全部同批（第 3 批）


def test_validation_errors(make_graph):
    """【volatility｜窗口校验｜反｜R-F04-137】

    直接构造 std_period<1 → ValueError（精确消息）；float 强制
    int() 转换（2.9 → 2）；DSL 变体非整数/非正 → 整图编译
    ConfigError（工厂消息精确：必须是整数 / 必须是正整数:
    <id>（got 0））。
    """
    with pytest.raises(ValueError, match="波动率窗口 std_period 必须是正整数: 0"):
        VolatilityFactorBody(std_period=0)
    with pytest.raises(ValueError, match="波动率窗口 std_period 必须是正整数: -3"):
        VolatilityFactorBody(std_period=-3)
    coerced = VolatilityFactorBody(std_period=2.9)  # int() 强制转换
    assert coerced.std_period == 2
    with pytest.raises(
        ConfigError, match="波动率窗口 std_period 必须是整数: factor.volatility"
    ):
        make_graph(dsl=dsl_variant(BODY_ID, params={"std_period": "x"}))
    with pytest.raises(
        ConfigError,
        match="波动率窗口 std_period 必须是正整数: factor.volatility（got 0）",
    ):
        make_graph(dsl=dsl_variant(BODY_ID, params={"std_period": 0}))


def test_long_run_second_source_60f(full_graph):
    """【volatility｜60 帧长跑全量第二源｜合｜R-F04-137】

    60 帧＝27 批 clean 已投递 → 22 批输出：values 88（探针标定）＝
    事件 88；全部 88 条与第二源逐位对账；首批已投递下游 7 消费者
    （status processed、bodies 覆盖 subscription_table 全集）；
    stats last_batch 与探针锚定一致。
    """
    graph = full_graph
    graph.run(60)
    expected = _volatility_replay(graph)
    assert len(expected) == 88
    actual = _assert_events_match(graph, expected)
    body = graph.body(BODY_ID)
    assert body.state["values"] == 88
    assert body.stats()["values"] == 88
    assert body.stats()["symbols"] == 4
    assert body.state["last_batch"] == {
        "count": 4, "mean": 0.94353934, "std": 0.67207113,
    }
    assert set(graph.engine.subscription_table["factor.value"]) == VALUE_CONSUMERS
    for record in actual[:4]:
        assert record["status"] == "processed"
        assert set(record["bodies"]) == VALUE_CONSUMERS


def test_determinism_replay(full_graph, make_graph):
    """【volatility｜确定性复跑等价｜合｜R-F04-137】

    同 DSL 同 seed 复跑 20 帧全状态摘要（StateStore.digest）一致
    （R-F01-071 快照复放等价；GR-LIFECYCLE 状态生命周期确定性）。
    """
    graph = full_graph
    graph.run(20)
    other = make_graph()
    other.run(20)
    assert replay_digest(make_graph, BUSINESS_DSL, 20) == other.digest()
    assert graph.digest() == other.digest()

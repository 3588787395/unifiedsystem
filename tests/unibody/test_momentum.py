# -*- coding: utf-8 -*-
"""momentum（动量因子算子）统一体完整测试——B04 factor 域 1/9。

r_specific：momentum 类型无专属需求（0 条），按 B02 先例引用通用池：
GR-DOMAIN-factor（因子域功能完整：roc 滚动口径、批次横截面 z-score、
参数化变体）、GR-LIFECYCLE（状态生命周期：窗口未满静默、校验、确定性）、
GR-STREAM（流向正确：factor.value 下游投递）。

§1 真实配置：BUSINESS_DSL 实例节点 factor.momentum（params
    {roc_period 6}，subscribe market.bar.clean，produce factor.value）。
§2 全系统上下文：真实 95 体图全量运行，链路
    market.source → bar_router → clean.bar_validator
    → market.bar.clean → factor.momentum → factor.value（7 消费者）。
§3 功能面：DSL 实例与初态、窗口未满静默期、首批独立第二源复算
    （内联重实现 roc 与横截面，不 import 公式族）、探针标定常数锚定、
    34 帧中程状态、roc_period 参数化变体、窗口校验、60 帧长跑全量
    第二源、确定性复跑等价。

第二源纪律：期望值由本文件内联重实现（roc 列表镜像环形缓冲、
_cross_section 逐位语义）从 clean 记录（status=processed）独立复算，
绝不调用 family_a/family_b/family_c 求期望。
"""
import math

import pytest

from bodies.business import MomentumFactorBody
from config.business_graph import BUSINESS_DSL
from config.graph import ConfigError
from conftest import dsl_variant, replay_digest

BODY_ID = "factor.momentum"
# factor.value 的全部下游消费者（探针标定，subscription_table 实读）
VALUE_CONSUMERS = {
    "factor.ic_tracker", "factor.normalizer", "factor.combiner",
    "risk.volatility_targeting", "risk.circuit_breaker",
    "risk.budget_allocator", "signal.threshold",
}


def _node():
    for node in BUSINESS_DSL.get("bodies") or []:
        if node.get("id") == BODY_ID:
            return node
    raise AssertionError("BUSINESS_DSL 缺少 %s 节点" % BODY_ID)


def _r(value, digits=6):
    """_round 逐位镜像：round(float(x), int(digits))。"""
    return round(float(value), int(digits))


def _cross_section_second(values):
    """独立第二源：business._cross_section（L237-250）逐位重实现。

    均值 _round(sum/len, 8)；总体口径标准差 math.sqrt；z 全精度
    (x-mean)/std 后 _round(z, 8)；零方差（std<=1e-12）返回全 0。
    """
    if not values:
        return [], 0.0, 0.0
    mean = sum(values) / len(values)
    mean_out = _r(mean, 8)
    var = sum((item - mean) ** 2 for item in values) / len(values)
    std = math.sqrt(var)
    if std <= 1e-12:
        return [0.0 for _ in values], mean_out, 0.0
    return [_r((item - mean) / std, 8) for item in values], mean_out, _r(std, 8)


def _momentum_replay(graph, window=6):
    """独立第二源：按 clean 记录（status=processed）逐位复算全部动量事件。

    roc 镜像 family_b.rolling_roc：环形 window 满后 y=(x-最老)/最老，
    与列表 (series[-1]-series[-window])/series[-window] 逐位一致。
    返回期望事件列表（推送顺序）。
    """
    clean = [
        r for r in graph.trace_events(kind="market.bar.clean")
        if r["status"] == "processed"
    ]
    closes = {}
    batches = []
    for record in clean:
        payload = record["envelope"]["payload"]
        symbol = str(payload.get("id") or record["subject"])
        ts = float(record["envelope"]["ts"])
        close = float(payload.get("close", 0.0) or 0.0)
        if close <= 0.0:
            continue
        if not batches or batches[-1][0] != ts:
            batches.append((ts, []))
        batches[-1][1].append((symbol, close))
    expected = []
    for ts, rows in batches:
        pending = []
        for symbol, close in rows:
            series = closes.setdefault(symbol, [])
            series.append(_r(close))
            if len(series) < window:
                continue
            oldest = series[-window]
            raw = (series[-1] - oldest) / oldest
            pending.append((symbol, raw, close, ts))
        if not pending:
            continue
        zs, mean_out, std_out = _cross_section_second([p[1] for p in pending])
        for (symbol, raw, close, _), z in zip(pending, zs):
            expected.append({
                "id": symbol, "factor": "momentum", "value": z,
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
    """【momentum｜DSL 实例与初态｜正｜GR-DOMAIN-factor】

    真实配置实例：params {roc_period 6}、subscribe market.bar.clean、
    produce factor.value；初始状态 {roc {}, values 0, last_batch {}}；
    out_kinds [factor.value]；无定时器注册（事件驱动体）。
    """
    node = _node()
    assert node["type"] == "momentum"
    assert node["params"] == {"roc_period": 6}
    assert node["subscribe"] == ["market.bar.clean"]
    assert node["produce"] == ["factor.value"]
    graph = full_graph
    body = graph.body(BODY_ID)
    assert isinstance(body, MomentumFactorBody)
    assert body.roc_period == 6
    assert body.state == {"roc": {}, "values": 0, "last_batch": {}}
    assert body.out_kinds == ["factor.value"]
    assert not hasattr(body, "timer_registrations") or (
        body.timer_registrations() == []
    )
    assert body.stats() == {
        "values": 0, "symbols": 0,
        "last_batch": {"mean": 0.0, "std": 0.0, "count": 0},
    }


def test_quiet_until_window_fills(full_graph):
    """【momentum｜窗口未满静默期｜正｜GR-LIFECYCLE】

    roc_period=6：前 5 批 clean 只积累环形缓冲（每标的 count 1..5、
    buf 长度同步），不产出任何 factor.value；17 帧＝5 批已投递
    （探针标定 clean 推送 6,8,10,12,15 → 投递 7,9,11,13,16），
    values 0、事件 0；buf 内容＝前 5 个 _round(close)。
    """
    graph = full_graph
    graph.run(17)
    body = graph.body(BODY_ID)
    # factor.value 为共享流（momentum/volatility 同名流），本体事件数按产体过滤
    assert graph.events_of_body(BODY_ID, "factor.value") == []
    assert body.state["values"] == 0
    assert body.stats()["values"] == 0
    clean = [
        r for r in graph.trace_events(kind="market.bar.clean")
        if r["status"] == "processed"
    ]
    assert len(clean) == 20  # 5 批 × 4 标的
    by_symbol = {}
    for record in clean:
        payload = record["envelope"]["payload"]
        symbol = str(payload.get("id") or record["subject"])
        by_symbol.setdefault(symbol, []).append(
            _r(payload.get("close", 0.0))
        )
    assert set(by_symbol) == {"000001.SZ", "000858.SZ", "600000.SH", "600519.SH"}
    for symbol, prices in by_symbol.items():
        ring = body.state["roc"][symbol]
        assert ring["window"] == 6
        assert ring["count"] == 5
        assert ring["buf"] == prices  # 列表镜像＝环形未满形态


def test_first_batch_second_source(full_graph):
    """【momentum｜首批独立第二源复算｜正｜GR-DOMAIN-factor】

    19 帧＝6 批 clean 已投递：第 6 个收盘价触发首个 roc 输出，
    4 条 factor.value 逐位等于内联第二源（roc＋横截面 z-score）；
    状态 values 4、last_batch {mean, std, count 4}。
    """
    graph = full_graph
    graph.run(19)
    expected = _momentum_replay(graph)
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
    """【momentum｜首批探针标定常数锚定｜正｜GR-DOMAIN-factor】

    探针（task4 probe_b03b04，seed=7）首批（ts 15.599999999999996）
    逐标的锚定：raw/value/mean/std 与 000001.SZ 价格；会话节拍漂移
    （float 2.4×k 累积误差）由探针实测值锚定，绝不用 2.4*k 推算。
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
    assert p1["raw"] == 0.45637258
    assert p1["value"] == -0.71664257
    assert p1["price"] == 101.523706
    assert p1["mean"] == 1.58209074
    assert p1["std"] == 1.57082235
    assert events["000858.SZ"]["raw"] == 2.02922805
    assert events["000858.SZ"]["value"] == 0.28465174
    assert events["600000.SH"]["raw"] == 3.94283142
    assert events["600000.SH"]["value"] == 1.5028693
    assert events["600519.SH"]["raw"] == -0.10006909
    assert events["600519.SH"]["value"] == -1.07087847


def test_mid_run_state_anchor_34f(full_graph):
    """【momentum｜34 帧中程状态锚定｜正｜GR-LIFECYCLE】

    34 帧＝9 批输出（s6..s14）：values 36、last_batch {count 4,
    mean -0.19618285, std 0.11997508}（探针标定）；每标的环形
    count 14（6 未满 + 8 满转）。第二源全量对账。
    """
    graph = full_graph
    graph.run(34)
    expected = _momentum_replay(graph)
    assert len(expected) == 36
    _assert_events_match(graph, expected)
    body = graph.body(BODY_ID)
    assert body.state["values"] == 36
    assert body.state["last_batch"] == {
        "count": 4, "mean": -0.19618285, "std": 0.11997508,
    }
    for ring in body.state["roc"].values():
        assert ring["count"] == 14
        assert len(ring["buf"]) == 6


def test_roc_period_variant(make_graph):
    """【momentum｜roc_period 参数化变体｜正｜GR-DOMAIN-factor】

    变体 roc_period=2：第 2 个收盘价即触发输出（F-FEAT-1 参数化
    生效，工厂管道真实）；10 帧＝2 批 clean 已投递 → 4 条事件
    （ts 4.8，第 2 批），第二源 window=2 逐位对账。
    """
    dsl = dsl_variant(BODY_ID, params={"roc_period": 2})
    graph = make_graph(dsl=dsl)
    graph.run(10)
    body = graph.body(BODY_ID)
    assert body.roc_period == 2
    expected = _momentum_replay(graph, window=2)
    assert len(expected) == 4
    _assert_events_match(graph, expected)
    assert all(e["ts"] == 4.8 for e in expected)


def test_validation_errors(make_graph):
    """【momentum｜窗口校验｜反｜GR-LIFECYCLE】

    直接构造 roc_period<1 → ValueError（精确消息）；float 强制
    int() 转换（2.9 → 2）；DSL 变体非整数/非正 → 整图编译
    ConfigError（工厂消息精确：必须是整数 / 必须是正整数:
    <id>（got 0））。
    """
    with pytest.raises(ValueError, match="动量窗口 roc_period 必须是正整数: 0"):
        MomentumFactorBody(roc_period=0)
    with pytest.raises(ValueError, match="动量窗口 roc_period 必须是正整数: -3"):
        MomentumFactorBody(roc_period=-3)
    coerced = MomentumFactorBody(roc_period=2.9)  # int() 强制转换
    assert coerced.roc_period == 2
    with pytest.raises(
        ConfigError, match="动量窗口 roc_period 必须是整数: factor.momentum"
    ):
        make_graph(dsl=dsl_variant(BODY_ID, params={"roc_period": "x"}))
    with pytest.raises(
        ConfigError, match="动量窗口 roc_period 必须是正整数: factor.momentum（got 0）"
    ):
        make_graph(dsl=dsl_variant(BODY_ID, params={"roc_period": 0}))


def test_long_run_second_source_60f(full_graph):
    """【momentum｜60 帧长跑全量第二源｜合｜GR-STREAM】

    60 帧＝22 批输出（s6..s27）：values 88（探针标定）＝事件 88；
    全部 88 条与第二源逐位对账；首批已投递下游 7 消费者
    （status processed、bodies 覆盖 subscription_table 全集）；
    stats last_batch 与第二源末批一致。
    """
    graph = full_graph
    graph.run(60)
    expected = _momentum_replay(graph)
    assert len(expected) == 88
    actual = _assert_events_match(graph, expected)
    body = graph.body(BODY_ID)
    assert body.state["values"] == 88
    assert body.stats()["values"] == 88
    assert body.stats()["symbols"] == 4
    assert body.state["last_batch"] == {
        "mean": expected[-1]["mean"], "std": expected[-1]["std"], "count": 4,
    }
    assert set(graph.engine.subscription_table["factor.value"]) == VALUE_CONSUMERS
    for record in actual[:4]:
        assert record["status"] == "processed"
        assert set(record["bodies"]) == VALUE_CONSUMERS


def test_determinism_replay(full_graph, make_graph):
    """【momentum｜确定性复跑等价｜合｜GR-LIFECYCLE】

    同 DSL 同 seed 复跑 20 帧全状态摘要（StateStore.digest）一致
    （R-F01-071 快照复放等价；GR-LIFECYCLE 状态生命周期确定性）。
    """
    graph = full_graph
    graph.run(20)
    other = make_graph()
    other.run(20)
    assert replay_digest(make_graph, BUSINESS_DSL, 20) == other.digest()
    assert graph.digest() == other.digest()

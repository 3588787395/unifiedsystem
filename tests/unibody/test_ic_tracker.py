# -*- coding: utf-8 -*-
"""factor.ic_tracker（因子 IC 跟踪）统一体完整测试——B04 factor 域。

r_specific：R-F04-136（因子 IC 跟踪：多滞后 IC/秩 IC、IR 与衰减、
ts_list 定长滑动桶、按名过滤因子源、lag 参数化）。

§1 真实配置：BUSINESS_DSL 节点 factor.ic_tracker（params
    {factor momentum, lags [1,2,3]}，subscribe [factor.value,
    market.bar.clean]，produce factor.ic；factor.ic 无消费者＝悬空流）。
§2 全系统上下文：真实全量图运行（build_system，seed=7），链路
    momentum/volatility → factor.value、bar 链 → market.bar.clean，
    双流按注册序（clean 74 → factor.value 78）逐帧分派。
§3 功能面：DSL 实例与初态、因子未满最小对数的静默期、首个 IC 事件
    探针常数、26 帧事件全量第二源、volatility 过滤（按名只收
    momentum）、34 帧中程状态/统计探针锚定、lags 参数化变体、
    滞后校验（反）、60 帧长跑全量第二源、确定性复跑等价。

第二源纪律：期望值由本文件内联重实现（总体矩 corr/cov 逐位镜像
family_a.corr、并列平均排名逐位镜像 family_c.cross_rank、桶键
"%.6f"、_keep=max(lags)+1 定长 ts_list 滑动、settle 先于新桶入列）
从 clean/factor.value 记录（status=processed，按（投递帧,流注册序,
seq）分派序）独立复算；绝不 import family_a/b/c 求期望。
"""

import math

import pytest

from bodies.business import FactorICBody
from config.business_graph import BUSINESS_DSL
from config.graph import ConfigError
from conftest import dsl_variant, replay_digest

BODY_ID = "factor.ic_tracker"
FACTOR = "momentum"
LAGS = (1, 2, 3)
MIN_PAIRS = 3
SERIES_CAP = 64
KEEP = max(LAGS) + 1  # 4

# 流注册序（引擎帧内分派序）：market.bar.clean(74) → factor.value(78)
_STREAM_INDEX = {s["name"]: i for i, s in enumerate(BUSINESS_DSL["streams"])}


def _node():
    for node in BUSINESS_DSL["bodies"]:
        if node.get("id") == BODY_ID:
            return node
    raise AssertionError("DSL 缺少节点: %s" % BODY_ID)


def _r(value, digits=6):
    return round(float(value), int(digits))


def _corr_second(xs, ys):
    """逐位镜像 family_a.corr：总体方差/协方差、任一侧零方差 → 0.0。"""
    if not xs or not ys:
        return 0.0
    mean_x = sum(xs) / len(xs)
    mean_y = sum(ys) / len(ys)
    var_x = sum((x - mean_x) ** 2 for x in xs) / len(xs)
    var_y = sum((y - mean_y) ** 2 for y in ys) / len(ys)
    if var_x <= 1e-12 or var_y <= 1e-12:
        return 0.0
    cov = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys)) / len(xs)
    return cov / math.sqrt(var_x * var_y)


def _cross_rank_second(values):
    """逐位镜像 family_c.cross_rank：升序 0 基、并列平均名次。"""
    data = [float(v) for v in values]
    order = sorted(data)
    positions = {}
    for idx, v in enumerate(order):
        positions.setdefault(v, []).append(float(idx))
    averages = {v: sum(ps) / len(ps) for v, ps in positions.items()}
    return [averages[v] for v in data]


def _ts_key(ts):
    return "%.6f" % float(ts)


def _dispatch_sorted(records):
    """引擎帧内分派序：投递帧 → 流注册序 → seq。"""
    return sorted(
        records,
        key=lambda r: (r["iteration"], _STREAM_INDEX[r["kind"]], r["seq"]),
    )


def _ic_replay(graph, lags=LAGS, factor=FACTOR):
    """第二源：按引擎分派序独立复算全部 factor.ic 事件与终态。

    返回 (期望事件列表, 状态镜像 dict)——状态镜像与统一体 state
    全等比较是第二源对账的最强形式。
    """
    clean = [
        r for r in graph.trace_events(kind="market.bar.clean")
        if r["status"] == "processed"
    ]
    factor_values = [
        r for r in graph.trace_events(kind="factor.value")
        if r["status"] == "processed"
    ]
    records = _dispatch_sorted(clean + factor_values)
    keep = max(lags) + 1
    ts_list = []
    prices = {}
    factors = {}
    ic = {str(lag): [] for lag in lags}
    rank_ic = {str(lag): [] for lag in lags}
    observations = 0
    last_computed = None
    expected = []

    def _settle():
        """逐位镜像 _settle：对 ts_list[-1] 桶按滞后算 IC/秩 IC。"""
        nonlocal observations, last_computed
        if not ts_list:
            return
        p_key = ts_list[-1]
        if last_computed == p_key:
            return
        symbols = sorted(set(prices) & set(factors))
        for lag in lags:
            if len(ts_list) < lag + 1:
                continue
            t_key = ts_list[-1 - lag]
            f_vals = []
            rets = []
            for symbol in symbols:
                f_table = factors.get(symbol) or {}
                p_table = prices.get(symbol) or {}
                if t_key not in f_table or t_key not in p_table or p_key not in p_table:
                    continue
                base = float(p_table[t_key])
                if base <= 0.0:
                    continue
                f_vals.append(float(f_table[t_key]))
                rets.append(float(p_table[p_key]) / base - 1.0)
            if len(f_vals) < MIN_PAIRS:
                continue
            ic_value = _r(_corr_second(f_vals, rets), 8)
            rank_value = _r(
                _corr_second(_cross_rank_second(f_vals), _cross_rank_second(rets)), 8
            )
            series = ic[str(lag)]
            series.append(ic_value)
            if len(series) > SERIES_CAP:
                del series[:-SERIES_CAP]
            rseries = rank_ic[str(lag)]
            rseries.append(rank_value)
            if len(rseries) > SERIES_CAP:
                del rseries[:-SERIES_CAP]
            observations += 1
            expected.append({
                "ts": float(p_key), "lag": lag, "ic": ic_value,
                "rank_ic": rank_value, "pairs": len(f_vals), "factor": factor,
            })
        last_computed = p_key

    for record in records:
        payload = record["envelope"]["payload"]
        entity = str(payload.get("id") or record["subject"])
        key = _ts_key(record["envelope"]["ts"])
        if record["kind"] == "factor.value":
            if factor and str(payload.get("factor") or "") != factor:
                continue  # volatility 等其它因子源按名过滤
            value = float(payload.get("value", 0.0) or 0.0)
            factors.setdefault(entity, {})[key] = value
            continue
        # market.bar.clean
        close = float(payload.get("close", 0.0) or 0.0)
        if close <= 0.0:
            continue
        prices.setdefault(entity, {})[key] = close
        if key in ts_list:
            continue
        _settle()  # 结算先于新桶入列
        ts_list.append(key)
        while len(ts_list) > keep:  # 定长滑动桶 + 陈旧键逐表清除
            stale = ts_list.pop(0)
            for table in (prices, factors):
                for entries in table.values():
                    entries.pop(stale, None)

    mirror = {
        "ts_list": ts_list,
        "prices": prices,
        "factors": factors,
        "ic": ic,
        "rank_ic": rank_ic,
        "observations": observations,
        "last_computed": last_computed,
    }
    return expected, mirror


def _stats_second(state, lags=LAGS):
    """逐位镜像 FactorICBody.stats：ic_mean/ir/decay（lag1 序列驱动）。"""
    lag1 = state["ic"].get("1") or []
    ic_mean = (sum(lag1) / len(lag1)) if lag1 else 0.0
    ir = 0.0
    if len(lag1) >= 2:
        variance = sum((x - ic_mean) ** 2 for x in lag1) / len(lag1)
        sd = math.sqrt(variance)
        if sd > 1e-12:
            ir = ic_mean / sd
    decay = {}
    for lag in lags:
        series = state["ic"].get(str(lag)) or []
        decay[str(lag)] = _r(sum(series) / len(series), 6) if series else 0.0
    return {
        "observations": state["observations"],
        "ic_mean": _r(ic_mean, 6),
        "ir": _r(ir, 6),
        "decay": decay,
        "series": len(lag1),
    }


def _assert_events_match(graph, expected):
    """实际 factor.ic 事件与第二源期望逐位对账（悬空流，status=queued）。"""
    actual = graph.events_of_body(BODY_ID, "factor.ic")
    assert len(actual) == len(expected)
    for record, want in zip(actual, expected):
        assert record["envelope"]["payload"] == want
        assert record["subject"] == "ic.lag%d" % want["lag"]
        assert record["envelope"]["ts"] == want["ts"]
        assert record["envelope"]["meta"] == {"body": BODY_ID}
        assert record["kind"] == "factor.ic"
    return actual


def test_dsl_instance_and_wiring(full_graph):
    """【factor.ic_tracker｜DSL 实例与初态｜正｜R-F04-136】

    真实配置实例：params {factor momentum, lags [1,2,3]}、subscribe
    [factor.value, market.bar.clean]、produce factor.ic；初态七键
    （ts_list/prices/factors/ic/rank_ic/observations/last_computed）；
    factor.ic 无订阅者（悬空流）。
    """
    node = _node()
    assert node["type"] == "ic_tracker"
    assert node["params"] == {"factor": "momentum", "lags": [1, 2, 3]}
    assert node["subscribe"] == ["factor.value", "market.bar.clean"]
    assert node["produce"] == ["factor.ic"]
    graph = full_graph
    body = graph.body(BODY_ID)
    assert isinstance(body, FactorICBody)
    assert body.factor_name == "momentum"
    assert body.lags == (1, 2, 3)
    assert body.out_kinds == ["factor.ic"]
    assert body.state == {
        "ts_list": [], "prices": {}, "factors": {},
        "ic": {"1": [], "2": [], "3": []},
        "rank_ic": {"1": [], "2": [], "3": []},
        "observations": 0, "last_computed": None,
    }
    assert not graph.engine.subscription_table.get("factor.ic")
    assert body.stats() == {
        "observations": 0, "ic_mean": 0.0, "ir": 0.0,
        "decay": {"1": 0.0, "2": 0.0, "3": 0.0}, "series": 0,
    }


def test_quiet_until_first_settle(full_graph):
    """【factor.ic_tracker｜因子未就绪静默期｜正｜R-F04-136】

    19 帧：momentum 首批 factor.value（桶 15.600000）已投递，但历史桶
    已滑出（_keep=4 → ts_list=[7.200000..15.600000]），lag1 目标桶
    7.200000/9.600000/13.200000 无因子值、对数 0 < min_pairs →
    0 事件；settle 仍推进 last_computed；volatility 源按名过滤不入
    factors；状态与第二源镜像全等。
    """
    graph = full_graph
    graph.run(19)
    expected, mirror = _ic_replay(graph)
    assert expected == []
    _assert_events_match(graph, expected)
    body = graph.body(BODY_ID)
    assert body.state == mirror
    assert body.state["ts_list"] == [
        "7.200000", "9.600000", "13.200000", "15.600000",
    ]
    assert body.state["last_computed"] == "13.200000"
    assert body.state["observations"] == 0
    factors = body.state["factors"]
    assert set(factors) == {"000001.SZ", "000858.SZ", "600000.SH", "600519.SH"}
    for table in factors.values():
        assert set(table) == {"15.600000"}  # 仅 momentum 桶，volatility 被过滤
    assert body.stats()["observations"] == 0


def test_first_ic_event_probe_constants(full_graph):
    """【factor.ic_tracker｜首个 IC 事件探针常数｜正｜R-F04-136】

    22 帧（探针标定）：第 8 个 clean 桶到达触发对桶 18.000000 的结算
    ——lag1 目标桶 15.600000 有 4 对（momentum 首批因子值 vs
    15.6→18.0 收益率）→ 事件 {ts 18.0, lag 1, ic 0.2928971,
    rank_ic 0.4, pairs 4, factor momentum}；悬空流 status=queued、
    bodies=[]、迭代=推送帧 22。
    """
    graph = full_graph
    graph.run(22)
    events = graph.events_of_body(BODY_ID, "factor.ic")
    assert len(events) == 1
    record = events[0]
    assert record["envelope"]["payload"] == {
        "ts": 18.0, "lag": 1, "ic": 0.2928971, "rank_ic": 0.4,
        "pairs": 4, "factor": "momentum",
    }
    assert record["subject"] == "ic.lag1"
    assert record["envelope"]["ts"] == 18.0
    assert record["status"] == "queued"  # factor.ic 悬空流永不投递
    assert record["bodies"] == []
    assert record["iteration"] == 22
    body = graph.body(BODY_ID)
    assert body.state["ic"]["1"] == [0.2928971]
    assert body.state["rank_ic"]["1"] == [0.4]
    assert body.state["observations"] == 1
    assert body.state["last_computed"] == "18.000000"


def test_ic_events_second_source_26f(full_graph):
    """【factor.ic_tracker｜26 帧事件全量第二源｜正｜R-F04-136】

    26 帧：3 次结算（帧 22/24/26）→ 6 事件（1+2+3，滞后逐次解锁）；
    IC/秩 IC 序列探针锚定；统计（ic_mean -0.208415 的 26 帧前缀
    0.150859、ir、decay）与第二源镜像一致；状态全等。
    """
    graph = full_graph
    graph.run(26)
    expected, mirror = _ic_replay(graph)
    assert len(expected) == 6
    _assert_events_match(graph, expected)
    body = graph.body(BODY_ID)
    assert body.state == mirror
    assert body.state["ic"] == {
        "1": [0.2928971, 0.68133029, -0.52164891],
        "2": [0.26649706, -0.3091757],
        "3": [-0.61720167],
    }
    assert body.state["rank_ic"] == {
        "1": [0.4, 0.8, -0.8],
        "2": [0.2, -0.2],
        "3": [-0.8],
    }
    assert body.state["observations"] == 6
    stats = body.stats()
    assert stats == _stats_second(mirror)
    assert stats["ic_mean"] == 0.150859
    assert stats["series"] == 3


def test_volatility_factor_filtered(full_graph):
    """【factor.ic_tracker｜因子源按名过滤｜正｜R-F04-136】

    26 帧：动量 fv 共 5 批 20 条（前 4 批 ts 15.6-22.8 投递消费、
    25.2 批帧末推送悬空）；factors 桶随 ts_list 滑动裁剪（_keep=4，
    business.py L2718-2722 裁去 15.6 及更早）→ 表仅存 18.0/20.4/
    22.8 三桶；volatility 同流同投递但被 factor_name 过滤；
    逐（标的,桶）与 momentum 体输出对账。
    """
    graph = full_graph
    graph.run(26)
    momentum = {
        (r["subject"], _ts_key(r["envelope"]["ts"])): r["envelope"]["payload"]["value"]
        for r in graph.events_of_body("factor.momentum", "factor.value")
    }
    assert len(momentum) == 20  # 5 批 × 4 标的（末批悬空未消费）
    factors = graph.body(BODY_ID).state["factors"]
    assert set(factors) == {"000001.SZ", "000858.SZ", "600000.SH", "600519.SH"}
    for symbol, table in factors.items():
        assert set(table) == {"18.000000", "20.400000", "22.800000"}
        for key, value in table.items():
            assert value == momentum[(symbol, key)]


def test_mid_run_state_anchor_34f(full_graph):
    """【factor.ic_tracker｜34 帧中程状态与统计锚定｜正｜R-F04-136】

    34 帧：7 次结算 → 18 事件（lag1×7 + lag2×6 + lag3×5，观测按滞后
    计数）；IC/秩 IC 序列、ts_list、stats（ic_mean -0.208415、
    ir -0.390479、decay 探针）逐项锚定；状态与第二源镜像全等。
    """
    graph = full_graph
    graph.run(34)
    expected, mirror = _ic_replay(graph)
    assert len(expected) == 18
    _assert_events_match(graph, expected)
    body = graph.body(BODY_ID)
    assert body.state == mirror
    assert body.state["ts_list"] == [
        "27.600000", "30.000000", "32.400000", "33.600000",
    ]
    assert body.state["last_computed"] == "32.400000"
    assert body.state["ic"] == {
        "1": [0.2928971, 0.68133029, -0.52164891, -0.3650988,
              0.08706734, -0.84060664, -0.79284256],
        "2": [0.26649706, -0.3091757, -0.51720753, -0.62361809,
              0.72113372, 0.0590521],
        "3": [-0.61720167, -0.33211124, -0.64131655, 0.65250722, -0.54761554],
    }
    assert body.state["rank_ic"] == {
        "1": [0.4, 0.8, -0.8, -0.4, 0.4, -1.0, -0.8],
        "2": [0.2, -0.2, -0.8, -0.8, 1.0, 0.4],
        "3": [-0.8, -0.2, -1.0, 0.8, -0.8],
    }
    assert body.state["observations"] == 18
    assert body.stats() == {
        "observations": 18, "ic_mean": -0.208415, "ir": -0.390479,
        "decay": {"1": -0.208415, "2": -0.06722, "3": -0.297148},
        "series": 7,
    }


def test_lags_variant(make_graph):
    """【factor.ic_tracker｜lags 参数化变体｜正｜R-F04-136】

    变体 lags=[1]：_keep=max(lags)+1=2（ts_list 只留 2 桶）、仅 lag1
    事件（34 帧 7 条）、ic 序列与默认 lag1 全等、decay 只含 "1"；
    事件与第二源（lags=(1,)）逐位对账。
    """
    dsl = dsl_variant(BODY_ID, params={"lags": [1]})
    graph = make_graph(dsl=dsl)
    graph.run(34)
    body = graph.body(BODY_ID)
    assert body.lags == (1,)
    expected, mirror = _ic_replay(graph, lags=(1,))
    assert len(expected) == 7
    _assert_events_match(graph, expected)
    assert body.state == mirror
    assert set(body.state["ic"]) == {"1"}
    assert body.state["ts_list"] == ["32.400000", "33.600000"]
    assert body.state["observations"] == 7
    assert body.stats() == {
        "observations": 7, "ic_mean": -0.208415, "ir": -0.390479,
        "decay": {"1": -0.208415}, "series": 7,
    }


def test_validation_errors(make_graph):
    """【factor.ic_tracker｜滞后校验｜反｜R-F04-136】

    直接构造 lags 含非正整数 → ValueError（%r 元组消息）；空元组回退
    默认 (1,)；float 强制 int()；DSL 变体：非数组 → IC 滞后列表必须
    是非空数组；非整数 → IC 滞后必须是整数；含 0 → IC 滞后必须为
    正整数: <id>（got (1, 0)）；空数组 falsy 回退默认 [1,2,3]。
    """
    with pytest.raises(ValueError, match=r"IC 滞后必须为正整数: \(0,\)"):
        FactorICBody(lags=(0,))
    with pytest.raises(ValueError, match=r"IC 滞后必须为正整数: \(1, 0\)"):
        FactorICBody(lags=(1, 0))
    default_lags = FactorICBody(lags=())  # 空元组 falsy → 默认 (1,)
    assert default_lags.lags == (1,)
    coerced = FactorICBody(lags=(1, 2.9))  # int() 强制转换
    assert coerced.lags == (1, 2)
    with pytest.raises(ConfigError, match="IC 滞后列表必须是非空数组: factor.ic_tracker"):
        make_graph(dsl=dsl_variant(BODY_ID, params={"lags": "x"}))
    with pytest.raises(ConfigError, match="IC 滞后必须是整数: factor.ic_tracker"):
        make_graph(dsl=dsl_variant(BODY_ID, params={"lags": [1, "x"]}))
    with pytest.raises(
        ConfigError,
        match=r"IC 滞后必须为正整数: factor.ic_tracker（got \(1, 0\)）",
    ):
        make_graph(dsl=dsl_variant(BODY_ID, params={"lags": [1, 0]}))
    graph = make_graph(dsl=dsl_variant(BODY_ID, params={"lags": []}))
    assert graph.body(BODY_ID).lags == (1, 2, 3)  # 空数组 falsy → 默认


def test_long_run_second_source_60f(full_graph):
    """【factor.ic_tracker｜60 帧长跑全量第二源｜合｜R-F04-136】

    60 帧：20 次结算 → 57 事件（20+19+18）；IC 序列 20 条、
    ic_mean -0.254508、ir -0.569114、decay 三滞后探针锚定；
    ts_list=[57.600000..64.800000]（最后 4 桶）；悬空流全量
    queued/bodies=[]；状态与第二源镜像全等。
    """
    graph = full_graph
    graph.run(60)
    expected, mirror = _ic_replay(graph)
    assert len(expected) == 57
    actual = _assert_events_match(graph, expected)
    body = graph.body(BODY_ID)
    assert body.state == mirror
    assert body.state["ts_list"] == [
        "57.600000", "60.000000", "62.400000", "64.800000",
    ]
    assert body.state["last_computed"] == "62.400000"
    assert body.state["observations"] == 57
    assert body.stats() == {
        "observations": 57, "ic_mean": -0.254508, "ir": -0.569114,
        "decay": {"1": -0.254508, "2": -0.433951, "3": -0.509643},
        "series": 20,
    }
    assert not graph.engine.subscription_table.get("factor.ic")
    for record in actual:
        assert record["status"] == "queued"
        assert record["bodies"] == []


def test_determinism_replay(full_graph, make_graph):
    """【factor.ic_tracker｜确定性复跑等价｜合｜R-F04-136】

    同 DSL 同 seed 复跑 20 帧全状态摘要（StateStore.digest）一致
    （R-F01-071 快照复放等价；GR-LIFECYCLE 状态生命周期确定性）。
    """
    graph = full_graph
    graph.run(20)
    other = make_graph()
    other.run(20)
    assert replay_digest(make_graph, BUSINESS_DSL, 20) == other.digest()
    assert graph.digest() == other.digest()
